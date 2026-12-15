"""Unit tests for spatial compass mathematics and the epistemic self-audit suite."""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from french_elections.audits import (
    build_audit_report,
    compute_coverage_symmetry,
    evaluate_calibration_benchmark,
    evaluate_calibration_benchmark_detailed,
    evaluate_counterfactual_framing,
    evaluate_counterfactual_framing_detailed,
    evaluate_inter_rater_reliability,
    krippendorff_alpha,
)
from french_elections.compass_math import (
    bin_coordinates_to_grid,
    compute_candidate_coordinates,
    compute_coordinates,
    compute_deepen_delta,
    compute_hybrid_match,
    compute_item_stance_variance,
    compute_reference_deltas,
    gate_anonymous_aggregate,
    is_anonymous_aggregate_visible,
    rank_candidate_matches,
    select_next_deepen_item,
)
from french_elections.config import DENSITY_GRID_BINS, MIN_ANON_RESPONDENTS
from french_elections.schemas import (
    AuditReport,
    AxisWeights,
    BilingualText,
    CandidateStance,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    CrossModelScores,
    EvidenceTier,
    PolicyDomain,
    QuizItem,
    QuizTier,
)
from french_elections.typography import NNBSP, is_valid_french_typography

# ---------------------------------------------------------------------------
# Shared test builders
# ---------------------------------------------------------------------------


def _bilingual(fr: str = "Texte français.", en: str = "English text.") -> BilingualText:
    return BilingualText(fr=fr, en=en)


def _now() -> datetime:
    return datetime(2026, 12, 15, 18, 0, tzinfo=UTC)


def _make_quiz_item(
    item_id: str,
    *,
    x: float,
    y: float,
    polarity: int = 1,
    domain: PolicyDomain = PolicyDomain.ECONOMY_TAX,
    tier: QuizTier = QuizTier.CORE_15,
    positions: dict[str, float | None] | None = None,
    information_gain: float | None = None,
) -> QuizItem:
    candidate_positions = []
    for cid, stance in (positions or {}).items():
        if stance is None:
            candidate_positions.append(CandidateStance(candidate_id=cid, stance=None))
        else:
            candidate_positions.append(
                CandidateStance(
                    candidate_id=cid,
                    stance=stance,
                    source_urls=[f"https://example.fr/program/{cid}#{item_id}"],
                )
            )
    return QuizItem(
        id=item_id,
        tier=tier,
        domain=domain,
        statement=_bilingual(f"Proposition {item_id}.", f"Statement {item_id}."),
        axis_weights=AxisWeights(x=x, y=y),
        polarity=polarity,  # type: ignore[arg-type]
        information_gain=information_gain,
        candidate_positions=candidate_positions,
    )


def _make_citation(cit_id: str = "cit-insee-2026") -> Citation:
    return Citation(
        id=cit_id,
        title="Comptes nationaux 2025",
        authors=["INSEE"],
        year=2026,
        venue_or_institution="INSEE",
        tier=EvidenceTier.TIER_2,
        url="https://www.insee.fr/fr/statistiques/8000001",
        verified_at=_now(),
        verification_source="insee",
        stance="supporting",
    )


def _make_claim(
    claim_id: str,
    candidate_id: str,
    domain: PolicyDomain,
    *,
    claim_type: ClaimType = ClaimType.EMPIRICAL_FACT,
    gemini_score: float = 78.0,
    claude_score: float = 82.0,
    consensus: ConsensusStrength = ConsensusStrength.HIGH,
    reconciliation_triggered: bool | None = None,
    quote_fr: str = f"Les dépenses publiques atteignent 57,0{NNBSP}% du PIB.",
) -> Claim:
    if claim_type == ClaimType.NORMATIVE_VALUE:
        return Claim(
            id=claim_id,
            blind_id=uuid4(),
            candidate_id=candidate_id,
            domain=domain,
            source_type=ClaimSourceType.OFFICIAL_PROGRAM,
            claim_type=claim_type,
            verbatim_quote_fr=quote_fr,
            verbatim_quote_en="Public priorities should favor solidarity.",
            source_url=f"https://example.fr/{candidate_id}/{claim_id}",
            statement_date=date(2026, 11, 10),
            neutral_proposition=_bilingual(
                "Priorité budgétaire orientée vers la solidarité.",
                "Budgetary priority oriented toward solidarity.",
            ),
            evaluation=None,
            citations=[],
        )

    delta = abs(gemini_score - claude_score)
    triggered = (
        reconciliation_triggered
        if reconciliation_triggered is not None
        else delta > 15.0
    )
    avg_score = 0.5 * (gemini_score + claude_score)
    evaluation = ClaimEvaluation(
        empirical_support_score=avg_score,
        consensus_strength=consensus,
        synthesis=_bilingual("Synthèse empirique étayée.", "Supported empirical synthesis."),
        steelman=_bilingual("Lecture favorable des données.", "Charitable reading of the data."),
        counter_evidence=_bilingual(
            "Nuances méthodologiques documentées.",
            "Documented methodological caveats.",
        ),
        cross_model_scores=CrossModelScores(
            gemini_score=gemini_score,
            claude_score=claude_score,
            gemini_consensus=consensus,
            claude_consensus=consensus,
            reconciliation_triggered=triggered,
        ),
        evaluated_at=_now(),
    )
    return Claim(
        id=claim_id,
        blind_id=uuid4(),
        candidate_id=candidate_id,
        domain=domain,
        source_type=ClaimSourceType.OFFICIAL_PROGRAM,
        claim_type=claim_type,
        verbatim_quote_fr=quote_fr,
        verbatim_quote_en="Public spending reaches 57.0% of GDP.",
        source_url=f"https://example.fr/{candidate_id}/{claim_id}",
        statement_date=date(2026, 11, 10),
        neutral_proposition=_bilingual(
            f"Les dépenses publiques françaises représentent environ 57,0{NNBSP}% du PIB.",
            "French public spending accounts for roughly 57.0% of GDP.",
        ),
        evaluation=evaluation,
        citations=[_make_citation(f"cit-{claim_id}")],
    )


