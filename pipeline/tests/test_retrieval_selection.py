"""Tests of the statement loader and of the selection (protocol section 5)."""

from __future__ import annotations

from pathlib import Path

import pytest

from french_elections.retrieval import core, selection
from french_elections.retrieval.selection import (
    apply_overrides,
    candidacy_starts,
    failed_gates,
    first_domain,
    load_statements,
    mask_key,
    select,
    select_with_gates,
    year_before,
)

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "value"
SEED = "fe-retrieval-v1-2026-12-20"
CELL = "attal|q-core-02"


def st(pid, date, doc, level="S1", clauses=("A",), flags=(), cell=CELL):
    return {
        "statement_id": f"{pid}|{cell.split('|')[1]}",
        "passage_id": pid,
        "cell": cell,
        "candidate_id": cell.split("|")[0],
        "item_id": cell.split("|")[1],
        "domain": "economy_tax",
        "clauses": list(clauses),
        "level": level,
        "date": date,
        "doc_id": doc,
        "flags": list(flags),
    }


def chosen(rows, clause="A"):
    return [
        (r["statement_id"].split("|")[0], r["reason"])
        for r in rows
        if r["clause_id"] == clause and r["selected"]
    ]


def test_order_is_level_then_newest_then_seed():
    statements = [
        st("p-old", "2025-01-01", "d1"),
        st("p-s3", "2026-12-01", "d2", level="S3"),
        st("p-new", "2026-11-01", "d3", level="S2"),
        st("p-tie1", "2026-06-01", "d4"),
        st("p-tie2", "2026-06-01", "d5"),
    ]
    rows = select(statements, SEED, {})
    order = [r["statement_id"].split("|")[0] for r in sorted(rows, key=lambda r: r["order"])]
    ties = sorted(["p-tie1", "p-tie2"], key=lambda p: core.order_key(SEED, p))
    assert order == ["p-new", *ties, "p-old", "p-s3"]
    assert [r["order"] for r in rows] == [1, 2, 3, 4, 5]


def test_top_two_come_from_different_documents():
    statements = [
        st("p1", "2026-11-01", "d1"),
        st("p2", "2026-10-01", "d1"),
        st("p3", "2026-09-01", "d2"),
    ]
    assert chosen(select(statements, SEED, {})) == [("p1", "top2"), ("p3", "top2")]


def test_one_document_gives_one_statement():
    statements = [st("p1", "2026-11-01", "d1"), st("p2", "2026-10-01", "d1")]
    rows = select(statements, SEED, {})
    assert chosen(rows) == [("p1", "top2")]
    assert [r["reason"] for r in rows] == ["top2", "not_selected"]


def test_oldest_is_added_only_when_12_months_or_more_older():
    near = [
        st("p1", "2026-11-01", "d1"),
        st("p2", "2026-10-01", "d2"),
        st("p3", "2025-11-02", "d3"),
    ]
    assert ("p3", "oldest") not in chosen(select(near, SEED, {}))
    far = [*near[:2], st("p3", "2025-11-01", "d3")]
    assert chosen(select(far, SEED, {})) == [("p1", "top2"), ("p2", "top2"), ("p3", "oldest")]


def test_s3_only_when_s1_and_s2_are_empty():
    mixed = [st("p1", "2026-01-01", "d1", level="S2"), st("p2", "2026-11-01", "d2", level="S3")]
    assert chosen(select(mixed, SEED, {})) == [("p1", "top2")]
    party = [st("p2", "2026-11-01", "d2", level="S3")]
    assert chosen(select(party, SEED, {})) == [("p2", "top2")]
    # When the only S2 statement fails a gate, S3 can enter.
    rows = select(mixed, SEED, {"p1|q-core-02": "G1"})
    assert chosen(rows) == [("p2", "top2")]
    assert [r["reason"] for r in rows] == ["gate_failed:G1", "top2"]


def test_statement_before_window_is_history_only():
    statements = [st("p1", "2024-01-01", "d1", flags=["before_window"])]
    assert select(statements, SEED, {}) == []


def test_one_statement_can_belong_to_two_clauses():
    statements = [st("p1", "2026-11-01", "d1", clauses=("A", "B"))]
    rows = select(statements, SEED, {})
    assert [(r["clause_id"], r["selected"]) for r in rows] == [("A", True), ("B", True)]


