"""Tests for the supplement search of v0.3.1 (``stance_supplement``, deviation 22)."""

from __future__ import annotations

from typing import Any

from french_elections import stance_supplement as sup


def _evidence(nulls: dict[str, int]) -> dict[str, Any]:
    cells = []
    for cand, count in nulls.items():
        for i in range(40):
            cells.append(
                {
                    "cell": f"{cand}|q-{i:02d}",
                    "candidate_id": cand,
                    "value": None if i < count else 0.5,
                }
            )
    return {"cells": cells}


def test_sample_is_equal_for_each_candidate_and_seeded() -> None:
    ev = _evidence({"a": 30, "b": 4, "c": 0})
    first = sup.sample_cells(ev, "seed")
    assert first == sup.sample_cells(ev, "seed")
    by_cand = {c: sum(x.startswith(c + "|") for x in first) for c in "abc"}
    assert by_cand == {"a": 10, "b": 4, "c": 0}
    assert first != sup.sample_cells(ev, "other seed")
    assert all(x.split("|")[1] < "q-30" for x in first if x.startswith("a|"))


def _found(**kw: Any) -> dict[str, Any]:
    row = {
        "cell": "a|q-01",
        "url": "https://news.example/a",
        "quote": "Nous baisserons les impôts.",
        "date": "2023-05-01",
        "kind": "own_words",
    }
    row.update(kw)
    return row


PAGE = "Hier, le candidat a dit : Nous baisserons les impôts. Puis il est parti."


def _reader(day: str | None = None):
    def read(url: str) -> tuple[str, str | None]:
        if "gone" in url:
            raise OSError("HTTP 404")
        return PAGE, day

    return read


def test_verify_keeps_an_exact_quote_in_the_period() -> None:
    kept, rejected = sup.verify([_found()], _reader(), {})
    assert not rejected
    assert kept[0]["date_basis"] == "searcher"
    assert kept[0]["level"] is None
    assert "candidat a dit" in kept[0]["before"]


def test_verify_rejects_invented_or_old_or_unreadable() -> None:
    rows = [
        _found(quote="Nous augmenterons les impôts."),
        _found(date="2021-12-31", quote="Puis il est parti."),
        _found(url="https://gone.example/x"),
        _found(kind="journalist"),
    ]
    kept, rejected = sup.verify(rows, _reader(), {})
    assert not kept
    reasons = [r["reason"] for r in rejected]
    assert reasons[0].startswith("G1")
    assert reasons[1].startswith("date")
    assert reasons[2].startswith("page")
    assert reasons[3] == "kind or quote"


def test_page_date_wins_and_campaign_host_gives_s2() -> None:
    hosts = {"a": {"a2027.fr": "campaign"}}
    kept, _ = sup.verify(
        [_found(url="https://www.a2027.fr/p", date="2019-01-01")], _reader("2026-11-02"), hosts
    )
    assert kept[0]["date"] == "2026-11-02"
    assert kept[0]["date_basis"] == "page"
    assert kept[0]["level"] == "S2"


def test_at_most_three_statements_for_a_cell() -> None:
    quotes = [
        "Hier, le candidat a dit",
        "Nous baisserons les impôts.",
        "Puis il est parti.",
        "Hier",
    ]
    kept, rejected = sup.verify([_found(quote=q) for q in quotes], _reader(), {})
    assert len(kept) == 3
    assert rejected[0]["reason"] == "double or more than 3"


def test_speaker_proof_must_be_a_copy() -> None:
    kept, _ = sup.verify([_found(), _found(quote="Puis il est parti.")], _reader(), {})
    answers = [
        {"task_id": kept[0]["statement_id"], "level": "S1", "proof": "le candidat a dit"},
        {"task_id": kept[1]["statement_id"], "level": "S1", "proof": "words not on the page"},
    ]
    levels = [s["level"] for s in sup.apply_speakers(kept, answers)]
    assert levels == ["S1", "none"]
