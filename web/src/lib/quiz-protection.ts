/**
 * Abuse Protection for `/api/quiz/stats`.
 *
 * ## Privacy Rules
 * - **No inspection or storage in this module:** It does not read, hash, log,
 *   or store client IP addresses (`X-Forwarded-For`, `X-Real-IP`, etc.),
 *   cookies, `User-Agent` strings, or browser/device fingerprints. The Cloud Run
 *   request log is separate: it keeps the IP address and `User-Agent` for 30 days.
 * - **Payload size guard:** Rejects any POST body exceeding `16 KiB`
 *   (`MAX_QUIZ_STATS_PAYLOAD_BYTES = 16384`) before JSON parsing.
 * - **Global aggregate burst token bucket:** Smooths sudden bot floods per
 *   Cloud Run container instance using a strictly global counter (no IP or
 *   cookie keying). Configurable via `QUIZ_STATS_BURST_LIMIT_PER_MIN`
 *   (default `600` POSTs/min per instance).
 * - **Stricter separate `deepen_delta` burst token bucket:** Limits
 *   unauthenticated counter-decrement vandalism (`oldBin` / `oldTopMatch`
 *   `-1` shifts) per instance via a strictly stricter, unkeyed bucket
 *   configurable via `QUIZ_STATS_DEEPEN_BURST_LIMIT_PER_MIN` (default `120`
 *   `deepen_delta` POSTs/min per instance, clamped `<=` global burst limit),
 *   keeping normal `core_completion` traffic isolated with no IP or cookie keys.
 * - **Strict corpus allowlist validation:** Rejects any `topMatchCandidateId`,
 *   `oldTopMatchCandidateId`, `newTopMatchCandidateId`, or `questionDeltas[].itemId`
 *   not present in the published corpus (`getCorpusData()`) to prevent
 *   unbounded Firestore map-key pollution.
 * - **Optional opt-in invisible reCAPTCHA Enterprise verifier:** Disabled by
 *   default (`RECAPTCHA_ENTERPRISE_ENABLED !== "true"`) so zero third-party
 *   cookies or scripts are ever set. When explicitly opted in by operators
 *   (`RECAPTCHA_ENTERPRISE_ENABLED === "true"` + `RECAPTCHA_PROJECT_ID` +
 *   `RECAPTCHA_SITE_KEY`), verifies assessment tokens server-side. This server call
 *   does not contain the client IP address or `User-Agent`. But the browser then loads
 *   a Google script, so Google receives them directly. The legal page says that
 *   reCAPTCHA is not active: correct that text before you enable it.
 */

export const MAX_QUIZ_STATS_PAYLOAD_BYTES = 16 * 1024; // 16 KiB
export const DEFAULT_BURST_LIMIT_PER_MIN = 600;
export const MIN_BURST_LIMIT_PER_MIN = 1;
export const MAX_BURST_LIMIT_PER_MIN = 100_000;
export const DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN = 120;
export const MIN_DEEPEN_BURST_LIMIT_PER_MIN = 1;
export const MAX_DEEPEN_BURST_LIMIT_PER_MIN = 20_000;
export const DEFAULT_RECAPTCHA_MIN_SCORE = 0.5;
export const DEFAULT_RECAPTCHA_EXPECTED_ACTION = "quiz_stats_submit";

// ---------------------------------------------------------------------------
// 1. Payload Size Guard
// ---------------------------------------------------------------------------

export interface PayloadSizeCheckResult {
  allowed: boolean;
  byteLength: number;
  maxBytes: number;
}

/**
 * Fast-path check on the HTTP `Content-Length` header before reading the body.
 * Returns `false` if the declared length exceeds `maxBytes`.
 */
export function isContentLengthWithinLimit(
  contentLengthHeader: string | null | undefined,
  maxBytes = MAX_QUIZ_STATS_PAYLOAD_BYTES,
): boolean {
  if (!contentLengthHeader) return true;
  const parsed = Number.parseInt(contentLengthHeader.trim(), 10);
  if (!Number.isFinite(parsed) || parsed < 0) return true;
  return parsed <= maxBytes;
}

/**
 * Authoritative UTF-8 byte-length check on the raw request body string.
 */
export function checkPayloadSize(
  rawBodyText: string,
  maxBytes = MAX_QUIZ_STATS_PAYLOAD_BYTES,
): PayloadSizeCheckResult {
  const byteLength =
    typeof Buffer !== "undefined"
      ? Buffer.byteLength(rawBodyText, "utf8")
      : new TextEncoder().encode(rawBodyText).byteLength;
  return {
    allowed: byteLength <= maxBytes,
    byteLength,
    maxBytes,
  };
}

