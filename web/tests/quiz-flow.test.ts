import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import {
  DENSITY_GRID_BINS,
  onlyRankedMatches,
  rankCandidateMatches,
  selectNextDeepenItem,
  type LikertResponseMap,
  type PriorityWeightMap,
} from "@/lib/math";
import { InMemoryShardedQuizStatsStore } from "@/lib/quiz-stats-store";
import type { LikertValue, PolicyDomain } from "@/lib/schemas";
import {
  buildCoreCompletionPayload,
  buildDeepenDeltaPayload,
  canReenterDeepen,
  countAdjacentSameDomainPairs,
  createCryptoSeed,
  createSeededRng,
  DEFAULT_DEEPEN_TIE_THRESHOLD,
  isActiveQuestionPhase,
  selectNextDeepenItemDomainAware,
  shuffleCoreItemsInterleaved,
  transitionQuizPhase,
  type QuizPhase,
} from "@/components/quiz/ordering";

// ---------------------------------------------------------------------------
// Test Fixtures
// ---------------------------------------------------------------------------

interface MockCoreItem {
  id: string;
  domain: PolicyDomain;
}

interface MockDeepenItem {
  id: string;
  tier: "core_15" | "deepen_pool";
  domain: PolicyDomain;
  information_gain: number | null;
  axis_weights: { x: number; y: number };
  candidate_positions: Array<{
    candidate_id: string;
    stance: LikertValue | null;
    source_urls: string[];
    linked_claim_ids: string[];
  }>;
}

function makeRealisticCore15(): MockCoreItem[] {
  const domains: PolicyDomain[] = [
    "economy_tax",
    "economy_tax",
    "budget_debt",
    "budget_debt",
    "energy_climate",
    "energy_climate",
    "immigration",
    "immigration",
    "security_justice",
    "security_justice",
    "education",
    "education",
    "health",
    "health",
    "europe_foreign",
  ];
  return domains.map((domain, idx) => ({
    id: `q-core-${String(idx + 1).padStart(2, "0")}`,
    domain,
  }));
}

function makeDeepenItem(
  id: string,
  domain: PolicyDomain,
  stances: Record<string, LikertValue | null>,
  opts: {
    tier?: "core_15" | "deepen_pool";
    information_gain?: number | null;
    axis_weights?: { x: number; y: number };
  } = {},
): MockDeepenItem {
  return {
    id,
    tier: opts.tier ?? "deepen_pool",
    domain,
    information_gain: opts.information_gain ?? 0.5,
    axis_weights: opts.axis_weights ?? { x: 0.7, y: 0.3 },
    candidate_positions: Object.entries(stances).map(
      ([candidate_id, stance]) => ({
        candidate_id,
        stance,
        source_urls: [],
        linked_claim_ids: [],
      }),
    ),
  };
}

// ---------------------------------------------------------------------------
// 1. Deterministic PRNG & Crypto Seed
// ---------------------------------------------------------------------------

describe("createSeededRng and createCryptoSeed", () => {
  it("produces deterministic Mulberry32 sequences in [0, 1)", () => {
    const rngA = createSeededRng(20270425);
    const rngB = createSeededRng(20270425);
    const rngC = createSeededRng(20270426);

    const seqA = Array.from({ length: 32 }, () => rngA());
    const seqB = Array.from({ length: 32 }, () => rngB());
    const seqC = Array.from({ length: 32 }, () => rngC());

    assert.deepEqual(seqA, seqB);
    assert.notDeepEqual(seqA, seqC);
    for (const v of seqA) {
      assert.ok(v >= 0 && v < 1, `Expected float in [0, 1), got ${v}`);
    }
  });

  it("generates valid unsigned 32-bit seeds via createCryptoSeed", () => {
    const seeds = new Set<number>();
    for (let i = 0; i < 16; i += 1) {
      const s = createCryptoSeed();
      assert.equal(Number.isInteger(s), true);
      assert.ok(s >= 0 && s <= 0xffffffff);
      seeds.add(s);
    }
    assert.ok(seeds.size > 1, "Expected crypto seeds to vary across calls");
  });
});

// ---------------------------------------------------------------------------
// 2. Domain-Interleaved Fisher-Yates Randomization
// ---------------------------------------------------------------------------

