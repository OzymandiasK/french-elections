"""Tests for P9 of the retrieval protocol v1 (``stance_release``)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from french_elections import stance_release as sr
from french_elections.retrieval import core
from french_elections.typography import check_french_typography

SEEDS = Path(__file__).resolve().parents[2] / "data" / "seeds"


def _load(name: str) -> dict[str, Any]:
    return json.loads((SEEDS / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def old_seed() -> dict[str, Any]:
    return _load("candidate_stances_seed.json")


@pytest.fixture(scope="module")
def quiz_seed() -> dict[str, Any]:
    return _load("quiz_items_seed.json")


def _cell(cand: str, item: str, value: float | None, reason: str, null: str | None) -> dict:
    quote = None
    if value is not None:
        quote = {
            "text": "Nous ferons le choix des économies : pas d'impôt nouveau.",
            "url": f"https://example.org/{cand}/{item}",
            "archive_url": None,
            "date": "2026-10-01",
            "level": "S1",
            "doc_id": "d-1",
        }
    return {
        "cell": f"{cand}|{item}",
        "candidate_id": cand,
        "item_id": item,
        "value": value,
        "value_reason": reason,
        "null_type": null,
        "flags": [],
        "clause_codes": {},
        "quote": quote,
        "quotes_other_side": [],
        "history": [],
        "not_verified": [],
        "n": {},
    }


def _evidence(old_seed: dict[str, Any]) -> dict[str, Any]:
    """Every cell gets -0.5, except q-core-01, which is null_searched."""
    cells = []
    for item, rows in old_seed["stances_by_quiz_item"].items():
        for r in rows:
            if item == "q-core-01":
                cells.append(_cell(r["candidate_id"], item, None, "no_clause", "null_searched"))
            else:
                cells.append(_cell(r["candidate_id"], item, -0.5, "oppose_part", None))
    return {"cells": cells, "run_id": "run", "t0": "2026-12-19T00:00:00+01:00", "seed": "s"}


def test_old_seed_statistics_are_reproduced(old_seed, quiz_seed) -> None:
    """The preview, the CHES summary and the variances of v0.3.0 come back exactly."""
    stances = old_seed["stances_by_quiz_item"]
    items = sr.quiz_items(quiz_seed, stances)
    for cand, preview in old_seed["computed_coordinates_preview"].items():
        ches = old_seed["ches_reference_coords"][cand]
        assert sr.coordinates_preview(cand, items, stances, ches) == preview
    meta = old_seed["metadata"]
    preview = old_seed["computed_coordinates_preview"]
    summary = sr.ches_summary(preview, old_seed["ches_reference_coords"])
    assert summary == meta["ches_all_40_summary"]
    assert sr.item_variances(stances) == meta["item_stance_variances"]


def test_values_come_from_the_evidence_unchanged(old_seed, quiz_seed) -> None:
    seed = sr.build_seed(copy.deepcopy(old_seed), _evidence(old_seed), quiz_seed, "2026-12-19")
    for item, rows in seed["stances_by_quiz_item"].items():
        for r in rows:
            assert r["stance"] == (None if item == "q-core-01" else -0.5)
    meta = seed["metadata"]
    assert meta["null_stance_count"] == 12
    assert meta["non_null_stance_count"] == 468
    assert "D49" in meta["decision_refs"]
    assert seed["as_of_date"] == "2026-12-19"


def test_entry_keeps_the_schema_fields_and_claim_links() -> None:
    cell = _cell("lepen", "q-deep-01", 1.0, "support_all", None)
    old = {"linked_claim_ids": ["c-1"], "candidate_id": "lepen"}
    entry = sr.stance_entry(cell, old)
    assert set(entry) == {
        "candidate_id",
        "stance",
        "rationale",
        "source_urls",
        "verbatim_quote_fr",
        "linked_claim_ids",
    }
    assert entry["linked_claim_ids"] == ["c-1"]
    assert entry["source_urls"] == ["https://example.org/lepen/q-deep-01"]


def test_quote_only_changes_spaces() -> None:
    cell = _cell("lepen", "q-deep-01", 1.0, "support_all", None)
    quote = sr.quote_text(cell)
    assert quote is not None
    assert not check_french_typography(quote)
    assert quote.split() == cell["quote"]["text"].replace(":", " :").split()


@pytest.mark.parametrize("key", sorted(sr.REASON_FR))
def test_each_rationale_passes_gate_g8(key: str) -> None:
    null = key if key.startswith("null_") else None
    value = None if null else 0.5
    cell = _cell("lepen", "q-deep-01", value, "no_clause" if null else key, null)
    text = sr.rationale(cell)
    assert not check_french_typography(text["fr"])
    assert text["en"].startswith("Retrieval protocol v1")
    assert set(sr.REASON_EN) == set(sr.REASON_FR)


def test_evidence_marks_open_owner_review(old_seed) -> None:
    ev = sr.build_evidence(_evidence(old_seed), "abc", ["lepen|q-deep-01"])
    flagged = [c["cell"] for c in ev["cells"] if c["owner_review_open"]]
    assert flagged == ["lepen|q-deep-01"]
    assert ev["evidence_sha256"] == "abc"
    assert len(ev["cells"]) == 480


def _sup_cell(cell: str, value: float | None, flags: list[str] | None = None) -> dict[str, Any]:
    cand, item = cell.split("|")
    return {
        "cell": cell,
        "candidate_id": cand,
        "item_id": item,
        "value": value,
        "value_reason": "support_all" if value is not None else None,
        "null_type": None if value is not None else "null_access",
        "flags": flags or [],
        "history": [],
        "not_verified": [],
        "n": {"documents": 3, "passages": 1, "screened": 1, "statements": 1},
    }


def test_supplement_replaces_only_null_cells() -> None:
    ev = {"cells": [_sup_cell("a|q-1", None), _sup_cell("a|q-2", None), _sup_cell("a|q-3", 1.0)]}
    sup = [_sup_cell("a|q-1", 0.5, ["supplement"]), _sup_cell("a|q-2", None, ["supplement"])]
    out = {c["cell"]: c for c in sr.merge_supplement(ev, sup)["cells"]}
    assert out["a|q-1"]["value"] == 0.5
    assert out["a|q-1"]["replaces_null_type"] == "null_access"
    assert out["a|q-1"]["n"]["documents"] == 3
    assert out["a|q-1"]["n"]["supplement_statements"] == 1
    assert out["a|q-2"]["null_type"] == "null_access"
    assert out["a|q-3"]["value"] == 1.0
    with pytest.raises(ValueError, match="already has a value"):
        sr.merge_supplement(ev, [_sup_cell("a|q-3", -1.0, ["supplement"])])


def test_supplement_rationale_names_the_search() -> None:
    cell = _sup_cell("a|q-1", 0.5, ["supplement"])
    cell["quote"] = {"date": "2023-04-02", "level": "S1"}
    text = sr.rationale(cell)
    assert "recherche complémentaire" in text["fr"]
    assert "depuis 2022" in text["fr"]
    assert "supplement search" in text["en"]
    assert not check_french_typography(text["fr"])


def test_dates_in_french_and_english_form() -> None:
    assert sr.date_fr("2026-12-01") == "1er décembre 2026"
    assert sr.date_fr("2024-07-08") == "8 juillet 2024"
    assert sr.date_en("2026-12-01") == "1 December 2026"


def test_rationale_marks_an_estimated_date() -> None:
    cell = _sup_cell("a|q-1", 0.5, ["date_estimated"])
    cell["quote"] = {"date": "2026-12-19", "level": "S2"}
    text = sr.rationale(cell)
    assert "date estimée" in text["fr"]
    assert "19 décembre 2026" in text["fr"]
    assert "estimated date" in text["en"]
    assert not check_french_typography(text["fr"])


def test_merge_needs_the_supplement_flag() -> None:
    ev = {"cells": [_sup_cell("a|q-1", None)]}
    with pytest.raises(ValueError, match="no flag"):
        sr.merge_supplement(ev, [_sup_cell("a|q-1", 0.5)])


def _gate(cell: str, url: str, g5: bool, g6: bool) -> dict[str, Any]:
    return {
        "cell": cell,
        "url": url,
        "g5_pass": g5,
        "g5_detail": url if g5 else "HTTP 404",
        "g6_pass": g6,
        "g6_detail": f"http://web.archive.org/web/2026/{url}" if g6 else "no archive copy",
        "checked_on": "2026-12-20",
    }


def test_supplement_gates_write_archive_or_reason() -> None:
    quote = {"url": "https://a.fr/p", "archive_url": None, "text": "t"}
    main = {**_sup_cell("a|q-1", 1.0), "quote": dict(quote)}
    sup1 = {**_sup_cell("a|q-2", 0.5, ["supplement"]), "quote": dict(quote)}
    sup2 = {**_sup_cell("a|q-3", 0.5, ["supplement"]), "quote": dict(quote)}
    ev = {"cells": [main, sup1, sup2]}
    gates = [
        _gate("a|q-2", "https://a.fr/p", True, True),
        _gate("a|q-3", "https://a.fr/p", True, False),
    ]
    out = {c["cell"]: c for c in sr.apply_supplement_gates(ev, gates)["cells"]}
    assert out["a|q-1"] is main
    assert out["a|q-2"]["quote"]["archive_url"].startswith("http://web.archive.org/")
    assert out["a|q-3"]["quote"]["archive_url"] is None
    assert out["a|q-3"]["quote"]["archive_reason"] == "no archive copy"
    assert sup2["quote"]["archive_url"] is None and "archive_reason" not in sup2["quote"]


def test_supplement_gates_refuse_g5_failure_and_missing_rows() -> None:
    quote = {"url": "https://a.fr/p", "archive_url": None, "text": "t"}
    ev = {"cells": [{**_sup_cell("a|q-2", 0.5, ["supplement"]), "quote": quote}]}
    with pytest.raises(ValueError, match="fails gate G5"):
        sr.apply_supplement_gates(ev, [_gate("a|q-2", "https://a.fr/p", False, True)])
    with pytest.raises(ValueError, match="no G5/G6 row"):
        sr.apply_supplement_gates(ev, [])
    with pytest.raises(ValueError, match="not the quote URL"):
        sr.apply_supplement_gates(ev, [_gate("a|q-2", "https://b.fr/p", True, True)])


def test_supplement_gates_refuse_a_video_quote_without_g11() -> None:
    url = "https://www.youtube.com/watch?v=abc"
    quote = {"url": url, "archive_url": None, "text": "t"}
    ev = {"cells": [{**_sup_cell("a|q-2", 0.5, ["supplement"]), "quote": quote}]}
    with pytest.raises(ValueError, match="without gate G11"):
        sr.apply_supplement_gates(ev, [_gate("a|q-2", url, True, True)])
    ev["cells"][0]["quote"] = {**quote, "g11": "verified"}
    out = sr.apply_supplement_gates(ev, [_gate("a|q-2", url, True, True)])
    assert out["cells"][0]["quote"]["archive_url"]


def test_supplement_gates_keep_an_existing_archive() -> None:
    quote = {"url": "https://a.fr/p", "archive_url": "https://web.archive.org/web/1/x", "text": "t"}
    ev = {"cells": [{**_sup_cell("a|q-2", 0.5, ["supplement"]), "quote": quote}]}
    out = sr.apply_supplement_gates(ev, [_gate("a|q-2", "https://a.fr/p", True, False)])
    kept = out["cells"][0]["quote"]
    assert kept["archive_url"] == "https://web.archive.org/web/1/x"
    assert "archive_reason" not in kept


def test_source_check_removes_a_value_or_replaces_a_quote_only() -> None:
    one = {**_sup_cell("a|q-1", 1.0), "quote": {"text": "x"}, "quotes_other_side": []}
    two = {**_sup_cell("a|q-2", 0.5), "quote": {"text": "x"}, "quotes_other_side": []}
    ev = {"cells": [one, two, _sup_cell("a|q-3", -1.0)]}
    rows = [
        {"cell": "a|q-1", "action": "null", "old_value": 1.0},
        {
            "cell": "a|q-2",
            "action": "quote",
            "old_value": 0.5,
            "quote": {"text": "y"},
            "quotes_other_side": [],
        },
    ]
    out = {c["cell"]: c for c in sr.apply_source_check(ev, rows)["cells"]}
    assert out["a|q-1"]["value"] is None and out["a|q-1"]["quote"] is None
    assert not check_french_typography(sr.rationale(out["a|q-1"])["fr"])
    assert "source check" in sr.rationale(out["a|q-1"])["en"]
    assert out["a|q-2"]["value"] == 0.5 and out["a|q-2"]["quote"] == {"text": "y"}
    assert out["a|q-3"] is ev["cells"][2]


def test_source_check_refuses_another_value_or_an_unknown_cell() -> None:
    ev = {"cells": [_sup_cell("a|q-1", 1.0)]}
    with pytest.raises(ValueError, match="not the checked one"):
        sr.apply_source_check(ev, [{"cell": "a|q-1", "action": "null", "old_value": 0.5}])
    with pytest.raises(ValueError, match="unknown cells"):
        sr.apply_source_check(ev, [{"cell": "a|q-9", "action": "null", "old_value": 1.0}])


def test_coverage_v034_rationale_names_the_post_hoc_rule() -> None:
    cell = _sup_cell("a|q-1", 0.5, ["supplement", "coverage_v034", "post_hoc_46"])
    cell["quote"] = {"date": "2026-11-13", "level": "S2"}
    text = sr.rationale(cell)
    assert "20 décembre 2026" in text["fr"]
    assert "après le contrôle d’accord" in text["fr"]
    assert "rule set after the agreement check" in text["en"]
    assert not check_french_typography(text["fr"])


def test_caption_round_rationale_names_the_captions() -> None:
    cell = _sup_cell("a|q-1", 0.5, ["supplement", "coverage_v034_captions"])
    cell["quote"] = {"date": "2026-11-13", "level": "S1"}
    text = sr.rationale(cell)
    assert "21 décembre 2026 dans les sous-titres de vidéos" in text["fr"]
    assert "erreurs de transcription possibles" in text["fr"]
    assert "in video captions" in text["en"]
    assert "agreement check" not in text["en"]
    assert not check_french_typography(text["fr"])


def test_second_round_cannot_write_a_cell_of_the_first_round() -> None:
    ev = {"cells": [_sup_cell("a|q-1", None), _sup_cell("a|q-2", None)]}
    first = sr.merge_supplement(ev, [_sup_cell("a|q-1", 0.5, ["supplement"])])
    second = sr.merge_supplement(first, [_sup_cell("a|q-2", -1.0, ["supplement", "coverage_v034"])])
    out = {c["cell"]: c["value"] for c in second["cells"]}
    assert out == {"a|q-1": 0.5, "a|q-2": -1.0}
    with pytest.raises(ValueError, match="already has a value"):
        sr.merge_supplement(second, [_sup_cell("a|q-1", 1.0, ["supplement", "coverage_v034"])])


def test_build_evidence_lists_the_later_supplement_hashes() -> None:
    ev = {"run_id": "r", "t0": "t", "seed": "s", "cells": []}
    one = sr.build_evidence(ev, "abc", [], "h1")
    assert "supplement_sha256_more" not in one
    two = sr.build_evidence(ev, "abc", [], "h1", more=["h2"])
    assert two["supplement_sha256"] == "h1"
    assert two["supplement_sha256_more"] == ["h2"]


CONDITION_CLAUSES = {
    "q-1": [
        {"id": "A", "kind": "independent", "core": True},
        {"id": "B", "kind": "independent", "core": False},
        {"id": "M", "kind": "means_of_A"},
        {"id": "X", "kind": "concession"},
    ]
}


def _condition_cell(value: float, reason: str, **final: str) -> dict[str, Any]:
    cell = _sup_cell("a|q-1", value)
    codes = {k: {"a": None, "b": None, "final": final.get(k)} for k in "ABMX"}
    quote = {"text": "x", "url": "https://a.fr/1", "date": "2026-12-19", "level": "S2"}
    return {
        **cell,
        "item_id": "q-1",
        "value_reason": reason,
        "clause_codes": codes,
        "quote": quote,
        "quotes_other_side": [],
    }


@pytest.mark.parametrize("codes", [{"X": "oppose"}, {"X": "oppose_partial"}, {"M": "balance"}])
def test_refused_condition_sets_support_in_part_to_zero(codes: dict[str, str]) -> None:
    cell = _condition_cell(0.5, "support_part", A="support_partial", **codes)
    other = {"text": "y", "url": "https://a.fr/2"}
    rows = [{"cell": "a|q-1", "quotes_other_side": [other]}]
    out = sr.apply_refused_condition({"cells": [cell]}, CONDITION_CLAUSES, rows)["cells"][0]
    assert out["value"] == 0.0 and out["value_reason"] == sr.REFUSED_REASON
    assert out["quote"] == cell["quote"] and out["quotes_other_side"] == [other]
    assert "refused_condition" in out["flags"]
    entry = sr.stance_entry(out, None)
    assert entry["stance"] == 0.0
    assert entry["source_urls"] == ["https://a.fr/1", "https://a.fr/2"]
    assert "refusent le moyen" in entry["rationale"]["fr"]
    assert "refuse the means" in entry["rationale"]["en"]
    assert not check_french_typography(entry["rationale"]["fr"])


@pytest.mark.parametrize(
    ("value", "reason", "codes"),
    [
        (0.5, "support_part", {"A": "support_partial"}),
        (0.5, "support_part", {"A": "support_partial", "X": "support"}),
        # Another independent demand is not a condition (glucksmann q-deep-25).
        (0.5, "support_part", {"A": "support_partial", "B": "oppose"}),
        # Rule v1 already lowered this value for the refused condition.
        (0.5, "support_without_means_or_concession", {"A": "support", "X": "oppose"}),
        (-0.5, "oppose_part", {"A": "oppose_partial", "X": "oppose"}),
    ],
)
def test_refused_condition_leaves_other_cells(
    value: float, reason: str, codes: dict[str, str]
) -> None:
    ev = {"cells": [_condition_cell(value, reason, **codes)]}
    assert sr.apply_refused_condition(ev, CONDITION_CLAUSES, [])["cells"][0] is ev["cells"][0]
    # A row cannot select a cell.
    with pytest.raises(ValueError, match="does not change"):
        sr.apply_refused_condition(
            ev, CONDITION_CLAUSES, [{"cell": "a|q-1", "quotes_other_side": []}]
        )


def test_refused_condition_needs_a_row_for_each_cell() -> None:
    cell = _condition_cell(0.5, "support_part", A="support_partial", X="oppose")
    with pytest.raises(ValueError, match="no refused-condition row"):
        sr.apply_refused_condition({"cells": [cell]}, CONDITION_CLAUSES, [])


def test_seeds_hold_the_rule_of_the_refused_condition() -> None:
    before = {
        (r["candidate_id"], item): r["stance"]
        for item, rows in json.loads(
            (Path(__file__).parent / "fixtures" / "stances_v034.json").read_text(encoding="utf-8")
        )["stances_by_quiz_item"].items()
        for r in rows
    }
    cells = _load("stance_evidence.json")["cells"]
    clauses = {i["id"]: i["clauses"] for i in core.load_json(core.CODEBOOK_PATH)["items"]}
    changed = {}
    for c in cells:
        codes = {k: v["final"] for k, v in c["clause_codes"].items()}
        if c["value"] == 0.5 and c["value_reason"] == "support_part":
            assert not sr.refused_conditions(clauses[c["item_id"]], codes), c["cell"]
        if c["value"] != before[(c["candidate_id"], c["item_id"])]:
            changed[c["cell"]] = (before[(c["candidate_id"], c["item_id"])], c["value"])
    assert changed == {
        "attal|q-deep-15": (0.5, 0.0),
        "glucksmann|q-core-03": (0.5, 0.0),
        "lepen|q-deep-06": (0.5, 0.0),
        "philippe|q-core-09": (0.5, 0.0),
        "villepin|q-deep-06": (0.5, 0.0),
    }


def test_quote_dates_mark_each_quote_and_correct_the_cell_flag() -> None:
    cell = _condition_cell(0.0, "mixed_equal")
    other = {"text": "y", "url": "https://a.fr/2", "date": "2026-10-01"}
    cell |= {"quotes_other_side": [other], "flags": ["changed", "date_estimated"]}
    ev = {"cells": [cell, _sup_cell("a|q-2", None)]}
    row = {"cell": "a|q-1", "quote": False, "quotes_other_side": [True]}
    out = sr.apply_quote_dates(ev, [row])["cells"]
    assert out[0]["quote"]["date_estimated"] is False
    assert out[0]["quotes_other_side"][0]["date_estimated"] is True
    assert out[0]["flags"] == ["changed"] and out[0]["value"] == 0.0
    assert "Citation datée du 19 décembre 2026" in sr.rationale(out[0])["fr"]
    assert out[1] is ev["cells"][1]
    with pytest.raises(ValueError, match="does not fit"):
        sr.apply_quote_dates(ev, [{**row, "quotes_other_side": []}])
    with pytest.raises(ValueError, match="does not fit"):
        sr.apply_quote_dates(ev, [])


def test_seeds_say_for_each_quote_if_the_date_is_estimated() -> None:
    for c in _load("stance_evidence.json")["cells"]:
        if c["quote"] is None:
            continue
        assert c["quote"]["date_estimated"] == ("date_estimated" in c["flags"]), c["cell"]
        assert all(isinstance(q["date_estimated"], bool) for q in c["quotes_other_side"])
