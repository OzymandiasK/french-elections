"""Tests for the candidate records of the v0.3.2 bundle (deviation 35)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from french_elections import release_exports as rx
from french_elections.config import DATA_DIR
from french_elections.schemas import Claim

EXPORTS = DATA_DIR / "exports"
# The stances of the v0.3.2 and v0.3.3 bundles (same seed), and of the v0.3.4 bundle.
# The live seed is newer (v0.3.6).
STANCES_V033 = Path(__file__).parent / "fixtures" / "stances_v033.json"
STANCES_V034 = Path(__file__).parent / "fixtures" / "stances_v034.json"


def _load(path: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _v032_rows() -> list[dict[str, Any]]:
    """Return the frozen v0.3.2 claims (bundle) in the corpus order of v0.3.2.

    The live `data/processed/claims.json` is v0.3.3. The bootstrap needs the old order.
    """
    rows = _load(EXPORTS / "v0.3.2" / "claims.json")["records"]
    order = _load(Path(__file__).parent / "fixtures" / "claims_v032_order.json")["ids"]
    rank = {cid: i for i, cid in enumerate(order)}
    return sorted(rows, key=lambda r: rank[r["id"]])


def _rebuild() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    base = _load(EXPORTS / "v0.2.0" / "candidates.json")["records"]
    claims = [Claim.model_validate(c) for c in _v032_rows()]
    out = rx.rebuild_candidates(
        base,
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(STANCES_V033),
        claims,
        datetime(2026, 12, 20, tzinfo=UTC),
    )
    return base, out


def test_only_coordinates_veracity_and_time_change() -> None:
    base, out = _rebuild()
    assert [r["id"] for r in out] == [r["id"] for r in base]
    for old, new in zip(base, out, strict=True):
        changed = {k for k in old if old[k] != new[k]}
        assert changed <= {"coordinates", "veracity_summary", "updated_at"}
        assert new["polling"] == old["polling"]
        assert new["updated_at"] == "2026-12-20T00:00:00Z"


def test_committed_v032_bundle_matches_the_builder() -> None:
    _, out = _rebuild()
    bundle = _load(EXPORTS / "v0.3.2" / "candidates.json")["records"]
    by_id = {r["id"]: r for r in bundle}
    for new in out:
        committed = by_id[new["id"]]
        assert committed["coordinates"] == new["coordinates"]
        assert committed["veracity_summary"] == new["veracity_summary"]


def test_ches_reference_is_none_without_ches() -> None:
    seed = {
        "ches_reference_coords": {
            "a": {"ches_available": False},
            "b": {"ches_available": True, "normalized_x": 0.5, "normalized_y": -0.25},
        }
    }
    assert rx.ches_reference(seed, "a") is None
    assert rx.ches_reference(seed, "missing") is None
    assert rx.ches_reference(seed, "b") == (0.5, -0.25)


def test_latest_audit_mirrors_the_v036_bundle() -> None:
    latest = (EXPORTS / "latest" / "audit_report.json").read_bytes()
    assert latest == (EXPORTS / "v0.3.6" / "audit_report.json").read_bytes()


def test_committed_v033_candidates_come_from_the_live_claims() -> None:
    claims = [
        Claim.model_validate(c) for c in _load(DATA_DIR / "processed" / "claims.json")["records"]
    ]
    out = rx.rebuild_candidates(
        _load(EXPORTS / "v0.3.2" / "candidates.json")["records"],
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(STANCES_V033),
        claims,
        datetime(2026, 12, 20, 18, tzinfo=UTC),
        "0.3.3",
    )
    by_id = {r["id"]: r for r in _load(EXPORTS / "v0.3.3" / "candidates.json")["records"]}
    for new in out:
        assert by_id[new["id"]]["veracity_summary"] == new["veracity_summary"]
        assert by_id[new["id"]]["coordinates"] == new["coordinates"]
    assert by_id["glucksmann"]["veracity_summary"]["ci_low"] is not None


def test_committed_v034_candidates_come_from_the_v034_stances() -> None:
    """v0.3.4 changes only the stances (deviations 45 to 50).

    29 cells got a value. Then the source check removed 15 values.
    """
    claims = [
        Claim.model_validate(c) for c in _load(DATA_DIR / "processed" / "claims.json")["records"]
    ]
    out = rx.rebuild_candidates(
        _load(EXPORTS / "v0.3.3" / "candidates.json")["records"],
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(STANCES_V034),
        claims,
        datetime(2026, 12, 21, tzinfo=UTC),
        "0.3.4",
    )
    old = {r["id"]: r for r in _load(EXPORTS / "v0.3.3" / "candidates.json")["records"]}
    by_id = {r["id"]: r for r in _load(EXPORTS / "v0.3.4" / "candidates.json")["records"]}
    for new in out:
        assert by_id[new["id"]] == new
        assert new["veracity_summary"] == old[new["id"]]["veracity_summary"]
    moved = {cid for cid in by_id if by_id[cid]["coordinates"] != old[cid]["coordinates"]}
    assert moved == {
        "attal",
        "glucksmann",
        "lepen",
        "philippe",
        "retailleau",
        "riner",
        "roussel",
        "villepin",
        "zemmour",
    }


def test_committed_v036_candidates_come_from_the_live_seed() -> None:
    """v0.3.6 sets five values with a refused condition to 0 (deviation 52)."""
    claims = [
        Claim.model_validate(c) for c in _load(DATA_DIR / "processed" / "claims.json")["records"]
    ]
    out = rx.rebuild_candidates(
        _load(EXPORTS / "v0.3.4" / "candidates.json")["records"],
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(DATA_DIR / "seeds" / "candidate_stances_seed.json"),
        claims,
        datetime(2026, 12, 28, tzinfo=UTC),
        "0.3.6",
    )
    old = {r["id"]: r for r in _load(EXPORTS / "v0.3.4" / "candidates.json")["records"]}
    by_id = {r["id"]: r for r in _load(EXPORTS / "v0.3.6" / "candidates.json")["records"]}
    for new in out:
        assert by_id[new["id"]] == new
        assert new["veracity_summary"] == old[new["id"]]["veracity_summary"]
    moved = {cid for cid in by_id if by_id[cid]["coordinates"] != old[cid]["coordinates"]}
    assert moved == {"attal", "glucksmann", "lepen", "philippe", "villepin"}


def test_committed_v033_audit_notes_come_from_the_report() -> None:
    v3 = DATA_DIR / "blind" / "calibration_v3"
    if not (v3 / "combined_neutral_observed.json").exists():
        pytest.skip("Git-ignored v0.3.3 calibration inputs are not in this checkout")
    report = _load(EXPORTS / "v0.3.3" / "audit_report.json")
    detail = rx.calibration_detail(
        _load(DATA_DIR / "calibration" / "benchmark_claims.json")["claims"],
        _load(v3 / "combined_neutral_observed.json")["observed_results"],
        _load(v3 / "combined_framing_pairs.json")["paired_scores"],
    )
    claims = _load(DATA_DIR / "processed" / "claims.json")["records"]
    assert rx.audit_notes(report, rx.signed_bias(claims), detail, "v3") == report["notes"]


def test_signed_bias_uses_numeric_pairs_only() -> None:
    def claim(g: float | None, c: float | None) -> dict[str, Any]:
        return {"evaluation": {"cross_model_scores": {"gemini_score": g, "claude_score": c}}}

    rows = [claim(60, 50), claim(40, 50), claim(None, 30), {"evaluation": None}]
    assert rx.signed_bias([*rows, claim(70, 50)]) == (10 - 10 + 20) / 3


def test_committed_audit_notes_come_from_the_report() -> None:
    report = _load(EXPORTS / "v0.3.2" / "audit_report.json")
    claims = _v032_rows()
    assert rx.audit_notes(report, rx.signed_bias(claims)) == report["notes"]


def test_audit_notes_follow_the_report_numbers() -> None:
    """Release fix 10: calibration, framing and partial-program text come from the report."""
    report = _load(EXPORTS / "v0.3.2" / "audit_report.json")
    report["calibration_benchmark"] = {**report["calibration_benchmark"], "benchmark_size": 30}
    report["calibration_benchmark"]["mean_absolute_error"] = 1.5
    report["counterfactual_framing"] = {**report["counterfactual_framing"], "sample_size": 31}
    report["coverage_symmetry"] = {
        **report["coverage_symmetry"],
        "gaps": [
            "partial_program:riner:5/8_domains:undocumented=health,immigration,security_justice",
            "partial_program:other:3/8_domains:undocumented=a,b,c,d,e",
        ],
    }
    notes = rx.audit_notes(report, 0.5)
    assert "strict Contract A, n=30;" in notes["en"] and "MAE=1.50 pts" in notes["en"]
    assert "(n=31, mean directional bias" in notes["en"]
    expected_en = "2 partial-program candidates (riner, 5/8 documented domains; other, 3/8"
    assert expected_en in notes["en"]
    assert "MAE = 1,50 pt," in notes["fr"] and "30 items" in notes["fr"]
    assert "2 programmes partiels (riner, 5/8 domaines\u202f; other, 3/8 domaines)" in notes["fr"]


def test_audit_notes_without_partial_program() -> None:
    report = _load(EXPORTS / "v0.3.2" / "audit_report.json")
    report["coverage_symmetry"] = {**report["coverage_symmetry"], "gaps": ["missing:x:health"]}
    notes = rx.audit_notes(report, 0.5)
    assert "partial-program" not in notes["en"]
    assert "failed, index=0.801, 1 blocking gaps" in notes["en"]
    assert "non validée" in notes["fr"]


def test_partial_programs_parses_the_gap_notes() -> None:
    gaps = ["partial_program:riner:4/8_domains:undocumented=health", "missing:x:health"]
    assert rx.partial_programs(gaps) == [("riner", "4/8")]


def test_interval_only_from_schema_0_3_3() -> None:
    assert not rx.carries_interval("0.3.2")
    assert rx.carries_interval("0.3.3")
    assert rx.carries_interval("0.10.0")
    # The v0.3.2 records have no interval fields (the replay above stays exact).
    _, out = _rebuild()
    assert all("ci_low" not in r["veracity_summary"] for r in out)


def test_candidate_intervals_match_the_review() -> None:
    claims = [Claim.model_validate(c) for c in _v032_rows()]
    intervals = rx.candidate_intervals(claims)
    assert intervals["glucksmann"] == (48.91, 70.25)
    assert intervals["zemmour"] == (14.15, 40.48)


def _schema_has_interval() -> bool:
    from french_elections.schemas import CandidateVeracitySummary

    return {"ci_low", "ci_high"} <= set(CandidateVeracitySummary.model_fields)


def test_schema_0_3_3_needs_the_interval_fields() -> None:
    base = _load(EXPORTS / "v0.2.0" / "candidates.json")["records"]
    claims = [Claim.model_validate(c) for c in _v032_rows()]
    args = (
        base,
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(STANCES_V033),
        claims,
        datetime(2026, 12, 20, tzinfo=UTC),
        "0.3.3",
    )
    if not _schema_has_interval():
        with pytest.raises(ValueError, match="ci_low"):
            rx.rebuild_candidates(*args)
        return
    out = {r["id"]: r for r in rx.rebuild_candidates(*args)}
    assert out["glucksmann"]["veracity_summary"]["ci_low"] == 48.91
    assert out["glucksmann"]["veracity_summary"]["ci_high"] == 70.25
    assert out["glucksmann"]["veracity_summary"]["scored_claim_count"] == 13


def test_calibration_detail_counts_subsets() -> None:
    items = [
        {"id": "a", "expected_support_min": 60, "expected_support_max": 80},
        {"id": "b", "expected_support_min": 10, "expected_support_max": 20},
        {"id": "c", "expected_support_min": None, "expected_support_max": None},
    ]
    observed = {
        "a": {"empirical_support_score": 85.0},
        "b": {"empirical_support_score": 15.0},
        "c": {"empirical_support_score": None},
    }
    pairs = [
        {"id": "a", "score_left": 70.0, "score_right": 60.0},
        {"id": "b", "score_left": None, "score_right": None},
        {"id": "c", "score_left": 20.0, "score_right": None},
    ]
    d = rx.calibration_detail(items, observed, pairs)
    assert (d["numeric_subset_n"], d["numeric_subset_mae"], d["numeric_subset_max_drift"]) == (
        2,
        2.5,
        5.0,
    )
    # Asymmetric abstention counts +100 in the directional bias: (10 + 0 + 100) / 3.
    assert d["framing_directional_bias"] == 36.67
    assert d["framing_symmetric_n"] == 2
    assert d["framing_symmetric_mean_delta"] == 5.0
    assert d["framing_symmetric_max_delta"] == 10.0


def test_calibration_detail_replays_the_v020_constants() -> None:
    v2 = DATA_DIR / "blind" / "calibration_v2"
    if not (v2 / "combined_neutral_observed.json").exists():
        pytest.skip("Git-ignored v0.2.0 calibration inputs are not in this checkout")
    d = rx.calibration_detail(
        _load(DATA_DIR / "calibration" / "benchmark_claims.json")["claims"],
        _load(v2 / "combined_neutral_observed.json")["observed_results"],
        _load(v2 / "combined_framing_pairs.json")["paired_scores"],
    )
    assert d == {**rx.CALIBRATION_V2_DETAIL, "framing_symmetric_alpha": 0.994}
