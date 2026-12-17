import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";
import { PARTIAL_COVERAGE_THRESHOLD } from "@/lib/coverage";
import { getCorpusData } from "@/lib/data";
import { DENSITY_GRID_BINS, MIN_ANON_RESPONDENTS } from "@/lib/math";
import {
  checkPayloadSize,
  createQuizStatsCorpusAllowlist,
  getQuizBurstLimiter,
  getQuizCorpusAllowlistOverrideForTests,
  getQuizDeepenBurstLimiter,
  isContentLengthWithinLimit,
  isRecaptchaEnterpriseEnabled,
  MAX_QUIZ_STATS_PAYLOAD_BYTES,
  validateQuizStatsAllowlist,
  verifyOptionalRecaptcha,
  type QuizStatsCorpusAllowlist,
} from "@/lib/quiz-protection";
import {
  getQuizStatsStore,
  type AggregateTotals,
  type CoreCompletionPayload,
  type DeepenDeltaPayload,
  type QuestionHistogramBucket,
  type QuizStatsStorageBackendId,
} from "@/lib/quiz-stats-store";

/**
 * CNIL / GDPR Art. 9 Zero-PII Anonymous Quiz Statistics Route (`GET` / `POST`).
 *
 * Strict privacy invariants:
 * - Zero cookies read or set (`Set-Cookie` is never emitted on any response code).
 * - Zero IP address, User-Agent, or device-fingerprint inspection or storage.
 * - Strict `.strict()` Zod payloads reject any unexpected or PII field.
 * - Strict published-corpus allowlist rejects any unknown candidate slug or
 *   fabricated quiz item ID (`HTTP 400`).
 * - Payload size guard rejects POST bodies > 16 KiB (`HTTP 413`).
 * - Global aggregate per-instance burst limiter (`HTTP 429`) plus a stricter
 *   separate per-instance `deepen_delta` burst limiter (`HTTP 429`) to limit
 *   unauthenticated counter-decrement vandalism with zero IP/cookie keying.
 * - Optional opt-in invisible reCAPTCHA Enterprise verifier strictly disabled by
 *   default (`RECAPTCHA_ENTERPRISE_ENABLED !== "true"`) so zero third-party
 *   cookies are ever set.
 * - Respondent distributions (`densityGrid`, `questionHistograms`, `topMatchCounts`)
 *   are redacted (`null`) until `totalCompletions >= MIN_ANON_RESPONDENTS (25)`.
 * - Backed by 10-shard atomic counters (`FirestoreShardedQuizStatsStore` on GCP
 *   Cloud Run `europe-west9` or `InMemoryShardedQuizStatsStore` locally) with a
 *   configurable server-side single-flight read cache (default 45s TTL).
 */

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

interface QuizStatsPublicResponse {
  totalCompletions: number;
  threshold: number;
  thresholdMet: boolean;
  gridBins: number;
  densityGrid: number[][] | null;
  questionHistograms: Record<string, QuestionHistogramBucket> | null;
  topMatchCounts: Record<string, number> | null;
  disclaimer: {
    fr: string;
    en: string;
  };
  privacyNote: {
    fr: string;
    en: string;
  };
  storageBackend: QuizStatsStorageBackendId;
  updatedAt: string;
}

const CandidateSlugSchema = z
  .string()
  .trim()
  .min(1)
  .max(64)
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "Expected candidate slug");

const ItemIdSchema = z
  .string()
  .trim()
  .min(1)
  .max(64)
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "Expected quiz item ID");

const BinIndexSchema = z
  .number()
  .int()
  .min(0)
  .max(DENSITY_GRID_BINS - 1);

const LikertBucketSchema = z.enum(["-1", "-0.5", "0", "0.5", "1", "skip"]);

const QuestionDeltaSchema = z
  .object({
    itemId: ItemIdSchema,
    bucket: LikertBucketSchema,
    priority2x: z.boolean().default(false),
  })
  .strict();

function hasUniqueItemIds(
  deltas: ReadonlyArray<{ itemId: string }>,
): boolean {
  const seen = new Set<string>();
  for (const d of deltas) {
    if (seen.has(d.itemId)) return false;
    seen.add(d.itemId);
  }
  return true;
}

const coreCompletionShape = {
  kind: z.literal("core_completion"),
  binX: BinIndexSchema,
  binY: BinIndexSchema,
  topMatchCandidateId: CandidateSlugSchema.nullable(),
  questionDeltas: z
    .array(QuestionDeltaSchema)
    .min(1)
    .max(40)
    .refine(hasUniqueItemIds, "Duplicate itemId in questionDeltas"),
};

