import type {
  CandidateCoordinates,
  CandidateVeracitySummary,
  Claim,
  ClaimSourceType,
  ClaimType,
  ConsensusStrength,
  DomainCoordinate,
  LikertValue,
  PolicyDomain,
  QuizItem,
  SupportTier,
} from "./schemas";
import { PARTIAL_COVERAGE_THRESHOLD } from "./coverage";
import { CORE_DOMAINS } from "./schemas";

/**
 * Exact TypeScript port of:
 * - `pipeline/src/french_elections/compass_math.py`
 * - `pipeline/src/french_elections/veracity.py`
 * - `mockups/shared/engine.js` (`resolveCollisions`, `computePollingRadius`)
 * - `mockups/v2/shared/data-v2.js` (`mineralSpectrum`)
 */

export const AXIS_MIN = -1.0;
export const AXIS_MAX = 1.0;
export const DENSITY_GRID_BINS = 20;
export const MIN_ANON_RESPONDENTS = 25;
export const DISAGREEMENT_THRESHOLD = 15.0;

export const VALID_LIKERT_VALUES: readonly LikertValue[] = [
  -1, -0.5, 0, 0.5, 1,
] as const;

export const CONSENSUS_WEIGHTS: Record<ConsensusStrength, number> = {
  high: 1.0,
  moderate: 0.6,
  contested: 0.25,
  insufficient_data: 0.0,
};

// Calibrated desaturated L’Enquête mineral-pigment left-to-right spectrum (x in [-1, +1])
const MINERAL_STOPS: ReadonlyArray<{ pos: number; rgb: [number, number, number] }> = [
  { pos: -1.0, rgb: [154, 52, 52] }, // #9A3434 bordeaux
  { pos: -0.45, rgb: [181, 103, 74] }, // #B5674A terracotta
  { pos: 0.0, rgb: [123, 114, 99] }, // #7B7263 warm ochre-slate
  { pos: 0.45, rgb: [61, 106, 115] }, // #3D6A73 muted slate-teal
  { pos: 1.0, rgb: [30, 75, 122] }, // #1E4B7A deep Prussian blue
];

// Luminous Édition Nuit dark-ground mineral-pigment spectrum (calibrated for #12161B paper)
const MINERAL_STOPS_DARK: ReadonlyArray<{ pos: number; rgb: [number, number, number] }> = [
  { pos: -1.0, rgb: [217, 104, 104] }, // #D96868 mineral carmine
  { pos: -0.45, rgb: [223, 142, 110] }, // #DF8E6E warm sienna
  { pos: 0.0, rgb: [156, 150, 138] }, // #9C968A parchment-ash neutral
  { pos: 0.45, rgb: [94, 154, 166] }, // #5E9AA6 slate-verdigris
  { pos: 1.0, rgb: [88, 142, 201] }, // #588EC9 nocturnal Prussian cerulean
];

function clamp(val: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, val));
}

function normalizeZero(val: number): number {
  return val === 0 ? 0 : val;
}

function round1(val: number): number {
  return Math.round(val * 10) / 10;
}

function toHexByte(n: number): string {
  const h = clamp(Math.round(n), 0, 255).toString(16);
  return h.length === 1 ? `0${h}` : h;
}

// ---------------------------------------------------------------------------
// Support Tiers & Consensus-Weighted Veracity (veracity.py)
// ---------------------------------------------------------------------------

/**
 * Map an empirical support score S in [0, 100] to its canonical SupportTier.
 * Bands: [0, 20), [20, 40), [40, 60), [60, 80), [80, 100].
 */
export function supportTierFromScore(score: number): SupportTier {
  if (!Number.isFinite(score) || score < 0 || score > 100) {
    throw new RangeError(`Empirical support score must be in [0, 100], got ${score}`);
  }
  if (score < 20) return "contradicted";
  if (score < 40) return "mostly_contradicted";
  if (score < 60) return "mixed_nuanced";
  if (score < 80) return "mostly_supported";
  return "supported";
}

