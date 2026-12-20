"""Consensus-weighted empirical veracity aggregation and compass-lens filtering.

Implements Decisions D07 (2D scoring rubric), D08 (consensus-weighted headline veracity
aggregation), D23 (Home Compass interactive lenses), and `docs/methodology.md` §2.2–§2.3.

Exact parity with Phase 0 (`mockups/shared/engine.js`) and `french_elections.config`:
- `high`              -> weight `1.00`
- `moderate`          -> weight `0.60`
- `contested`         -> weight `0.25`
- `insufficient_data` -> weight `0.00` (excluded from headline average)
- `normative_value`   -> excluded from veracity scoring (`evaluation=None`)

Veracity review fixes (2026-12-20):
- P1-5 (interval for each score): a seeded percentile bootstrap gives a 95 % interval.
  The procedure is the same as the review's `stats.py`, so a replay gives its numbers.
- P2-10 (balanced view): a score in which each domain x claim-type cell has equal weight.
- P2-12 (weights and band edges): a weight-sensitivity table and a near-band-edge rule.
- P3-16 (timeline filter): `filter_claims(as_of=...)` also drops later citations.
"""

from __future__ import annotations

import math
import random
from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime

from french_elections.config import CONSENSUS_WEIGHTS
from french_elections.schemas import (
    CandidateVeracitySummary,
    Citation,
    Claim,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    PolicyDomain,
    SupportTier,
    support_tier_from_score,
)

# P1-5 (interval for each score): parameters of the review's bootstrap (`stats.py`).
BOOTSTRAP_SEED: int = 20261220
BOOTSTRAP_RESAMPLES: int = 10_000
CI_LEVEL: float = 0.95

# Same threshold as the web (`MIN_RELIABLE_VERACITY_CLAIMS` in `web/src/lib/coverage.ts`).
FEW_CLAIMS_THRESHOLD: int = 8

# P2-12 (band edges): the bands are half-open, [0,20), [20,40), [40,60), [60,80), [80,100].
BAND_EDGES: tuple[float, ...] = (20.0, 40.0, 60.0, 80.0)
NEAR_BAND_EDGE_MARGIN: float = 1.0

# P2-12 (weight sensitivity): the weight schemes of the review's `stats.py`, in a fixed order.
WEIGHT_SCHEMES: dict[str, dict[str, float]] = {
    "base": dict(CONSENSUS_WEIGHTS),
    "equal": {"high": 1.0, "moderate": 1.0, "contested": 1.0, "insufficient_data": 0.0},
    "strict": {"high": 1.0, "moderate": 0.5, "contested": 0.0, "insufficient_data": 0.0},
    "steep": {"high": 1.0, "moderate": 0.5, "contested": 0.1, "insufficient_data": 0.0},
    "mild": {"high": 1.0, "moderate": 0.75, "contested": 0.5, "insufficient_data": 0.0},
    "high_only": {"high": 1.0, "moderate": 0.0, "contested": 0.0, "insufficient_data": 0.0},
}

# The support tiers from low to high, for `ci_tiers`.
_TIER_ORDER: tuple[SupportTier, ...] = (
    SupportTier.CONTRADICTED,
    SupportTier.MOSTLY_CONTRADICTED,
    SupportTier.MIXED_NUANCED,
    SupportTier.MOSTLY_SUPPORTED,
    SupportTier.SUPPORTED,
)


def _normalize_enum_filter[EnumT: (PolicyDomain, ClaimSourceType, ClaimType)](
    value: EnumT | str | Collection[EnumT | str] | None,
    enum_cls: type[EnumT],
) -> frozenset[EnumT] | None:
    """Normalize an optional single-or-multi enum filter value (treating `'all'` as unfiltered)."""
    if value is None:
        return None
    if isinstance(value, enum_cls):
        return frozenset({value})
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped or stripped.casefold() == "all":
            return None
        return frozenset({enum_cls(stripped)})

    members: set[EnumT] = set()
    for item in value:
        if isinstance(item, enum_cls):
            members.add(item)
        elif isinstance(item, str):
            stripped = item.strip()
            if stripped.casefold() == "all":
                return None
            members.add(enum_cls(stripped))
        else:
            raise TypeError(
                f"Expected {enum_cls.__name__} or str in filter collection, "
                f"got {type(item).__name__}"
            )
    return frozenset(members)


