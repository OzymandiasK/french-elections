import { DENSITY_GRID_BINS } from "@/lib/math";

/**
 * Sharded Quiz Statistics Store (political opinions are GDPR Art. 9 data).
 *
 * ## What this store writes
 * - **Counts only:** total completions, 20x20 binned `(X, Y)` coordinate grid counts,
 *   candidate top-match counts, per-question Likert/skip/priority2x counts, and the time
 *   of the last write of each shard (`updatedAt`).
 * - **No respondent IDs:** this store writes no cookie, session token, IP address or
 *   User-Agent.
 * - **Limit:** counts are not always anonymous. One completion writes its summary and its
 *   answers to the same shard index. A shard with one completion contains the answers of one
 *   person and their time. The Cloud Run request log keeps an IP address and a time for
 *   30 days. Do not promise anonymity in the text of the site.
 * - **Zero double-counting on Deepen Precision:** `recordDeepenDelta` shifts a
 *   respondent's binned grid cell and/or top-match candidate atomically via
 *   `+1`/`-1` deltas and appends newly answered deepen questions without ever
 *   incrementing `completions`.
 *
 * ## Phase 3 GCP Firestore Native (`europe-west9` Paris) Sharded Schema
 * Distributed across `SHARD_COUNT = 10` shard documents (`0`..`9`) to eliminate
 * 1-write/sec single-document contention during viral TV-debate spikes while
 * minimizing read costs via a configurable server-side read cache (default 45s,
 * clamped to 5s..60s) with single-flight promise deduplication:
 *
 * 1. `stats/global_summary/shards/{0..9}`:
 *    ```json
 *    {
 *      "completions": 42,
 *      "grid": {
 *        "10_12": 5,
 *        "7_14": 2
 *      },
 *      "topMatch": {
 *        "candidate-slug": 11
 *      },
 *      "updatedAt": "<Firestore Timestamp (FieldValue.serverTimestamp())>"
 *    }
 *    ```
 *    - `grid` is a flat map keyed by `"${y}_${x}"` (Firestore forbids nested arrays).
 *    - Every mutation uses `WriteBatch.set(ref, payload, { merge: true })` with
 *      `FieldValue.increment(1)` / `FieldValue.increment(-1)` so uninitialized
 *      shards succeed atomically on first write.
 *
 * 2. `stats/question_histograms/shards/{0..9}`:
 *    ```json
 *    {
 *      "questions": {
 *        "core-01": {
 *          "m1": 4,
 *          "m05": 8,
 *          "z0": 3,
 *          "p05": 12,
 *          "p1": 10,
 *          "skip": 2,
 *          "priority2x": 9,
 *          "total": 39
 *        }
 *      },
 *      "updatedAt": "<Firestore Timestamp (FieldValue.serverTimestamp())>"
 *    }
 *    ```
 *    - Likert buckets are persisted under **dot-safe field keys** (`m1`, `m05`,
 *      `z0`, `p05`, `p1`, `skip`, `priority2x`, `total`) so Firestore field-path
 *      dot notation NEVER splits `"-0.5"` or `"0.5"` into unintended nested maps.
 *    - On read, dot-safe keys are mapped cleanly back to the public API keys
 *      `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` and all merged counters are
 *      clamped at `>= 0`.
 */

export const SHARD_COUNT = 10;
export const DEFAULT_CACHE_TTL_MS = 45_000;
export const MIN_CACHE_TTL_MS = 5_000;
export const MAX_CACHE_TTL_MS = 60_000;

export const SUMMARY_SHARDS_COLLECTION_PATH = "stats/global_summary/shards";
export const HISTOGRAM_SHARDS_COLLECTION_PATH =
  "stats/question_histograms/shards";

export type LikertBucketKey = "-1" | "-0.5" | "0" | "0.5" | "1" | "skip";

export type FirestoreLikertFieldKey =
  | "m1"
  | "m05"
  | "z0"
  | "p05"
  | "p1"
  | "skip";

export const LIKERT_BUCKET_KEYS: readonly LikertBucketKey[] = [
  "-1",
  "-0.5",
  "0",
  "0.5",
  "1",
  "skip",
] as const;

export const FIRESTORE_LIKERT_KEY_MAP: Readonly<
  Record<LikertBucketKey, FirestoreLikertFieldKey>
> = {
  "-1": "m1",
  "-0.5": "m05",
  "0": "z0",
  "0.5": "p05",
  "1": "p1",
  skip: "skip",
};

export const FIRESTORE_TO_LIKERT_KEY_MAP: Readonly<
  Record<FirestoreLikertFieldKey, LikertBucketKey>
> = {
  m1: "-1",
  m05: "-0.5",
  z0: "0",
  p05: "0.5",
  p1: "1",
  skip: "skip",
};

export const FIRESTORE_LIKERT_FIELD_KEYS: readonly FirestoreLikertFieldKey[] = [
  "m1",
  "m05",
  "z0",
  "p05",
  "p1",
  "skip",
] as const;

export function toFirestoreLikertKey(
  bucket: LikertBucketKey,
): FirestoreLikertFieldKey {
  return FIRESTORE_LIKERT_KEY_MAP[bucket];
}

export function fromFirestoreLikertKey(
  fieldKey: FirestoreLikertFieldKey,
): LikertBucketKey {
  return FIRESTORE_TO_LIKERT_KEY_MAP[fieldKey];
}