export interface ClaimLensFilters {
  candidateId?: string | null;
  domain?: PolicyDomain | "all" | readonly PolicyDomain[] | null;
  sourceType?: ClaimSourceType | "all" | readonly ClaimSourceType[] | null;
  claimType?: ClaimType | "all" | readonly ClaimType[] | null;
  asOf?: string | null;
}

function toFilterSet<T extends string>(
  value: T | "all" | readonly T[] | null | undefined,
): Set<T> | null {
  if (value === null || value === undefined || value === "all") {
    return null;
  }
  if (Array.isArray(value)) {
    return value.length === 0 ? null : new Set(value);
  }
  return new Set([value as T]);
}

/**
 * Filter claims across all five Home Compass interactive lenses.
 */
export function filterClaims<
  T extends Pick<
    Claim,
    "candidate_id" | "domain" | "source_type" | "claim_type" | "statement_date"
  >,
>(claims: readonly T[], filters: ClaimLensFilters): T[] {
  const candId = filters.candidateId?.trim() || null;
  const domains = toFilterSet(filters.domain);
  const sources = toFilterSet(filters.sourceType);
  const types = toFilterSet(filters.claimType);
  const asOf = filters.asOf?.trim() || null;

  return claims.filter((claim) => {
    if (candId !== null && claim.candidate_id !== candId) return false;
    if (domains !== null && !domains.has(claim.domain)) return false;
    if (sources !== null && !sources.has(claim.source_type)) return false;
    if (types !== null && !types.has(claim.claim_type)) return false;
    if (asOf !== null && claim.statement_date > asOf) return false;
    return true;
  });
}

/**
 * Compute consensus-weighted headline veracity score:
 *   Veracity(F) = sum(w_{c_i} * S_i) / sum(w_{c_i})
 * with high=1.00, moderate=0.60, contested=0.25, insufficient_data=0.00 (excluded),
 * and normative_value strictly excluded.
 */
export function computeVeracityScore(
  claims: readonly Pick<Claim, "claim_type" | "evaluation">[],
): { weightedScore: number | null; scoredCount: number } {
  let weightedSum = 0;
  let totalWeight = 0;
  let scoredCount = 0;

  for (const claim of claims) {
    if (claim.claim_type === "normative_value") continue;
    const evaluation = claim.evaluation;
    if (!evaluation) continue;
    const score = evaluation.empirical_support_score;
    if (score === null || score === undefined) continue;
    const weight = CONSENSUS_WEIGHTS[evaluation.consensus_strength];
    if (weight <= 0) continue;

    weightedSum += weight * score;
    totalWeight += weight;
    scoredCount += 1;
  }

  if (scoredCount === 0 || totalWeight <= 0) {
    return { weightedScore: null, scoredCount: 0 };
  }
  return {
    weightedScore: clamp(weightedSum / totalWeight, 0, 100),
    scoredCount,
  };
}

/**
 * Summarize a candidate's consensus-weighted veracity across claim types,
 * consensus tiers, and policy domains.
 */
