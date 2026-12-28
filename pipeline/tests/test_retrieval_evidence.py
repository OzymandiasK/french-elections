"""Tests of the values, the public quote, evidence.json, the replay and the reports."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

from french_elections.config import REPO_ROOT
from french_elections.retrieval import core
from french_elections.retrieval.coding import (
    adjudication_cases,
    build_packets,
    check_adjudication,
    check_coding,
    clause_results,
    packet_statements,
    statement_codes,
    write_packet_index,
    write_packets,
)
from french_elections.retrieval.evidence import (
    access_failures,
    comparison,
    public_quote,
    replay,
    write_agreement,
    write_evidence,
    write_reports,
)
from french_elections.retrieval.selection import (
    candidacy_starts,
    load_statements,
    mask_key,
    select_with_gates,
)

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "value"
LEADERS = FIXTURES / "leaders.json"
SEED = "fe-retrieval-v1-2026-12-20"
T0 = datetime(2026, 12, 20, tzinfo=core.PARIS)
PATHS = {"leaders_path": LEADERS}


def doc(doc_id, cand, stream, date, url, code="OK", taken=True):
    return {
        "doc_id": doc_id,
        "candidate_id": cand,
        "stream": stream,
        "group": f"g-{stream}",
        "url": url,
        "date": date,
        "date_basis": "published",
        "date_estimated": False,
        "taken": taken,
        "code": code,
    }


def screen(pid, item, clauses, extract, code="OK", flags=()):
    return {
        "mask_key": mask_key(SEED, pid),
        "item_id": item,
        "clauses": clauses,
        "flags": list(flags),
        "extract": extract,
        "code": code,
        "claim": None,
        "screener": "test",
    }


# Codes of coder A and coder B: (cell, n, clause) -> code. Missing keys are null.
CODES_A = {
    ("attal|q-core-01", 1, "A"): "support",
    ("attal|q-core-01", 2, "A"): "support",
    ("attal|q-core-02", 1, "A"): "support",
    ("attal|q-core-02", 1, "B"): "support_partial",
    ("attal|q-core-04", 1, "M1"): "support",
    ("lepen|q-core-01", 1, "A"): "oppose",
}
CODES_B = {
    **{k: v for k, v in CODES_A.items() if k[0] != "lepen|q-core-01"},
    ("attal|q-core-01", 2, "A"): "oppose",
    ("attal|q-core-02", 1, "B"): "support",
}


def make_run(run_dir: Path) -> None:
    """Build a small locked run: 2 candidates with statements, 480 cells in the frame."""
    docs = [
        doc("d1", "attal", "O", "2026-10-01", "https://attalpresident.fr/a"),
        doc("d2", "attal", "W", "2025-06-01", "https://example.org/b"),
        doc("d3", "attal", "W", "2024-03-01", "https://example.org/old"),
        doc("d4", "lepen", "O", "2026-09-01", "https://mlafrance.fr/c"),
        doc(
            "d5", "lepen", "V", None, "https://www.youtube.com/watch?v=aaaaaaaaaaa", "A_wall", False
        ),
        doc(
            "d6",
            "lepen",
            "V",
            None,
            "https://www.youtube.com/watch?v=bbbbbbbbbbb",
            "A_error",
            False,
        ),
        doc("d7", "lepen", "V", "2026-08-01", "https://www.youtube.com/watch?v=ccccccccccc"),
    ]
    passages = [
        {
            "passage_id": pid,
            "doc_id": d,
            "candidate_id": c,
            "items": items,
            "duplicate_of": None,
            "start_word": 0,
            "end_word": 250,
            "channels": ["pattern"],
            "other_urls": [],
        }
        for pid, d, c, items in [
            ("p1", "d1", "attal", ["q-core-01", "q-core-02", "q-core-04"]),
            ("p2", "d2", "attal", ["q-core-01", "q-core-02", "q-core-03"]),
            ("p3", "d4", "lepen", ["q-core-01"]),
            ("p4", "d3", "attal", ["q-core-01"]),
        ]
    ]
    speakers = [
        {
            "passage_id": "p1",
            "level": "S2",
            "code": "OK",
            "proof": "official host",
            "checker": "script",
        },
        {"passage_id": "p2", "level": "S1", "code": "OK", "proof": "quoted words", "checker": "t"},
        {
            "passage_id": "p3",
            "level": "S2",
            "code": "OK",
            "proof": "official host",
            "checker": "script",
        },
        {"passage_id": "p4", "level": "S1", "code": "OK", "proof": "quoted words", "checker": "t"},
    ]
    screening = [
        screen("p1", "q-core-01", ["A"], "Nous taxerons les très hauts patrimoines."),
        screen("p1", "q-core-02", ["A", "B"], "Nous baisserons les impôts de production."),
        screen("p1", "q-core-04", ["M1"], "Nous financerons les retraites par les cotisations."),
        screen("p2", "q-core-01", ["A"], "Je refuse un impôt sur la fortune."),
        screen("p2", "q-core-02", ["A"], "x", code="R2_off_clause"),
        screen("p2", "q-core-03", ["A"], "J'ai baissé la dépense en 2019.", code="R7_past_only"),
        screen("p3", "q-core-01", ["A"], "Pas de nouvel impôt sur le patrimoine."),
        screen("p4", "q-core-01", ["A"], "Taxer la fortune, oui."),
    ]
    for name, rows in [
        ("documents", docs),
        ("documents_live", []),
        ("passages", passages),
        ("speakers", speakers),
        ("screening", screening),
    ]:
        core.write_jsonl(run_dir / f"{name}.jsonl", rows)
        core.lock(run_dir, f"{name}.jsonl")
    hashes = {
        p.resolve().relative_to(REPO_ROOT).as_posix(): core.sha256_file(p)
        for p in (core.CODEBOOK_PATH, core.FRAME_PATH, LEADERS)
    }
    core.write_json(run_dir / "run.json", {"t0": T0.isoformat(), "seed": SEED, "hashes": hashes})
    core.lock(run_dir, "run.json")

    statements = load_statements(run_dir, SEED, candidacy_starts(core.load_json(LEADERS)))

    def check(s):
        return [
            {
                "statement_id": s["statement_id"],
                "gate": "G1",
                "pass": True,
                "detail": "",
                "checked_on": "2026-12-21",
            },
            {
                "statement_id": s["statement_id"],
                "gate": "G6",
                "pass": True,
                "detail": f"https://web.archive.org/web/2026/{s['url']}",
                "checked_on": "2026-12-21",
            },
        ]

    selection, gates, statements = select_with_gates(statements, SEED, check)
    core.write_jsonl(run_dir / "selection.jsonl", selection)
    core.write_jsonl(run_dir / "gates.jsonl", gates)
    core.lock(run_dir, "selection.jsonl")
    core.lock(run_dir, "gates.jsonl")
    core.write_jsonl(run_dir / "video_checks.jsonl", [])  # no statement of stream V
    core.lock(run_dir, "video_checks.jsonl")
    cells = packet_statements(statements, selection, SEED)
    write_packet_index(run_dir, cells, SEED)
    items = {i["id"]: i for i in core.load_json(core.CODEBOOK_PATH)["items"]}
    packets = build_packets(cells, items, SEED, T0, lambda text, cand: text)
    write_packets(run_dir, packets)
    results = {}
    for name, codes in (("a", CODES_A), ("b", CODES_B)):
        rows = [
            {
                "mask_key": p["mask_key"],
                "n": s["n"],
                "clause_id": c["id"],
                "code": codes.get((cell, s["n"], c["id"])),
                "reason": "Raison courte.",
            }
            for cell, p in packets.items()
            for s in p["statements"]
            for c in p["clauses"]
        ]
        check_coding(run_dir, f"coding_{name}.jsonl", rows, packets, f"coder-{name}")
        codes_by_key = statement_codes(core.read_jsonl(run_dir / f"coding_{name}.jsonl"))
        results[name] = {
            cell: clause_results(packets[cell], cells[cell], codes_by_key) for cell in packets
        }
    cases = adjudication_cases(packets, results["a"], results["b"])
    decisions = {"B": "support", "A": "oppose"}
    rows = [
        {
            "mask_key": c["mask_key"],
            "clause_id": c["clause_id"],
            "decision": decisions[c["clause_id"]],
            "reason": "Le texte est clair.",
        }
        for c in cases
    ]
    check_adjudication(run_dir, rows, cases, "adjudicator-test")


@pytest.fixture
def run_dir(tmp_path):
    make_run(tmp_path)
    return tmp_path


def cells_of(run_dir):
    return {c["cell"]: c for c in json.loads(replay(run_dir, **PATHS))["cells"]}


def test_replay_values_null_types_quotes_and_history(run_dir):
    cells = cells_of(run_dir)
    assert len(cells) == 480 and list(cells) == sorted(cells)
    first = cells["attal|q-core-01"]
    assert first["value"] == 1.0 and first["null_type"] is None
    assert first["clause_codes"] == {"A": {"a": "support", "b": "support", "final": "support"}}
    assert first["flags"] == ["changed"]
    assert first["quote"] == {
        "text": "Nous taxerons les très hauts patrimoines.",
        "url": "https://attalpresident.fr/a",
        "archive_url": "https://web.archive.org/web/2026/https://attalpresident.fr/a",
        "date": "2026-10-01",
        "level": "S2",
        "doc_id": "d1",
    }
    assert [(h["statement_id"], h["reason"]) for h in first["history"]] == [
        ("p4|q-core-01", "before_window"),
        ("p2|q-core-01", "other_direction"),
    ]
    assert first["history"][1]["codes"] == {"A": {"a": None, "b": "oppose"}}
    assert first["n"] == {"documents": 3, "passages": 3, "screened": 3, "statements": 3}
    second = cells["attal|q-core-02"]
    assert second["clause_codes"]["B"] == {
        "a": "support_partial",
        "b": "support",
        "final": "support",
    }
    assert second["value"] == 1.0
    assert cells["attal|q-core-04"]["null_type"] == "null_off_clause"
    assert cells["attal|q-core-04"]["value_reason"] == "secondary_clause_only"
    third = cells["attal|q-core-03"]
    assert third["null_type"] == "null_searched"
    assert [h["reason"] for h in third["history"]] == ["R7_past_only"]
    assert cells["lepen|q-core-01"]["value"] == -1.0
    assert cells["lepen|q-core-02"]["null_type"] == "null_access"
    assert cells["melenchon|q-core-01"]["null_type"] == "null_searched"
    assert "value_a" not in first and "packet" not in first


def test_replay_gives_the_same_bytes_and_write_compares(run_dir):
    assert replay(run_dir, **PATHS) == replay(run_dir, **PATHS)
    digest = write_evidence(run_dir, **PATHS)
    assert write_evidence(run_dir, **PATHS) == digest
    data = (run_dir / "evidence.json").read_bytes()
    assert b"-0.0" not in data and b"time" not in data
    assert (
        json.loads(data)["inputs"]["coding_a.jsonl"]
        == core.load_json(run_dir / "locks.json")["coding_a.jsonl"]
    )


def test_replay_is_stable_across_hash_seeds(run_dir):
    code = (
        "import hashlib, sys; from pathlib import Path;"
        "from french_elections.retrieval.evidence import replay;"
        f"print(hashlib.sha256(replay(Path(sys.argv[1]), leaders_path=Path({str(LEADERS)!r})))"
        ".hexdigest())"
    )
    digests = {
        subprocess.run(
            [sys.executable, "-c", code, str(run_dir)],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
        ).stdout.strip()
        for seed in ("1", "4242")
    }
    assert digests == {core.sha256_text(replay(run_dir, **PATHS).decode())}


@pytest.mark.parametrize("name", ["screening.jsonl", "coding_b.jsonl", "documents_live.jsonl"])
def test_a_changed_locked_input_raises(run_dir, name):
    path = run_dir / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="changed after the lock"):
        replay(run_dir, **PATHS)


def test_a_changed_protocol_file_or_selection_raises(run_dir, tmp_path_factory):
    run = core.load_json(run_dir / "run.json")
    leaders = LEADERS.resolve().relative_to(REPO_ROOT).as_posix()
    with pytest.raises(ValueError, match="no hash"):
        replay(run_dir, leaders_path=tmp_path_factory.mktemp("x") / "leaders.json")
    assert leaders in run["hashes"]
    with pytest.raises(ValueError, match="differs from the selection"):
        replay(run_dir, domains=["health"], **PATHS)


def test_agreement_file(run_dir):
    report = write_agreement(run_dir, **PATHS)
    assert report["n_cells"] == 4
    assert report["by_candidate"]["lepen"]["n_both_valued"] == 0
    assert core.load_json(run_dir / "agreement.json") == report


def test_reports_comparison_and_masked_owner_list(run_dir):
    write_evidence(run_dir, **PATHS)
    old = core.load_json(FIXTURES / "old_values.json")
    write_reports(run_dir, old, **PATHS)
    rows = {r["cell"]: r for r in core.read_jsonl(run_dir / "comparison.jsonl")}
    assert len(rows) == 480
    assert rows["attal|q-core-02"]["change"] == "sign"
    assert rows["attal|q-core-01"]["change"] == "same"
    assert rows["lepen|q-core-02"]["change"] == "new_null"
    owner = core.load_json(run_dir / "owner_list.json")
    text = json.dumps(owner)
    for hidden in ("attal", "lepen", "http", "old", "doc_id"):
        assert hidden not in text
    keys = [o["mask_key"] for o in owner]
    assert keys == core.seeded_order(SEED + "owner-list", keys)
    assert mask_key(SEED, "lepen|q-core-01") in keys and mask_key(SEED, "attal|q-core-02") in keys
    write_reports(run_dir, old, **PATHS)
    assert core.load_json(run_dir / "owner_list.json") == owner
    bias = core.load_json(run_dir / "bias.json")
    assert bias["n_cells_with_packet"] == 4
    assert bias["statements_by_group"]["O:g-O"]["n"] == 4


def test_comparison_classes():
    cells = [
        {
            "cell": c,
            "value": v,
            "null_type": None if v is not None else "null_searched",
            "value_reason": "x",
        }
        for c, v in [("a", 1.0), ("b", -0.5), ("c", None), ("d", 0.5), ("e", 1.0)]
    ]
    rows = comparison(cells, {"a": 0.0, "b": 0.5, "c": 1.0, "d": None, "e": 0.5})
    assert [r["change"] for r in rows] == ["sign", "sign", "new_null", "new_value", "half_point"]


def test_access_rule_needs_more_than_half():
    docs = [{"candidate_id": "x", "stream": "V", "code": c} for c in ("A_wall", "OK")]
    assert access_failures(docs) == set()
    assert access_failures([*docs, {"candidate_id": "x", "stream": "V", "code": "A_error"}]) == {
        "x"
    }


CLAUSES = [
    {"id": "A", "kind": "independent", "core": True},
    {"id": "B", "kind": "independent", "core": True},
]


def quote_case(codes_a, codes_b):
    group = [{"statement_id": f"s{n}", "date": f"2026-1{n}-01"} for n in (1, 0)]

    def table(codes):
        return {("m", n, k): code for (n, k), code in codes.items()}

    return {
        "group": group,
        "packet": {"mask_key": "m", "clauses": CLAUSES},
        "codes": {"a": table(codes_a), "b": table(codes_b)},
    }


def ids(result):
    quote, others = result
    return (quote and quote["statement_id"], [o["statement_id"] for o in others])


def test_public_quote_for_support_oppose_and_both_kinds_of_zero():
    base = {(n, k): None for n in (1, 2) for k in "AB"}
    plus = quote_case(
        {**base, (1, "A"): "support", (2, "A"): "support"}, {**base, (2, "A"): "support"}
    )
    # Statement 2 has the code from both coders, so it comes before the newer statement 1.
    assert ids(public_quote(plus, {"A": "support", "B": "support"}, 1.0, "support_all")) == (
        "s0",
        [],
    )
    minus = quote_case({**base, (1, "B"): "oppose_partial"}, {**base, (1, "B"): "oppose_partial"})
    assert ids(public_quote(minus, {"A": None, "B": "oppose_partial"}, -0.5, "oppose_part")) == (
        "s1",
        [],
    )
    balance = quote_case({**base, (2, "A"): "balance"}, {**base, (2, "A"): "balance"})
    assert ids(public_quote(balance, {"A": "balance", "B": None}, 0.0, "balance_only")) == (
        "s0",
        [],
    )
    mix = quote_case(
        {**base, (1, "B"): "oppose", (2, "A"): "support"},
        {**base, (1, "B"): "oppose", (2, "A"): "support"},
    )
    assert ids(public_quote(mix, {"A": "support", "B": "oppose"}, 0.0, "mixed_equal")) == (
        "s1",
        ["s0"],
    )
    assert public_quote(mix, {"A": None, "B": None}, None, "no_clause") == (None, [])


def test_programme_differs_when_a_newer_interview_contradicts_a_campaign_page():
    from french_elections.retrieval.evidence import _history

    group = [
        {"statement_id": "s1", "date": "2026-11-01", "url": "u1", "stream": "V", "level": "S1"},
        {"statement_id": "s2", "date": "2026-01-01", "url": "u2", "stream": "O", "level": "S2"},
    ]
    result = {
        "code": "oppose",
        "flags": ["changed"],
        "newest": 1,
        "history": [{"n": 2, "code": "support", "date": "2026-01-01"}],
    }
    empty = {"code": None, "flags": [], "history": [], "newest": None}
    flags: set[str] = set()
    history = _history({"group": group, "a": {"A": result}, "b": {"A": empty}}, [], [], flags)
    assert flags == {"programme_differs"}
    assert history[0]["codes"] == {"A": {"a": "support", "b": None}}
    group[0] = {**group[0], "stream": "O", "level": "S2"}
    flags = set()
    _history({"group": group, "a": {"A": result}, "b": {"A": empty}}, [], [], flags)
    assert flags == set()