export function gridCellKey(binX: number, binY: number): string {
  return `${binY}_${binX}`;
}

const GRID_CELL_KEY_RE = /^(\d+)_(\d+)$/;

export function parseGridCellKey(
  key: string,
): { binX: number; binY: number } | null {
  const match = GRID_CELL_KEY_RE.exec(key);
  if (!match) return null;
  const binY = Number.parseInt(match[1] ?? "", 10);
  const binX = Number.parseInt(match[2] ?? "", 10);
  if (
    !Number.isInteger(binX) ||
    !Number.isInteger(binY) ||
    binX < 0 ||
    binX >= DENSITY_GRID_BINS ||
    binY < 0 ||
    binY >= DENSITY_GRID_BINS
  ) {
    return null;
  }
  return { binX, binY };
}

export interface QuestionHistogramBucket {
  "-1": number;
  "-0.5": number;
  "0": number;
  "0.5": number;
  "1": number;
  skip: number;
  priority2x: number;
  total: number;
}

export interface QuestionDelta {
  itemId: string;
  bucket: LikertBucketKey;
  priority2x: boolean;
}

export interface CoreCompletionPayload {
  kind: "core_completion";
  binX: number;
  binY: number;
  topMatchCandidateId: string | null;
  questionDeltas: QuestionDelta[];
}

export interface DeepenDeltaPayload {
  kind: "deepen_delta";
  oldBinX: number;
  oldBinY: number;
  newBinX: number;
  newBinY: number;
  oldTopMatchCandidateId: string | null;
  newTopMatchCandidateId: string | null;
  questionDeltas: QuestionDelta[];
}

export interface AggregateTotals {
  totalCompletions: number;
  densityGrid: number[][];
  questionHistograms: Record<string, QuestionHistogramBucket>;
  topMatchCounts: Record<string, number>;
  updatedAt: string;
}

export type QuizStatsBackendKind = "memory" | "firestore";
export type QuizStatsStorageBackendId = "memory_sharded" | "firestore_sharded";

/**
 * Storage contract for the quiz counters.
 */
export interface QuizStatsStoreAdapter {
  readonly backendId: QuizStatsStorageBackendId;
  readAggregates(): Promise<AggregateTotals>;
  recordCoreCompletion(payload: CoreCompletionPayload): Promise<void>;
  recordDeepenDelta(payload: DeepenDeltaPayload): Promise<{ applied: boolean }>;
}

// ---------------------------------------------------------------------------
// Configuration Resolvers
// ---------------------------------------------------------------------------

/**
 * Parse and clamp `QUIZ_STATS_CACHE_TTL_MS` into `[5000, 60000]` ms (default `45000`).
 */
export function resolveCacheTtlMs(
  rawValue: string | undefined = process.env.QUIZ_STATS_CACHE_TTL_MS,
): number {
  if (!rawValue || rawValue.trim() === "") {
    return DEFAULT_CACHE_TTL_MS;
  }
  const parsed = Number.parseInt(rawValue.trim(), 10);
  if (!Number.isFinite(parsed)) {
    return DEFAULT_CACHE_TTL_MS;
  }
  return Math.max(MIN_CACHE_TTL_MS, Math.min(MAX_CACHE_TTL_MS, parsed));
}

/**
 * Resolve which storage backend should be active from environment variables.
 *
 * Precedence:
 * 1. `QUIZ_STATS_BACKEND === "memory"` -> always `"memory"` (safe for local dev,
 *    tests, and local Docker smoke runs).
 * 2. `QUIZ_STATS_BACKEND === "firestore"` -> `"firestore"`.
 * 3. Unset `QUIZ_STATS_BACKEND` with `FIRESTORE_PROJECT_ID` or `K_SERVICE`
 *    (Cloud Run runtime env var) present -> `"firestore"`.
 * 4. Otherwise -> `"memory"` (zero GCP credentials needed for `next build` or local dev).
 */
export function resolveQuizStatsBackend(
  env: NodeJS.ProcessEnv = process.env,
): QuizStatsBackendKind {
  const explicit = env.QUIZ_STATS_BACKEND?.trim().toLowerCase();
  if (explicit === "memory") return "memory";
  if (explicit === "firestore") return "firestore";
  if (env.FIRESTORE_PROJECT_ID?.trim() || env.K_SERVICE?.trim()) {
    return "firestore";
  }
  return "memory";
}

// ---------------------------------------------------------------------------
// Shared Aggregate Construction Helpers
// ---------------------------------------------------------------------------

export function createZeroGrid(): number[][] {
  return Array.from({ length: DENSITY_GRID_BINS }, () =>
    Array.from({ length: DENSITY_GRID_BINS }, () => 0),
  );
}

export function createEmptyQuestionBucket(): QuestionHistogramBucket {
  return {
    "-1": 0,
    "-0.5": 0,
    "0": 0,
    "0.5": 0,
    "1": 0,
    skip: 0,
    priority2x: 0,
    total: 0,
  };
}

function asFiniteNumber(value: unknown): number {
  return typeof value === "number" && Number.isFinite(value) ? value : 0;
}

function asPlainRecord(value: unknown): Record<string, unknown> | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) {
    return null;
  }
  return value as Record<string, unknown>;
}

