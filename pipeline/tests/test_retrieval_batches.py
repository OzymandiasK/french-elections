"""Tests of the agent folders and of the checks of their output."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from french_elections.retrieval import batches, core
from french_elections.retrieval.batches import (
    CONTEXT_WORDS,
    READING_WORDS,
    build_guest_batches,
    build_reading_batches,
    build_screening_batches,
    build_speaker_batches,
    check_guests,
    check_live_queries,
    check_screening,
    check_speakers,
    disagreement,
    guest_tasks,
    law_lines,
    live_queries,
    needs_speaker_check,
    official_host,
    read_output,
    recall_documents,
    script_speaker_rows,
    second_screening_pairs,
    speaker_tasks,
)
from french_elections.retrieval.find import doc_id, find_pattern_passages, text_reader
from french_elections.retrieval.mask import identity_words, mask_key

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "find"
IDENTITY = core.load_json(FIXTURES / "identity.json")
ITEMS = core.load_json(FIXTURES / "items.json")
FRAME = core.load_json(FIXTURES / "frame.json")
LEADERS = core.load_json(FIXTURES / "leaders.json")
LAW = law_lines(core.load_json(FIXTURES / "law.json"))
SEED = "fe-retrieval-v1-2027-01-01"
NAMES = {"alpha": "Jean Dupuis", "beta": "Marie Lenoir", "gamma": "Louis Bastide"}
SAID = {
    "alpha": "Jean Dupuis du Mouvement Horizon dit qu'il faut rétablir l'impôt sur la fortune",
    "beta": "Marie Lenoir du Parti du Nord dit qu'il faut sauver l'hôpital public à Valmont",
    "gamma": "Louis Bastide dit que les cotisations patronales doivent baisser, voir https://x.fr/a",
}


def make_corpus(tmp_path: Path, n_filler: int = 400) -> tuple[list[dict[str, Any]], Any]:
    """Return documents (O, V, W for each candidate) and a text reader on the files."""
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    docs = []
    for candidate in sorted(NAMES):
        for stream in ("O", "V", "W"):
            url = f"https://{candidate}.example.org/{stream}"
            doc = {
                "doc_id": doc_id(url),
                "candidate_id": candidate,
                "stream": stream,
                "group": {"O": FRAME_HOST[candidate], "V": "public", "W": "left"}[stream],
                "url": url,
                "title": f"Entretien avec {NAMES[candidate]}",
                "date": "2026-03-01",
                "type": "video" if stream == "V" else "page",
                "taken": True,
            }
            words = [f"{candidate}{stream}{i}" for i in range(n_filler)]
            words[200:200] = SAID[candidate].split()
            (text_dir / f"{doc['doc_id']}.txt").write_text(" ".join(words), encoding="utf-8")
            docs.append(doc)
    return docs, text_reader(text_dir)


FRAME_HOST = {"alpha": "mouvement-horizon.fr", "beta": "marielenoir.fr", "gamma": "bastide2027.fr"}


def tree(folder: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
    }


def assert_blind(folder: Path) -> None:
    """No identity word, no link and no name of a candidate in any file of the folder."""
    words = [w for w in identity_words(IDENTITY) if len(w) > 3] + list(NAMES.values())
    for path in folder.rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8").lower()
            assert "http" not in text and "www." not in text, path
            assert not any(w.lower() in text for w in words), (path, text[:200])


# --- channel 2 and recall folders ----------------------------------------------------------


def test_reading_folder_holds_only_masked_documents(tmp_path: Path) -> None:
    docs, text_of = make_corpus(tmp_path)
    out = tmp_path / "agents"
    manifest = build_reading_batches(out, docs, text_of, IDENTITY, ITEMS, SEED)
    assert READING_WORDS == 25_000
    assert [m["batch"] for m in manifest] == ["read-001"]
    assert manifest[0]["docs"] == 9
    files = sorted(p.name for p in (out / "read-001").iterdir())
    keys = sorted(mask_key(SEED, d["doc_id"]) + ".txt" for d in docs)
    assert files == sorted(["INSTRUCTION.md", "items.json", *keys])
    items = json.loads((out / "read-001" / "items.json").read_text(encoding="utf-8"))
    assert [set(i) for i in items] == [{"item_id", "statement_fr"}] * 3
    assert_blind(out)
    masked = (out / "read-001" / f"{mask_key(SEED, docs[0]['doc_id'])}.txt").read_text()
    assert "[CANDIDAT] du [PARTI] dit" in masked
    assert "[LIEN]" not in masked  # alpha has no link
    instruction = (out / "read-001" / "INSTRUCTION.md").read_text(encoding="utf-8")
    assert "Do not write a direction" in instruction


def test_reading_batches_never_cut_a_document_and_follow_the_seeded_order(tmp_path: Path) -> None:
    docs, text_of = make_corpus(tmp_path)
    manifest = build_reading_batches(
        tmp_path / "a", docs, text_of, IDENTITY, ITEMS, SEED, max_words=1000
    )
    assert [m["docs"] for m in manifest] == [2, 2, 2, 2, 1]  # a document has about 400 words
    assert sum(m["words"] for m in manifest) > 3000
    # Same seed and same input: the same bytes. Another seed: another order.
    build_reading_batches(tmp_path / "b", docs, text_of, IDENTITY, ITEMS, SEED, max_words=1000)
    assert tree(tmp_path / "a") == tree(tmp_path / "b")
    other = build_reading_batches(
        tmp_path / "c", docs, text_of, IDENTITY, ITEMS, SEED + "x", max_words=1000
    )
    assert [m["docs"] for m in other] and tree(tmp_path / "a") != tree(tmp_path / "c")
    # A document larger than the limit gets its own batch.
    big = build_reading_batches(tmp_path / "d", docs, text_of, IDENTITY, ITEMS, SEED, max_words=10)
    assert [m["docs"] for m in big] == [1] * 9
    # The batches mix the candidates.
    first = sorted(p.name for p in (tmp_path / "a" / "read-001").glob("m-*.txt"))
    assert len(first) == 2


def test_reading_domain_filter_limits_the_items(tmp_path: Path) -> None:
    docs, text_of = make_corpus(tmp_path)
    build_reading_batches(tmp_path / "a", docs, text_of, IDENTITY, ITEMS, SEED, domains=["health"])
    items = json.loads((tmp_path / "a" / "read-001" / "items.json").read_text(encoding="utf-8"))
    assert [i["item_id"] for i in items] == ["t-03"]


def test_recall_documents_choose_2_o_2_v_and_1_p_or_w(tmp_path: Path) -> None:
    docs = []
    for candidate in ("alpha", "beta"):
        for stream, n in (("O", 5), ("V", 4), ("P", 3), ("W", 3)):
            for i in range(n):
                docs.append(
                    {
                        "doc_id": f"{candidate}-{stream}{i}",
                        "candidate_id": candidate,
                        "stream": stream,
                        "taken": True,
                    }
                )
    docs.append({"doc_id": "rejected", "candidate_id": "alpha", "stream": "O", "taken": False})
    chosen = recall_documents(docs, SEED)
    assert len(chosen) == 10
    assert "rejected" not in chosen
    by_stream = Counter((d.split("-")[0], d.split("-")[1][0]) for d in chosen)
    for candidate in ("alpha", "beta"):
        assert by_stream[(candidate, "O")] == 2
        assert by_stream[(candidate, "V")] == 2
        assert by_stream[(candidate, "P")] + by_stream[(candidate, "W")] == 1
    assert chosen == recall_documents(list(reversed(docs)), SEED)
    assert chosen != recall_documents(docs, SEED + "x")
    second = recall_documents(docs, SEED, exclude=chosen)
    assert not set(second) & set(chosen)
    assert len(second) == 10
    # A candidate with fewer documents gets fewer.
    few = [d for d in docs if d["candidate_id"] == "alpha" and d["stream"] != "V"]
    assert len(recall_documents(few, SEED)) == 3


# --- guest check -------------------------------------------------------------------------


def guest_setup(tmp_path: Path) -> list[dict[str, Any]]:
    docs, text_of = make_corpus(tmp_path)
    descriptions = {d["doc_id"]: f"Description de {NAMES[d['candidate_id']]}" for d in docs}
    return guest_tasks(docs, NAMES, descriptions, text_of)


def test_guest_tasks_and_folder(tmp_path: Path) -> None:
    tasks = guest_setup(tmp_path)
    assert len(tasks) == 3  # only the videos
    assert set(tasks[0]) == {"doc_id", "candidate_name", "title", "description", "captions"}
    assert len(tasks[0]["captions"].split()) == 300
    names = build_guest_batches(tmp_path / "g", tasks)
    assert names == ["guest-001"]
    assert sorted(p.name for p in (tmp_path / "g" / "guest-001").iterdir()) == [
        "INSTRUCTION.md",
        "tasks.jsonl",
    ]
    # The guest checker sees names, but not the address of the video.
    assert "example.org" not in (tmp_path / "g" / "guest-001" / "tasks.jsonl").read_text()


def test_guest_check_refuses_bad_lines(tmp_path: Path) -> None:
    tasks = guest_setup(tmp_path)
    a, b, c = (t["doc_id"] for t in tasks)
    good = {
        "doc_id": a,
        "decision": "guest",
        "proof": "ENTRETIEN avec  Jean Dupuis",
        "banner_used": False,
    }
    lines: list[Any] = [
        good,
        good,
        {**good, "doc_id": b, "decision": "maybe"},
        {**good, "doc_id": b, "proof": "words that are not in the text"},
        {**good, "doc_id": b, "proof": "  "},
        {**good, "doc_id": "d-unknown"},
        {"doc_id": b, "decision": "guest"},
        "text",
        {**good, "doc_id": c, "proof": "name read on the banner", "banner_used": True},
    ]
    out = tmp_path / "guests.jsonl"
    rejects = check_guests(lines, tasks, "claude", out)
    assert Counter(r["reason"] for r in rejects) == {
        "duplicate": 1,
        "bad_decision": 1,
        "bad_proof": 2,
        "unknown_doc": 1,
        "bad_line": 2,
        "missing": 1,
    }
    rows = list(core.read_jsonl(out))
    assert [r["doc_id"] for r in rows] == sorted([a, c])
    assert {r["checker"] for r in rows} == {"claude"}


# --- speaker check -----------------------------------------------------------------------


def speaker_setup(tmp_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], Any]:
    docs, text_of = make_corpus(tmp_path)
    passages = find_pattern_passages(docs, text_of, ITEMS)
    return docs, passages, text_of


def test_speaker_tasks_have_context_for_videos_only_and_no_item(tmp_path: Path) -> None:
    docs, passages, text_of = speaker_setup(tmp_path)
    docs_by_id = {d["doc_id"]: d for d in docs}
    tasks = speaker_tasks(passages, docs_by_id, NAMES, text_of, SEED, ITEMS)
    assert len(tasks) == 6  # V and W of three candidates
    assert all(
        set(t) == {"passage_id", "candidate_name", "title", "before", "text", "after"}
        for t in tasks
    )
    streams = {p["passage_id"]: docs_by_id[p["doc_id"]]["stream"] for p in passages}
    for t in tasks:
        if streams[t["passage_id"]] == "V":
            assert len(t["before"].split()) <= CONTEXT_WORDS and t["before"]
            assert 0 < len(t["after"].split()) <= CONTEXT_WORDS
        else:
            assert t["before"] == t["after"] == ""
    assert "t-01" not in json.dumps(tasks)
    assert [t["passage_id"] for t in tasks] == core.seeded_order(
        SEED, [t["passage_id"] for t in tasks]
    )
    only_health = speaker_tasks(passages, docs_by_id, NAMES, text_of, SEED, ITEMS, ["health"])
    assert len(only_health) == 2  # only beta has the word "hôpital"
    build_speaker_batches(tmp_path / "s", tasks)
    assert (tmp_path / "s" / "speaker-001" / "tasks.jsonl").exists()


def test_speaker_check_refuses_bad_lines_and_adds_script_rows(tmp_path: Path) -> None:
    docs, passages, text_of = speaker_setup(tmp_path)
    docs_by_id = {d["doc_id"]: d for d in docs}
    tasks = speaker_tasks(passages, docs_by_id, NAMES, text_of, SEED, ITEMS)
    by_id = {t["passage_id"]: t for t in tasks}
    context_id = next(t["passage_id"] for t in tasks if t["after"])
    one, two, three = [t["passage_id"] for t in tasks if t["passage_id"] != context_id][:3]
    ok = {"passage_id": one, "level": "S1", "code": "OK", "proof": by_id[one]["title"]}
    context = {
        "passage_id": context_id,
        "level": "none",
        "code": "R1_not_candidate",
        "proof": by_id[context_id]["after"][:40],
    }
    lines: list[Any] = [
        ok,
        {**ok, "passage_id": two, "level": "S2"},
        {**ok, "passage_id": two, "code": "R1_not_candidate"},
        {**ok, "passage_id": two, "level": "none", "code": "OK"},
        {**ok, "passage_id": two, "level": "none", "code": "R4_speaker_unclear", "proof": "zzzz"},
        context,
        {**ok, "passage_id": "p-unknown"},
        ok,
        {"passage_id": three},
    ]
    script = [
        {"passage_id": "p-script", "level": "S2", "code": "OK", "proof": "p", "checker": "script"}
    ]
    out = tmp_path / "speakers.jsonl"
    rejects = check_speakers(lines, tasks, "claude", script, out)
    reasons = Counter(r["reason"] for r in rejects)
    assert reasons["bad_level_or_code"] == 3
    assert reasons["bad_proof"] == 1
    assert reasons["duplicate"] == 1
    assert reasons["unknown_passage"] == 1
    assert reasons["bad_line"] == 1
    assert reasons["missing"] == 4
    rows = list(core.read_jsonl(out))
    assert [r["passage_id"] for r in rows] == sorted([one, context_id, "p-script"])
    assert [r["checker"] for r in rows if r["passage_id"] == "p-script"] == ["script"]


def test_script_speaker_rows_use_host_roles_and_leader_dates() -> None:
    def doc(name: str, stream: str, candidate: str, host: str, day: str | None) -> dict[str, Any]:
        return {
            "doc_id": name,
            "candidate_id": candidate,
            "stream": stream,
            "group": host,
            "date": day,
        }

    docs = [
        doc("d1", "P", "alpha", "an", "2025-01-01"),
        doc("d2", "O", "alpha", "jeandupuis2027.fr", "2026-06-01"),  # campaign host: S2
        doc("d3", "O", "alpha", "mouvement-horizon.fr", "2025-06-01"),  # party, president: S3
        doc("d4", "O", "alpha", "mouvement-horizon.fr", "2026-06-01"),  # party, no role: none
        doc("d5", "O", "beta", "parti-du-nord.fr", "2026-06-01"),  # open end: S3
        doc("d6", "O", "beta", "parti-du-nord.fr", "2025-02-01"),  # before the role: none
        doc("d7", "O", "beta", "parti-du-nord.fr", None),  # no date: none
        doc("d8", "O", "gamma", "unknown.example.org", "2026-01-01"),  # no role: unclear
        doc("d9", "V", "gamma", "public", "2026-01-01"),  # not for the script
    ]
    passages = [
        {"passage_id": f"p-{d['doc_id']}", "doc_id": d["doc_id"], "candidate_id": d["candidate_id"]}
        for d in docs
    ]
    rows = script_speaker_rows(passages, {d["doc_id"]: d for d in docs}, FRAME, LEADERS)
    got = {r["passage_id"]: (r["level"], r["code"]) for r in rows}
    assert got == {
        "p-d1": ("S1", "OK"),
        "p-d2": ("S2", "OK"),
        "p-d3": ("S3", "OK"),
        "p-d4": ("none", "R1_not_candidate"),
        "p-d5": ("S3", "OK"),
        "p-d6": ("none", "R1_not_candidate"),
        "p-d7": ("none", "R1_not_candidate"),
        "p-d8": ("none", "R4_speaker_unclear"),
    }
    assert {r["checker"] for r in rows} == {"script"}


def test_live_pages_follow_the_rule_of_their_query() -> None:
    l1 = {
        "doc_id": "l1",
        "candidate_id": "alpha",
        "stream": "L",
        "group": "L1",
        "url": "https://www.jeandupuis2027.fr/a",
        "date": "2026-06-01",
    }
    l2 = {
        "doc_id": "l2",
        "candidate_id": "alpha",
        "stream": "L",
        "group": "L2",
        "url": "https://www.publicsenat.fr/b",
        "date": "2026-06-01",
    }
    assert official_host(l1) == "jeandupuis2027.fr"
    assert official_host(l2) == ""
    assert not needs_speaker_check(l1)
    assert needs_speaker_check(l2)
    passages = [
        {"passage_id": f"p-{d['doc_id']}", "doc_id": d["doc_id"], "candidate_id": "alpha"}
        for d in (l1, l2)
    ]
    rows = script_speaker_rows(passages, {"l1": l1, "l2": l2}, FRAME, LEADERS)
    assert [(r["passage_id"], r["level"]) for r in rows] == [("p-l1", "S2")]


# --- screening ---------------------------------------------------------------------------


def screening_setup(tmp_path: Path) -> tuple[list[dict[str, Any]], Any, list[tuple[str, str]]]:
    docs, text_of = make_corpus(tmp_path)
    passages = find_pattern_passages(docs, text_of, ITEMS)
    pairs = [(p["passage_id"], i) for p in passages for i in p["items"]]
    return passages, text_of, pairs


def test_screening_folders(tmp_path: Path) -> None:
    passages, text_of, pairs = screening_setup(tmp_path)
    out = tmp_path / "agents"
    tasks = build_screening_batches(out, pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED)
    assert len(pairs) == 9  # one item for each of 9 documents
    assert sorted(p.name for p in out.iterdir()) == ["screen-economy_tax-001", "screen-health-001"]
    folder = out / "screen-economy_tax-001"
    assert sorted(p.name for p in folder.iterdir()) == [
        "INSTRUCTION.md",
        "items.json",
        "passages.jsonl",
    ]
    items = json.loads((folder / "items.json").read_text(encoding="utf-8"))
    assert [i["item_id"] for i in items] == ["t-01", "t-02"]
    assert items[0]["law_fr"] == LAW["t-01"]
    assert items[0]["clauses"][0] == {"id": "A", "text_fr": "rétablir un impôt sur la fortune"}
    lines = list(core.read_jsonl(folder / "passages.jsonl"))
    assert {tuple(sorted(r)) for r in lines} == {("item_ids", "mask_key", "text")}
    assert len(lines) == 6
    instruction = (folder / "INSTRUCTION.md").read_text(encoding="utf-8")
    for code in ("R1_not_candidate", "R2_off_clause", "R5_paraphrase", "R7_past_only", "OK"):
        assert code in instruction
    assert "law in force" in instruction
    assert_blind(out)
    assert len(tasks) == 9 and all(t["mask_key"].startswith("m-") for t in tasks)
    # The order mixes the candidates: it is the seeded order of the passage ids.
    ids = [t["passage_id"] for t in tasks if t["batch"] == "screen-economy_tax-001"]
    assert ids == core.seeded_order(SEED, ids)
    # Two runs give the same bytes.
    build_screening_batches(
        tmp_path / "again", pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED
    )
    assert tree(out) == tree(tmp_path / "again")


def test_screening_batch_size_and_domain_filter(tmp_path: Path) -> None:
    passages, text_of, pairs = screening_setup(tmp_path)
    tasks = build_screening_batches(
        tmp_path / "a", pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED, per_batch=2
    )
    assert Counter(t["batch"] for t in tasks) == {
        "screen-economy_tax-001": 2,
        "screen-economy_tax-002": 2,
        "screen-economy_tax-003": 2,
        "screen-health-001": 2,
        "screen-health-002": 1,
    }
    only = build_screening_batches(
        tmp_path / "b", pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED, domains=["health"]
    )
    assert {t["batch"] for t in only} == {"screen-health-001"}
    assert sorted(p.name for p in (tmp_path / "b").iterdir()) == ["screen-health-001"]


def screening_lines(
    tasks: list[dict[str, Any]], items: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    lines = []
    for t in tasks:
        for item_id in t["item_ids"]:
            lines.append(
                {
                    "mask_key": t["mask_key"],
                    "item_id": item_id,
                    "clauses": ["A"],
                    "flags": [],
                    "extract": " ".join(t["text"].split()[198:208]),
                    "code": "OK",
                    "claim": None,
                }
            )
    return lines


def test_screening_check_refuses_bad_lines(tmp_path: Path) -> None:
    passages, text_of, pairs = screening_setup(tmp_path)
    tasks = build_screening_batches(
        tmp_path / "a", pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED
    )
    lines = screening_lines(tasks, ITEMS)
    first = lines[0]
    bad: list[Any] = [
        {**lines[1], "code": "R8_duplicate"},
        {**lines[2], "flags": ["irony"]},
        {**lines[3], "clauses": ["Z"]},
        {**lines[4], "claim": "a claim"},
        {**lines[5], "extract": "words that the passage does not hold"},
        {**lines[6], "extract": None},
        {**lines[7], "clauses": []},
        {**lines[8], "item_id": "t-03" if lines[8]["item_id"] != "t-03" else "t-01"},
        {k: v for k, v in lines[0].items() if k != "extract"},
        "text",
        first,
    ]
    out = tmp_path / "screening.jsonl"
    rejects = check_screening([first, *bad], tasks, ITEMS, "gemini", out)
    reasons = Counter(r["reason"] for r in rejects)
    assert reasons["bad_code"] == 1
    assert reasons["bad_flag"] == 1
    assert reasons["bad_clause"] == 1
    assert reasons["bad_line"] == 3  # claim, no extract field, text
    assert reasons["extract_not_exact"] == 1
    assert reasons["ok_needs_extract_and_clause"] == 2
    assert reasons["unknown_passage_or_item"] == 1
    assert reasons["duplicate"] == 1
    rows = list(core.read_jsonl(out))
    assert len(rows) == 1
    assert rows[0]["screener"] == "gemini" and rows[0]["claim"] is None
    assert reasons["missing"] == 8


def test_screening_check_accepts_a_copy_after_normalisation_and_a_null_extract(
    tmp_path: Path,
) -> None:
    passages, text_of, pairs = screening_setup(tmp_path)
    tasks = build_screening_batches(
        tmp_path / "a", pairs, passages, text_of, IDENTITY, ITEMS, LAW, SEED
    )
    lines = screening_lines(tasks, ITEMS)
    lines[0]["extract"] = lines[0]["extract"].upper().replace(" ", "   ")
    lines[1].update(code="R2_off_clause", extract=None, clauses=[])
    out = tmp_path / "screening.jsonl"
    rejects = check_screening(lines, tasks, ITEMS, "gemini", out)
    assert rejects == []
    rows = list(core.read_jsonl(out))
    assert len(rows) == 9
    assert rows == sorted(rows, key=lambda r: (r["mask_key"], r["item_id"]))


def first_screening(seed: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Alpha has 20 accepted and 10 rejected lines. Beta has 30 rejected lines."""
    passages = []
    rows = []
    for c in ("alpha", "beta"):
        for i in range(30):
            pid = f"p-{c}{i:02d}"
            passages.append({"passage_id": pid, "candidate_id": c})
            ok = c == "alpha" and i < 20
            code = "OK" if ok else "R2_off_clause"
            rows.append({"mask_key": mask_key(seed, pid), "item_id": "t-01", "code": code})
    return passages, rows