// ---------------------------------------------------------------------------
// 2. Global Aggregate Per-Instance Burst Token Bucket (No IP or Cookie Keys)
// ---------------------------------------------------------------------------

export function resolveBurstLimitPerMin(
  rawValue: string | undefined = process.env.QUIZ_STATS_BURST_LIMIT_PER_MIN,
): number {
  if (!rawValue || rawValue.trim() === "") {
    return DEFAULT_BURST_LIMIT_PER_MIN;
  }
  const parsed = Number.parseInt(rawValue.trim(), 10);
  if (!Number.isFinite(parsed)) {
    return DEFAULT_BURST_LIMIT_PER_MIN;
  }
  return Math.max(
    MIN_BURST_LIMIT_PER_MIN,
    Math.min(MAX_BURST_LIMIT_PER_MIN, parsed),
  );
}

export interface BurstConsumeResult {
  allowed: boolean;
  retryAfterSeconds: number;
  remainingTokens: number;
}

export interface AggregateBurstLimiterOptions {
  limitPerMin?: number;
  now?: () => number;
}

/**
 * Strictly global aggregate token bucket (per container instance).
 *
 * Intentionally unkeyed: never tracks per-IP, per-cookie, or per-session
 * buckets.
 */
export class AggregateBurstLimiter {
  private readonly capacity: number;
  private readonly refillRatePerMs: number;
  private readonly now: () => number;
  private tokens: number;
  private lastRefillMs: number;

  constructor(options: AggregateBurstLimiterOptions = {}) {
    const limitPerMin = Math.max(
      MIN_BURST_LIMIT_PER_MIN,
      Math.min(
        MAX_BURST_LIMIT_PER_MIN,
        options.limitPerMin ?? resolveBurstLimitPerMin(),
      ),
    );
    this.capacity = limitPerMin;
    this.refillRatePerMs = limitPerMin / 60_000;
    this.now = options.now ?? (() => Date.now());
    this.tokens = limitPerMin;
    this.lastRefillMs = this.now();
  }

  consume(): BurstConsumeResult {
    const currentNow = this.now();
    const elapsedMs = Math.max(0, currentNow - this.lastRefillMs);
    if (elapsedMs > 0) {
      this.tokens = Math.min(
        this.capacity,
        this.tokens + elapsedMs * this.refillRatePerMs,
      );
      this.lastRefillMs = currentNow;
    }

    if (this.tokens >= 1) {
      this.tokens -= 1;
      return {
        allowed: true,
        retryAfterSeconds: 0,
        remainingTokens: Math.floor(this.tokens),
      };
    }

    const deficit = 1 - this.tokens;
    const waitMs = deficit / this.refillRatePerMs;
    const retryAfterSeconds = Math.max(1, Math.ceil(waitMs / 1000));
    return {
      allowed: false,
      retryAfterSeconds,
      remainingTokens: 0,
    };
  }
}

const GLOBAL_BURST_LIMITER_KEY = "__frenchElectionsQuizBurstLimiter__";
const GLOBAL_DEEPEN_BURST_LIMITER_KEY =
  "__frenchElectionsQuizDeepenBurstLimiter__";
const GLOBAL_ALLOWLIST_OVERRIDE_KEY =
  "__frenchElectionsQuizAllowlistOverride__";

type GlobalWithBurstLimiter = typeof globalThis & {
  [GLOBAL_BURST_LIMITER_KEY]?: AggregateBurstLimiter;
  [GLOBAL_DEEPEN_BURST_LIMITER_KEY]?: AggregateBurstLimiter;
  [GLOBAL_ALLOWLIST_OVERRIDE_KEY]?: QuizStatsAllowlistOverride;
};

/**
 * Resolve the stricter per-instance `deepen_delta` burst limit (default `120/min`),
 * always bounded above by `min(MAX_DEEPEN_BURST_LIMIT_PER_MIN, globalLimitPerMin)`.
 */
