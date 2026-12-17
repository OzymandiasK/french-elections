import type { HydratedQuizItem } from "@/lib/data";
import {
  binCoordinatesToGrid,
  computeCoordinates,
  computeItemStanceVariance,
  onlyRankedMatches,
  rankCandidateMatches,
  topRankedCandidateId,
  type LikertResponseMap,
  type PriorityWeightMap,
} from "@/lib/math";
import type {
  CoreCompletionPayload,
  DeepenDeltaPayload,
  LikertBucketKey,
  QuestionDelta,
} from "@/lib/quiz-stats-store";
import type { LikertValue, PolicyDomain } from "@/lib/schemas";

/**
 * Pure, SSR-safe quiz ordering, anti-bias checkpoint state machine,
 * and zero-double-count `/api/quiz/stats` payload builders.
 *
 * Privacy & Hydration Invariants:
 * - Zero cookies, zero `localStorage`, zero `sessionStorage`.
 * - Random seeds (`createCryptoSeed`) must ONLY be invoked client-side on
 *   explicit user interaction (`handleStart` / `handleReset`), never during SSR.
 */

export type QuizPhase =
  | "intro"
  | "active_core"
  | "checkpoint"
  | "active_deepen"
  | "results";

export type QuizPhaseEvent =
  | "start"
  | "complete_core"
  | "start_deepen"
  | "reveal_results"
  | "finish_deepen"
  | "reset";

export interface StatsSyncSnapshot {
  binX: number;
  binY: number;
  topMatchCandidateId: string | null;
}

export interface BuildCoreCompletionPayloadParams {
  answeredItems: readonly Pick<HydratedQuizItem, "id">[];
  allQuizItems: readonly Pick<
    HydratedQuizItem,
    "id" | "domain" | "axis_weights" | "candidate_positions"
  >[];
  activeCandidateIds: readonly string[];
  responses: LikertResponseMap;
  priorities: PriorityWeightMap;
}

export interface BuildDeepenDeltaPayloadParams {
  previousSnapshot: StatsSyncSnapshot;
  alreadySubmittedItemIds: ReadonlySet<string>;
  newItems: readonly Pick<HydratedQuizItem, "id">[];
  allQuizItems: readonly Pick<
    HydratedQuizItem,
    "id" | "domain" | "axis_weights" | "candidate_positions"
  >[];
  activeCandidateIds: readonly string[];
  responses: LikertResponseMap;
  priorities: PriorityWeightMap;
}

export const DEFAULT_DEEPEN_TIE_THRESHOLD = 0.03;
/** Minimum answers before a first place enters the anonymous statistics (half of Core-15). */
export const MIN_TOP_MATCH_ANSWERS = 8;
export const MAX_CORE_COMPLETION_DELTAS = 40;
export const MAX_DEEPEN_DELTA_ITEMS = 25;

const REJECTION_SAMPLING_ATTEMPTS = 64;

// ---------------------------------------------------------------------------
// 1. Deterministic PRNG & Client-Side Crypto Seed
// ---------------------------------------------------------------------------

/**
 * Deterministic Mulberry32 PRNG producing floats uniformly in `[0, 1)`.
 */
export function createSeededRng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Generate a 32-bit unsigned random seed using `crypto.getRandomValues`
 * when available, falling back to `Math.random`.
 *
 * Must only be called client-side on user interaction (never during SSR).
 */
export function createCryptoSeed(): number {
  if (
    typeof globalThis !== "undefined" &&
    globalThis.crypto &&
    typeof globalThis.crypto.getRandomValues === "function"
  ) {
    const buf = new Uint32Array(1);
    globalThis.crypto.getRandomValues(buf);
    return (buf[0] ?? 0) >>> 0;
  }
  return Math.floor(Math.random() * 0x100000000) >>> 0;
}

// ---------------------------------------------------------------------------
// 2. Domain-Interleaved Fisher-Yates Core-15 Randomization
// ---------------------------------------------------------------------------