const deepenDeltaShape = {
  kind: z.literal("deepen_delta"),
  oldBinX: BinIndexSchema,
  oldBinY: BinIndexSchema,
  newBinX: BinIndexSchema,
  newBinY: BinIndexSchema,
  oldTopMatchCandidateId: CandidateSlugSchema.nullable(),
  newTopMatchCandidateId: CandidateSlugSchema.nullable(),
  questionDeltas: z
    .array(QuestionDeltaSchema)
    .min(0)
    .max(25)
    .refine(hasUniqueItemIds, "Duplicate itemId in questionDeltas"),
};

const RecaptchaTokenSchema = z.string().trim().min(1).max(4096);

const StrictQuizStatsPostSchema = z.discriminatedUnion("kind", [
  z.object(coreCompletionShape).strict(),
  z.object(deepenDeltaShape).strict(),
]);

const RecaptchaEnabledQuizStatsPostSchema = z.discriminatedUnion("kind", [
  z
    .object({
      ...coreCompletionShape,
      recaptchaToken: RecaptchaTokenSchema.optional(),
    })
    .strict(),
  z
    .object({
      ...deepenDeltaShape,
      recaptchaToken: RecaptchaTokenSchema.optional(),
    })
    .strict(),
]);

const SAMPLE_DISCLAIMER = {
  fr: "Échantillon web volontaire\u202F: ces agrégats reflètent uniquement les internautes ayant complété ce questionnaire, et ne constituent en aucun cas un sondage représentatif de l’électorat français.",
  en: "Opt-in web sample: these aggregates reflect only visitors who chose to complete this questionnaire and are in no way a representative poll of the French electorate.",
};

const PRIVACY_NOTE = {
  fr: "Conformité CNIL et RGPD (art. 9)\u202F: zéro cookie, zéro adresse IP enregistrée, zéro identifiant de session. Seuls des compteurs agrégés anonymes sont conservés et publiés à partir de 25 participations.",
  en: "CNIL & GDPR Art. 9 compliance: zero cookies, zero IP logging, zero session identifiers. Only anonymous aggregate counters are stored and published once 25 completions are reached.",
};

const PRIVACY_HEADERS: Record<string, string> = {
  "Cache-Control": "no-store, max-age=0",
  "X-Content-Type-Options": "nosniff",
  "X-Privacy-Policy": "CNIL-Art9-Zero-PII",
};

let cachedUnrankableIds: ReadonlySet<string> | null = null;

/**
 * Candidates below the item-bank coverage threshold never have a rank (D48). Count no first
 * place for them, for example from a page that was open before the v0.3 release. The rest of
 * the payload stays valid, so the request is not rejected.
 */
function rankableCandidateOrNull(candidateId: string | null): string | null {
  if (!cachedUnrankableIds) {
    cachedUnrankableIds = new Set(
      getCorpusData()
        .candidates.filter(
          (c) =>
            c.codedStanceCount < PARTIAL_COVERAGE_THRESHOLD * c.stanceItemsTotal,
        )
        .map((c) => c.id),
    );
  }
  return candidateId !== null && cachedUnrankableIds.has(candidateId)
    ? null
    : candidateId;
}

let cachedCorpusAllowlist: QuizStatsCorpusAllowlist | null = null;

function resolveCorpusAllowlist(): QuizStatsCorpusAllowlist {
  const override = getQuizCorpusAllowlistOverrideForTests();
  if (override) {
    return typeof override === "function" ? override() : override;
  }
  if (!cachedCorpusAllowlist) {
    const corpus = getCorpusData();
    cachedCorpusAllowlist = createQuizStatsCorpusAllowlist(
      corpus.candidates.map((candidate) => candidate.id),
      corpus.quizItems.map((item) => item.id),
    );
  }
  return cachedCorpusAllowlist;
}

function buildPublicSnapshot(
  totals: AggregateTotals,
  backendId: QuizStatsStorageBackendId,
): QuizStatsPublicResponse {
  const thresholdMet = totals.totalCompletions >= MIN_ANON_RESPONDENTS;
  return {
    totalCompletions: totals.totalCompletions,
    threshold: MIN_ANON_RESPONDENTS,
    thresholdMet,
    gridBins: DENSITY_GRID_BINS,
    densityGrid: thresholdMet ? totals.densityGrid : null,
    questionHistograms: thresholdMet ? totals.questionHistograms : null,
    // Counts from the v0.2 formula can contain candidates that have no rank now (D48).
    topMatchCounts: thresholdMet
      ? Object.fromEntries(
          Object.entries(totals.topMatchCounts).filter(
            ([id]) => rankableCandidateOrNull(id) !== null,
          ),
        )
      : null,
    disclaimer: SAMPLE_DISCLAIMER,
    privacyNote: PRIVACY_NOTE,
    storageBackend: backendId,
    updatedAt: totals.updatedAt,
  };
}

