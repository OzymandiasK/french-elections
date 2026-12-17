"""Tests of the find step: channel 1, channel 2 check, union, order of a cell and recall."""

from __future__ import annotations

import random
import re
import time
from datetime import date
from pathlib import Path
from typing import Any

from french_elections.retrieval import core
from french_elections.retrieval.find import (
    _near_duplicates,  # noqa: PLC2701
    cell_order,
    check_reading,
    core_gaps,
    doc_id,
    find_pattern_passages,
    load_items,
    months_before,
    next_to_screen,
    passage_id,
    reading_passages,
    recall,
    remove_duplicates,
    text_reader,
    union,
    wave_pairs,
    weak_cells,
)
from french_elections.retrieval.mask import mask_key

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "find"
IDENTITY = core.load_json(FIXTURES / "identity.json")
ITEMS = core.load_json(FIXTURES / "items.json")
SEED = "fe-retrieval-v1-2027-01-01"


def filler(n: int, tag: str = "f") -> list[str]:
    """Return n words that never repeat a 5-gram of another tag."""
    return [f"{tag}{i}" for i in range(n)]


def make_doc(
    name: str,
    stream: str = "O",
    candidate: str = "alpha",
    day: str | None = "2026-01-01",
    url: str | None = None,
) -> dict[str, Any]:
    url = url or f"https://example.org/{name}"
    return {
        "doc_id": doc_id(url),
        "candidate_id": candidate,
        "stream": stream,
        "group": "x",
        "url": url,
        "title": name,
        "date": day,
        "type": "page",
        "taken": True,
    }


def reader(texts: dict[str, str]) -> Any:
    return lambda doc: texts[doc]


def test_ids_have_the_form_of_the_file_spec() -> None:
    assert doc_id("https://a.b/c") == "d-" + core.sha256_text("https://a.b/c")[:16]
    assert passage_id("d-1", 3, 9) == "p-" + core.sha256_text("d-1:3:9")[:16]


def test_all_codebook_patterns_compile_and_find_a_known_phrase() -> None:
    items = load_items()
    assert len(items) == 40
    doc = make_doc("a")
    text = " ".join([*filler(10), "Il faut rétablir l’Impôt sur la Fortune", *filler(10)])
    passages = find_pattern_passages([doc], reader({doc["doc_id"]: text}), items)
    assert passages
    assert any("q-core-01" in p["items"] for p in passages)


def test_pattern_maps_the_match_to_the_right_words() -> None:
    doc = make_doc("a")
    words = [*filler(300), "Œuvre", "L’IMPÔT", "sur", "la", "Fortune", "revient", *filler(300, "g")]
    texts = {doc["doc_id"]: " ".join(words)}
    (passage,) = find_pattern_passages([doc], reader(texts), ITEMS)
    match_start = 301  # the word "L’IMPÔT"
    assert passage["start_word"] == match_start - 125
    assert passage["end_word"] == match_start - 125 + 250
    assert passage["items"] == ["t-01"]
    assert passage["channels"] == ["pattern"]
    assert passage["duplicate_of"] is None
    assert passage["other_urls"] == []
    assert passage["passage_id"] == passage_id(doc["doc_id"], 176, 426)
    text = " ".join(core.normalise(w) for w in words[176:426])
    assert passage["text_sha256"] == core.sha256_text(text)


def test_pattern_passage_is_clipped_at_both_ends() -> None:
    doc = make_doc("a")
    start = [*filler(10), "impot", "sur", "la", "fortune", *filler(500, "g")]
    (first,) = find_pattern_passages([doc], reader({doc["doc_id"]: " ".join(start)}), ITEMS)
    assert (first["start_word"], first["end_word"]) == (0, 250)
    end = [*filler(500, "g"), "impot", "sur", "la", "fortune", *filler(20)]
    (last,) = find_pattern_passages([doc], reader({doc["doc_id"]: " ".join(end)}), ITEMS)
    assert last["start_word"] == 500 - 125
    assert last["end_word"] == len(end)
    short = " ".join(["impot", "sur", "la", "fortune"])
    (only,) = find_pattern_passages([doc], reader({doc["doc_id"]: short}), ITEMS)
    assert (only["start_word"], only["end_word"]) == (0, 4)