def _normalize_as_of(as_of: date | datetime | None) -> date | None:
    """Coerce an optional `date` or `datetime` timeline cutoff to a `date`."""
    if as_of is None:
        return None
    if isinstance(as_of, datetime):
        return as_of.date()
    if isinstance(as_of, date):
        return as_of
    raise TypeError(f"as_of must be a date or datetime, got {type(as_of).__name__}")


def compute_veracity_score(claims: Sequence[Claim]) -> tuple[float | None, int]:
    """Compute the consensus-weighted veracity mean and scored claim count `N`.

    Formula (`docs/methodology.md` §2.3):

        Veracity(F) = sum(w_{c_i} * S_i) / sum(w_{c_i})

    where the sum ranges over claims with:
    - `claim.claim_type != ClaimType.NORMATIVE_VALUE`,
    - `claim.evaluation is not None`,
    - `claim.evaluation.empirical_support_score is not None`, and
    - consensus weight `w_{c_i} = CONSENSUS_WEIGHTS[consensus_strength.value] > 0.0`
      (`high=1.00`, `moderate=0.60`, `contested=0.25`; `insufficient_data=0.00` excluded).

    Args:
        claims: Sequence of validated `Claim` records for a candidate or filter slice.

    Returns:
        Tuple of `(weighted_score, scored_claim_count)`. Returns `(None, 0)` when no
        verifiable claim with positive consensus weight is present.
    """
    weighted_sum = 0.0
    total_weight = 0.0
    scored_count = 0

    for claim in claims:
        if claim.claim_type == ClaimType.NORMATIVE_VALUE:
            continue
        evaluation = claim.evaluation
        if evaluation is None:
            continue
        score = evaluation.empirical_support_score
        if score is None:
            continue
        weight = CONSENSUS_WEIGHTS[evaluation.consensus_strength.value]
        if weight <= 0.0:
            continue

        weighted_sum += weight * score
        total_weight += weight
        scored_count += 1

    if scored_count == 0 or total_weight <= 0.0:
        return None, 0

    # Clamp to [0.0, 100.0] to prevent IEEE-754 rounding overshoot (e.g. 100.00000000000001).
    weighted_mean = max(0.0, min(100.0, weighted_sum / total_weight))
    return weighted_mean, scored_count


def filter_claims(
    claims: Sequence[Claim],
    *,
    candidate_id: str | None = None,
    domain: PolicyDomain | str | Collection[PolicyDomain | str] | None = None,
    source_type: ClaimSourceType | str | Collection[ClaimSourceType | str] | None = None,
    claim_type: ClaimType | str | Collection[ClaimType | str] | None = None,
    as_of: date | datetime | None = None,
) -> list[Claim]:
    """Filter claims according to all D23 Home Compass interactive lenses.

    Supports filtering by candidate, policy domain, source stream (official program vs.
    public statements vs. party platform vs. parliamentary record), epistemic claim type,
    and campaign timeline cutoff (`statement_date <= as_of`). Passing `None` or `"all"`
    leaves a lens unfiltered.

    P3-16 (timeline filter on evidence): when `as_of` is set, the function also drops the
    citations published after `as_of` (see `citation_is_after`). It returns copies of the
    claims that lose a citation and does not change the input claims. The score S stays.

    Args:
        claims: Input sequence of `Claim` records.
        candidate_id: Optional candidate slug to restrict results to.
        domain: Optional `PolicyDomain`, slug string, `"all"`, or collection of domains.
        source_type: Optional `ClaimSourceType`, string, `"all"`, or collection of types.
        claim_type: Optional `ClaimType`, string, `"all"`, or collection of claim types.
        as_of: Optional timeline cutoff date (inclusive: `claim.statement_date <= as_of`).

    Returns:
        Filtered list of `Claim` records preserving input order. A claim that loses a
        citation is a copy; the other claims are the input objects.

    Raises:
        ValueError: If an invalid enum string is supplied for `domain`, `source_type`,
            or `claim_type`.
    """
    cand_filter = candidate_id.strip() if isinstance(candidate_id, str) else None
    if cand_filter == "":
        cand_filter = None

    domain_set = _normalize_enum_filter(domain, PolicyDomain)
    source_set = _normalize_enum_filter(source_type, ClaimSourceType)
    claim_type_set = _normalize_enum_filter(claim_type, ClaimType)
    cutoff = _normalize_as_of(as_of)

    filtered: list[Claim] = []
    for claim in claims:
        if cand_filter is not None and claim.candidate_id != cand_filter:
            continue
        if domain_set is not None and claim.domain not in domain_set:
            continue
        if source_set is not None and claim.source_type not in source_set:
            continue
        if claim_type_set is not None and claim.claim_type not in claim_type_set:
            continue
        if cutoff is not None and claim.statement_date > cutoff:
            continue
        filtered.append(claim if cutoff is None else drop_later_citations(claim, cutoff))

    return filtered


