"""Spatial political compass mathematics, candidate matching, and CNIL-safe quiz aggregation.

Implements the psychometric and spatial equations specified in:
- `docs/methodology.md` (§5 Political Compass Coordinate & Quiz Mathematics)
- `docs/architecture.md` (§2.3 Privacy-by-Design Anonymous Quiz Analytics, §3.5 QuizItem)
- `docs/decisions.md` (D20, D27, D29, D30, D48)

All functions are pure, deterministic, and validate inputs strictly against the frozen
pipeline constants in `french_elections.config` and Pydantic models in
`french_elections.schemas`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from french_elections.config import (
    AXIS_MAX,
    AXIS_MIN,
    DENSITY_GRID_BINS,
    MATCH_POINTS_IDENTICAL,
    MATCH_POINTS_ONE_NEUTRAL,
    MATCH_POINTS_OPPOSED,
    MATCH_POINTS_SAME_SIDE,
    MIN_ANON_RESPONDENTS,
    MIN_MATCH_COVERAGE,
    VALID_LIKERT_VALUES,
    VALID_PRIORITY_WEIGHTS,
)
from french_elections.schemas import (
    BilingualText,
    CandidateCoordinates,
    DomainCoordinate,
    PolicyDomain,
    QuizItem,
    QuizTier,
)
from french_elections.typography import NNBSP, format_french_number

_VALID_LIKERT_SET: frozenset[float] = frozenset(VALID_LIKERT_VALUES)
_VALID_PRIORITY_SET: frozenset[int] = frozenset(VALID_PRIORITY_WEIGHTS)

_OPT_IN_SAMPLE_DISCLAIMER: BilingualText = BilingualText(
    fr=(
        "Échantillon web volontaire non représentatif de la population française"
        f"{NNBSP}; données strictement agrégées sans identifiant personnel."
    ),
    en=(
        "Opt-in web respondent sample, not a representative French poll; "
        "strictly aggregated counts with zero personal identifiers."
    ),
)


# ---------------------------------------------------------------------------
# Internal input validation helpers
# ---------------------------------------------------------------------------


def _validate_axis_value(value: float, name: str) -> float:
    """Validate that an axis coordinate is a finite number within [AXIS_MIN, AXIS_MAX]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a numeric value, got {type(value).__name__}")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < AXIS_MIN or numeric > AXIS_MAX:
        raise ValueError(f"{name} must be within [{AXIS_MIN}, {AXIS_MAX}], got {value!r}")
    return 0.0 if numeric == 0.0 else numeric


def _validate_likert_response(value: float | None, item_id: str) -> float | None:
    """Validate a single 5-point Likert response (or None for Skip)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(
            f"Response for item {item_id!r} must be a numeric Likert value in "
            f"{VALID_LIKERT_VALUES} or None, got {type(value).__name__}"
        )
    numeric = float(value)
    if not math.isfinite(numeric) or numeric not in _VALID_LIKERT_SET:
        raise ValueError(
            f"Response for item {item_id!r} must be one of {VALID_LIKERT_VALUES} or None, "
            f"got {value!r}"
        )
    return 0.0 if numeric == 0.0 else numeric


def _validate_responses(responses: Mapping[str, float | None]) -> dict[str, float | None]:
    """Validate every entry in a user or candidate response mapping."""
    return {
        item_id: _validate_likert_response(value, item_id)
        for item_id, value in responses.items()
    }


def _validate_priorities(priorities: Mapping[str, int] | None) -> dict[str, int]:
    """Validate priority weights against VALID_PRIORITY_WEIGHTS ({1, 2})."""
    if priorities is None:
        return {}
    validated: dict[str, int] = {}
    for item_id, weight in priorities.items():
        if isinstance(weight, bool) or not isinstance(weight, int):
            raise ValueError(
                f"Priority weight for item {item_id!r} must be an int in "
                f"{VALID_PRIORITY_WEIGHTS}, got {type(weight).__name__}"
            )
        if weight not in _VALID_PRIORITY_SET:
            raise ValueError(
                f"Priority weight for item {item_id!r} must be one of "
                f"{VALID_PRIORITY_WEIGHTS}, got {weight!r}"
            )
        validated[item_id] = weight
    return validated


def _ensure_unique_quiz_items(quiz_items: Sequence[QuizItem]) -> None:
    """Raise ValueError if duplicate quiz item IDs are present."""
    seen: set[str] = set()
    for item in quiz_items:
        if item.id in seen:
            raise ValueError(f"Duplicate QuizItem id {item.id!r}")
        seen.add(item.id)


def _clamp_axis(value: float) -> float:
    """Clamp minor floating-point overshoot to [AXIS_MIN, AXIS_MAX] and normalize -0.0."""
    clamped = max(AXIS_MIN, min(AXIS_MAX, value))
    return 0.0 if clamped == 0.0 else clamped


def _candidate_stance_for_item(item: QuizItem, candidate_id: str) -> float | None:
    """Return a candidate's coded stance on `item`, or None if absent/unstated."""
    for position in item.candidate_positions:
        if position.candidate_id == candidate_id:
            return position.stance
    return None