function extractTimestampMs(value: unknown): number | null {
  if (value instanceof Date) {
    const ms = value.getTime();
    return Number.isFinite(ms) ? ms : null;
  }
  if (typeof value === "string") {
    const ms = Date.parse(value);
    return Number.isFinite(ms) ? ms : null;
  }
  if (typeof value === "object" && value !== null) {
    const maybeTimestamp = value as {
      toDate?: () => Date;
      toMillis?: () => number;
      _seconds?: number;
      seconds?: number;
    };
    if (typeof maybeTimestamp.toMillis === "function") {
      const ms = maybeTimestamp.toMillis();
      return Number.isFinite(ms) ? ms : null;
    }
    if (typeof maybeTimestamp.toDate === "function") {
      const ms = maybeTimestamp.toDate().getTime();
      return Number.isFinite(ms) ? ms : null;
    }
    const seconds =
      typeof maybeTimestamp._seconds === "number"
        ? maybeTimestamp._seconds
        : typeof maybeTimestamp.seconds === "number"
          ? maybeTimestamp.seconds
          : null;
    if (seconds !== null && Number.isFinite(seconds)) {
      return seconds * 1000;
    }
  }
  return null;
}

// ---------------------------------------------------------------------------
// In-Memory Sharded Aggregate Store (Local Dev / Test Default)
// ---------------------------------------------------------------------------

interface MemoryShard {
  completions: number;
  grid: number[][];
  topMatch: Record<string, number>;
  questions: Record<string, QuestionHistogramBucket>;
}

function createEmptyMemoryShard(): MemoryShard {
  return {
    completions: 0,
    grid: createZeroGrid(),
    topMatch: {},
    questions: {},
  };
}

export interface InMemoryStoreOptions {
  shardCount?: number;
  cacheTtlMs?: number;
  now?: () => number;
  pickShardIndex?: (shardCount: number) => number;
}

/**
 * In-memory 10-shard aggregate store mirroring the Firestore Native shard layout
 * for zero-credential local development, `next build`, and offline tests.
 */
export class InMemoryShardedQuizStatsStore implements QuizStatsStoreAdapter {
  readonly backendId = "memory_sharded" as const;
  private readonly shards: MemoryShard[];
  private readonly cacheTtlMs: number;
  private readonly now: () => number;
  private readonly pickShardIndexFn: (shardCount: number) => number;
  private updatedAt: string;
  private cachedTotals: AggregateTotals | null = null;
  private cacheExpiresAt = 0;
  private cacheGeneration = 0;
  private inFlightRead: Promise<AggregateTotals> | null = null;

  constructor(options: InMemoryStoreOptions = {}) {
    const shardCount = Math.max(1, options.shardCount ?? SHARD_COUNT);
    this.shards = Array.from({ length: shardCount }, () =>
      createEmptyMemoryShard(),
    );
    this.cacheTtlMs = options.cacheTtlMs ?? resolveCacheTtlMs();
    this.now = options.now ?? (() => Date.now());
    this.pickShardIndexFn =
      options.pickShardIndex ?? ((count) => Math.floor(Math.random() * count));
    this.updatedAt = new Date(this.now()).toISOString();
  }

  private pickShard(): MemoryShard {
    const rawIdx = this.pickShardIndexFn(this.shards.length);
    const idx =
      ((rawIdx % this.shards.length) + this.shards.length) % this.shards.length;
    return this.shards[idx] ?? this.shards[0]!;
  }

  private invalidateCache(): void {
    this.cacheGeneration += 1;
    this.cachedTotals = null;
    this.cacheExpiresAt = 0;
    this.inFlightRead = null;
    this.updatedAt = new Date(this.now()).toISOString();
  }

  private getCurrentCompletions(): number {
    let total = 0;
    for (const shard of this.shards) {
      total += shard.completions;
    }
    return total;
  }