export function summarizeCandidateVeracity(
  candidateId: string,
  claims: readonly Pick<
    Claim,
    | "candidate_id"
    | "domain"
    | "source_type"
    | "claim_type"
    | "statement_date"
    | "evaluation"
  >[],
  filters: Omit<ClaimLensFilters, "candidateId"> = {},
): CandidateVeracitySummary {
  const scoped = filterClaims(claims, { ...filters, candidateId });
  const { weightedScore, scoredCount } = computeVeracityScore(scoped);
  const supportTier =
    weightedScore !== null ? supportTierFromScore(weightedScore) : null;

  let normativeCount = 0;
  const byConsensus: Record<ConsensusStrength, number> = {
    high: 0,
    moderate: 0,
    contested: 0,
    insufficient_data: 0,
  };

  for (const claim of scoped) {
    if (claim.claim_type === "normative_value") {
      normativeCount += 1;
      continue;
    }
    if (claim.evaluation) {
      byConsensus[claim.evaluation.consensus_strength] += 1;
    }
  }

  const byClaimType: Partial<Record<ClaimType, number>> = {};
  const verifiableTypes: readonly ClaimType[] = [
    "empirical_fact",
    "causal_policy",
    "fiscal_legal_feasibility",
  ];
  for (const ct of verifiableTypes) {
    const { weightedScore: ctScore } = computeVeracityScore(
      scoped.filter((c) => c.claim_type === ct),
    );
    if (ctScore !== null) {
      byClaimType[ct] = ctScore;
    }
  }

  const byDomain: Partial<Record<PolicyDomain, number>> = {};
  for (const dom of CORE_DOMAINS) {
    const { weightedScore: domScore } = computeVeracityScore(
      scoped.filter((c) => c.domain === dom),
    );
    if (domScore !== null) {
      byDomain[dom] = domScore;
    }
  }

  return {
    weighted_score: weightedScore,
    support_tier: supportTier,
    scored_claim_count: scoredCount,
    insufficient_data_count: byConsensus.insufficient_data,
    normative_claim_count: normativeCount,
    by_claim_type: byClaimType,
    by_consensus_strength: byConsensus,
    by_domain: byDomain,
  };
}

// ---------------------------------------------------------------------------
// 2D Political Compass Coordinates & Directional Matching (compass_math.py)
// ---------------------------------------------------------------------------

export type LikertResponseMap = Record<string, LikertValue | null | undefined>;
export type PriorityWeightMap = Record<string, 1 | 2 | undefined>;

/**
 * Compute normalized 2D political compass coordinates (X, Y) in [-1, +1]^2.
 *
 *   X = sum(p_j * a_{j,X} * u_j) / sum(p_j * |a_{j,X}|)
 *   Y = sum(p_j * a_{j,Y} * u_j) / sum(p_j * |a_{j,Y}|)
 */
export function computeCoordinates(
  responses: LikertResponseMap,
  quizItems: readonly Pick<QuizItem, "id" | "axis_weights">[],
  priorities: PriorityWeightMap = {},
): { x: number; y: number } {
  let numX = 0;
  let denX = 0;
  let numY = 0;
  let denY = 0;

  for (const item of quizItems) {
    const u = responses[item.id];
    if (u === null || u === undefined) continue;
    const p = priorities[item.id] ?? 1;
    const ax = item.axis_weights.x;
    const ay = item.axis_weights.y;
    numX += p * ax * u;
    denX += p * Math.abs(ax);
    numY += p * ay * u;
    denY += p * Math.abs(ay);
  }

  const x = denX > 0 ? normalizeZero(clamp(numX / denX, AXIS_MIN, AXIS_MAX)) : 0;
  const y = denY > 0 ? normalizeZero(clamp(numY / denY, AXIS_MIN, AXIS_MAX)) : 0;
  return { x, y };
}

export function computeReferenceDeltas(
  xy: { x: number; y: number },
  referenceXy: { x: number; y: number },
): {
  dx: number;
  dy: number;
  absDx: number;
  absDy: number;
  euclidean: number;
  manhattan: number;
} {
  const dx = normalizeZero(xy.x - referenceXy.x);
  const dy = normalizeZero(xy.y - referenceXy.y);
  return {
    dx,
    dy,
    absDx: Math.abs(dx),
    absDy: Math.abs(dy),
    euclidean: Math.hypot(dx, dy),
    manhattan: Math.abs(dx) + Math.abs(dy),
  };
}

function getCandidateStance(
  item: Pick<QuizItem, "candidate_positions">,
  candidateId: string,
): LikertValue | null {
  const found = item.candidate_positions.find(
    (pos) => pos.candidate_id === candidateId,
  );
  return found ? found.stance : null;
}

