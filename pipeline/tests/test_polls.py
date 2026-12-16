"""Comprehensive unit tests for polling ingestion, weighting, and D04/D05 eligibility."""

from __future__ import annotations

import json
import math
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from french_elections.config import (
    CERTIFIED_POLLSTERS,
    DATA_DIR,
    DATA_RAW_DIR,
    POLL_HALF_LIFE_DAYS,
    POLL_WINDOW_DAYS,
)
from french_elections.polls import (
    PollSeedError,
    PollValidationError,
    aggregate_all_candidates,
    aggregate_candidate_polling,
    canonicalize_pollster,
    check_loi_1977_metadata,
    compute_exponential_weight,
    compute_theoretical_margin_of_error,
    evaluate_candidate_eligibility,
    filter_rolling_window,
    get_latest_fieldwork_date,
    is_certified_poll,
    load_polls_seed,
    validate_certified_pollster,
    validate_loi_1977_metadata,
)
from french_elections.schemas import CandidateStatus, Poll, PollResult
from french_elections.typography import NNBSP, check_french_typography, is_valid_french_typography

# ---------------------------------------------------------------------------
# Shared test builders
# ---------------------------------------------------------------------------

AS_OF = date(2026, 12, 15)


def _make_poll(
    poll_id: str,
    *,
    pollster: str = "IFOP",
    commissioner: str = "Le Figaro",
    fieldwork_end: date = AS_OF,
    fieldwork_days: int = 2,
    publication_date: date | None = None,
    sample_size: int = 1500,
    sampling_method: str = "Méthode des quotas, échantillon représentatif CAWI",
    margin_of_error: float = 2.5,
    hypothesis_label: str = "Hypothèse principale",
    is_primary_hypothesis: bool = True,
    certified: bool = True,
    results: dict[str, float] | list[PollResult] | None = None,
) -> Poll:
    """Construct a valid strict Pydantic Poll fixture with Loi 1977 metadata."""
    fieldwork_start = fieldwork_end - timedelta(days=fieldwork_days)
    if results is None:
        poll_results = [
            PollResult(
                candidate_id="claire-dupont",
                candidate_name="Claire Dupont",
                voting_intention_pct=14.0,
            )
        ]
    elif isinstance(results, dict):
        poll_results = [
            PollResult(
                candidate_id=cid,
                candidate_name=cid.replace("-", " ").title(),
                voting_intention_pct=pct,
            )
            for cid, pct in results.items()
        ]
    else:
        poll_results = results

    return Poll(
        id=poll_id,
        pollster=pollster,
        commissioner=commissioner,
        fieldwork_start=fieldwork_start,
        fieldwork_end=fieldwork_end,
        publication_date=publication_date,
        sample_size=sample_size,
        sampling_method=sampling_method,
        margin_of_error=margin_of_error,
        hypothesis_label=hypothesis_label,
        is_primary_hypothesis=is_primary_hypothesis,
        commission_des_sondages_certified=certified,
        source_url=f"https://example.org/polls/{poll_id}",
        results=poll_results,
    )


# ---------------------------------------------------------------------------
# 1. Certified pollster validation & canonicalization
# ---------------------------------------------------------------------------


class TestCertifiedPollsters:
    def test_all_config_certified_pollsters_validate(self) -> None:
        for pollster in CERTIFIED_POLLSTERS:
            assert validate_certified_pollster(pollster) is True
            assert canonicalize_pollster(pollster) is not None

    @pytest.mark.parametrize(
        ("raw", "expected_canonical"),
        [
            ("IFOP", "IFOP"),
            ("ifop", "IFOP"),
            ("IFOP-Fiducial", "IFOP"),
            ("Ifop / Fiducial", "IFOP"),
            ("Institut IFOP", "IFOP"),
            ("Ipsos", "Ipsos"),
            ("Ipsos-Sopra Steria", "Ipsos"),
            ("IPSOS / Sopra Steria", "Ipsos"),
            ("Ipsos BVA", "Ipsos"),
            ("Élabé", "Elabe"),
            ("elabe", "Elabe"),
            ("OpinionWay", "OpinionWay"),
            ("Opinion Way", "OpinionWay"),
            ("OpinionWay-Vae Solis", "OpinionWay"),
            ("Toluna Harris Interactive", "Toluna Harris Interactive"),
            ("Toluna - Harris Interactive", "Toluna Harris Interactive"),
            ("Harris Interactive / Toluna", "Toluna Harris Interactive"),
            ("Harris Interactive", "Toluna Harris Interactive"),
            ("Toluna", "Toluna Harris Interactive"),
            ("Odoxa", "Odoxa"),
            ("Odoxa-Backbone Consulting", "Odoxa"),
            ("Odoxa-Mascaret", "Odoxa"),
            ("Cluster17", "Cluster17"),
            ("Cluster 17", "Cluster17"),
            ("BVA Xsight", "BVA Xsight"),
            ("bva-xsight", "BVA Xsight"),
            ("BVA", "BVA Xsight"),
            ("CSA", "CSA"),
            ("Institut CSA", "CSA"),
            ("CSA Research", "CSA"),
            ("Verian", "Verian"),
            ("Verian-Epoka", "Verian"),
            ("Verian (ex-Kantar Public)", "Verian"),
        ],
    )
    def test_variants_and_diacritics_canonicalize(self, raw: str, expected_canonical: str) -> None:
        assert validate_certified_pollster(raw) is True
        assert canonicalize_pollster(raw) == expected_canonical

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "YouGov",
            "Twitter Poll",
            "Institut Inconnu",
            "Not IFOP",
            "IFOP Fake",
            "CSASurvey",
            "SuperIpsos",
        ],
    )
    def test_uncertified_pollsters_rejected(self, raw: str) -> None:
        assert validate_certified_pollster(raw) is False
        assert canonicalize_pollster(raw) is None

    def test_is_certified_poll_enforces_both_flag_and_roster(self) -> None:
        good = _make_poll("p1", pollster="IFOP-Fiducial", certified=True)
        uncertified_name = _make_poll("p2", pollster="YouGov", certified=True)
        uncertified_flag = _make_poll("p3", pollster="IFOP", certified=False)

        assert is_certified_poll(good) is True
        assert is_certified_poll(uncertified_name) is False
        assert is_certified_poll(uncertified_flag) is False