describe("shuffleCoreItemsInterleaved", () => {
  it("produces zero adjacent same-domain pairs on realistic 15-item sets across 200 seeds", () => {
    const items = makeRealisticCore15();
    const originalSnapshot = items.map((i) => ({ ...i }));

    for (let seed = 1; seed <= 200; seed += 1) {
      const shuffled = shuffleCoreItemsInterleaved(items, createSeededRng(seed));
      assert.equal(shuffled.length, items.length);
      assert.equal(
        countAdjacentSameDomainPairs(shuffled),
        0,
        `Seed ${seed} produced adjacent same-domain items`,
      );
      assert.deepEqual(
        shuffled.map((i) => i.id).sort(),
        items.map((i) => i.id).sort(),
      );
    }

    // Input array must never be mutated
    assert.deepEqual(items, originalSnapshot);
  });

  it("produces zero adjacent same-domain pairs on the real published Core-15 corpus", () => {
    const corpus = getCorpusData();
    const core15 = corpus.quizItems.filter((item) => item.tier === "core_15");
    assert.equal(core15.length, 15);

    const maxCount = Math.max(
      ...Array.from(
        core15.reduce((acc, item) => {
          acc.set(item.domain, (acc.get(item.domain) ?? 0) + 1);
          return acc;
        }, new Map<PolicyDomain, number>()).values(),
      ),
    );
    const expectedMinAdj = Math.max(0, 2 * maxCount - core15.length - 1);

    for (let seed = 100; seed < 150; seed += 1) {
      const shuffled = shuffleCoreItemsInterleaved(core15, createSeededRng(seed));
      assert.equal(shuffled.length, 15);
      assert.equal(countAdjacentSameDomainPairs(shuffled), expectedMinAdj);
    }
  });

  it("achieves zero adjacent pairs on tight boundary (8 of 15 in one domain) and theoretical minimum when impossible", () => {
    // Tight feasible boundary: 8 economy_tax + 7 other = 15 (maxCount === ceil(15/2) === 8)
    const tightItems: MockCoreItem[] = [
      ...Array.from({ length: 8 }, (_, i) => ({
        id: `eco-${i}`,
        domain: "economy_tax" as PolicyDomain,
      })),
      ...Array.from({ length: 7 }, (_, i) => ({
        id: `oth-${i}`,
        domain: (i % 2 === 0 ? "energy_climate" : "budget_debt") as PolicyDomain,
      })),
    ];

    for (let seed = 1; seed <= 50; seed += 1) {
      const shuffled = shuffleCoreItemsInterleaved(
        tightItems,
        createSeededRng(seed),
      );
      assert.equal(shuffled.length, 15);
      assert.equal(
        countAdjacentSameDomainPairs(shuffled),
        0,
        `Tight boundary seed ${seed} failed to avoid adjacent same-domain pairs`,
      );
    }

    // Mathematically impossible: 10 economy_tax + 5 other = 15 -> min adjacent = 2*10 - 15 - 1 = 4
    const impossibleItems: MockCoreItem[] = [
      ...Array.from({ length: 10 }, (_, i) => ({
        id: `eco-${i}`,
        domain: "economy_tax" as PolicyDomain,
      })),
      ...Array.from({ length: 5 }, (_, i) => ({
        id: `soc-${i}`,
        domain: "budget_debt" as PolicyDomain,
      })),
    ];

    for (let seed = 1; seed <= 50; seed += 1) {
      const shuffled = shuffleCoreItemsInterleaved(
        impossibleItems,
        createSeededRng(seed),
      );
      assert.equal(shuffled.length, 15);
      assert.equal(countAdjacentSameDomainPairs(shuffled), 4);
    }
  });

  it("is deterministic for a given seed and statistically uniform across 1,500 seeds", () => {
    const items = makeRealisticCore15();
    const run1 = shuffleCoreItemsInterleaved(items, createSeededRng(42));
    const run2 = shuffleCoreItemsInterleaved(items, createSeededRng(42));
    const run3 = shuffleCoreItemsInterleaved(items, createSeededRng(43));

    assert.deepEqual(
      run1.map((i) => i.id),
      run2.map((i) => i.id),
    );
    assert.notDeepEqual(
      run1.map((i) => i.id),
      run3.map((i) => i.id),
    );

    const trials = 1500;
    const firstPosCounts = new Map<string, number>();
    const posSums = new Map<string, number>();
    for (const item of items) {
      firstPosCounts.set(item.id, 0);
      posSums.set(item.id, 0);
    }

    for (let seed = 1; seed <= trials; seed += 1) {
      const shuffled = shuffleCoreItemsInterleaved(items, createSeededRng(seed));
      const firstId = shuffled[0]?.id;
      if (firstId) {
        firstPosCounts.set(firstId, (firstPosCounts.get(firstId) ?? 0) + 1);
      }
      shuffled.forEach((item, idx) => {
        posSums.set(item.id, (posSums.get(item.id) ?? 0) + idx);
      });
    }

    // Expected first-position count is 1500 / 15 = 100; expected mean position is 7.0
    for (const item of items) {
      const firstCount = firstPosCounts.get(item.id) ?? 0;
      const meanPos = (posSums.get(item.id) ?? 0) / trials;
      assert.ok(
        firstCount >= 55 && firstCount <= 155,
        `Item ${item.id} appeared first ${firstCount} times (expected ~100)`,
      );
      assert.ok(
        meanPos >= 6.4 && meanPos <= 7.6,
        `Item ${item.id} mean position was ${meanPos.toFixed(2)} (expected ~7.0)`,
      );
    }
  });

  it("handles empty and single-item inputs safely", () => {
    assert.deepEqual(shuffleCoreItemsInterleaved([], createSeededRng(1)), []);
    const single: MockCoreItem[] = [{ id: "q-1", domain: "economy_tax" }];
    const out = shuffleCoreItemsInterleaved(single, createSeededRng(1));
    assert.deepEqual(out, single);
    assert.notEqual(out, single);
  });
});

