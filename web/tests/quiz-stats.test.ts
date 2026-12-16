import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";
import { NextRequest } from "next/server";
import { DENSITY_GRID_BINS, MIN_ANON_RESPONDENTS } from "@/lib/math";
import {
  AggregateBurstLimiter,
  checkPayloadSize,
  isContentLengthWithinLimit,
  isRecaptchaEnterpriseEnabled,
  MAX_QUIZ_STATS_PAYLOAD_BYTES,
  resetQuizBurstLimiterForTests,
  setQuizBurstLimiterForTests,
  verifyOptionalRecaptcha,
} from "@/lib/quiz-protection";
import {
  DEFAULT_CACHE_TTL_MS,
  FirestoreShardedQuizStatsStore,
  fromFirestoreLikertKey,
  gridCellKey,
  HISTOGRAM_SHARDS_COLLECTION_PATH,
  InMemoryShardedQuizStatsStore,
  LIKERT_BUCKET_KEYS,
  MAX_CACHE_TTL_MS,
  MIN_CACHE_TTL_MS,
  resetQuizStatsStoreForTests,
  resolveCacheTtlMs,
  resolveQuizStatsBackend,
  setQuizStatsStoreForTests,
  SHARD_COUNT,
  SUMMARY_SHARDS_COLLECTION_PATH,
  toFirestoreLikertKey,
  type CoreCompletionPayload,
  type DeepenDeltaPayload,
  type FirestoreClientLike,
  type FirestoreDocumentRefLike,
  type FirestoreDocumentSnapshotLike,
  type FirestoreWriteBatchLike,
} from "@/lib/quiz-stats-store";
import {
  dynamic as routeDynamic,
  GET,
  POST,
  runtime as routeRuntime,
} from "@/app/api/quiz/stats/route";

// ---------------------------------------------------------------------------
// Deterministic In-Memory Mock Firestore Client
// ---------------------------------------------------------------------------

interface IncrementSentinel {
  readonly __op: "increment";
  readonly delta: number;
}

interface ServerTimestampSentinel {
  readonly __op: "serverTimestamp";
}

function isIncrementSentinel(value: unknown): value is IncrementSentinel {
  return (
    typeof value === "object" &&
    value !== null &&
    "__op" in value &&
    (value as { __op?: unknown }).__op === "increment"
  );
}

function isServerTimestampSentinel(
  value: unknown,
): value is ServerTimestampSentinel {
  return (
    typeof value === "object" &&
    value !== null &&
    "__op" in value &&
    (value as { __op?: unknown }).__op === "serverTimestamp"
  );
}

interface BatchWriteRecord {
  path: string;
  data: Record<string, unknown>;
  merge: boolean;
}

class MockFirestoreTimestamp {
  constructor(private readonly ms: number) {}
  toMillis(): number {
    return this.ms;
  }
  toDate(): Date {
    return new Date(this.ms);
  }
}

/**
 * Faithful offline mock of `@google-cloud/firestore` supporting:
 * - Atomic `WriteBatch` commits with recursive `{ merge: true }` semantics
 * - `FieldValue.increment(delta)` and `FieldValue.serverTimestamp()`
 * - Strict assertion that NO stored map key contains `"."` (proving dot-safe keys)
 * - Strict assertion that NO nested arrays are ever written (Firestore constraint)
 * - Optional read gate hook to test concurrent single-flight deduplication and
 *   write-during-inflight-read cache invalidation deterministically
 */
class MockFirestoreClient implements FirestoreClientLike {
  readonly docs = new Map<string, Record<string, unknown>>();
  readonly committedBatches: BatchWriteRecord[][] = [];
  getAllCalls = 0;
  private readonly now: () => number;
  private beforeGetAllHook: (() => Promise<void>) | null = null;

  readonly fieldValue = {
    increment: (delta: number): IncrementSentinel => ({
      __op: "increment",
      delta,
    }),
    serverTimestamp: (): ServerTimestampSentinel => ({
      __op: "serverTimestamp",
    }),
  };

  constructor(now: () => number = () => Date.now()) {
    this.now = now;
  }

  setBeforeGetAllHook(hook: (() => Promise<void>) | null): void {
    this.beforeGetAllHook = hook;
  }

  doc(path: string): FirestoreDocumentRefLike {
    return { path };
  }