def _likert_bucket_key(value: float | None) -> str:
    """Return the canonical Firestore histogram bucket key for a Likert answer."""
    if value is None:
        return "skip"
    normalized = 0.0 if value == 0.0 else float(value)
    return f"{normalized:.1f}"


# ---------------------------------------------------------------------------
# 2D Political Compass projection & academic calibration (Methodology §5.2, D20)
# ---------------------------------------------------------------------------


def compute_coordinates(
    responses: Mapping[str, float | None],
    quiz_items: Sequence[QuizItem],
    priorities: Mapping[str, int] | None = None,
) -> tuple[float, float]:
    """Compute normalized 2D political compass coordinates (X, Y) in [-1, +1]^2.

    Implements the exact formula from `docs/methodology.md` §5.2:

        X = sum(p_j * a_{j,X} * u_j) / sum(p_j * |a_{j,X}|)
        Y = sum(p_j * a_{j,Y} * u_j) / sum(p_j * |a_{j,Y}|)

    Skipped or omitted items (`u_j is None`) are excluded from both numerator and
    denominator. Reverse-coding is encoded directly in the sign of each item's
    `axis_weights` `(a_{j,X}, a_{j,Y})`. If an axis has zero total loading across
    all answered items, that axis defaults to the neutral origin `0.0`.

    Args:
        responses: Mapping of `quiz_item.id` to Likert response in
            `{-1.0, -0.5, 0.0, 0.5, 1.0}` or `None` (skipped).
        quiz_items: Ordered sequence of standardized `QuizItem` definitions.
        priorities: Optional mapping of `quiz_item.id` to priority weight in `{1, 2}`.
            Unlisted items default to weight `1`.

    Returns:
        Tuple `(x, y)` with `x` (Economic Inclination) and `y` (Cultural Liberalism
        GAL-TAN) each in `[-1.0, 1.0]`.

    Raises:
        ValueError: If any response is outside `{-1.0, -0.5, 0.0, 0.5, 1.0, None}`,
            any priority weight is outside `{1, 2}`, or duplicate item IDs appear.
    """
    _ensure_unique_quiz_items(quiz_items)
    validated_responses = _validate_responses(responses)
    validated_priorities = _validate_priorities(priorities)

    num_x = 0.0
    den_x = 0.0
    num_y = 0.0
    den_y = 0.0

    for item in quiz_items:
        u = validated_responses.get(item.id)
        if u is None:
            continue
        p = float(validated_priorities.get(item.id, 1))
        ax = item.axis_weights.x
        ay = item.axis_weights.y
        num_x += p * ax * u
        den_x += p * abs(ax)
        num_y += p * ay * u
        den_y += p * abs(ay)

    x = _clamp_axis(num_x / den_x) if den_x > 0.0 else 0.0
    y = _clamp_axis(num_y / den_y) if den_y > 0.0 else 0.0
    return (x, y)


def compute_reference_deltas(
    xy: tuple[float, float],
    reference_xy: tuple[float, float],
) -> dict[str, float]:
    """Compute signed axis deltas, Euclidean distance, and Manhattan distance vs a benchmark.

    Args:
        xy: Computed candidate `(x, y)` coordinates in `[-1.0, 1.0]^2`.
        reference_xy: External academic reference `(ref_x, ref_y)` (CHES or MARPOR)
            normalized to `[-1.0, 1.0]^2`.

    Returns:
        Dictionary containing:
        - `dx`: Signed X-axis delta `x - ref_x`.
        - `dy`: Signed Y-axis delta `y - ref_y`.
        - `abs_dx`: Absolute X-axis delta `|x - ref_x|`.
        - `abs_dy`: Absolute Y-axis delta `|y - ref_y|`.
        - `euclidean`: 2D Euclidean distance `sqrt(dx^2 + dy^2)`.
        - `manhattan`: 2D L1 distance `|dx| + |dy|`.

    Raises:
        ValueError: If any coordinate is non-finite or outside `[-1.0, 1.0]`.
    """
    x = _validate_axis_value(xy[0], "xy[0]")
    y = _validate_axis_value(xy[1], "xy[1]")
    ref_x = _validate_axis_value(reference_xy[0], "reference_xy[0]")
    ref_y = _validate_axis_value(reference_xy[1], "reference_xy[1]")

    dx = x - ref_x
    dy = y - ref_y
    return {
        "dx": 0.0 if dx == 0.0 else dx,
        "dy": 0.0 if dy == 0.0 else dy,
        "abs_dx": abs(dx),
        "abs_dy": abs(dy),
        "euclidean": math.hypot(dx, dy),
        "manhattan": abs(dx) + abs(dy),
    }