// ---------------------------------------------------------------------------
// 3. Domain-Aware Deepen Selector
// ---------------------------------------------------------------------------

describe("selectNextDeepenItemDomainAware", () => {
  const candidates = ["cand-a", "cand-b", "cand-c", "cand-d"];

  it("matches selectNextDeepenItem from @/lib/math identically when recentDomains is empty", () => {
    const corpus = getCorpusData();
    const activeIds = corpus.candidates.map((c) => c.id);
    const visited = new Set(
      corpus.quizItems
        .filter((item) => item.tier === "core_15")
        .map((item) => item.id),
    );

    const baseline = selectNextDeepenItem(visited, corpus.quizItems, activeIds);
    const domainAware = selectNextDeepenItemDomainAware(
      visited,
      corpus.quizItems,
      activeIds,
      [],
    );
    assert.equal(domainAware?.id, baseline?.id);
  });

  it("breaks close variance ties (<= 0.03) in favor of a non-repeating domain", () => {
    // 10 candidates give exact discrete variances with Δvar = 0.0275 <= 0.03:
    // d-eco:  [-1,-1,-1,-1, 1, 1, 1, 1, -0.5, 0.5] -> var = 0.8500
    // d-ecol: [-1,-1,-1,-1, 1, 1, 1, 1, -0.5, 0  ] -> var = 0.8225 (Δvar = 0.0275)
    // d-soc:  [-0.5,-0.5,-0.5,-0.5, 0.5, 0.5, 0.5, 0.5, 0, 0] -> var = 0.2000
    const tenCands = [
      "c1",
      "c2",
      "c3",
      "c4",
      "c5",
      "c6",
      "c7",
      "c8",
      "c9",
      "c10",
    ];
    const items: MockDeepenItem[] = [
      makeDeepenItem("d-eco", "economy_tax", {
        c1: -1,
        c2: -1,
        c3: -1,
        c4: -1,
        c5: 1,
        c6: 1,
        c7: 1,
        c8: 1,
        c9: -0.5,
        c10: 0.5,
      }),
      makeDeepenItem("d-ecol", "energy_climate", {
        c1: -1,
        c2: -1,
        c3: -1,
        c4: -1,
        c5: 1,
        c6: 1,
        c7: 1,
        c8: 1,
        c9: -0.5,
        c10: 0,
      }),
      makeDeepenItem("d-soc", "budget_debt", {
        c1: -0.5,
        c2: -0.5,
        c3: -0.5,
        c4: -0.5,
        c5: 0.5,
        c6: 0.5,
        c7: 0.5,
        c8: 0.5,
        c9: 0,
        c10: 0,
      }),
    ];

    // Without recentDomains, d-eco wins on raw variance (0.8500 > 0.8225)
    assert.equal(
      selectNextDeepenItemDomainAware(new Set(), items, tenCands, [])?.id,
      "d-eco",
    );

    // With immediately preceding domain = economy_tax, d-ecol wins because Δvar = 0.0275 <= 0.03
    assert.equal(
      selectNextDeepenItemDomainAware(
        new Set(),
        items,
        tenCands,
        ["economy_tax"],
        DEFAULT_DEEPEN_TIE_THRESHOLD,
      )?.id,
      "d-ecol",
    );

    // With stricter threshold (0.01), d-eco keeps the win because Δvar > 0.01 and < 2 consecutive
    assert.equal(
      selectNextDeepenItemDomainAware(
        new Set(),
        items,
        tenCands,
        ["economy_tax"],
        0.01,
      )?.id,
      "d-eco",
    );
  });

  it("avoids 3 consecutive questions on the same domain whenever another unvisited domain exists", () => {
    const items: MockDeepenItem[] = [
      // Highest variance (1.0), same domain as last 2
      makeDeepenItem("d-eco-high", "economy_tax", {
        "cand-a": -1,
        "cand-b": 1,
        "cand-c": -1,
        "cand-d": 1,
      }),
      // Much lower variance (0.25), different domain
      makeDeepenItem("d-imm-low", "immigration", {
        "cand-a": -0.5,
        "cand-b": 0.5,
        "cand-c": -0.5,
        "cand-d": 0.5,
      }),
    ];

    // Only 1 consecutive economy_tax -> d-eco-high wins decisively (Δvar = 0.75 > 0.03)
    assert.equal(
      selectNextDeepenItemDomainAware(new Set(), items, candidates, [
        "economy_tax",
      ])?.id,
      "d-eco-high",
    );

    // 2 consecutive economy_tax -> d-imm-low is chosen to prevent 3-in-a-row economy_tax
    assert.equal(
      selectNextDeepenItemDomainAware(new Set(), items, candidates, [
        "economy_tax",
        "economy_tax",
      ])?.id,
      "d-imm-low",
    );

    // Once d-imm-low is visited and only economy_tax remains, d-eco-high is returned gracefully
    assert.equal(
      selectNextDeepenItemDomainAware(
        new Set(["d-imm-low"]),
        items,
        candidates,
        ["economy_tax", "economy_tax"],
      )?.id,
      "d-eco-high",
    );
  });

  it("ignores core_15 items and returns null when all deepen_pool items are visited", () => {
    const items: MockDeepenItem[] = [
      makeDeepenItem(
        "c-01",
        "economy_tax",
        { "cand-a": -1, "cand-b": 1, "cand-c": -1, "cand-d": 1 },
        { tier: "core_15" },
      ),
      makeDeepenItem("d-01", "energy_climate", {
        "cand-a": -1,
        "cand-b": 1,
        "cand-c": 0,
        "cand-d": 0,
      }),
    ];

    assert.equal(
      selectNextDeepenItemDomainAware(new Set(), items, candidates)?.id,
      "d-01",
    );
    assert.equal(
      selectNextDeepenItemDomainAware(new Set(["d-01"]), items, candidates),
      null,
    );
  });
});