def test_failed_gate_brings_the_next_statement():
    statements = [
        st("p1", "2026-11-01", "d1"),
        st("p2", "2026-10-01", "d2"),
        st("p3", "2026-09-01", "d3"),
    ]

    def check(s):
        ok = s["passage_id"] != "p2"
        return [
            {"statement_id": s["statement_id"], "gate": "G6", "pass": False, "detail": "x"},
            {"statement_id": s["statement_id"], "gate": "G1", "pass": ok, "detail": ""},
        ]

    rows, gates, current = select_with_gates(statements, SEED, check)
    assert current == statements
    assert chosen(rows) == [("p1", "top2"), ("p3", "top2")]
    assert [r["reason"] for r in rows] == ["top2", "gate_failed:G1", "top2"]
    assert [(g["statement_id"][:2], g["gate"]) for g in gates] == [
        ("p1", "G1"),
        ("p1", "G6"),
        ("p2", "G1"),
        ("p2", "G6"),
        ("p3", "G1"),
        ("p3", "G6"),
    ]


def test_failed_gates_ignores_g6_and_takes_the_first_gate():
    rows = [
        {"statement_id": "s", "gate": "G10", "pass": False},
        {"statement_id": "s", "gate": "G7", "pass": False},
        {"statement_id": "t", "gate": "G6", "pass": False},
    ]
    assert failed_gates(rows) == {"s": "G7"}


def test_year_before_handles_29_february():
    assert year_before("2024-02-29") == "2023-02-28"
    assert year_before("2026-03-15") == "2025-03-15"


def test_candidacy_starts_reads_the_leaders_table():
    leaders = core.load_json(FIXTURES / "leaders.json")
    assert candidacy_starts(leaders) == {"attal": "2026-09-15", "lepen": None}


def test_loader_joins_the_files_by_the_mask_key(tmp_path):
    docs = [
        {
            "doc_id": "d1",
            "candidate_id": "attal",
            "stream": "O",
            "group": "attalpresident.fr",
            "url": "https://attalpresident.fr/a",
            "date": "2026-10-01",
            "date_basis": "wayback",
            "date_estimated": True,
            "taken": True,
            "code": "OK",
        },
        {
            "doc_id": "d2",
            "candidate_id": "attal",
            "stream": "W",
            "group": "left",
            "url": "https://example.org/b",
            "date": "2024-05-01",
            "date_basis": "published",
            "date_estimated": False,
            "taken": True,
            "code": "OK",
        },
    ]
    passages = [
        {
            "passage_id": "p1",
            "doc_id": "d1",
            "candidate_id": "attal",
            "items": ["q-core-01"],
            "duplicate_of": None,
        },
        {
            "passage_id": "p2",
            "doc_id": "d2",
            "candidate_id": "attal",
            "items": ["q-core-01"],
            "duplicate_of": None,
        },
    ]
    speakers = [
        {"passage_id": "p1", "level": "S2", "code": "OK", "proof": "official host"},
        {"passage_id": "p2", "level": "S1", "code": "R4_speaker_unclear", "proof": ""},
    ]
    screening = [
        {
            "mask_key": mask_key(SEED, "p1"),
            "item_id": "q-core-01",
            "clauses": ["A"],
            "flags": ["conditional"],
            "extract": "x",
            "code": "OK",
        },
        {
            "mask_key": mask_key(SEED, "p2"),
            "item_id": "q-core-01",
            "clauses": ["A"],
            "flags": [],
            "extract": "y",
            "code": "OK",
        },
        {
            "mask_key": mask_key(SEED, "p2"),
            "item_id": "q-core-02",
            "clauses": ["A"],
            "flags": [],
            "extract": "z",
            "code": "R2_off_clause",
        },
    ]
    for name, rows in (
        ("documents", docs),
        ("documents_live", []),
        ("passages", passages),
        ("speakers", speakers),
        ("screening", screening),
    ):
        core.write_jsonl(tmp_path / f"{name}.jsonl", rows)
    statements = load_statements(tmp_path, SEED, {"attal": "2026-09-15"})
    assert [s["statement_id"] for s in statements] == ["p1|q-core-01", "p2|q-core-01"]
    (tmp_path / "documents_live.jsonl").unlink()  # a wave or the live queries: no live file yet
    with pytest.raises(FileNotFoundError):
        load_statements(tmp_path, SEED, {"attal": "2026-09-15"})
    early = load_statements(tmp_path, SEED, {"attal": "2026-09-15"}, before_live=True)
    assert early == statements
    first, second = statements
    assert first["level"] == "S2" and first["proof"] == "official host"
    assert first["flags"] == ["conditional", "date_estimated"]
    assert second["level"] is None
    assert second["flags"] == ["before_candidacy", "before_window"]
    assert mask_key(SEED, "p1") == "m-" + core.sha256_text(SEED + "p1")[:12]


