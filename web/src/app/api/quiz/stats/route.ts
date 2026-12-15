import { NextResponse, type NextRequest } from "next/server";
import { z } from "zod";
import { DENSITY_GRID_BINS, MIN_ANON_RESPONDENTS } from "@/lib/math";

/**
 * CNIL / GDPR Art. 9 Zero-PII Anonymous Quiz Statistics Route (`GET` / `POST`).
 *
 * Strict privacy invariants:
 * - Zero cookies read or set (`Set-Cookie` is never emitted).
 * - Zero IP address, User-Agent, or device-fingerprint inspection or storage.
 * - Strict `.strict()` Zod payloads reject any unexpected field (no PII or raw answers).
 * - Respondent distributions (`densityGrid`, `questionHistograms`, `topMatchCounts`)
 *   are redacted (`null`) until `totalCompletions >= MIN_ANON_RESPONDENTS (25)`.
 * - Sharded counters (`SHARD_COUNT = 10`) with a 30-second server-side read cache
 *   (invalidated on write) mirror the Phase 3 GCP Firestore Native (`europe-west9`)
 *   architecture documented in `docs/architecture.md` §2.3.
 */

export const dynamic = "force-dynamic";

const SHARD_COUNT = 10;
const READ_CACHE_TTL_MS = 30_000;

type LikertBucketKey = "-1" | "-0.5" | "0" | "0.5" | "1" | "skip";

interface QuestionHistogramBucket {
  "-1": number;
  "-0.5": number;
  "0": number;
  "0.5": number;
  "1": number;
  skip: number;
  priority2x: number;
  total: number;
}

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
  storageBackend: "memory_sharded" | "firestore_sharded";
  updatedAt: string;
}

const LIKERT_BUCKET_KEYS: readonly LikertBucketKey[] = [
  "-1",
  "-0.5",
  "0",
  "0.5",
  "1",
  "skip",
] as const;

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

const CoreCompletionPayloadSchema = z
  .object({
    kind: z.literal("core_completion"),
    binX: BinIndexSchema,
    binY: BinIndexSchema,
    topMatchCandidateId: CandidateSlugSchema.nullable(),
    questionDeltas: z
      .array(QuestionDeltaSchema)
      .min(1)
      .max(40)
      .refine(hasUniqueItemIds, "Duplicate itemId in questionDeltas"),
  })
  .strict();

const DeepenDeltaPayloadSchema = z
  .object({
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
  })
  .strict();

const QuizStatsPostSchema = z.discriminatedUnion("kind", [
  CoreCompletionPayloadSchema,
  DeepenDeltaPayloadSchema,
]);

type CoreCompletionPayload = z.infer<typeof CoreCompletionPayloadSchema>;
type DeepenDeltaPayload = z.infer<typeof DeepenDeltaPayloadSchema>;

// ---------------------------------------------------------------------------
// Pluggable Sharded Aggregate Store Adapter (In-Memory Default + Firestore Hook)
// ---------------------------------------------------------------------------

interface AggregateTotals {
  totalCompletions: number;
  densityGrid: number[][];
  questionHistograms: Record<string, QuestionHistogramBucket>;
  topMatchCounts: Record<string, number>;
  updatedAt: string;
}

/**
 * Plug-in storage contract for anonymous quiz aggregates.
 *
 * Phase 3 GCP Firestore Native (`europe-west9` Paris) integration hook:
 * Implement `QuizStatsStoreAdapter` backed by distributed Firestore shard documents:
 *   - `stats/global_summary/shards/{0..9}` (completions, 20x20 cell counts, topMatchCounts)
 *   - `stats/question_histograms/shards/{0..9}` (per-question Likert/skip/priority2x counts)
 * using `FieldValue.increment(1)` / `FieldValue.increment(-1)` inside atomic batches,
 * then attach the instance to `globalThis.__frenchElectionsQuizStatsStore__` (or resolve
 * via `process.env.QUIZ_STATS_BACKEND === "firestore"` inside `getQuizStatsStore()`).
 */
interface QuizStatsStoreAdapter {
  readonly backendId: "memory_sharded" | "firestore_sharded";
  readAggregates(): Promise<AggregateTotals>;
  recordCoreCompletion(payload: CoreCompletionPayload): Promise<void>;
  recordDeepenDelta(payload: DeepenDeltaPayload): Promise<{ applied: boolean }>;
}

interface MemoryShard {
  completions: number;
  grid: number[][];
  topMatch: Record<string, number>;
  questions: Record<string, QuestionHistogramBucket>;
}

function createZeroGrid(): number[][] {
  return Array.from({ length: DENSITY_GRID_BINS }, () =>
    Array.from({ length: DENSITY_GRID_BINS }, () => 0),
  );
}