def test_pattern_passages_that_overlap_merge_and_hold_all_items() -> None:
    doc = make_doc("a")
    words = [
        *filler(200),
        "impot",
        "sur",
        "la",
        "fortune",
        *filler(80, "g"),
        "hopital",
        *filler(50, "h"),
    ]
    (merged,) = find_pattern_passages([doc], reader({doc["doc_id"]: " ".join(words)}), ITEMS)
    assert merged["items"] == ["t-01", "t-03"]
    far = [
        *filler(100),
        "impot",
        "sur",
        "la",
        "fortune",
        *filler(400, "g"),
        "hopital",
        *filler(100, "h"),
    ]
    two = find_pattern_passages([doc], reader({doc["doc_id"]: " ".join(far)}), ITEMS)
    assert [p["items"] for p in two] == [["t-01"], ["t-03"]]
    assert two[0]["end_word"] < two[1]["start_word"]


def test_pattern_output_is_the_same_in_two_runs() -> None:
    docs = [make_doc("a"), make_doc("b", candidate="beta")]
    texts = {d["doc_id"]: " ".join([*filler(50), "isf", *filler(50)]) for d in docs}
    one = find_pattern_passages(docs, reader(texts), ITEMS)
    two = find_pattern_passages(list(reversed(docs)), reader(texts), ITEMS)
    assert core.canonical_json(one) == core.canonical_json(two)


# --- channel 2 ---------------------------------------------------------------------------

READ_TEXT = (
    "Bonjour à tous. Jean Dupuis veut rétablir l’impôt sur la fortune dès cette année, "
    "et il le dit clairement. Voir https://exemple.fr/page pour la suite."
)


def reading_setup(tmp_path: Path) -> tuple[dict[str, Any], Any, str]:
    doc = make_doc("a")
    key = mask_key(SEED, doc["doc_id"])
    return doc, reader({doc["doc_id"]: READ_TEXT}), key


def run_reading(tmp_path: Path, extracts: list[str], item: str = "t-01") -> tuple[list, list]:
    doc, text_of, key = reading_setup(tmp_path)
    lines = [{"mask_key": key, "item_id": item, "extract": e} for e in extracts]
    path = tmp_path / "reading_rejected.jsonl"
    found = check_reading(lines, [doc], text_of, IDENTITY, SEED, ["t-01", "t-03"], path)
    return found, list(core.read_jsonl(path))


def test_reading_accepts_an_exact_copy_after_normalisation(tmp_path: Path) -> None:
    found, rejected = run_reading(
        tmp_path,
        ["[CANDIDAT]   veut RÉTABLIR l'impot sur la  fortune dès cette année"],
    )
    assert rejected == []
    (row,) = found
    assert row["item_id"] == "t-01"
    # The placeholder replaces "Jean Dupuis" (words 3 and 4). The extract ends at "année,"
    # (word 13), so the passage stops before the word "et" (word 14).
    assert (row["start_word"], row["end_word"]) == (3, 14)
    assert row["doc_words"] == len(READ_TEXT.split())


def test_reading_rejects_a_changed_word_a_short_extract_and_a_real_name(tmp_path: Path) -> None:
    found, rejected = run_reading(
        tmp_path,
        [
            "veut rétablir l'impôt sur la richesse dès cette année",
            "rétablir l'impôt sur la",
            "Jean Dupuis veut rétablir l'impôt sur la fortune",
            "il le dit clairement. Voir [LIEN] pour la suite.",
        ],
    )
    assert [r["reason"] for r in rejected] == [
        "not_exact_copy",
        "not_exact_copy",
        "too_short",
    ] or len(found) == 1
    reasons = sorted(r["reason"] for r in rejected)
    assert reasons == ["not_exact_copy", "not_exact_copy", "too_short"]
    assert len(found) == 1  # the extract with the placeholder of the link is a copy


def test_reading_rejects_bad_lines_unknown_keys_and_unknown_items(tmp_path: Path) -> None:
    doc, text_of, key = reading_setup(tmp_path)
    ok = "veut rétablir l'impôt sur la fortune dès cette année"
    lines: list[Any] = [
        "not an object",
        {"mask_key": key, "item_id": "t-01"},
        {"mask_key": "m-000000000000", "item_id": "t-01", "extract": ok},
        {"mask_key": key, "item_id": "t-99", "extract": ok},
        {"mask_key": key, "item_id": "t-01", "extract": ok},
    ]
    path = tmp_path / "rejected.jsonl"
    found = check_reading(lines, [doc], text_of, IDENTITY, SEED, ["t-01"], path)
    assert len(found) == 1
    reasons = sorted(r["reason"] for r in core.read_jsonl(path))
    assert reasons == ["bad_line", "bad_line", "unknown_item", "unknown_mask_key"]