// ---------------------------------------------------------------------------
// 4. Anti-Bias Checkpoint State Transitions
// ---------------------------------------------------------------------------

describe("transitionQuizPhase state machine", () => {
  it("supports direct path: intro -> active_core -> checkpoint -> results", () => {
    let phase: QuizPhase = "intro";
    phase = transitionQuizPhase(phase, "start");
    assert.equal(phase, "active_core");
    assert.equal(isActiveQuestionPhase(phase), true);

    // Completing core MUST enter candidate-blind checkpoint, never straight to results
    assert.equal(transitionQuizPhase(phase, "reveal_results"), "active_core");
    phase = transitionQuizPhase(phase, "complete_core");
    assert.equal(phase, "checkpoint");
    assert.equal(isActiveQuestionPhase(phase), false);

    phase = transitionQuizPhase(phase, "reveal_results");
    assert.equal(phase, "results");
    assert.equal(canReenterDeepen(phase, 25), true);
    assert.equal(canReenterDeepen(phase, 0), false);
  });

  it("supports pre-results deepening path: intro -> active_core -> checkpoint -> active_deepen -> results", () => {
    let phase: QuizPhase = "intro";
    phase = transitionQuizPhase(phase, "start");
    phase = transitionQuizPhase(phase, "complete_core");
    phase = transitionQuizPhase(phase, "start_deepen");
    assert.equal(phase, "active_deepen");
    assert.equal(isActiveQuestionPhase(phase), true);

    // Stop anytime via reveal_results OR pool exhaustion via finish_deepen
    assert.equal(transitionQuizPhase(phase, "reveal_results"), "results");
    assert.equal(transitionQuizPhase(phase, "finish_deepen"), "results");
  });

  it("supports post-results deepen re-entry and universal reset", () => {
    let phase: QuizPhase = "results";
    phase = transitionQuizPhase(phase, "start_deepen");
    assert.equal(phase, "active_deepen");
    phase = transitionQuizPhase(phase, "reveal_results");
    assert.equal(phase, "results");

    const allPhases: QuizPhase[] = [
      "intro",
      "active_core",
      "checkpoint",
      "active_deepen",
      "results",
    ];
    for (const p of allPhases) {
      assert.equal(transitionQuizPhase(p, "reset"), "intro");
    }
  });
});