def test_second_screening_sample_is_seeded_stable_and_complete() -> None:
    passages, rows = first_screening(SEED)
    pairs = second_screening_pairs(rows, passages, SEED)
    assert pairs == second_screening_pairs(list(reversed(rows)), passages, SEED)
    other_passages, other_rows = first_screening(SEED + "x")
    assert pairs != second_screening_pairs(other_rows, other_passages, SEED + "x")
    accepted = [p for p in pairs if p[0].startswith("p-alpha") and int(p[0][7:]) < 20]
    rejected_alpha = [p for p in pairs if p[0].startswith("p-alpha") and int(p[0][7:]) >= 20]
    rejected_beta = [p for p in pairs if p[0].startswith("p-beta")]
    assert len(accepted) == 2  # 10% of 20
    assert len(rejected_alpha) <= 4  # 10% of 40 rejected lines is 4, and beta has all of its 30
    assert len(rejected_beta) == 30  # all rejected lines of the cell without a statement
    assert pairs == sorted(pairs)
    # The result has only the pairs: no first result goes to the agent.
    assert all(isinstance(p, tuple) and len(p) == 2 for p in pairs)


def test_disagreement_by_total_domain_and_candidate() -> None:
    passages = [
        {"passage_id": f"p-{i}", "candidate_id": "alpha" if i < 10 else "beta"} for i in range(20)
    ]
    first, second = [], []
    for i in range(20):
        item = "t-01" if i % 2 == 0 else "t-03"  # economy_tax and health
        key = mask_key(SEED, f"p-{i}")
        first.append({"mask_key": key, "item_id": item, "code": "OK"})
        # Differences: 3 of 10 for alpha (all health, 3 of 5), none for beta.
        differ = i in (1, 3, 5)
        second.append({"mask_key": key, "item_id": item, "code": "R3_context" if differ else "OK"})
    result = disagreement(first, second, passages, ITEMS, SEED)
    groups = result["groups"]
    assert groups["total"] == {"cases": 20, "differences": 3, "rate": 0.15}
    assert groups["domain:health"] == {"cases": 10, "differences": 3, "rate": 0.3}
    assert groups["domain:economy_tax"]["differences"] == 0
    assert groups["candidate:alpha"]["differences"] == 3
    assert groups["candidate:beta"]["rate"] == 0.0
    assert result["flagged"] == ["candidate:alpha", "domain:health", "total"]


