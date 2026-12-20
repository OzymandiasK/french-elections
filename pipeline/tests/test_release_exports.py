"""Tests for the candidate records of the v0.3.2 bundle (deviation 35)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from french_elections import release_exports as rx
from french_elections.config import DATA_DIR
from french_elections.schemas import Claim

EXPORTS = DATA_DIR / "exports"


def _load(path: Any) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _rebuild() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    base = _load(EXPORTS / "v0.2.0" / "candidates.json")["records"]
    claims = [
        Claim.model_validate(c) for c in _load(DATA_DIR / "processed" / "claims.json")["records"]
    ]
    out = rx.rebuild_candidates(
        base,
        _load(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        _load(DATA_DIR / "seeds" / "candidate_stances_seed.json"),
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


def test_latest_audit_mirrors_the_v032_bundle() -> None:
    latest = (EXPORTS / "latest" / "audit_report.json").read_bytes()
    assert latest == (EXPORTS / "v0.3.2" / "audit_report.json").read_bytes()


def test_signed_bias_uses_numeric_pairs_only() -> None:
    def claim(g: float | None, c: float | None) -> dict[str, Any]:
        return {"evaluation": {"cross_model_scores": {"gemini_score": g, "claude_score": c}}}

    rows = [claim(60, 50), claim(40, 50), claim(None, 30), {"evaluation": None}]
    assert rx.signed_bias([*rows, claim(70, 50)]) == (10 - 10 + 20) / 3


def test_committed_audit_notes_come_from_the_report() -> None:
    report = _load(EXPORTS / "v0.3.2" / "audit_report.json")
    claims = _load(DATA_DIR / "processed" / "claims.json")["records"]
    assert rx.audit_notes(report, rx.signed_bias(claims)) == report["notes"]