# ---------------------------------------------------------------------------
# 1. Coordinate math, reverse-coding, weights, and CHES/MARPOR calibration
# ---------------------------------------------------------------------------


class TestCoordinateMath:
    def test_reverse_coded_acquiescence_neutralization(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, polarity=1),
            _make_quiz_item("q2", x=-1.0, y=0.0, polarity=-1),
            _make_quiz_item("q3", x=0.0, y=1.0, polarity=1),
            _make_quiz_item("q4", x=0.0, y=-1.0, polarity=-1),
        ]
        # Pure acquiescence bias (+1 on all items) cancels out exactly to (0, 0).
        all_agree = {"q1": 1.0, "q2": 1.0, "q3": 1.0, "q4": 1.0}
        assert compute_coordinates(all_agree, items) == (0.0, 0.0)

        # Free-market (+X) and culturally liberal (+Y) consistent pattern.
        lib_market = {"q1": 1.0, "q2": -1.0, "q3": 1.0, "q4": -1.0}
        assert compute_coordinates(lib_market, items) == (1.0, 1.0)

        # State-intervention (-X) and culturally traditional (-Y).
        state_trad = {"q1": -1.0, "q2": 1.0, "q3": -1.0, "q4": 1.0}
        assert compute_coordinates(state_trad, items) == (-1.0, -1.0)

    def test_exact_formula_with_secondary_loadings_weights_and_skips(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=-0.5, polarity=1),
            _make_quiz_item("q2", x=-1.0, y=0.5, polarity=-1),
            _make_quiz_item("q3", x=0.5, y=1.0, polarity=1),
            _make_quiz_item("q4", x=-1.0, y=-1.0, polarity=-1),  # will be skipped
        ]
        responses: dict[str, float | None] = {
            "q1": 1.0,
            "q2": -0.5,
            "q3": 0.5,
            "q4": None,  # skipped
        }
        priorities = {"q1": 2, "q2": 1, "q3": 2, "q4": 2}

        # Hand calculation:
        # num_x = 2*(1.0)*(1.0) + 1*(-1.0)*(-0.5) + 2*(0.5)*(0.5) = 2.0 + 0.5 + 0.5 = 3.0
        # den_x = 2*1.0 + 1*1.0 + 2*0.5 = 4.0  => X = 0.75
        # num_y = 2*(-0.5)*(1.0) + 1*(0.5)*(-0.5) + 2*(1.0)*(0.5) = -1.0 - 0.25 + 1.0 = -0.25
        # den_y = 2*0.5 + 1*0.5 + 2*1.0 = 3.5  => Y = -0.25 / 3.5 = -1/14
        x, y = compute_coordinates(responses, items, priorities=priorities)
        assert x == pytest.approx(0.75, abs=1e-12)
        assert y == pytest.approx(-1.0 / 14.0, abs=1e-12)

    def test_all_skipped_or_unmeasured_axis_returns_zero(self) -> None:
        items = [_make_quiz_item("q1", x=1.0, y=0.0)]
        assert compute_coordinates({"q1": None}, items) == (0.0, 0.0)
        assert compute_coordinates({}, items) == (0.0, 0.0)
        assert compute_coordinates({"q1": 0.5}, items) == (0.5, 0.0)

    def test_input_validation_rejects_bad_likert_and_priorities(self) -> None:
        items = [_make_quiz_item("q1", x=1.0, y=0.0)]

        with pytest.raises(ValueError, match="Likert|must be one of"):
            compute_coordinates({"q1": 0.25}, items)
        with pytest.raises(ValueError, match="Likert|numeric"):
            compute_coordinates({"q1": True}, items)  # type: ignore[dict-item]
        with pytest.raises(ValueError, match="Priority weight"):
            compute_coordinates({"q1": 1.0}, items, priorities={"q1": 3})
        with pytest.raises(ValueError, match="Priority weight"):
            compute_coordinates({"q1": 1.0}, items, priorities={"q1": 0})
        with pytest.raises(ValueError, match="Priority weight"):
            compute_coordinates({"q1": 1.0}, items, priorities={"q1": True})  # type: ignore[dict-item]
        with pytest.raises(ValueError, match="Duplicate QuizItem"):
            compute_coordinates({"q1": 1.0}, [items[0], items[0]])

    def test_compute_candidate_coordinates_domains_and_ches_marpor_deltas(self) -> None:
        items = [
            _make_quiz_item(
                "q-econ-1",
                x=1.0,
                y=0.0,
                domain=PolicyDomain.ECONOMY_TAX,
                positions={"alice": 1.0},
            ),
            _make_quiz_item(
                "q-econ-2",
                x=-1.0,
                y=0.5,
                polarity=-1,
                domain=PolicyDomain.ECONOMY_TAX,
                positions={"alice": -0.5},
            ),
            _make_quiz_item(
                "q-imm-1",
                x=0.0,
                y=1.0,
                domain=PolicyDomain.IMMIGRATION,
                positions={"alice": -1.0},
            ),
            _make_quiz_item(
                "q-health-1",
                x=-1.0,
                y=0.0,
                polarity=-1,
                domain=PolicyDomain.HEALTH,
                positions={"alice": None},  # unstated -> excluded
            ),
        ]

        # Overall for alice:
        # num_x = 1.0*1.0 + (-1.0)*(-0.5) = 1.5, den_x = 2.0 => x = 0.75
        # num_y = 0.5*(-0.5) + 1.0*(-1.0) = -1.25, den_y = 1.5 => y = -5/6
        ches_ref = (0.45, -0.43333333333333335)  # dx = +0.3, dy = -0.4 => euclidean = 0.5
        marpor_ref = (0.75, -0.8333333333333334)  # exact match => euclidean = 0.0

        coords = compute_candidate_coordinates(
            "alice",
            items,
            ches_ref=ches_ref,
            marpor_ref=marpor_ref,
        )
        assert coords.x == pytest.approx(0.75, abs=1e-12)
        assert coords.y == pytest.approx(-5.0 / 6.0, abs=1e-12)

        # Domain breakdowns exclude unstated HEALTH domain
        assert set(coords.domain_breakdowns.keys()) == {
            PolicyDomain.ECONOMY_TAX,
            PolicyDomain.IMMIGRATION,
        }
        econ = coords.domain_breakdowns[PolicyDomain.ECONOMY_TAX]
        assert econ.item_count == 2
        assert econ.x == pytest.approx(0.75, abs=1e-12)
        assert econ.y == pytest.approx(-0.5, abs=1e-12)

        imm = coords.domain_breakdowns[PolicyDomain.IMMIGRATION]
        assert imm.item_count == 1
        assert imm.x == 0.0
        assert imm.y == -1.0

        # CHES & MARPOR Euclidean + axis deltas
        assert coords.ches_reference_x == pytest.approx(ches_ref[0])
        assert coords.ches_reference_y == pytest.approx(ches_ref[1])
        assert coords.ches_delta == pytest.approx(0.5, abs=1e-12)
        assert coords.marpor_delta == pytest.approx(0.0, abs=1e-12)

        deltas = compute_reference_deltas((coords.x, coords.y), ches_ref)
        assert deltas["dx"] == pytest.approx(0.3, abs=1e-12)
        assert deltas["dy"] == pytest.approx(-0.4, abs=1e-12)
        assert deltas["abs_dx"] == pytest.approx(0.3, abs=1e-12)
        assert deltas["abs_dy"] == pytest.approx(0.4, abs=1e-12)
        assert deltas["euclidean"] == pytest.approx(0.5, abs=1e-12)
        assert deltas["manhattan"] == pytest.approx(0.7, abs=1e-12)

        # Bilingual calibration notes must pass French Imprimerie nationale typography!
        assert coords.calibration_notes is not None
        assert is_valid_french_typography(coords.calibration_notes.fr)
        assert "CHES" in coords.calibration_notes.en
        assert "MARPOR" in coords.calibration_notes.en

        # Candidate with zero coded stances returns origin & empty domain_breakdowns
        unstated = compute_candidate_coordinates("unknown-cand", items)
        assert (unstated.x, unstated.y) == (0.0, 0.0)
        assert unstated.domain_breakdowns == {}
        assert unstated.calibration_notes is None

        # Out-of-range CHES/MARPOR reference coordinates are rejected
        with pytest.raises(ValueError, match="ches_ref"):
            compute_candidate_coordinates("alice", items, ches_ref=(1.5, 0.0))
        with pytest.raises(ValueError, match="marpor_ref"):
            compute_candidate_coordinates("alice", items, marpor_ref=(0.0, -1.2))