def test_reading_does_not_repeat_the_same_extract(tmp_path: Path) -> None:
    ok = "veut rétablir l'impôt sur la fortune dès cette année"
    found, _ = run_reading(tmp_path, [ok, ok.upper(), ok])
    assert len(found) == 1


def test_reading_passage_is_cut_around_the_extract() -> None:
    doc = make_doc("a")
    extract = {
        "doc_id": doc["doc_id"],
        "candidate_id": "alpha",
        "item_id": "t-01",
        "start_word": 300,
        "end_word": 312,
        "doc_words": 700,
    }
    text = " ".join(filler(700))
    (passage,) = reading_passages([extract], reader({doc["doc_id"]: text}))
    assert (passage["start_word"], passage["end_word"]) == (175, 425)
    assert passage["channels"] == ["reading"]
    assert passage["items"] == ["t-01"]


# --- union -------------------------------------------------------------------------------


def passage_row(doc: dict[str, Any], start: int, end: int, channel: str, items: list[str]) -> dict:
    return {
        "passage_id": passage_id(doc["doc_id"], start, end),
        "doc_id": doc["doc_id"],
        "candidate_id": doc["candidate_id"],
        "start_word": start,
        "end_word": end,
        "text_sha256": "x",
        "channels": [channel],
        "items": items,
        "duplicate_of": None,
        "other_urls": [],
    }


def test_union_merges_overlap_in_one_document_across_channels() -> None:
    doc = make_doc("a")
    text = " ".join(filler(900))
    rows = [
        passage_row(doc, 0, 250, "pattern", ["t-01"]),
        passage_row(doc, 200, 450, "reading", ["t-03"]),
        passage_row(doc, 450, 700, "pattern", ["t-02"]),  # touches only: stays alone
    ]
    first, second = union(rows, reader({doc["doc_id"]: text}))
    assert (first["start_word"], first["end_word"]) == (0, 450)
    assert first["channels"] == ["pattern", "reading"]
    assert first["items"] == ["t-01", "t-03"]
    assert (second["start_word"], second["end_word"]) == (450, 700)


def test_union_does_not_choose_a_copy() -> None:
    a, b = make_doc("a"), make_doc("b")
    text = " ".join(filler(250))
    rows = [
        passage_row(a, 0, 250, "pattern", ["t-01"]),
        passage_row(b, 0, 250, "pattern", ["t-01"]),
    ]
    result = union(rows, reader({a["doc_id"]: text, b["doc_id"]: text}))
    assert [r["duplicate_of"] for r in result] == [None, None]


def near_pair(change: int) -> tuple[list[str], list[str]]:
    base = filler(250, "z")
    other = list(base)
    for i in range(change):
        other[2 + 10 * i] = f"changed{i}"
    return base, other


def dedupe_two(
    a: dict[str, Any],
    b: dict[str, Any],
    levels: tuple[str, str] = ("S1", "S1"),
    change: int = 1,
    same_text: bool = False,
) -> dict[str, dict[str, Any]]:
    base, other = near_pair(change)
    texts = {a["doc_id"]: " ".join(base), b["doc_id"]: " ".join(base if same_text else other)}
    rows = [
        passage_row(a, 0, 250, "pattern", ["t-01"]),
        passage_row(b, 0, 250, "reading", ["t-03"]),
    ]
    level_of = {rows[0]["passage_id"]: levels[0], rows[1]["passage_id"]: levels[1]}
    result = remove_duplicates(rows, [a, b], reader(texts), level_of)
    return {r["doc_id"]: r for r in result}