def test_disagreement_needs_5_cases_and_more_than_5_percent() -> None:
    passages = [{"passage_id": f"p-{i}", "candidate_id": "alpha"} for i in range(40)]
    first = [
        {"mask_key": mask_key(SEED, f"p-{i}"), "item_id": "t-01", "code": "OK"} for i in range(40)
    ]

    def second(differences: int, cases: int) -> list[dict[str, Any]]:
        return [
            {
                "mask_key": mask_key(SEED, f"p-{i}"),
                "item_id": "t-01",
                "code": "R3_context" if i < differences else "OK",
            }
            for i in range(cases)
        ]

    assert disagreement(first, second(1, 4), passages, ITEMS, SEED)["flagged"] == []  # 4 cases
    assert disagreement(first, second(1, 20), passages, ITEMS, SEED)["flagged"] == []  # exactly 5%
    assert "total" in disagreement(first, second(2, 20), passages, ITEMS, SEED)["flagged"]


# --- live queries ------------------------------------------------------------------------


def test_live_queries_have_the_exact_texts() -> None:
    rows = live_queries([("beta", "t-03"), ("alpha", "t-01")], FRAME, ITEMS)
    assert [(r["candidate_id"], r["item_id"], r["nr"]) for r in rows] == [
        ("alpha", "t-01", "L1"),
        ("alpha", "t-01", "L2"),
        ("alpha", "t-01", "L3"),
        ("beta", "t-03", "L1"),
        ("beta", "t-03", "L2"),
        ("beta", "t-03", "L3"),
    ]
    assert [r["query"] for r in rows[:3]] == [
        "Jean Dupuis impôt sur la fortune",
        '"Jean Dupuis" impôt sur la fortune',
        "Jean Dupuis impôt sur la fortune",
    ]
    assert [r["tool"] for r in rows[:3]] == ["web_search", "web_search", "yt_search"]
    assert rows[0]["hosts"] == ["jeandupuis2027.fr", "mouvement-horizon.fr"]
    assert rows[1]["hosts"] == ["lcp.fr", "publicsenat.fr"]
    assert rows[2]["hosts"] is None