/**
 * Project a candidate into the exact same normalized 2D space as quiz respondents,
 * including per-domain breakdowns and optional CHES/MARPOR benchmark deltas.
 */
export function computeCandidateCoordinates(
  candidateId: string,
  quizItems: readonly Pick<
    QuizItem,
    "id" | "domain" | "axis_weights" | "candidate_positions"
  >[],
  chesRef?: { x: number; y: number } | null,
  marporRef?: { x: number; y: number } | null,
): CandidateCoordinates | null {
  const candidateResponses: LikertResponseMap = {};
  const itemsByDomain = new Map<
    PolicyDomain,
    Array<Pick<QuizItem, "id" | "domain" | "axis_weights" | "candidate_positions">>
  >();

  let codedCount = 0;
  for (const item of quizItems) {
    const list = itemsByDomain.get(item.domain) ?? [];
    list.push(item);
    itemsByDomain.set(item.domain, list);

    const stance = getCandidateStance(item, candidateId);
    if (stance !== null) {
      candidateResponses[item.id] = stance;
      codedCount += 1;
    }
  }

  if (codedCount === 0) {
    return null;
  }

  const overall = computeCoordinates(candidateResponses, quizItems);
  const domainBreakdowns: Partial<Record<PolicyDomain, DomainCoordinate>> = {};

  for (const [domain, domainItems] of itemsByDomain.entries()) {
    const answered = domainItems.filter(
      (item) => candidateResponses[item.id] !== undefined,
    ).length;
    if (answered === 0) continue;
    const coords = computeCoordinates(candidateResponses, domainItems);
    domainBreakdowns[domain] = {
      x: coords.x,
      y: coords.y,
      item_count: answered,
    };
  }

  const chesDeltas = chesRef
    ? computeReferenceDeltas(overall, chesRef)
    : null;
  const marporDeltas = marporRef
    ? computeReferenceDeltas(overall, marporRef)
    : null;

  return {
    x: overall.x,
    y: overall.y,
    domain_breakdowns: domainBreakdowns,
    ches_reference_x: chesRef ? chesRef.x : null,
    ches_reference_y: chesRef ? chesRef.y : null,
    ches_delta: chesDeltas ? chesDeltas.euclidean : null,
    marpor_reference_x: marporRef ? marporRef.x : null,
    marpor_reference_y: marporRef ? marporRef.y : null,
    marpor_delta: marporDeltas ? marporDeltas.euclidean : null,
    calibration_notes: null,
  };
}

export type ItemAlignment = "agree" | "partial" | "disagree";

export interface MatchBreakdownItem {
  itemId: string;
  domain: PolicyDomain;
  userStance: LikertValue;
  candidateStance: LikertValue;
  priority: 1 | 2;
  distance: number;
  itemAgreementPct: number;
  alignment: ItemAlignment;
}

export interface HybridMatchResult {
  candidateId: string;
  matchPct: number | null;
  comparedItemCount: number;
  totalWeight: number;
  weightedPoints: number;
  /** Only the ranking uses it, to separate candidates with equal percentages. */
  weightedL1Distance: number;
  /** `agree` items with identical answers. The other `agree` items differ in intensity. */
  identicalCount: number;
  agreeCount: number;
  partialCount: number;
  disagreeCount: number;
  breakdown: MatchBreakdownItem[];
}

export interface RankedMatchResult extends HybridMatchResult {
  /** Items that the respondent answered and that have candidate positions. */
  answeredItemCount: number;
  /** 1-indexed rank, or `null` when coverage is too low for a rank (D48). */
  rank: number | null;
}

/**
 * Agreement points for one item (D48). Keep equal to `pipeline/src/french_elections/config.py`.
 * A uniform random answer gets the same expected points (0.4) for each candidate stance.
 * Thus moderate coding and sharp coding give no head start.
 */
export const MATCH_POINTS = {
  identical: 1,
  sameSide: 0.75,
  oneNeutral: 0.25,
  opposed: 0,
} as const;