  async readAggregates(): Promise<AggregateTotals> {
    const currentNow = this.now();
    if (this.cachedTotals && currentNow < this.cacheExpiresAt) {
      return this.cachedTotals;
    }
    if (this.inFlightRead) {
      return this.inFlightRead;
    }

    const generation = this.cacheGeneration;
    const readPromise = Promise.resolve().then(() => {
      let totalCompletions = 0;
      const densityGrid = createZeroGrid();
      const rawTopMatch: Record<string, number> = {};
      const questionHistograms: Record<string, QuestionHistogramBucket> = {};

      for (const shard of this.shards) {
        totalCompletions += shard.completions;

        for (let y = 0; y < DENSITY_GRID_BINS; y += 1) {
          const shardRow = shard.grid[y];
          const targetRow = densityGrid[y];
          if (!shardRow || !targetRow) continue;
          for (let x = 0; x < DENSITY_GRID_BINS; x += 1) {
            targetRow[x] = (targetRow[x] ?? 0) + (shardRow[x] ?? 0);
          }
        }

        for (const [candId, count] of Object.entries(shard.topMatch)) {
          rawTopMatch[candId] = (rawTopMatch[candId] ?? 0) + count;
        }

        for (const [itemId, qBucket] of Object.entries(shard.questions)) {
          let agg = questionHistograms[itemId];
          if (!agg) {
            agg = createEmptyQuestionBucket();
            questionHistograms[itemId] = agg;
          }
          for (const key of LIKERT_BUCKET_KEYS) {
            agg[key] += qBucket[key];
          }
          agg.priority2x += qBucket.priority2x;
          agg.total += qBucket.total;
        }
      }

      // Clamp merged shard deltas at >= 0 to guarantee non-negative public distributions
      for (let y = 0; y < DENSITY_GRID_BINS; y += 1) {
        const row = densityGrid[y];
        if (!row) continue;
        for (let x = 0; x < DENSITY_GRID_BINS; x += 1) {
          row[x] = Math.max(0, row[x] ?? 0);
        }
      }

      const topMatchCounts: Record<string, number> = {};
      for (const [candId, count] of Object.entries(rawTopMatch)) {
        const clamped = Math.max(0, count);
        if (clamped > 0) {
          topMatchCounts[candId] = clamped;
        }
      }

      for (const bucket of Object.values(questionHistograms)) {
        for (const key of LIKERT_BUCKET_KEYS) {
          bucket[key] = Math.max(0, bucket[key]);
        }
        bucket.priority2x = Math.max(0, bucket.priority2x);
        bucket.total = Math.max(0, bucket.total);
      }

      const snapshot: AggregateTotals = {
        totalCompletions: Math.max(0, totalCompletions),
        densityGrid,
        questionHistograms,
        topMatchCounts,
        updatedAt: this.updatedAt,
      };

      if (this.cacheGeneration === generation) {
        this.cachedTotals = snapshot;
        this.cacheExpiresAt = this.now() + this.cacheTtlMs;
        this.inFlightRead = null;
      }
      return snapshot;
    });

    this.inFlightRead = readPromise;
    return readPromise;
  }

  async recordCoreCompletion(payload: CoreCompletionPayload): Promise<void> {
    const shard = this.pickShard();
    shard.completions += 1;

    const row = shard.grid[payload.binY];
    if (row) {
      row[payload.binX] = (row[payload.binX] ?? 0) + 1;
    }

    if (payload.topMatchCandidateId) {
      shard.topMatch[payload.topMatchCandidateId] =
        (shard.topMatch[payload.topMatchCandidateId] ?? 0) + 1;
    }

    for (const delta of payload.questionDeltas) {
      let bucket = shard.questions[delta.itemId];
      if (!bucket) {
        bucket = createEmptyQuestionBucket();
        shard.questions[delta.itemId] = bucket;
      }
      bucket[delta.bucket] += 1;
      if (delta.priority2x) {
        bucket.priority2x += 1;
      }
      bucket.total += 1;
    }

    this.invalidateCache();
  }

  async recordDeepenDelta(
    payload: DeepenDeltaPayload,
  ): Promise<{ applied: boolean }> {
    // Guard against decrementing an empty store (e.g., after an ephemeral restart)
    if (this.getCurrentCompletions() <= 0) {
      return { applied: false };
    }

    const shard = this.pickShard();

    if (
      payload.oldBinX !== payload.newBinX ||
      payload.oldBinY !== payload.newBinY
    ) {
      const oldRow = shard.grid[payload.oldBinY];
      if (oldRow) {
        oldRow[payload.oldBinX] = (oldRow[payload.oldBinX] ?? 0) - 1;
      }
      const newRow = shard.grid[payload.newBinY];
      if (newRow) {
        newRow[payload.newBinX] = (newRow[payload.newBinX] ?? 0) + 1;
      }
    }

    if (payload.oldTopMatchCandidateId !== payload.newTopMatchCandidateId) {
      if (payload.oldTopMatchCandidateId) {
        shard.topMatch[payload.oldTopMatchCandidateId] =
          (shard.topMatch[payload.oldTopMatchCandidateId] ?? 0) - 1;
      }
      if (payload.newTopMatchCandidateId) {
        shard.topMatch[payload.newTopMatchCandidateId] =
          (shard.topMatch[payload.newTopMatchCandidateId] ?? 0) + 1;
      }
    }

    for (const delta of payload.questionDeltas) {
      let bucket = shard.questions[delta.itemId];
      if (!bucket) {
        bucket = createEmptyQuestionBucket();
        shard.questions[delta.itemId] = bucket;
      }
      bucket[delta.bucket] += 1;
      if (delta.priority2x) {
        bucket.priority2x += 1;
      }
      bucket.total += 1;
    }

    // totalCompletions intentionally NOT incremented: zero double-counting
    this.invalidateCache();
    return { applied: true };
  }
}

// ---------------------------------------------------------------------------
// Firestore Native Sharded Aggregate Store (Phase 3 GCP Production)
// ---------------------------------------------------------------------------

/**
 * Minimal structural Firestore client contract so production code wraps
 * `@google-cloud/firestore` cleanly while unit tests inject deterministic mocks
 * with zero network calls or GCP credentials.
 */
export interface FirestoreDocumentRefLike {
  readonly path: string;
}

export interface FirestoreDocumentSnapshotLike {
  readonly exists: boolean;
  data(): Record<string, unknown> | undefined;
}

export interface FirestoreWriteBatchLike {
  set(
    ref: FirestoreDocumentRefLike,
    data: Record<string, unknown>,
    options: { merge: true },
  ): unknown;
  commit(): Promise<unknown>;
}

export interface FirestoreFieldValueLike {
  increment(delta: number): unknown;
  serverTimestamp(): unknown;
}