def agent_line(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "candidate_id": row["candidate_id"],
        "stream": "L",
        "outlet": row["nr"],
        "tool": row["tool"],
        "query": row["query"],
        "n_results": 5,
        "http_code": 200,
    }


def test_live_query_check_refuses_other_texts(tmp_path: Path) -> None:
    expected = live_queries([("alpha", "t-01")], FRAME, ITEMS)
    lines = [agent_line(r) for r in expected]
    out = tmp_path / "queries_live.jsonl"
    assert check_live_queries(lines, expected, out) == []
    assert len(list(core.read_jsonl(out))) == 3
    changed = [{**lines[0], "query": "Jean Dupuis impôt fortune"}, *lines[1:]]
    rejects = check_live_queries(changed, expected, out)
    assert Counter(r["reason"] for r in rejects) == {"unexpected_query": 1, "missing": 1}
    # The quotes of L2 matter.
    no_quote = [lines[0], {**lines[1], "query": lines[1]["query"].replace('"', "")}, lines[2]]
    assert {r["reason"] for r in check_live_queries(no_quote, expected, out)} == {
        "unexpected_query",
        "missing",
    }
    # An extra line, a repeated line and a line without a field.
    extra = [*lines, lines[0], {"candidate_id": "alpha"}, "text"]
    rejects = check_live_queries(extra, expected, out)
    assert Counter(r["reason"] for r in rejects) == {"unexpected_query": 1, "bad_line": 2}
    # A query for another candidate is not accepted.
    assert check_live_queries([{**lines[0], "candidate_id": "beta"}], expected, out)