# ---------------------------------------------------------------------------
# 2. Rolling window filter & exact 21-day exponential half-life decay
# ---------------------------------------------------------------------------


class TestWindowAndDecayWeights:
    def test_exact_21_day_half_life_decay_weights(self) -> None:
        assert POLL_HALF_LIFE_DAYS == 21.0
        assert compute_exponential_weight(AS_OF, AS_OF) == pytest.approx(1.0)
        assert compute_exponential_weight(AS_OF - timedelta(days=21), AS_OF) == pytest.approx(0.5)
        assert compute_exponential_weight(AS_OF - timedelta(days=42), AS_OF) == pytest.approx(0.25)
        assert compute_exponential_weight(AS_OF - timedelta(days=63), AS_OF) == pytest.approx(0.125)
        assert compute_exponential_weight(AS_OF - timedelta(days=10), AS_OF) == pytest.approx(
            0.5 ** (10.0 / 21.0)
        )

    def test_decay_weight_custom_half_life_and_datetime_coercion(self) -> None:
        w = compute_exponential_weight(
            AS_OF - timedelta(days=14),
            datetime(2026, 12, 15, 12, 0, tzinfo=UTC),
            half_life_days=14.0,
        )
        assert w == pytest.approx(0.5)

    def test_decay_weight_rejects_future_or_invalid_half_life(self) -> None:
        with pytest.raises(ValueError, match="cannot be after as_of"):
            compute_exponential_weight(AS_OF + timedelta(days=1), AS_OF)
        for bad_hl in (0.0, -7.0, math.nan, math.inf, True):
            with pytest.raises(ValueError, match="half_life_days"):
                compute_exponential_weight(AS_OF, AS_OF, half_life_days=bad_hl)  # type: ignore[arg-type]

    def test_rolling_window_exact_90_day_boundaries(self) -> None:
        assert POLL_WINDOW_DAYS == 90
        p_today = _make_poll("d0", fieldwork_end=AS_OF)
        p_90d = _make_poll("d90", fieldwork_end=AS_OF - timedelta(days=90))
        p_91d = _make_poll("d91", fieldwork_end=AS_OF - timedelta(days=91))
        p_future = _make_poll("dfut", fieldwork_end=AS_OF + timedelta(days=1))

        filtered = filter_rolling_window([p_today, p_90d, p_91d, p_future], AS_OF)
        assert [p.id for p in filtered] == ["d0", "d90"]

    def test_rolling_window_rejects_negative_window(self) -> None:
        with pytest.raises(ValueError, match="window_days"):
            filter_rolling_window([], AS_OF, window_days=-1)


# ---------------------------------------------------------------------------
# 3. D04 / D05 candidate eligibility boundary tests
# ---------------------------------------------------------------------------