export function computeItemAgreement(
  userStance: number,
  candidateStance: number,
): number {
  if (userStance === candidateStance) return MATCH_POINTS.identical;
  const product = userStance * candidateStance;
  if (product > 0) return MATCH_POINTS.sameSide;
  if (product < 0) return MATCH_POINTS.opposed;
  return MATCH_POINTS.oneNeutral;
}

function classifyItemAlignment(
  userStance: number,
  candidateStance: number,
): ItemAlignment {
  if (userStance === candidateStance || userStance * candidateStance > 0) {
    return "agree";
  }
  if (userStance * candidateStance < 0) {
    return "disagree";
  }
  return "partial";
}

/**
 * Compute the directional agreement between a respondent and a candidate:
 *   Match(u, k) = 100 * sum(p_j * s(u_j, c_{k,j})) / sum(p_j)
 * `s` is the points table of `computeItemAgreement`. All points are multiples of 0.25,
 * so the sums are exact and the result is identical to `compass_math.py`.
 */
export function computeHybridMatch(
  userResponses: LikertResponseMap,
  candidateId: string,
  quizItems: readonly Pick<QuizItem, "id" | "domain" | "candidate_positions">[],
  priorities: PriorityWeightMap = {},
): HybridMatchResult {
  let weightedPoints = 0;
  let weightedL1 = 0;
  let totalWeight = 0;
  let identicalCount = 0;
  let agreeCount = 0;
  let partialCount = 0;
  let disagreeCount = 0;
  const breakdown: MatchBreakdownItem[] = [];

  for (const item of quizItems) {
    const u = userResponses[item.id];
    if (u === null || u === undefined) continue;
    const c = getCandidateStance(item, candidateId);
    if (c === null) continue;

    const p = priorities[item.id] ?? 1;
    const points = computeItemAgreement(u, c);
    const dist = Math.abs(u - c);
    weightedPoints += p * points;
    weightedL1 += p * dist;
    totalWeight += p;

    const alignment = classifyItemAlignment(u, c);
    if (alignment === "agree") {
      agreeCount += 1;
      if (u === c) identicalCount += 1;
    } else if (alignment === "partial") partialCount += 1;
    else disagreeCount += 1;

    breakdown.push({
      itemId: item.id,
      domain: item.domain,
      userStance: u,
      candidateStance: c,
      priority: p,
      distance: dist,
      itemAgreementPct: 100 * points,
      alignment,
    });
  }

  const matchPct =
    totalWeight === 0 ? null : (100 * weightedPoints) / totalWeight;

  return {
    candidateId,
    matchPct,
    comparedItemCount: breakdown.length,
    totalWeight,
    weightedPoints,
    weightedL1Distance: weightedL1,
    identicalCount,
    agreeCount,
    partialCount,
    disagreeCount,
    breakdown,
  };
}

/**
 * Return `true` if a candidate has enough documented stances to get a rank (D48):
 * a stance on at least half of the items that the respondent answered, and a stance on
 * at least half of the item bank.
 */
export function hasRankableCoverage(
  comparedItemCount: number,
  answeredItemCount: number,
  codedItemCount: number,
  bankItemCount: number,
): boolean {
  return (
    comparedItemCount > 0 &&
    comparedItemCount >= PARTIAL_COVERAGE_THRESHOLD * answeredItemCount &&
    codedItemCount >= PARTIAL_COVERAGE_THRESHOLD * bankItemCount
  );
}

// Code-unit order, as in Python. `localeCompare` can change with the visitor's locale.
function compareIds(a: string, b: string): number {
  if (a === b) return 0;
  return a < b ? -1 : 1;
}

/**
 * Rank candidates by descending agreement, as in `compass_math.py`.
 *
 * Equal percentages are separated by lower mean distance (closer intensity), then by more
 * compared items, then by id. Candidates that fail `hasRankableCoverage` come last with
 * `rank: null`. Their order never depends on their percentage.
 *
 * Pass the full item bank: the coverage rule uses all of its items.
 */
