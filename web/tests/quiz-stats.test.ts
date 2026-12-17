import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { afterEach, beforeEach, describe, it } from "node:test";
import { NextRequest } from "next/server";
import { getCorpusData } from "@/lib/data";
import { DENSITY_GRID_BINS, MIN_ANON_RESPONDENTS } from "@/lib/math";
import {
  AggregateBurstLimiter,
  checkPayloadSize,
  createQuizStatsCorpusAllowlist,
  DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN,
  DEFAULT_RECAPTCHA_EXPECTED_ACTION,
  isContentLengthWithinLimit,
  isRecaptchaEnterpriseEnabled,
  MAX_QUIZ_STATS_PAYLOAD_BYTES,
  resetQuizBurstLimiterForTests,
  resetQuizCorpusAllowlistOverrideForTests,
  resetQuizDeepenBurstLimiterForTests,
  resolveDeepenBurstLimitPerMin,
  setQuizBurstLimiterForTests,
  setQuizCorpusAllowlistOverrideForTests,
  setQuizDeepenBurstLimiterForTests,
  validateQuizStatsAllowlist,
  verifyOptionalRecaptcha,
} from "@/lib/quiz-protection";
import {
  buildRecaptchaEnterpriseScriptUrl,
  getRecaptchaEnterpriseToken,
  isRecaptchaClientEnabled,
  resetRecaptchaClientForTests,
  type RecaptchaDocumentLike,
  type RecaptchaScriptElementLike,
  type RecaptchaWindowLike,
} from "@/lib/recaptcha-client";
import {
  createFirestoreClientFromEnv,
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
  resolveFirestoreExports,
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
  type FirestoreSdkSettings,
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
    topMatchCandidateId: "lepen",
    questionDeltas: [
      { itemId: "q-core-01", bucket: "-1", priority2x: true },
      { itemId: "q-core-02", bucket: "-0.5", priority2x: false },
      { itemId: "q-core-03", bucket: "0", priority2x: false },
      { itemId: "q-core-04", bucket: "0.5", priority2x: true },
      { itemId: "q-core-05", bucket: "1", priority2x: false },
      { itemId: "q-core-06", bucket: "skip", priority2x: false },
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
    oldTopMatchCandidateId: "lepen",
    newTopMatchCandidateId: "melenchon",
    questionDeltas: [
      { itemId: "q-deep-01", bucket: "0.5", priority2x: true },
      { itemId: "q-deep-02", bucket: "-0.5", priority2x: false },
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

  it("unwraps Firestore and FieldValue across webpack CJS default-function interop and ESM named exports", async () => {
    const capturedSettings: Array<FirestoreSdkSettings | undefined> = [];
    const backingMock = new MockFirestoreClient(
      () => Date.parse("2026-12-16T18:00:00.000Z"),
    );

    class MockFieldValue {
      static increment(delta: number) {
        return backingMock.fieldValue.increment(delta);
      }
      static serverTimestamp() {
        return backingMock.fieldValue.serverTimestamp();
      }
    }

    class MockFirestoreCjs {
      static Firestore = MockFirestoreCjs;
      static FieldValue = MockFieldValue;

      constructor(settings?: FirestoreSdkSettings) {
        capturedSettings.push(settings);
      }
      doc(path: string) {
        return backingMock.doc(path);
      }
      batch() {
        return backingMock.batch();
      }
      getAll(...refs: FirestoreDocumentRefLike[]) {
        return backingMock.getAll(...refs);
      }
    }

    // 1. Webpack CJS function interop shape: top-level Firestore/FieldValue are undefined;
    //    both live ONLY on `.default` (exact Next.js 15 standalone bundle behavior).
    const webpackNamespace = {
      default: MockFirestoreCjs,
      Firestore: undefined,
      FieldValue: undefined,
    };
    const fromWebpack = resolveFirestoreExports(webpackNamespace);
    assert.equal(fromWebpack.Firestore, MockFirestoreCjs);
    assert.equal(fromWebpack.FieldValue, MockFieldValue);

    // 1b. Webpack CJS function interop where `.default` is the constructor function
    //     with `.FieldValue` attached but NO `.Firestore` self-property.
    class MockFirestoreNoSelfProp {
      static FieldValue = MockFieldValue;
      doc(path: string) {
        return backingMock.doc(path);
      }
      batch() {
        return backingMock.batch();
      }
      getAll(...refs: FirestoreDocumentRefLike[]) {
        return backingMock.getAll(...refs);
      }
    }
    const fromDefaultFnOnly = resolveFirestoreExports({
      default: MockFirestoreNoSelfProp,
    });
    assert.equal(fromDefaultFnOnly.Firestore, MockFirestoreNoSelfProp);
    assert.equal(fromDefaultFnOnly.FieldValue, MockFieldValue);

    // 2. ESM named-export shape (Node / tsx): top-level Firestore + FieldValue, no `.default`.
    const fromEsm = resolveFirestoreExports({
      Firestore: MockFirestoreCjs,
      FieldValue: MockFieldValue,
    });
    assert.equal(fromEsm.Firestore, MockFirestoreCjs);
    assert.equal(fromEsm.FieldValue, MockFieldValue);

    // 3. CJS object default and direct function export shapes.
    const fromDefaultObj = resolveFirestoreExports({
      default: { Firestore: MockFirestoreCjs, FieldValue: MockFieldValue },
    });
    assert.equal(fromDefaultObj.Firestore, MockFirestoreCjs);
    assert.equal(fromDefaultObj.FieldValue, MockFieldValue);

    const fromDirectFn = resolveFirestoreExports(MockFirestoreCjs);
    assert.equal(fromDirectFn.Firestore, MockFirestoreCjs);
    assert.equal(fromDirectFn.FieldValue, MockFieldValue);

    // 4. Real installed `@google-cloud/firestore` CJS export wrapped in webpack's `{ default }`.
    const cjsRequire = createRequire(import.meta.url);
    const realFirestoreCjs: unknown = cjsRequire("@google-cloud/firestore");
    const fromRealWebpack = resolveFirestoreExports({
      default: realFirestoreCjs,
    });
    assert.equal(typeof fromRealWebpack.Firestore, "function");
    assert.equal(typeof fromRealWebpack.FieldValue.increment, "function");
    assert.equal(typeof fromRealWebpack.FieldValue.serverTimestamp, "function");
    assert.ok(fromRealWebpack.FieldValue.increment(1));
    assert.ok(fromRealWebpack.FieldValue.serverTimestamp());

    // 5. End-to-end `createFirestoreClientFromEnv` with webpack `{ default: MockFirestoreCjs }`
    //    wires cleanly into `FirestoreShardedQuizStatsStore` for atomic writes + reads.
    const clientFromWebpack = await createFirestoreClientFromEnv(
      {
        FIRESTORE_PROJECT_ID: "france-2027-staging",
        FIRESTORE_DATABASE_ID: "(default)",
      } as unknown as NodeJS.ProcessEnv,
      async () => ({ default: MockFirestoreCjs }),
    );
    const store = new FirestoreShardedQuizStatsStore({
      client: clientFromWebpack,
      shardCount: SHARD_COUNT,
      cacheTtlMs: 45_000,
      pickShardIndex: () => 0,
    });
    await store.recordCoreCompletion(makeCorePayload());
    const totals = await store.readAggregates();
    assert.equal(totals.totalCompletions, 1);
    assert.equal(totals.topMatchCounts["lepen"], 1);

    // 6. End-to-end `createFirestoreClientFromEnv` with ESM named exports.
    await createFirestoreClientFromEnv(
      {
        GOOGLE_CLOUD_PROJECT: "france-2027-esm",
      } as unknown as NodeJS.ProcessEnv,
      async () => ({
        Firestore: MockFirestoreCjs,
        FieldValue: MockFieldValue,
      }),
    );

    assert.deepEqual(capturedSettings, [
      { databaseId: "(default)", projectId: "france-2027-staging" },
      { databaseId: "(default)", projectId: "france-2027-esm" },
    ]);

    // 7. Missing constructor or FieldValue fails with a clear diagnostic Error.
    assert.throws(() => resolveFirestoreExports(null), /Firestore constructor/);
    assert.throws(() => resolveFirestoreExports({}), /Firestore constructor/);
    assert.throws(
      () => resolveFirestoreExports({ default: {} }),
      /Firestore constructor/,
    );
    assert.throws(
      () => resolveFirestoreExports({ Firestore: MockFirestoreCjs }),
      /FieldValue/,
    );
    assert.throws(
      () =>
        resolveFirestoreExports({
          Firestore: MockFirestoreCjs,
          FieldValue: { increment: () => ({}) },
        }),
      /FieldValue/,
    );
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
          topMatchCandidateId: i % 2 === 0 ? "lepen" : "melenchon",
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
      assert.equal(questions["q-core-02"]?.m05, 1);
      assert.equal(questions["q-core-04"]?.p05, 1);
      assert.equal(questions["q-core-04"]?.priority2x, 1);
      assert.equal(questions["q-core-04"]?.total, 1);
      assert.equal(questions["q-core-02"]?.["-0.5"], undefined);
      assert.equal(questions["q-core-04"]?.["0.5"], undefined);
    }

    const totals = await store.readAggregates();
    assert.equal(totals.totalCompletions, 10);
    assert.equal(totals.topMatchCounts["lepen"], 5);
    assert.equal(totals.topMatchCounts["melenchon"], 5);

    for (let i = 0; i < SHARD_COUNT; i += 1) {
      assert.equal(totals.densityGrid[(i + 3) % DENSITY_GRID_BINS]?.[i], 1);
    }

    // Verify dot-safe keys round-tripped back to public Likert buckets
    assert.equal(totals.questionHistograms["q-core-01"]?.["-1"], 10);
    assert.equal(totals.questionHistograms["q-core-01"]?.priority2x, 10);
    assert.equal(totals.questionHistograms["q-core-02"]?.["-0.5"], 10);
    assert.equal(totals.questionHistograms["q-core-03"]?.["0"], 10);
    assert.equal(totals.questionHistograms["q-core-04"]?.["0.5"], 10);
    assert.equal(totals.questionHistograms["q-core-04"]?.priority2x, 10);
    assert.equal(totals.questionHistograms["q-core-05"]?.["1"], 10);
    assert.equal(totals.questionHistograms["q-core-06"]?.skip, 10);
    assert.equal(totals.questionHistograms["q-core-06"]?.total, 10);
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
    assert.equal(totals.topMatchCounts["lepen"], undefined);
    assert.equal(totals.topMatchCounts["melenchon"], 1);
    // Deepen question deltas recorded with dot-safe round-trip
    assert.equal(totals.questionHistograms["q-deep-01"]?.["0.5"], 1);
    assert.equal(totals.questionHistograms["q-deep-01"]?.priority2x, 1);
    assert.equal(totals.questionHistograms["q-deep-02"]?.["-0.5"], 1);

    // Extra spurious deepen decrement clamps cleanly at >= 0 on merged read
    await store.recordDeepenDelta(
      makeDeepenPayload({
        oldBinX: 10,
        oldBinY: 12,
        newBinX: 14,
        newBinY: 8,
        oldTopMatchCandidateId: "lepen",
        newTopMatchCandidateId: "melenchon",
        questionDeltas: [],
      }),
    );
    const clampedTotals = await store.readAggregates();
    assert.equal(clampedTotals.totalCompletions, 1);
    assert.equal(clampedTotals.densityGrid[12]?.[10], 0);
    assert.equal(clampedTotals.topMatchCounts["lepen"], undefined);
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

  it("resolves stricter deepen_delta burst limit bounded by global burst limit", () => {
    assert.equal(
      resolveDeepenBurstLimitPerMin(undefined, 600),
      DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN,
    );
    assert.equal(resolveDeepenBurstLimitPerMin("40", 600), 40);
    // Clamped so deepen_delta limit can never exceed global limit
    assert.equal(resolveDeepenBurstLimitPerMin("500", 100), 100);
    assert.equal(resolveDeepenBurstLimitPerMin(undefined, 50), 50);
    assert.equal(resolveDeepenBurstLimitPerMin("0", 600), 1);
    assert.equal(
      resolveDeepenBurstLimitPerMin("not-a-number", 600),
      DEFAULT_DEEPEN_BURST_LIMIT_PER_MIN,
    );
  });

  it("validates candidate slugs and quiz item IDs strictly against corpus allowlist", () => {
    const allowlist = createQuizStatsCorpusAllowlist(
      ["lepen", "melenchon"],
      ["q-core-01", "q-deep-01"],
    );

    assert.equal(
      validateQuizStatsAllowlist(
        {
          kind: "core_completion",
          topMatchCandidateId: "lepen",
          questionDeltas: [{ itemId: "q-core-01" }],
        },
        allowlist,
      ).valid,
      true,
    );

    assert.equal(
      validateQuizStatsAllowlist(
        {
          kind: "core_completion",
          topMatchCandidateId: null,
          questionDeltas: [{ itemId: "q-core-01" }],
        },
        allowlist,
      ).valid,
      true,
    );

    const badCand = validateQuizStatsAllowlist(
      {
        kind: "core_completion",
        topMatchCandidateId: "fabricated-candidate",
        questionDeltas: [{ itemId: "q-core-01" }],
      },
      allowlist,
    );
    assert.equal(badCand.valid, false);
    assert.equal(badCand.error, "unknown_candidate_id");
    assert.equal(badCand.issues[0]?.path, "topMatchCandidateId");

    const badDeepen = validateQuizStatsAllowlist(
      {
        kind: "deepen_delta",
        oldTopMatchCandidateId: "ghost-old",
        newTopMatchCandidateId: "ghost-new",
        questionDeltas: [{ itemId: "q-fabricated-99" }],
      },
      allowlist,
    );
    assert.equal(badDeepen.valid, false);
    assert.equal(badDeepen.error, "unknown_candidate_id");
    assert.equal(badDeepen.issues.length, 3);
    assert.equal(badDeepen.issues[0]?.path, "oldTopMatchCandidateId");
    assert.equal(badDeepen.issues[1]?.path, "newTopMatchCandidateId");
    assert.equal(badDeepen.issues[2]?.path, "questionDeltas.0.itemId");
    assert.equal(badDeepen.issues[2]?.code, "unknown_quiz_item_id");
  });
});

// ---------------------------------------------------------------------------
// 3b. Lazy Opt-In reCAPTCHA Enterprise Client Helper Tests
// ---------------------------------------------------------------------------

describe("recaptcha-client lazy opt-in helper (CNIL zero-tracker)", () => {
  const savedSiteKey = process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY;

  beforeEach(() => {
    delete process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY;
    resetRecaptchaClientForTests();
  });

  afterEach(() => {
    if (savedSiteKey === undefined) {
      delete process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY;
    } else {
      process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY = savedSiteKey;
    }
    resetRecaptchaClientForTests();
  });

  function createMockDom(options: {
    onAppend?: (
      script: RecaptchaScriptElementLike,
      fire: (type: "load" | "error") => void,
    ) => void;
  } = {}) {
    const createdScripts: Array<{
      script: RecaptchaScriptElementLike;
      attributes: Record<string, string>;
    }> = [];
    const listenerMap = new WeakMap<
      RecaptchaScriptElementLike,
      Record<"load" | "error", Set<() => void>>
    >();
    let createElementCalls = 0;
    let appendChildCalls = 0;

    const doc: RecaptchaDocumentLike = {
      createElement: () => {
        createElementCalls += 1;
        const listeners: Record<"load" | "error", Set<() => void>> = {
          load: new Set(),
          error: new Set(),
        };
        const attributes: Record<string, string> = {};
        const script: RecaptchaScriptElementLike = {
          src: "",
          async: false,
          defer: false,
          setAttribute: (name, value) => {
            attributes[name] = value;
          },
          addEventListener: (type, listener) => {
            listeners[type].add(listener);
          },
          removeEventListener: (type, listener) => {
            listeners[type].delete(listener);
          },
        };
        listenerMap.set(script, listeners);
        createdScripts.push({ script, attributes });
        return script;
      },
      head: {
        appendChild: (node) => {
          appendChildCalls += 1;
          const listeners = listenerMap.get(node);
          const fire = (type: "load" | "error") => {
            const handlers = listeners ? [...listeners[type]] : [];
            for (const handler of handlers) {
              handler();
            }
          };
          options.onAppend?.(node, fire);
          return node;
        },
      },
    };

    return {
      doc,
      createdScripts,
      getCreateElementCalls: () => createElementCalls,
      getAppendChildCalls: () => appendChildCalls,
    };
  }

  it("is a pure no-op with zero DOM mutations or calls when NEXT_PUBLIC_RECAPTCHA_SITE_KEY is unset", async () => {
    assert.equal(isRecaptchaClientEnabled(), false);
    assert.equal(isRecaptchaClientEnabled(""), false);
    assert.equal(isRecaptchaClientEnabled("   "), false);

    const dom = createMockDom();
    let executeCalled = false;
    const win: RecaptchaWindowLike = {
      grecaptcha: {
        enterprise: {
          ready: (cb) => cb(),
          execute: async () => {
            executeCalled = true;
            return "should-never-run";
          },
        },
      },
    };

    const tokenDefault = await getRecaptchaEnterpriseToken({
      doc: dom.doc,
      win,
    });
    const tokenEmptyOverride = await getRecaptchaEnterpriseToken({
      siteKey: "   ",
      doc: dom.doc,
      win,
    });

    assert.equal(tokenDefault, undefined);
    assert.equal(tokenEmptyOverride, undefined);
    assert.equal(dom.getCreateElementCalls(), 0);
    assert.equal(dom.getAppendChildCalls(), 0);
    assert.equal(executeCalled, false);
  });

  it("lazily injects enterprise.js and invokes grecaptcha.enterprise.execute with matching action when configured", async () => {
    const testKey = "6LeTestSiteKey/With+Chars";
    process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY = testKey;
    assert.equal(isRecaptchaClientEnabled(), true);

    const executedCalls: Array<{ siteKey: string; action: string }> = [];
    const win: RecaptchaWindowLike = {};

    const dom = createMockDom({
      onAppend: (_script, fire) => {
        queueMicrotask(() => {
          win.grecaptcha = {
            enterprise: {
              ready: (cb) => cb(),
              execute: async (key, opts) => {
                executedCalls.push({ siteKey: key, action: opts.action });
                return "enterprise-token-abc123";
              },
            },
          };
          fire("load");
        });
      },
    });

    const firstToken = await getRecaptchaEnterpriseToken({
      doc: dom.doc,
      win,
    });
    assert.equal(firstToken, "enterprise-token-abc123");
    assert.equal(dom.getCreateElementCalls(), 1);
    assert.equal(dom.getAppendChildCalls(), 1);
    assert.equal(
      dom.createdScripts[0]?.script.src,
      buildRecaptchaEnterpriseScriptUrl(testKey),
    );
    assert.equal(
      dom.createdScripts[0]?.script.src,
      `https://www.google.com/recaptcha/enterprise.js?render=${encodeURIComponent(testKey)}`,
    );
    assert.equal(dom.createdScripts[0]?.script.async, true);
    assert.equal(dom.createdScripts[0]?.script.defer, true);
    assert.equal(
      dom.createdScripts[0]?.attributes["data-recaptcha-enterprise"],
      "true",
    );
    assert.deepEqual(executedCalls, [
      { siteKey: testKey, action: DEFAULT_RECAPTCHA_EXPECTED_ACTION },
    ]);

    // Subsequent deepen_delta submission reuses loaded grecaptcha without injecting another script
    const secondToken = await getRecaptchaEnterpriseToken({
      doc: dom.doc,
      win,
    });
    assert.equal(secondToken, "enterprise-token-abc123");
    assert.equal(dom.getAppendChildCalls(), 1);
    assert.equal(executedCalls.length, 2);
  });

  it("gracefully resolves undefined on script load error, execute rejection, or timeout and allows retry", async () => {
    let attempt = 0;
    const win: RecaptchaWindowLike = {};
    const dom = createMockDom({
      onAppend: (_script, fire) => {
        attempt += 1;
        if (attempt === 1) {
          queueMicrotask(() => fire("error"));
        } else {
          queueMicrotask(() => {
            win.grecaptcha = {
              enterprise: {
                ready: (cb) => cb(),
                execute: async () => "recovered-token",
              },
            };
            fire("load");
          });
        }
      },
    });

    // First attempt fails to load script -> undefined (no throw)
    const failed = await getRecaptchaEnterpriseToken({
      siteKey: "site-key-retry",
      doc: dom.doc,
      win,
    });
    assert.equal(failed, undefined);

    // Second attempt retries script injection cleanly and succeeds
    const recovered = await getRecaptchaEnterpriseToken({
      siteKey: "site-key-retry",
      doc: dom.doc,
      win,
    });
    assert.equal(recovered, "recovered-token");
    assert.equal(dom.getAppendChildCalls(), 2);

    // Timeout when ready() never fires -> gracefully returns undefined without hanging
    const timeoutToken = await getRecaptchaEnterpriseToken({
      siteKey: "site-key-timeout",
      timeoutMs: 20,
      doc: dom.doc,
      win: {
        grecaptcha: {
          enterprise: {
            ready: () => {
              // intentionally never calls callback
            },
            execute: async () => "never-reached",
          },
        },
      },
    });
    assert.equal(timeoutToken, undefined);

    // Rejected execute() -> gracefully returns undefined
    const rejectedToken = await getRecaptchaEnterpriseToken({
      siteKey: "site-key-reject",
      doc: dom.doc,
      win: {
        grecaptcha: {
          enterprise: {
            ready: (cb) => cb(),
            execute: async () => {
              throw new Error("network failure");
            },
          },
        },
      },
    });
    assert.equal(rejectedToken, undefined);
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
    delete process.env.QUIZ_STATS_BURST_LIMIT_PER_MIN;
    delete process.env.QUIZ_STATS_DEEPEN_BURST_LIMIT_PER_MIN;
    resetQuizStatsStoreForTests();
    resetQuizBurstLimiterForTests();
    resetQuizDeepenBurstLimiterForTests();
    resetQuizCorpusAllowlistOverrideForTests();
  });

  afterEach(() => {
    process.env = { ...savedEnv };
    resetQuizStatsStoreForTests();
    resetQuizBurstLimiterForTests();
    resetQuizDeepenBurstLimiterForTests();
    resetQuizCorpusAllowlistOverrideForTests();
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
    assert.equal(unlockBody.topMatchCounts["melenchon"], 1);
    assert.equal(unlockBody.topMatchCounts["lepen"], 24);
    assert.equal(unlockBody.questionHistograms["q-core-02"]?.["-0.5"], 25);
    assert.equal(unlockBody.questionHistograms["q-core-04"]?.["0.5"], 25);
    assert.equal(unlockBody.questionHistograms["q-deep-01"]?.["0.5"], 1);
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

  it("counts no first place for a candidate below half of the item bank (D48)", async () => {
    const store = new InMemoryShardedQuizStatsStore();
    setQuizStatsStoreForTests(store);
    const corpus = getCorpusData();
    const core = corpus.quizItems.find((q) => q.tier === "core_15")?.id;
    const deepen = corpus.quizItems.find((q) => q.tier === "deepen_pool")?.id;
    assert.ok(core && deepen);

    const payloads = [
      makeCorePayload({
        topMatchCandidateId: "riner",
        questionDeltas: [{ itemId: core, bucket: "1", priority2x: false }],
      }),
      makeCorePayload({
        topMatchCandidateId: "philippe",
        questionDeltas: [{ itemId: core, bucket: "1", priority2x: false }],
      }),
      makeDeepenPayload({
        oldTopMatchCandidateId: null,
        newTopMatchCandidateId: "riner",
        questionDeltas: [{ itemId: deepen, bucket: "1", priority2x: false }],
      }),
    ];
    for (const payload of payloads) {
      const res = await POST(makeJsonPostRequest(payload));
      // The other fields are valid, so the request is accepted.
      assert.equal(res.status, 200);
      assertZeroSetCookieAndPrivacyHeaders(res);
    }
    const totals = await store.readAggregates();
    assert.deepEqual(totals.topMatchCounts, { philippe: 1 });

    // A count stored by the v0.2 formula is not published either.
    for (let i = 0; i < 25; i += 1) {
      await store.recordCoreCompletion(
        makeCorePayload({ topMatchCandidateId: "riner" }),
      );
    }
    const body = (await (
      await GET()
    ).json()) as { topMatchCounts: Record<string, number> | null };
    assert.deepEqual(body.topMatchCounts, { philippe: 1 });
  });

  it("enforces strict published-corpus allowlists for candidate slugs and quiz item IDs", async () => {
    const store = new InMemoryShardedQuizStatsStore();
    setQuizStatsStoreForTests(store);

    // Sanity-check real corpus IDs are accepted (including null topMatch)
    const corpus = getCorpusData();
    const realCandA = corpus.candidates[0]?.id;
    const realCandB = corpus.candidates[1]?.id;
    const realCoreItem = corpus.quizItems.find((q) => q.tier === "core_15")?.id;
    const realDeepenItem = corpus.quizItems.find(
      (q) => q.tier === "deepen_pool",
    )?.id;
    assert.ok(realCandA && realCandB && realCoreItem && realDeepenItem);

    const okCore = await POST(
      makeJsonPostRequest(
        makeCorePayload({
          topMatchCandidateId: realCandA,
          questionDeltas: [
            { itemId: realCoreItem, bucket: "1", priority2x: false },
          ],
        }),
      ),
    );
    assert.equal(okCore.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(okCore);

    const okNullMatch = await POST(
      makeJsonPostRequest(
        makeCorePayload({
          topMatchCandidateId: null,
          questionDeltas: [
            { itemId: realCoreItem, bucket: "skip", priority2x: false },
          ],
        }),
      ),
    );
    assert.equal(okNullMatch.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(okNullMatch);

    const okDeepen = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({
          oldTopMatchCandidateId: realCandA,
          newTopMatchCandidateId: realCandB,
          questionDeltas: [
            { itemId: realDeepenItem, bucket: "0.5", priority2x: true },
          ],
        }),
      ),
    );
    assert.equal(okDeepen.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(okDeepen);

    // Reject unknown topMatchCandidateId on core_completion
    const badTopMatchRes = await POST(
      makeJsonPostRequest(
        makeCorePayload({ topMatchCandidateId: "candidat-alpha" }),
      ),
    );
    assert.equal(badTopMatchRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(badTopMatchRes);
    const badTopMatchBody = (await badTopMatchRes.json()) as {
      error: string;
      issues: Array<{ path: string; code: string }>;
    };
    assert.equal(badTopMatchBody.error, "unknown_candidate_id");
    assert.equal(badTopMatchBody.issues[0]?.path, "topMatchCandidateId");

    // Reject unknown oldTopMatchCandidateId on deepen_delta
    const badOldTopRes = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({ oldTopMatchCandidateId: "unknown-old-slug" }),
      ),
    );
    assert.equal(badOldTopRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(badOldTopRes);
    const badOldTopBody = (await badOldTopRes.json()) as {
      error: string;
      issues: Array<{ path: string; code: string }>;
    };
    assert.equal(badOldTopBody.error, "unknown_candidate_id");
    assert.equal(badOldTopBody.issues[0]?.path, "oldTopMatchCandidateId");

    // Reject unknown newTopMatchCandidateId on deepen_delta
    const badNewTopRes = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({ newTopMatchCandidateId: "unknown-new-slug" }),
      ),
    );
    assert.equal(badNewTopRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(badNewTopRes);
    const badNewTopBody = (await badNewTopRes.json()) as {
      error: string;
      issues: Array<{ path: string; code: string }>;
    };
    assert.equal(badNewTopBody.error, "unknown_candidate_id");
    assert.equal(badNewTopBody.issues[0]?.path, "newTopMatchCandidateId");

    // Reject fabricated questionDeltas[].itemId on core_completion
    const badCoreItemRes = await POST(
      makeJsonPostRequest(
        makeCorePayload({
          questionDeltas: [
            { itemId: "q-fabricated-999", bucket: "0", priority2x: false },
          ],
        }),
      ),
    );
    assert.equal(badCoreItemRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(badCoreItemRes);
    const badCoreItemBody = (await badCoreItemRes.json()) as {
      error: string;
      issues: Array<{ path: string; code: string }>;
    };
    assert.equal(badCoreItemBody.error, "unknown_quiz_item_id");
    assert.equal(badCoreItemBody.issues[0]?.path, "questionDeltas.0.itemId");

    // Reject fabricated questionDeltas[].itemId on deepen_delta
    const badDeepenItemRes = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({
          questionDeltas: [
            { itemId: "deepen-fake-01", bucket: "1", priority2x: false },
          ],
        }),
      ),
    );
    assert.equal(badDeepenItemRes.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(badDeepenItemRes);
    const badDeepenItemBody = (await badDeepenItemRes.json()) as {
      error: string;
      issues: Array<{ path: string; code: string }>;
    };
    assert.equal(badDeepenItemBody.error, "unknown_quiz_item_id");
    assert.equal(badDeepenItemBody.issues[0]?.path, "questionDeltas.0.itemId");

    // Verify rejected payloads never polluted aggregates (still exactly 2 completions)
    const totals = await store.readAggregates();
    assert.equal(totals.totalCompletions, 2);
    assert.equal(totals.topMatchCounts["candidat-alpha"], undefined);
    assert.equal(totals.topMatchCounts["unknown-new-slug"], undefined);
    assert.equal(totals.questionHistograms["q-fabricated-999"], undefined);
    assert.equal(totals.questionHistograms["deepen-fake-01"], undefined);
  });

  it("enforces separate stricter deepen_delta burst guardrail without blocking normal core_completion", async () => {
    const store = new InMemoryShardedQuizStatsStore();
    setQuizStatsStoreForTests(store);
    setQuizBurstLimiterForTests(new AggregateBurstLimiter({ limitPerMin: 100 }));
    setQuizDeepenBurstLimiterForTests(
      new AggregateBurstLimiter({ limitPerMin: 2 }),
    );

    // Initial core_completion succeeds
    const core1 = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(core1.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(core1);

    // 2 deepen_delta writes succeed within the stricter deepen bucket
    const deepen1 = await POST(makeJsonPostRequest(makeDeepenPayload()));
    assert.equal(deepen1.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(deepen1);

    const deepen2 = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({
          oldBinX: 14,
          oldBinY: 8,
          newBinX: 15,
          newBinY: 7,
          oldTopMatchCandidateId: "melenchon",
          newTopMatchCandidateId: "glucksmann",
        }),
      ),
    );
    assert.equal(deepen2.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(deepen2);

    // 3rd deepen_delta hits HTTP 429 even if attacker rotates X-Forwarded-For / Cookie headers (zero IP/cookie keying)
    const blockedDeepen = await POST(
      makeJsonPostRequest(
        makeDeepenPayload({
          oldTopMatchCandidateId: "glucksmann",
          newTopMatchCandidateId: "philippe",
        }),
        {
          "X-Forwarded-For": "198.51.100.77",
          Cookie: "ignored=1",
        },
      ),
    );
    assert.equal(blockedDeepen.status, 429);
    assertZeroSetCookieAndPrivacyHeaders(blockedDeepen);
    assert.ok(Number(blockedDeepen.headers.get("retry-after")) >= 1);
    const blockedBody = (await blockedDeepen.json()) as { error: string };
    assert.equal(blockedBody.error, "deepen_rate_limit_exceeded");

    // Normal core_completion STILL succeeds with HTTP 200 while deepen_delta is throttled
    const core2 = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(core2.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(core2);

    // Blocked 3rd deepen_delta must NOT have shifted glucksmann -> philippe
    const totals = await store.readAggregates();
    assert.equal(totals.totalCompletions, 2);
    assert.equal(totals.topMatchCounts["glucksmann"], 1);
    assert.equal(totals.topMatchCounts["philippe"], undefined);
  });

  it("emits zero Set-Cookie headers across every response status (200, 400, 403, 413, 429, 500, 503)", async () => {
    setQuizStatsStoreForTests(new InMemoryShardedQuizStatsStore());

    // 200 (GET + POST)
    const get200 = await GET();
    assert.equal(get200.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(get200);

    const post200 = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(post200.status, 200);
    assertZeroSetCookieAndPrivacyHeaders(post200);

    // 400 (malformed JSON, schema error, allowlist error)
    const post400Json = await POST(makeJsonPostRequest("{not-valid-json"));
    assert.equal(post400Json.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(post400Json);

    const post400Allowlist = await POST(
      makeJsonPostRequest(
        makeCorePayload({ topMatchCandidateId: "nonexistent-candidate" }),
      ),
    );
    assert.equal(post400Allowlist.status, 400);
    assertZeroSetCookieAndPrivacyHeaders(post400Allowlist);

    // 413 (payload too large)
    const post413 = await POST(
      makeJsonPostRequest(makeCorePayload(), {
        "Content-Length": String(MAX_QUIZ_STATS_PAYLOAD_BYTES + 100),
      }),
    );
    assert.equal(post413.status, 413);
    assertZeroSetCookieAndPrivacyHeaders(post413);

    // 403 (opt-in reCAPTCHA missing token)
    process.env.RECAPTCHA_ENTERPRISE_ENABLED = "true";
    process.env.RECAPTCHA_PROJECT_ID = "france-2027-prod";
    process.env.RECAPTCHA_SITE_KEY = "site-key-prod";
    const post403 = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(post403.status, 403);
    assertZeroSetCookieAndPrivacyHeaders(post403);
    delete process.env.RECAPTCHA_ENTERPRISE_ENABLED;
    delete process.env.RECAPTCHA_PROJECT_ID;
    delete process.env.RECAPTCHA_SITE_KEY;

    // 429 (deepen burst + global burst)
    setQuizDeepenBurstLimiterForTests(
      new AggregateBurstLimiter({ limitPerMin: 1 }),
    );
    await POST(makeJsonPostRequest(makeDeepenPayload()));
    const post429Deepen = await POST(makeJsonPostRequest(makeDeepenPayload()));
    assert.equal(post429Deepen.status, 429);
    assertZeroSetCookieAndPrivacyHeaders(post429Deepen);
    resetQuizDeepenBurstLimiterForTests();

    // 500 (unexpected internal failure inside allowlist loader)
    setQuizCorpusAllowlistOverrideForTests(() => {
      throw new Error("simulated internal allowlist failure");
    });
    const post500 = await POST(makeJsonPostRequest(makeCorePayload()));
    assert.equal(post500.status, 500);
    assertZeroSetCookieAndPrivacyHeaders(post500);
    const body500 = (await post500.json()) as { error: string };
    assert.equal(body500.error, "internal_error");
    resetQuizCorpusAllowlistOverrideForTests();

    // 503 (storage unavailable on GET and POST) + non-PII stderr diagnostic logging
    const capturedErrorLogs: string[] = [];
    const originalConsoleError = console.error;
    console.error = (...args: unknown[]) => {
      capturedErrorLogs.push(args.map(String).join(" "));
    };
    try {
      const simulatedGetError = Object.assign(
        new Error("7 PERMISSION_DENIED: simulated store outage"),
        { code: 7 },
      );
      const simulatedPostError = Object.assign(
        new TypeError("simulated write failure"),
        { code: "ERR_STORE_WRITE" },
      );
      setQuizStatsStoreForTests({
        backendId: "memory_sharded",
        readAggregates: async () => {
          throw simulatedGetError;
        },
        recordCoreCompletion: async () => {
          throw simulatedPostError;
        },
        recordDeepenDelta: async () => {
          throw simulatedPostError;
        },
      });
      const get503 = await GET();
      assert.equal(get503.status, 503);
      assertZeroSetCookieAndPrivacyHeaders(get503);
      const post503 = await POST(
        makeJsonPostRequest(makeCorePayload(), {
          "X-Forwarded-For": "203.0.113.99",
          "User-Agent": "SensitiveAgent/9.9",
          Cookie: "secret_session=do_not_log",
        }),
      );
      assert.equal(post503.status, 503);
      assertZeroSetCookieAndPrivacyHeaders(post503);
    } finally {
      console.error = originalConsoleError;
    }

    assert.equal(capturedErrorLogs.length, 2);
    assert.match(
      capturedErrorLogs[0] ?? "",
      /^\[quiz-stats\] GET storage_unavailable: Error code=7: 7 PERMISSION_DENIED: simulated store outage$/,
    );
    assert.match(
      capturedErrorLogs[1] ?? "",
      /^\[quiz-stats\] POST storage_unavailable: TypeError code=ERR_STORE_WRITE: simulated write failure$/,
    );
    // Strict CNIL zero-PII check: logs never leak headers, IP, cookies, or payload fields
    for (const line of capturedErrorLogs) {
      assert.ok(!line.includes("203.0.113.99"));
      assert.ok(!line.includes("SensitiveAgent"));
      assert.ok(!line.includes("secret_session"));
      assert.ok(!line.includes("lepen"));
      assert.ok(!line.includes("q-core-01"));
    }
  });
});