class TestCandidateEligibility:
    def test_two_waves_across_two_institutes_not_eligible(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 5.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=10),
                results={"cand-a": 5.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["eligible"] is False
        assert diag["qualifying_waves_90d"] == 2
        assert diag["qualifying_institutes_90d"] == 2
        assert diag["reason"] == "insufficient_waves"

    def test_three_waves_from_one_institute_not_eligible(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 4.0},
            ),
            _make_poll(
                "w2",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=20),
                results={"cand-a": 4.5},
            ),
            _make_poll(
                "w3",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=35),
                results={"cand-a": 3.5},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["qualifying_waves_90d"] == 3
        assert diag["qualifying_institutes_90d"] == 1
        assert diag["reason"] == "insufficient_institutes"

    def test_institute_alias_variants_count_as_single_institute(self) -> None:
        # IFOP + IFOP-Fiducial = 1 institute; Toluna + Harris Interactive = 1 institute.
        ifop_polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "w2",
                pollster="IFOP-Fiducial",
                fieldwork_end=AS_OF - timedelta(days=15),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "w3",
                pollster="Ifop / Fiducial",
                fieldwork_end=AS_OF - timedelta(days=25),
                results={"cand-a": 3.0},
            ),
        ]
        status_ifop, diag_ifop = evaluate_candidate_eligibility("cand-a", ifop_polls, AS_OF)
        assert status_ifop is CandidateStatus.NON_QUALIFIED
        assert diag_ifop["qualifying_institutes_90d"] == 1
        assert diag_ifop["qualifying_institutes"] == ["IFOP"]

        toluna_polls = [
            _make_poll(
                "t1",
                pollster="Toluna",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "t2",
                pollster="Harris Interactive",
                fieldwork_end=AS_OF - timedelta(days=15),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "t3",
                pollster="Toluna Harris Interactive",
                fieldwork_end=AS_OF - timedelta(days=25),
                results={"cand-a": 3.0},
            ),
        ]
        status_toluna, diag_toluna = evaluate_candidate_eligibility("cand-a", toluna_polls, AS_OF)
        assert status_toluna is CandidateStatus.NON_QUALIFIED
        assert diag_toluna["qualifying_institutes_90d"] == 1
        assert diag_toluna["qualifying_institutes"] == ["Toluna Harris Interactive"]

    def test_exact_2_0_pct_threshold_across_3_waves_2_institutes_eligible(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP-Fiducial",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 2.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos-Sopra Steria",
                fieldwork_end=AS_OF - timedelta(days=25),
                results={"cand-a": 2.0},
            ),
            _make_poll(
                "w3",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=90),
                results={"cand-a": 2.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.ACTIVE
        assert diag["eligible"] is True
        assert diag["meets_polling_threshold"] is True
        assert diag["qualifying_waves_90d"] == 3
        assert diag["qualifying_institutes_90d"] == 2
        assert diag["qualifying_institutes"] == ["IFOP", "Ipsos"]
        assert diag["latest_fieldwork_date"] == AS_OF - timedelta(days=5)

    def test_1_9_pct_below_threshold_not_eligible(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 2.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=15),
                results={"cand-a": 2.0},
            ),
            _make_poll(
                "w3",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=25),
                results={"cand-a": 1.9},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["wave_count_90d"] == 3
        assert diag["institute_count_90d"] == 3
        assert diag["qualifying_waves_90d"] == 2
        assert diag["qualifying_institutes_90d"] == 2

    def test_91_day_old_wave_excluded(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=10),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=30),
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "w3-stale",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=91),
                results={"cand-a": 4.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["qualifying_waves_90d"] == 2
        assert diag["excluded_outside_window_count"] == 1

    def test_multiple_hypotheses_of_same_wave_do_not_inflate_wave_count(self) -> None:
        # 3 hypotheses from 1 IFOP survey + 1 Ipsos survey = only 2 distinct waves!
        same_end = AS_OF - timedelta(days=7)
        polls = [
            _make_poll(
                "ifop-nov-a",
                pollster="IFOP",
                fieldwork_end=same_end,
                hypothesis_label="Hypothèse A",
                is_primary_hypothesis=True,
                results={"cand-a": 3.0},
            ),
            _make_poll(
                "ifop-nov-b",
                pollster="IFOP",
                fieldwork_end=same_end,
                hypothesis_label="Hypothèse B",
                is_primary_hypothesis=False,
                results={"cand-a": 3.5},
            ),
            _make_poll(
                "ifop-nov-c",
                pollster="IFOP",
                fieldwork_end=same_end,
                hypothesis_label="Hypothèse C",
                is_primary_hypothesis=False,
                results={"cand-a": 4.0},
            ),
            _make_poll(
                "ipsos-nov-a",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=12),
                results={"cand-a": 3.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["wave_count_90d"] == 2
        assert diag["qualifying_waves_90d"] == 2
        assert diag["qualifying_institutes_90d"] == 2

    def test_below_threshold_transition_for_previously_qualified_candidate(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 1.5},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=20),
                results={"cand-a": 1.8},
            ),
        ]
        status, diag = evaluate_candidate_eligibility(
            "cand-a",
            polls,
            AS_OF,
            previous_qualified=True,
        )
        assert status is CandidateStatus.BELOW_THRESHOLD
        assert diag["eligible"] is False
        assert diag["reason"] == "below_threshold_previously_qualified"

    def test_withdrawn_and_official_parrainages_overrides(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=3),
                results={"cand-a": 15.0, "cand-b": 1.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=10),
                results={"cand-a": 16.0, "cand-b": 1.0},
            ),
            _make_poll(
                "w3",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=18),
                results={"cand-a": 14.0, "cand-b": 1.0},
            ),
        ]

        # Withdrawn takes highest precedence even over official parrainages & high polls.
        status_w, diag_w = evaluate_candidate_eligibility(
            "cand-a",
            polls,
            AS_OF,
            official_parrainages_ids={"cand-a", "cand-b"},
            withdrawn_ids={"cand-a"},
        )
        assert status_w is CandidateStatus.WITHDRAWN
        assert diag_w["withdrawn"] is True
        assert diag_w["reason"] == "withdrawn"

        # Post-500 parrainages: candidate NOT on official list -> NON_QUALIFIED even at 15%.
        status_nq, diag_nq = evaluate_candidate_eligibility(
            "cand-a",
            polls,
            AS_OF,
            previous_qualified=True,
            official_parrainages_ids={"cand-b"},
        )
        assert status_nq is CandidateStatus.NON_QUALIFIED
        assert diag_nq["official_parrainages_qualified"] is False
        assert diag_nq["reason"] == "official_parrainages_non_qualified"

        # Post-500 parrainages: candidate ON official list -> ACTIVE even at 1.0%.
        status_act, diag_act = evaluate_candidate_eligibility(
            "cand-b",
            polls,
            AS_OF,
            official_parrainages_ids={"cand-b"},
        )
        assert status_act is CandidateStatus.ACTIVE
        assert diag_act["official_parrainages_qualified"] is True
        assert diag_act["meets_polling_threshold"] is False
        assert diag_act["reason"] == "official_parrainages_qualified"

    def test_uncertified_polls_excluded_from_eligibility(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=5),
                results={"cand-a": 5.0},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=10),
                results={"cand-a": 5.0},
            ),
            _make_poll(
                "w3-bad",
                pollster="YouGov",
                fieldwork_end=AS_OF - timedelta(days=15),
                results={"cand-a": 8.0},
            ),
            _make_poll(
                "w4-flag",
                pollster="Elabe",
                certified=False,
                fieldwork_end=AS_OF - timedelta(days=20),
                results={"cand-a": 8.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-a", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["qualifying_waves_90d"] == 2
        assert diag["excluded_uncertified_count"] == 2

    def test_alternative_hypothesis_only_candidate_non_qualified_by_default(self) -> None:
        """D05 regression: undeclared alt-only figures (e.g., Hollande) must not become active."""
        polls = [
            _make_poll(
                "ifop-alt",
                pollster="IFOP-Fiducial",
                fieldwork_end=AS_OF - timedelta(days=5),
                hypothesis_label="Hypothèse B — Candidature alternative",
                is_primary_hypothesis=False,
                results={"alt-figure": 8.0},
            ),
            _make_poll(
                "cluster-alt",
                pollster="Cluster17",
                fieldwork_end=AS_OF - timedelta(days=20),
                hypothesis_label="Hypothèse 3 — Candidature alternative",
                is_primary_hypothesis=False,
                results={"alt-figure": 6.5},
            ),
            _make_poll(
                "elabe-alt",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=35),
                hypothesis_label="Configuration 3 — Candidature alternative",
                is_primary_hypothesis=False,
                results={"alt-figure": 8.0},
            ),
        ]

        # Default D05 rule (require_primary_hypothesis=True): NON_QUALIFIED
        status_default, diag_default = evaluate_candidate_eligibility("alt-figure", polls, AS_OF)
        assert status_default is CandidateStatus.NON_QUALIFIED
        assert diag_default["eligible"] is False
        assert diag_default["meets_polling_threshold"] is False
        assert diag_default["require_primary_hypothesis"] is True
        assert diag_default["has_primary_qualification"] is False
        assert diag_default["qualifying_waves_90d"] == 3
        assert diag_default["qualifying_institutes_90d"] == 3
        assert diag_default["primary_wave_count_90d"] == 0
        assert diag_default["primary_qualifying_waves_90d"] == 0
        assert diag_default["primary_qualifying_institutes_90d"] == 0
        assert diag_default["primary_qualifying_poll_ids"] == []
        assert diag_default["reason"] == "no_primary_hypothesis_qualification"

        # Legacy sensitivity toggle (require_primary_hypothesis=False): ACTIVE
        status_legacy, diag_legacy = evaluate_candidate_eligibility(
            "alt-figure",
            polls,
            AS_OF,
            require_primary_hypothesis=False,
        )
        assert status_legacy is CandidateStatus.ACTIVE
        assert diag_legacy["eligible"] is True
        assert diag_legacy["meets_polling_threshold"] is True
        assert diag_legacy["require_primary_hypothesis"] is False
        assert diag_legacy["has_primary_qualification"] is False
        assert diag_legacy["reason"] == "meets_polling_threshold"

        # Lifecycle overrides still take precedence over require_primary_hypothesis=True
        status_prev, diag_prev = evaluate_candidate_eligibility(
            "alt-figure",
            polls,
            AS_OF,
            previous_qualified=True,
        )
        assert status_prev is CandidateStatus.BELOW_THRESHOLD
        assert diag_prev["reason"] == "below_threshold_previously_qualified"

        status_withdrawn, _ = evaluate_candidate_eligibility(
            "alt-figure",
            polls,
            AS_OF,
            withdrawn_ids={"alt-figure"},
        )
        assert status_withdrawn is CandidateStatus.WITHDRAWN

        status_parr, diag_parr = evaluate_candidate_eligibility(
            "alt-figure",
            polls,
            AS_OF,
            official_parrainages_ids={"alt-figure"},
        )
        assert status_parr is CandidateStatus.ACTIVE
        assert diag_parr["reason"] == "official_parrainages_qualified"

    def test_sub_threshold_primary_wave_does_not_satisfy_primary_qualification(self) -> None:
        """A primary wave below 2.0% does not qualify as a primary-hypothesis qualification."""
        polls = [
            _make_poll(
                "w1-prim-low",
                pollster="OpinionWay",
                fieldwork_end=AS_OF - timedelta(days=3),
                hypothesis_label="Hypothèse principale",
                is_primary_hypothesis=True,
                results={"cand-mixed": 1.5},
            ),
            _make_poll(
                "w2-alt",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=10),
                hypothesis_label="Hypothèse B",
                is_primary_hypothesis=False,
                results={"cand-mixed": 4.0},
            ),
            _make_poll(
                "w3-alt",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=20),
                hypothesis_label="Hypothèse B",
                is_primary_hypothesis=False,
                results={"cand-mixed": 3.5},
            ),
            _make_poll(
                "w4-alt",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=30),
                hypothesis_label="Hypothèse B",
                is_primary_hypothesis=False,
                results={"cand-mixed": 3.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-mixed", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["primary_wave_count_90d"] == 1
        assert diag["primary_qualifying_waves_90d"] == 0
        assert diag["has_primary_qualification"] is False
        assert diag["qualifying_waves_90d"] == 3
        assert diag["qualifying_institutes_90d"] == 3
        assert diag["reason"] == "no_primary_hypothesis_qualification"

    def test_one_primary_qualification_plus_two_alt_waves_qualifies(self) -> None:
        """Newly promoted declared contender with 1 primary >=2% + 2 alt >=2% across 2+ inst."""
        polls = [
            _make_poll(
                "w1-prim",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=3),
                hypothesis_label="Hypothèse principale",
                is_primary_hypothesis=True,
                results={"cand-new": 2.5},
            ),
            _make_poll(
                "w2-alt",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=15),
                hypothesis_label="Hypothèse alternative",
                is_primary_hypothesis=False,
                results={"cand-new": 3.0},
            ),
            _make_poll(
                "w3-alt",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=30),
                hypothesis_label="Hypothèse alternative",
                is_primary_hypothesis=False,
                results={"cand-new": 2.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-new", polls, AS_OF)
        assert status is CandidateStatus.ACTIVE
        assert diag["eligible"] is True
        assert diag["has_primary_qualification"] is True
        assert diag["primary_qualifying_waves_90d"] == 1
        assert diag["primary_qualifying_institutes"] == ["Elabe"]
        assert diag["primary_qualifying_poll_ids"] == ["w1-prim"]
        assert diag["qualifying_waves_90d"] == 3
        assert diag["qualifying_institutes_90d"] == 3
        assert diag["reason"] == "meets_polling_threshold"

    def test_stale_or_uncertified_primary_wave_does_not_unlock_alt_only_candidate(self) -> None:
        """Primary wave >90d old or from an uncertified institute cannot satisfy D05."""
        polls = [
            _make_poll(
                "old-prim",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=120),
                hypothesis_label="Hypothèse principale historique",
                is_primary_hypothesis=True,
                results={"cand-hist": 5.5},
            ),
            _make_poll(
                "uncert-prim",
                pollster="YouGov",
                fieldwork_end=AS_OF - timedelta(days=4),
                hypothesis_label="Hypothèse principale non certifiée",
                is_primary_hypothesis=True,
                results={"cand-hist": 7.0},
            ),
            _make_poll(
                "alt-1",
                pollster="IFOP",
                fieldwork_end=AS_OF - timedelta(days=10),
                hypothesis_label="Hypothèse alternative",
                is_primary_hypothesis=False,
                results={"cand-hist": 8.0},
            ),
            _make_poll(
                "alt-2",
                pollster="Cluster17",
                fieldwork_end=AS_OF - timedelta(days=25),
                hypothesis_label="Hypothèse alternative",
                is_primary_hypothesis=False,
                results={"cand-hist": 6.5},
            ),
            _make_poll(
                "alt-3",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=40),
                hypothesis_label="Hypothèse alternative",
                is_primary_hypothesis=False,
                results={"cand-hist": 8.0},
            ),
        ]
        status, diag = evaluate_candidate_eligibility("cand-hist", polls, AS_OF)
        assert status is CandidateStatus.NON_QUALIFIED
        assert diag["primary_qualifying_waves_90d"] == 0
        assert diag["has_primary_qualification"] is False
        assert diag["excluded_uncertified_count"] == 1
        assert diag["excluded_outside_window_count"] == 1
        assert diag["reason"] == "no_primary_hypothesis_qualification"