export function rankCandidateMatches(
  userResponses: LikertResponseMap,
  candidateIds: readonly string[],
  quizItems: readonly Pick<QuizItem, "id" | "domain" | "candidate_positions">[],
  priorities: PriorityWeightMap = {},
): RankedMatchResult[] {
  const bank = quizItems.filter((item) => item.candidate_positions.length > 0);
  const answeredItemCount = bank.filter((item) => {
    const u = userResponses[item.id];
    return u !== null && u !== undefined;
  }).length;

  const ranked: HybridMatchResult[] = [];
  const unranked: HybridMatchResult[] = [];
  for (const candidateId of new Set(candidateIds)) {
    const match = computeHybridMatch(
      userResponses,
      candidateId,
      quizItems,
      priorities,
    );
    const codedItemCount = bank.filter(
      (item) => getCandidateStance(item, candidateId) !== null,
    ).length;
    const rankable = hasRankableCoverage(
      match.comparedItemCount,
      answeredItemCount,
      codedItemCount,
      bank.length,
    );
    (rankable ? ranked : unranked).push(match);
  }

  ranked.sort(
    (a, b) =>
      (b.matchPct ?? 0) - (a.matchPct ?? 0) ||
      a.weightedL1Distance / a.totalWeight -
        b.weightedL1Distance / b.totalWeight ||
      b.comparedItemCount - a.comparedItemCount ||
      compareIds(a.candidateId, b.candidateId),
  );
  unranked.sort(
    (a, b) =>
      b.comparedItemCount - a.comparedItemCount ||
      compareIds(a.candidateId, b.candidateId),
  );

  return [
    ...ranked.map((m, idx) => ({ ...m, answeredItemCount, rank: idx + 1 })),
    ...unranked.map((m) => ({ ...m, answeredItemCount, rank: null })),
  ];
}

/** Keep only the candidates that have a rank, best match first. */
export function onlyRankedMatches(
  matches: readonly RankedMatchResult[],
): RankedMatchResult[] {
  return matches.filter((m) => m.rank !== null);
}

/** Return the id of the first-ranked candidate, or `null` if no candidate has a rank. */
export function topRankedCandidateId(
  matches: readonly RankedMatchResult[],
): string | null {
  return matches.find((m) => m.rank === 1)?.candidateId ?? null;
}

/**
 * Population variance (`ddof=0`) of active candidate stances on a quiz item.
 */
export function computeItemStanceVariance(
  item: Pick<QuizItem, "candidate_positions">,
  activeCandidateIds: readonly string[],
): number {
  const activeSet = new Set(activeCandidateIds);
  const stances: number[] = [];
  for (const pos of item.candidate_positions) {
    if (activeSet.has(pos.candidate_id) && pos.stance !== null) {
      stances.push(pos.stance);
    }
  }
  if (stances.length < 2) return 0;
  const mean = stances.reduce((acc, v) => acc + v, 0) / stances.length;
  const sqSum = stances.reduce((acc, v) => acc + (v - mean) ** 2, 0);
  return sqSum / stances.length;
}

/**
 * Select the next unanswered `deepen_pool` quiz item maximizing active-candidate
 * stance variance (highest information gain), with deterministic tie-breaking.
 */
export function selectNextDeepenItem<
  T extends Pick<
    QuizItem,
    "id" | "tier" | "information_gain" | "candidate_positions"
  >,
