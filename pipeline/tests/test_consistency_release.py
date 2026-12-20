"""Tests for the v0.3.1 parliamentary consistency rebuild (retrieval v1, deviation 32)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from french_elections import consistency_release as cr

QUIZ = {
    "quiz_items": [
        {"id": "q-core-01", "tier": "core_15", "domain": "economy_tax",
         "statement": {"fr": "Taxer la fortune.", "en": "Tax wealth."}},
        {"id": "q-core-02", "tier": "core_15", "domain": "economy_tax",
         "statement": {"fr": "Baisser l’impôt des sociétés.", "en": "Cut corporate tax."}},
        {"id": "q-deep-01", "tier": "deepen", "domain": "economy_tax",
         "statement": {"fr": "Autre.", "en": "Other."}},
    ]
}  # fmt: skip


def _vote(vid: str, position: str, polarity: float, cid: str = "x") -> dict[str, Any]:
    return {
        "vote_id": vid,
        "chamber": "assemblee_nationale",
        "legislature_or_term": "17",
        "vote_date": "2025-10-31",
        "bill_title": "Amendement de Mme Le Pen",
        "domain": "economy_tax",
        "position": position,
        "bill_polarity": polarity,
        "source_url": f"https://www.assemblee-nationale.fr/{vid}",
        "archive_url": None,
        "group_or_party": "G",
        "candidate_id": cid,
        "member_name": "M",
        "summary": "Voter Pour instaure un impôt sur la fortune.",
        "topic_tags": ["t"],
    }


def _consistency(votes: list[dict[str, Any]]) -> dict[str, Any]:
    check = {
        "candidate_id": "x",
        "domain": "economy_tax",
        "status": "aligned",
        "stated_stance_summary": "old",
        "matched_vote_count": len(votes),
        "aligned_vote_count": len(votes),
        "contradicted_vote_count": 0,
        "abstain_or_absent_count": 0,
        "alignment_ratio": 1.0,
        "supporting_votes": votes,
        "discrepancy_votes": [],
        "abstain_or_absent_votes": [],
        "neutral_context_votes": [],
        "discrepancy_citations": [],
        "summary_fr": "s",
        "summary_en": "s",
    }
    cand = {"candidate_id": "x", "chambers_audited": ["assemblee_nationale"],
            "total_votes_ingested": 1, "checks": [check]}  # fmt: skip
    return {"schema_version": "0.2.0", "generated_at": "g", "as_of_date": "d",
            "candidates": [cand]}  # fmt: skip


def _seed(values: dict[str, float | None]) -> dict[str, Any]:
    return {"stances_by_quiz_item": {k: [{"candidate_id": "x", "stance": v}]
                                     for k, v in values.items()}}  # fmt: skip


def _code(vid: str, item: str, pol: int) -> dict[str, Any]:
    return {"vote_id": vid, "item_id": item, "polarity_for": pol, "reason": ""}


def test_tasks_offer_core_items_only_and_mask_names() -> None:
    tasks = cr.vote_tasks(_consistency([_vote("v1", "for", 1.0)]), QUIZ)
    assert [i["item_id"] for i in tasks[0]["items"]] == ["q-core-01", "q-core-02"]
    assert "candidate_id" not in tasks[0] and "bill_polarity" not in tasks[0]
    assert "Le Pen" not in tasks[0]["bill_title"] and "[masqué]" in tasks[0]["bill_title"]


def test_check_codes_refuses_bad_and_missing_codes(tmp_path: Path) -> None:
    tasks = cr.vote_tasks(_consistency([_vote("v1", "for", 1.0)]), QUIZ)
    path = tmp_path / "output.jsonl"
    path.write_text(json.dumps(_code("v1", "q-deep-01", 1)) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="bad code"):
        cr.check_codes(path, tasks)
    path.write_text(json.dumps(_code("v1", "none", 1)) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="polarity 0"):
        cr.check_codes(path, tasks)
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="without a code"):
        cr.check_codes(path, tasks)
    path.write_text(json.dumps(_code("v1", "q-core-01", 1)) + "\n", encoding="utf-8")
    assert cr.check_codes(path, tasks)[0]["item_id"] == "q-core-01"


def test_resolve_uses_majority_of_three() -> None:
    a = [_code("v1", "q-core-01", 1), _code("v2", "q-core-01", 1), _code("v3", "q-core-01", 1)]
    b = [_code("v1", "q-core-01", 1), _code("v2", "q-core-02", -1), _code("v3", "none", 0)]
    c = [_code("v2", "q-core-02", -1), _code("v3", "q-core-02", 1)]
    out = {r["vote_id"]: r for r in cr.resolve(a, b, c)}
    assert out["v1"]["decided_by"] == "a and b agree"
    assert (out["v2"]["item_id"], out["v2"]["decided_by"]) == ("q-core-02", "majority with c")
    assert (out["v3"]["item_id"], out["v3"]["decided_by"]) == ("none", "no majority")
    with pytest.raises(ValueError, match="no third code"):
        cr.resolve(a, b)


def test_rebuild_flips_polarity_with_the_new_stance() -> None:
    old = _consistency([_vote("v1", "for", 1.0)])
    codes = [_code("v1", "q-core-01", 1)]
    new = cr.rebuild(old, codes, _seed({"q-core-01": -0.5}), QUIZ, "t", "2026-12-20")
    check = new["candidates"][0]["checks"][0]
    assert check["status"] == "contradicted"
    assert check["discrepancy_votes"][0]["bill_polarity"] == -1.0
    assert list(check) == list(old["candidates"][0]["checks"][0])
    assert "plutôt pas d’accord" in check["stated_stance_summary"]
    assert new["as_of_date"] == "2026-12-20"


def test_rebuild_puts_null_stance_votes_in_neutral_context() -> None:
    old = _consistency([_vote("v1", "for", 1.0), _vote("v2", "against", -1.0)])
    codes = [_code("v1", "q-core-01", 1), _code("v2", "q-core-02", 1)]
    new = cr.rebuild(old, codes, _seed({"q-core-01": 1.0, "q-core-02": None}), QUIZ, "t", "d")
    check = new["candidates"][0]["checks"][0]
    assert check["status"] == "aligned"
    assert [v["vote_id"] for v in check["neutral_context_votes"]] == ["v2"]
    assert check["neutral_context_votes"][0]["bill_polarity"] == -1.0
    assert check["matched_vote_count"] == 2
    assert "position non sourcée" in check["stated_stance_summary"]


def test_rebuild_with_no_scored_vote_is_nuanced() -> None:
    old = _consistency([_vote("v1", "for", 1.0)])
    new = cr.rebuild(old, [_code("v1", "none", 0)], _seed({"q-core-01": 1.0}), QUIZ, "t", "d")
    check = new["candidates"][0]["checks"][0]
    assert check["status"] == "nuanced"
    assert check["alignment_ratio"] is None
    assert [v["vote_id"] for v in check["neutral_context_votes"]] == ["v1"]


def test_validity_compares_with_the_old_curation() -> None:
    old = _consistency([_vote("v1", "for", 1.0), _vote("v2", "for", -1.0)])
    codes = [_code("v1", "q-core-01", 1), _code("v2", "q-core-01", 1)]
    out = cr.validity(old, codes, {("x", "q-core-01"): 0.5})
    assert out == {"compared": 2, "agree": 1, "rate": 0.5}


def test_no_scored_vote_never_says_neutral_stance() -> None:
    old = _consistency([_vote("v1", "for", 1.0), _vote("v2", "abstain", 1.0)])
    codes = [_code("v1", "none", 0), _code("v2", "none", 0)]
    new = cr.rebuild(old, codes, _seed({"q-core-01": 0.5}), QUIZ, "t", "d")
    check = new["candidates"][0]["checks"][0]
    assert check["status"] == "nuanced"
    assert check["abstain_or_absent_votes"] == []
    assert [v["vote_id"] for v in check["neutral_context_votes"]] == ["v1", "v2"]
    assert "neutre" not in check["summary_fr"] and "Neutral" not in check["summary_en"]
    assert "Aucun scrutin comparable" in check["summary_fr"]
    assert "2 scrutin(s) en contexte" in check["summary_fr"]


def test_summary_total_counts_context_votes() -> None:
    old = _consistency([_vote("v1", "for", 1.0), _vote("v2", "for", 1.0)])
    codes = [_code("v1", "q-core-01", 1), _code("v2", "none", 0)]
    new = cr.rebuild(old, codes, _seed({"q-core-01": -0.5}), QUIZ, "t", "d")
    check = new["candidates"][0]["checks"][0]
    assert check["status"] == "contradicted"
    assert check["matched_vote_count"] == 2
    assert "sur 2 scrutin(s) analysé(s)" in check["summary_fr"]
    assert "1 scrutin(s) en contexte" in check["summary_fr"]
    assert "across 2 matched ballot(s)" in check["summary_en"]