export interface FirestoreClientLike {
  readonly fieldValue: FirestoreFieldValueLike;
  doc(path: string): FirestoreDocumentRefLike;
  batch(): FirestoreWriteBatchLike;
  getAll(
    ...refs: FirestoreDocumentRefLike[]
  ): Promise<FirestoreDocumentSnapshotLike[]>;
}

export interface FirestoreStoreOptions {
  /** Optional injected client (used by unit tests or custom bindings). */
  client?: FirestoreClientLike;
  /** Optional lazy client factory (defaults to ADC-backed `@google-cloud/firestore`). */
  clientFactory?: () => Promise<FirestoreClientLike>;
  /** Number of shards per hot aggregate collection (default 10). */
  shardCount?: number;
  /** Server-side read cache TTL in ms (default 45_000, clamped 5_000..60_000). */
  cacheTtlMs?: number;
  /** Clock function for deterministic cache-TTL testing. */
  now?: () => number;
  /** Shard selector function for deterministic shard-routing testing. */
  pickShardIndex?: (shardCount: number) => number;
}

export interface FirestoreSdkSettings {
  databaseId?: string;
  projectId?: string;
}

export interface FirestoreSdkWriteBatchLike {
  set(
    ref: FirestoreDocumentRefLike,
    data: Record<string, unknown>,
    options: { merge: true },
  ): unknown;
  commit(): Promise<unknown>;
}

export interface FirestoreSdkInstanceLike {
  doc(path: string): FirestoreDocumentRefLike;
  batch(): FirestoreSdkWriteBatchLike;
  getAll(
    ...refs: FirestoreDocumentRefLike[]
  ): Promise<FirestoreDocumentSnapshotLike[]>;
}

export type FirestoreConstructorLike = new (
  settings?: FirestoreSdkSettings,
) => FirestoreSdkInstanceLike;

export interface ResolvedFirestoreExports {
  Firestore: FirestoreConstructorLike;
  FieldValue: FirestoreFieldValueLike;
}

interface FirestoreModuleCandidate {
  Firestore?: unknown;
  FieldValue?: unknown;
  default?: unknown;
}

function isObjectOrFunction(value: unknown): value is FirestoreModuleCandidate {
  return (
    (typeof value === "object" && value !== null) || typeof value === "function"
  );
}

/**
 * Safely unwrap `Firestore` and `FieldValue` from `await import("@google-cloud/firestore")`
 * across both ESM named-export loaders (Node / `tsx`) and Next.js 15 webpack
 * CJS-function interop bundles.
 *
 * `@google-cloud/firestore` sets `module.exports = Firestore` (a constructor
 * function with `.Firestore` and `.FieldValue` attached, and no `__esModule`
 * marker). Next.js 15 webpack's `createFakeNamespaceObject` only copies named
 * properties when `typeof mod === "object"`, producing `{ default: Firestore }`
 * with top-level `Firestore` and `FieldValue` set to `undefined`.
 */
export function resolveFirestoreExports(
  firestoreMod: unknown,
): ResolvedFirestoreExports {
  const mod = isObjectOrFunction(firestoreMod) ? firestoreMod : undefined;
  const cjsDefault =
    mod && isObjectOrFunction(mod.default) ? mod.default : undefined;

  const rawFirestore =
    mod?.Firestore ??
    cjsDefault?.Firestore ??
    (typeof cjsDefault === "function"
      ? cjsDefault
      : typeof mod === "function"
        ? mod
        : undefined);

  const rawFieldValue = mod?.FieldValue ?? cjsDefault?.FieldValue;

  if (typeof rawFirestore !== "function") {
    throw new Error(
      "Failed to resolve Firestore constructor from @google-cloud/firestore module.",
    );
  }

  if (
    !isObjectOrFunction(rawFieldValue) ||
    typeof (rawFieldValue as Partial<FirestoreFieldValueLike>).increment !==
      "function" ||
    typeof (rawFieldValue as Partial<FirestoreFieldValueLike>)
      .serverTimestamp !== "function"
  ) {
    throw new Error(
      "Failed to resolve FieldValue (increment/serverTimestamp) from @google-cloud/firestore module.",
    );
  }

  return {
    Firestore: rawFirestore as FirestoreConstructorLike,
    FieldValue: rawFieldValue as FirestoreFieldValueLike,
  };
}

/**
 * Lazily construct a real `@google-cloud/firestore` client configured for:
 * - Cloud Run Application Default Credentials (ADC) in `europe-west9`
 * - Optional `FIRESTORE_PROJECT_ID` / `GOOGLE_CLOUD_PROJECT`
 * - Optional `FIRESTORE_DATABASE_ID` (defaults to `"(default)"`)
 * - Optional `FIRESTORE_EMULATOR_HOST` (honored automatically by `@google-cloud/firestore`)
 */