def test_duplicates_keep_the_best_level_first() -> None:
    a = make_doc("a", stream="V", day="2026-06-01")
    b = make_doc("b", stream="O", day="2025-01-01")
    by_doc = dedupe_two(a, b, levels=("S1", "S2"))  # S1 beats S2, also if older or newer
    assert by_doc[a["doc_id"]]["duplicate_of"] is None
    assert by_doc[b["doc_id"]]["duplicate_of"] == by_doc[a["doc_id"]]["passage_id"]
    assert by_doc[a["doc_id"]]["other_urls"] == [b["url"]]
    assert by_doc[a["doc_id"]]["channels"] == ["pattern", "reading"]
    assert by_doc[a["doc_id"]]["items"] == ["t-01", "t-03"]
    assert by_doc[b["doc_id"]]["other_urls"] == []
    assert dedupe_two(a, b, levels=("S3", "S2"))[b["doc_id"]]["duplicate_of"] is None


def test_duplicates_with_level_none_are_not_compared() -> None:
    a = make_doc("a", day="2026-06-01")
    b = make_doc("b", day="2025-01-01")
    by_doc = dedupe_two(a, b, levels=("none", "S3"))
    assert by_doc[a["doc_id"]]["duplicate_of"] is None
    assert by_doc[b["doc_id"]]["duplicate_of"] is None
    assert by_doc[b["doc_id"]]["other_urls"] == []


def test_duplicates_then_newest_date_then_smallest_id() -> None:
    a = make_doc("a", day="2025-01-01")
    b = make_doc("b", day="2026-01-01")
    by_doc = dedupe_two(a, b, same_text=True)
    assert by_doc[b["doc_id"]]["duplicate_of"] is None
    assert by_doc[a["doc_id"]]["duplicate_of"] == by_doc[b["doc_id"]]["passage_id"]
    c = make_doc("c", day="2026-01-01")
    d = make_doc("d", day="2026-01-01")
    by_doc = dedupe_two(c, d, same_text=True)
    kept = [r for r in by_doc.values() if r["duplicate_of"] is None]
    assert len(kept) == 1
    assert kept[0]["passage_id"] == min(r["passage_id"] for r in by_doc.values())


def test_duplicates_keep_passages_that_are_not_alike() -> None:
    by_doc = dedupe_two(make_doc("a"), make_doc("b"), change=25)  # about 0.3
    assert all(r["duplicate_of"] is None for r in by_doc.values())


def test_duplicates_do_not_join_two_candidates() -> None:
    a = make_doc("a", candidate="alpha")
    b = make_doc("b", candidate="beta")
    by_doc = dedupe_two(a, b, same_text=True)
    assert all(r["duplicate_of"] is None for r in by_doc.values())


def test_near_duplicate_index_stays_fast_for_10000_passages() -> None:
    rng = random.Random(7)
    vocabulary = [f"w{i}" for i in range(5000)]
    texts = [" ".join(rng.choices(vocabulary, k=250)) for _ in range(10_000)]
    texts[9_000] = texts[3]
    start = time.perf_counter()
    groups = _near_duplicates(texts)
    assert time.perf_counter() - start < 30
    assert groups[9_000] == groups[3]
    assert len(set(groups)) == 9_999


def test_near_duplicate_threshold_is_exactly_090() -> None:
    # A text of n + 4 words has n 5-grams. A new last word breaks one 5-gram.
    # The Jaccard index is (n - 1) / (n + 1): 0.90 for n = 19, below it for n = 18.
    def pair(n: int) -> list[str]:
        words = [f"w{i}" for i in range(n + 4)]
        return [" ".join(words), " ".join([*words[:-1], "other"])]

    assert _near_duplicates(pair(19)) == [0, 0]
    assert _near_duplicates(pair(18)) == [0, 1]
    one = "a b c d e f g h"
    assert _near_duplicates([one, one]) == [0, 0]


# --- order of a cell ---------------------------------------------------------------------


def order_setup() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    docs = []
    passages = []
    specs = [
        # name, stream, date, channel
        ("o1", "O", "2026-03-01", "pattern"),
        ("o2", "O", "2026-02-01", "pattern"),
        ("o3", "O", "2025-01-01", "pattern"),
        ("v1", "V", "2026-04-01", "pattern"),
        ("v2", "V", "2026-01-01", "pattern"),
        ("p1", "P", "2025-05-01", "pattern"),
        ("w1", "W", "2026-05-01", "pattern"),
        ("w2", "W", "2026-06-01", "pattern"),
        ("r1", "W", "2024-08-01", "reading"),
        ("r2", "O", "2026-08-01", "reading"),
    ]
    for name, stream, day, channel in specs:
        doc = make_doc(name, stream=stream, day=day)
        docs.append(doc)
        passages.append(passage_row(doc, 0, 250, channel, ["t-01"]))
    return passages, {d["doc_id"]: d for d in docs}