# ---------------------------------------------------------------------------
# 4. Multi-hypothesis separation, recency aggregation & batch helper
# ---------------------------------------------------------------------------


class TestPollingAggregation:
    def test_weighted_average_and_multi_hypothesis_separation(self) -> None:
        polls = [
            # Primary hypotheses: age 0 (w=1.0, 20%), age 21 (w=0.5, 14%), age 42 (w=0.25, 10%)
            _make_poll(
                "p-age0",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse A (principale)",
                is_primary_hypothesis=True,
                results={"cand-a": 20.0},
            ),
            _make_poll(
                "p-age21",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=21),
                hypothesis_label="Hypothèse A (principale)",
                is_primary_hypothesis=True,
                results={"cand-a": 14.0},
            ),
            _make_poll(
                "p-age42",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=42),
                hypothesis_label="Hypothèse A (principale)",
                is_primary_hypothesis=True,
                results={"cand-a": 10.0},
            ),
            # Alternative hypotheses (must NOT pull headline weighted_pct!)
            _make_poll(
                "alt-1",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse B sans rival de bloc",
                is_primary_hypothesis=False,
                results={"cand-a": 32.0},
            ),
            _make_poll(
                "alt-2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=21),
                hypothesis_label="Hypothèse C coalition élargie",
                is_primary_hypothesis=False,
                results={"cand-a": 26.5},
            ),
            # Out-of-window certified poll (120d old): kept in historical_waves, excluded from 90d!
            _make_poll(
                "old-120",
                pollster="Odoxa",
                fieldwork_end=AS_OF - timedelta(days=120),
                results={"cand-a": 50.0},
            ),
            # Future poll & uncertified poll: excluded from everything!
            _make_poll(
                "future-1",
                pollster="IFOP",
                fieldwork_end=AS_OF + timedelta(days=2),
                results={"cand-a": 99.0},
            ),
            _make_poll(
                "uncert-1",
                pollster="YouGov",
                fieldwork_end=AS_OF,
                results={"cand-a": 99.0},
            ),
        ]

        expected_weighted = (1.0 * 20.0 + 0.5 * 14.0 + 0.25 * 10.0) / (1.0 + 0.5 + 0.25)
        agg = aggregate_candidate_polling("cand-a", polls, AS_OF)

        assert agg.weighted_pct == pytest.approx(expected_weighted)
        assert agg.as_of_date == AS_OF
        assert agg.wave_count_90d == 3
        assert agg.institute_count_90d == 3
        assert agg.qualifying_waves_90d == 3
        assert agg.qualifying_institutes_90d == 3
        assert agg.alt_hypothesis_min_pct == pytest.approx(26.5)
        assert agg.alt_hypothesis_max_pct == pytest.approx(32.0)

        # Bilingual scenario notes with Imprimerie nationale typography
        assert agg.scenario_notes is not None
        assert f"26,5{NNBSP}%" in agg.scenario_notes.fr
        assert f"32,0{NNBSP}%" in agg.scenario_notes.fr
        assert "26.5%" in agg.scenario_notes.en
        assert "32.0%" in agg.scenario_notes.en
        assert "Hypothèse B sans rival de bloc" in agg.scenario_notes.fr
        assert is_valid_french_typography(agg.scenario_notes.fr) is True

        # Historical waves: chronological ascending, excludes future & uncertified, retains 120d
        assert [w.poll_id for w in agg.historical_waves] == [
            "old-120",
            "p-age42",
            "p-age21",
            "alt-2",
            "p-age0",
            "alt-1",
        ]
        assert agg.historical_waves[-1].fieldwork_end == AS_OF
        assert get_latest_fieldwork_date("cand-a", polls, as_of=AS_OF) == AS_OF

    def test_no_alternative_hypotheses_sets_alt_fields_none(self) -> None:
        polls = [
            _make_poll("p1", pollster="IFOP", fieldwork_end=AS_OF, results={"cand-a": 12.0}),
        ]
        agg = aggregate_candidate_polling("cand-a", polls, AS_OF)
        assert agg.weighted_pct == pytest.approx(12.0)
        assert agg.alt_hypothesis_min_pct is None
        assert agg.alt_hypothesis_max_pct is None
        assert agg.scenario_notes is None

    def test_single_value_and_many_alternative_labels_scenario_notes(self) -> None:
        polls = [
            _make_poll("p1", pollster="IFOP", fieldwork_end=AS_OF, results={"cand-a": 15.0}),
            _make_poll(
                "alt-1",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse B1",
                is_primary_hypothesis=False,
                results={"cand-a": 18.0},
            ),
            _make_poll(
                "alt-2",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=5),
                hypothesis_label="Hypothèse B2",
                is_primary_hypothesis=False,
                results={"cand-a": 18.0},
            ),
            _make_poll(
                "alt-3",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=10),
                hypothesis_label="Hypothèse B3",
                is_primary_hypothesis=False,
                results={"cand-a": 18.0},
            ),
            _make_poll(
                "alt-4",
                pollster="Odoxa",
                fieldwork_end=AS_OF - timedelta(days=15),
                hypothesis_label="Hypothèse B4",
                is_primary_hypothesis=False,
                results={"cand-a": 18.0},
            ),
        ]
        agg = aggregate_candidate_polling("cand-a", polls, AS_OF)
        assert agg.weighted_pct == pytest.approx(15.0)
        assert agg.alt_hypothesis_min_pct == pytest.approx(18.0)
        assert agg.alt_hypothesis_max_pct == pytest.approx(18.0)
        assert agg.scenario_notes is not None
        assert f"18,0{NNBSP}%" in agg.scenario_notes.fr
        assert "(+1 autre)" in agg.scenario_notes.fr
        assert "stands at 18.0%" in agg.scenario_notes.en
        assert "(+1 more)" in agg.scenario_notes.en
        assert is_valid_french_typography(agg.scenario_notes.fr) is True

    def test_empty_candidate_returns_zero_snapshot(self) -> None:
        agg = aggregate_candidate_polling("unknown-candidate", [], AS_OF)
        assert agg.weighted_pct == 0.0
        assert agg.wave_count_90d == 0
        assert agg.historical_waves == []
        assert get_latest_fieldwork_date("unknown-candidate", [], as_of=AS_OF) is None

    def test_alternative_only_candidate_fallback_and_disclosure(self) -> None:
        # E.g. substitute bloc candidate tested solely in alternative scenarios
        polls = [
            _make_poll(
                "ifop-alt-1",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse B (candidat suppléant)",
                is_primary_hypothesis=False,
                results={"jordan-bardella": 34.0},
            ),
            _make_poll(
                "ifop-alt-2",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse C (candidat suppléant, gauche unie)",
                is_primary_hypothesis=False,
                results={"jordan-bardella": 32.0},
            ),
            _make_poll(
                "ipsos-alt-1",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=21),
                hypothesis_label="Hypothèse B (candidat suppléant)",
                is_primary_hypothesis=False,
                results={"jordan-bardella": 30.0},
            ),
        ]
        # Wave 1 (age 0, w=1.0) mean = (34 + 32) / 2 = 33.0; Wave 2 (age 21, w=0.5) = 30.0
        expected = (1.0 * 33.0 + 0.5 * 30.0) / 1.5
        agg = aggregate_candidate_polling("jordan-bardella", polls, AS_OF)

        assert agg.weighted_pct == pytest.approx(expected)
        assert agg.wave_count_90d == 2
        assert agg.alt_hypothesis_min_pct == pytest.approx(30.0)
        assert agg.alt_hypothesis_max_pct == pytest.approx(34.0)
        assert agg.scenario_notes is not None
        assert "Aucune hypothèse principale" in agg.scenario_notes.fr
        assert "règle D05" in agg.scenario_notes.fr
        assert "No primary hypothesis" in agg.scenario_notes.en
        assert "D05" in agg.scenario_notes.en
        assert check_french_typography(agg.scenario_notes.fr) == []
        assert is_valid_french_typography(agg.scenario_notes.fr) is True

        # Legacy sensitivity mode omits the D05 primary-requirement caveat
        agg_legacy = aggregate_candidate_polling(
            "jordan-bardella",
            polls,
            AS_OF,
            require_primary_hypothesis=False,
        )
        assert agg_legacy.weighted_pct == pytest.approx(expected)
        assert agg_legacy.alt_hypothesis_min_pct == pytest.approx(30.0)
        assert agg_legacy.alt_hypothesis_max_pct == pytest.approx(34.0)
        assert agg_legacy.scenario_notes is not None
        assert "règle D05" not in agg_legacy.scenario_notes.fr
        assert "D05" not in agg_legacy.scenario_notes.en
        assert is_valid_french_typography(agg_legacy.scenario_notes.fr) is True

    def test_aggregate_all_candidates_alt_only_preservation_and_toggle(self) -> None:
        """aggregate_all_candidates marks alt-only figures non_qualified while preserving range."""
        polls = [
            _make_poll(
                "w1-prim",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                results={"cand-declared": 12.0},
            ),
            _make_poll(
                "w2-prim",
                pollster="Ipsos",
                fieldwork_end=AS_OF - timedelta(days=14),
                results={"cand-declared": 11.0},
            ),
            _make_poll(
                "w3-prim",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=28),
                results={"cand-declared": 10.0},
            ),
            _make_poll(
                "w1-alt",
                pollster="IFOP",
                fieldwork_end=AS_OF,
                hypothesis_label="Hypothèse alternative B",
                is_primary_hypothesis=False,
                results={"cand-alt-only": 8.0},
            ),
            _make_poll(
                "w2-alt",
                pollster="Cluster17",
                fieldwork_end=AS_OF - timedelta(days=14),
                hypothesis_label="Hypothèse alternative C",
                is_primary_hypothesis=False,
                results={"cand-alt-only": 6.5},
            ),
            _make_poll(
                "w3-alt",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=28),
                hypothesis_label="Hypothèse alternative D",
                is_primary_hypothesis=False,
                results={"cand-alt-only": 7.5},
            ),
        ]

        default_summary = aggregate_all_candidates(polls, AS_OF)
        assert default_summary["cand-declared"][0] is CandidateStatus.ACTIVE
        alt_status, alt_polling = default_summary["cand-alt-only"]
        assert alt_status is CandidateStatus.NON_QUALIFIED
        assert alt_polling.alt_hypothesis_min_pct == pytest.approx(6.5)
        assert alt_polling.alt_hypothesis_max_pct == pytest.approx(8.0)
        assert alt_polling.qualifying_waves_90d == 3
        assert alt_polling.qualifying_institutes_90d == 3
        assert alt_polling.scenario_notes is not None
        assert "règle D05" in alt_polling.scenario_notes.fr
        assert check_french_typography(alt_polling.scenario_notes.fr) == []

        legacy_summary = aggregate_all_candidates(
            polls,
            AS_OF,
            require_primary_hypothesis=False,
        )
        assert legacy_summary["cand-alt-only"][0] is CandidateStatus.ACTIVE
        assert legacy_summary["cand-alt-only"][1].alt_hypothesis_min_pct == pytest.approx(6.5)
        assert legacy_summary["cand-alt-only"][1].alt_hypothesis_max_pct == pytest.approx(8.0)

    def test_real_seed_roster_emits_12_active_matching_stances_and_hollande_non_qualified(
        self,
    ) -> None:
        """End-to-end D05 verification against real 2027 seed polls and candidate stances."""
        polls_seed_path = DATA_RAW_DIR / "polls_2027_seed.json"
        candidates_seed_path = DATA_RAW_DIR / "candidates_2027_seed.json"
        stances_seed_path = DATA_DIR / "seeds" / "candidate_stances_seed.json"

        polls = load_polls_seed(polls_seed_path, require_certified=True)
        candidates_seed = json.loads(candidates_seed_path.read_text(encoding="utf-8"))
        stances_seed = json.loads(stances_seed_path.read_text(encoding="utf-8"))

        seed_candidate_ids = [c["id"] for c in candidates_seed["candidates"]]
        expected_active_ids = set(stances_seed["metadata"]["active_candidate_ids"])
        assert len(expected_active_ids) == 12

        summary = aggregate_all_candidates(
            polls,
            date(2026, 12, 15),
            candidate_ids=seed_candidate_ids,
            withdrawn_ids={"tondelier", "ruffin", "bouamrane"},
        )

        active_ids = {cid for cid, (st, _) in summary.items() if st is CandidateStatus.ACTIVE}
        assert len(active_ids) == 12
        assert active_ids == expected_active_ids

        # Hollande: undeclared alt-hypothesis-only figure -> non_qualified with preserved bounds
        hollande_status, hollande_polling = summary["hollande"]
        assert hollande_status is CandidateStatus.NON_QUALIFIED
        assert hollande_polling.alt_hypothesis_min_pct == pytest.approx(6.5)
        assert hollande_polling.alt_hypothesis_max_pct == pytest.approx(8.0)
        assert hollande_polling.qualifying_waves_90d == 3
        assert hollande_polling.qualifying_institutes_90d == 3
        assert hollande_polling.scenario_notes is not None
        assert "règle D05" in hollande_polling.scenario_notes.fr
        assert "D05" in hollande_polling.scenario_notes.en
        assert f"6,5{NNBSP}%" in hollande_polling.scenario_notes.fr
        assert f"8,0{NNBSP}%" in hollande_polling.scenario_notes.fr

        # Every candidate's French scenario_notes must have 0 Imprimerie nationale lint issues
        for cid, (_, polling) in summary.items():
            if polling.scenario_notes is not None:
                assert check_french_typography(polling.scenario_notes.fr) == [], (
                    f"French typography issue in scenario_notes for {cid!r}"
                )

        # Withdrawn candidates stay withdrawn per D04 precedence
        for withdrawn_cid in ("tondelier", "ruffin", "bouamrane"):
            assert summary[withdrawn_cid][0] is CandidateStatus.WITHDRAWN

        # Legacy toggle flips Hollande back to ACTIVE (13 active total)
        legacy_summary = aggregate_all_candidates(
            polls,
            date(2026, 12, 15),
            candidate_ids=seed_candidate_ids,
            withdrawn_ids={"tondelier", "ruffin", "bouamrane"},
            require_primary_hypothesis=False,
        )
        assert legacy_summary["hollande"][0] is CandidateStatus.ACTIVE
        legacy_active = {
            cid for cid, (st, _) in legacy_summary.items() if st is CandidateStatus.ACTIVE
        }
        assert len(legacy_active) == 13
        assert legacy_active == expected_active_ids | {"hollande"}

    def test_aggregate_all_candidates_end_to_end(self) -> None:
        polls = [
            _make_poll(
                "w1",
                pollster="IFOP-Fiducial",
                fieldwork_end=AS_OF,
                results={"cand-active": 22.0, "cand-withdrawn": 12.0, "cand-low": 1.2},
            ),
            _make_poll(
                "w2",
                pollster="Ipsos-Sopra Steria",
                fieldwork_end=AS_OF - timedelta(days=21),
                results={"cand-active": 20.0, "cand-withdrawn": 11.0, "cand-low": 1.0},
            ),
            _make_poll(
                "w3",
                pollster="Elabe",
                fieldwork_end=AS_OF - timedelta(days=42),
                results={"cand-active": 18.0, "cand-withdrawn": 10.0},
            ),
            _make_poll(
                "w4-uncert",
                pollster="UnknownPollster",
                fieldwork_end=AS_OF,
                results={"ghost-candidate": 45.0},
            ),
        ]

        summary = aggregate_all_candidates(
            polls,
            AS_OF,
            previously_qualified_ids={"cand-low", "cand-faded"},
            withdrawn_ids={"cand-withdrawn"},
        )

        # Uncertified ghost candidate must not appear
        assert "ghost-candidate" not in summary
        assert list(summary.keys()) == sorted(summary.keys())

        assert summary["cand-active"][0] is CandidateStatus.ACTIVE
        assert summary["cand-active"][1].weighted_pct > 20.0
        assert summary["cand-withdrawn"][0] is CandidateStatus.WITHDRAWN
        assert summary["cand-low"][0] is CandidateStatus.BELOW_THRESHOLD
        assert summary["cand-faded"][0] is CandidateStatus.BELOW_THRESHOLD
        assert summary["cand-faded"][1].weighted_pct == 0.0