  batch(): FirestoreWriteBatchLike {
    const ops: BatchWriteRecord[] = [];
    return {
      set: (ref, data, options) => {
        ops.push({
          path: ref.path,
          data,
          merge: options.merge,
        });
        return undefined;
      },
      commit: async () => {
        const timestamp = new MockFirestoreTimestamp(this.now());
        // Apply all ops atomically at commit time
        for (const op of ops) {
          assert.equal(
            op.merge,
            true,
            `Expected { merge: true } on ${op.path}`,
          );
          const existing = this.docs.get(op.path) ?? {};
          const merged = this.mergeRecord(existing, op.data, timestamp);
          this.docs.set(op.path, merged);
        }
        this.committedBatches.push(ops);
      },
    };
  }

  async getAll(
    ...refs: FirestoreDocumentRefLike[]
  ): Promise<FirestoreDocumentSnapshotLike[]> {
    this.getAllCalls += 1;
    if (this.beforeGetAllHook) {
      await this.beforeGetAllHook();
    }
    return refs.map((ref) => {
      const stored = this.docs.get(ref.path);
      return {
        exists: stored !== undefined,
        data: () => (stored ? structuredClone(stored) : undefined),
      };
    });
  }

  private mergeRecord(
    target: Record<string, unknown>,
    patch: Record<string, unknown>,
    timestamp: MockFirestoreTimestamp,
  ): Record<string, unknown> {
    const result: Record<string, unknown> = { ...target };
    for (const [key, value] of Object.entries(patch)) {
      assert.ok(
        !key.includes("."),
        `Firestore dot-safety violation: field key "${key}" contains "."`,
      );
      if (Array.isArray(value)) {
        for (const el of value) {
          assert.ok(
            !Array.isArray(el),
            `Firestore nested-array violation on key "${key}"`,
          );
        }
        result[key] = value;
      } else if (isIncrementSentinel(value)) {
        const prev =
          typeof result[key] === "number" && Number.isFinite(result[key])
            ? (result[key] as number)
            : 0;
        result[key] = prev + value.delta;
      } else if (isServerTimestampSentinel(value)) {
        result[key] = timestamp;
      } else if (typeof value === "object" && value !== null) {
        const prevNested =
          typeof result[key] === "object" &&
          result[key] !== null &&
          !Array.isArray(result[key])
            ? (result[key] as Record<string, unknown>)
            : {};
        result[key] = this.mergeRecord(
          prevNested,
          value as Record<string, unknown>,
          timestamp,
        );
      } else {
        result[key] = value;
      }
    }
    return result;
  }
}

// ---------------------------------------------------------------------------
// Test Payload Builders
// ---------------------------------------------------------------------------

function makeCorePayload(
  overrides: Partial<CoreCompletionPayload> = {},
): CoreCompletionPayload {
  return {
    kind: "core_completion",
    binX: 10,
    binY: 12,
    topMatchCandidateId: "candidat-alpha",
    questionDeltas: [
      { itemId: "core-01", bucket: "-1", priority2x: true },
      { itemId: "core-02", bucket: "-0.5", priority2x: false },
      { itemId: "core-03", bucket: "0", priority2x: false },
      { itemId: "core-04", bucket: "0.5", priority2x: true },
      { itemId: "core-05", bucket: "1", priority2x: false },
      { itemId: "core-06", bucket: "skip", priority2x: false },
    ],
    ...overrides,
  };
}

function makeDeepenPayload(
  overrides: Partial<DeepenDeltaPayload> = {},
): DeepenDeltaPayload {
  return {
    kind: "deepen_delta",
    oldBinX: 10,
    oldBinY: 12,
    newBinX: 14,
    newBinY: 8,
    oldTopMatchCandidateId: "candidat-alpha",
    newTopMatchCandidateId: "candidat-beta",
    questionDeltas: [
      { itemId: "deepen-01", bucket: "0.5", priority2x: true },
      { itemId: "deepen-02", bucket: "-0.5", priority2x: false },
    ],
    ...overrides,
  };
}

function makeJsonPostRequest(
  body: unknown,
  headers: Record<string, string> = {},
): NextRequest {
  const serialized = typeof body === "string" ? body : JSON.stringify(body);
  return new NextRequest("http://localhost:3000/api/quiz/stats", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...headers,
    },
    body: serialized,
  });
}