function fisherYatesShuffleInPlace<T>(arr: T[], rng: () => number): T[] {
  for (let i = arr.length - 1; i > 0; i -= 1) {
    const raw = rng();
    const clamped = Number.isFinite(raw) ? Math.min(Math.max(raw, 0), 0.999999999999) : 0;
    const j = Math.floor(clamped * (i + 1));
    const tmp = arr[i];
    arr[i] = arr[j] as T;
    arr[j] = tmp as T;
  }
  return arr;
}

/**
 * Count how many adjacent pairs in a sequence share the exact same `PolicyDomain`.
 */
export function countAdjacentSameDomainPairs(
  items: readonly { domain: PolicyDomain }[],
): number {
  let count = 0;
  for (let i = 1; i < items.length; i += 1) {
    if (items[i]?.domain === items[i - 1]?.domain) {
      count += 1;
    }
  }
  return count;
}

/**
 * Fisher-Yates randomization with domain interleaving so back-to-back items
 * never share the same `PolicyDomain` whenever mathematically possible
 * (`maxDomainCount <= Math.ceil(n / 2)`), and otherwise achieves the theoretical
 * minimum number of adjacent same-domain pairs (`2 * maxDomainCount - n - 1`).
 *
 * Strategy:
 * 1. When zero-adjacent interleaving is feasible, try up to 64 pure Fisher-Yates
 *    shuffles first (rejection sampling yields exact uniformity over the valid
 *    non-adjacent permutation space for typical Core-15 domain distributions).
 * 2. If rejection sampling misses (tight boundary case) or zero-adjacent is
 *    mathematically impossible, use a randomized constructive interleaver that
 *    provably guarantees the theoretical minimum adjacent same-domain pairs.
 *
 * Never mutates the input array.
 */
export function shuffleCoreItemsInterleaved<
  T extends { id: string; domain: PolicyDomain },
>(items: readonly T[], rng: () => number = Math.random): T[] {
  const n = items.length;
  if (n <= 1) {
    return [...items];
  }

  const domainCounts = new Map<PolicyDomain, number>();
  let maxDomainCount = 0;
  for (const item of items) {
    const next = (domainCounts.get(item.domain) ?? 0) + 1;
    domainCounts.set(item.domain, next);
    if (next > maxDomainCount) {
      maxDomainCount = next;
    }
  }

  const zeroAdjacentFeasible = maxDomainCount <= Math.ceil(n / 2);

  // Fast path: rejection sampling over pure Fisher-Yates permutations
  if (zeroAdjacentFeasible) {
    for (let attempt = 0; attempt < REJECTION_SAMPLING_ATTEMPTS; attempt += 1) {
      const candidate = fisherYatesShuffleInPlace([...items], rng);
      if (countAdjacentSameDomainPairs(candidate) === 0) {
        return candidate;
      }
    }
  }

  // Constructive randomized interleaver (provably optimal adjacent-pair count)
  const buckets = new Map<PolicyDomain, T[]>();
  for (const item of items) {
    const list = buckets.get(item.domain);
    if (list) {
      list.push(item);
    } else {
      buckets.set(item.domain, [item]);
    }
  }
  for (const bucket of buckets.values()) {
    fisherYatesShuffleInPlace(bucket, rng);
  }

  const domains = Array.from(buckets.keys());
  const result: T[] = [];
  let prevDomain: PolicyDomain | null = null;
  let totalRemaining = n;

  for (let step = 0; step < n; step += 1) {
    const eligibleNonPrev: PolicyDomain[] = [];
    const forcedNonPrev: PolicyDomain[] = [];
    const forcedThreshold = Math.floor((totalRemaining - 1) / 2);

    for (const domain of domains) {
      const rem = buckets.get(domain)?.length ?? 0;
      if (rem === 0) continue;
      if (domain !== prevDomain) {
        eligibleNonPrev.push(domain);
        if (rem > forcedThreshold) {
          forcedNonPrev.push(domain);
        }
      }
    }

    let chosenDomain: PolicyDomain;
    if (forcedNonPrev.length > 0) {
      chosenDomain = pickWeightedDomain(forcedNonPrev, buckets, rng);
    } else if (eligibleNonPrev.length > 0) {
      chosenDomain = pickWeightedDomain(eligibleNonPrev, buckets, rng);
    } else {
      // Only reachable when maxDomainCount > Math.ceil(n / 2) and only prevDomain remains
      chosenDomain = prevDomain as PolicyDomain;
    }

    const bucket = buckets.get(chosenDomain);
    const nextItem = bucket?.pop();
    if (nextItem) {
      result.push(nextItem);
      prevDomain = chosenDomain;
      totalRemaining -= 1;
    }
  }

  return result;
}