function sanitizeLogField(value: string, maxLen = 500): string {
  return value.replace(/[\r\n]+/g, " ").trim().slice(0, maxLen);
}

/**
 * Emit a strictly non-PII storage error diagnostic to stderr containing ONLY
 * error name, optional error code, and error message — NEVER request payload,
 * headers, IP address, cookies, or user data.
 */
function logStorageError(method: "GET" | "POST", err: unknown): void {
  let name = "UnknownError";
  let code: string | number | undefined;
  let message = "Non-Error thrown";

  if (err instanceof Error) {
    name = sanitizeLogField(err.name || "Error", 120);
    message = sanitizeLogField(err.message || "(empty message)", 500);
    const maybeCode = (err as Error & { code?: unknown }).code;
    if (typeof maybeCode === "string" || typeof maybeCode === "number") {
      code = maybeCode;
    }
  } else if (typeof err === "object" && err !== null) {
    const rec = err as { name?: unknown; code?: unknown; message?: unknown };
    if (typeof rec.name === "string" && rec.name.trim().length > 0) {
      name = sanitizeLogField(rec.name, 120);
    }
    if (typeof rec.code === "string" || typeof rec.code === "number") {
      code = rec.code;
    }
    if (typeof rec.message === "string" && rec.message.trim().length > 0) {
      message = sanitizeLogField(rec.message, 500);
    }
  }

  const codePart =
    code !== undefined ? ` code=${sanitizeLogField(String(code), 64)}` : "";
  console.error(
    `[quiz-stats] ${method} storage_unavailable: ${name}${codePart}: ${message}`,
  );
}