function assertZeroSetCookieAndPrivacyHeaders(response: Response): void {
  assert.equal(
    response.headers.get("set-cookie"),
    null,
    "CNIL Art. 9 violation: Set-Cookie header must NEVER be emitted",
  );
  assert.equal(
    response.headers.get("x-privacy-policy"),
    "CNIL-Art9-Zero-PII",
  );
  assert.equal(response.headers.get("x-content-type-options"), "nosniff");
  assert.equal(response.headers.get("cache-control"), "no-store, max-age=0");
}

// ---------------------------------------------------------------------------
// 1. Config & Key Mapping Unit Tests
// ---------------------------------------------------------------------------

describe("quiz-stats-store config and dot-safe key mapping", () => {
  it("resolves backend deterministically with zero GCP creds needed locally", () => {
    assert.equal(resolveQuizStatsBackend({} as NodeJS.ProcessEnv), "memory");
    assert.equal(
      resolveQuizStatsBackend({
        QUIZ_STATS_BACKEND: "memory",
        FIRESTORE_PROJECT_ID: "prod-proj",
        K_SERVICE: "french-elections-web",
      } as unknown as NodeJS.ProcessEnv),
      "memory",
    );
    assert.equal(
      resolveQuizStatsBackend({
        QUIZ_STATS_BACKEND: "firestore",
      } as unknown as NodeJS.ProcessEnv),
      "firestore",
    );
    assert.equal(
      resolveQuizStatsBackend({
        FIRESTORE_PROJECT_ID: "france-2027-prod",
      } as unknown as NodeJS.ProcessEnv),
      "firestore",
    );
    assert.equal(
      resolveQuizStatsBackend({
        K_SERVICE: "french-elections-web",
      } as unknown as NodeJS.ProcessEnv),
      "firestore",
    );
  });

  it("clamps QUIZ_STATS_CACHE_TTL_MS into [5000, 60000] with 45000 default", () => {
    assert.equal(resolveCacheTtlMs(undefined), DEFAULT_CACHE_TTL_MS);
    assert.equal(resolveCacheTtlMs(""), DEFAULT_CACHE_TTL_MS);
    assert.equal(resolveCacheTtlMs("not-a-number"), DEFAULT_CACHE_TTL_MS);
    assert.equal(resolveCacheTtlMs("100"), MIN_CACHE_TTL_MS);
    assert.equal(resolveCacheTtlMs("30000"), 30_000);
    assert.equal(resolveCacheTtlMs("120000"), MAX_CACHE_TTL_MS);
  });

  it("maps all 6 Likert buckets bijectively to dot-safe Firestore field keys", () => {
    for (const key of LIKERT_BUCKET_KEYS) {
      const fsKey = toFirestoreLikertKey(key);
      assert.ok(
        !fsKey.includes("."),
        `Expected dot-safe key for ${key}, got ${fsKey}`,
      );
      assert.equal(fromFirestoreLikertKey(fsKey), key);
    }
    assert.equal(toFirestoreLikertKey("-1"), "m1");
    assert.equal(toFirestoreLikertKey("-0.5"), "m05");
    assert.equal(toFirestoreLikertKey("0"), "z0");
    assert.equal(toFirestoreLikertKey("0.5"), "p05");
    assert.equal(toFirestoreLikertKey("1"), "p1");
    assert.equal(toFirestoreLikertKey("skip"), "skip");
  });
});

// ---------------------------------------------------------------------------
// 2. FirestoreShardedQuizStatsStore Unit Tests
// ---------------------------------------------------------------------------