export async function createFirestoreClientFromEnv(
  env: NodeJS.ProcessEnv = process.env,
  loadFirestoreModule?: () => Promise<unknown>,
): Promise<FirestoreClientLike> {
  const firestoreMod = loadFirestoreModule
    ? await loadFirestoreModule()
    : await import("@google-cloud/firestore");
  const { Firestore, FieldValue } = resolveFirestoreExports(firestoreMod);

  const databaseId = env.FIRESTORE_DATABASE_ID?.trim() || "(default)";
  const projectId =
    env.FIRESTORE_PROJECT_ID?.trim() ||
    env.GOOGLE_CLOUD_PROJECT?.trim() ||
    (env.FIRESTORE_EMULATOR_HOST?.trim() ? "demo-french-elections" : undefined);

  const settings: FirestoreSdkSettings = {
    databaseId,
  };
  if (projectId) {
    settings.projectId = projectId;
  }

  const db = new Firestore(settings);

  return {
    fieldValue: {
      increment: (delta: number) => FieldValue.increment(delta),
      serverTimestamp: () => FieldValue.serverTimestamp(),
    },
    doc: (path: string) => db.doc(path),
    batch: () => {
      const writeBatch = db.batch();
      return {
        set: (ref, data, options) => {
          writeBatch.set(ref, data, options);
          return writeBatch;
        },
        commit: () => writeBatch.commit(),
      };
    },
    getAll: async (...refs) => {
      const snapshots = await db.getAll(...refs);
      return snapshots;
    },
  };
}

/**
 * Production GCP Firestore Native sharded counter store.
 *
 * Writes atomically update one random shard in `stats/global_summary/shards/{0..9}`
 * and `stats/question_histograms/shards/{0..9}` inside a single `WriteBatch`
 * using `set(..., { merge: true })` and `FieldValue.increment(...)`.
 *
 * Reads batch-fetch all 20 shard documents in one `getAll(...)` RPC, merge and
 * clamp counters at `>= 0`, and serve concurrent GET requests through a
 * single-flight server-side cache (default 45s TTL) invalidated on local writes.
 */
export class FirestoreShardedQuizStatsStore implements QuizStatsStoreAdapter {
  readonly backendId = "firestore_sharded" as const;
  private readonly shardCount: number;
  private readonly cacheTtlMs: number;
  private readonly now: () => number;
  private readonly pickShardIndexFn: (shardCount: number) => number;
  private readonly clientFactory: () => Promise<FirestoreClientLike>;
  private resolvedClient: FirestoreClientLike | null = null;
  private clientPromise: Promise<FirestoreClientLike> | null = null;

  private cachedTotals: AggregateTotals | null = null;
  private cacheExpiresAt = 0;
  private cacheGeneration = 0;
  private inFlightRead: Promise<AggregateTotals> | null = null;

  constructor(options: FirestoreStoreOptions = {}) {
    this.shardCount = Math.max(1, options.shardCount ?? SHARD_COUNT);
    this.cacheTtlMs = options.cacheTtlMs ?? resolveCacheTtlMs();
    this.now = options.now ?? (() => Date.now());
    this.pickShardIndexFn =
      options.pickShardIndex ?? ((count) => Math.floor(Math.random() * count));
    if (options.client) {
      this.resolvedClient = options.client;
      this.clientFactory = async () => options.client!;
    } else {
      this.clientFactory =
        options.clientFactory ?? (() => createFirestoreClientFromEnv());
    }
  }

  private async getClient(): Promise<FirestoreClientLike> {
    if (this.resolvedClient) {
      return this.resolvedClient;
    }
    if (!this.clientPromise) {
      this.clientPromise = this.clientFactory()
        .then((client) => {
          this.resolvedClient = client;
          return client;
        })
        .catch((err: unknown) => {
          this.clientPromise = null;
          throw err;
        });
    }
    return this.clientPromise;
  }

  private pickShardIndex(): number {
    const rawIdx = this.pickShardIndexFn(this.shardCount);
    return ((rawIdx % this.shardCount) + this.shardCount) % this.shardCount;
  }

  private summaryShardPath(shardIndex: number): string {
    return `${SUMMARY_SHARDS_COLLECTION_PATH}/${shardIndex}`;
  }

  private histogramShardPath(shardIndex: number): string {
    return `${HISTOGRAM_SHARDS_COLLECTION_PATH}/${shardIndex}`;
  }

  private invalidateCache(): void {
    this.cacheGeneration += 1;
    this.cachedTotals = null;
    this.cacheExpiresAt = 0;
    this.inFlightRead = null;
  }

  private buildQuestionsIncrementMap(
    client: FirestoreClientLike,
    questionDeltas: readonly QuestionDelta[],
  ): Record<string, Record<string, unknown>> {
    const questionsMap: Record<string, Record<string, unknown>> = {};
    for (const delta of questionDeltas) {
      const safeBucketField = toFirestoreLikertKey(delta.bucket);
      const itemUpdate: Record<string, unknown> = {
        [safeBucketField]: client.fieldValue.increment(1),
        total: client.fieldValue.increment(1),
      };
      if (delta.priority2x) {
        itemUpdate.priority2x = client.fieldValue.increment(1);
      }
      questionsMap[delta.itemId] = itemUpdate;
    }
    return questionsMap;
  }

  async readAggregates(): Promise<AggregateTotals> {
    const currentNow = this.now();
    if (this.cachedTotals && currentNow < this.cacheExpiresAt) {
      return this.cachedTotals;
    }
    if (this.inFlightRead) {
      return this.inFlightRead;
    }

    const generation = this.cacheGeneration;
    const readPromise = this.fetchAndMergeShards()
      .then((snapshot) => {
        if (this.cacheGeneration === generation) {
          this.cachedTotals = snapshot;
          this.cacheExpiresAt = this.now() + this.cacheTtlMs;
          this.inFlightRead = null;
        }
        return snapshot;
      })
      .catch((err: unknown) => {
        if (this.cacheGeneration === generation) {
          this.inFlightRead = null;
        }
        throw err;
      });

    this.inFlightRead = readPromise;
    return readPromise;
  }