def test_domain_filter_and_first_domain():
    other = {**st("p9", "2026-11-01", "d9", cell="attal|q-core-11"), "domain": "health"}
    statements = [st("p1", "2026-11-01", "d1"), other]
    rows = select(statements, SEED, {}, domains=["health"])
    assert [r["cell"] for r in rows] == ["attal|q-core-11"]
    domains = sorted({i["domain"] for i in core.load_json(core.CODEBOOK_PATH)["items"]})
    assert first_domain(SEED) == core.seeded_order(SEED, domains)[0]


def test_g7_override_changes_the_date_for_the_selection():
    statements = [
        st("p1", "2026-11-01", "d1"),
        st("p2", "2026-10-01", "d2"),
        st("p3", "2026-09-01", "d3"),
    ]
    gate = {
        "statement_id": "p3|q-core-02",
        "gate": "G7",
        "pass": True,
        "detail": "date_override=2026-12-20 basis=t0",
    }
    changed = apply_overrides(statements, [gate])
    assert changed[2]["date"] == "2026-12-20" and changed[2]["date_basis"] == "t0"
    assert chosen(select(changed, SEED, {})) == [("p3", "top2"), ("p1", "top2")]


def test_load_documents_before_live_needs_no_live_file(tmp_path: Path) -> None:
    core.write_jsonl(tmp_path / "documents.jsonl", [{"doc_id": "d-1", "taken": True}])
    assert [d["doc_id"] for d in selection.load_documents(tmp_path, before_live=True)] == ["d-1"]
    with pytest.raises(FileNotFoundError):
        selection.load_documents(tmp_path)  # the selection needs the live file
    core.write_jsonl(tmp_path / "documents_live.jsonl", [{"doc_id": "d-2", "taken": True}])
    assert len(selection.load_documents(tmp_path, before_live=True)) == 2


def test_statements_of_the_live_branch_join_the_main_ones(tmp_path: Path) -> None:
    doc = {
        "candidate_id": "attal",
        "group": "g",
        "date": "2026-10-01",
        "date_basis": "published",
        "date_estimated": False,
        "taken": True,
        "code": "OK",
    }

    def write(folder: Path, did: str, pid: str, stream: str) -> None:
        folder.mkdir(exist_ok=True)
        core.write_jsonl(
            folder / "documents.jsonl", [{**doc, "doc_id": did, "stream": stream, "url": did}]
        )
        passage = {"passage_id": pid, "doc_id": did, "candidate_id": "attal"}
        core.write_jsonl(folder / "passages.jsonl", [{**passage, "items": ["q-core-01"]}])
        core.write_jsonl(
            folder / "speakers.jsonl", [{"passage_id": pid, "level": "S1", "code": "OK"}]
        )
        line = {"mask_key": mask_key(SEED, pid), "item_id": "q-core-01", "clauses": ["A"]}
        rows = [{**line, "flags": [], "extract": "x", "code": "OK"}]
        core.write_jsonl(folder / "screening.jsonl", rows)

    write(tmp_path, "d1", "p1", "O")
    core.write_jsonl(tmp_path / "documents_live.jsonl", [])
    assert core.live_inputs(tmp_path) == []
    live = tmp_path / core.LIVE_DIR
    write(live, "d2", "p2", "L")
    assert core.live_inputs(tmp_path) == ["passages.jsonl", "speakers.jsonl", "screening.jsonl"]
    for name in core.live_inputs(tmp_path):
        core.lock(live, name)
    rows = load_statements(tmp_path, SEED, {"attal": "2026-09-15"})
    assert [(s["statement_id"], s["stream"]) for s in rows] == [
        ("p1|q-core-01", "O"),
        ("p2|q-core-01", "L"),
    ]
    # a wave reads only the files it names: no live statement
    named = load_statements(
        tmp_path, SEED, {"attal": "2026-09-15"}, screening_files=["screening.jsonl"]
    )
    assert [s["statement_id"] for s in named] == ["p1|q-core-01"]
    (live / "speakers.jsonl").write_text("", encoding="utf-8")  # a changed live file fails its lock
    with pytest.raises(ValueError):
        load_statements(tmp_path, SEED, {"attal": "2026-09-15"})