def test_cell_order_puts_channel_2_first_then_streams_in_turn() -> None:
    passages, docs = order_setup()
    by_id = {p["passage_id"]: docs[p["doc_id"]]["title"] for p in passages}
    order = cell_order(passages, docs, "alpha", "t-01")
    names = [by_id[p] for p in order]
    # Channel 2 first, newest first: r2 (2026-08) then r1 (2024-08).
    # Then in turn O, V, P, W with the newest first in each stream.
    assert names == ["r2", "r1", "o1", "v1", "p1", "w2", "o2", "v2", "w1", "o3"]


def test_cell_order_skips_copies_other_items_and_other_candidates() -> None:
    passages, docs = order_setup()
    passages[0]["duplicate_of"] = passages[1]["passage_id"]
    passages[1]["items"] = ["t-03"]
    passages[2]["candidate_id"] = "beta"
    order = cell_order(passages, docs, "alpha", "t-01")
    assert passages[0]["passage_id"] not in order
    assert passages[1]["passage_id"] not in order
    assert passages[2]["passage_id"] not in order
    assert len(order) == 7


def test_core_gaps_months_and_the_72_rule() -> None:
    item = ITEMS[2]  # t-03 has two core clauses A and B
    t0 = date(2027, 1, 2)
    assert months_before(t0) == date(2026, 1, 2)
    assert months_before(date(2028, 2, 29)) == date(2027, 2, 28)
    recent = {"clauses": ["A"], "date": "2026-06-01"}
    old = {"clauses": ["B"], "date": "2025-12-31"}
    assert core_gaps(item, [recent, old], t0) == ["B"]
    assert core_gaps(item, [recent, {"clauses": ["B"], "date": "2026-01-02"}], t0) == []
    assert core_gaps(item, [{"clauses": ["A", "B"], "date": None}], t0) == ["A", "B"]
    assert core_gaps(item, [], t0) == ["A", "B"]
    # A clause that is not core never counts.
    assert core_gaps(ITEMS[0], [{"clauses": ["A"], "date": "2026-06-01"}], t0) == []

    order = [f"p{i}" for i in range(100)]
    assert next_to_screen(order, 0, False) == order[:24]
    assert next_to_screen(order, 24, False) == []
    assert next_to_screen(order, 24, True) == order[24:48]
    assert next_to_screen(order, 48, True) == order[48:72]
    assert next_to_screen(order, 72, True) == []
    assert next_to_screen(order[:30], 24, True) == order[24:30]
    assert next_to_screen(order[:10], 0, True) == order[:10]


def test_weak_cells_are_the_cells_with_a_core_gap() -> None:
    t0 = date(2027, 1, 2)
    statements = {
        core.cell_id("alpha", "t-01"): [{"clauses": ["A"], "date": "2026-06-01"}],
        core.cell_id("alpha", "t-02"): [{"clauses": ["A"], "date": "2024-06-01"}],
    }
    weak = weak_cells(ITEMS, ["beta", "alpha"], statements, t0)
    assert ("alpha", "t-01") not in weak
    assert ("alpha", "t-02") in weak  # only an old statement
    assert ("alpha", "t-03") in weak  # no statement
    assert len(weak) == 5
    assert weak == sorted(weak)


