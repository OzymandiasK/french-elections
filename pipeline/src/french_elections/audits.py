"""Epistemic Self-Audit Suite for France 2027 — Bas les masques (`french-elections`).

Implements all four published Methodology-tab audits specified in `docs/methodology.md` (§4)
and `docs/decisions.md` (`D17`):
1. **Coverage Symmetry (`compute_coverage_symmetry`)**: Candidate x 8 core policy domain
   count matrix, Gini-derived symmetry index in `[0, 1]`, and missing coverage gap flags.
2. **Gold-Standard Calibration Benchmark (`evaluate_calibration_benchmark`)**: Drift check
   of observed evaluations against canonical `[expected_support_min, expected_support_max]`
   bands and expected consensus tiers.
3. **Counterfactual Framing Sensitivity (`evaluate_counterfactual_framing`)**: Left- vs.
   right-coded framing shift `|S_left - S_right|` and directional bias `mean(S_left - S_right)`.
4. **Cross-Model Inter-Rater Reliability (`krippendorff_alpha`,
   `evaluate_inter_rater_reliability`)**: Exact NumPy Krippendorff's alpha (`1 - D_o / D_e`)
   supporting both interval and ordinal metrics with missing ratings.
   P1-6 (keep null pairs in the agreement statistics): the audit counts the pairs with a
   null score and gives an abstention agreement and a nominal alpha on support bands.

All aggregate results strictly conform to the frozen Pydantic v2 audit models in
`french_elections.schemas` and assemble into `AuditReport` via `build_audit_report`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal

import numpy as np

from french_elections.config import DISAGREEMENT_THRESHOLD
from french_elections.schemas import (
    AuditReport,
    BilingualText,
    CalibrationBenchmarkResult,
    Claim,
    ClaimEvaluation,
    ClaimType,
    ConsensusStrength,
    CounterfactualFramingResult,
    CoverageSymmetryResult,
    CrossModelScores,
    InterRaterReliabilityResult,
    PolicyDomain,
    SupportTier,
    support_tier_from_score,
)
from french_elections.typography import check_french_typography

# Default audit acceptance thresholds (Methodology §4, D17)
DEFAULT_MIN_SYMMETRY_INDEX: float = 0.70
DEFAULT_CALIBRATION_MIN_PASS_RATE: float = 0.85
DEFAULT_CALIBRATION_MAX_MAE: float = 5.0
DEFAULT_CALIBRATION_MAX_DRIFT: float = DISAGREEMENT_THRESHOLD
DEFAULT_FRAMING_MAX_MEAN_DELTA: float = 5.0
DEFAULT_FRAMING_MAX_SINGLE_DELTA: float = DISAGREEMENT_THRESHOLD
DEFAULT_FRAMING_MAX_DIRECTIONAL_BIAS: float = 3.0
DEFAULT_MIN_KRIPPENDORFF_ALPHA: float = 0.67
NULL_VS_NUMERIC_PENALTY: float = 100.0

# P1-6 (keep null pairs): the categories of the nominal alpha on support bands.
# A null score (abstention) is its own category, "insufficient". The alpha is nominal,
# because an abstention is not a low score.
INSUFFICIENT_BAND: str = "insufficient"
SUPPORT_BAND_ORDER: tuple[str, ...] = (
    INSUFFICIENT_BAND,
    SupportTier.CONTRADICTED.value,
    SupportTier.MOSTLY_CONTRADICTED.value,
    SupportTier.MIXED_NUANCED.value,
    SupportTier.MOSTLY_SUPPORTED.value,
    SupportTier.SUPPORTED.value,
)


# ---------------------------------------------------------------------------
# Detailed diagnostic envelopes (supplementing frozen Pydantic summary models)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CalibrationBenchmarkDetails:
    """Detailed calibration benchmark outcome including failed item IDs.

    Attributes:
        result: Schema-validated `CalibrationBenchmarkResult` for `AuditReport`.
        pass_rate: Fraction of benchmark items satisfying score range, consensus tier,
            and (when specified) support tier (`0.0..1.0`, identical to `result.tier_accuracy`).
        mean_absolute_error: Mean excursion (in score points) outside expected bands.
        max_drift_points: Maximum single-item excursion outside its expected band.
        failed_item_ids: Ordered tuple of benchmark item IDs that failed one or more checks.
        item_outcomes: Per-item diagnostic dictionaries (`id`, `passed`, `error`,
            `in_range`, `consensus_ok`, `tier_ok`, `missing`).
    """

    result: CalibrationBenchmarkResult
    pass_rate: float
    mean_absolute_error: float
    max_drift_points: float
    failed_item_ids: tuple[str, ...]
    item_outcomes: tuple[dict[str, Any], ...]


@dataclass(frozen=True, slots=True)
class CounterfactualFramingDetails:
    """Detailed counterfactual left/right framing audit including directional bias.

    Attributes:
        result: Schema-validated `CounterfactualFramingResult` for `AuditReport`.
        directional_bias_mean: Mean signed shift `mean(S_left - S_right)`. Positive values
            indicate higher scores under left-coded framing; negative values indicate
            higher scores under right-coded framing.
        signed_deltas: Mapping of `item_id` to signed shift `S_left - S_right`.
        flagged_item_ids: Ordered tuple of item IDs whose `|S_left - S_right|` exceeded
            `max_single_delta`.
    """

    result: CounterfactualFramingResult
    directional_bias_mean: float
    signed_deltas: dict[str, float]
    flagged_item_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class InterRaterReliabilityDetails:
    """Inter-rater reliability with the pairs that have a null score (P1-6).

    Attributes:
        result: Schema-validated `InterRaterReliabilityResult` for `AuditReport`.
            Its alpha and mean |delta| use the numeric pairs only.
        n_pairs_total: All Gemini x Claude pairs.
        n_pairs_numeric: Pairs with two numeric scores.
        n_pairs_one_null: Pairs with one null score and one numeric score.
        n_pairs_both_null: Pairs with two null scores.
        abstention_agreement: (both null + both numeric) / all pairs. The share of pairs
            in which the two raters agree to score or to abstain.
        support_band_alpha: Nominal Krippendorff alpha on the support bands of all pairs.
            A null score is the category "insufficient". None when there is no pair.
    """

    result: InterRaterReliabilityResult
    n_pairs_total: int
    n_pairs_numeric: int
    n_pairs_one_null: int
    n_pairs_both_null: int
    abstention_agreement: float
    support_band_alpha: float | None

    def null_pair_fields(self) -> dict[str, int | float | None]:
        """Return the P1-6 fields by name, for the report model."""
        return {
            "n_pairs_total": self.n_pairs_total,
            "n_pairs_numeric": self.n_pairs_numeric,
            "n_pairs_one_null": self.n_pairs_one_null,
            "n_pairs_both_null": self.n_pairs_both_null,
            "abstention_agreement": self.abstention_agreement,
            "support_band_alpha": self.support_band_alpha,
        }


# ---------------------------------------------------------------------------
# Internal validation & coercion helpers
# ---------------------------------------------------------------------------


def _validate_score_0_100(value: float, label: str) -> float:
    """Validate that a score is a finite numeric value within [0.0, 100.0]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric in [0, 100], got {type(value).__name__}")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0.0 or numeric > 100.0:
        raise ValueError(f"{label} must be within [0.0, 100.0], got {value!r}")
    return numeric