def test_read_output_keeps_a_line_that_is_not_json(tmp_path: Path) -> None:
    (tmp_path / "output.jsonl").write_text('{"a": 1}\nnot json\n\n[1]\n', encoding="utf-8")
    assert read_output(tmp_path) == [{"a": 1}, "not json", [1]]


def test_build_refuses_a_folder_that_holds_an_identity_word(tmp_path: Path) -> None:
    docs, text_of = make_corpus(tmp_path)
    broken = {"candidates": {**IDENTITY["candidates"]}}
    # The mask knows the table, so a word that the mask cannot catch is an error of the build.
    # An identity word that is part of the instruction text shows this: use a name in an item.
    items = [{**ITEMS[0], "statement_fr": "Jean Dupuis veut un impôt."}, *ITEMS[1:]]
    with pytest.raises(ValueError):
        build_reading_batches(tmp_path / "x", docs, text_of, broken, items, SEED)


def test_speaker_repeat_uses_its_own_folder_names(tmp_path: Path) -> None:
    tasks = [{"passage_id": f"p-{n}", "text": "t"} for n in range(3)]
    names = build_speaker_batches(tmp_path, tasks, prefix="speaker-r1")
    assert names == ["speaker-r1-001"]
    assert (tmp_path / "speaker-r1-001" / "INSTRUCTION.md").is_file()