>(
  answeredIds: ReadonlySet<string>,
  quizItems: readonly T[],
  activeCandidateIds: readonly string[],
): T | null {
  const activeSet = new Set(activeCandidateIds);
  let bestItem: T | null = null;
  let bestVariance = -1;
  let bestCovered = -1;
  let bestPriorIg = -1;
  let bestIndex = Number.POSITIVE_INFINITY;

  quizItems.forEach((item, idx) => {
    if (item.tier !== "deepen_pool" || answeredIds.has(item.id)) {
      return;
    }
    const variance =
      Math.round(computeItemStanceVariance(item, activeCandidateIds) * 1e12) /
      1e12;
    const covered = item.candidate_positions.filter(
      (pos) => activeSet.has(pos.candidate_id) && pos.stance !== null,
    ).length;
    const priorIg = item.information_gain ?? 0;

    const isBetter =
      bestItem === null ||
      variance > bestVariance ||
      (variance === bestVariance && covered > bestCovered) ||
      (variance === bestVariance &&
        covered === bestCovered &&
        priorIg > bestPriorIg) ||
      (variance === bestVariance &&
        covered === bestCovered &&
        priorIg === bestPriorIg &&
        idx < bestIndex);

    if (isBetter) {
      bestItem = item;
      bestVariance = variance;
      bestCovered = covered;
      bestPriorIg = priorIg;
      bestIndex = idx;
    }
  });

  return bestItem;
}

/**
 * Quantize continuous (x, y) coordinates into discrete 2D density grid bins [0, bins - 1].
 */
export function binCoordinatesToGrid(
  x: number,
  y: number,
  bins = DENSITY_GRID_BINS,
): { binX: number; binY: number } {
  const span = AXIS_MAX - AXIS_MIN;
  const vx = clamp(x, AXIS_MIN, AXIS_MAX);
  const vy = clamp(y, AXIS_MIN, AXIS_MAX);
  const binX = clamp(Math.floor(((vx - AXIS_MIN) / span) * bins), 0, bins - 1);
  const binY = clamp(Math.floor(((vy - AXIS_MIN) / span) * bins), 0, bins - 1);
  return { binX, binY };
}

// ---------------------------------------------------------------------------
// Visual Encodings & Anti-Overlap Solver (L’Enquête Compass)
// ---------------------------------------------------------------------------

/**
 * Gentle square-root polling circle scaling (`r ∝ √poll%`) preserving Bertinian area honesty.
 */
export function computePollingRadius(
  pollingPct: number,
  minR = 19,
  maxR = 42,
): number {
  const p = clamp(Number(pollingPct) || 0, 0, 45);
  const minAnchor = Math.sqrt(1.5);
  const maxAnchor = Math.sqrt(35);
  const norm = clamp(
    (Math.sqrt(Math.max(1.5, p)) - minAnchor) / (maxAnchor - minAnchor),
    0,
    1,
  );
  return round1(minR + norm * (maxR - minR));
}

/**
 * Desaturated L’Enquête mineral-pigment left-to-right ring color for x in [-1, +1].
 *
 * Defaults to the light-paper spectrum (`#9A3434` to `#1E4B7A`) for backwards
 * compatibility, and supports the luminance-lifted Édition Nuit dark-ground
 * spectrum (`#D96868` to `#588EC9`) when `theme === "dark"`.
 */
export function mineralSpectrum(
  x: number,
  theme: "light" | "dark" = "light",
): string {
  const stops = theme === "dark" ? MINERAL_STOPS_DARK : MINERAL_STOPS;
  const val = clamp(Number(x) || 0, -1, 1);
  for (let i = 0; i < stops.length - 1; i += 1) {
    const a = stops[i];
    const b = stops[i + 1];
    if (!a || !b) continue;
    if (val >= a.pos && val <= b.pos) {
      const span = b.pos - a.pos || 1;
      const t = (val - a.pos) / span;
      const r = a.rgb[0] + (b.rgb[0] - a.rgb[0]) * t;
      const g = a.rgb[1] + (b.rgb[1] - a.rgb[1]) * t;
      const bl = a.rgb[2] + (b.rgb[2] - a.rgb[2]) * t;
      return `#${toHexByte(r)}${toHexByte(g)}${toHexByte(bl)}`;
    }
  }
  const fallback: readonly [number, number, number] =
    theme === "dark" ? [88, 142, 201] : [30, 75, 122];
  const last = stops[stops.length - 1]?.rgb ?? fallback;
  return `#${toHexByte(last[0])}${toHexByte(last[1])}${toHexByte(last[2])}`;
}