# ---------------------------------------------------------------------------
# 5. Loi 1977 metadata enforcement
# ---------------------------------------------------------------------------


class TestLoi1977Enforcement:
    def test_loi_1977_metadata_validator(self) -> None:
        valid = _make_poll("ok-1", pollster="BVA Xsight")
        assert check_loi_1977_metadata(valid) == []
        validate_loi_1977_metadata(valid)

        uncert = _make_poll("bad-1", pollster="YouGov", certified=True)
        issues = check_loi_1977_metadata(uncert)
        assert any("Uncertified pollster" in msg for msg in issues)
        with pytest.raises(PollValidationError, match="Uncertified pollster"):
            validate_loi_1977_metadata(uncert)

        unflagged = _make_poll("bad-2", pollster="IFOP", certified=False)
        with pytest.raises(PollValidationError, match="commission_des_sondages_certified=False"):
            validate_loi_1977_metadata(unflagged)

    def test_theoretical_margin_of_error_helper(self) -> None:
        # 1.96 * sqrt(0.25 / 1000) * 100 = 3.099 -> 3.1
        assert compute_theoretical_margin_of_error(1000) == pytest.approx(3.1)
        with pytest.raises(ValueError, match="sample_size"):
            compute_theoretical_margin_of_error(0)


# ---------------------------------------------------------------------------
# 6. load_polls_seed round-trip & error reporting
# ---------------------------------------------------------------------------