def citation_is_after(citation: Citation, as_of: date | datetime) -> bool:
    """Return True when a citation has a publication date after `as_of`.

    P3-16 (timeline filter on evidence). The rule:
    - Use `Citation.published_on` when it is set: the citation is after when that date is
      after `as_of`.
    - Else use `Citation.year`: the citation is after when the year is after the year of
      `as_of`. A citation of the same year stays.
    - A citation with no date stays.
    """
    cutoff = _normalize_as_of(as_of)
    assert cutoff is not None
    if citation.published_on is not None:
        return citation.published_on > cutoff
    if citation.year is not None:
        return citation.year > cutoff.year
    return False


def drop_later_citations(claim: Claim, as_of: date | datetime) -> Claim:
    """Return the claim without the citations published after `as_of`.

    The function does not change `claim`. It returns `claim` itself when no citation is
    after `as_of`, else a copy with the kept citations in their input order.
    """
    kept = [c for c in claim.citations if not citation_is_after(c, as_of)]
    if len(kept) == len(claim.citations):
        return claim
    return claim.model_copy(update={"citations": kept})


def count_claims_with_later_evidence(claims: Sequence[Claim], as_of: date | datetime) -> int:
    """Count the claims dated on or before `as_of` that cite evidence published after it."""
    cutoff = _normalize_as_of(as_of)
    assert cutoff is not None
    return sum(
        1
        for claim in claims
        if claim.statement_date <= cutoff
        and any(citation_is_after(c, cutoff) for c in claim.citations)
    )


# ---------------------------------------------------------------------------
# P1-5 (interval), P2-10 (balanced view), P2-12 (weights and band edges)
# ---------------------------------------------------------------------------


def scored_items(
    claims: Sequence[Claim], weights: Mapping[str, float] = CONSENSUS_WEIGHTS
) -> list[tuple[float, float]]:
    """Return the `(weight, score)` pairs of the scored claims, in input order.

    A claim is scored when it is not normative, has a score S and has a weight above 0.
    These are the claims of `compute_veracity_score` (with the given weights).
    """
    items: list[tuple[float, float]] = []
    for claim in claims:
        if claim.claim_type == ClaimType.NORMATIVE_VALUE or claim.evaluation is None:
            continue
        score = claim.evaluation.empirical_support_score
        if score is None:
            continue
        weight = weights[claim.evaluation.consensus_strength.value]
        if weight <= 0.0:
            continue
        items.append((weight, float(score)))
    return items


def compute_weighted_score(
    claims: Sequence[Claim], weights: Mapping[str, float] = CONSENSUS_WEIGHTS
) -> tuple[float | None, int, float]:
    """Return `(score, scored_claim_count, weight_sum)` for a weight scheme.

    With the default weights, the score is equal to `compute_veracity_score`.
    The score is None when no claim is scored.
    """
    items = scored_items(claims, weights)
    weight_sum = 0.0
    weighted_sum = 0.0
    for weight, score in items:
        weighted_sum += weight * score
        weight_sum += weight
    if not items or weight_sum <= 0.0:
        return None, 0, 0.0
    return max(0.0, min(100.0, weighted_sum / weight_sum)), len(items), weight_sum