  private async fetchAndMergeShards(): Promise<AggregateTotals> {
    const client = await this.getClient();

    const summaryRefs: FirestoreDocumentRefLike[] = [];
    const histogramRefs: FirestoreDocumentRefLike[] = [];
    for (let i = 0; i < this.shardCount; i += 1) {
      summaryRefs.push(client.doc(this.summaryShardPath(i)));
      histogramRefs.push(client.doc(this.histogramShardPath(i)));
    }

    const allSnapshots = await client.getAll(...summaryRefs, ...histogramRefs);
    const summarySnapshots = allSnapshots.slice(0, this.shardCount);
    const histogramSnapshots = allSnapshots.slice(this.shardCount);

    let totalCompletions = 0;
    const densityGrid = createZeroGrid();
    const rawTopMatch: Record<string, number> = {};
    const questionHistograms: Record<string, QuestionHistogramBucket> = {};
    let latestUpdatedAtMs: number | null = null;

    const trackUpdatedAt = (rawTimestamp: unknown): void => {
      const ms = extractTimestampMs(rawTimestamp);
      if (ms !== null && (latestUpdatedAtMs === null || ms > latestUpdatedAtMs)) {
        latestUpdatedAtMs = ms;
      }
    };

    for (const snap of summarySnapshots) {
      if (!snap || !snap.exists) continue;
      const doc = snap.data();
      if (!doc) continue;

      totalCompletions += asFiniteNumber(doc.completions);
      trackUpdatedAt(doc.updatedAt);

      const gridMap = asPlainRecord(doc.grid);
      if (gridMap) {
        for (const [cellKey, rawCount] of Object.entries(gridMap)) {
          const coords = parseGridCellKey(cellKey);
          if (!coords) continue;
          const row = densityGrid[coords.binY];
          if (!row) continue;
          row[coords.binX] = (row[coords.binX] ?? 0) + asFiniteNumber(rawCount);
        }
      }

      const topMatchMap = asPlainRecord(doc.topMatch);
      if (topMatchMap) {
        for (const [candSlug, rawCount] of Object.entries(topMatchMap)) {
          rawTopMatch[candSlug] =
            (rawTopMatch[candSlug] ?? 0) + asFiniteNumber(rawCount);
        }
      }
    }

    for (const snap of histogramSnapshots) {
      if (!snap || !snap.exists) continue;
      const doc = snap.data();
      if (!doc) continue;

      trackUpdatedAt(doc.updatedAt);

      const questionsMap = asPlainRecord(doc.questions);
      if (!questionsMap) continue;

      for (const [itemId, rawBucket] of Object.entries(questionsMap)) {
        const bucketRecord = asPlainRecord(rawBucket);
        if (!bucketRecord) continue;

        let agg = questionHistograms[itemId];
        if (!agg) {
          agg = createEmptyQuestionBucket();
          questionHistograms[itemId] = agg;
        }

        for (const fsKey of FIRESTORE_LIKERT_FIELD_KEYS) {
          const publicKey = fromFirestoreLikertKey(fsKey);
          agg[publicKey] += asFiniteNumber(bucketRecord[fsKey]);
        }
        agg.priority2x += asFiniteNumber(bucketRecord.priority2x);
        agg.total += asFiniteNumber(bucketRecord.total);
      }
    }

    // Clamp all merged counters at >= 0 to guarantee non-negative distributions
    for (let y = 0; y < DENSITY_GRID_BINS; y += 1) {
      const row = densityGrid[y];
      if (!row) continue;
      for (let x = 0; x < DENSITY_GRID_BINS; x += 1) {
        row[x] = Math.max(0, row[x] ?? 0);
      }
    }

    const topMatchCounts: Record<string, number> = {};
    for (const [candSlug, count] of Object.entries(rawTopMatch)) {
      const clamped = Math.max(0, count);
      if (clamped > 0) {
        topMatchCounts[candSlug] = clamped;
      }
    }

    for (const bucket of Object.values(questionHistograms)) {
      for (const key of LIKERT_BUCKET_KEYS) {
        bucket[key] = Math.max(0, bucket[key]);
      }
      bucket.priority2x = Math.max(0, bucket.priority2x);
      bucket.total = Math.max(0, bucket.total);
    }

    const updatedAt =
      latestUpdatedAtMs !== null
        ? new Date(latestUpdatedAtMs).toISOString()
        : new Date(this.now()).toISOString();

    return {
      totalCompletions: Math.max(0, totalCompletions),
      densityGrid,
      questionHistograms,
      topMatchCounts,
      updatedAt,
    };
  }