// ---------------------------------------------------------------------------
// 5. Atomic Core+Pre-Results Completion & Zero-Double-Count Deepen Delta
// ---------------------------------------------------------------------------

describe("buildCoreCompletionPayload and buildDeepenDeltaPayload", () => {
  it("builds ONE atomic core_completion payload covering 15..40 deduplicated items", () => {
    const corpus = getCorpusData();
    const activeIds = corpus.candidates.map((c) => c.id);
    const core15 = corpus.quizItems.filter((item) => item.tier === "core_15");
    const deepen25 = corpus.quizItems.filter(
      (item) => item.tier === "deepen_pool",
    );

    const responses: LikertResponseMap = {};
    const priorities: PriorityWeightMap = {};
    const likertCycle: Array<LikertValue | null> = [-1, -0.5, 0, 0.5, 1, null];

    corpus.quizItems.forEach((item, idx) => {
      responses[item.id] = likertCycle[idx % likertCycle.length];
      priorities[item.id] = idx % 3 === 0 ? 2 : 1;
    });

    // Empty answeredItems returns null (avoids invalid 0-delta POST)
    assert.equal(
      buildCoreCompletionPayload({
        answeredItems: [],
        allQuizItems: corpus.quizItems,
        activeCandidateIds: activeIds,
        responses,
        priorities,
      }),
      null,
    );

    // 1. Core-15 only (user chose "Voir mes résultats maintenant" at checkpoint)
    const coreOnly = buildCoreCompletionPayload({
      answeredItems: core15,
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities,
    });
    assert.ok(coreOnly);
    assert.equal(coreOnly.kind, "core_completion");
    assert.equal(coreOnly.questionDeltas.length, 15);
    assert.ok(coreOnly.binX >= 0 && coreOnly.binX < DENSITY_GRID_BINS);
    assert.ok(coreOnly.binY >= 0 && coreOnly.binY < DENSITY_GRID_BINS);
    // The top match is the first ranked candidate, or null if the first two share the
    // same percentage (D48). The published stances decide which case applies.
    const [first, second] = onlyRankedMatches(
      rankCandidateMatches(responses, activeIds, corpus.quizItems, priorities),
    );
    assert.ok(first);
    assert.equal(
      coreOnly.topMatchCandidateId,
      first.matchPct === second?.matchPct ? null : first.candidateId,
    );

    // 2. Core-15 + all 25 pre-results Deepen items = 40 items in ONE atomic submission
    //    (also pass a duplicate item to verify strict deduplication)
    const all40 = buildCoreCompletionPayload({
      answeredItems: [...core15, ...deepen25, core15[0]!],
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities,
    });
    assert.ok(all40);
    assert.equal(all40.kind, "core_completion");
    assert.equal(all40.questionDeltas.length, 40);
    const uniqueIds = new Set(all40.questionDeltas.map((d) => d.itemId));
    assert.equal(uniqueIds.size, 40);
  });

  it("enforces zero double-counting across core_completion + post-results deepen_delta in the stats store", async () => {
    const corpus = getCorpusData();
    const activeIds = corpus.candidates.map((c) => c.id);
    const core15 = corpus.quizItems.filter((item) => item.tier === "core_15");
    const deepenPool = corpus.quizItems.filter(
      (item) => item.tier === "deepen_pool",
    );

    const preResultsDeepen = deepenPool.slice(0, 5);
    const postResultsDeepen = deepenPool.slice(5, 8);

    const responses: LikertResponseMap = {};
    const priorities: PriorityWeightMap = {};
    for (const item of core15) {
      responses[item.id] = 1;
      priorities[item.id] = 1;
    }
    for (const item of preResultsDeepen) {
      responses[item.id] = 0.5;
      priorities[item.id] = 2;
    }

    // Step 1: User reveals results after 15 core + 5 pre-results deepen = 20 items
    const corePayload = buildCoreCompletionPayload({
      answeredItems: [...core15, ...preResultsDeepen],
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities,
    });
    assert.ok(corePayload);
    assert.equal(corePayload.questionDeltas.length, 20);

    const submittedIds = new Set(
      corePayload.questionDeltas.map((d) => d.itemId),
    );
    const prevSnapshot = {
      binX: corePayload.binX,
      binY: corePayload.binY,
      topMatchCandidateId: corePayload.topMatchCandidateId,
    };

    // No-op deepen delta when no new items and no coordinate/match shift -> returns null
    const noopDelta = buildDeepenDeltaPayload({
      previousSnapshot: prevSnapshot,
      alreadySubmittedItemIds: submittedIds,
      newItems: preResultsDeepen, // all already submitted!
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities,
    });
    assert.equal(noopDelta, null);

    // Step 2: User clicks "Affiner davantage" from Results and answers 3 more items
    for (const item of postResultsDeepen) {
      responses[item.id] = -1;
      priorities[item.id] = 2;
    }

    const deepenPayload = buildDeepenDeltaPayload({
      previousSnapshot: prevSnapshot,
      alreadySubmittedItemIds: submittedIds,
      // Deliberately include already-submitted items to verify strict exclusion
      newItems: [...preResultsDeepen, ...postResultsDeepen],
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities,
    });
    assert.ok(deepenPayload);
    assert.equal(deepenPayload.kind, "deepen_delta");
    assert.equal(deepenPayload.oldBinX, corePayload.binX);
    assert.equal(deepenPayload.oldBinY, corePayload.binY);
    assert.equal(
      deepenPayload.oldTopMatchCandidateId,
      corePayload.topMatchCandidateId,
    );
    assert.deepEqual(
      deepenPayload.questionDeltas.map((d) => d.itemId),
      postResultsDeepen.map((item) => item.id),
    );

    // Step 3: Commit both to InMemoryShardedQuizStatsStore and verify zero double-counting
    const store = new InMemoryShardedQuizStatsStore();
    await store.recordCoreCompletion(corePayload);
    const res = await store.recordDeepenDelta(deepenPayload);
    assert.equal(res.applied, true);

    const totals = await store.readAggregates();
    // Exactly 1 completion, NOT 2!
    assert.equal(totals.totalCompletions, 1);

    // Exactly 1 respondent in the entire 20x20 density grid
    const gridSum = totals.densityGrid
      .flat()
      .reduce((acc, cell) => acc + cell, 0);
    assert.equal(gridSum, 1);
    assert.equal(
      totals.densityGrid[deepenPayload.newBinY]?.[deepenPayload.newBinX],
      1,
    );

    // Exactly 23 items recorded, each counted exactly once
    assert.equal(Object.keys(totals.questionHistograms).length, 23);
    for (const item of [...core15, ...preResultsDeepen, ...postResultsDeepen]) {
      assert.equal(
        totals.questionHistograms[item.id]?.total,
        1,
        `Expected exactly 1 histogram count for ${item.id}`,
      );
    }
  });
});