describe("FirestoreShardedQuizStatsStore", () => {
  it("writes 10 shards via atomic WriteBatch with dot-safe keys and flat grid map", async () => {
    let fakeNow = Date.parse("2026-12-15T12:00:00.000Z");
    let shardCounter = 0;
    const mockDb = new MockFirestoreClient(() => fakeNow);

    const store = new FirestoreShardedQuizStatsStore({
      client: mockDb,
      shardCount: SHARD_COUNT,
      cacheTtlMs: 45_000,
      now: () => fakeNow,
      pickShardIndex: (count) => shardCounter++ % count,
    });

    assert.equal(store.backendId, "firestore_sharded");

    // Write 10 completions distributed cleanly across all 10 shards 0..9
    for (let i = 0; i < SHARD_COUNT; i += 1) {
      fakeNow += 1_000;
      await store.recordCoreCompletion(
        makeCorePayload({
          binX: i,
          binY: (i + 3) % DENSITY_GRID_BINS,
          topMatchCandidateId: i % 2 === 0 ? "candidat-alpha" : "candidat-beta",
        }),
      );
    }

    assert.equal(mockDb.committedBatches.length, SHARD_COUNT);

    // Every batch atomically writes summary + histogram shard for shard i
    for (let i = 0; i < SHARD_COUNT; i += 1) {
      const batch = mockDb.committedBatches[i];
      assert.ok(batch);
      assert.equal(batch.length, 2);
      assert.equal(batch[0]?.path, `${SUMMARY_SHARDS_COLLECTION_PATH}/${i}`);
      assert.equal(batch[1]?.path, `${HISTOGRAM_SHARDS_COLLECTION_PATH}/${i}`);

      const summaryDoc = mockDb.docs.get(
        `${SUMMARY_SHARDS_COLLECTION_PATH}/${i}`,
      );
      assert.ok(summaryDoc);
      assert.equal(summaryDoc.completions, 1);
      const grid = summaryDoc.grid as Record<string, number>;
      assert.equal(
        grid[gridCellKey(i, (i + 3) % DENSITY_GRID_BINS)],
        1,
      );

      const histDoc = mockDb.docs.get(
        `${HISTOGRAM_SHARDS_COLLECTION_PATH}/${i}`,
      );
      assert.ok(histDoc);
      const questions = histDoc.questions as Record<
        string,
        Record<string, number>
      >;
      assert.equal(questions["core-02"]?.m05, 1);
      assert.equal(questions["core-04"]?.p05, 1);
      assert.equal(questions["core-04"]?.priority2x, 1);
      assert.equal(questions["core-04"]?.total, 1);
      assert.equal(questions["core-02"]?.["-0.5"], undefined);
      assert.equal(questions["core-04"]?.["0.5"], undefined);
    }

    const totals = await store.readAggregates();
    assert.equal(totals.totalCompletions, 10);
    assert.equal(totals.topMatchCounts["candidat-alpha"], 5);
    assert.equal(totals.topMatchCounts["candidat-beta"], 5);

    for (let i = 0; i < SHARD_COUNT; i += 1) {
      assert.equal(totals.densityGrid[(i + 3) % DENSITY_GRID_BINS]?.[i], 1);
    }

    // Verify dot-safe keys round-tripped back to public Likert buckets
    assert.equal(totals.questionHistograms["core-01"]?.["-1"], 10);
    assert.equal(totals.questionHistograms["core-01"]?.priority2x, 10);
    assert.equal(totals.questionHistograms["core-02"]?.["-0.5"], 10);
    assert.equal(totals.questionHistograms["core-03"]?.["0"], 10);
    assert.equal(totals.questionHistograms["core-04"]?.["0.5"], 10);
    assert.equal(totals.questionHistograms["core-04"]?.priority2x, 10);
    assert.equal(totals.questionHistograms["core-05"]?.["1"], 10);
    assert.equal(totals.questionHistograms["core-06"]?.skip, 10);
    assert.equal(totals.questionHistograms["core-06"]?.total, 10);
    assert.equal(totals.updatedAt, new Date(fakeNow).toISOString());
  });

  it("enforces zero double-counting and negative-clamping on deepen_delta across shards", async () => {
    const fakeNow = Date.parse("2026-12-15T13:00:00.000Z");
    let shardCounter = 0;
    const mockDb = new MockFirestoreClient(() => fakeNow);

    const store = new FirestoreShardedQuizStatsStore({
      client: mockDb,
      shardCount: SHARD_COUNT,
      cacheTtlMs: 45_000,
      now: () => fakeNow,
      pickShardIndex: (count) => shardCounter++ % count,
    });

    // Guard: deepen_delta on empty store MUST NOT decrement or write
    const emptyResult = await store.recordDeepenDelta(makeDeepenPayload());
    assert.equal(emptyResult.applied, false);
    assert.equal(mockDb.committedBatches.length, 0);

    // Core completion lands on shard 0
    await store.recordCoreCompletion(makeCorePayload());
    // Deepen delta lands on shard 1 (different shard!)
    const appliedResult = await store.recordDeepenDelta(makeDeepenPayload());
    assert.equal(appliedResult.applied, true);

    const totals = await store.readAggregates();
    // Zero double-counting: still exactly 1 completion
    assert.equal(totals.totalCompletions, 1);
    // Old bin (10, 12) shifted to new bin (14, 8) across shards 0 and 1
    assert.equal(totals.densityGrid[12]?.[10], 0);
    assert.equal(totals.densityGrid[8]?.[14], 1);
    // Old topMatch removed (0 clamped & omitted), new topMatch = 1
    assert.equal(totals.topMatchCounts["candidat-alpha"], undefined);
    assert.equal(totals.topMatchCounts["candidat-beta"], 1);
    // Deepen question deltas recorded with dot-safe round-trip
    assert.equal(totals.questionHistograms["deepen-01"]?.["0.5"], 1);
    assert.equal(totals.questionHistograms["deepen-01"]?.priority2x, 1);
    assert.equal(totals.questionHistograms["deepen-02"]?.["-0.5"], 1);

    // Extra spurious deepen decrement clamps cleanly at >= 0 on merged read
    await store.recordDeepenDelta(
      makeDeepenPayload({
        oldBinX: 10,
        oldBinY: 12,
        newBinX: 14,
        newBinY: 8,
        oldTopMatchCandidateId: "candidat-alpha",
        newTopMatchCandidateId: "candidat-beta",
        questionDeltas: [],
      }),
    );
    const clampedTotals = await store.readAggregates();
    assert.equal(clampedTotals.totalCompletions, 1);
    assert.equal(clampedTotals.densityGrid[12]?.[10], 0);
    assert.equal(clampedTotals.topMatchCounts["candidat-alpha"], undefined);
  });

  it("caches reads for 45s TTL, invalidates on write, and deduplicates concurrent GETs", async () => {
    let fakeNow = Date.parse("2026-12-15T14:00:00.000Z");
    const mockDb = new MockFirestoreClient(() => fakeNow);

    const store = new FirestoreShardedQuizStatsStore({
      client: mockDb,
      shardCount: SHARD_COUNT,
      cacheTtlMs: 45_000,
      now: () => fakeNow,
      pickShardIndex: () => 0,
    });

    await store.recordCoreCompletion(makeCorePayload());

    // 1. Single-flight deduplication: 8 concurrent cold reads trigger exactly 1 getAll RPC
    let releaseRead!: () => void;
    const gate = new Promise<void>((resolve) => {
      releaseRead = resolve;
    });
    mockDb.setBeforeGetAllHook(async () => gate);

    const concurrentReads = Array.from({ length: 8 }, () =>
      store.readAggregates(),
    );
    releaseRead();
    const results = await Promise.all(concurrentReads);
    mockDb.setBeforeGetAllHook(null);

    assert.equal(mockDb.getAllCalls, 1);
    for (const r of results) {
      assert.equal(r.totalCompletions, 1);
    }

    // 2. Subsequent read within TTL hits cache (0 extra RPCs)
    fakeNow += 44_999;
    const cached = await store.readAggregates();
    assert.equal(cached.totalCompletions, 1);
    assert.equal(mockDb.getAllCalls, 1);

    // 3. Advancing past TTL triggers fresh getAll
    fakeNow += 1;
    const refreshed = await store.readAggregates();
    assert.equal(refreshed.totalCompletions, 1);
    assert.equal(mockDb.getAllCalls, 2);

    // 4. Local write invalidates cache immediately
    await store.recordCoreCompletion(makeCorePayload());
    const afterWrite = await store.readAggregates();
    assert.equal(afterWrite.totalCompletions, 2);
    assert.equal(mockDb.getAllCalls, 3);

    // 5. Write arriving during an in-flight read MUST NOT poison cache with stale pre-write data
    fakeNow += 50_000; // expire cache
    let releaseStaleRead!: () => void;
    const staleGate = new Promise<void>((resolve) => {
      releaseStaleRead = resolve;
    });
    mockDb.setBeforeGetAllHook(async () => staleGate);

    const staleReadPromise = store.readAggregates();
    // Write commits while staleReadPromise is awaiting Firestore
    await store.recordCoreCompletion(makeCorePayload());
    releaseStaleRead();
    await staleReadPromise;
    mockDb.setBeforeGetAllHook(null);

    // Next read MUST fetch fresh count=3, not stale cached count=2
    const postRace = await store.readAggregates();
    assert.equal(postRace.totalCompletions, 3);
  });
});