function createEmptyQuestionBucket(): QuestionHistogramBucket {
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

function createEmptyShard(): MemoryShard {
  return {
    completions: 0,
    grid: createZeroGrid(),
    topMatch: {},
    questions: {},
  };
}

class InMemoryShardedQuizStatsStore implements QuizStatsStoreAdapter {
  readonly backendId = "memory_sharded" as const;
  private readonly shards: MemoryShard[];
  private updatedAt: string;
  private cachedTotals: AggregateTotals | null = null;
  private cacheExpiresAt = 0;

  constructor(shardCount = SHARD_COUNT) {
    this.shards = Array.from({ length: shardCount }, () => createEmptyShard());
    this.updatedAt = new Date().toISOString();
  }

  private pickShard(): MemoryShard {
    const idx = Math.floor(Math.random() * this.shards.length);
    return this.shards[idx] ?? this.shards[0]!;
  }

  private invalidateCache(): void {
    this.cachedTotals = null;
    this.cacheExpiresAt = 0;
    this.updatedAt = new Date().toISOString();
  }

  private getCurrentCompletions(): number {
    let total = 0;
    for (const shard of this.shards) {
      total += shard.completions;
    }
    return total;
  }

  async readAggregates(): Promise<AggregateTotals> {
    const now = Date.now();
    if (this.cachedTotals && now < this.cacheExpiresAt) {
      return this.cachedTotals;
    }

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

    const snapshot: AggregateTotals = {
      totalCompletions: Math.max(0, totalCompletions),
      densityGrid,
      questionHistograms,
      topMatchCounts,
      updatedAt: this.updatedAt,
    };

    this.cachedTotals = snapshot;
    this.cacheExpiresAt = now + READ_CACHE_TTL_MS;
    return snapshot;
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

const GLOBAL_STORE_KEY = "__frenchElectionsQuizStatsStore__";

type GlobalWithQuizStore = typeof globalThis & {
  [GLOBAL_STORE_KEY]?: QuizStatsStoreAdapter;
};

function getQuizStatsStore(): QuizStatsStoreAdapter {
  const g = globalThis as GlobalWithQuizStore;
  if (!g[GLOBAL_STORE_KEY]) {
    // Phase 3 Firestore hook: instantiate FirestoreShardedQuizStatsStore here when
    // process.env.QUIZ_STATS_BACKEND === "firestore" and FIRESTORE_PROJECT_ID is set.
    g[GLOBAL_STORE_KEY] = new InMemoryShardedQuizStatsStore(SHARD_COUNT);
  }
  return g[GLOBAL_STORE_KEY];
}

const SAMPLE_DISCLAIMER = {
  fr: "Échantillon web volontaire\u202F: ces agrégats reflètent uniquement les internautes ayant complété ce questionnaire, et ne constituent en aucun cas un sondage représentatif de l’électorat français.",
  en: "Opt-in web sample: these aggregates reflect only visitors who chose to complete this questionnaire and are in no way a representative poll of the French electorate.",
};

const PRIVACY_NOTE = {
  fr: "Conformité CNIL et RGPD (art. 9)\u202F: zéro cookie, zéro adresse IP enregistrée, zéro identifiant de session. Seuls des compteurs agrégés anonymes sont conservés et publiés à partir de 25 participations.",
  en: "CNIL & GDPR Art. 9 compliance: zero cookies, zero IP logging, zero session identifiers. Only anonymous aggregate counters are stored and published once 25 completions are reached.",
};

function buildPublicSnapshot(
  totals: AggregateTotals,
  backendId: "memory_sharded" | "firestore_sharded",
): QuizStatsPublicResponse {
  const thresholdMet = totals.totalCompletions >= MIN_ANON_RESPONDENTS;
  return {
    totalCompletions: totals.totalCompletions,
    threshold: MIN_ANON_RESPONDENTS,
    thresholdMet,
    gridBins: DENSITY_GRID_BINS,
    densityGrid: thresholdMet ? totals.densityGrid : null,
    questionHistograms: thresholdMet ? totals.questionHistograms : null,
    topMatchCounts: thresholdMet ? totals.topMatchCounts : null,
    disclaimer: SAMPLE_DISCLAIMER,
    privacyNote: PRIVACY_NOTE,
    storageBackend: backendId,
    updatedAt: totals.updatedAt,
  };
}

const PRIVACY_HEADERS: Record<string, string> = {
  "Cache-Control": "no-store, max-age=0",
  "X-Content-Type-Options": "nosniff",
  "X-Privacy-Policy": "CNIL-Art9-Zero-PII",
};

export async function GET(): Promise<NextResponse> {
  const store = getQuizStatsStore();
  const totals = await store.readAggregates();
  const body = buildPublicSnapshot(totals, store.backendId);
  return NextResponse.json(body, { status: 200, headers: PRIVACY_HEADERS });
}

export async function POST(request: NextRequest): Promise<NextResponse> {
  let rawBody: unknown;
  try {
    rawBody = await request.json();
  } catch {
    return NextResponse.json(
      { error: "invalid_json", message: "Request body must be valid JSON." },
      { status: 400, headers: PRIVACY_HEADERS },
    );
  }

  const parsed = QuizStatsPostSchema.safeParse(rawBody);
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

  const store = getQuizStatsStore();
  let applied = true;

  if (parsed.data.kind === "core_completion") {
    await store.recordCoreCompletion(parsed.data);
  } else {
    const result = await store.recordDeepenDelta(parsed.data);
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
}
