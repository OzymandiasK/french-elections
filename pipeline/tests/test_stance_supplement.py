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


SAMPLE = ["a|q-01"]
LEADERS = {"a": [{"role": "party_president", "start": "2025-01-01", "end": None}]}


def _check(rows, read, hosts=None, capture=None):  # type: ignore[no-untyped-def]
    return sup.verify(rows, read, hosts or {}, LEADERS, capture or (lambda url: None), SAMPLE)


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
    kept, rejected = _check([_found()], _reader("2023-05-01"))
    assert not rejected
    assert kept[0]["date_basis"] == "page"
    assert kept[0]["level"] is None
    assert "candidat a dit" in kept[0]["before"]


def test_verify_rejects_invented_or_old_or_unreadable() -> None:
    rows = [
        _found(quote="Nous augmenterons les impôts."),
        _found(cell="b|q-09"),
        _found(url="https://gone.example/x"),
        _found(kind="journalist"),
    ]
    kept, rejected = _check(rows, _reader("2023-05-01"))
    assert not kept
    reasons = [r["reason"] for r in rejected]
    assert reasons[0].startswith("G1")
    assert reasons[1] == "cell not in the sample"
    assert reasons[2].startswith("page")
    assert reasons[3] == "kind or quote"


def test_date_rule_2_7_never_uses_the_searcher_date() -> None:
    row = _found(date="2019-01-01")
    kept, _ = _check([row], _reader(None), capture=lambda url: "2024-03-02")
    assert (kept[0]["date"], kept[0]["date_basis"]) == ("2024-03-02", "wayback")
    kept, _ = _check([row], _reader(None), capture=lambda url: "2015-06-01")
    assert (kept[0]["date"], kept[0]["date_basis"]) == (sup.START, "period_start")
    kept, _ = _check([row], _reader(None))
    assert (kept[0]["date"], kept[0]["date_basis"]) == (sup.END, "t0")
    _, rejected = _check([row], _reader("2021-12-31"))
    assert rejected[0]["reason"].startswith("date")


def test_campaign_host_gives_s2_and_party_host_follows_the_leader_rule() -> None:
    hosts = {"a": {"a2027.fr": "campaign", "party-a.fr": "party"}}
    kept, _ = _check([_found(url="https://www.a2027.fr/p")], _reader("2026-11-02"), hosts)
    assert kept[0]["level"] == "S2"
    kept, _ = _check([_found(url="https://party-a.fr/p")], _reader("2025-06-01"), hosts)
    assert kept[0]["level"] == "S3"
    kept, rejected = _check([_found(url="https://party-a.fr/p")], _reader("2024-06-01"), hosts)
    assert not kept
    assert rejected[0]["reason"].startswith("G4")


def test_at_most_three_statements_for_a_cell() -> None:
    quotes = [
        "Hier, le candidat a dit",
        "Nous baisserons les impôts.",
        "Puis il est parti.",
        "Hier",
    ]
    kept, rejected = _check([_found(quote=q) for q in quotes], _reader("2023-05-01"))
    assert len(kept) == 3
    assert rejected[0]["reason"] == "double or more than 3"


def test_speaker_proof_must_be_a_copy() -> None:
    kept, _ = _check([_found(), _found(quote="Puis il est parti.")], _reader("2023-05-01"))
    answers = [
        {"task_id": kept[0]["statement_id"], "level": "S1", "proof": "le candidat a dit"},
        {"task_id": kept[1]["statement_id"], "level": "S1", "proof": "words not on the page"},
    ]
    levels = [s["level"] for s in sup.apply_speakers(kept, answers)]
    assert levels == ["S1", "none"]