export function resolveDeepenBurstLimitPerMin(
  rawValue: string | undefined = process.env
    .QUIZ_STATS_DEEPEN_BURST_LIMIT_PER_MIN,
  globalLimitPerMin: number = resolveBurstLimitPerMin(),
): number {
  const maxAllowed = Math.max(
    MIN_DEEPEN_BURST_LIMIT_PER_MIN,
    Math.min(MAX_DEEPEN_BURST_LIMIT_PER_MIN, globalLimitPerMin),
  );
  if (!rawValue || rawValue.trim() === "") {
    return Math.min(DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN, maxAllowed);
  }
  const parsed = Number.parseInt(rawValue.trim(), 10);
  if (!Number.isFinite(parsed)) {
    return Math.min(DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN, maxAllowed);
  }
  return Math.max(MIN_DEEPEN_BURST_LIMIT_PER_MIN, Math.min(maxAllowed, parsed));
}

export function getQuizBurstLimiter(): AggregateBurstLimiter {
  const g = globalThis as GlobalWithBurstLimiter;
  if (!g[GLOBAL_BURST_LIMITER_KEY]) {
    g[GLOBAL_BURST_LIMITER_KEY] = new AggregateBurstLimiter({
      limitPerMin: resolveBurstLimitPerMin(),
    });
  }
  return g[GLOBAL_BURST_LIMITER_KEY];
}

export function setQuizBurstLimiterForTests(
  limiter: AggregateBurstLimiter,
): void {
  const g = globalThis as GlobalWithBurstLimiter;
  g[GLOBAL_BURST_LIMITER_KEY] = limiter;
}

export function getQuizDeepenBurstLimiter(): AggregateBurstLimiter {
  const g = globalThis as GlobalWithBurstLimiter;
  if (!g[GLOBAL_DEEPEN_BURST_LIMITER_KEY]) {
    g[GLOBAL_DEEPEN_BURST_LIMITER_KEY] = new AggregateBurstLimiter({
      limitPerMin: resolveDeepenBurstLimitPerMin(),
    });
  }
  return g[GLOBAL_DEEPEN_BURST_LIMITER_KEY];
}

export function setQuizDeepenBurstLimiterForTests(
  limiter: AggregateBurstLimiter,
): void {
  const g = globalThis as GlobalWithBurstLimiter;
  g[GLOBAL_DEEPEN_BURST_LIMITER_KEY] = limiter;
}

export function resetQuizDeepenBurstLimiterForTests(): void {
  const g = globalThis as GlobalWithBurstLimiter;
  delete g[GLOBAL_DEEPEN_BURST_LIMITER_KEY];
}

export function resetQuizBurstLimiterForTests(): void {
  const g = globalThis as GlobalWithBurstLimiter;
  delete g[GLOBAL_BURST_LIMITER_KEY];
  delete g[GLOBAL_DEEPEN_BURST_LIMITER_KEY];
}

// ---------------------------------------------------------------------------
// 2b. Strict Published-Corpus Allowlist Validation (Anti-Pollution)
// ---------------------------------------------------------------------------

export interface QuizStatsCorpusAllowlist {
  readonly candidateIds: ReadonlySet<string>;
  readonly quizItemIds: ReadonlySet<string>;
}

export type QuizStatsAllowlistOverride =
  | QuizStatsCorpusAllowlist
  | (() => QuizStatsCorpusAllowlist);

export type AllowlistValidationErrorCode =
  | "unknown_candidate_id"
  | "unknown_quiz_item_id";

export interface AllowlistValidationIssue {
  path: string;
  code: AllowlistValidationErrorCode;
  message: string;
}

export interface AllowlistValidationResult {
  valid: boolean;
  error?: AllowlistValidationErrorCode;
  issues: AllowlistValidationIssue[];
}

export type AllowlistCheckPayload =
  | {
      kind: "core_completion";
      topMatchCandidateId: string | null;
      questionDeltas: ReadonlyArray<{ itemId: string }>;
    }
  | {
      kind: "deepen_delta";
      oldTopMatchCandidateId: string | null;
      newTopMatchCandidateId: string | null;
      questionDeltas: ReadonlyArray<{ itemId: string }>;
    };

export function createQuizStatsCorpusAllowlist(
  candidateIds: Iterable<string>,
  quizItemIds: Iterable<string>,
): QuizStatsCorpusAllowlist {
  return {
    candidateIds: new Set(candidateIds),
    quizItemIds: new Set(quizItemIds),
  };
}

/**
 * Validate candidate slugs and quiz item IDs strictly against the published
 * corpus allowlist (`getCorpusData().candidates` and `getCorpusData().quizItems`).
 */