def test_waves_take_24_passages_and_only_the_cells_with_a_gap() -> None:
    t0 = date(2027, 1, 2)
    orders = {
        core.cell_id("alpha", "t-03"): [f"a{i}" for i in range(80)],  # two core clauses
        core.cell_id("beta", "t-03"): [f"b{i}" for i in range(80)],
        core.cell_id("gamma", "t-03"): [f"g{i}" for i in range(30)],
    }
    full = [
        {"clauses": ["A"], "date": "2026-06-01"},
        {"clauses": ["B"], "date": "2026-06-01"},
    ]
    none: dict[str, list[dict[str, Any]]] = {}
    wave1 = wave_pairs(1, orders, ITEMS, none, t0)
    assert len(wave1) == 24 + 24 + 24
    assert ("a0", "t-03") in wave1 and ("a24", "t-03") not in wave1
    # Wave 2: alpha is complete, beta and gamma have no statement.
    statements = {core.cell_id("alpha", "t-03"): full}
    wave2 = wave_pairs(2, orders, ITEMS, statements, t0, screened=wave1)
    assert [p for p, _ in wave2 if p.startswith("a")] == []
    assert sorted(p for p, _ in wave2 if p.startswith("b")) == sorted(
        f"b{i}" for i in range(24, 48)
    )
    assert sorted(p for p, _ in wave2 if p.startswith("g")) == sorted(
        f"g{i}" for i in range(24, 30)
    )
    wave3 = wave_pairs(3, orders, ITEMS, statements, t0, screened=wave1 + wave2)
    assert sorted(p for p, _ in wave3) == sorted(f"b{i}" for i in range(48, 72))
    # A pair that was screened is never given again.
    assert wave_pairs(2, orders, ITEMS, statements, t0, screened=wave2) == []
    assert wave_pairs(4, orders, ITEMS, none, t0) == []


# --- recall ------------------------------------------------------------------------------


def extract_row(doc: str, candidate: str, item: str, start: int, end: int) -> dict[str, Any]:
    return {
        "doc_id": doc,
        "candidate_id": candidate,
        "item_id": item,
        "start_word": start,
        "end_word": end,
        "doc_words": 1000,
    }


def test_recall_needs_the_same_document_item_and_half_of_the_words() -> None:
    doc = make_doc("a")
    passages = [passage_row(doc, 100, 350, "pattern", ["t-01"])]
    extracts = [
        extract_row(doc["doc_id"], "alpha", "t-01", 120, 140),  # inside: found
        extract_row(doc["doc_id"], "alpha", "t-01", 340, 360),  # 10 of 20 words: found
        extract_row(doc["doc_id"], "alpha", "t-01", 341, 361),  # 9 of 20 words: not found
        extract_row(doc["doc_id"], "alpha", "t-03", 120, 140),  # other item: not found
        extract_row("d-other", "alpha", "t-01", 120, 140),  # other document: not found
    ]
    result = recall(extracts, passages)
    assert result["total"] == {"extracts": 5, "found": 2, "recall": 0.4}
    assert result["by_candidate"]["alpha"]["found"] == 2
    assert result["pass"] is False


def test_recall_gate_total_and_candidate_limits() -> None:
    doc = make_doc("a")
    passages = [passage_row(doc, 0, 250, "pattern", ["t-01"])]

    def rows(candidate: str, found: int, missed: int) -> list[dict[str, Any]]:
        hit = [extract_row(doc["doc_id"], candidate, "t-01", 10 + i, 20 + i) for i in range(found)]
        miss = [
            extract_row(doc["doc_id"], candidate, "t-01", 500 + i, 510 + i) for i in range(missed)
        ]
        return hit + miss

    # 9 of 10 in total and a candidate at 0.80: pass.
    good = recall(rows("alpha", 5, 0) + rows("beta", 4, 1), passages)
    assert good["total"]["recall"] == 0.9
    assert good["pass"] is True
    # A candidate with 5 extracts and a recall of 0.60 (below 0.75): stop, even if total is high.
    bad = recall(rows("alpha", 20, 0) + rows("beta", 3, 2), passages)
    assert bad["total"]["recall"] == 0.92
    assert bad["by_candidate"]["beta"]["recall"] == 0.6
    assert bad["pass"] is False
    # A candidate with fewer than 5 extracts is not tested alone.
    few = recall(rows("alpha", 30, 0) + rows("beta", 1, 3), passages)
    assert few["total"]["recall"] > 0.9
    assert few["pass"] is True
    # Total below 0.90: stop.
    assert recall(rows("alpha", 17, 3), passages)["pass"] is False
    # No extract: the gate cannot pass.
    empty = recall([], passages)
    assert empty["total"]["recall"] is None
    assert empty["pass"] is False


def test_text_reader_reads_the_text_file(tmp_path: Path) -> None:
    (tmp_path / "d-1.txt").write_text("un deux", encoding="utf-8")
    assert text_reader(tmp_path)("d-1") == "un deux"
    assert re.fullmatch(r"d-[0-9a-f]{16}", doc_id("u"))