export interface CollisionNodeInput {
  id: string;
  anchorX: number;
  anchorY: number;
  r: number;
}

export interface CollisionBounds {
  minX: number;
  maxX: number;
  minY: number;
  maxY: number;
}

export interface ResolvedCollisionNode {
  id: string;
  x: number;
  y: number;
  anchorX: number;
  anchorY: number;
  r: number;
  displaced: boolean;
  dist: number;
}

/**
 * Deterministic 95-iteration tethered anti-overlap layout solver for circular compass nodes.
 * Preserves exact-coordinate anchor pins (`anchorX`, `anchorY`) whenever clusters separate.
 */
export function resolveCollisions(
  nodes: readonly CollisionNodeInput[],
  bounds: CollisionBounds,
  padding = 6,
): ResolvedCollisionNode[] {
  if (nodes.length === 0) return [];

  const items = nodes.map((n) => {
    const r = Math.max(4, n.r);
    return {
      id: n.id,
      x: clamp(n.anchorX, bounds.minX + r, bounds.maxX - r),
      y: clamp(n.anchorY, bounds.minY + r, bounds.maxY - r),
      anchorX: n.anchorX,
      anchorY: n.anchorY,
      r,
    };
  });

  const nLen = items.length;
  const totalIters = 95;
  const tetheredIters = 70;

  for (let iter = 0; iter < totalIters; iter += 1) {
    // 1. Pairwise overlap separation
    for (let i = 0; i < nLen; i += 1) {
      const a = items[i];
      if (!a) continue;
      for (let j = i + 1; j < nLen; j += 1) {
        const c = items[j];
        if (!c) continue;
        const dx = c.x - a.x;
        const dy = c.y - a.y;
        const dist = Math.hypot(dx, dy);
        const minDist = a.r + c.r + padding;

        if (dist < minDist) {
          let ux: number;
          let uy: number;
          if (dist < 0.0001) {
            const angle = (i * 2.399963 + j * 1.17) % (Math.PI * 2);
            ux = Math.cos(angle);
            uy = Math.sin(angle);
          } else {
            ux = dx / dist;
            uy = dy / dist;
          }
          const overlap = (minDist - dist) * 0.52;
          a.x -= ux * overlap;
          a.y -= uy * overlap;
          c.x += ux * overlap;
          c.y += uy * overlap;
        }
      }
    }

    // 2. Gentle tether back toward exact coordinate anchor
    if (iter < tetheredIters) {
      const tetherStrength = 0.055 * (1 - iter / tetheredIters) + 0.015;
      for (const node of items) {
        node.x += (node.anchorX - node.x) * tetherStrength;
        node.y += (node.anchorY - node.y) * tetherStrength;
      }
    }

    // 3. Clamp inside plot bounds
    for (const it of items) {
      const loX = bounds.minX + it.r;
      const hiX = bounds.maxX - it.r;
      const loY = bounds.minY + it.r;
      const hiY = bounds.maxY - it.r;
      it.x = loX <= hiX ? clamp(it.x, loX, hiX) : (bounds.minX + bounds.maxX) * 0.5;
      it.y = loY <= hiY ? clamp(it.y, loY, hiY) : (bounds.minY + bounds.maxY) * 0.5;
    }
  }

  return items.map((it) => {
    const dist = Math.hypot(it.x - it.anchorX, it.y - it.anchorY);
    return {
      id: it.id,
      x: round1(it.x),
      y: round1(it.y),
      anchorX: round1(it.anchorX),
      anchorY: round1(it.anchorY),
      r: it.r,
      displaced: dist > 2.5,
      dist: round1(dist),
    };
  });
}