  async recordCoreCompletion(payload: CoreCompletionPayload): Promise<void> {
    const client = await this.getClient();
    const shardIndex = this.pickShardIndex();
    const summaryRef = client.doc(this.summaryShardPath(shardIndex));
    const histogramRef = client.doc(this.histogramShardPath(shardIndex));

    const summaryUpdate: Record<string, unknown> = {
      completions: client.fieldValue.increment(1),
      grid: {
        [gridCellKey(payload.binX, payload.binY)]:
          client.fieldValue.increment(1),
      },
      updatedAt: client.fieldValue.serverTimestamp(),
    };
    if (payload.topMatchCandidateId) {
      summaryUpdate.topMatch = {
        [payload.topMatchCandidateId]: client.fieldValue.increment(1),
      };
    }

    const batch = client.batch();
    batch.set(summaryRef, summaryUpdate, { merge: true });

    if (payload.questionDeltas.length > 0) {
      batch.set(
        histogramRef,
        {
          questions: this.buildQuestionsIncrementMap(
            client,
            payload.questionDeltas,
          ),
          updatedAt: client.fieldValue.serverTimestamp(),
        },
        { merge: true },
      );
    }

    await batch.commit();
    this.invalidateCache();
  }

  async recordDeepenDelta(
    payload: DeepenDeltaPayload,
  ): Promise<{ applied: boolean }> {
    // Guard against decrementing when totalCompletions <= 0 (empty or reset store)
    const currentTotals = await this.readAggregates();
    if (currentTotals.totalCompletions <= 0) {
      return { applied: false };
    }

    const client = await this.getClient();
    const shardIndex = this.pickShardIndex();
    const summaryRef = client.doc(this.summaryShardPath(shardIndex));
    const histogramRef = client.doc(this.histogramShardPath(shardIndex));

    const gridChanged =
      payload.oldBinX !== payload.newBinX ||
      payload.oldBinY !== payload.newBinY;
    const topMatchChanged =
      payload.oldTopMatchCandidateId !== payload.newTopMatchCandidateId;

    let hasSummaryMutation = false;
    const summaryUpdate: Record<string, unknown> = {};

    if (gridChanged) {
      summaryUpdate.grid = {
        [gridCellKey(payload.oldBinX, payload.oldBinY)]:
          client.fieldValue.increment(-1),
        [gridCellKey(payload.newBinX, payload.newBinY)]:
          client.fieldValue.increment(1),
      };
      hasSummaryMutation = true;
    }

    if (topMatchChanged) {
      const topMatchUpdate: Record<string, unknown> = {};
      if (payload.oldTopMatchCandidateId) {
        topMatchUpdate[payload.oldTopMatchCandidateId] =
          client.fieldValue.increment(-1);
      }
      if (payload.newTopMatchCandidateId) {
        topMatchUpdate[payload.newTopMatchCandidateId] =
          client.fieldValue.increment(1);
      }
      if (Object.keys(topMatchUpdate).length > 0) {
        summaryUpdate.topMatch = topMatchUpdate;
        hasSummaryMutation = true;
      }
    }

    const hasHistogramMutation = payload.questionDeltas.length > 0;
    if (!hasSummaryMutation && !hasHistogramMutation) {
      return { applied: true };
    }

    const batch = client.batch();

    // completions is NEVER incremented or decremented in recordDeepenDelta
    if (hasSummaryMutation) {
      summaryUpdate.updatedAt = client.fieldValue.serverTimestamp();
      batch.set(summaryRef, summaryUpdate, { merge: true });
    }

    if (hasHistogramMutation) {
      batch.set(
        histogramRef,
        {
          questions: this.buildQuestionsIncrementMap(
            client,
            payload.questionDeltas,
          ),
          updatedAt: client.fieldValue.serverTimestamp(),
        },
        { merge: true },
      );
    }

    await batch.commit();
    this.invalidateCache();
    return { applied: true };
  }
}

// ---------------------------------------------------------------------------
// Process-Wide Singleton Accessor
// ---------------------------------------------------------------------------

const GLOBAL_STORE_KEY = "__frenchElectionsQuizStatsStore__";

type GlobalWithQuizStore = typeof globalThis & {
  [GLOBAL_STORE_KEY]?: QuizStatsStoreAdapter;
};

/**
 * Return the process-wide quiz stats store adapter.
 *
 * Instantiated lazily on first API request so `next build` and static page
 * generation never instantiate Firestore or require GCP credentials.
 */
export function getQuizStatsStore(): QuizStatsStoreAdapter {
  const g = globalThis as GlobalWithQuizStore;
  if (!g[GLOBAL_STORE_KEY]) {
    const backend = resolveQuizStatsBackend(process.env);
    g[GLOBAL_STORE_KEY] =
      backend === "firestore"
        ? new FirestoreShardedQuizStatsStore({
            shardCount: SHARD_COUNT,
            cacheTtlMs: resolveCacheTtlMs(),
          })
        : new InMemoryShardedQuizStatsStore({
            shardCount: SHARD_COUNT,
            cacheTtlMs: resolveCacheTtlMs(),
          });
  }
  return g[GLOBAL_STORE_KEY];
}

/**
 * Override the singleton store in automated tests.
 */
export function setQuizStatsStoreForTests(store: QuizStatsStoreAdapter): void {
  const g = globalThis as GlobalWithQuizStore;
  g[GLOBAL_STORE_KEY] = store;
}

/**
 * Clear the singleton store in automated tests so the next call re-resolves cleanly.
 */
export function resetQuizStatsStoreForTests(): void {
  const g = globalThis as GlobalWithQuizStore;
  delete g[GLOBAL_STORE_KEY];
}