def quantile_linear(sorted_values: Sequence[float], q: float) -> float:
    """Return the linear-interpolation quantile `q` of sorted values (NumPy "linear")."""
    n = len(sorted_values)
    if n == 0:
        raise ValueError("Cannot compute the quantile of an empty sequence")
    if n == 1:
        return sorted_values[0]
    pos = q * (n - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_values[lo] + frac * (sorted_values[hi] - sorted_values[lo])


def bootstrap_draws(
    claims_by_candidate: Mapping[str, Sequence[Claim]],
    *,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
    weights: Mapping[str, float] = CONSENSUS_WEIGHTS,
) -> dict[str, list[float]]:
    """Return the bootstrap draws of the weighted score of each candidate.

    P1-5 (interval for each score). The procedure is the procedure of the review's
    `stats.py` (`bootstrap_candidates`), so that a replay gives the same numbers:
    - One `random.Random(seed)` generator serves all candidates.
    - The candidates come in sorted order of `candidate_id`.
    - For each candidate, each resample draws `n` scored claims with replacement
      (`randrange(n)`), where `n` is the number of scored claims of the candidate.
    - A candidate with no scored claim gets no draws and uses no random numbers.

    The claims of each candidate must be in corpus order (the order of claims.json).
    """
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {}
    for candidate_id in sorted(claims_by_candidate):
        items = scored_items(claims_by_candidate[candidate_id], weights)
        n = len(items)
        if n == 0:
            draws[candidate_id] = []
            continue
        ws = [w for w, _ in items]
        wxs = [w * s for w, s in items]
        randrange = rng.randrange
        candidate_draws: list[float] = []
        for _ in range(resamples):
            sum_w = 0.0
            sum_wx = 0.0
            for _ in range(n):
                idx = randrange(n)
                sum_w += ws[idx]
                sum_wx += wxs[idx]
            if sum_w > 0.0:
                candidate_draws.append(sum_wx / sum_w)
        draws[candidate_id] = candidate_draws
    return draws


def percentile_interval(
    draws: Sequence[float], level: float = CI_LEVEL
) -> tuple[float, float] | None:
    """Return the percentile interval `(low, high)` of the draws, or None with no draws."""
    if not draws:
        return None
    ordered = sorted(draws)
    tail = (1.0 - level) / 2.0
    return quantile_linear(ordered, tail), quantile_linear(ordered, 1.0 - tail)


def separability(draws: Mapping[str, Sequence[float]], level: float = CI_LEVEL) -> tuple[int, int]:
    """Return `(pairs_total, pairs_separable)` over the candidates with draws.

    A pair is separable when the percentile interval of the difference excludes 0.
    The difference pairs the draws of the two candidates by resample index (same seed).
    """
    candidates = sorted(c for c, d in draws.items() if d)
    if len(candidates) < 2:
        return 0, 0
    length = min(len(draws[c]) for c in candidates)
    total = 0
    separable = 0
    for i, first in enumerate(candidates):
        for second in candidates[i + 1 :]:
            diffs = [draws[first][b] - draws[second][b] for b in range(length)]
            interval = percentile_interval(diffs, level)
            assert interval is not None
            low, high = interval
            total += 1
            if low > 0.0 or high < 0.0:
                separable += 1
    return total, separable


def near_band_edge(score: float | None, margin: float = NEAR_BAND_EDGE_MARGIN) -> bool:
    """Return True when a score is less than `margin` from a band edge (20, 40, 60, 80).

    P2-12 (band-edge rule). The bands are half-open: a score of 19.5 is in [0, 20).
    It is near the edge 20, so a small change of the score can change its tier.
    A null score is not near an edge.
    """
    if score is None:
        return False
    return any(abs(score - edge) < margin for edge in BAND_EDGES)


def claim_near_band_edge(claim: Claim, margin: float = NEAR_BAND_EDGE_MARGIN) -> bool:
    """Return True when the score S of a claim is less than `margin` from a band edge."""
    if claim.evaluation is None:
        return False
    return near_band_edge(claim.evaluation.empirical_support_score, margin)


def ci_tiers(low: float | None, high: float | None) -> list[SupportTier]:
    """Return the support tiers that an interval touches, from the tier of `low` up."""
    if low is None or high is None:
        return []
    first = _TIER_ORDER.index(support_tier_from_score(max(0.0, min(100.0, low))))
    last = _TIER_ORDER.index(support_tier_from_score(max(0.0, min(100.0, high))))
    return list(_TIER_ORDER[first : last + 1])


BALANCED_RULE: str = (
    "The balanced score is the plain mean of the consensus-weighted scores of the "
    "domain x claim-type cells with at least one scored claim, so each cell has the same "
    "total weight."
)


def balanced_score(
    claims: Sequence[Claim], weights: Mapping[str, float] = CONSENSUS_WEIGHTS
) -> tuple[float | None, int]:
    """Return `(balanced_score, cell_count)` by post-stratification (see `BALANCED_RULE`).

    P2-10 (balanced view). Each (domain x claim type) cell with at least one scored claim
    gets the same total weight. Inside a cell, the consensus weights stay. The score is
    None when no claim is scored.
    """
    cells: dict[tuple[PolicyDomain, ClaimType], list[Claim]] = {}
    for claim in claims:
        if scored_items([claim], weights):
            cells.setdefault((claim.domain, claim.claim_type), []).append(claim)
    if not cells:
        return None, 0
    cell_scores = []
    for key in sorted(cells, key=lambda k: (k[0].value, k[1].value)):
        score, _, _ = compute_weighted_score(cells[key], weights)
        assert score is not None
        cell_scores.append(score)
    return max(0.0, min(100.0, math.fsum(cell_scores) / len(cell_scores))), len(cell_scores)


def rank_scores(scores: Mapping[str, float | None]) -> dict[str, int | None]:
    """Return the rank of each score: 1 is the highest, ties share the lower rank.

    A null score gets a null rank. Example: scores 70, 50, 50, 40 give ranks 1, 2, 2, 4.
    """
    ranks: dict[str, int | None] = {}
    for key, value in scores.items():
        if value is None:
            ranks[key] = None
        else:
            ranks[key] = 1 + sum(
                1 for other in scores.values() if other is not None and other > value
            )
    return ranks


def _average_ranks(values: Sequence[float]) -> list[float]:
    """Return average ranks (1 is the smallest), as `stats.py` does for Spearman's rho."""
    indexed = sorted(enumerate(values), key=lambda t: t[1])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(values):
        j = i
        while j + 1 < len(values) and indexed[j + 1][1] == indexed[i][1]:
            j += 1
        for t in range(i, j + 1):
            ranks[indexed[t][0]] = 0.5 * (i + j) + 1.0
        i = j + 1
    return ranks


def spearman_rho(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    """Return Spearman's rho (Pearson r of average ranks), or None when it is not defined."""
    if len(xs) < 2 or len(xs) != len(ys):
        return None
    rx, ry = _average_ranks(xs), _average_ranks(ys)
    mx = math.fsum(rx) / len(rx)
    my = math.fsum(ry) / len(ry)
    num = sum((x - mx) * (y - my) for x, y in zip(rx, ry, strict=True))
    dx = math.sqrt(sum((x - mx) ** 2 for x in rx))
    dy = math.sqrt(sum((y - my) ** 2 for y in ry))
    if dx == 0.0 or dy == 0.0:
        return None
    return num / (dx * dy)


def weight_sensitivity(
    claims_by_candidate: Mapping[str, Sequence[Claim]],
    schemes: Mapping[str, Mapping[str, float]] = WEIGHT_SCHEMES,
    base: str = "base",
) -> dict[str, dict[str, object]]:
    """Return the scores, ranks and Spearman's rho against `base` for each weight scheme.

    P2-12 (weight sensitivity). The rho uses only the candidates with a score in both
    schemes, as `stats.py` does. The output keeps the order of `schemes`.
    """
    candidates = sorted(claims_by_candidate)
    scores_by_scheme = {
        sid: {c: compute_weighted_score(claims_by_candidate[c], w)[0] for c in candidates}
        for sid, w in schemes.items()
    }
    base_scores = scores_by_scheme[base]
    out: dict[str, dict[str, object]] = {}
    for sid, scores in scores_by_scheme.items():
        valid = [c for c in candidates if scores[c] is not None and base_scores[c] is not None]
        rho = spearman_rho(
            [float(base_scores[c]) for c in valid],  # type: ignore[arg-type]
            [float(scores[c]) for c in valid],  # type: ignore[arg-type]
        )
        out[sid] = {"scores": scores, "ranks": rank_scores(scores), "spearman_vs_base": rho}
    return out


def count_claims_by_type(claims: Sequence[Claim]) -> dict[ClaimType, int]:
    """Count claims across all four `ClaimType` categories (for D08 tooltip breakdowns).

    Args:
        claims: Sequence of `Claim` records.

    Returns:
        Dictionary mapping every `ClaimType` member to its integer count.
    """
    counts: dict[ClaimType, int] = dict.fromkeys(ClaimType, 0)
    for claim in claims:
        counts[claim.claim_type] += 1
    return counts


def count_claims_by_consensus(claims: Sequence[Claim]) -> dict[ConsensusStrength, int]:
    """Count evaluated verifiable claims across all four `ConsensusStrength` tiers.

    Normative claims and unevaluated claims (`evaluation is None`) are excluded.

    Args:
        claims: Sequence of `Claim` records.

    Returns:
        Dictionary mapping every `ConsensusStrength` member to its integer count.
    """
    counts: dict[ConsensusStrength, int] = dict.fromkeys(ConsensusStrength, 0)
    for claim in claims:
        if claim.claim_type == ClaimType.NORMATIVE_VALUE or claim.evaluation is None:
            continue
        counts[claim.evaluation.consensus_strength] += 1
    return counts


def summarize_candidate_veracity(
    candidate_id: str,
    claims: Sequence[Claim],
    *,
    domain: PolicyDomain | str | Collection[PolicyDomain | str] | None = None,
    source_type: ClaimSourceType | str | Collection[ClaimSourceType | str] | None = None,
    claim_type: ClaimType | str | Collection[ClaimType | str] | None = None,
    as_of: date | datetime | None = None,
) -> CandidateVeracitySummary:
    """Build a schema-validated `CandidateVeracitySummary` for a candidate and lens slice.

    Applies all D23 filters via `filter_claims`, computes the consensus-weighted headline
    score, derives the canonical 5-tier `SupportTier`, counts scored, `insufficient_data`,
    and `normative_value` claims, and populates per-claim-type (`by_claim_type`),
    per-consensus-tier (`by_consensus_strength`), and per-domain (`by_domain`) breakdowns.

    Args:
        candidate_id: Candidate slug whose claims should be summarized.
        claims: Corpus of `Claim` records (may span multiple candidates).
        domain: Optional policy domain filter lens.
        source_type: Optional source stream filter lens.
        claim_type: Optional claim type filter lens.
        as_of: Optional timeline cutoff date lens (inclusive).

    Returns:
        Validated `CandidateVeracitySummary` instance.
    """
    scoped = filter_claims(
        claims,
        candidate_id=candidate_id,
        domain=domain,
        source_type=source_type,
        claim_type=claim_type,
        as_of=as_of,
    )

    weighted_score, scored_claim_count = compute_veracity_score(scoped)
    support_tier = support_tier_from_score(weighted_score) if weighted_score is not None else None

    type_counts = count_claims_by_type(scoped)
    normative_claim_count = type_counts[ClaimType.NORMATIVE_VALUE]

    by_consensus_strength = count_claims_by_consensus(scoped)
    insufficient_data_count = by_consensus_strength[ConsensusStrength.INSUFFICIENT_DATA]

    # Per verifiable claim type weighted score (normative_value strictly excluded per D06/D08).
    by_claim_type: dict[ClaimType, float] = {}
    for ct in (
        ClaimType.EMPIRICAL_FACT,
        ClaimType.CAUSAL_POLICY,
        ClaimType.FISCAL_LEGAL_FEASIBILITY,
    ):
        ct_claims = [c for c in scoped if c.claim_type == ct]
        ct_score, _ = compute_veracity_score(ct_claims)
        if ct_score is not None:
            by_claim_type[ct] = ct_score

    # Per policy domain weighted score.
    by_domain: dict[PolicyDomain, float] = {}
    for dom in PolicyDomain:
        dom_claims = [c for c in scoped if c.domain == dom]
        dom_score, _ = compute_veracity_score(dom_claims)
        if dom_score is not None:
            by_domain[dom] = dom_score

    return CandidateVeracitySummary(
        weighted_score=weighted_score,
        support_tier=support_tier,
        scored_claim_count=scored_claim_count,
        insufficient_data_count=insufficient_data_count,
        normative_claim_count=normative_claim_count,
        by_claim_type=by_claim_type,
        by_consensus_strength=by_consensus_strength,
        by_domain=by_domain,
    )


__all__ = [
    "BALANCED_RULE",
    "BAND_EDGES",
    "BOOTSTRAP_RESAMPLES",
    "BOOTSTRAP_SEED",
    "CI_LEVEL",
    "FEW_CLAIMS_THRESHOLD",
    "NEAR_BAND_EDGE_MARGIN",
    "WEIGHT_SCHEMES",
    "balanced_score",
    "bootstrap_draws",
    "ci_tiers",
    "citation_is_after",
    "claim_near_band_edge",
    "compute_veracity_score",
    "compute_weighted_score",
    "count_claims_by_consensus",
    "count_claims_by_type",
    "count_claims_with_later_evidence",
    "drop_later_citations",
    "filter_claims",
    "near_band_edge",
    "percentile_interval",
    "quantile_linear",
    "rank_scores",
    "scored_items",
    "separability",
    "spearman_rho",
    "summarize_candidate_veracity",
    "weight_sensitivity",
]
