"""Consensus-weighted empirical veracity aggregation and compass-lens filtering.

Implements Decisions D07 (2D scoring rubric), D08 (consensus-weighted headline veracity
aggregation), D23 (Home Compass interactive lenses), and `docs/methodology.md` §2.2–§2.3.

Exact parity with Phase 0 (`mockups/shared/engine.js`) and `french_elections.config`:
- `high`              -> weight `1.00`
- `moderate`          -> weight `0.60`
- `contested`         -> weight `0.25`
- `insufficient_data` -> weight `0.00` (excluded from headline average)
- `normative_value`   -> excluded from veracity scoring (`evaluation=None`)
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import date, datetime

from french_elections.config import CONSENSUS_WEIGHTS
from french_elections.schemas import (
    CandidateVeracitySummary,
    Claim,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    PolicyDomain,
    support_tier_from_score,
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

    Args:
        claims: Input sequence of `Claim` records.
        candidate_id: Optional candidate slug to restrict results to.
        domain: Optional `PolicyDomain`, slug string, `"all"`, or collection of domains.
        source_type: Optional `ClaimSourceType`, string, `"all"`, or collection of types.
        claim_type: Optional `ClaimType`, string, `"all"`, or collection of claim types.
        as_of: Optional timeline cutoff date (inclusive: `claim.statement_date <= as_of`).

    Returns:
        Filtered list of `Claim` records preserving input order.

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
        filtered.append(claim)

    return filtered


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
    "compute_veracity_score",
    "count_claims_by_consensus",
    "count_claims_by_type",
    "filter_claims",
    "summarize_candidate_veracity",
]