function pickWeightedDomain<T>(
  candidateDomains: readonly PolicyDomain[],
  buckets: ReadonlyMap<PolicyDomain, readonly T[]>,
  rng: () => number,
): PolicyDomain {
  if (candidateDomains.length === 1) {
    return candidateDomains[0] as PolicyDomain;
  }
  let totalWeight = 0;
  for (const domain of candidateDomains) {
    totalWeight += buckets.get(domain)?.length ?? 0;
  }
  const raw = rng();
  const clamped = Number.isFinite(raw) ? Math.min(Math.max(raw, 0), 0.999999999999) : 0;
  let threshold = clamped * totalWeight;
  for (const domain of candidateDomains) {
    threshold -= buckets.get(domain)?.length ?? 0;
    if (threshold < 0) {
      return domain;
    }
  }
  return candidateDomains[candidateDomains.length - 1] as PolicyDomain;
}

// ---------------------------------------------------------------------------
// 3. Domain-Aware Deepen Precision Selector
// ---------------------------------------------------------------------------

interface ScoredDeepenCandidate<T> {
  item: T;
  variance: number;
  covered: number;
  priorIg: number;
  index: number;
}

function compareScoredDeepen<T>(
  a: ScoredDeepenCandidate<T>,
  b: ScoredDeepenCandidate<T>,
): number {
  if (b.variance !== a.variance) return b.variance - a.variance;
  if (b.covered !== a.covered) return b.covered - a.covered;
  if (b.priorIg !== a.priorIg) return b.priorIg - a.priorIg;
  return a.index - b.index;
}

/**
 * Select the next unvisited `deepen_pool` item maximizing active-candidate
 * stance variance (matching `@/lib/math`), while:
 * 1. Breaking close variance ties (`maxVariance - variance <= tieThreshold`,
 *    default `0.03`) in favor of a domain different from the immediately
 *    preceding domain (`recentDomains[recentDomains.length - 1]`).
 * 2. Preventing 3 consecutive questions on the exact same domain whenever
 *    another unvisited `deepen_pool` item from a different domain exists.
 *
 * When `recentDomains` is empty, matches `selectNextDeepenItem` from
 * `@/lib/math` identically.
 */
export function selectNextDeepenItemDomainAware<
  T extends Pick<
    HydratedQuizItem,
    "id" | "tier" | "domain" | "information_gain" | "candidate_positions"
  >,
>(
  visitedIds: ReadonlySet<string>,
  allItems: readonly T[],
  activeCandidateIds: readonly string[],
  recentDomains: readonly PolicyDomain[] = [],
  tieThreshold: number = DEFAULT_DEEPEN_TIE_THRESHOLD,
): T | null {
  const activeSet = new Set(activeCandidateIds);
  const scored: ScoredDeepenCandidate<T>[] = [];

  allItems.forEach((item, index) => {
    if (item.tier !== "deepen_pool" || visitedIds.has(item.id)) {
      return;
    }
    const variance =
      Math.round(computeItemStanceVariance(item, activeCandidateIds) * 1e12) /
      1e12;
    const covered = item.candidate_positions.filter(
      (pos) => activeSet.has(pos.candidate_id) && pos.stance !== null,
    ).length;
    const priorIg = item.information_gain ?? 0;

    scored.push({
      item,
      variance,
      covered,
      priorIg,
      index,
    });
  });

  if (scored.length === 0) {
    return null;
  }

  scored.sort(compareScoredDeepen);
  const overallBest = scored[0] as ScoredDeepenCandidate<T>;

  if (recentDomains.length === 0) {
    return overallBest.item;
  }

  const lastDomain = recentDomains[recentDomains.length - 1] as PolicyDomain;
  const wouldMakeThreeInARow =
    recentDomains.length >= 2 &&
    recentDomains[recentDomains.length - 2] === lastDomain;

  if (overallBest.item.domain !== lastDomain) {
    return overallBest.item;
  }

  const effectiveThreshold =
    Number.isFinite(tieThreshold) && tieThreshold >= 0
      ? tieThreshold
      : DEFAULT_DEEPEN_TIE_THRESHOLD;

  // 1. Prefer any non-repeating domain within `tieThreshold` of max variance
  const tieBandAlternative = scored.find(
    (candidate) =>
      candidate.item.domain !== lastDomain &&
      overallBest.variance - candidate.variance <= effectiveThreshold + 1e-12,
  );
  if (tieBandAlternative) {
    return tieBandAlternative.item;
  }

  // 2. Avoid 3 consecutive questions on the same domain whenever another domain exists
  if (wouldMakeThreeInARow) {
    const anyOtherDomain = scored.find(
      (candidate) => candidate.item.domain !== lastDomain,
    );
    if (anyOtherDomain) {
      return anyOtherDomain.item;
    }
  }

  return overallBest.item;
}

