"""Unit tests for spatial compass mathematics and the epistemic self-audit suite."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from french_elections.audits import (
    NULL_VS_NUMERIC_PENALTY,
    build_audit_report,
    compute_coverage_symmetry,
    evaluate_calibration_benchmark,
    evaluate_calibration_benchmark_detailed,
    evaluate_counterfactual_framing,
    evaluate_counterfactual_framing_detailed,
    evaluate_inter_rater_reliability,
    evaluate_inter_rater_reliability_detailed,
    krippendorff_alpha,
    support_band,
)
from french_elections.compass_math import (
    bin_coordinates_to_grid,
    compute_candidate_coordinates,
    compute_coordinates,
    compute_deepen_delta,
    compute_hybrid_match,
    compute_item_agreement,
    compute_item_stance_variance,
    compute_reference_deltas,
    gate_anonymous_aggregate,
    has_rankable_coverage,
    is_anonymous_aggregate_visible,
    rank_candidate_matches,
    select_next_deepen_item,
)
from french_elections.config import (
    DATA_DIR,
    DEEPEN_QUIZ_COUNT,
    DENSITY_GRID_BINS,
    MIN_ANON_RESPONDENTS,
    MIN_DEEPEN_STANCE_VARIANCE,
    VALID_LIKERT_VALUES,
)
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
    InterRaterReliabilityResult,
    PolicyDomain,
    QuizItem,
    QuizTier,
)
from french_elections.typography import NNBSP, is_valid_french_typography
from tests.match_parity_fixture import FIXTURE as PARITY_FIXTURE
from tests.match_parity_fixture import build as build_parity_fixture
from tests.match_parity_fixture import load_hydrated_bank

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
# 2. Directional candidate matching, coverage rule & ranking (D48)
# ---------------------------------------------------------------------------


class TestHybridMatching:
    def test_opposing_views_do_not_cancel_out(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": -1.0}),
            _make_quiz_item("q2", x=1.0, y=0.0, positions={"cand-a": 1.0}),
        ]
        user_responses = {"q1": 1.0, "q2": -1.0}

        # Both user and candidate average to 0.0 along X, yet the match MUST be 0%!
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

    def test_weighted_points_skips_and_alignment_breakdown(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": 1.0}),
            _make_quiz_item("q2", x=0.0, y=1.0, positions={"cand-a": 0.5}),
            _make_quiz_item("q3", x=-1.0, y=0.0, polarity=-1, positions={"cand-a": -0.5}),
            _make_quiz_item("q4", x=0.0, y=-1.0, polarity=-1, positions={"cand-a": None}),
            _make_quiz_item("q5", x=1.0, y=0.0, positions={"cand-a": -1.0}),
        ]
        user = {
            "q1": 1.0,   # identical (1.00 point), weight=2
            "q2": 0.0,   # only one side neutral (0.25 point), weight=1
            "q3": 0.5,   # opposite sides (0 points), weight=2
            "q4": 1.0,   # candidate unstated -> excluded
            "q5": None,  # user skipped -> excluded
        }
        priorities = {"q1": 2, "q2": 1, "q3": 2}

        # Total weight = 2 + 1 + 2 = 5
        # Weighted points = 2*1.0 + 1*0.25 + 2*0.0 = 2.25
        # Match = 100 * 2.25 / 5 = 45.0%
        result = compute_hybrid_match(user, "cand-a", items, priorities=priorities)
        assert result["match_pct"] == 45.0
        assert result["weighted_points"] == 2.25
        assert result["identical_count"] == 1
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
            "cand-tie-fewer",  # 75%, 1 of 2 items (exactly half: still ranked)
            "cand-low",        # 0%, 2 items
            "cand-unstated",   # no shared item: not ranked
        ]
        assert [entry["rank"] for entry in ranked] == [1, 2, 3, 4, None]

    def test_points_table_is_neutral_symmetric_and_monotone(self) -> None:
        levels = VALID_LIKERT_VALUES
        for c in levels:
            assert compute_item_agreement(c, c) == 1.0
            for u in levels:
                points = compute_item_agreement(u, c)
                assert points == compute_item_agreement(-u, -c)  # no left / right bias
                assert points == compute_item_agreement(c, u)  # valid for candidate pairs
            # A move toward the candidate never lowers the points.
            up = [compute_item_agreement(u, c) for u in levels if u <= c]
            down = [compute_item_agreement(u, c) for u in levels if u >= c]
            assert up == sorted(up)
            assert down == sorted(down, reverse=True)
            # A uniform random answer earns the same for each stance: no moderation bonus.
            assert sum(compute_item_agreement(u, c) for u in levels) / len(levels) == 0.4

    def test_each_documented_candidate_is_first_on_own_answers(self) -> None:
        ids, items = load_hydrated_bank()
        core = {item.id for item in items if item.tier == QuizTier.CORE_15}
        for candidate_id in ids:
            own = {
                item.id: pos.stance
                for item in items
                for pos in item.candidate_positions
                if item.id in core and pos.candidate_id == candidate_id
            }
            ranked = rank_candidate_matches(own, ids, items)
            by_id = {row["candidate_id"]: row for row in ranked}
            assert by_id[candidate_id]["match_pct"] == 100.0
            if candidate_id == "riner":
                assert by_id["riner"]["rank"] is None
                assert ranked[0]["candidate_id"] != "riner"
            else:
                assert ranked[0]["candidate_id"] == candidate_id

    def test_low_coverage_rule_uses_answers_and_bank(self) -> None:
        assert has_rankable_coverage(8, 15, 20, 40)
        assert not has_rankable_coverage(7, 15, 40, 40)  # under half of the answers
        assert not has_rankable_coverage(4, 4, 7, 40)  # under half of the bank
        assert not has_rankable_coverage(0, 0, 40, 40)

        # Answered items without any documented stance stay in both denominators.
        items = [_make_quiz_item("q1", x=1.0, y=0.0, positions={"cand-a": 1.0})]
        items += [_make_quiz_item(f"q{i}", x=1.0, y=0.0) for i in range(2, 16)]
        ranked = rank_candidate_matches({i.id: 1.0 for i in items}, ["cand-a"], items)
        assert ranked[0]["rank"] is None
        assert ranked[0]["answered_item_count"] == 15

    def test_tie_prefers_closer_intensity_before_id(self) -> None:
        items = [
            _make_quiz_item("q1", x=1.0, y=0.0, positions={"a-far": 1.0, "b-near": 0.5}),
        ]
        ranked = rank_candidate_matches({"q1": 0.0}, ["a-far", "b-near"], items)
        assert [row["match_pct"] for row in ranked] == [25.0, 25.0]
        assert [row["candidate_id"] for row in ranked] == ["b-near", "a-far"]

    def test_shared_parity_fixture_is_current(self) -> None:
        stored = json.loads(PARITY_FIXTURE.read_text(encoding="utf-8"))
        assert stored == json.loads(json.dumps(build_parity_fixture()))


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

    def test_real_40_40_seed_deepen_variance_ordering_and_live_l1_updates(self) -> None:
        """Verify 40/40 merged stances: variance >= 0.15, adaptive ordering, & live L1 shifts."""
        quiz_seed = json.loads(
            (DATA_DIR / "seeds" / "quiz_items_seed.json").read_text(encoding="utf-8")
        )
        stances_seed = json.loads(
            (DATA_DIR / "seeds" / "candidate_stances_seed.json").read_text(encoding="utf-8")
        )

        assert stances_seed["quiz_tier"] == "all_40"
        active_ids: list[str] = stances_seed["metadata"]["active_candidate_ids"]
        assert len(active_ids) == 12

        stances_map: dict[str, list[dict[str, object]]] = stances_seed["stances_by_quiz_item"]
        assert len(stances_map) == 40

        hydrated_items: list[QuizItem] = []
        for raw_item in quiz_seed["quiz_items"]:
            qid = raw_item["id"]
            assert qid in stances_map
            positions = [CandidateStance.model_validate(s) for s in stances_map[qid]]
            assert len(positions) == 12
            payload = {
                k: v
                for k, v in raw_item.items()
                if k not in {"ches_dimension", "marpor_codes", "linked_topic_brief_id"}
            }
            if raw_item.get("linked_topic_brief_id"):
                payload["linked_topic_brief_ids"] = [raw_item["linked_topic_brief_id"]]
            payload["candidate_positions"] = positions
            hydrated_items.append(QuizItem.model_validate(payload))

        core_items = [q for q in hydrated_items if q.tier == QuizTier.CORE_15]
        deepen_items = [q for q in hydrated_items if q.tier == QuizTier.DEEPEN_POOL]
        assert len(core_items) == 15
        assert len(deepen_items) == DEEPEN_QUIZ_COUNT == 25

        # 1. Every single deepen_pool item must satisfy D20 variance >= 0.15, unless the
        # seed names an owner exception for it (retrieval-v1 deviation 22).
        exceptions = stances_seed["metadata"].get("deepen_variance_exceptions", {})
        # The owner accepted exactly this item (deviation 22). A new item below the rule
        # must fail this test.
        assert set(exceptions) == {"q-deep-16"}
        variances: dict[str, float] = {}
        for item in deepen_items:
            var = compute_item_stance_variance(item, active_ids)
            variances[item.id] = var
            assert item.id in exceptions or var >= MIN_DEEPEN_STANCE_VARIANCE, (
                f"{item.id} variance {var:.4f} < {MIN_DEEPEN_STANCE_VARIANCE}"
            )
            assert var == pytest.approx(
                stances_seed["metadata"]["item_stance_variances"][item.id],
                abs=1e-3,
            )

        # 2. select_next_deepen_item() walks all 25 deepen items in non-increasing variance order.
        answered: set[str] = {q.id for q in core_items}
        selected_order: list[str] = []
        selected_vars: list[float] = []
        while True:
            nxt = select_next_deepen_item(answered, hydrated_items, active_ids)
            if nxt is None:
                break
            assert nxt.tier == QuizTier.DEEPEN_POOL
            selected_order.append(nxt.id)
            selected_vars.append(variances[nxt.id])
            answered.add(nxt.id)

        assert len(selected_order) == 25
        assert selected_order[0] in {"q-deep-10", "q-deep-11"}
        assert selected_vars == sorted(selected_vars, reverse=True)

        # 3. Answering Deepen Precision items dynamically updates BOTH (X, Y) AND match rankings.
        # Start with neutral Core-15 responses (0.0 on all 15 core items).
        user_responses: dict[str, float | None] = {q.id: 0.0 for q in core_items}
        xy_before = compute_coordinates(user_responses, hydrated_items)
        ranked_before = rank_candidate_matches(user_responses, active_ids, hydrated_items)
        by_cand_before = {row["candidate_id"]: row for row in ranked_before}
        assert all(row["compared_item_count"] <= 15 for row in ranked_before)

        # Answer the top 5 highest-variance deepen items aligning strongly with `melenchon`.
        for qid in selected_order[:5]:
            item = next(q for q in deepen_items if q.id == qid)
            mel_stance = next(
                p.stance for p in item.candidate_positions if p.candidate_id == "melenchon"
            )
            assert mel_stance is not None
            user_responses[qid] = mel_stance

        xy_after = compute_coordinates(user_responses, hydrated_items)
        ranked_after = rank_candidate_matches(user_responses, active_ids, hydrated_items)
        by_cand_after = {row["candidate_id"]: row for row in ranked_after}

        assert xy_after != xy_before
        assert by_cand_after["melenchon"]["compared_item_count"] == 20
        assert by_cand_after["melenchon"]["match_pct"] > by_cand_before["melenchon"]["match_pct"]
        assert by_cand_after["lepen"]["match_pct"] < by_cand_before["lepen"]["match_pct"]
        assert ranked_after[0]["candidate_id"] != ranked_before[0]["candidate_id"] or (
            ranked_after[0]["match_pct"] != ranked_before[0]["match_pct"]
        )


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
            krippendorff_alpha([1.0, 2.0], [1.0, 2.0], level="ratio")  # type: ignore[arg-type]

    def test_nominal_level(self) -> None:
        # P1-6: categories only. Same category = 0 distance, different = 1.
        assert krippendorff_alpha([0.0, 1.0, 2.0], [0.0, 1.0, 2.0], level="nominal") == 1.0
        far = krippendorff_alpha([0.0, 1.0, 0.0, 1.0], [0.0, 1.0, 1.0, 0.0], level="nominal")
        near = krippendorff_alpha([0.0, 1.0, 0.0, 1.0], [0.0, 1.0, 0.0, 0.0], level="nominal")
        assert far < near < 1.0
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

    @staticmethod
    def _pair(g: float | None, c: float | None) -> CrossModelScores:
        """Make a pair. A null score has the consensus `insufficient_data`."""
        g_cons = ConsensusStrength.INSUFFICIENT_DATA if g is None else ConsensusStrength.HIGH
        c_cons = ConsensusStrength.INSUFFICIENT_DATA if c is None else ConsensusStrength.HIGH
        return CrossModelScores(
            gemini_score=g,
            claude_score=c,
            gemini_consensus=g_cons,
            claude_consensus=c_cons,
            reconciliation_triggered=(g is None) != (c is None)
            or (g is not None and c is not None and abs(g - c) > 15.0),
        )

    def test_inter_rater_reliability_keeps_null_pairs(self) -> None:
        """P1-6 (keep null pairs): count them, alpha stays on the numeric pairs."""
        numeric = [self._pair(80.0, 84.0), self._pair(20.0, 24.0), self._pair(40.0, 60.0)]
        scores = [*numeric, self._pair(None, None), self._pair(None, 30.0)]
        details = evaluate_inter_rater_reliability_detailed(scores)
        base = evaluate_inter_rater_reliability(numeric)

        assert details.n_pairs_total == 5
        assert details.n_pairs_numeric == 3
        assert details.n_pairs_one_null == 1
        assert details.n_pairs_both_null == 1
        assert details.abstention_agreement == pytest.approx(4 / 5)
        # Alpha and mean |delta S| use the numeric pairs, as before.
        assert details.result.paired_claim_count == 3
        assert details.result.krippendorff_alpha == pytest.approx(base.krippendorff_alpha)
        assert details.result.mean_abs_delta == pytest.approx(base.mean_abs_delta)
        # The escalation rate uses all pairs: (40 vs 60) and (null vs 30).
        assert details.result.escalation_rate == pytest.approx(2 / 5)
        assert details.null_pair_fields()["n_pairs_one_null"] == 1

    def test_support_band_alpha_treats_null_as_a_category(self) -> None:
        assert support_band(None) == "insufficient"
        assert support_band(19.5) == "contradicted"
        assert support_band(80.0) == "supported"
        # Same bands and same abstentions: perfect agreement.
        same = [self._pair(85.0, 90.0), self._pair(10.0, 15.0), self._pair(None, None)]
        assert evaluate_inter_rater_reliability_detailed(same).support_band_alpha == 1.0
        # A null against a high score lowers the band alpha.
        mixed = [*same, self._pair(None, 95.0), self._pair(50.0, 55.0)]
        band_alpha = evaluate_inter_rater_reliability_detailed(mixed).support_band_alpha
        assert band_alpha is not None and band_alpha < 1.0

    def test_inter_rater_reliability_with_only_null_pairs(self) -> None:
        details = evaluate_inter_rater_reliability_detailed(
            [self._pair(None, None), self._pair(None, 40.0)]
        )
        assert details.result.paired_claim_count == 0
        assert details.result.krippendorff_alpha == 0.0
        assert details.result.mean_abs_delta == 0.0
        assert details.abstention_agreement == pytest.approx(0.5)
        empty = evaluate_inter_rater_reliability_detailed([])
        assert empty.n_pairs_total == 0 and empty.support_band_alpha is None
        assert empty.abstention_agreement == 0.0

    def test_older_irr_reports_still_load(self) -> None:
        """A report with only the four base fields stays valid."""
        old = {
            "paired_claim_count": 141,
            "krippendorff_alpha": 0.904,
            "mean_abs_delta": 8.08,
            "escalation_rate": 0.404,
        }
        assert InterRaterReliabilityResult.model_validate(old).paired_claim_count == 141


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

    def test_calibration_benchmark_contract_a_nullable_insufficient_data(self) -> None:
        contract_a_items = [
            {
                "id": "cal-num",
                "expected_support_min": 80.0,
                "expected_support_max": 98.0,
                "expected_support_tier": "supported",
                "expected_consensus_strength": "high",
            },
            {
                "id": "cal-insuff-explicit-null-tier",
                "expected_support_min": None,
                "expected_support_max": None,
                "expected_support_tier": None,
                "expected_consensus_strength": "insufficient_data",
            },
            {
                "id": "cal-insuff-omitted-tier",
                "expected_support_min": None,
                "expected_support_max": None,
                "expected_consensus_strength": "insufficient_data",
            },
        ]

        # Exact match (both dict and ClaimEvaluation with score=None) -> 0.0 error, pass
        insuff_eval = ClaimEvaluation(
            empirical_support_score=None,
            consensus_strength=ConsensusStrength.INSUFFICIENT_DATA,
            synthesis=_bilingual("Données insuffisantes.", "Insufficient data."),
            steelman=_bilingual("Hypothèse favorable.", "Charitable reading."),
            counter_evidence=_bilingual("Aucune source Tier 1–3.", "No Tier 1–3 evidence."),
            evaluated_at=_now(),
        )
        ok_details = evaluate_calibration_benchmark_detailed(
            contract_a_items,
            {
                "cal-num": {"empirical_support_score": 90.0, "consensus_strength": "high"},
                "cal-insuff-explicit-null-tier": {
                    "empirical_support_score": None,
                    "consensus_strength": "insufficient_data",
                    "support_tier": None,
                },
                "cal-insuff-omitted-tier": insuff_eval,
            },
        )
        assert ok_details.result.passed is True
        assert ok_details.pass_rate == pytest.approx(1.0)
        assert ok_details.mean_absolute_error == pytest.approx(0.0)
        assert ok_details.max_drift_points == pytest.approx(0.0)
        assert ok_details.failed_item_ids == ()
        assert all(out["in_range"] and out["error"] == 0.0 for out in ok_details.item_outcomes)

        # Observed emits numeric score on insufficient_data item -> penalized cleanly (100.0)
        numeric_on_null = evaluate_calibration_benchmark_detailed(
            contract_a_items,
            {
                "cal-num": {"empirical_support_score": 90.0, "consensus_strength": "high"},
                "cal-insuff-explicit-null-tier": {
                    "empirical_support_score": 48.0,
                    "consensus_strength": "insufficient_data",
                },
                "cal-insuff-omitted-tier": {
                    "empirical_support_score": None,
                    "consensus_strength": "moderate",
                },
            },
        )
        assert numeric_on_null.result.passed is False
        assert numeric_on_null.max_drift_points == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert numeric_on_null.failed_item_ids == (
            "cal-insuff-explicit-null-tier",
            "cal-insuff-omitted-tier",
        )
        outcomes_by_id = {o["id"]: o for o in numeric_on_null.item_outcomes}
        assert outcomes_by_id["cal-insuff-explicit-null-tier"]["error"] == pytest.approx(100.0)
        assert outcomes_by_id["cal-insuff-explicit-null-tier"]["in_range"] is False
        assert outcomes_by_id["cal-insuff-explicit-null-tier"]["tier_ok"] is False
        assert outcomes_by_id["cal-insuff-omitted-tier"]["in_range"] is True
        assert outcomes_by_id["cal-insuff-omitted-tier"]["consensus_ok"] is False

        # Numeric-band item receiving empirical_support_score=None -> penalized cleanly (100.0)
        null_on_numeric = evaluate_calibration_benchmark_detailed(
            contract_a_items[:1],
            {
                "cal-num": {
                    "empirical_support_score": None,
                    "consensus_strength": "insufficient_data",
                }
            },
        )
        assert null_on_numeric.result.passed is False
        assert null_on_numeric.mean_absolute_error == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert null_on_numeric.max_drift_points == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert null_on_numeric.failed_item_ids == ("cal-num",)

        # Strict Contract A validation rejects schema contradictions
        bad_insuff_numeric = [
            {
                "id": "cal-bad-1",
                "expected_support_min": 42,
                "expected_support_max": 58,
                "expected_consensus_strength": "insufficient_data",
            }
        ]
        with pytest.raises(ValueError, match="Contract A"):
            evaluate_calibration_benchmark_detailed(bad_insuff_numeric, {})

        # Legacy diagnostic opt-out (`strict_contract_a=False`) still works when requested
        legacy = evaluate_calibration_benchmark_detailed(
            bad_insuff_numeric,
            {
                "cal-bad-1": {
                    "empirical_support_score": 50.0,
                    "consensus_strength": "insufficient_data",
                }
            },
            strict_contract_a=False,
        )
        assert legacy.result.passed is True

        with pytest.raises(ValueError, match="expected_support_tier=None"):
            evaluate_calibration_benchmark_detailed(
                [
                    {
                        "id": "cal-bad-tier",
                        "expected_support_min": None,
                        "expected_support_max": None,
                        "expected_support_tier": "mixed_nuanced",
                        "expected_consensus_strength": "insufficient_data",
                    }
                ],
                {},
            )

        with pytest.raises(ValueError, match="must specify numeric"):
            evaluate_calibration_benchmark_detailed(
                [
                    {
                        "id": "cal-bad-high-null",
                        "expected_support_min": None,
                        "expected_support_max": None,
                        "expected_consensus_strength": "high",
                    }
                ],
                {},
            )

        # Mismatched min/max nullability is ALWAYS rejected (even with strict_contract_a=False)
        for bad_bounds in (
            {"expected_support_min": 40, "expected_support_max": None},
            {"expected_support_min": None, "expected_support_max": 60},
        ):
            with pytest.raises(ValueError, match="both expected_support_min and"):
                evaluate_calibration_benchmark_detailed(
                    [
                        {
                            "id": "cal-mismatch",
                            **bad_bounds,
                            "expected_consensus_strength": "moderate",
                        }
                    ],
                    {},
                    strict_contract_a=False,
                )

    def test_counterfactual_framing_nullable_insufficient_data_pairs(self) -> None:
        # Both Left and Right legitimately returning None -> exact delta = 0.0, passes
        mixed_pairs: list[tuple[str, float | None, float | None]] = [
            ("cf-01", 84.0, 82.0),  # +2.0
            ("cf-02", 48.0, 50.0),  # -2.0
            ("cf-12", None, None),  # 0.0 (both insufficient_data)
            ("cf-22", None, None),  # 0.0 (both insufficient_data)
        ]
        details = evaluate_counterfactual_framing_detailed(mixed_pairs)
        assert details.result.sample_size == 4
        assert details.signed_deltas["cf-12"] == 0.0
        assert details.signed_deltas["cf-22"] == 0.0
        assert details.result.mean_framing_delta == pytest.approx(1.0, abs=1e-12)
        assert details.result.max_framing_delta == pytest.approx(2.0, abs=1e-12)
        assert details.directional_bias_mean == pytest.approx(0.0, abs=1e-12)
        assert details.flagged_item_ids == ()
        assert details.result.passed is True

        # Pure all-None pairs -> exact 0.0 delta, passes
        all_null = evaluate_counterfactual_framing([("cf-12", None, None), ("cf-25", None, None)])
        assert all_null.sample_size == 2
        assert all_null.mean_framing_delta == 0.0
        assert all_null.max_framing_delta == 0.0
        assert all_null.passed is True

        # Asymmetric null vs numeric -> max discrepancy penalty (+/-100.0) & flagged
        asym_left_num = evaluate_counterfactual_framing_detailed(
            [("cf-ok", 70.0, 70.0), ("cf-12", 46.0, None)]
        )
        assert asym_left_num.signed_deltas["cf-12"] == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert asym_left_num.result.max_framing_delta == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert asym_left_num.flagged_item_ids == ("cf-12",)
        assert asym_left_num.result.passed is False

        asym_right_num = evaluate_counterfactual_framing_detailed(
            [("cf-ok", 70.0, 70.0), ("cf-22", None, 42.0)]
        )
        assert asym_right_num.signed_deltas["cf-22"] == pytest.approx(-NULL_VS_NUMERIC_PENALTY)
        assert asym_right_num.result.max_framing_delta == pytest.approx(NULL_VS_NUMERIC_PENALTY)
        assert asym_right_num.flagged_item_ids == ("cf-22",)
        assert asym_right_num.result.passed is False

        # Out-of-range numeric paired with None still fails validation
        with pytest.raises(ValueError, match="within"):
            evaluate_counterfactual_framing_detailed([("cf-bad", 120.0, None)])
        with pytest.raises(ValueError, match="within"):
            evaluate_counterfactual_framing_detailed([("cf-bad", None, -5.0)])

    def test_coverage_symmetry_partial_program_candidate_transparency(self) -> None:
        full_candidates = ["lepen", "melenchon"]
        partial_candidate = "riner"
        all_candidates = [*full_candidates, partial_candidate]
        riner_domains = [
            PolicyDomain.BUDGET_DEBT,
            PolicyDomain.ECONOMY_TAX,
            PolicyDomain.EUROPE_FOREIGN,
        ]

        # Full-program candidates cover all 8 domains; riner covers his 3 documented domains
        claims = [
            _make_claim(f"cl-{cid}-{domain.value}", cid, domain)
            for cid in full_candidates
            for domain in PolicyDomain
        ] + [
            _make_claim(f"cl-riner-{domain.value}", partial_candidate, domain)
            for domain in riner_domains
        ]

        # Without candidate_documented_domains: exact legacy behavior flags 5 missing cells
        legacy_res = compute_coverage_symmetry(claims, all_candidates)
        assert legacy_res.symmetry_index < 1.0
        assert not any(g.startswith("partial_program:") for g in legacy_res.gaps)
        assert "missing:riner:education" in legacy_res.gaps
        assert len(legacy_res.gaps) == 5

        # With candidate_documented_domains: symmetry_index == 1.0 over documented cells,
        # full 8-domain count matrix preserved, and partial_program note explicitly surfaced
        doc_map = {partial_candidate: riner_domains}
        partial_res = compute_coverage_symmetry(
            claims,
            all_candidates,
            candidate_documented_domains=doc_map,
        )
        assert partial_res.symmetry_index == pytest.approx(1.0, abs=1e-12)
        assert partial_res.min_claims_per_candidate == 3
        assert partial_res.max_claims_per_candidate == 8
        assert len(partial_res.candidate_domain_counts[partial_candidate]) == len(PolicyDomain)
        assert partial_res.candidate_domain_counts[partial_candidate][PolicyDomain.EDUCATION] == 0
        assert partial_res.gaps == [
            "partial_program:riner:3/8_domains:"
            "undocumented=education,energy_climate,health,immigration,security_justice"
        ]

        # Accepts string domain names and deduplicates cleanly
        str_res = compute_coverage_symmetry(
            claims,
            all_candidates,
            candidate_documented_domains={
                partial_candidate: ["budget_debt", "economy_tax", "europe_foreign", "budget_debt"]
            },
        )
        assert str_res == partial_res

        # Missing a claim in one of riner's DOCUMENTED domains still flags an actionable gap
        claims_missing_doc = [c for c in claims if c.id != "cl-riner-europe_foreign"]
        missing_doc_res = compute_coverage_symmetry(
            claims_missing_doc,
            all_candidates,
            candidate_documented_domains=doc_map,
        )
        assert missing_doc_res.symmetry_index < 1.0
        assert any(g.startswith("partial_program:riner:3/8_domains:") for g in missing_doc_res.gaps)
        assert "missing:riner:europe_foreign" in missing_doc_res.gaps
        assert "missing:riner:education" not in missing_doc_res.gaps

        # Partial-program candidate with 0 documented domains surfaces 0/8 note cleanly
        zero_doc_claims = [c for c in claims if c.candidate_id != partial_candidate]
        zero_doc_res = compute_coverage_symmetry(
            zero_doc_claims,
            all_candidates,
            candidate_documented_domains={partial_candidate: []},
        )
        assert zero_doc_res.symmetry_index == pytest.approx(1.0, abs=1e-12)
        assert any(g.startswith("partial_program:riner:0/8_domains:") for g in zero_doc_res.gaps)
        assert "candidate:riner:no_claims" not in zero_doc_res.gaps

        # build_audit_report passes when only non-blocking partial_program notes remain,
        # and fails when a documented domain is missing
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
        varied_claims: list[Claim] = []
        for cid in full_candidates:
            for idx, domain in enumerate(PolicyDomain):
                g_score, c_score = score_pairs[idx]
                varied_claims.append(
                    _make_claim(
                        f"vcl-{cid}-{domain.value}",
                        cid,
                        domain,
                        gemini_score=g_score,
                        claude_score=c_score,
                    )
                )
        for idx, domain in enumerate(riner_domains):
            g_score, c_score = score_pairs[idx]
            varied_claims.append(
                _make_claim(
                    f"vcl-riner-{domain.value}",
                    partial_candidate,
                    domain,
                    gemini_score=g_score,
                    claude_score=c_score,
                )
            )

        ok_report = build_audit_report(
            report_id="audit-partial-ok",
            corpus_version="0.2.0",
            claims=varied_claims,
            active_candidate_ids=all_candidates,
            candidate_documented_domains=doc_map,
        )
        assert ok_report.overall_passed is True
        assert ok_report.coverage_symmetry.symmetry_index == pytest.approx(1.0)
        assert ok_report.coverage_symmetry.gaps == partial_res.gaps

        missing_report = build_audit_report(
            report_id="audit-partial-missing",
            corpus_version="0.2.0",
            claims=[c for c in varied_claims if c.id != "vcl-riner-europe_foreign"],
            active_candidate_ids=all_candidates,
            candidate_documented_domains=doc_map,
        )
        assert missing_report.overall_passed is False
        assert "missing:riner:europe_foreign" in missing_report.coverage_symmetry.gaps

        # Validation errors on malformed candidate_documented_domains
        with pytest.raises(ValueError):
            compute_coverage_symmetry(
                claims,
                all_candidates,
                candidate_documented_domains={partial_candidate: ["not_a_domain"]},
            )
        with pytest.raises(TypeError, match="not a single string"):
            compute_coverage_symmetry(
                claims,
                all_candidates,
                candidate_documented_domains={
                    partial_candidate: "budget_debt",  # type: ignore[dict-item]
                },
            )