class TestLoadPollsSeed:
    def _raw_seed_poll(self, **overrides: Any) -> dict[str, Any]:
        base: dict[str, Any] = {
            "id": "ifop-2026-12-hyp-a",
            "pollster": "IFOP-Fiducial",
            "commissioner": "Le Figaro / Sud Radio",
            "fieldwork_start": "2026-12-08",
            "fieldwork_end": "2026-12-10",
            "published_date": "2026-12-12",
            "sample_size": "1 500",
            "sampling_method": "Méthode des quotas, panel CAWI",
            "margin_of_error_note": "±1,4 à ±3,1 points (IC 95 %)",
            "hypothesis_label": "Hypothèse A (Marine Le Pen + Édouard Philippe)",
            "is_primary_hypothesis": True,
            "source_url": "https://www.ifop.com/publication/presidentielle-2027-decembre-2026/",
            "notes": "Extra non-schema research note safely stripped",
            "results": [
                {
                    "candidate_id": "marine-le-pen",
                    "candidate_name": "Marine Le Pen",
                    "party": "RN",
                    "voting_intention_pct": "34,5 %",
                },
                {
                    "candidate_id": "Édouard_Philippe",
                    "candidate_name": "Édouard Philippe",
                    "party": "Horizons",
                    "voting_intention_pct": 21.0,
                },
            ],
        }
        base.update(overrides)
        return base

    def test_load_polls_seed_normalizes_raw_envelope_and_round_trips(self, tmp_path: Path) -> None:
        seed_file = tmp_path / "polls_2027_seed.json"
        payload = {
            "metadata": {"source": "Commission des sondages", "generated_at": "2026-12-15"},
            "polls": [
                self._raw_seed_poll(),
                self._raw_seed_poll(
                    id="toluna-2026-12-hyp-b",
                    pollster="Toluna Harris Interactive",
                    commissioner="Challenges",
                    fieldwork_start="2026-12-01",
                    fieldwork_end="2026-12-03",
                    published_date="2026-12-05",
                    sample_size=1200,
                    margin_of_error_note=(
                        "Entre 1,4 et 2,8 points pour un intervalle de confiance à 95 %"
                    ),
                    hypothesis_label="Hypothèse B (Jordan Bardella)",
                    is_primary_hypothesis=False,
                    results=[
                        {
                            "candidate_name": "Jordan Bardella",
                            "party": "RN",
                            "voting_intention_pct": 33.0,
                        }
                    ],
                ),
            ],
        }
        seed_file.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        loaded = load_polls_seed(seed_file)
        assert len(loaded) == 2

        first, second = loaded
        assert first.id == "ifop-2026-12-hyp-a"
        assert first.publication_date == date(2026, 12, 12)
        assert first.sample_size == 1500
        assert first.margin_of_error == pytest.approx(3.1)
        assert [r.candidate_id for r in first.results] == ["marine-le-pen", "edouard-philippe"]
        assert first.results[0].voting_intention_pct == pytest.approx(34.5)

        assert second.margin_of_error == pytest.approx(2.8)
        assert second.is_primary_hypothesis is False
        assert second.results[0].candidate_id == "jordan-bardella"

        # Strict round-trip via Pydantic JSON dump -> load_polls_seed
        round_trip_file = tmp_path / "polls_roundtrip.json"
        round_trip_file.write_text(
            json.dumps([p.model_dump(mode="json") for p in loaded], ensure_ascii=False),
            encoding="utf-8",
        )
        reloaded = load_polls_seed(round_trip_file)
        assert reloaded == loaded

    def test_load_polls_seed_rejects_uncertified_pollster_by_default(self, tmp_path: Path) -> None:
        seed_file = tmp_path / "uncertified.json"
        seed_file.write_text(
            json.dumps([self._raw_seed_poll(id="bad-yougov", pollster="YouGov")]),
            encoding="utf-8",
        )
        with pytest.raises(PollSeedError, match="Uncertified pollster") as exc_info:
            load_polls_seed(seed_file)
        assert len(exc_info.value.errors) == 1

        # Optional permissive mode loads Poll with commission_des_sondages_certified=False
        loaded = load_polls_seed(seed_file, require_certified=False)
        assert len(loaded) == 1
        assert loaded[0].commission_des_sondages_certified is False
        assert is_certified_poll(loaded[0]) is False

    def test_load_polls_seed_enforces_loi_1977_metadata_and_reports_errors(
        self, tmp_path: Path
    ) -> None:
        bad_polls = [
            self._raw_seed_poll(id="missing-commissioner", commissioner=""),
            self._raw_seed_poll(id="missing-sampling", sampling_method="   "),
            self._raw_seed_poll(id="missing-sample-size", sample_size=None),
            self._raw_seed_poll(
                id="unparseable-moe",
                margin_of_error_note="Conforme à la loi du 19 juillet 1977 pour 1 500 personnes",
            ),
            self._raw_seed_poll(
                id="inverted-dates",
                fieldwork_start="2026-12-12",
                fieldwork_end="2026-12-10",
            ),
            self._raw_seed_poll(
                id="early-pub-date",
                fieldwork_start="2026-12-08",
                fieldwork_end="2026-12-10",
                published_date="2026-12-09",
            ),
            self._raw_seed_poll(
                id="implausible-sum",
                results=[
                    {
                        "candidate_id": "cand-a",
                        "candidate_name": "Cand A",
                        "voting_intention_pct": 60.0,
                    },
                    {
                        "candidate_id": "cand-b",
                        "candidate_name": "Cand B",
                        "voting_intention_pct": 50.0,
                    },
                ],
            ),
            self._raw_seed_poll(id="dup-id"),
            self._raw_seed_poll(id="dup-id"),
        ]
        seed_file = tmp_path / "bad_loi1977.json"
        seed_file.write_text(json.dumps(bad_polls, ensure_ascii=False), encoding="utf-8")

        with pytest.raises(PollSeedError) as exc_info:
            load_polls_seed(seed_file)

        err_text = str(exc_info.value)
        assert "missing-commissioner" in err_text
        assert "missing-sampling" in err_text
        assert "missing-sample-size" in err_text
        assert "unparseable-moe" in err_text
        assert "inverted-dates" in err_text
        assert "early-pub-date" in err_text
        assert "implausible-sum" in err_text
        assert "duplicate poll id 'dup-id'" in err_text
        assert len(exc_info.value.errors) == 8

    def test_load_polls_seed_missing_file_and_bad_json(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            load_polls_seed(tmp_path / "does_not_exist.json")

        broken = tmp_path / "broken.json"
        broken.write_text("{not valid json", encoding="utf-8")
        with pytest.raises(PollSeedError, match="Invalid JSON"):
            load_polls_seed(broken)