def _row(key: str, item: str, code: str, screener: str = "a") -> dict:
    return {"mask_key": key, "item_id": item, "code": code, "screener": screener}


def test_full_second_pairs_take_only_the_stream_and_skip_done_pairs() -> None:
    passages = [
        {"passage_id": "p1", "doc_id": "d1"},
        {"passage_id": "p2", "doc_id": "d2"},
    ]
    k1, k2 = mask_key("s", "p1"), mask_key("s", "p2")
    first = [_row(k1, "q1", "OK"), _row(k1, "q2", "R2_off_clause"), _row(k2, "q1", "OK")]
    second = [_row(k1, "q1", "OK")]
    pairs = batches.full_second_pairs(first, second, passages, {"d1": "O", "d2": "W"}, ["O"], "s")
    assert pairs == [("p1", "q2")]


def test_tiebreak_and_majority_of_three() -> None:
    passages = [{"passage_id": "p1", "doc_id": "d1"}]
    k = mask_key("s", "p1")
    first = [_row(k, "q1", "OK"), _row(k, "q2", "R2_off_clause"), _row(k, "q3", "OK")]
    second = [
        _row(k, "q1", "R2_off_clause", "b"),  # disagree: the third says OK, first stays
        _row(k, "q2", "OK", "b"),  # disagree: the third says OK, second is kept
        _row(k, "q3", "OK", "b"),  # agree
    ]
    assert batches.tiebreak_pairs(first, second, passages, "s") == [("p1", "q1"), ("p1", "q2")]
    third = [_row(k, "q1", "OK", "c"), _row(k, "q2", "OK", "c")]
    rows, report = batches.resolve_screening(first, second, third)
    assert [(r["item_id"], r["code"], r["screener"]) for r in rows] == [
        ("q1", "OK", "a"),
        ("q2", "OK", "b"),
        ("q3", "OK", "a"),
    ]
    assert report == {
        "pairs": 3,
        "with_second": 3,
        "disagree": 2,
        "second_kept": 1,
        "no_third": 0,
        "rate": 0.6667,
    }
    rows, report = batches.resolve_screening(first, second, [])
    assert report["no_third"] == 2 and rows[1]["code"] == "R2_off_clause"  # first line stays


def test_final_screening_prefers_the_resolved_file(tmp_path) -> None:
    assert core.final_screening(tmp_path) == "screening.jsonl"
    (tmp_path / "screening_resolved.jsonl").write_text("", encoding="utf-8")
    assert core.final_screening(tmp_path) == "screening_resolved.jsonl"


def test_keep_cells_keeps_only_the_cells_of_the_live_queries() -> None:
    passages = [
        {"passage_id": "p1", "candidate_id": "attal"},
        {"passage_id": "p2", "candidate_id": "riner"},
    ]
    queries = [{"candidate_id": "attal", "item_id": "q-core-01", "nr": "L1"}]
    pairs = [("p1", "q-core-01"), ("p1", "q-core-02"), ("p2", "q-core-01")]
    assert batches.keep_cells(pairs, passages, queries) == [("p1", "q-core-01")]