// ---------------------------------------------------------------------------
// 4. Anti-Bias Checkpoint Phase Transitions
// ---------------------------------------------------------------------------

/**
 * Pure transition function for the unified anti-bias quiz state machine:
 * - `intro` -> `active_core` -> `checkpoint` -> `results`
 * - `intro` -> `active_core` -> `checkpoint` -> `active_deepen` -> `results`
 * - `results` -> `active_deepen` -> `results` (optional post-results deepening)
 * - any phase + `"reset"` -> `intro`
 */
export function transitionQuizPhase(
  current: QuizPhase,
  event: QuizPhaseEvent,
): QuizPhase {
  if (event === "reset") {
    return "intro";
  }

  switch (current) {
    case "intro":
      return event === "start" ? "active_core" : current;
    case "active_core":
      return event === "complete_core" ? "checkpoint" : current;
    case "checkpoint":
      if (event === "start_deepen") return "active_deepen";
      if (event === "reveal_results") return "results";
      return current;
    case "active_deepen":
      if (event === "reveal_results" || event === "finish_deepen") {
        return "results";
      }
      return current;
    case "results":
      return event === "start_deepen" ? "active_deepen" : current;
  }
}

export function isActiveQuestionPhase(phase: QuizPhase): boolean {
  return phase === "active_core" || phase === "active_deepen";
}

export function canReenterDeepen(
  phase: QuizPhase,
  remainingDeepenCount: number,
): boolean {
  return phase === "results" && remainingDeepenCount > 0;
}

// ---------------------------------------------------------------------------
// 5. Zero-Double-Count `/api/quiz/stats` Payload Builders
// ---------------------------------------------------------------------------

function toBucketKey(value: LikertValue | null | undefined): LikertBucketKey {
  if (value === -1) return "-1";
  if (value === -0.5) return "-0.5";
  if (value === 0) return "0";
  if (value === 0.5) return "0.5";
  if (value === 1) return "1";
  return "skip";
}

/**
 * Return `true` if the answers can support a first place in the site statistics (D48).
 * Very short or fully neutral answer sets do not carry enough information.
 */
export function canRecordTopMatch(
  itemIds: readonly string[],
  responses: LikertResponseMap,
): boolean {
  let answered = 0;
  let directional = false;
  for (const id of itemIds) {
    const value = responses[id];
    if (value === null || value === undefined) continue;
    answered += 1;
    if (value !== 0) directional = true;
  }
  return directional && answered >= MIN_TOP_MATCH_ANSWERS;
}