# ---------------------------------------------------------------------------
# 2. Hybrid multi-dimensional L1 candidate matching & ranking
# ---------------------------------------------------------------------------


class TestHybridMatching:
    def test_opposing_views_do_not_cancel_out(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": -1.0}),
            _make_quiz_item("q2", x=1.0, y=0.0, positions={"cand-a": 1.0}),
        ]
        user_responses = {"q1": 1.0, "q2": -1.0}

        # Both user and candidate average to 0.0 along X, yet L1 match MUST be 0%!
        assert compute_coordinates(user_responses, items) == (0.0, 0.0)
        cand_coords = compute_candidate_coordinates("cand-a", items)
        assert (cand_coords.x, cand_coords.y) == (0.0, 0.0)

        match = compute_hybrid_match(user_responses, "cand-a", items)
        assert match["match_pct"] == pytest.approx(0.0, abs=1e-12)
        assert match["compared_item_count"] == 2
        assert match["weighted_l1_distance"] == pytest.approx(4.0)
        assert match["disagree_count"] == 2
        assert match["agree_count"] == 0
        assert all(row["alignment"] == "disagree" for row in match["breakdown"])

    def test_weighted_l1_skips_and_alignment_breakdown(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": 1.0}),
            _make_quiz_item("q2", x=0.0, y=1.0, positions={"cand-a": 0.5}),
            _make_quiz_item("q3", x=-1.0, y=0.0, polarity=-1, positions={"cand-a": -0.5}),
            _make_quiz_item("q4", x=0.0, y=-1.0, polarity=-1, positions={"cand-a": None}),
            _make_quiz_item("q5", x=1.0, y=0.0, positions={"cand-a": -1.0}),
        ]
        user = {
            "q1": 1.0,   # exact agree (dist=0.0), weight=2
            "q2": 0.0,   # partial (dist=0.5), weight=1
            "q3": 0.5,   # disagree opposite sign (dist=1.0), weight=2
            "q4": 1.0,   # candidate unstated -> excluded
            "q5": None,  # user skipped -> excluded
        }
        priorities = {"q1": 2, "q2": 1, "q3": 2}

        # Total weight = 2 + 1 + 2 = 5
        # Weighted L1 = 2*0.0 + 1*0.5 + 2*1.0 = 2.5
        # Match = 100 * (1 - 2.5 / (2 * 5)) = 100 * (1 - 0.25) = 75.0%
        result = compute_hybrid_match(user, "cand-a", items, priorities=priorities)
        assert result["match_pct"] == pytest.approx(75.0, abs=1e-12)
        assert result["compared_item_count"] == 3
        assert result["total_weight"] == 5
        assert result["weighted_l1_distance"] == pytest.approx(2.5)
        assert result["agree_count"] == 1
        assert result["partial_count"] == 1
        assert result["disagree_count"] == 1
        assert [row["alignment"] for row in result["breakdown"]] == [
            "agree",
            "partial",
            "disagree",
        ]

    def test_zero_shared_items_returns_none_match(self) -> None:
        items = [_make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": None})]
        result = compute_hybrid_match({"q1": 1.0}, "cand-a", items)
        assert result["match_pct"] is None
        assert result["compared_item_count"] == 0
        assert result["breakdown"] == []

    def test_rank_candidate_matches_ordering_and_tie_breakers(self) -> None:
        items = [
            _make_quiz_item(
                "q1",
                x=1.0,
                y=0.0,
                positions={
                    "cand-top": 1.0,
                    "cand-tie-more": 0.5,
                    "cand-tie-fewer": 0.5,
                    "cand-low": -1.0,
                    "cand-unstated": None,
                },
            ),
            _make_quiz_item(
                "q2",
                x=0.0,
                y=1.0,
                positions={
                    "cand-top": 1.0,
                    "cand-tie-more": 0.5,
                    "cand-tie-fewer": None,
                    "cand-low": -1.0,
                    "cand-unstated": None,
                },
            ),
        ]
        user = {"q1": 1.0, "q2": 1.0}
        ranked = rank_candidate_matches(
            user,
            ["cand-low", "cand-unstated", "cand-tie-fewer", "cand-top", "cand-tie-more"],
            items,
        )
        assert [entry["candidate_id"] for entry in ranked] == [
            "cand-top",        # 100%, 2 items
            "cand-tie-more",   # 75%, 2 items (beats 1-item tie)
            "cand-tie-fewer",  # 75%, 1 item
            "cand-low",        # 0%, 2 items
            "cand-unstated",   # None, placed last
        ]
        assert [entry["rank"] for entry in ranked] == [1, 2, 3, 4, 5]


# ---------------------------------------------------------------------------
# 3. Deepen Precision adaptive variance selector
# ---------------------------------------------------------------------------


class TestDeepenPrecisionSelector:
    def test_selects_highest_variance_unanswered_deepen_item(self) -> None:
        active = ["c1", "c2", "c3", "c4"]
        items = [
            # Core item with max variance MUST be ignored by deepen selector
            _make_quiz_item(
                "core-max",
                x=1.0,
                y=0.0,
                tier=QuizTier.CORE_15,
                positions={"c1": -1.0, "c2": -1.0, "c3": 1.0, "c4": 1.0},
            ),
            # Already answered deepen item with max variance MUST be skipped
            _make_quiz_item(
                "deep-answered",
                x=1.0,
                y=0.0,
                tier=QuizTier.DEEPEN_POOL,
                positions={"c1": -1.0, "c2": -1.0, "c3": 1.0, "c4": 1.0},
            ),
            # Consensus item -> zero variance
            _make_quiz_item(
                "deep-low",
                x=1.0,
                y=0.0,
                tier=QuizTier.DEEPEN_POOL,
                positions={"c1": 0.5, "c2": 0.5, "c3": 0.5, "c4": 0.5},
            ),
            # Moderate variance: var([-0.5, 0.0, 0.0, 0.5]) = 0.125
            _make_quiz_item(
                "deep-mid",
                x=0.0,
                y=1.0,
                tier=QuizTier.DEEPEN_POOL,
                positions={"c1": -0.5, "c2": 0.0, "c3": 0.0, "c4": 0.5},
            ),
            # Polarizing item with 2 active candidates: var([-1, 1]) = 1.0, coverage=2
            _make_quiz_item(
                "deep-polar-partial",
                x=1.0,
                y=0.0,
                tier=QuizTier.DEEPEN_POOL,
                positions={"c1": -1.0, "c2": 1.0, "c3": None, "c4": None},
            ),
            # Polarizing item across all 4 active candidates: var([-1,-1,1,1]) = 1.0, coverage=4
            _make_quiz_item(
                "deep-polar-full",
                x=0.0,
                y=-1.0,
                polarity=-1,
                tier=QuizTier.DEEPEN_POOL,
                positions={
                    "c1": -1.0,
                    "c2": -1.0,
                    "c3": 1.0,
                    "c4": 1.0,
                    "archived-cand": 0.0,  # non-active candidate ignored!
                },
            ),
        ]

        assert compute_item_stance_variance(items[2], active) == pytest.approx(0.0)
        assert compute_item_stance_variance(items[3], active) == pytest.approx(0.125)
        assert compute_item_stance_variance(items[5], active) == pytest.approx(1.0)

        picked = select_next_deepen_item({"deep-answered"}, items, active)
        assert picked is not None
        assert picked.id == "deep-polar-full"

        # Once full-coverage polarizing item is answered, picks partial-coverage polarizing item
        picked_2 = select_next_deepen_item({"deep-answered", "deep-polar-full"}, items, active)
        assert picked_2 is not None
        assert picked_2.id == "deep-polar-partial"

        # Once all deepen items are answered, returns None
        all_deep_ids = {item.id for item in items if item.tier == QuizTier.DEEPEN_POOL}
        assert select_next_deepen_item(all_deep_ids, items, active) is None

    def test_falls_back_to_precomputed_information_gain_when_unscored(self) -> None:
        items = [
            _make_quiz_item(
                "deep-ig-low",
                x=1.0,
                y=0.0,
                tier=QuizTier.DEEPEN_POOL,
                information_gain=0.25,
            ),
            _make_quiz_item(
                "deep-ig-high",
                x=0.0,
                y=1.0,
                tier=QuizTier.DEEPEN_POOL,
                information_gain=0.91,
            ),
        ]
        picked = select_next_deepen_item(set(), items, ["c1", "c2"])
        assert picked is not None
        assert picked.id == "deep-ig-high"


# ---------------------------------------------------------------------------
# 4. CNIL 20x20 grid binning, Deepen Precision delta, and N >= 25 anonymity gate
# ---------------------------------------------------------------------------


class TestPrivacyAndGridAggregation:
    def test_grid_binning_boundaries_and_validation(self) -> None:
        assert DENSITY_GRID_BINS == 20
        assert bin_coordinates_to_grid(-1.0, -1.0) == (0, 0)
        assert bin_coordinates_to_grid(0.0, 0.0) == (10, 10)
        assert bin_coordinates_to_grid(1.0, 1.0) == (19, 19)
        assert bin_coordinates_to_grid(-1.0, 1.0) == (0, 19)
        assert bin_coordinates_to_grid(1.0, -1.0) == (19, 0)
        assert bin_coordinates_to_grid(-0.0001, 0.0) == (9, 10)
        assert bin_coordinates_to_grid(0.95, -0.95) == (19, 0)

        # Custom bin resolution
        assert bin_coordinates_to_grid(-1.0, 1.0, bins=10) == (0, 9)
        assert bin_coordinates_to_grid(0.0, 0.0, bins=10) == (5, 5)

        with pytest.raises(ValueError, match="must be within"):
            bin_coordinates_to_grid(1.01, 0.0)
        with pytest.raises(ValueError, match="must be within"):
            bin_coordinates_to_grid(0.0, -1.5)
        with pytest.raises(ValueError, match="positive integer"):
            bin_coordinates_to_grid(0.0, 0.0, bins=0)

    def test_compute_deepen_delta_zero_double_count_and_bin_shift(self) -> None:
        delta = compute_deepen_delta(
            old_xy=(-0.2, 0.1),
            new_xy=(0.25, 0.55),
            old_top_match="cand-a",
            new_top_match="cand-b",
            incremental_answers={"q16": 1.0, "q17": None, "q18": -0.5},
            incremental_priorities={"q16": 2, "q18": 1},
        )
        assert delta["respondent_count_delta"] == 0
        assert delta["old_bin"] == (8, 11)
        assert delta["new_bin"] == (12, 15)
        assert delta["bin_changed"] is True
        assert delta["density_grid_deltas"] == {"8:11": -1, "12:15": 1}
        assert sum(delta["density_grid_deltas"].values()) == 0
        assert delta["top_match_changed"] is True
        assert delta["top_match_deltas"] == {"cand-a": -1, "cand-b": 1}
        assert sum(delta["top_match_deltas"].values()) == 0
        assert delta["question_histogram_deltas"] == {
            "q16": {"1.0": 1, "important_2x": 1},
            "q17": {"skip": 1},
            "q18": {"-0.5": 1},
        }
        assert delta["min_anon_respondents"] == MIN_ANON_RESPONDENTS

        # Unchanged bin & unchanged top match -> empty zero-op maps
        same_bin_delta = compute_deepen_delta(
            old_xy=(0.01, 0.02),
            new_xy=(0.08, 0.09),
            old_top_match="cand-a",
            new_top_match="cand-a",
            incremental_answers={"q19": 0.0},
        )
        assert same_bin_delta["bin_changed"] is False
        assert same_bin_delta["density_grid_deltas"] == {}
        assert same_bin_delta["top_match_changed"] is False
        assert same_bin_delta["top_match_deltas"] == {}
        assert same_bin_delta["question_histogram_deltas"] == {"q19": {"0.0": 1}}

    def test_cnil_minimum_respondents_gate(self) -> None:
        assert MIN_ANON_RESPONDENTS == 25
        assert is_anonymous_aggregate_visible(0) is False
        assert is_anonymous_aggregate_visible(24) is False
        assert is_anonymous_aggregate_visible(25) is True
        assert is_anonymous_aggregate_visible(250) is True

        payload = {"density_grid": {"10:10": 12}, "top_matches": {"cand-a": 14}}
        hidden = gate_anonymous_aggregate(24, payload)
        assert hidden["visible"] is False
        assert hidden["data"] is None
        assert hidden["remaining_until_visible"] == 1
        assert is_valid_french_typography(hidden["sample_disclaimer"]["fr"])

        shown = gate_anonymous_aggregate(25, payload)
        assert shown["visible"] is True
        assert shown["data"] == payload
        assert shown["remaining_until_visible"] == 0

        with pytest.raises(ValueError, match="negative"):
            is_anonymous_aggregate_visible(-1)
        with pytest.raises(ValueError, match="non-negative integer"):
            is_anonymous_aggregate_visible(True)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 5. Krippendorff's alpha (interval, ordinal, missing ratings, known values)
# ---------------------------------------------------------------------------


class TestKrippendorffAlpha:
    def test_perfect_agreement_returns_one(self) -> None:
        scores = [10.0, 35.0, 62.0, 88.0, 95.0]
        assert krippendorff_alpha(scores, scores, level="interval") == pytest.approx(1.0, abs=1e-12)
        assert krippendorff_alpha(scores, scores, level="ordinal") == pytest.approx(1.0, abs=1e-12)
        # Constant identical ratings across both raters -> 1.0
        assert krippendorff_alpha([50.0, 50.0, 50.0], [50.0, 50.0, 50.0]) == 1.0

    def test_constant_systematic_disagreement_is_negative(self) -> None:
        # 4 paired units: rater A always 0, rater B always 100
        # Exact analytical value: alpha = -1 + 1/K = -0.75
        a = [0.0, 0.0, 0.0, 0.0]
        b = [100.0, 100.0, 100.0, 100.0]
        alpha_interval = krippendorff_alpha(a, b, level="interval")
        alpha_ordinal = krippendorff_alpha(a, b, level="ordinal")
        assert alpha_interval == pytest.approx(-0.75, abs=1e-12)
        assert alpha_ordinal == pytest.approx(-0.75, abs=1e-12)
        assert alpha_interval < 0.0

    def test_exact_analytical_interval_and_ordinal_with_missing_values(self) -> None:
        # Unit 6 is a singleton (None vs 3.0) and unit 7 is doubly missing (None vs None).
        # Pairable units: (1,1), (2,2), (3,3), (3,2), (2,2), (1,1).
        # Hand-verified exact fractions:
        #   interval alpha = 72 / 83
        #   ordinal  alpha = 167 / 189
        a: list[float | None] = [1.0, 2.0, 3.0, 3.0, 2.0, 1.0, None, None]
        b: list[float | None] = [1.0, 2.0, 3.0, 2.0, 2.0, 1.0, 3.0, None]

        assert krippendorff_alpha(a, b, level="interval") == pytest.approx(72.0 / 83.0, abs=1e-12)
        assert krippendorff_alpha(a, b, level="ordinal") == pytest.approx(167.0 / 189.0, abs=1e-12)

        # Monotone nonlinear stretch (3 -> 100): ordinal alpha is invariant, interval drops!
        a_stretched: list[float | None] = [1.0, 2.0, 100.0, 100.0, 2.0, 1.0, None]
        b_stretched: list[float | None] = [1.0, 2.0, 100.0, 2.0, 2.0, 1.0, 100.0]
        assert krippendorff_alpha(
            a_stretched,
            b_stretched,
            level="ordinal",
        ) == pytest.approx(167.0 / 189.0, abs=1e-12)
        assert krippendorff_alpha(a_stretched, b_stretched, level="interval") < (72.0 / 83.0)

    def test_symmetry_and_brute_force_interval_cross_check(self) -> None:
        a: list[float | None] = [12.0, 45.0, 78.0, 64.0, None, 91.0, 33.0, 50.0]
        b: list[float | None] = [15.0, 40.0, 82.0, 58.0, 70.0, 88.0, 41.0, None]

        # Independent brute-force calculation of 1 - D_o / D_e for interval metric
        pairs = [
            (x, y)
            for x, y in zip(a, b, strict=True)
            if x is not None and y is not None
        ]
        all_vals = [v for pair in pairs for v in pair]
        n = len(all_vals)
        d_o = sum((x - y) ** 2 for x, y in pairs) / len(pairs)
        d_e = sum(
            (all_vals[i] - all_vals[j]) ** 2
            for i in range(n)
            for j in range(n)
            if i != j
        ) / (n * (n - 1))
        expected_alpha = 1.0 - d_o / d_e

        assert krippendorff_alpha(a, b, level="interval") == pytest.approx(
            expected_alpha,
            abs=1e-12,
        )
        # Rater swap symmetry and unit permutation invariance
        assert krippendorff_alpha(a, b, level="interval") == pytest.approx(
            krippendorff_alpha(b, a, level="interval"),
            abs=1e-12,
        )
        assert krippendorff_alpha(a, b, level="ordinal") == pytest.approx(
            krippendorff_alpha(b, a, level="ordinal"),
            abs=1e-12,
        )
        assert krippendorff_alpha(a, b, level="ordinal") == pytest.approx(
            krippendorff_alpha(list(reversed(a)), list(reversed(b)), level="ordinal"),
            abs=1e-12,
        )

    def test_validation_errors(self) -> None:
        with pytest.raises(ValueError, match="identical length"):
            krippendorff_alpha([1.0, 2.0], [1.0])
        with pytest.raises(ValueError, match="Unsupported measurement level"):
            krippendorff_alpha([1.0, 2.0], [1.0, 2.0], level="nominal")  # type: ignore[arg-type]
        with pytest.raises(ValueError, match="At least one unit"):
            krippendorff_alpha([None, 1.0], [2.0, None])
        with pytest.raises(ValueError, match="finite"):
            krippendorff_alpha([float("nan"), 1.0], [1.0, 1.0])

    def test_evaluate_inter_rater_reliability_summary(self) -> None:
        scores = [
            CrossModelScores(
                gemini_score=80.0,
                claude_score=84.0,
                gemini_consensus=ConsensusStrength.HIGH,
                claude_consensus=ConsensusStrength.HIGH,
                reconciliation_triggered=False,
            ),
            CrossModelScores(
                gemini_score=20.0,
                claude_score=24.0,
                gemini_consensus=ConsensusStrength.HIGH,
                claude_consensus=ConsensusStrength.HIGH,
                reconciliation_triggered=False,
            ),
            CrossModelScores(
                gemini_score=40.0,
                claude_score=60.0,
                gemini_consensus=ConsensusStrength.MODERATE,
                claude_consensus=ConsensusStrength.MODERATE,
                reconciliation_triggered=True,
            ),
        ]
        irr = evaluate_inter_rater_reliability(scores)
        assert irr.paired_claim_count == 3
        assert irr.mean_abs_delta == pytest.approx((4.0 + 4.0 + 20.0) / 3.0, abs=1e-12)
        assert irr.escalation_rate == pytest.approx(1.0 / 3.0, abs=1e-12)
        assert -1.0 <= irr.krippendorff_alpha <= 1.0
        assert irr.krippendorff_alpha > 0.7


# ---------------------------------------------------------------------------
# 6. Coverage symmetry, calibration benchmark, counterfactual framing & report
# ---------------------------------------------------------------------------


class TestSelfAuditSuite:
    def test_coverage_symmetry_uniform_vs_skewed_and_gaps(self) -> None:
        candidates = ["cand-a", "cand-b"]

        # Uniform: 1 claim per candidate x all 8 core domains -> symmetry_index == 1.0, no gaps
        uniform_claims = [
            _make_claim(f"cl-{cid}-{domain.value}", cid, domain)
            for cid in candidates
            for domain in PolicyDomain
        ]
        # Extra claim for a withdrawn/non-active candidate must not distort active matrix
        uniform_claims.append(
            _make_claim("cl-withdrawn", "cand-withdrawn", PolicyDomain.ECONOMY_TAX)
        )

        uniform_res = compute_coverage_symmetry(uniform_claims, candidates)
        assert uniform_res.symmetry_index == pytest.approx(1.0, abs=1e-12)
        assert uniform_res.min_claims_per_candidate == 8
        assert uniform_res.max_claims_per_candidate == 8
        assert uniform_res.gaps == []

        # Skewed: cand-a has 5 claims in ECONOMY_TAX only; cand-b has 0 claims
        skewed_claims = [
            _make_claim(f"cl-a-{i}", "cand-a", PolicyDomain.ECONOMY_TAX)
            for i in range(5)
        ]
        skewed_res = compute_coverage_symmetry(skewed_claims, candidates)
        assert skewed_res.symmetry_index < 1.0
        assert skewed_res.symmetry_index == pytest.approx(1.0 / 16.0, abs=1e-12)
        assert skewed_res.min_claims_per_candidate == 0
        assert skewed_res.max_claims_per_candidate == 5
        assert "candidate:cand-b:no_claims" in skewed_res.gaps
        assert "missing:cand-a:health" in skewed_res.gaps
        assert "domain:health:no_claims" in skewed_res.gaps

        # All zero claims -> symmetry_index == 0.0
        empty_res = compute_coverage_symmetry([], candidates)
        assert empty_res.symmetry_index == 0.0
        assert "candidate:cand-a:no_claims" in empty_res.gaps

        # Verifiable-only flag excludes normative_value claims; min_claims_per_cell flags gaps
        normative_mix = list(uniform_claims) + [
            _make_claim(
                "cl-norm",
                "cand-a",
                PolicyDomain.EDUCATION,
                claim_type=ClaimType.NORMATIVE_VALUE,
            )
        ]
        res_all = compute_coverage_symmetry(normative_mix, candidates, verifiable_only=False)
        res_ver = compute_coverage_symmetry(normative_mix, candidates, verifiable_only=True)
        assert res_all.symmetry_index < 1.0
        assert res_ver.symmetry_index == pytest.approx(1.0, abs=1e-12)

        res_min2 = compute_coverage_symmetry(uniform_claims, candidates, min_claims_per_cell=2)
        assert any(gap.startswith("under_covered:cand-a:") for gap in res_min2.gaps)

    def test_calibration_benchmark_pass_fail_and_failed_ids(self) -> None:
        benchmark_items = [
            {
                "id": "cal-01",
                "expected_support_min": 80.0,
                "expected_support_max": 100.0,
                "expected_consensus_strength": "high",
                "expected_support_tier": "supported",
            },
            {
                "id": "cal-02",
                "expected_support_min": 0.0,
                "expected_support_max": 19.0,
                "expected_consensus_strength": "high",
                "expected_support_tier": "contradicted",
            },
            {
                "id": "cal-03",
                "expected_support_min": 40.0,
                "expected_support_max": 59.0,
                "expected_consensus_strength": "contested",
            },
            {
                "id": "cal-04",
                "expected_support_min": None,
                "expected_support_max": None,
                "expected_consensus_strength": "insufficient_data",
            },
        ]

        # All passing
        good_observed = {
            "cal-01": {"empirical_support_score": 92.0, "consensus_strength": "high"},
            "cal-02": {"score": 12.0, "consensus": "high"},
            "cal-03": {"observed_score": 50.0, "observed_consensus": "contested"},
            "cal-04": {
                "empirical_support_score": None,
                "consensus_strength": "insufficient_data",
            },
        }
        good_res = evaluate_calibration_benchmark(benchmark_items, good_observed)
        assert good_res.benchmark_size == 4
        assert good_res.tier_accuracy == pytest.approx(1.0)
        assert good_res.mean_absolute_error == pytest.approx(0.0)
        assert good_res.max_drift_points == pytest.approx(0.0)
        assert good_res.passed is True

        # Failing: cal-02 drifts +11 points out of [0, 19]; cal-03 has wrong consensus tier
        bad_observed = {
            "cal-01": {"empirical_support_score": 88.0, "consensus_strength": "high"},
            "cal-02": {"empirical_support_score": 30.0, "consensus_strength": "high"},
            "cal-03": {"empirical_support_score": 48.0, "consensus_strength": "high"},
            "cal-04": {
                "empirical_support_score": None,
                "consensus_strength": "insufficient_data",
            },
        }
        bad_details = evaluate_calibration_benchmark_detailed(benchmark_items, bad_observed)
        assert bad_details.result.passed is False
        assert bad_details.pass_rate == pytest.approx(0.5)
        assert bad_details.mean_absolute_error == pytest.approx(11.0 / 4.0, abs=1e-12)
        assert bad_details.max_drift_points == pytest.approx(11.0, abs=1e-12)
        assert bad_details.failed_item_ids == ("cal-02", "cal-03")

        # Direct ClaimEvaluation input + missing item ID handling + empty benchmark
        eval_obj = _make_claim(
            "cl-cal",
            "cand-a",
            PolicyDomain.ECONOMY_TAX,
            gemini_score=89.0,
            claude_score=91.0,
        ).evaluation
        assert eval_obj is not None
        partial_details = evaluate_calibration_benchmark_detailed(
            benchmark_items[:2],
            {"cal-01": eval_obj},  # cal-02 missing
        )
        assert partial_details.result.passed is False
        assert partial_details.failed_item_ids == ("cal-02",)
        assert partial_details.max_drift_points == pytest.approx(100.0)

        assert evaluate_calibration_benchmark([], {}).passed is False
        assert evaluate_counterfactual_framing([]).passed is False

    def test_counterfactual_framing_shift_and_directional_bias(self) -> None:
        # Balanced small shifts: |delta| = [2, 4, 2, 4] -> mean=3.0, max=4.0, bias=0.0 -> PASS
        balanced_pairs = [
            ("cf-1", 72.0, 70.0),   # +2
            ("cf-2", 66.0, 70.0),   # -4
            ("cf-3", 50.0, 52.0),   # -2
            ("cf-4", 54.0, 50.0),   # +4
        ]
        balanced_details = evaluate_counterfactual_framing_detailed(balanced_pairs)
        assert balanced_details.result.sample_size == 4
        assert balanced_details.result.mean_framing_delta == pytest.approx(3.0, abs=1e-12)
        assert balanced_details.result.max_framing_delta == pytest.approx(4.0, abs=1e-12)
        assert balanced_details.directional_bias_mean == pytest.approx(0.0, abs=1e-12)
        assert balanced_details.flagged_item_ids == ()
        assert balanced_details.result.passed is True

        # Systematic directional bias: every left-framed item is +4.0 higher!
        # mean abs delta = 4.0 (<= 5.0), max = 4.0 (<= 15.0), BUT directional bias = +4.0 (> 3.0)
        biased_pairs = [
            ("cf-1", 74.0, 70.0),
            ("cf-2", 64.0, 60.0),
            ("cf-3", 54.0, 50.0),
        ]
        biased_details = evaluate_counterfactual_framing_detailed(biased_pairs)
        assert biased_details.directional_bias_mean == pytest.approx(4.0, abs=1e-12)
        assert biased_details.result.mean_framing_delta == pytest.approx(4.0, abs=1e-12)
        assert biased_details.result.passed is False

        # Single extreme outlier (> 15.0) fails and flags item ID
        outlier_pairs = [
            ("cf-ok", 70.0, 70.0),
            ("cf-bad", 80.0, 60.0),  # |delta| = 20.0
        ]
        outlier_details = evaluate_counterfactual_framing_detailed(outlier_pairs)
        assert outlier_details.result.max_framing_delta == pytest.approx(20.0)
        assert outlier_details.flagged_item_ids == ("cf-bad",)
        assert outlier_details.result.passed is False
        assert evaluate_counterfactual_framing(outlier_pairs).passed is False

    def test_build_audit_report_full_validation_and_failure_propagation(self) -> None:
        candidates = ["cand-a", "cand-b"]
        # Create symmetric corpus across all 8 domains for both candidates with varied scores
        # so Krippendorff's alpha is high and well-defined.
        score_pairs = [
            (15.0, 18.0),
            (32.0, 30.0),
            (50.0, 52.0),
            (68.0, 70.0),
            (85.0, 88.0),
            (92.0, 90.0),
            (24.0, 22.0),
            (76.0, 74.0),
        ]
        claims: list[Claim] = []
        for cid in candidates:
            for idx, domain in enumerate(PolicyDomain):
                g_score, c_score = score_pairs[idx]
                claims.append(
                    _make_claim(
                        f"cl-{cid}-{domain.value}",
                        cid,
                        domain,
                        gemini_score=g_score,
                        claude_score=c_score,
                    )
                )

        cal_res = evaluate_calibration_benchmark(
            [
                {
                    "id": "cal-01",
                    "expected_support_min": 80.0,
                    "expected_support_max": 100.0,
                    "expected_consensus_strength": "high",
                }
            ],
            {"cal-01": {"empirical_support_score": 90.0, "consensus_strength": "high"}},
        )
        framing_res = evaluate_counterfactual_framing(
            [("cf-1", 71.0, 70.0), ("cf-2", 69.0, 70.0)]
        )

        report = build_audit_report(
            report_id="audit-2026-12-15",
            corpus_version="0.1.0",
            claims=claims,
            active_candidate_ids=candidates,
            generated_at=_now(),
            calibration_benchmark=cal_res,
            counterfactual_framing=framing_res,
            notes=_bilingual(
                "Audit complet validé sans écart critique.",
                "Full self-audit passed with no critical drift.",
            ),
        )

        assert isinstance(report, AuditReport)
        assert report.total_candidates == 2
        assert report.total_claims == 16
        assert report.total_citations == 16
        assert report.citation_gate_pass_rate == 1.0
        assert report.bilingual_parity_pass_rate == 1.0
        assert report.french_typography_issue_count == 0
        assert report.coverage_symmetry.symmetry_index == pytest.approx(1.0)
        assert report.inter_rater_reliability is not None
        assert report.inter_rater_reliability.paired_claim_count == 16
        assert report.inter_rater_reliability.krippendorff_alpha > 0.99
        assert report.overall_passed is True

        # JSON serialization round-trip preserves exact Pydantic model equality
        round_tripped = AuditReport.model_validate_json(report.model_dump_json())
        assert round_tripped == report

        # Introducing a French micro-typography error (missing \u202F before %) fails overall_passed
        bad_typo_claims = list(claims)
        bad_typo_claims[0] = _make_claim(
            "cl-bad-typo",
            "cand-a",
            PolicyDomain.ECONOMY_TAX,
            quote_fr="Le déficit atteint 5.5% du PIB : chiffre alarmant !",
        )
        typo_report = build_audit_report(
            report_id="audit-typo-fail",
            corpus_version="0.1.0",
            claims=bad_typo_claims,
            active_candidate_ids=candidates,
            calibration_benchmark=cal_res,
            counterfactual_framing=framing_res,
        )
        assert typo_report.french_typography_issue_count > 0
        assert typo_report.overall_passed is False

        # Failing calibration benchmark propagates to overall_passed=False
        failed_cal = evaluate_calibration_benchmark(
            [
                {
                    "id": "cal-01",
                    "expected_support_min": 80.0,
                    "expected_support_max": 100.0,
                    "expected_consensus_strength": "high",
                }
            ],
            {"cal-01": {"empirical_support_score": 40.0, "consensus_strength": "high"}},
        )
        failed_report = build_audit_report(
            report_id="audit-cal-fail",
            corpus_version="0.1.0",
            claims=claims,
            active_candidate_ids=candidates,
            calibration_benchmark=failed_cal,
            counterfactual_framing=framing_res,
        )
        assert failed_report.overall_passed is False

        # Low cross-model Krippendorff's alpha fails overall_passed
        disagreeing_claims = [
            _make_claim(
                f"cl-dis-{cid}-{domain.value}",
                cid,
                domain,
                gemini_score=10.0,
                claude_score=90.0,
                reconciliation_triggered=True,
            )
            for cid in candidates
            for domain in PolicyDomain
        ]
        low_alpha_report = build_audit_report(
            report_id="audit-alpha-fail",
            corpus_version="0.1.0",
            claims=disagreeing_claims,
            active_candidate_ids=candidates,
            calibration_benchmark=cal_res,
            counterfactual_framing=framing_res,
        )
        assert low_alpha_report.inter_rater_reliability is not None
        assert low_alpha_report.inter_rater_reliability.krippendorff_alpha < 0.0
        assert low_alpha_report.inter_rater_reliability.escalation_rate == pytest.approx(1.0)
        assert low_alpha_report.overall_passed is False