export function validateQuizStatsAllowlist(
  payload: AllowlistCheckPayload,
  allowlist: QuizStatsCorpusAllowlist,
): AllowlistValidationResult {
  const issues: AllowlistValidationIssue[] = [];

  if (payload.kind === "core_completion") {
    if (
      payload.topMatchCandidateId !== null &&
      !allowlist.candidateIds.has(payload.topMatchCandidateId)
    ) {
      issues.push({
        path: "topMatchCandidateId",
        code: "unknown_candidate_id",
        message: "Candidate ID is not in the published corpus allowlist.",
      });
    }
  } else {
    if (
      payload.oldTopMatchCandidateId !== null &&
      !allowlist.candidateIds.has(payload.oldTopMatchCandidateId)
    ) {
      issues.push({
        path: "oldTopMatchCandidateId",
        code: "unknown_candidate_id",
        message: "Candidate ID is not in the published corpus allowlist.",
      });
    }
    if (
      payload.newTopMatchCandidateId !== null &&
      !allowlist.candidateIds.has(payload.newTopMatchCandidateId)
    ) {
      issues.push({
        path: "newTopMatchCandidateId",
        code: "unknown_candidate_id",
        message: "Candidate ID is not in the published corpus allowlist.",
      });
    }
  }

  for (let i = 0; i < payload.questionDeltas.length; i += 1) {
    const delta = payload.questionDeltas[i];
    if (delta && !allowlist.quizItemIds.has(delta.itemId)) {
      issues.push({
        path: `questionDeltas.${i}.itemId`,
        code: "unknown_quiz_item_id",
        message: "Quiz item ID is not in the published corpus allowlist.",
      });
    }
  }

  if (issues.length === 0) {
    return { valid: true, issues };
  }

  return {
    valid: false,
    error: issues[0]?.code ?? "unknown_quiz_item_id",
    issues,
  };
}

export function getQuizCorpusAllowlistOverrideForTests():
  | QuizStatsAllowlistOverride
  | undefined {
  const g = globalThis as GlobalWithBurstLimiter;
  return g[GLOBAL_ALLOWLIST_OVERRIDE_KEY];
}

export function setQuizCorpusAllowlistOverrideForTests(
  override: QuizStatsAllowlistOverride,
): void {
  const g = globalThis as GlobalWithBurstLimiter;
  g[GLOBAL_ALLOWLIST_OVERRIDE_KEY] = override;
}

export function resetQuizCorpusAllowlistOverrideForTests(): void {
  const g = globalThis as GlobalWithBurstLimiter;
  delete g[GLOBAL_ALLOWLIST_OVERRIDE_KEY];
}

// ---------------------------------------------------------------------------
// 3. Optional Opt-In Invisible reCAPTCHA Enterprise Verifier
// ---------------------------------------------------------------------------

export interface RecaptchaEnterpriseConfig {
  enabled: boolean;
  projectId: string | null;
  siteKey: string | null;
  apiKey: string | null;
  minScore: number;
  expectedAction: string;
}

/**
 * Resolve opt-in reCAPTCHA Enterprise configuration.
 *
 * Strictly disabled by default so zero third-party cookies are ever set unless
 * ALL THREE required variables are configured:
 * - `RECAPTCHA_ENTERPRISE_ENABLED === "true"`
 * - `RECAPTCHA_PROJECT_ID`
 * - `RECAPTCHA_SITE_KEY`
 */
export function resolveRecaptchaEnterpriseConfig(
  env: NodeJS.ProcessEnv = process.env,
): RecaptchaEnterpriseConfig {
  const enabledFlag = env.RECAPTCHA_ENTERPRISE_ENABLED?.trim() === "true";
  const projectId = env.RECAPTCHA_PROJECT_ID?.trim() || null;
  const siteKey = env.RECAPTCHA_SITE_KEY?.trim() || null;
  const apiKey = env.RECAPTCHA_API_KEY?.trim() || null;

  const rawMinScore = env.RECAPTCHA_MIN_SCORE?.trim();
  const parsedMinScore = rawMinScore ? Number.parseFloat(rawMinScore) : NaN;
  const minScore = Number.isFinite(parsedMinScore)
    ? Math.max(0, Math.min(1, parsedMinScore))
    : DEFAULT_RECAPTCHA_MIN_SCORE;

  const expectedAction =
    env.RECAPTCHA_EXPECTED_ACTION?.trim() || DEFAULT_RECAPTCHA_EXPECTED_ACTION;

  const enabled = Boolean(enabledFlag && projectId && siteKey);
  return {
    enabled,
    projectId,
    siteKey,
    apiKey,
    minScore,
    expectedAction,
  };
}