export async function GET(): Promise<NextResponse> {
  try {
    const store = getQuizStatsStore();
    const totals = await store.readAggregates();
    const body = buildPublicSnapshot(totals, store.backendId);
    return NextResponse.json(body, { status: 200, headers: PRIVACY_HEADERS });
  } catch (err: unknown) {
    logStorageError("GET", err);
    return NextResponse.json(
      {
        error: "storage_unavailable",
        message: "Anonymous aggregate store is temporarily unavailable.",
      },
      { status: 503, headers: PRIVACY_HEADERS },
    );
  }
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  try {
    // 1. Strictly aggregate per-instance burst limiter (zero IP / cookie keying)
    const burstCheck = getQuizBurstLimiter().consume();
    if (!burstCheck.allowed) {
      return NextResponse.json(
        {
          error: "rate_limit_exceeded",
          message:
            "Aggregate submission capacity temporarily reached. Please retry shortly.",
        },
        {
          status: 429,
          headers: {
            ...PRIVACY_HEADERS,
            "Retry-After": String(burstCheck.retryAfterSeconds),
          },
        },
      );
    }

    // 2. Fast-path Content-Length guard (<= 16 KiB)
    if (!isContentLengthWithinLimit(request.headers.get("content-length"))) {
      return NextResponse.json(
        {
          error: "payload_too_large",
          message: `Payload exceeds maximum allowed size (${MAX_QUIZ_STATS_PAYLOAD_BYTES} bytes).`,
        },
        { status: 413, headers: PRIVACY_HEADERS },
      );
    }

    // 3. Authoritative UTF-8 byte-length guard & JSON parsing
    let rawText: string;
    try {
      rawText = await request.text();
    } catch {
      return NextResponse.json(
        { error: "invalid_json", message: "Request body must be valid JSON." },
        { status: 400, headers: PRIVACY_HEADERS },
      );
    }

    if (!checkPayloadSize(rawText).allowed) {
      return NextResponse.json(
        {
          error: "payload_too_large",
          message: `Payload exceeds maximum allowed size (${MAX_QUIZ_STATS_PAYLOAD_BYTES} bytes).`,
        },
        { status: 413, headers: PRIVACY_HEADERS },
      );
    }

    let rawBody: unknown;
    try {
      rawBody = JSON.parse(rawText);
    } catch {
      return NextResponse.json(
        { error: "invalid_json", message: "Request body must be valid JSON." },
        { status: 400, headers: PRIVACY_HEADERS },
      );
    }

    // 4. Strict `.strict()` Zod validation (recaptchaToken accepted ONLY when opt-in enabled)
    const recaptchaEnabled = isRecaptchaEnterpriseEnabled();
    const parsed = recaptchaEnabled
      ? RecaptchaEnabledQuizStatsPostSchema.safeParse(rawBody)
      : StrictQuizStatsPostSchema.safeParse(rawBody);

    if (!parsed.success) {
      return NextResponse.json(
        {
          error: "validation_failed",
          message:
            "Payload rejected by strict zero-PII schema. Only binned coordinates and anonymized counts are accepted.",
          issues: parsed.error.issues.slice(0, 6).map((issue) => ({
            path: issue.path.join("."),
            message: issue.message,
          })),
        },
        { status: 400, headers: PRIVACY_HEADERS },
      );
    }

    // 5. Strict published-corpus allowlist validation (real candidates + quiz items only)
    const allowlistCheck = validateQuizStatsAllowlist(
      parsed.data,
      resolveCorpusAllowlist(),
    );
    if (!allowlistCheck.valid) {
      return NextResponse.json(
        {
          error: allowlistCheck.error ?? "unknown_quiz_item_id",
          message:
            "Payload references candidate or quiz item IDs outside the published corpus allowlist.",
          issues: allowlistCheck.issues.slice(0, 6),
        },
        { status: 400, headers: PRIVACY_HEADERS },
      );
    }

    // 6. Stricter separate per-instance burst limiter for `deepen_delta` writes
    //    (limits unauthenticated counter-decrement vandalism; zero IP/cookie keying)
    if (parsed.data.kind === "deepen_delta") {
      const deepenBurstCheck = getQuizDeepenBurstLimiter().consume();
      if (!deepenBurstCheck.allowed) {
        return NextResponse.json(
          {
            error: "deepen_rate_limit_exceeded",
            message:
              "Aggregate deepen-delta capacity temporarily reached. Please retry shortly.",
          },
          {
            status: 429,
            headers: {
              ...PRIVACY_HEADERS,
              "Retry-After": String(deepenBurstCheck.retryAfterSeconds),
            },
          },
        );
      }
    }

    // 7. Optional opt-in invisible reCAPTCHA Enterprise check (disabled by default)
    if (recaptchaEnabled) {
      const token =
        "recaptchaToken" in parsed.data &&
        typeof parsed.data.recaptchaToken === "string"
          ? parsed.data.recaptchaToken
          : undefined;
      const verification = await verifyOptionalRecaptcha(token);
      if (!verification.ok) {
        const status =
          verification.reason === "service_unavailable" ? 503 : 403;
        return NextResponse.json(
          {
            error: "recaptcha_verification_failed",
            reason: verification.reason ?? "invalid_token",
            message: "Bot-protection verification failed.",
          },
          { status, headers: PRIVACY_HEADERS },
        );
      }
    }

    // 8. Persist strictly stripped aggregate delta (never passes recaptchaToken or extra fields)
    try {
      const store = getQuizStatsStore();
      let applied = true;

      if (parsed.data.kind === "core_completion") {
        const cleanPayload: CoreCompletionPayload = {
          kind: "core_completion",
          binX: parsed.data.binX,
          binY: parsed.data.binY,
          topMatchCandidateId: rankableCandidateOrNull(
            parsed.data.topMatchCandidateId,
          ),
          questionDeltas: parsed.data.questionDeltas,
        };
        await store.recordCoreCompletion(cleanPayload);
      } else {
        const cleanPayload: DeepenDeltaPayload = {
          kind: "deepen_delta",
          oldBinX: parsed.data.oldBinX,
          oldBinY: parsed.data.oldBinY,
          newBinX: parsed.data.newBinX,
          newBinY: parsed.data.newBinY,
          oldTopMatchCandidateId: parsed.data.oldTopMatchCandidateId,
          newTopMatchCandidateId: rankableCandidateOrNull(
            parsed.data.newTopMatchCandidateId,
          ),
          questionDeltas: parsed.data.questionDeltas,
        };
        const result = await store.recordDeepenDelta(cleanPayload);
        applied = result.applied;
      }

      const totals = await store.readAggregates();
      const snapshot = buildPublicSnapshot(totals, store.backendId);

      return NextResponse.json(
        {
          accepted: true,
          applied,
          ...snapshot,
        },
        { status: 200, headers: PRIVACY_HEADERS },
      );
    } catch (err: unknown) {
      logStorageError("POST", err);
      return NextResponse.json(
        {
          error: "storage_unavailable",
          message: "Anonymous aggregate store is temporarily unavailable.",
        },
        { status: 503, headers: PRIVACY_HEADERS },
      );
    }
  } catch {
    return NextResponse.json(
      {
        error: "internal_error",
        message:
          "Unexpected server error while processing anonymous quiz statistics.",
      },
      { status: 500, headers: PRIVACY_HEADERS },
    );
  }
}
