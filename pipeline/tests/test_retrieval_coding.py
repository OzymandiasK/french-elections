"""Tests of packets, coder checks, rule 6.3 and adjudication (protocol section 6)."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from french_elections.retrieval import core
from french_elections.retrieval.coding import (
    adjudication_cases,
    build_adjudication,
    build_coder_batches,
    build_packets,
    check_adjudication,
    check_coding,
    clause_results,
    combine,
    final_codes,
    packet_index,
    packet_statements,
)
from french_elections.retrieval.selection import mask_key

SEED = "fe-retrieval-v1-2026-12-20"
T0 = datetime(2026, 12, 20, tzinfo=core.PARIS)
ITEMS = {i["id"]: i for i in core.load_json(core.CODEBOOK_PATH)["items"]}


def e(n, date, code, level="S1"):
    return {"n": n, "date": date, "code": code, "level": level}


def test_newest_statement_sets_the_direction():
    result = combine([e(1, "2026-11-01", "oppose"), e(2, "2025-01-01", "support")])
    assert result["code"] == "oppose"
    assert result["flags"] == ["changed"]
    assert result["history"] == [{"n": 2, "code": "support", "date": "2025-01-01"}]


def test_null_statements_do_not_count():
    result = combine([e(1, "2026-11-01", None), e(2, "2026-01-01", "support_partial")])
    assert result == {"code": "support_partial", "flags": [], "history": [], "newest": 2}
    assert combine([e(1, "2026-11-01", None)])["code"] is None


def test_strongest_code_in_12_months_and_weaker_later():
    entries = [e(1, "2026-11-01", "support_partial"), e(2, "2026-02-01", "support")]
    assert combine(entries) == {
        "code": "support",
        "flags": ["weaker_later"],
        "history": [],
        "newest": 1,
    }
    too_old = [e(1, "2026-11-01", "support_partial"), e(2, "2025-10-31", "support")]
    assert combine(too_old)["code"] == "support_partial"


def test_contradiction_in_30_days_gives_balance():
    result = combine([e(1, "2026-11-01", "support"), e(2, "2026-10-02", "oppose_partial")])
    assert result["code"] == "balance"
    assert result["flags"] == ["changed", "contradiction"]
    later = combine([e(1, "2026-11-01", "support"), e(2, "2026-10-01", "oppose_partial")])
    assert later["flags"] == ["changed"]


def test_equal_dates_use_the_level_then_the_packet_order():
    same_day = [e(1, "2026-11-01", "oppose", "S2"), e(2, "2026-11-01", "support", "S1")]
    assert combine(same_day)["newest"] == 2
    same_level = [e(1, "2026-11-01", "oppose", "S2"), e(2, "2026-11-01", "support", "S2")]
    assert combine(same_level)["newest"] == 1


def statement(pid, date, flags=(), level="S1", cell="attal|q-core-02"):
    return {
        "statement_id": f"{pid}|q-core-02",
        "passage_id": pid,
        "cell": cell,
        "date": date,
        "flags": list(flags),
        "level": level,
        "extract": f"texte {pid}",
    }


def selection_of(statements):
    return [{"statement_id": s["statement_id"], "selected": True} for s in statements]


def test_packet_order_index_and_masked_packet():
    statements = [
        statement("p1", "2026-01-01"),
        statement("p2", "2026-11-01", ["conditional"]),
        statement("p3", "2026-11-01", ["date_estimated"]),
    ]
    cells = packet_statements(statements, selection_of(statements), SEED)
    group = cells["attal|q-core-02"]
    ties = sorted(["p2", "p3"], key=lambda p: core.order_key(SEED, p))
    assert [s["passage_id"] for s in group] == [*ties, "p1"]
    index = packet_index(cells, SEED)
    assert [(r["n"], r["statement_id"][:2]) for r in index] == [
        (1, ties[0]),
        (2, ties[1]),
        (3, "p1"),
    ]
    assert index[0]["mask_key"] == mask_key(SEED, "attal|q-core-02")
    packets = build_packets(cells, ITEMS, SEED, T0, lambda text, cand: text.upper())
    packet = packets["attal|q-core-02"]
    assert [c["id"] for c in packet["clauses"]] == ["A", "B", "X"]
    flags = {s["text"]: s["flags"] for s in packet["statements"]}
    assert flags["TEXTE P2"] == ["conditional"] and flags["TEXTE P3"] == []
    assert packet["statements"][-1]["age_days"] == (T0.date() - datetime(2026, 1, 1).date()).days
    assert "attal" not in json.dumps(packet)


def test_coder_batches_use_two_seeded_orders(tmp_path):
    packets = {
        f"c{i}|q-core-01": {"mask_key": mask_key(SEED, f"c{i}"), "statements": [{}] * 50}
        for i in range(6)
    }
    a = build_coder_batches(packets, SEED, "A", tmp_path)
    b = build_coder_batches(packets, SEED, "B", tmp_path)
    assert len(a) == 2 and len(b) == 2
    first_a = [p["mask_key"] for p in core.load_json(a[0] / "packets.json")]
    assert first_a == core.seeded_order(SEED + "A", [p["mask_key"] for p in packets.values()])[:3]
    assert first_a != [p["mask_key"] for p in core.load_json(b[0] / "packets.json")]
    assert "Silence is always `null`" in (a[0] / "INSTRUCTION.md").read_text()


PACKET = {
    "mask_key": "m-000000000001",
    "clauses": [{"id": "A"}, {"id": "B"}],
    "statements": [{"n": 1}, {"n": 2}],
}


def rows(code="support", reason="Il le demande."):
    return [
        {"mask_key": "m-000000000001", "n": n, "clause_id": k, "code": code, "reason": reason}
        for n in (1, 2)
        for k in ("A", "B")
    ]


def test_check_coding_accepts_and_locks(tmp_path):
    good = rows()
    good[0]["code"] = "null"
    good[0]["reason"] = ""
    check_coding(tmp_path, "coding_a.jsonl", good, {"x": PACKET}, "claude-test")
    core.check_lock(tmp_path, "coding_a.jsonl")
    lines = list(core.read_jsonl(tmp_path / "coding_a.jsonl"))
    assert lines[0]["code"] is None and lines[0]["coder"] == "claude-test"


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r.pop(),
        lambda r: r.append(dict(r[0])),
        lambda r: r[0].update(code="yes"),
        lambda r: r[0].update(reason=" ".join(["mot"] * 21)),
        lambda r: r[0].update(reason=""),
        lambda r: r[0].update(n=3),
        lambda r: r[0].update(clause_id="Z"),
        lambda r: r[0].pop("reason"),
    ],
)
def test_check_coding_refuses_bad_output(tmp_path, change):
    bad = rows()
    change(bad)
    with pytest.raises(ValueError):
        check_coding(tmp_path, "coding_a.jsonl", bad, {"x": PACKET}, "claude-test")
    assert not (tmp_path / "coding_a.jsonl").exists()


def test_conditional_statement_is_capped_and_recorded():
    packet = {"mask_key": "m-1", "clauses": [{"id": "A"}]}
    group = [statement("p1", "2026-11-01", ["conditional"])]
    result = clause_results(packet, group, {("m-1", 1, "A"): "oppose"})
    assert result["A"]["code"] == "oppose_partial"
    assert result["A"]["flags"] == ["conditional_capped"]


def test_adjudication_input_merge_and_final_codes(tmp_path):
    packet = {
        "mask_key": "m-1",
        "clauses": [{"id": "A"}, {"id": "B"}, {"id": "X"}],
        "statements": [{"n": 1, "text": "t", "age_days": 3, "flags": []}],
    }
    packets = {"attal|q-core-02": packet}

    def res(code, flags=()):
        return {"code": code, "flags": list(flags), "history": [], "newest": 1}

    a = {"attal|q-core-02": {"A": res("support"), "B": res("oppose"), "X": res(None)}}
    b = {
        "attal|q-core-02": {
            "A": res("support"),
            "B": res("balance"),
            "X": res("balance", ["changed", "contradiction"]),
        }
    }
    cases = adjudication_cases(packets, a, b)
    assert [(c["clause_id"], c["task"]) for c in cases] == [
        ("B", "difference"),
        ("X", "difference"),
    ]
    coding = {
        coder: [
            {"mask_key": "m-1", "n": 1, "clause_id": k, "code": c, "reason": f"{coder} {k}"}
            for k, c in zip("ABX", codes, strict=True)
        ]
        for coder, codes in (
            ("A", ["support", "oppose", None]),
            ("B", ["support", "balance", "oppose"]),
        )
    }
    folder = build_adjudication(cases, packets, {"A": a, "B": b}, coding, SEED, tmp_path / "adj")
    text = (folder / "cases.json").read_text()
    assert "claude" not in text and '"A"' not in text.replace('"id": "A"', "")
    case = core.load_json(folder / "cases.json")[0]
    assert sorted(o["statements"][0]["reason"] for o in case["opinions"]) == ["A B", "B B"]
    decisions = [
        {
            "mask_key": "m-1",
            "clause_id": "B",
            "decision": "oppose_partial",
            "reason": "Rejet partiel.",
        },
        {"mask_key": "m-1", "clause_id": "X", "decision": "null", "reason": ""},
    ]
    with pytest.raises(ValueError):
        check_adjudication(tmp_path, decisions[:1], cases, "third-model")
    check_adjudication(tmp_path, decisions, cases, "third-model")
    merged = list(core.read_jsonl(tmp_path / "adjudication.jsonl"))
    assert (merged[0]["code_a"], merged[0]["code_b"], merged[0]["decision"]) == (
        "oppose",
        "balance",
        "oppose_partial",
    )
    by_key = {(r["mask_key"], r["clause_id"]): r["decision"] for r in merged}
    final = final_codes(packet, a["attal|q-core-02"], b["attal|q-core-02"], by_key)
    assert final == {"A": "support", "B": "oppose_partial", "X": None}
    with pytest.raises(ValueError):
        final_codes(packet, a["attal|q-core-02"], b["attal|q-core-02"], {})