def _build_calibration_notes(
    ches_deltas: dict[str, float] | None,
    marpor_deltas: dict[str, float] | None,
) -> BilingualText | None:
    """Build concise bilingual calibration summary with compliant FR typography."""
    if ches_deltas is None and marpor_deltas is None:
        return None

    fr_parts: list[str] = []
    en_parts: list[str] = []

    if ches_deltas is not None:
        fr_parts.append(
            f"Écart CHES{NNBSP}: d = {format_french_number(ches_deltas['euclidean'], decimals=3)} "
            f"(ΔX = {format_french_number(ches_deltas['dx'], decimals=3, signed=True)}, "
            f"ΔY = {format_french_number(ches_deltas['dy'], decimals=3, signed=True)})"
        )
        en_parts.append(
            f"CHES delta: d = {ches_deltas['euclidean']:.3f} "
            f"(ΔX = {ches_deltas['dx']:+.3f}, ΔY = {ches_deltas['dy']:+.3f})"
        )

    if marpor_deltas is not None:
        fr_parts.append(
            f"Écart MARPOR{NNBSP}: "
            f"d = {format_french_number(marpor_deltas['euclidean'], decimals=3)} "
            f"(ΔX = {format_french_number(marpor_deltas['dx'], decimals=3, signed=True)}, "
            f"ΔY = {format_french_number(marpor_deltas['dy'], decimals=3, signed=True)})"
        )
        en_parts.append(
            f"MARPOR delta: d = {marpor_deltas['euclidean']:.3f} "
            f"(ΔX = {marpor_deltas['dx']:+.3f}, ΔY = {marpor_deltas['dy']:+.3f})"
        )

    return BilingualText(
        fr=f"{NNBSP}; ".join(fr_parts) + ".",
        en="; ".join(en_parts) + ".",
    )


def compute_candidate_coordinates(
    candidate_id: str,
    quiz_items: Sequence[QuizItem],
    ches_ref: tuple[float, float] | None = None,
    marpor_ref: tuple[float, float] | None = None,
) -> CandidateCoordinates:
    """Compute a candidate's overall 2D coordinates, domain breakdowns, and benchmark deltas.

    Projects `candidate_id` into the exact same normalized 2D space as quiz respondents
    (`D20`) using their coded stances across `quiz_items` (uniform weight `p = 1`).
    Domains in which the candidate has at least one non-null coded stance are populated
    in `domain_breakdowns`. When `ches_ref` and/or `marpor_ref` are supplied, Euclidean
    calibration deltas are recorded in `ches_delta`/`marpor_delta` and both Euclidean and
    signed axis deltas `(ΔX, ΔY)` are summarized in bilingual `calibration_notes`.

    Args:
        candidate_id: Candidate slug identifier matching `CandidateStance.candidate_id`.
        quiz_items: Sequence of standardized `QuizItem` objects with candidate stances.
        ches_ref: Optional normalized Chapel Hill Expert Survey `(x, y)` reference in
            `[-1.0, 1.0]^2`.
        marpor_ref: Optional normalized Manifesto Project (MARPOR) `(x, y)` reference in
            `[-1.0, 1.0]^2`.

    Returns:
        Schema-validated `CandidateCoordinates` model.

    Raises:
        ValueError: If `quiz_items` contains duplicate IDs or benchmark coordinates fall
            outside `[-1.0, 1.0]`.
    """
    _ensure_unique_quiz_items(quiz_items)

    candidate_responses: dict[str, float | None] = {}
    items_by_domain: dict[PolicyDomain, list[QuizItem]] = {}

    for item in quiz_items:
        items_by_domain.setdefault(item.domain, []).append(item)
        stance = _candidate_stance_for_item(item, candidate_id)
        if stance is not None:
            candidate_responses[item.id] = stance

    overall_x, overall_y = compute_coordinates(candidate_responses, quiz_items)

    domain_breakdowns: dict[PolicyDomain, DomainCoordinate] = {}
    for domain, domain_items in items_by_domain.items():
        answered_count = sum(1 for item in domain_items if item.id in candidate_responses)
        if answered_count == 0:
            continue
        dx, dy = compute_coordinates(candidate_responses, domain_items)
        domain_breakdowns[domain] = DomainCoordinate(
            x=dx,
            y=dy,
            item_count=answered_count,
        )

    ches_deltas: dict[str, float] | None = None
    ches_ref_x: float | None = None
    ches_ref_y: float | None = None
    if ches_ref is not None:
        ches_ref_x = _validate_axis_value(ches_ref[0], "ches_ref[0]")
        ches_ref_y = _validate_axis_value(ches_ref[1], "ches_ref[1]")
        ches_deltas = compute_reference_deltas((overall_x, overall_y), (ches_ref_x, ches_ref_y))

    marpor_deltas: dict[str, float] | None = None
    marpor_ref_x: float | None = None
    marpor_ref_y: float | None = None
    if marpor_ref is not None:
        marpor_ref_x = _validate_axis_value(marpor_ref[0], "marpor_ref[0]")
        marpor_ref_y = _validate_axis_value(marpor_ref[1], "marpor_ref[1]")
        marpor_deltas = compute_reference_deltas(
            (overall_x, overall_y),
            (marpor_ref_x, marpor_ref_y),
        )

    return CandidateCoordinates(
        x=overall_x,
        y=overall_y,
        domain_breakdowns=domain_breakdowns,
        ches_reference_x=ches_ref_x,
        ches_reference_y=ches_ref_y,
        ches_delta=ches_deltas["euclidean"] if ches_deltas is not None else None,
        marpor_reference_x=marpor_ref_x,
        marpor_reference_y=marpor_ref_y,
        marpor_delta=marpor_deltas["euclidean"] if marpor_deltas is not None else None,
        calibration_notes=_build_calibration_notes(ches_deltas, marpor_deltas),
    )