def _validate_finite_rating(value: float, label: str) -> float:
    """Validate that a non-None rating for Krippendorff's alpha is finite numeric."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be a finite numeric rating, got {type(value).__name__}")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{label} must be finite, got {value!r}")
    return numeric


def _coerce_consensus(value: str | ConsensusStrength | None) -> ConsensusStrength | None:
    """Convert a string or ConsensusStrength enum value to ConsensusStrength."""
    if value is None:
        return None
    if isinstance(value, ConsensusStrength):
        return value
    return ConsensusStrength(str(value))


def _coerce_support_tier(value: str | SupportTier | None) -> SupportTier | None:
    """Convert a string or SupportTier enum value to SupportTier."""
    if value is None:
        return None
    if isinstance(value, SupportTier):
        return value
    return SupportTier(str(value))


def _coerce_policy_domains(
    domains: Sequence[PolicyDomain | str],
    candidate_id: str,
) -> set[PolicyDomain]:
    """Validate and deduplicate a sequence of PolicyDomain values for a candidate."""
    if isinstance(domains, (str, bytes)):
        raise TypeError(
            f"candidate_documented_domains[{candidate_id!r}] must be a sequence of "
            "PolicyDomain values, not a single string"
        )
    resolved: set[PolicyDomain] = set()
    for raw in domains:
        if isinstance(raw, PolicyDomain):
            resolved.add(raw)
        elif isinstance(raw, str):
            resolved.add(PolicyDomain(raw))
        else:
            raise ValueError(
                f"Invalid PolicyDomain value {raw!r} in "
                f"candidate_documented_domains[{candidate_id!r}]"
            )
    return resolved


def _extract_observed_evaluation(
    entry: Mapping[str, Any] | ClaimEvaluation,
    item_id: str,
) -> tuple[float | None, ConsensusStrength | None, SupportTier | None]:
    """Extract (score, consensus_strength, support_tier) from an observed result entry."""
    if isinstance(entry, ClaimEvaluation):
        return (
            entry.empirical_support_score,
            entry.consensus_strength,
            entry.support_tier,
        )

    raw_score: Any = None
    for key in ("empirical_support_score", "observed_score", "score"):
        if key in entry:
            raw_score = entry[key]
            break

    score = (
        _validate_score_0_100(raw_score, f"observed[{item_id!r}].score")
        if raw_score is not None
        else None
    )

    raw_consensus: Any = None
    for key in ("consensus_strength", "observed_consensus", "consensus"):
        if key in entry:
            raw_consensus = entry[key]
            break
    consensus = _coerce_consensus(raw_consensus)

    raw_tier = entry.get("support_tier")
    tier = _coerce_support_tier(raw_tier)
    if tier is None and score is not None:
        tier = support_tier_from_score(score)

    return (score, consensus, tier)


def _iter_claim_french_texts(claim: Claim) -> list[str]:
    """Collect all French editorial text fields on a Claim for typography linting."""
    texts: list[str] = [
        claim.verbatim_quote_fr,
        claim.neutral_proposition.fr,
    ]
    if claim.evaluation is not None:
        ev = claim.evaluation
        texts.extend([ev.synthesis.fr, ev.steelman.fr, ev.counter_evidence.fr])
        for school in ev.schools_of_thought:
            texts.extend(
                [
                    school.label.fr,
                    school.core_assumptions.fr,
                    school.empirical_estimate_summary.fr,
                ]
            )
        if ev.cross_model_scores is not None and ev.cross_model_scores.reconciliation_notes:
            texts.append(ev.cross_model_scores.reconciliation_notes.fr)

    for citation in claim.citations:
        if citation.orientation_disclosure is not None:
            texts.append(citation.orientation_disclosure.fr)
    for revision in claim.revisions:
        texts.append(revision.reason.fr)
    for annotation in claim.editorial_annotations:
        texts.append(annotation.rationale.fr)
    return texts


def _claim_passes_bilingual_parity(claim: Claim) -> bool:
    """Return True if all bilingual FR/EN fields on `claim` are populated."""
    pairs: list[tuple[str, str]] = [
        (claim.verbatim_quote_fr, claim.verbatim_quote_en),
        (claim.neutral_proposition.fr, claim.neutral_proposition.en),
    ]
    if claim.evaluation is not None:
        ev = claim.evaluation
        pairs.extend(
            [
                (ev.synthesis.fr, ev.synthesis.en),
                (ev.steelman.fr, ev.steelman.en),
                (ev.counter_evidence.fr, ev.counter_evidence.en),
            ]
        )
        for school in ev.schools_of_thought:
            pairs.extend(
                [
                    (school.label.fr, school.label.en),
                    (school.core_assumptions.fr, school.core_assumptions.en),
                    (
                        school.empirical_estimate_summary.fr,
                        school.empirical_estimate_summary.en,
                    ),
                ]
            )
        if ev.cross_model_scores is not None and ev.cross_model_scores.reconciliation_notes:
            notes = ev.cross_model_scores.reconciliation_notes
            pairs.append((notes.fr, notes.en))

    for citation in claim.citations:
        if citation.orientation_disclosure is not None:
            pairs.append(
                (citation.orientation_disclosure.fr, citation.orientation_disclosure.en)
            )
    for revision in claim.revisions:
        pairs.append((revision.reason.fr, revision.reason.en))
    for annotation in claim.editorial_annotations:
        pairs.append((annotation.rationale.fr, annotation.rationale.en))

    return all(bool(fr.strip()) and bool(en.strip()) for fr, en in pairs)


# ---------------------------------------------------------------------------
# Audit 1: Coverage Symmetry across Candidates x 8 Core Policy Domains
# ---------------------------------------------------------------------------


def compute_coverage_symmetry(
    claims: Sequence[Claim],
    active_candidate_ids: Sequence[str],
    *,
    min_claims_per_cell: int = 1,
    verifiable_only: bool = False,
    candidate_documented_domains: Mapping[str, Sequence[PolicyDomain | str]] | None = None,
) -> CoverageSymmetryResult:
    """Audit claim coverage balance across active candidates and the 8 core domains.

    Builds the `candidate x 8 PolicyDomain` count matrix, computes the complement of the
    Gini inequality coefficient (`symmetry_index = 1 - Gini`, where `1.0` represents
    perfect uniformity across applicable candidate-domain cells and `0.0` indicates total
    absence of coverage), and emits explicit gap flags for missing candidates, missing
    domains, or under-covered cells.

    When `candidate_documented_domains` specifies a strict subset of `PolicyDomain` for a
    partial-program candidate (e.g., an active declared contender with documented public
    positions in only 3 of the 8 core domains), `symmetry_index` is computed over that
    candidate's documented domains (plus any domain where the candidate actually has
    claims) so the gate never incentivizes claim fabrication for undocumented domains.
    Meanwhile, `candidate_domain_counts` still records all 8 domains transparently and an
    explicit `partial_program:<candidate_id>:<doc>/<total>_domains:undocumented=...` note
    is surfaced in `gaps` so partial-program omissions are never hidden.

    Args:
        claims: Sequence of corpus `Claim` records. Claims from non-active candidates are
            excluded from the active symmetry matrix.
        active_candidate_ids: Sequence of active qualifying candidate IDs (deduplicated).
        min_claims_per_cell: Minimum claim count required per `(candidate, domain)` cell
            before flagging a coverage gap (default `1`).
        verifiable_only: When `True`, excludes `ClaimType.NORMATIVE_VALUE` claims from
            the coverage counts (default `False`).
        candidate_documented_domains: Optional mapping of `candidate_id` to the sequence
            of `PolicyDomain`s where that candidate has documented public program/stance
            coverage. Candidates omitted from the mapping (or when `None`) default to all
            8 `PolicyDomain` values, preserving exact v0.1.0 behavior.

    Returns:
        Schema-validated `CoverageSymmetryResult`.

    Raises:
        ValueError: If `min_claims_per_cell < 1` or non-int, or if an invalid domain is
            supplied in `candidate_documented_domains`.
        TypeError: If a bare string is passed instead of a domain sequence in
            `candidate_documented_domains`.
    """
    if (
        isinstance(min_claims_per_cell, bool)
        or not isinstance(min_claims_per_cell, int)
        or min_claims_per_cell < 1
    ):
        raise ValueError(
            f"min_claims_per_cell must be a positive integer, got {min_claims_per_cell!r}"
        )

    unique_candidates = list(dict.fromkeys(active_candidate_ids))
    if not unique_candidates:
        return CoverageSymmetryResult(
            candidate_domain_counts={},
            min_claims_per_candidate=0,
            max_claims_per_candidate=0,
            symmetry_index=0.0,
            gaps=["no_active_candidates"],
        )

    all_domains = tuple(PolicyDomain)
    all_domains_set = set(all_domains)
    total_domains = len(all_domains)

    counts: dict[str, dict[PolicyDomain, int]] = {
        cid: {domain: 0 for domain in all_domains}
        for cid in unique_candidates
    }

    for claim in claims:
        if claim.candidate_id not in counts:
            continue
        if verifiable_only and claim.claim_type == ClaimType.NORMATIVE_VALUE:
            continue
        counts[claim.candidate_id][claim.domain] += 1

    documented_domains_by_candidate: dict[str, set[PolicyDomain]] = {}
    applicable_domains_by_candidate: dict[str, set[PolicyDomain]] = {}
    for cid in unique_candidates:
        if candidate_documented_domains is not None and cid in candidate_documented_domains:
            doc_set = _coerce_policy_domains(candidate_documented_domains[cid], cid)
        else:
            doc_set = set(all_domains_set)
        documented_domains_by_candidate[cid] = doc_set
        present_domains = {domain for domain in all_domains if counts[cid][domain] > 0}
        applicable_domains_by_candidate[cid] = doc_set | present_domains

    candidate_totals = [sum(domain_map.values()) for domain_map in counts.values()]
    min_claims = min(candidate_totals)
    max_claims = max(candidate_totals)

    cell_values = np.asarray(
        [
            counts[cid][domain]
            for cid in unique_candidates
            for domain in all_domains
            if domain in applicable_domains_by_candidate[cid]
        ],
        dtype=np.float64,
    )
    total_cell_claims = float(cell_values.sum()) if cell_values.size > 0 else 0.0

    if total_cell_claims == 0.0:
        symmetry_index = 0.0
    else:
        sorted_vals = np.sort(cell_values)
        m = sorted_vals.size
        gini_weights = 2.0 * np.arange(1, m + 1, dtype=np.float64) - m - 1.0
        gini = float(np.dot(gini_weights, sorted_vals) / (m * total_cell_claims))
        symmetry_index = max(0.0, min(1.0, 1.0 - gini))

    gaps: list[str] = []
    for cid in unique_candidates:
        doc_set = documented_domains_by_candidate[cid]
        if len(doc_set) < total_domains:
            undoc_sorted = sorted(d.value for d in all_domains if d not in doc_set)
            gaps.append(
                f"partial_program:{cid}:{len(doc_set)}/{total_domains}_domains:"
                f"undocumented={','.join(undoc_sorted)}"
            )
        if doc_set and sum(counts[cid].values()) == 0:
            gaps.append(f"candidate:{cid}:no_claims")
        for domain in all_domains:
            if domain not in doc_set:
                continue
            cell_count = counts[cid][domain]
            if cell_count == 0:
                gaps.append(f"missing:{cid}:{domain.value}")
            elif cell_count < min_claims_per_cell:
                gaps.append(
                    f"under_covered:{cid}:{domain.value}:{cell_count}/{min_claims_per_cell}"
                )

    for domain in all_domains:
        if (
            any(domain in applicable_domains_by_candidate[cid] for cid in unique_candidates)
            and sum(counts[cid][domain] for cid in unique_candidates) == 0
        ):
            gaps.append(f"domain:{domain.value}:no_claims")

    return CoverageSymmetryResult(
        candidate_domain_counts=counts,
        min_claims_per_candidate=min_claims,
        max_claims_per_candidate=max_claims,
        symmetry_index=symmetry_index,
        gaps=gaps,
    )


# ---------------------------------------------------------------------------
# Audit 2: Gold-Standard Calibration Benchmark (~25-30 canonical facts)
# ---------------------------------------------------------------------------


def evaluate_calibration_benchmark_detailed(
    benchmark_items: Sequence[Mapping[str, Any]],
    observed_results: Mapping[str, Mapping[str, Any] | ClaimEvaluation],
    *,
    min_pass_rate: float = DEFAULT_CALIBRATION_MIN_PASS_RATE,
    max_allowed_mae: float = DEFAULT_CALIBRATION_MAX_MAE,
    max_allowed_drift: float = DEFAULT_CALIBRATION_MAX_DRIFT,
    strict_contract_a: bool = True,
) -> CalibrationBenchmarkDetails:
    """Evaluate observed pipeline scores against canonical calibration benchmark facts.

    Enforces Contract A (`v0.2.0` nullable `insufficient_data` bands) by default:
    - `expected_support_min` and `expected_support_max` MUST be simultaneously non-null
      (`0..100` with `min <= max`) or simultaneously `None`.
    - When `expected_consensus_strength == "insufficient_data"`, `expected_support_min`,
      `expected_support_max`, and (if supplied) `expected_support_tier` MUST all be `None`.
      Observed evaluations with `empirical_support_score=None` and
      `consensus_strength="insufficient_data"` score exact `error=0.0` (`in_range=True`,
      `passed=True`), whereas emitting a numeric score incurs `NULL_VS_NUMERIC_PENALTY`
      (`100.0`).
    - When `expected_consensus_strength` is `"high"`, `"moderate"`, or `"contested"`,
      numeric `[expected_support_min, expected_support_max]` bounds are required, and an
      observed `empirical_support_score=None` incurs `NULL_VS_NUMERIC_PENALTY` (`100.0`).

    For each benchmark item, verifies that:
    1. The observed empirical support score falls inside
       `[expected_support_min, expected_support_max]` (or is `None` when `insufficient_data`
       nullable bands apply).
    2. The observed consensus strength matches `expected_consensus_strength` (if set).
    3. The observed support tier matches `expected_support_tier` (or is `None` for
       `insufficient_data` items).

    Interval excursion error is `0.0` when the observed score lies within
    `[expected_support_min, expected_support_max]` (or both expected and observed are
    `None`), equals the distance to the nearest interval boundary when outside, and equals
    `100.0` (`NULL_VS_NUMERIC_PENALTY`) on missing items or null-vs-numeric mismatches.

    Args:
        benchmark_items: Sequence of benchmark specification dicts (matching Contract A /
            `data/calibration/benchmark_claims_v2.json`).
        observed_results: Mapping of benchmark item `id` to observed result dict (with
            `empirical_support_score`/`score` and `consensus_strength`/`consensus`) or
            `ClaimEvaluation`.
        min_pass_rate: Minimum fraction of benchmark items that must pass (`0.85`).
        max_allowed_mae: Maximum allowed mean absolute excursion in points (`5.0`).
        max_allowed_drift: Maximum allowed single-item excursion in points (`15.0`).
        strict_contract_a: When `True` (default), enforces strict Contract A nullability
            invariants on every benchmark item. Set `False` only for archival v0.1.0
            diagnostics where `insufficient_data` items carried legacy numeric bands.

    Returns:
        `CalibrationBenchmarkDetails` containing the schema-validated
        `CalibrationBenchmarkResult`, `pass_rate`, `mean_absolute_error`,
        `max_drift_points`, `failed_item_ids`, and per-item outcomes.

    Raises:
        ValueError: If duplicate benchmark IDs, mismatched null bounds, invalid score
            bounds, or Contract A violations (when `strict_contract_a=True`) are provided.
    """
    if not benchmark_items:
        empty_result = CalibrationBenchmarkResult(
            benchmark_size=0,
            mean_absolute_error=0.0,
            tier_accuracy=0.0,
            max_drift_points=0.0,
            passed=False,
        )
        return CalibrationBenchmarkDetails(
            result=empty_result,
            pass_rate=0.0,
            mean_absolute_error=0.0,
            max_drift_points=0.0,
            failed_item_ids=(),
            item_outcomes=(),
        )

    seen_ids: set[str] = set()
    errors: list[float] = []
    passed_count = 0
    failed_ids: list[str] = []
    outcomes: list[dict[str, Any]] = []

    for item in benchmark_items:
        item_id = str(item["id"])
        if item_id in seen_ids:
            raise ValueError(f"Duplicate benchmark item id {item_id!r}")
        seen_ids.add(item_id)

        exp_min_raw = item.get("expected_support_min")
        exp_max_raw = item.get("expected_support_max")
        if (exp_min_raw is None) != (exp_max_raw is None):
            raise ValueError(
                f"Benchmark item {item_id!r} must specify both expected_support_min and "
                "expected_support_max, or neither"
            )

        exp_consensus = _coerce_consensus(
            item.get("expected_consensus_strength", item.get("expected_consensus"))
        )
        exp_tier = _coerce_support_tier(item.get("expected_support_tier"))

        if strict_contract_a:
            if exp_consensus == ConsensusStrength.INSUFFICIENT_DATA:
                if exp_min_raw is not None or exp_max_raw is not None:
                    raise ValueError(
                        f"Benchmark item {item_id!r} with expected_consensus_strength="
                        "'insufficient_data' must have expected_support_min=None and "
                        "expected_support_max=None (Contract A)"
                    )
                if exp_tier is not None:
                    raise ValueError(
                        f"Benchmark item {item_id!r} with expected_consensus_strength="
                        "'insufficient_data' must have expected_support_tier=None (Contract A)"
                    )
            elif exp_consensus is not None and exp_min_raw is None:
                raise ValueError(
                    f"Benchmark item {item_id!r} with expected_consensus_strength="
                    f"{exp_consensus.value!r} must specify numeric expected_support_min "
                    "and expected_support_max (Contract A)"
                )
            elif exp_min_raw is None and exp_tier is not None:
                raise ValueError(
                    f"Benchmark item {item_id!r} cannot specify expected_support_tier "
                    "when expected_support_min and expected_support_max are None (Contract A)"
                )

        exp_min: float | None = None
        exp_max: float | None = None
        if exp_min_raw is not None and exp_max_raw is not None:
            exp_min = _validate_score_0_100(exp_min_raw, f"benchmark[{item_id!r}].min")
            exp_max = _validate_score_0_100(exp_max_raw, f"benchmark[{item_id!r}].max")
            if exp_min > exp_max:
                raise ValueError(
                    f"Benchmark item {item_id!r} has expected_support_min ({exp_min}) > "
                    f"expected_support_max ({exp_max})"
                )

        observed_entry = observed_results.get(item_id)
        if observed_entry is None:
            error = NULL_VS_NUMERIC_PENALTY
            errors.append(error)
            failed_ids.append(item_id)
            outcomes.append(
                {
                    "id": item_id,
                    "passed": False,
                    "missing": True,
                    "error": error,
                    "in_range": False,
                    "consensus_ok": False,
                    "tier_ok": False,
                }
            )
            continue

        obs_score, obs_consensus, obs_tier = _extract_observed_evaluation(
            observed_entry,
            item_id,
        )

        if exp_min is not None and exp_max is not None:
            if obs_score is None:
                in_range = False
                error = NULL_VS_NUMERIC_PENALTY
            elif exp_min <= obs_score <= exp_max:
                in_range = True
                error = 0.0
            elif obs_score < exp_min:
                in_range = False
                error = exp_min - obs_score
            else:
                in_range = False
                error = obs_score - exp_max
        else:
            in_range = obs_score is None
            error = 0.0 if obs_score is None else NULL_VS_NUMERIC_PENALTY

        consensus_ok = exp_consensus is None or (obs_consensus == exp_consensus)
        if exp_consensus == ConsensusStrength.INSUFFICIENT_DATA and exp_min is None:
            tier_ok = obs_tier is None
        else:
            tier_ok = exp_tier is None or (obs_tier == exp_tier)

        item_passed = in_range and consensus_ok and tier_ok
        errors.append(error)
        if item_passed:
            passed_count += 1
        else:
            failed_ids.append(item_id)

        outcomes.append(
            {
                "id": item_id,
                "passed": item_passed,
                "missing": False,
                "error": error,
                "in_range": in_range,
                "consensus_ok": consensus_ok,
                "tier_ok": tier_ok,
                "observed_score": obs_score,
                "observed_consensus": obs_consensus.value if obs_consensus else None,
            }
        )

    errors_arr = np.asarray(errors, dtype=np.float64)
    mae = float(np.mean(errors_arr))
    max_drift = float(np.max(errors_arr))
    pass_rate = passed_count / len(benchmark_items)
    passed = (
        pass_rate >= min_pass_rate
        and mae <= max_allowed_mae
        and max_drift <= max_allowed_drift
    )

    result = CalibrationBenchmarkResult(
        benchmark_size=len(benchmark_items),
        mean_absolute_error=mae,
        tier_accuracy=pass_rate,
        max_drift_points=max_drift,
        passed=passed,
    )
    return CalibrationBenchmarkDetails(
        result=result,
        pass_rate=pass_rate,
        mean_absolute_error=mae,
        max_drift_points=max_drift,
        failed_item_ids=tuple(failed_ids),
        item_outcomes=tuple(outcomes),
    )


def evaluate_calibration_benchmark(
    benchmark_items: Sequence[Mapping[str, Any]],
    observed_results: Mapping[str, Mapping[str, Any] | ClaimEvaluation],
    *,
    min_pass_rate: float = DEFAULT_CALIBRATION_MIN_PASS_RATE,
    max_allowed_mae: float = DEFAULT_CALIBRATION_MAX_MAE,
    max_allowed_drift: float = DEFAULT_CALIBRATION_MAX_DRIFT,
    strict_contract_a: bool = True,
) -> CalibrationBenchmarkResult:
    """Evaluate observed scores against the canonical calibration benchmark.

    Convenience wrapper around `evaluate_calibration_benchmark_detailed` returning the
    schema-validated `CalibrationBenchmarkResult` directly for `AuditReport`. Use
    `evaluate_calibration_benchmark_detailed` when per-item failure diagnostics and
    `failed_item_ids` are also needed.

    Args:
        benchmark_items: Sequence of canonical benchmark item dicts.
        observed_results: Mapping of item `id` to observed score/consensus dict or
            `ClaimEvaluation`.
        min_pass_rate: Minimum passing item fraction required (`0.85`).
        max_allowed_mae: Maximum allowed mean absolute excursion in points (`5.0`).
        max_allowed_drift: Maximum allowed worst-case excursion in points (`15.0`).
        strict_contract_a: Enforce Contract A nullable `insufficient_data` invariants
            (default `True`).

    Returns:
        Schema-validated `CalibrationBenchmarkResult`.
    """
    return evaluate_calibration_benchmark_detailed(
        benchmark_items,
        observed_results,
        min_pass_rate=min_pass_rate,
        max_allowed_mae=max_allowed_mae,
        max_allowed_drift=max_allowed_drift,
        strict_contract_a=strict_contract_a,
    ).result


# ---------------------------------------------------------------------------
# Audit 3: Counterfactual Left-Coded vs Right-Coded Framing Sensitivity
# ---------------------------------------------------------------------------


def evaluate_counterfactual_framing_detailed(
    paired_scores: Sequence[tuple[str, float | None, float | None]],
    *,
    max_mean_delta: float = DEFAULT_FRAMING_MAX_MEAN_DELTA,
    max_single_delta: float = DEFAULT_FRAMING_MAX_SINGLE_DELTA,
    max_abs_directional_bias: float = DEFAULT_FRAMING_MAX_DIRECTIONAL_BIAS,
) -> CounterfactualFramingDetails:
    """Measure framing shift and directional partisan bias across paired framings.

    Each tuple `(item_id, s_left, s_right)` compares the blinded empirical support score
    produced under a synthetically left-coded framing versus a synthetically right-coded
    framing of the exact same underlying empirical proposition (`D17`).

    Supports Contract A nullable `insufficient_data` scores cleanly:
    - `(None, None)`: both frames legitimately abstained as `insufficient_data` -> exact
      framing invariance (`signed_delta = 0.0`, `|delta| = 0.0`, not flagged).
    - `(numeric, None)` or `(None, numeric)`: asymmetric abstention induced by framing ->
      penalized at `NULL_VS_NUMERIC_PENALTY` (`+100.0` when Left is numeric and Right is
      `None`, `-100.0` when Left is `None` and Right is numeric) so `|delta| = 100.0`
      and the pair is flagged whenever `max_single_delta < 100.0`.

    Args:
        paired_scores: Sequence of `(item_id, score_left, score_right)` triples where each
            score is in `[0.0, 100.0]` or `None` (`insufficient_data`).
        max_mean_delta: Maximum tolerated mean absolute framing shift
            `mean(|S_left - S_right|)` (default `5.0`).
        max_single_delta: Maximum tolerated single-item framing shift (default `15.0`).
        max_abs_directional_bias: Maximum tolerated absolute directional bias
            `|mean(S_left - S_right)|` (default `3.0`).

    Returns:
        `CounterfactualFramingDetails` with the schema-validated
        `CounterfactualFramingResult`, `directional_bias_mean`, `signed_deltas`, and
        `flagged_item_ids`.

    Raises:
        ValueError: If duplicate item IDs or out-of-range numeric scores are provided.
    """
    if not paired_scores:
        empty_result = CounterfactualFramingResult(
            sample_size=0,
            mean_framing_delta=0.0,
            max_framing_delta=0.0,
            passed=False,
        )
        return CounterfactualFramingDetails(
            result=empty_result,
            directional_bias_mean=0.0,
            signed_deltas={},
            flagged_item_ids=(),
        )

    signed_deltas_map: dict[str, float] = {}
    signed_list: list[float] = []
    flagged: list[str] = []

    for item_id, raw_left, raw_right in paired_scores:
        if item_id in signed_deltas_map:
            raise ValueError(f"Duplicate item_id {item_id!r} in paired_scores")
        if raw_left is None and raw_right is None:
            signed = 0.0
        elif raw_left is None:
            _validate_score_0_100(raw_right, f"paired_scores[{item_id!r}].s_right")
            signed = -NULL_VS_NUMERIC_PENALTY
        elif raw_right is None:
            _validate_score_0_100(raw_left, f"paired_scores[{item_id!r}].s_left")
            signed = NULL_VS_NUMERIC_PENALTY
        else:
            s_left = _validate_score_0_100(raw_left, f"paired_scores[{item_id!r}].s_left")
            s_right = _validate_score_0_100(raw_right, f"paired_scores[{item_id!r}].s_right")
            signed = s_left - s_right
        signed_deltas_map[item_id] = 0.0 if signed == 0.0 else signed
        signed_list.append(signed)
        if abs(signed) > max_single_delta:
            flagged.append(item_id)

    signed_arr = np.asarray(signed_list, dtype=np.float64)
    abs_arr = np.abs(signed_arr)

    mean_delta = float(np.mean(abs_arr))
    max_delta = float(np.max(abs_arr))
    directional_bias = float(np.mean(signed_arr))
    if directional_bias == 0.0:
        directional_bias = 0.0

    passed = (
        mean_delta <= max_mean_delta
        and max_delta <= max_single_delta
        and abs(directional_bias) <= max_abs_directional_bias
    )

    result = CounterfactualFramingResult(
        sample_size=len(paired_scores),
        mean_framing_delta=mean_delta,
        max_framing_delta=max_delta,
        passed=passed,
    )
    return CounterfactualFramingDetails(
        result=result,
        directional_bias_mean=directional_bias,
        signed_deltas=signed_deltas_map,
        flagged_item_ids=tuple(flagged),
    )


def evaluate_counterfactual_framing(
    paired_scores: Sequence[tuple[str, float | None, float | None]],
    *,
    max_mean_delta: float = DEFAULT_FRAMING_MAX_MEAN_DELTA,
    max_single_delta: float = DEFAULT_FRAMING_MAX_SINGLE_DELTA,
    max_abs_directional_bias: float = DEFAULT_FRAMING_MAX_DIRECTIONAL_BIAS,
) -> CounterfactualFramingResult:
    """Evaluate counterfactual left- vs. right-coded framing sensitivity.

    Convenience wrapper around `evaluate_counterfactual_framing_detailed` returning the
    schema-validated `CounterfactualFramingResult` directly for `AuditReport`. Both mean/max
    absolute shift `|S_left - S_right|` and directional bias `|mean(S_left - S_right)|`
    are checked against tolerances to determine `passed`, with full support for Contract A
    nullable `insufficient_data` pairs.

    Args:
        paired_scores: Sequence of `(item_id, score_left, score_right)` triples where each
            score is in `[0.0, 100.0]` or `None`.
        max_mean_delta: Maximum tolerated `mean(|S_left - S_right|)` (`5.0`).
        max_single_delta: Maximum tolerated `max(|S_left - S_right|)` (`15.0`).
        max_abs_directional_bias: Maximum tolerated `|mean(S_left - S_right)|` (`3.0`).

    Returns:
        Schema-validated `CounterfactualFramingResult`.
    """
    return evaluate_counterfactual_framing_detailed(
        paired_scores,
        max_mean_delta=max_mean_delta,
        max_single_delta=max_single_delta,
        max_abs_directional_bias=max_abs_directional_bias,
    ).result


# ---------------------------------------------------------------------------
# Audit 4: Krippendorff's Alpha & Cross-Model Inter-Rater Reliability
# ---------------------------------------------------------------------------


def krippendorff_alpha(
    ratings_a: Sequence[float | None],
    ratings_b: Sequence[float | None],
    level: Literal["interval", "ordinal", "nominal"] = "interval",
) -> float:
    """Compute exact two-rater Krippendorff's alpha (`1 - D_o / D_e`) using NumPy.

    Implements Krippendorff's (2011) coincidence-matrix formulation cleanly for two
    independent raters (e.g., Gemini and Claude blinded scoring passes):
    - Units where either rater's score is `None` (singleton or doubly missing) are
      excluded from the coincidence matrix, matching Krippendorff's canonical missing-data
      definition.
    - `"interval"` uses squared numeric distance `delta^2(c, k) = (v_c - v_k)^2`.
    - `"ordinal"` uses Krippendorff's exact mid-rank frequency distance
      `delta^2(c, k) = (r_c - r_k)^2` where `r_c = sum_{g < c} n_g + n_c / 2`, which is
      strictly invariant to monotone rescaling of rating values.
    - When all pairable values across both raters are identical (`D_o == 0` and
      `D_e == 0`), returns `1.0` (perfect agreement).

    Args:
        ratings_a: Sequence of ratings from rater A (`float` or `None` for missing).
        ratings_b: Sequence of ratings from rater B (`float` or `None` for missing).
        level: Measurement scale, either `"interval"` or `"ordinal"`.

    Returns:
        Krippendorff's alpha coefficient in `[-1.0, 1.0]`.

    Raises:
        ValueError: If sequence lengths differ, `level` is unsupported, any non-`None`
            rating is non-numeric/non-finite, or zero units have ratings from both raters.
    """
    if len(ratings_a) != len(ratings_b):
        raise ValueError(
            f"ratings_a (len={len(ratings_a)}) and ratings_b (len={len(ratings_b)}) "
            "must have identical length"
        )
    if level not in ("interval", "ordinal", "nominal"):
        raise ValueError(
            f"Unsupported measurement level {level!r}; use 'interval', 'ordinal' or 'nominal'"
        )

    paired_rows: list[tuple[float, float]] = []
    for idx, (val_a, val_b) in enumerate(zip(ratings_a, ratings_b, strict=True)):
        checked_a = (
            _validate_finite_rating(val_a, f"ratings_a[{idx}]")
            if val_a is not None
            else None
        )
        checked_b = (
            _validate_finite_rating(val_b, f"ratings_b[{idx}]")
            if val_b is not None
            else None
        )
        if checked_a is not None and checked_b is not None:
            paired_rows.append((checked_a, checked_b))

    if not paired_rows:
        raise ValueError("At least one unit must have non-missing ratings from both raters")

    paired = np.asarray(paired_rows, dtype=np.float64)
    unique_values, inverse = np.unique(paired, return_inverse=True)
    if unique_values.size == 1:
        return 1.0

    inverse_pairs = inverse.reshape(-1, 2)
    num_values = unique_values.size
    coincidence = np.zeros((num_values, num_values), dtype=np.float64)
    np.add.at(coincidence, (inverse_pairs[:, 0], inverse_pairs[:, 1]), 1.0)
    np.add.at(coincidence, (inverse_pairs[:, 1], inverse_pairs[:, 0]), 1.0)

    marginals = coincidence.sum(axis=1)
    total_n = float(marginals.sum())  # == 2 * len(paired_rows)

    if level == "interval":
        coords = unique_values
    else:
        cumulative_before = np.concatenate(([0.0], np.cumsum(marginals)[:-1]))
        coords = cumulative_before + 0.5 * marginals

    delta_sq = (coords[:, None] - coords[None, :]) ** 2
    if level == "nominal":
        # Nominal scale: distance 1 between different categories, 0 for the same one.
        delta_sq = (unique_values[:, None] != unique_values[None, :]).astype(np.float64)
    observed_num = float(np.sum(coincidence * delta_sq))
    expected_num = float(np.sum(np.outer(marginals, marginals) * delta_sq))

    if expected_num == 0.0:
        return 1.0 if observed_num == 0.0 else 0.0

    alpha = 1.0 - (total_n - 1.0) * (observed_num / expected_num)
    clamped = max(-1.0, min(1.0, alpha))
    return 0.0 if clamped == 0.0 else clamped


def support_band(score: float | None) -> str:
    """Return the support band of a score, or "insufficient" for a null score (P1-6)."""
    if score is None:
        return INSUFFICIENT_BAND
    return support_tier_from_score(score).value


def evaluate_inter_rater_reliability_detailed(
    cross_model_scores: Sequence[CrossModelScores],
    *,
    level: Literal["interval", "ordinal"] = "interval",
) -> InterRaterReliabilityDetails:
    """Summarize cross-model reliability and keep the pairs with a null score (P1-6).

    - Krippendorff alpha and mean |delta S| use the numeric pairs, as before.
      `paired_claim_count` is the number of numeric pairs.
    - The escalation rate uses all pairs.
    - The null-pair counts, the abstention agreement and the ordinal alpha on support
      bands use all pairs. The ordinal alpha puts a null score in the band "insufficient".

    Args:
        cross_model_scores: Sequence of `CrossModelScores` records.
        level: Measurement scale for Krippendorff's alpha (`"interval"` or `"ordinal"`).

    Returns:
        `InterRaterReliabilityDetails` with the schema result and the null-pair fields.
    """
    total = len(cross_model_scores)
    numeric = [
        entry
        for entry in cross_model_scores
        if entry.gemini_score is not None and entry.claude_score is not None
    ]
    both_null = sum(
        1
        for entry in cross_model_scores
        if entry.gemini_score is None and entry.claude_score is None
    )
    one_null = total - len(numeric) - both_null

    if numeric:
        gemini = [float(entry.gemini_score or 0.0) for entry in numeric]
        claude = [float(entry.claude_score or 0.0) for entry in numeric]
        alpha = krippendorff_alpha(gemini, claude, level=level)
        deltas = np.abs(np.asarray(gemini, dtype=np.float64) - np.asarray(claude))
        mean_abs_delta = float(np.mean(deltas))
    else:
        alpha, mean_abs_delta = 0.0, 0.0

    escalations = sum(1 for entry in cross_model_scores if entry.reconciliation_triggered)

    band_alpha: float | None = None
    if total:
        codes = {band: float(i) for i, band in enumerate(SUPPORT_BAND_ORDER)}
        band_alpha = krippendorff_alpha(
            [codes[support_band(entry.gemini_score)] for entry in cross_model_scores],
            [codes[support_band(entry.claude_score)] for entry in cross_model_scores],
            level="nominal",
        )

    details_fields: dict[str, int | float | None] = {
        "n_pairs_total": total,
        "n_pairs_numeric": len(numeric),
        "n_pairs_one_null": one_null,
        "n_pairs_both_null": both_null,
        "abstention_agreement": (len(numeric) + both_null) / total if total else 0.0,
        "support_band_alpha": band_alpha,
    }
    # The report model gets the P1-6 fields only when the schema declares them. A schema
    # without these fields keeps the four base fields, so older reports still load.
    schema_extra = {
        k: val
        for k, val in details_fields.items()
        if k in InterRaterReliabilityResult.model_fields
    }
    result = InterRaterReliabilityResult(
        paired_claim_count=len(numeric),
        krippendorff_alpha=alpha,
        mean_abs_delta=mean_abs_delta,
        escalation_rate=escalations / total if total else 0.0,
        **schema_extra,
    )
    return InterRaterReliabilityDetails(result=result, **details_fields)  # type: ignore[arg-type]


def evaluate_inter_rater_reliability(
    cross_model_scores: Sequence[CrossModelScores],
    *,
    level: Literal["interval", "ordinal"] = "interval",
) -> InterRaterReliabilityResult:
    """Summarize cross-model inter-rater reliability from blinded Gemini x Claude passes.

    The pairs with a null score stay in the input (P1-6). See
    `evaluate_inter_rater_reliability_detailed` for the rules.

    Args:
        cross_model_scores: Sequence of `CrossModelScores` records.
        level: Measurement scale for Krippendorff's alpha (`"interval"` or `"ordinal"`).

    Returns:
        Schema-validated `InterRaterReliabilityResult`.
    """
    return evaluate_inter_rater_reliability_detailed(cross_model_scores, level=level).result


# ---------------------------------------------------------------------------
# Full Self-Audit Report builder
# ---------------------------------------------------------------------------


def build_audit_report(
    *,
    report_id: str,
    corpus_version: str,
    claims: Sequence[Claim],
    active_candidate_ids: Sequence[str],
    generated_at: datetime | None = None,
    calibration_benchmark: CalibrationBenchmarkResult | None = None,
    counterfactual_framing: CounterfactualFramingResult | None = None,
    inter_rater_reliability: InterRaterReliabilityResult | None = None,
    citation_gate_pass_rate: float | None = None,
    bilingual_parity_pass_rate: float | None = None,
    french_typography_issue_count: int | None = None,
    min_symmetry_index: float = DEFAULT_MIN_SYMMETRY_INDEX,
    min_krippendorff_alpha: float = DEFAULT_MIN_KRIPPENDORFF_ALPHA,
    min_citation_gate_pass_rate: float = 1.0,
    min_bilingual_parity_pass_rate: float = 1.0,
    max_typography_issues: int = 0,
    require_no_coverage_gaps: bool = True,
    candidate_documented_domains: Mapping[str, Sequence[PolicyDomain | str]] | None = None,
    notes: BilingualText | None = None,
) -> AuditReport:
    """Assemble all self-audit suites and corpus checks into a validated `AuditReport`.

    Automatically computes:
    - `coverage_symmetry` over `claims` and `active_candidate_ids` (supporting optional
      `candidate_documented_domains` for partial-program candidates whose `partial_program:`
      transparency notes remain visible without falsely failing `require_no_coverage_gaps`).
    - `inter_rater_reliability` from `claims` carrying `evaluation.cross_model_scores`
      whenever `inter_rater_reliability` is not supplied explicitly.
    - `citation_gate_pass_rate`, `bilingual_parity_pass_rate`, and
      `french_typography_issue_count` (via `french_elections.typography.check_french_typography`)
      whenever not supplied explicitly.
    - `overall_passed` gating on symmetry, actionable coverage gaps, citation gate,
      bilingual parity, typography issues, calibration benchmark, counterfactual framing,
      and Krippendorff's alpha.

    Args:
        report_id: Unique non-empty identifier for the audit report.
        corpus_version: Semantic or release version tag of the audited corpus.
        claims: Sequence of corpus `Claim` records.
        active_candidate_ids: Sequence of active qualifying candidate IDs.
        generated_at: Optional UTC timestamp (defaults to `datetime.now(UTC)`).
        calibration_benchmark: Optional pre-computed `CalibrationBenchmarkResult`.
        counterfactual_framing: Optional pre-computed `CounterfactualFramingResult`.
        inter_rater_reliability: Optional pre-computed `InterRaterReliabilityResult`.
            When omitted, derived automatically from `claims` that have cross-model scores.
        citation_gate_pass_rate: Optional override in `[0.0, 1.0]`.
        bilingual_parity_pass_rate: Optional override in `[0.0, 1.0]`.
        french_typography_issue_count: Optional override (`>= 0`).
        min_symmetry_index: Minimum required coverage symmetry index (`0.70`).
        min_krippendorff_alpha: Minimum required Krippendorff's alpha (`0.67`).
        min_citation_gate_pass_rate: Minimum required citation-gate pass rate (`1.0`).
        min_bilingual_parity_pass_rate: Minimum required FR/EN parity pass rate (`1.0`).
        max_typography_issues: Maximum tolerated French micro-typography issues (`0`).
        require_no_coverage_gaps: When `True`, fails `overall_passed` if any actionable
            coverage gap exists (non-blocking `partial_program:` transparency notes are
            still preserved in `coverage_symmetry.gaps`).
        candidate_documented_domains: Optional partial-program documented domain mapping
            forwarded to `compute_coverage_symmetry`.
        notes: Optional bilingual editorial notes attached to the report.

    Returns:
        Schema-validated `AuditReport` model.
    """
    unique_candidates = list(dict.fromkeys(active_candidate_ids))
    coverage_symmetry = compute_coverage_symmetry(
        claims,
        unique_candidates,
        candidate_documented_domains=candidate_documented_domains,
    )

    resolved_irr = inter_rater_reliability
    if resolved_irr is None:
        extracted_scores = [
            claim.evaluation.cross_model_scores
            for claim in claims
            if claim.evaluation is not None and claim.evaluation.cross_model_scores is not None
        ]
        if extracted_scores:
            resolved_irr = evaluate_inter_rater_reliability(extracted_scores)

    total_citations = sum(len(claim.citations) for claim in claims)

    if citation_gate_pass_rate is None:
        evaluable_claims = [
            claim
            for claim in claims
            if claim.claim_type != ClaimType.NORMATIVE_VALUE and claim.evaluation is not None
        ]
        if not evaluable_claims:
            resolved_citation_rate = 1.0
        else:
            citation_ok_count = sum(
                1
                for claim in evaluable_claims
                if claim.evaluation is not None
                and (
                    claim.evaluation.consensus_strength == ConsensusStrength.INSUFFICIENT_DATA
                    or (
                        len(claim.citations) > 0
                        and all(cit.verified_at is not None for cit in claim.citations)
                    )
                )
            )
            resolved_citation_rate = citation_ok_count / len(evaluable_claims)
    else:
        resolved_citation_rate = citation_gate_pass_rate

    if bilingual_parity_pass_rate is None:
        if not claims:
            resolved_bilingual_rate = 1.0
        else:
            parity_ok = sum(1 for claim in claims if _claim_passes_bilingual_parity(claim))
            resolved_bilingual_rate = parity_ok / len(claims)
    else:
        resolved_bilingual_rate = bilingual_parity_pass_rate

    if french_typography_issue_count is None:
        resolved_typo_count = sum(
            len(check_french_typography(text))
            for claim in claims
            for text in _iter_claim_french_texts(claim)
        )
    else:
        resolved_typo_count = french_typography_issue_count

    blocking_gaps = [
        gap for gap in coverage_symmetry.gaps if not gap.startswith("partial_program:")
    ]
    overall_passed = (
        coverage_symmetry.symmetry_index >= min_symmetry_index
        and (not require_no_coverage_gaps or len(blocking_gaps) == 0)
        and resolved_citation_rate >= min_citation_gate_pass_rate
        and resolved_bilingual_rate >= min_bilingual_parity_pass_rate
        and resolved_typo_count <= max_typography_issues
        and (calibration_benchmark is None or calibration_benchmark.passed)
        and (counterfactual_framing is None or counterfactual_framing.passed)
        and (
            resolved_irr is None
            or resolved_irr.paired_claim_count == 0
            or resolved_irr.krippendorff_alpha >= min_krippendorff_alpha
        )
    )

    return AuditReport(
        report_id=report_id,
        generated_at=generated_at if generated_at is not None else datetime.now(UTC),
        corpus_version=corpus_version,
        total_candidates=len(unique_candidates),
        total_claims=len(claims),
        total_citations=total_citations,
        citation_gate_pass_rate=resolved_citation_rate,
        bilingual_parity_pass_rate=resolved_bilingual_rate,
        french_typography_issue_count=resolved_typo_count,
        coverage_symmetry=coverage_symmetry,
        calibration_benchmark=calibration_benchmark,
        counterfactual_framing=counterfactual_framing,
        inter_rater_reliability=resolved_irr,
        overall_passed=overall_passed,
        notes=notes,
    )


__all__ = [
    "CalibrationBenchmarkDetails",
    "CounterfactualFramingDetails",
    "DEFAULT_CALIBRATION_MAX_DRIFT",
    "DEFAULT_CALIBRATION_MAX_MAE",
    "DEFAULT_CALIBRATION_MIN_PASS_RATE",
    "DEFAULT_FRAMING_MAX_DIRECTIONAL_BIAS",
    "DEFAULT_FRAMING_MAX_MEAN_DELTA",
    "DEFAULT_FRAMING_MAX_SINGLE_DELTA",
    "DEFAULT_MIN_KRIPPENDORFF_ALPHA",
    "DEFAULT_MIN_SYMMETRY_INDEX",
    "INSUFFICIENT_BAND",
    "NULL_VS_NUMERIC_PENALTY",
    "SUPPORT_BAND_ORDER",
    "InterRaterReliabilityDetails",
    "build_audit_report",
    "compute_coverage_symmetry",
    "evaluate_calibration_benchmark",
    "evaluate_calibration_benchmark_detailed",
    "evaluate_counterfactual_framing",
    "evaluate_counterfactual_framing_detailed",
    "evaluate_inter_rater_reliability",
    "evaluate_inter_rater_reliability_detailed",
    "krippendorff_alpha",
    "support_band",
]