export function isRecaptchaEnterpriseEnabled(
  env: NodeJS.ProcessEnv = process.env,
): boolean {
  return resolveRecaptchaEnterpriseConfig(env).enabled;
}

export interface RecaptchaVerificationResult {
  ok: boolean;
  skipped: boolean;
  score?: number;
  reason?:
    | "missing_token"
    | "invalid_token"
    | "action_mismatch"
    | "low_score"
    | "service_unavailable";
}

export interface VerifyOptionalRecaptchaOptions {
  env?: NodeJS.ProcessEnv;
  fetchImpl?: typeof fetch;
  getAccessToken?: () => Promise<string | null>;
  timeoutMs?: number;
}

async function fetchMetadataAccessToken(
  fetchImpl: typeof fetch,
  timeoutMs: number,
): Promise<string | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetchImpl(
      "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
      {
        headers: { "Metadata-Flavor": "Google" },
        signal: controller.signal,
      },
    );
    if (!res.ok) return null;
    const body = (await res.json()) as { access_token?: unknown };
    return typeof body.access_token === "string" && body.access_token.length > 0
      ? body.access_token
      : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Verify an optional invisible reCAPTCHA Enterprise token server-side.
 *
 * - When reCAPTCHA Enterprise is disabled (default), immediately returns
 *   `{ ok: true, skipped: true }` without making any outbound request.
 * - When enabled, calls the reCAPTCHA Enterprise Assessments REST endpoint
 *   sending ONLY `{ event: { token, siteKey, expectedAction } }` — NEVER
 *   forwarding client IP address or `User-Agent`.
 * - Authenticates via `RECAPTCHA_API_KEY` if configured, or Cloud Run's
 *   service-account ADC access token (`roles/recaptchaenterprise.agent`).
 */
export async function verifyOptionalRecaptcha(
  token: string | null | undefined,
  options: VerifyOptionalRecaptchaOptions = {},
): Promise<RecaptchaVerificationResult> {
  const config = resolveRecaptchaEnterpriseConfig(options.env ?? process.env);
  if (!config.enabled || !config.projectId || !config.siteKey) {
    return { ok: true, skipped: true };
  }

  const trimmedToken = typeof token === "string" ? token.trim() : "";
  if (!trimmedToken) {
    return { ok: false, skipped: false, reason: "missing_token" };
  }

  const fetchImpl = options.fetchImpl ?? fetch;
  const timeoutMs = options.timeoutMs ?? 5_000;

  const baseUrl = `https://recaptchaenterprise.googleapis.com/v1/projects/${encodeURIComponent(config.projectId)}/assessments`;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  let url = baseUrl;

  if (config.apiKey) {
    url = `${baseUrl}?key=${encodeURIComponent(config.apiKey)}`;
  } else {
    const accessToken = options.getAccessToken
      ? await options.getAccessToken()
      : await fetchMetadataAccessToken(fetchImpl, timeoutMs);
    if (!accessToken) {
      return { ok: false, skipped: false, reason: "service_unavailable" };
    }
    headers.Authorization = `Bearer ${accessToken}`;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    // Do not send userIpAddress / userAgent in this server call
    const response = await fetchImpl(url, {
      method: "POST",
      headers,
      body: JSON.stringify({
        event: {
          token: trimmedToken,
          siteKey: config.siteKey,
          expectedAction: config.expectedAction,
        },
      }),
      signal: controller.signal,
    });

    if (!response.ok) {
      return { ok: false, skipped: false, reason: "service_unavailable" };
    }

    const assessment = (await response.json()) as {
      tokenProperties?: {
        valid?: boolean;
        action?: string;
      };
      riskAnalysis?: {
        score?: number;
      };
    };

    if (assessment.tokenProperties?.valid !== true) {
      return { ok: false, skipped: false, reason: "invalid_token" };
    }

    const returnedAction = assessment.tokenProperties?.action;
    if (returnedAction && returnedAction !== config.expectedAction) {
      return { ok: false, skipped: false, reason: "action_mismatch" };
    }

    const score =
      typeof assessment.riskAnalysis?.score === "number" &&
      Number.isFinite(assessment.riskAnalysis.score)
        ? assessment.riskAnalysis.score
        : 0;

    if (score < config.minScore) {
      return { ok: false, skipped: false, score, reason: "low_score" };
    }

    return { ok: true, skipped: false, score };
  } catch {
    return { ok: false, skipped: false, reason: "service_unavailable" };
  } finally {
    clearTimeout(timer);
  }
}