# ---------------------------------------------------------------------------
# Directional candidate matching (Methodology §5.3, D29, D48)
# ---------------------------------------------------------------------------


def compute_item_agreement(user_stance: float, candidate_stance: float) -> float:
    """Return the agreement points of one item, in `[0.0, 1.0]`.

    - Identical answers: `1.0`.
    - Same side, different intensity (`+0.5` and `+1.0`): `0.75`.
    - Exactly one side is neutral (`0.0`): `0.25`.
    - Opposite sides: `0.0`.

    The table is symmetric between the two poles and between the two arguments. A uniform
    random answer gets the same expected points (`0.4`) for each possible candidate stance.
    Thus moderate coding and sharp coding give no head start (D48).
    """
    if user_stance == candidate_stance:
        return MATCH_POINTS_IDENTICAL
    product = user_stance * candidate_stance
    if product > 0.0:
        return MATCH_POINTS_SAME_SIDE
    if product < 0.0:
        return MATCH_POINTS_OPPOSED
    return MATCH_POINTS_ONE_NEUTRAL


def _classify_item_alignment(user_stance: float, candidate_stance: float) -> str:
    """Classify single-item alignment as 'agree', 'partial', or 'disagree'."""
    if user_stance == candidate_stance or (user_stance * candidate_stance) > 0.0:
        return "agree"
    if (user_stance * candidate_stance) < 0.0:
        return "disagree"
    return "partial"