function computeStatsSnapshot(
  allQuizItems: readonly Pick<
    HydratedQuizItem,
    "id" | "domain" | "axis_weights" | "candidate_positions"
  >[],
  activeCandidateIds: readonly string[],
  responses: LikertResponseMap,
  priorities: PriorityWeightMap,
): StatsSyncSnapshot {
  const coords = computeCoordinates(responses, allQuizItems, priorities);
  const matches = rankCandidateMatches(
    responses,
    activeCandidateIds,
    allQuizItems,
    priorities,
  );
  const { binX, binY } = binCoordinatesToGrid(coords.x, coords.y);
  // An equal first percentage is not a first place in the statistics. The distance
  // tie-break is for the display order, and it helps softly coded candidates.
  const [first, second] = onlyRankedMatches(matches);
  const tiedForFirst =
    first !== undefined && first.matchPct === second?.matchPct;
  const canRecord =
    !tiedForFirst &&
    canRecordTopMatch(
      allQuizItems.map((item) => item.id),
      responses,
    );
  const topMatchCandidateId = canRecord ? topRankedCandidateId(matches) : null;
  return { binX, binY, topMatchCandidateId };
}

/**
 * Build a single atomic `core_completion` payload for `/api/quiz/stats`
 * covering all deduplicated answered/visited items (`1..40`, e.g., Core-15
 * plus any pre-results Deepen Precision items completed before revealing results).
 *
 * Returns `null` if `answeredItems` contains zero unique items.
 */
export function buildCoreCompletionPayload({
  answeredItems,
  allQuizItems,
  activeCandidateIds,
  responses,
  priorities,
}: BuildCoreCompletionPayloadParams): CoreCompletionPayload | null {
  const seen = new Set<string>();
  const questionDeltas: QuestionDelta[] = [];

  for (const item of answeredItems) {
    if (seen.has(item.id)) continue;
    if (questionDeltas.length >= MAX_CORE_COMPLETION_DELTAS) break;
    seen.add(item.id);
    questionDeltas.push({
      itemId: item.id,
      bucket: toBucketKey(responses[item.id]),
      priority2x: priorities[item.id] === 2,
    });
  }

  if (questionDeltas.length === 0) {
    return null;
  }

  const snapshot = computeStatsSnapshot(
    allQuizItems,
    activeCandidateIds,
    responses,
    priorities,
  );

  return {
    kind: "core_completion",
    binX: snapshot.binX,
    binY: snapshot.binY,
    topMatchCandidateId: snapshot.topMatchCandidateId,
    questionDeltas,
  };
}

/**
 * Build an incremental `deepen_delta` payload for post-results deepening,
 * strictly excluding any item IDs already submitted in `core_completion` or
 * prior `deepen_delta` calls (enforcing zero double-counting).
 *
 * Returns `null` when there are neither new question deltas nor any shift in
 * binned coordinates or top-match candidate.
 */
export function buildDeepenDeltaPayload({
  previousSnapshot,
  alreadySubmittedItemIds,
  newItems,
  allQuizItems,
  activeCandidateIds,
  responses,
  priorities,
}: BuildDeepenDeltaPayloadParams): DeepenDeltaPayload | null {
  const seen = new Set<string>();
  const questionDeltas: QuestionDelta[] = [];

  for (const item of newItems) {
    if (alreadySubmittedItemIds.has(item.id) || seen.has(item.id)) continue;
    if (questionDeltas.length >= MAX_DEEPEN_DELTA_ITEMS) break;
    seen.add(item.id);
    questionDeltas.push({
      itemId: item.id,
      bucket: toBucketKey(responses[item.id]),
      priority2x: priorities[item.id] === 2,
    });
  }

  const nextSnapshot = computeStatsSnapshot(
    allQuizItems,
    activeCandidateIds,
    responses,
    priorities,
  );

  const placementUnchanged =
    nextSnapshot.binX === previousSnapshot.binX &&
    nextSnapshot.binY === previousSnapshot.binY &&
    nextSnapshot.topMatchCandidateId === previousSnapshot.topMatchCandidateId;

  if (questionDeltas.length === 0 && placementUnchanged) {
    return null;
  }

  return {
    kind: "deepen_delta",
    oldBinX: previousSnapshot.binX,
    oldBinY: previousSnapshot.binY,
    newBinX: nextSnapshot.binX,
    newBinY: nextSnapshot.binY,
    oldTopMatchCandidateId: previousSnapshot.topMatchCandidateId,
    newTopMatchCandidateId: nextSnapshot.topMatchCandidateId,
    questionDeltas,
  };
}