// ---------------------------------------------------------------------------
// 3. Zero-PII Abuse Protection Unit Tests
// ---------------------------------------------------------------------------

describe("quiz-protection zero-PII guards", () => {
  it("enforces 16 KiB payload size guard on Content-Length and UTF-8 body size", () => {
    assert.equal(isContentLengthWithinLimit("1024"), true);
    assert.equal(
      isContentLengthWithinLimit(String(MAX_QUIZ_STATS_PAYLOAD_BYTES)),
      true,
    );
    assert.equal(
      isContentLengthWithinLimit(String(MAX_QUIZ_STATS_PAYLOAD_BYTES + 1)),
      false,
    );

    const exact = "a".repeat(MAX_QUIZ_STATS_PAYLOAD_BYTES);
    const over = "a".repeat(MAX_QUIZ_STATS_PAYLOAD_BYTES + 1);
    assert.equal(checkPayloadSize(exact).allowed, true);
    assert.equal(checkPayloadSize(over).allowed, false);
    // Multi-byte UTF-8 characters counted by byte length, not code units
    const utf8Over = "é".repeat(MAX_QUIZ_STATS_PAYLOAD_BYTES / 2 + 1);
    assert.equal(checkPayloadSize(utf8Over).allowed, false);
  });

  it("enforces global aggregate burst token bucket and refills smoothly", () => {
    let fakeNow = 1_000_000;
    const limiter = new AggregateBurstLimiter({
      limitPerMin: 3,
      now: () => fakeNow,
    });

    assert.equal(limiter.consume().allowed, true);
    assert.equal(limiter.consume().allowed, true);
    assert.equal(limiter.consume().allowed, true);

    const blocked = limiter.consume();
    assert.equal(blocked.allowed, false);
    assert.ok(blocked.retryAfterSeconds >= 1);

    // Advance 20 seconds => 1 token refilled (3 tokens / 60s = 1 per 20s)
    fakeNow += 20_000;
    assert.equal(limiter.consume().allowed, true);
    assert.equal(limiter.consume().allowed, false);
  });

  it("keeps optional reCAPTCHA Enterprise disabled by default and omits PII when enabled", async () => {
    assert.equal(isRecaptchaEnterpriseEnabled({} as NodeJS.ProcessEnv), false);
    const skipped = await verifyOptionalRecaptcha(undefined, {
      env: {} as NodeJS.ProcessEnv,
    });
    assert.deepEqual(skipped, { ok: true, skipped: true });

    const enabledEnv = {
      RECAPTCHA_ENTERPRISE_ENABLED: "true",
      RECAPTCHA_PROJECT_ID: "france-2027-prod",
      RECAPTCHA_SITE_KEY: "site-key-123",
      RECAPTCHA_MIN_SCORE: "0.5",
    } as unknown as NodeJS.ProcessEnv;
    assert.equal(isRecaptchaEnterpriseEnabled(enabledEnv), true);

    // Missing token fails closed
    const missing = await verifyOptionalRecaptcha("", { env: enabledEnv });
    assert.equal(missing.ok, false);
    assert.equal(missing.reason, "missing_token");

    // Valid token sends ONLY { event: { token, siteKey, expectedAction } } with zero PII
    let capturedBody: Record<string, unknown> | null = null;
    const mockFetch: typeof fetch = async (_input, init) => {
      capturedBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
      return new Response(
        JSON.stringify({
          tokenProperties: { valid: true, action: "quiz_stats_submit" },
          riskAnalysis: { score: 0.9 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    };

    const verified = await verifyOptionalRecaptcha("valid-token-xyz", {
      env: enabledEnv,
      fetchImpl: mockFetch,
      getAccessToken: async () => "sa-access-token",
    });
    assert.equal(verified.ok, true);
    assert.equal(verified.skipped, false);
    assert.equal(verified.score, 0.9);
    assert.deepEqual(capturedBody, {
      event: {
        token: "valid-token-xyz",
        siteKey: "site-key-123",
        expectedAction: "quiz_stats_submit",
      },
    });

    // Low score rejected
    const lowScoreFetch: typeof fetch = async () =>
      new Response(
        JSON.stringify({
          tokenProperties: { valid: true, action: "quiz_stats_submit" },
          riskAnalysis: { score: 0.2 },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      );
    const lowScore = await verifyOptionalRecaptcha("bot-token", {
      env: enabledEnv,
      fetchImpl: lowScoreFetch,
      getAccessToken: async () => "sa-access-token",
    });
    assert.equal(lowScore.ok, false);
    assert.equal(lowScore.reason, "low_score");
  });
});

// ---------------------------------------------------------------------------
// 4. `/api/quiz/stats` Route Integration Tests
// ---------------------------------------------------------------------------

describe("/api/quiz/stats route (CNIL Art. 9 + N>=25 gate + Firestore adapter)", () => {
  const savedEnv = { ...process.env };

  beforeEach(() => {
    delete process.env.RECAPTCHA_ENTERPRISE_ENABLED;
    delete process.env.RECAPTCHA_PROJECT_ID;
    delete process.env.RECAPTCHA_SITE_KEY;
    resetQuizStatsStoreForTests();
    resetQuizBurstLimiterForTests();
  });

  afterEach(() => {
    process.env = { ...savedEnv };
    resetQuizStatsStoreForTests();
    resetQuizBurstLimiterForTests();
  });

  it("exports Node.js runtime and force-dynamic rendering", () => {
    assert.equal(routeRuntime, "nodejs");
    assert.equal(routeDynamic, "force-dynamic");
  });

  it("enforces N>=25 anonymity gate, zero double-counting, and zero Set-Cookie with Firestore store", async () => {
    const mockDb = new MockFirestoreClient();
    const firestoreStore = new FirestoreShardedQuizStatsStore({
      client: mockDb,
      shardCount: SHARD_COUNT,
      cacheTtlMs: 45_000,
    });
    setQuizStatsStoreForTests(firestoreStore);

    // 1 core_completion + 1 deepen_delta => totalCompletions === 1, redacted (< 25)
    const firstRes = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(firstRes.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(firstRes);

    const deepenRes = await POST(makeJsonPostRequest(makeDeepenPayload()));
    assert.equal(deepenRes.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(deepenRes);
    const deepenBody = (await deepenRes.json()) as {
      accepted: boolean;
      applied: boolean;
      totalCompletions: number;
      threshold: number;
      thresholdMet: boolean;
      densityGrid: number[][] | null;
      questionHistograms: Record<string, unknown> | null;
      topMatchCounts: Record<string, number> | null;
      storageBackend: string;
    };
    assert.equal(deepenBody.accepted, true);
    assert.equal(deepenBody.applied, true);
    assert.equal(deepenBody.totalCompletions, 1);
    assert.equal(deepenBody.threshold, MIN_ANON_RESPONDENTS);
    assert.equal(deepenBody.thresholdMet, false);
    assert.equal(deepenBody.densityGrid, null);
    assert.equal(deepenBody.questionHistograms, null);
    assert.equal(deepenBody.topMatchCounts, null);
    assert.equal(deepenBody.storageBackend, "firestore_sharded");

    // 23 more completions => 24 total, still redacted
    for (let i = 0; i < MIN_ANON_RESPONDENTS - 2; i += 1) {
      const r = await POST(makeJsonPostRequest(makeCorePayload()));
      assert.equal(r.status, 200);
    }

    const beforeThreshold = await GET();
    assert.equal(beforeThreshold.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(beforeThreshold);
    const beforeBody = (await beforeThreshold.json()) as {
      totalCompletions: number;
      thresholdMet: boolean;
      densityGrid: number[][] | null;
    };
    assert.equal(beforeBody.totalCompletions, MIN_ANON_RESPONDENTS - 1);
    assert.equal(beforeBody.thresholdMet, false);
    assert.equal(beforeBody.densityGrid, null);

    // 25th completion unlocks full distributions
    const unlockRes = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(unlockRes.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(unlockRes);
    const unlockBody = (await unlockRes.json()) as {
      totalCompletions: number;
      thresholdMet: boolean;
      gridBins: number;
      densityGrid: number[][] | null;
      questionHistograms: Record<string, Record<string, number>> | null;
      topMatchCounts: Record<string, number> | null;
      storageBackend: string;
    };
    assert.equal(unlockBody.totalCompletions, MIN_ANON_RESPONDENTS);
    assert.equal(unlockBody.thresholdMet, true);
    assert.equal(unlockBody.gridBins, DENSITY_GRID_BINS);
    assert.ok(unlockBody.densityGrid);
    assert.ok(unlockBody.questionHistograms);
    assert.ok(unlockBody.topMatchCounts);
    assert.equal(unlockBody.storageBackend, "firestore_sharded");

    // 1 shifted to (14, 8) + 24 at (10, 12)
    assert.equal(unlockBody.densityGrid[8]?.[14], 1);
    assert.equal(unlockBody.densityGrid[12]?.[10], 24);
    assert.equal(unlockBody.topMatchCounts["candidat-beta"], 1);
    assert.equal(unlockBody.topMatchCounts["candidat-alpha"], 24);
    assert.equal(unlockBody.questionHistograms["core-02"]?.["-0.5"], 25);
    assert.equal(unlockBody.questionHistograms["core-04"]?.["0.5"], 25);
    assert.equal(unlockBody.questionHistograms["deepen-01"]?.["0.5"], 1);
  });

  it("strictly rejects extra/PII fields (including ip, email, userAgent, recaptchaToken when disabled)", async () => {
    setQuizStatsStoreForTests(new InMemoryShardedQuizStatsStore());

    const piiPayloads = [
      { ...makeCorePayload(), ip: "198.51.100.42" },
      { ...makeCorePayload(), email: "voter@example.fr" },
      { ...makeCorePayload(), userAgent: "Mozilla/5.0" },
      { ...makeCorePayload(), cookie: "session=abc" },
      { ...makeCorePayload(), recaptchaToken: "unexpected-when-disabled" },
    ];

    for (const payload of piiPayloads) {
      const res = await POST(makeJsonPostRequest(payload));
      assert.equal(res.status, 400);
      assertZeroSetCookieAndPrivacyHeaders(res);
      const body = (await res.json()) as { error: string };
      assert.equal(body.error, "validation_failed");
    }
  });

  it("rejects oversized payloads with HTTP 413 and burst overflows with HTTP 429", async () => {
    setQuizStatsStoreForTests(new InMemoryShardedQuizStatsStore());

    // Oversized body (> 16 KiB) rejected with 413
    const hugePadding = "x".repeat(MAX_QUIZ_STATS_PAYLOAD_BYTES + 128);
    const oversizedRes = await POST(
      makeJsonPostRequest(`{"kind":"core_completion","pad":"${hugePadding}"}`),
    );
    assert.equal(oversizedRes.status, 413);
    assertZeroSetCookieAndPrivacyHeaders(oversizedRes);

    // Declared Content-Length > 16 KiB fast-rejected with 413
    const declaredOversizedRes = await POST(
      makeJsonPostRequest(makeCorePayload(), {
        "Content-Length": String(MAX_QUIZ_STATS_PAYLOAD_BYTES + 500),
      }),
    );
    assert.equal(declaredOversizedRes.status, 413);
    assertZeroSetCookieAndPrivacyHeaders(declaredOversizedRes);

    // Burst limiter returns 429 with Retry-After and zero Set-Cookie
    setQuizBurstLimiterForTests(new AggregateBurstLimiter({ limitPerMin: 1 }));
    const okRes = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(okRes.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(okRes);

    const limitedRes = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(limitedRes.status, 429);
    assertZeroSetCookieAndPrivacyHeaders(limitedRes);
    assert.ok(Number(limitedRes.headers.get("retry-after")) >= 1);
  });

  it("enforces missing reCAPTCHA token when opt-in reCAPTCHA Enterprise is enabled", async () => {
    setQuizStatsStoreForTests(new InMemoryShardedQuizStatsStore());
    process.env.RECAPTCHA_ENTERPRISE_ENABLED = "true";
    process.env.RECAPTCHA_PROJECT_ID = "france-2027-prod";
    process.env.RECAPTCHA_SITE_KEY = "site-key-prod";

    // Missing token returns 403 without writing to store
    const missingTokenRes = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(missingTokenRes.status, 403);
    assertZeroSetCookieAndPrivacyHeaders(missingTokenRes);
    const body = (await missingTokenRes.json()) as {
      error: string;
      reason: string;
    };
    assert.equal(body.error, "recaptcha_verification_failed");
    assert.equal(body.reason, "missing_token");

    // Extra PII key is still strictly rejected with 400 even when reCAPTCHA is enabled
    const piiRes = await POST(
      makeJsonPostRequest({
        ...makeCorePayload(),
        recaptchaToken: "token-123",
        ip: "203.0.113.5",
      }),
    );
    assert.equal(piiRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(piiRes);
  });
});