def compute_hybrid_match(
    user_responses: Mapping[str, float | None],
    candidate_id: str,
    quiz_items: Sequence[QuizItem],
    priorities: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Compute the directional agreement between a user and a candidate.

    Implements the exact formula from `docs/methodology.md` §5.3 over all items `J_k`
    answered by both the user and `candidate_id`:

        Match(u, k) = 100 * sum(p_j * s(u_j, c_{k,j})) / sum(p_j)

    `s` is the points table of `compute_item_agreement`. The points are added per item, so
    opposite stances on separate issues never cancel out (`u = [+1, -1]` vs `c = [-1, +1]`
    yields `0.0%`, not `100%`). All points are multiples of `0.25`, so the sums are exact
    in binary floating point and Python and TypeScript give identical percentages.

    Args:
        user_responses: Mapping of `quiz_item.id` to user Likert value or `None`.
        candidate_id: Target candidate slug identifier.
        quiz_items: Sequence of standardized `QuizItem` objects.
        priorities: Optional mapping of `quiz_item.id` to priority weight in `{1, 2}`.

    Returns:
        Dictionary with:
        - `candidate_id`: Target candidate ID.
        - `match_pct`: Agreement percentage in `[0.0, 100.0]`, or `None` if there are zero
          mutually answered items.
        - `compared_item_count`: Number of mutually answered items `|J_k|`.
        - `total_weight`: Sum of priority weights `sum(p_j)` over `J_k`.
        - `weighted_points`: Sum of weighted item points `sum(p_j * s_j)`.
        - `weighted_l1_distance`: Sum of weighted item distances `sum(p_j * |u_j - c_{k,j}|)`.
          Only the ranking uses it, to separate candidates with equal percentages.
        - `identical_count`: Count of `"agree"` items with identical answers.
        - `agree_count`: Count of mutually answered items classified as `"agree"`.
        - `partial_count`: Count of mutually answered items classified as `"partial"`.
        - `disagree_count`: Count of mutually answered items classified as `"disagree"`.
        - `breakdown`: Item-by-item list of alignment records (`item_id`, `domain`,
          `user_stance`, `candidate_stance`, `priority`, `distance`,
          `item_agreement_pct`, `alignment`).

    Raises:
        ValueError: If responses, priorities, or quiz items fail validation.
    """
    _ensure_unique_quiz_items(quiz_items)
    validated_responses = _validate_responses(user_responses)
    validated_priorities = _validate_priorities(priorities)

    weighted_points = 0.0
    weighted_l1 = 0.0
    total_weight = 0
    identical_count = 0
    agree_count = 0
    partial_count = 0
    disagree_count = 0
    breakdown: list[dict[str, Any]] = []

    for item in quiz_items:
        u = validated_responses.get(item.id)
        if u is None:
            continue
        c = _candidate_stance_for_item(item, candidate_id)
        if c is None:
            continue

        p = validated_priorities.get(item.id, 1)
        points = compute_item_agreement(u, c)
        dist = abs(u - c)
        weighted_points += p * points
        weighted_l1 += p * dist
        total_weight += p

        alignment = _classify_item_alignment(u, c)
        if alignment == "agree":
            agree_count += 1
            if u == c:
                identical_count += 1
        elif alignment == "partial":
            partial_count += 1
        else:
            disagree_count += 1

        breakdown.append(
            {
                "item_id": item.id,
                "domain": item.domain.value,
                "user_stance": u,
                "candidate_stance": c,
                "priority": p,
                "distance": dist,
                "item_agreement_pct": 100.0 * points,
                "alignment": alignment,
            }
        )

    match_pct = None if total_weight == 0 else 100.0 * weighted_points / total_weight

    return {
        "candidate_id": candidate_id,
        "match_pct": match_pct,
        "compared_item_count": len(breakdown),
        "total_weight": total_weight,
        "weighted_points": weighted_points,
        "weighted_l1_distance": weighted_l1,
        "identical_count": identical_count,
        "agree_count": agree_count,
        "partial_count": partial_count,
        "disagree_count": disagree_count,
        "breakdown": breakdown,
    }


def has_rankable_coverage(
    compared_item_count: int,
    answered_item_count: int,
    coded_item_count: int,
    bank_item_count: int,
) -> bool:
    """Return True if a candidate has enough documented stances to get a rank (D48).

    Two conditions apply, each with the threshold `MIN_MATCH_COVERAGE` (one half):
    1. The candidate has a stance on at least half of the items that the user answered.
    2. The candidate has a stance on at least half of the item bank.
    """
    return (
        compared_item_count > 0
        and compared_item_count >= MIN_MATCH_COVERAGE * answered_item_count
        and coded_item_count >= MIN_MATCH_COVERAGE * bank_item_count
    )


def rank_candidate_matches(
    user_responses: Mapping[str, float | None],
    candidate_ids: Sequence[str],
    quiz_items: Sequence[QuizItem],
    priorities: Mapping[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Rank candidates by descending agreement. Keep low-coverage candidates out of the ranking.

    Items without any candidate position do not count as answered items or bank items.

    Ranked candidates come first. Equal percentages are separated by, in order:
    1. Lower mean distance `weighted_l1_distance / total_weight` (closer intensity).
    2. Higher `compared_item_count` (more shared items).
    3. `candidate_id` in code point order.

    Candidates that fail `has_rankable_coverage` come last with `rank = None`. Their order
    is by `compared_item_count` and then `candidate_id`, never by percentage.

    Args:
        user_responses: Mapping of `quiz_item.id` to user Likert value or `None`.
        candidate_ids: Sequence of candidate IDs to score and rank (deduplicated).
        quiz_items: Full quiz item bank. The coverage rule uses all of its items.
        priorities: Optional mapping of `quiz_item.id` to priority weight in `{1, 2}`.

    Returns:
        List of `compute_hybrid_match` dictionaries, each augmented with
        `answered_item_count` and a 1-indexed `rank` (`None` = not ranked).
    """
    bank = [item for item in quiz_items if item.candidate_positions]
    answered_count = sum(1 for item in bank if user_responses.get(item.id) is not None)

    ranked: list[dict[str, Any]] = []
    unranked: list[dict[str, Any]] = []
    for candidate_id in dict.fromkeys(candidate_ids):
        entry = compute_hybrid_match(
            user_responses,
            candidate_id,
            quiz_items,
            priorities=priorities,
        )
        entry["answered_item_count"] = answered_count
        coded_count = sum(
            1 for item in bank if _candidate_stance_for_item(item, candidate_id) is not None
        )
        rankable = has_rankable_coverage(
            entry["compared_item_count"], answered_count, coded_count, len(bank)
        )
        (ranked if rankable else unranked).append(entry)

    ranked.sort(
        key=lambda r: (
            -r["match_pct"],
            r["weighted_l1_distance"] / r["total_weight"],
            -r["compared_item_count"],
            r["candidate_id"],
        )
    )
    unranked.sort(key=lambda r: (-r["compared_item_count"], r["candidate_id"]))

    for rank_idx, entry in enumerate(ranked, start=1):
        entry["rank"] = rank_idx
    for entry in unranked:
        entry["rank"] = None
    return ranked + unranked


# ---------------------------------------------------------------------------
# Adaptive "Deepen Precision" variance / information-gain selector (D27)
# ---------------------------------------------------------------------------


def compute_item_stance_variance(
    item: QuizItem,
    active_candidate_ids: Sequence[str],
) -> float:
    """Compute population variance of stances across active qualifying candidates.

    Population variance (`ddof=0`) is used because `active_candidate_ids` is the full
    population of qualifying candidates on the compass. Returns `0.0` if fewer than 2
    active candidates have a non-null stance on `item`.

    Args:
        item: Standardized `QuizItem` to evaluate.
        active_candidate_ids: Sequence of active qualifying candidate IDs.

    Returns:
        Population variance of non-null active candidate stances in `[0.0, 1.0]`.
    """
    active_set = set(active_candidate_ids)
    stances = [
        pos.stance
        for pos in item.candidate_positions
        if pos.candidate_id in active_set and pos.stance is not None
    ]
    if len(stances) < 2:
        return 0.0
    return float(np.var(np.asarray(stances, dtype=np.float64), ddof=0))


def select_next_deepen_item(
    answered_ids: set[str],
    quiz_items: Sequence[QuizItem],
    active_candidate_ids: Sequence[str],
) -> QuizItem | None:
    """Select the next unanswered `deepen_pool` item maximizing candidate stance variance.

    Implements the adaptive Deepen Precision question selector (`docs/methodology.md` §5.1,
    `D27`). Among unanswered items with `tier == QuizTier.DEEPEN_POOL`, selects the item
    that maximizes stance variance across `active_candidate_ids` (highest information gain).
    Exact ties in variance (within `1e-12`) are broken by:
    1. Higher count of active candidates with a coded non-null stance on the item.
    2. Higher precomputed `item.information_gain` (if set).
    3. Original item order in `quiz_items` (deterministic).

    Args:
        answered_ids: Set of `QuizItem.id` values already answered or skipped by the user.
        quiz_items: Full sequence of `QuizItem` definitions.
        active_candidate_ids: Sequence of active qualifying candidate IDs.

    Returns:
        The highest-discriminating unanswered `deepen_pool` `QuizItem`, or `None` if no
        unanswered `deepen_pool` items remain.
    """
    _ensure_unique_quiz_items(quiz_items)
    active_set = set(active_candidate_ids)

    best_item: QuizItem | None = None
    best_key: tuple[float, int, float, int] | None = None

    for idx, item in enumerate(quiz_items):
        if item.tier != QuizTier.DEEPEN_POOL or item.id in answered_ids:
            continue

        variance = compute_item_stance_variance(item, active_candidate_ids)
        covered_count = sum(
            1
            for pos in item.candidate_positions
            if pos.candidate_id in active_set and pos.stance is not None
        )
        prior_ig = item.information_gain if item.information_gain is not None else 0.0
        # Higher variance, higher coverage, higher prior IG, earlier index wins.
        sort_key = (round(variance, 12), covered_count, prior_ig, -idx)
        if best_key is None or sort_key > best_key:
            best_key = sort_key
            best_item = item

    return best_item


# ---------------------------------------------------------------------------
# CNIL-compliant anonymous grid binning, atomic deltas & N >= 25 gate (D30)
# ---------------------------------------------------------------------------


def bin_coordinates_to_grid(
    x: float,
    y: float,
    bins: int = DENSITY_GRID_BINS,
) -> tuple[int, int]:
    """Quantize continuous compass coordinates `(x, y)` into discrete 2D grid indices.

    Maps `[-1.0, +1.0]` uniformly onto integer bin indices `0 .. bins - 1`:
    - `-1.0` maps to `0`.
    - `0.0` maps to `bins // 2` (for even `bins`, e.g., `10` for `bins=20`).
    - `+1.0` maps to `bins - 1` (e.g., `19` for `bins=20`).

    Args:
        x: Economic inclination coordinate in `[-1.0, 1.0]`.
        y: Cultural liberalism coordinate in `[-1.0, 1.0]`.
        bins: Number of grid cells per axis (default `DENSITY_GRID_BINS = 20`).

    Returns:
        Tuple `(bin_x, bin_y)` of integers each in `[0, bins - 1]`.

    Raises:
        ValueError: If `bins < 1` (or non-int) or if `x`/`y` is outside `[-1.0, 1.0]`.
    """
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError(f"bins must be a positive integer, got {bins!r}")

    vx = _validate_axis_value(x, "x")
    vy = _validate_axis_value(y, "y")

    span = AXIS_MAX - AXIS_MIN
    bx = min(bins - 1, max(0, int(math.floor(((vx - AXIS_MIN) / span) * bins))))
    by = min(bins - 1, max(0, int(math.floor(((vy - AXIS_MIN) / span) * bins))))
    return (bx, by)


def compute_deepen_delta(
    old_xy: tuple[float, float],
    new_xy: tuple[float, float],
    old_top_match: str | None,
    new_top_match: str | None,
    incremental_answers: Mapping[str, float | None],
    *,
    incremental_priorities: Mapping[str, int] | None = None,
    bins: int = DENSITY_GRID_BINS,
) -> dict[str, Any]:
    """Compute a CNIL-compliant atomic Firestore delta for Deepen Precision updates.

    Implements `docs/architecture.md` §2.3 and `D30`: when a user who already submitted
    their 15-question core quiz answers additional Deepen Precision items, only quantized
    bin shifts (`-1` on `old_bin`, `+1` on `new_bin`), top-match shifts (`-1`/`+1`), and
    incremental per-question histogram bucket counts are emitted. `respondent_count_delta`
    is strictly `0` so respondents are never double-counted, and zero PII or raw exact
    coordinates are retained.

    Args:
        old_xy: User's previous `(x, y)` coordinates before the incremental answers.
        new_xy: User's updated `(x, y)` coordinates after the incremental answers.
        old_top_match: Previous top-matched candidate ID (or `None`).
        new_top_match: Updated top-matched candidate ID (or `None`).
        incremental_answers: Mapping of newly answered `quiz_item.id` to Likert answer
            in `{-1.0, -0.5, 0.0, 0.5, 1.0}` or `None` (`skip`).
        incremental_priorities: Optional mapping of newly answered `quiz_item.id` to
            priority weight in `{1, 2}` (marks `"important_2x": 1` when weight is `2`).
        bins: Grid resolution per axis (default `DENSITY_GRID_BINS = 20`).

    Returns:
        Dictionary of strictly anonymized atomic counter deltas:
        - `respondent_count_delta`: Always `0` (prevents double-counting).
        - `old_bin`: Previous `(bin_x, bin_y)` tuple.
        - `new_bin`: Updated `(bin_x, bin_y)` tuple.
        - `bin_changed`: Boolean indicating whether the quantized cell moved.
        - `density_grid_deltas`: Map of `"bx:by"` keys to `-1`/`+1` increments (empty
          when `old_bin == new_bin`; always zero-sum).
        - `top_match_changed`: Boolean indicating whether top candidate changed.
        - `top_match_deltas`: Map of `candidate_id` to `-1`/`+1` increments (empty when
          unchanged).
        - `question_histogram_deltas`: Per-item map of Likert bucket (or `"skip"`) and
          optional `"important_2x"` increments.
        - `min_anon_respondents`: Configured visibility threshold (`MIN_ANON_RESPONDENTS`).

    Raises:
        ValueError: If coordinates, answers, priorities, or `bins` fail validation.
    """
    validated_answers = _validate_responses(incremental_answers)
    validated_priorities = _validate_priorities(incremental_priorities)

    old_bin = bin_coordinates_to_grid(old_xy[0], old_xy[1], bins=bins)
    new_bin = bin_coordinates_to_grid(new_xy[0], new_xy[1], bins=bins)

    density_grid_deltas: dict[str, int] = {}
    if old_bin != new_bin:
        density_grid_deltas[f"{old_bin[0]}:{old_bin[1]}"] = -1
        density_grid_deltas[f"{new_bin[0]}:{new_bin[1]}"] = 1

    top_match_deltas: dict[str, int] = {}
    if old_top_match != new_top_match:
        if old_top_match is not None:
            top_match_deltas[old_top_match] = -1
        if new_top_match is not None:
            top_match_deltas[new_top_match] = 1

    question_histogram_deltas: dict[str, dict[str, int]] = {}
    for item_id, answer in validated_answers.items():
        bucket_delta: dict[str, int] = {_likert_bucket_key(answer): 1}
        if validated_priorities.get(item_id, 1) == 2:
            bucket_delta["important_2x"] = 1
        question_histogram_deltas[item_id] = bucket_delta

    return {
        "respondent_count_delta": 0,
        "old_bin": old_bin,
        "new_bin": new_bin,
        "bin_changed": old_bin != new_bin,
        "density_grid_deltas": density_grid_deltas,
        "top_match_changed": old_top_match != new_top_match,
        "top_match_deltas": top_match_deltas,
        "question_histogram_deltas": question_histogram_deltas,
        "min_anon_respondents": MIN_ANON_RESPONDENTS,
    }


def is_anonymous_aggregate_visible(
    total_respondents: int,
    *,
    min_respondents: int = MIN_ANON_RESPONDENTS,
) -> bool:
    """Return True iff `total_respondents` meets the CNIL anonymity visibility threshold.

    Enforces `MIN_ANON_RESPONDENTS = 25` (`D30`, `docs/architecture.md` §2.3) so sparse
    early respondent cells cannot be re-identified.

    Args:
        total_respondents: Total completed anonymous quiz submissions.
        min_respondents: Minimum threshold before distributions are surfaced (default `25`).

    Returns:
        `True` if `total_respondents >= min_respondents`, else `False`.

    Raises:
        ValueError: If `total_respondents < 0`, `min_respondents < 1`, or either is non-int.
    """
    if isinstance(total_respondents, bool) or not isinstance(total_respondents, int):
        raise ValueError(
            f"total_respondents must be a non-negative integer, got {total_respondents!r}"
        )
    if total_respondents < 0:
        raise ValueError(f"total_respondents cannot be negative, got {total_respondents}")
    if isinstance(min_respondents, bool) or not isinstance(min_respondents, int):
        raise ValueError(f"min_respondents must be a positive integer, got {min_respondents!r}")
    if min_respondents < 1:
        raise ValueError(f"min_respondents must be >= 1, got {min_respondents}")
    return total_respondents >= min_respondents


def gate_anonymous_aggregate(
    total_respondents: int,
    aggregate_payload: Mapping[str, Any],
    *,
    min_respondents: int = MIN_ANON_RESPONDENTS,
) -> dict[str, Any]:
    """Enforce the CNIL `N >= 25` visibility gate on anonymous quiz aggregate distributions.

    Redacts `aggregate_payload` (returning `data=None`) until `total_respondents` reaches
    `min_respondents`, and always attaches the bilingual opt-in web sample disclaimer.

    Args:
        total_respondents: Total completed anonymous quiz submissions.
        aggregate_payload: Pre-aggregated density grid, histograms, or top-match counts.
        min_respondents: Minimum threshold before displaying distributions (default `25`).

    Returns:
        Gated envelope dictionary containing `visible`, `total_respondents`,
        `min_respondents`, `remaining_until_visible`, `data`, and `sample_disclaimer`.
    """
    visible = is_anonymous_aggregate_visible(
        total_respondents,
        min_respondents=min_respondents,
    )
    return {
        "visible": visible,
        "total_respondents": total_respondents,
        "min_respondents": min_respondents,
        "remaining_until_visible": 0 if visible else (min_respondents - total_respondents),
        "data": dict(aggregate_payload) if visible else None,
        "sample_disclaimer": _OPT_IN_SAMPLE_DISCLAIMER.model_dump(),
    }


__all__ = [
    "bin_coordinates_to_grid",
    "compute_candidate_coordinates",
    "compute_coordinates",
    "compute_deepen_delta",
    "compute_hybrid_match",
    "compute_item_stance_variance",
    "compute_reference_deltas",
    "gate_anonymous_aggregate",
    "is_anonymous_aggregate_visible",
    "rank_candidate_matches",
    "select_next_deepen_item",
]
