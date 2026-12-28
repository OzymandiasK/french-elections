"""Offline tests for claims_v1 marks and pool (Package 1)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from french_elections.claims_v1 import marks
from french_elections.claims_v1.marks import (
    MARK_BATCH_SIZE,
    build_mark_batches,
    check_marks,
    marks_disagreement,
)
from french_elections.claims_v1.pool import (
    MAX_CLAIMS_TOTAL,
    build_pool,
)
from french_elections.retrieval import core, mask

FIXTURES = Path(__file__).parent / "fixtures" / "retrieval" / "find"
IDENTITY_PATH = FIXTURES / "identity.json"
ITEMS_PATH = FIXTURES / "items.json"
SEED = "fe-retrieval-v1-2026-12-20"
T0 = datetime(2026, 12, 20, tzinfo=core.PARIS)


def _write_codebook(path: Path, extra_domains: int = 0) -> Path:
    items = list(core.load_json(ITEMS_PATH))
    for i in range(extra_domains):
        items.append(
            {
                "id": f"x-{i:03d}",
                "domain": f"domain_{i:03d}",
                "statement_fr": f"Mesure {i}.",
                "clauses": [{"id": "A", "kind": "independent", "core": True, "text_fr": "mesure"}],
                "find_regex": "mesure",
                "live_query_fr": "mesure",
            }
        )
    core.write_json(path, {"items": items})
    return path


def _setup_run(
    tmp_path: Path,
    *,
    docs: list[dict[str, Any]],
    passages: list[dict[str, Any]],
    speakers: list[dict[str, Any]],
    screening: list[dict[str, Any]],
    gates_rows: list[dict[str, Any]] | None = None,
    texts: dict[str, str] | None = None,
    captions: dict[str, list[list[Any]]] | None = None,
) -> Path:
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    text_dir = run_dir / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    for doc_id, body in (texts or {}).items():
        (text_dir / f"{doc_id}.txt").write_text(body, encoding="utf-8")
    for doc_id, segs in (captions or {}).items():
        (text_dir / f"{doc_id}.json").write_text(json.dumps(segs), encoding="utf-8")

    core.write_json(run_dir / "run.json", {"t0": T0.isoformat(), "seed": SEED})
    core.lock(run_dir, "run.json")

    files: list[tuple[str, list[dict[str, Any]]]] = [
        ("documents.jsonl", docs),
        ("documents_live.jsonl", []),
        ("passages.jsonl", passages),
        ("speakers.jsonl", speakers),
        ("screening.jsonl", screening),
    ]
    if gates_rows is not None:
        files.append(("gates.jsonl", gates_rows))
    for name, rows in files:
        core.write_jsonl(run_dir / name, rows)
        core.lock(run_dir, name)
    return run_dir


def _doc(
    doc_id: str,
    candidate_id: str,
    stream: str = "O",
    url: str | None = None,
    day: str | None = "2026-06-01",
    video_id: str | None = None,
) -> dict[str, Any]:
    return {
        "doc_id": doc_id,
        "candidate_id": candidate_id,
        "stream": stream,
        "group": "g",
        "url": url or f"https://example.org/{doc_id}",
        "title": "Titre",
        "date": day,
        "date_basis": "published",
        "date_estimated": False,
        "type": "video" if stream == "V" else "page",
        "taken": True,
        "code": "OK",
        "video_id": video_id,
    }


def _screen(
    pid: str, item_id: str, extract: str, code: str = "OK", seed: str = SEED
) -> dict[str, Any]:
    return {
        "mask_key": mask.mask_key(seed, pid),
        "item_id": item_id,
        "clauses": ["A"],
        "flags": [],
        "extract": extract,
        "code": code,
        "claim": None,
        "screener": "s1",
    }


def _answers_file(path: Path, custom_id: str, rows: list[dict[str, Any]]) -> Path:
    body = "```jsonl\n" + "\n".join(core.canonical_json(r) for r in rows) + "\n```\n"
    core.write_jsonl(path, [{"custom_id": custom_id, "type": "succeeded", "text": body}])
    return path


# --- marks.py tests -----------------------------------------------------------------------


def test_mark_batches_filters_masks_splits_and_is_deterministic(tmp_path: Path) -> None:
    docs = [_doc("d1", "alpha"), _doc("d2", "beta"), _doc("d3", "gamma")]
    passages = [
        {"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01", "t-02"]},
        {"passage_id": "p2", "doc_id": "d2", "candidate_id": "beta", "items": ["t-01"]},
        {"passage_id": "p3", "doc_id": "d3", "candidate_id": "gamma", "items": ["t-03"]},
        {"passage_id": "p4", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]},
    ]
    speakers = [
        {"passage_id": "p1", "level": "S1", "code": "OK"},
        {"passage_id": "p2", "level": "S2", "code": "OK"},
        {"passage_id": "p3", "level": "S3", "code": "OK"},  # excluded
        {"passage_id": "p4", "level": "S1", "code": "OK"},
    ]
    screening = [
        _screen("p1", "t-01", "Jean Dupuis veut taxer à 5% voir https://x.fr/a."),
        _screen("p1", "t-02", "Mouvement Horizon réduira la dette de 10 milliards."),
        _screen("p2", "t-01", "Marie Lenoir augmentera l'ISF de 2 milliards."),
        _screen("p3", "t-03", "Louis Bastide veut plus de lits."),  # S3 excluded
        _screen("p4", "t-01", "Texte rejeté.", code="R2_off_clause"),  # non-OK excluded
    ]
    run_dir = _setup_run(
        tmp_path, docs=docs, passages=passages, speakers=speakers, screening=screening
    )
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"

    tasks_a = build_mark_batches(run_dir, out_a, identity_path=IDENTITY_PATH)
    tasks_b = build_mark_batches(run_dir, out_b, identity_path=IDENTITY_PATH)

    assert len(tasks_a) == 3
    assert tasks_a == tasks_b
    expected_keys = {
        mask.mask_key(SEED, "p1|t-01"),
        mask.mask_key(SEED, "p1|t-02"),
        mask.mask_key(SEED, "p2|t-01"),
    }
    assert {t["mask_key"] for t in tasks_a} == expected_keys
    assert [t["mask_key"] for t in tasks_a] == core.seeded_order(SEED, expected_keys)

    folder = out_a / "mark-001"
    assert sorted(p.name for p in folder.iterdir()) == ["INSTRUCTION.md", "extracts.jsonl"]
    instruction = (folder / "INSTRUCTION.md").read_text(encoding="utf-8")
    assert "Does the extract state a fact, a cause or a number?" in instruction
    assert "Can a published source measure or test this sentence?" in instruction
    assert "no" in instruction.lower()

    lines = list(core.read_jsonl(folder / "extracts.jsonl"))
    assert len(lines) == 3
    assert all(set(r) == {"mask_key", "text"} for r in lines)
    joined = json.dumps(lines, ensure_ascii=False)
    for forbidden in ("Jean Dupuis", "Marie Lenoir", "Mouvement Horizon", "https://"):
        assert forbidden not in joined
    assert "[CANDIDAT]" in joined and "[PARTI]" in joined and "[LIEN]" in joined


def test_mark_batches_splits_at_60_and_samples_second(tmp_path: Path) -> None:
    docs = [_doc("d1", "alpha")]
    passages = [
        {"passage_id": f"p-{i:03d}", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]}
        for i in range(250)
    ]
    speakers = [{"passage_id": f"p-{i:03d}", "level": "S1", "code": "OK"} for i in range(250)]
    screening = [_screen(f"p-{i:03d}", "t-01", f"Mesure {i} chiffre 10%.") for i in range(250)]
    run_dir = _setup_run(
        tmp_path, docs=docs, passages=passages, speakers=speakers, screening=screening
    )

    tasks = build_mark_batches(run_dir, tmp_path / "all", identity_path=IDENTITY_PATH)
    assert MARK_BATCH_SIZE == 60
    assert len(tasks) == 250
    counts = Counter(t["batch"] for t in tasks)
    assert counts == {
        "mark-001": 60,
        "mark-002": 60,
        "mark-003": 60,
        "mark-004": 60,
        "mark-005": 10,
    }

    second_tasks = build_mark_batches(
        run_dir, tmp_path / "second", second=True, identity_path=IDENTITY_PATH
    )
    assert len(second_tasks) == 25  # 10% of 250
    assert {t["batch"] for t in second_tasks} == {"mark2-001"}

    # Minimum 20 when pool has 30 extracts, and all when fewer than 20.
    run_30 = _setup_run(
        tmp_path / "r30",
        docs=docs,
        passages=passages[:30],
        speakers=speakers[:30],
        screening=screening[:30],
    )
    assert (
        len(build_mark_batches(run_30, tmp_path / "s30", second=True, identity_path=IDENTITY_PATH))
        == 20
    )

    run_12 = _setup_run(
        tmp_path / "r12",
        docs=docs,
        passages=passages[:12],
        speakers=speakers[:12],
        screening=screening[:12],
    )
    assert (
        len(build_mark_batches(run_12, tmp_path / "s12", second=True, identity_path=IDENTITY_PATH))
        == 12
    )


def test_mark_batches_raises_if_identity_leak_remains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    docs = [_doc("d1", "alpha")]
    passages = [{"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]}]
    speakers = [{"passage_id": "p1", "level": "S1", "code": "OK"}]
    screening = [_screen("p1", "t-01", "Jean Dupuis dit oui.")]
    run_dir = _setup_run(
        tmp_path, docs=docs, passages=passages, speakers=speakers, screening=screening
    )
    monkeypatch.setattr(mask, "mask_text", lambda text, cand, ident: text)
    with pytest.raises(ValueError, match="identity words"):
        build_mark_batches(run_dir, tmp_path / "bad", identity_path=IDENTITY_PATH)


def test_check_marks_and_disagreement(tmp_path: Path) -> None:
    docs = [_doc("d1", "alpha")]
    passages = [
        {"passage_id": f"p-{i:02d}", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]}
        for i in range(20)
    ]
    speakers = [{"passage_id": f"p-{i:02d}", "level": "S1", "code": "OK"} for i in range(20)]
    screening = [_screen(f"p-{i:02d}", "t-01", f"Chiffre {i} pour cent.") for i in range(20)]
    run_dir = _setup_run(
        tmp_path, docs=docs, passages=passages, speakers=speakers, screening=screening
    )

    keys = sorted(mask.mask_key(SEED, f"p-{i:02d}|t-01") for i in range(20))
    first_rows = [{"mask_key": k, "fact": "yes", "testable": "yes"} for k in keys]
    # Add invalid lines to verify rejects handling.
    bad_rows: list[Any] = [
        first_rows[0],  # valid
        first_rows[0],  # duplicate
        {"mask_key": "m-unknown", "fact": "yes", "testable": "no"},
        {"mask_key": keys[1], "fact": "maybe", "testable": "no"},
        {"mask_key": keys[2], "fact": "yes", "testable": "invalid"},
        {"mask_key": keys[3]},  # bad_line
    ]
    ans_bad = _answers_file(tmp_path / "ans_bad.jsonl", "mark-001", bad_rows)
    rejects = check_marks(run_dir, ans_bad, marker="m1")
    reasons = Counter(r["reason"] for r in rejects)
    assert reasons["duplicate"] == 1
    assert reasons["unknown_mask_key"] == 1
    assert reasons["bad_fact"] == 1
    assert reasons["bad_testable"] == 1
    assert reasons["bad_line"] == 1
    assert reasons["missing"] == 19
    assert (run_dir / "claim_marks.rejected.jsonl").exists()
    core.check_lock(run_dir, "claim_marks.jsonl")

    # Reset run_dir with clean full answers (1/20 = 5% diff -> not flagged).
    run_5 = _setup_run(
        tmp_path / "r5", docs=docs, passages=passages, speakers=speakers, screening=screening
    )
    ans1 = _answers_file(tmp_path / "ans1.jsonl", "mark-001", first_rows)
    assert check_marks(run_5, ans1, marker="m1") == []
    second_rows = [
        {**r, "testable": "no" if idx == 0 else "yes"} for idx, r in enumerate(first_rows)
    ]
    ans2 = _answers_file(tmp_path / "ans2.jsonl", "mark2-001", second_rows)
    assert check_marks(run_5, ans2, second=True, marker="m2") == []

    report_5 = marks_disagreement(run_5)
    core.check_lock(run_5, "claim_marks_disagreement.json")
    assert report_5["cases"] == 20
    assert report_5["differences"] == 1
    assert report_5["rate"] == 0.05
    assert report_5["flagged"] is False
    assert report_5["by_question"]["fact"]["differences"] == 0
    assert report_5["by_question"]["testable"]["differences"] == 1

    # 2/20 = 10% -> flagged.
    run_10 = _setup_run(
        tmp_path / "r10", docs=docs, passages=passages, speakers=speakers, screening=screening
    )
    check_marks(run_10, ans1, marker="m1")
    second_10 = [{**r, "fact": "no" if idx < 2 else "yes"} for idx, r in enumerate(first_rows)]
    ans2_10 = _answers_file(tmp_path / "ans2_10.jsonl", "mark2-001", second_10)
    check_marks(run_10, ans2_10, second=True, marker="m2")
    report_10 = marks_disagreement(run_10)
    assert report_10["differences"] == 2
    assert report_10["rate"] == 0.1
    assert report_10["flagged"] is True


# --- pool.py tests ------------------------------------------------------------------------


def test_pool_filters_dedupes_checks_gates_and_handles_videos(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    vid = "abcdefghijk"
    docs = [
        _doc("d1", "alpha", "O", "https://alpha.example.org/prog"),
        _doc("d2", "alpha", "W", "https://press.example.org/dup"),
        _doc(
            "d3",
            "beta",
            "V",
            f"https://www.youtube.com/watch?v={vid}",
            video_id=vid,
        ),
        _doc(
            "d4",
            "gamma",
            "V",
            "https://www.youtube.com/watch?v=zzzzzzzzzzz&t=1m30s",
            video_id="zzzzzzzzzzz",
        ),
    ]
    passages = [
        {"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]},
        {"passage_id": "p2", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]},
        {"passage_id": "p3", "doc_id": "d2", "candidate_id": "alpha", "items": ["t-02"]},
        {"passage_id": "p4", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-03"]},
        {"passage_id": "p5", "doc_id": "d3", "candidate_id": "beta", "items": ["t-01"]},
        {"passage_id": "p6", "doc_id": "d4", "candidate_id": "gamma", "items": ["t-03"]},
    ]
    speakers = [
        {"passage_id": "p1", "level": "S2", "code": "OK", "proof": "campaign host"},
        {"passage_id": "p2", "level": "S2", "code": "OK", "proof": "campaign host"},
        {"passage_id": "p3", "level": "S1", "code": "OK", "proof": "quote"},
        {"passage_id": "p4", "level": "S2", "code": "OK", "proof": "campaign host"},
        {"passage_id": "p5", "level": "S1", "code": "OK", "proof": "interview"},
        {"passage_id": "p6", "level": "S3", "code": "OK", "proof": "party"},  # excluded S3
    ]
    q_dup_1 = "La dette publique atteint 3 200 milliards d'euros en 2026."
    q_dup_2 = "La dette publique atteint 3 200 milliards d’euros en 2026 !"  # near-dup (>=0.80)
    q_alpha_ok = "Le déficit public dépasse 5 pour cent du PIB."
    q_alpha_health = "L'hôpital public manque de 30 000 infirmiers."
    q_beta_video = "L'impôt sur la fortune rapporte 15 milliards d'euros par an."
    screening = [
        _screen("p1", "t-01", q_dup_1),
        _screen("p2", "t-01", q_alpha_ok),
        _screen("p3", "t-02", q_dup_2),
        _screen("p4", "t-03", q_alpha_health),
        _screen("p5", "t-01", q_beta_video),
        _screen("p6", "t-03", "Les hôpitaux ont besoin de crédits."),
    ]
    # p1 fails G1 in gates.jsonl; p2 is missing from gates.jsonl -> checked via injected fetch;
    # p4 passes in gates.jsonl even though G6 failed (G6 is non-rejecting);
    # p5 passes G1..G7 in gates.jsonl with G2 timestamped URL.
    gates_rows = [
        {
            "statement_id": "p1|t-01",
            "gate": "G1",
            "pass": False,
            "detail": "not in text",
            "checked_on": "2026-12-20",
        },
        {
            "statement_id": "p4|t-03",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        },
        {
            "statement_id": "p4|t-03",
            "gate": "G6",
            "pass": False,
            "detail": "no archive",
            "checked_on": "2026-12-20",
        },
        {
            "statement_id": "p5|t-01",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        },
        {
            "statement_id": "p5|t-01",
            "gate": "G2",
            "pass": True,
            "detail": f"https://www.youtube.com/watch?v={vid}&t=42s",
            "checked_on": "2026-12-20",
        },
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
        texts={"d1": f"Intro. {q_alpha_ok} {q_alpha_health} Fin."},
        captions={
            "d3": [
                [0.0, 5.0, "Bonjour."],
                [42.5, 48.0, q_beta_video],
            ]
        },
    )

    mark_rows = [
        {
            "mask_key": mask.mask_key(SEED, sid),
            "fact": "yes",
            "testable": "yes",
            "marker": "m",
        }
        for sid in ("p1|t-01", "p2|t-01", "p3|t-02", "p4|t-03", "p5|t-01", "p6|t-03")
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", sorted(mark_rows, key=lambda r: r["mask_key"]))
    core.lock(run_dir, "claim_marks.jsonl")

    existing_path = tmp_path / "existing.json"
    core.write_json(
        existing_path,
        {
            "claims": [
                {"verbatim_quote_fr": "La dette publique atteint 3 200 milliards d'euros en 2026."}
            ]
        },
    )

    def fake_fetch(url: str) -> tuple[int, bytes]:
        if "archive.org/wayback/available" in url:
            return 200, json.dumps({"archived_snapshots": {}}).encode("utf-8")
        return 200, b"ok"

    pool = build_pool(
        run_dir,
        existing_path=existing_path,
        codebook_path=codebook,
        identity_path=IDENTITY_PATH,
        fetch=fake_fetch,
    )
    core.check_lock(run_dir, "claims_pool.jsonl")
    assert pool == sorted(pool, key=lambda r: r["claim_key"])

    required_keys = {
        "claim_key",
        "candidate_id",
        "domain",
        "item_id",
        "passage_id",
        "doc_id",
        "url",
        "date",
        "level",
        "extract",
        "stream",
        "video_id",
        "video_time_seconds",
    }
    assert all(set(r) == required_keys for r in pool)

    # alpha economy_tax -> p2|t-01 (p1 failed G1, p3 dropped as near-dup of existing)
    # alpha health -> p4|t-03 (G6 failure does not reject)
    # beta economy_tax -> p5|t-01 (video with caption alignment 42.5 -> 42s)
    # gamma health -> excluded (S3)
    got = {(r["candidate_id"], r["domain"]): r for r in pool}
    assert set(got) == {("alpha", "economy_tax"), ("alpha", "health"), ("beta", "economy_tax")}
    assert got[("alpha", "economy_tax")]["passage_id"] == "p2"
    assert got[("alpha", "economy_tax")]["video_id"] is None
    assert got[("alpha", "economy_tax")]["video_time_seconds"] is None
    assert got[("alpha", "health")]["passage_id"] == "p4"
    assert got[("beta", "economy_tax")]["video_id"] == vid
    assert got[("beta", "economy_tax")]["video_time_seconds"] == 42
    assert got[("beta", "economy_tax")]["url"] == f"https://www.youtube.com/watch?v={vid}&t=42s"
    assert got[("beta", "economy_tax")]["claim_key"] == f"c-{core.order_key(SEED, 'p5|t-01')[:12]}"


def test_pool_dedupes_exact_normalised_and_parses_url_timestamp(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    docs = [
        _doc("d1", "alpha", "O"),
        _doc(
            "d2",
            "beta",
            "V",
            "https://www.youtube.com/watch?v=abcdefghijk&t=1m30s",
            video_id="abcdefghijk",
        ),
    ]
    passages = [
        {"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]},
        {"passage_id": "p2", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-02"]},
        {"passage_id": "p3", "doc_id": "d2", "candidate_id": "beta", "items": ["t-03"]},
    ]
    speakers = [{"passage_id": p["passage_id"], "level": "S1", "code": "OK"} for p in passages]
    screening = [
        _screen("p1", "t-01", "L'impôt coûte 10 milliards d'euros."),
        _screen("p2", "t-02", "l’impot  coute 10 milliards d'euros."),  # exact normalised dup
        _screen("p3", "t-03", "L'hôpital emploie 1 million de personnes."),
    ]
    gates_rows = [
        {
            "statement_id": f"{p['passage_id']}|{p['items'][0]}",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        }
        for p in passages
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
    )
    mark_rows = [
        {
            "mask_key": mask.mask_key(SEED, f"{p['passage_id']}|{p['items'][0]}"),
            "fact": "yes",
            "testable": "yes",
            "marker": "m",
        }
        for p in passages
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", sorted(mark_rows, key=lambda r: r["mask_key"]))
    core.lock(run_dir, "claim_marks.jsonl")

    pool = build_pool(run_dir, existing_path=None, codebook_path=codebook)
    # p1 and p2 are exact normalised duplicates -> only 1 kept for alpha, plus p3 for beta.
    assert len(pool) == 2
    beta_row = next(r for r in pool if r["candidate_id"] == "beta")
    assert beta_row["video_time_seconds"] == 90


def test_pool_caps_at_96_deterministically_and_requires_locks(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json", extra_domains=110)
    docs = [_doc("d1", "alpha", "O")]
    passages = [
        {
            "passage_id": f"p-{i:03d}",
            "doc_id": "d1",
            "candidate_id": "alpha",
            "items": [f"x-{i:03d}"],
        }
        for i in range(110)
    ]
    speakers = [{"passage_id": f"p-{i:03d}", "level": "S1", "code": "OK"} for i in range(110)]
    screening = [
        _screen(f"p-{i:03d}", f"x-{i:03d}", f"Mesure numéro {i} coûte {i + 1} euros.")
        for i in range(110)
    ]
    gates_rows = [
        {
            "statement_id": f"p-{i:03d}|x-{i:03d}",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        }
        for i in range(110)
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
    )
    mark_rows = [
        {
            "mask_key": mask.mask_key(SEED, f"p-{i:03d}|x-{i:03d}"),
            "fact": "yes",
            "testable": "yes",
            "marker": "m",
        }
        for i in range(110)
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", sorted(mark_rows, key=lambda r: r["mask_key"]))
    core.lock(run_dir, "claim_marks.jsonl")

    pool_a = build_pool(run_dir, existing_path=None, codebook_path=codebook)
    bytes_a = (run_dir / "claims_pool.jsonl").read_bytes()
    pool_b = build_pool(run_dir, existing_path=None, codebook_path=codebook)
    bytes_b = (run_dir / "claims_pool.jsonl").read_bytes()

    assert len(pool_a) == MAX_CLAIMS_TOTAL == 96
    assert pool_a == pool_b
    assert bytes_a == bytes_b

    # Unlocked documents_live.jsonl -> check_lock rejects.
    locks = core.load_json(run_dir / "locks.json")
    locks.pop("documents_live.jsonl", None)
    core.write_json(run_dir / "locks.json", locks)
    with pytest.raises(ValueError, match="documents_live.jsonl is not locked"):
        build_pool(run_dir, existing_path=None, codebook_path=codebook)

    # Tamper with screening.jsonl -> check_lock rejects.
    (run_dir / "screening.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="changed after the lock"):
        build_pool(run_dir, existing_path=None, codebook_path=codebook)


def test_pool_existing_list_and_same_passage_item_tiebreak(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    docs = [_doc("d1", "alpha", "O")]
    passages = [
        {"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01", "t-02"]},
    ]
    speakers = [{"passage_id": "p1", "level": "S1", "code": "OK"}]
    screening = [
        _screen("p1", "t-02", "Les cotisations patronales baissent de 3 milliards."),
        _screen("p1", "t-01", "Un impôt sur la fortune rapporte 4 milliards."),
    ]
    gates_rows = [
        {
            "statement_id": sid,
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        }
        for sid in ("p1|t-01", "p1|t-02")
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
    )
    mark_rows = [
        {"mask_key": mask.mask_key(SEED, sid), "fact": "yes", "testable": "yes", "marker": "m"}
        for sid in ("p1|t-01", "p1|t-02")
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", sorted(mark_rows, key=lambda r: r["mask_key"]))
    core.lock(run_dir, "claim_marks.jsonl")

    existing_list = tmp_path / "existing_list.json"
    core.write_json(
        existing_list, [{"verbatim_quote_fr": "Une autre phrase complètement différente."}]
    )
    pool = build_pool(run_dir, existing_path=existing_list, codebook_path=codebook)
    assert len(pool) == 1
    assert pool[0]["item_id"] == "t-01"  # tie-broken by item_id ascending


def test_pool_works_without_documents_live(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    docs = [_doc("d1", "alpha", "O")]
    passages = [{"passage_id": "p1", "doc_id": "d1", "candidate_id": "alpha", "items": ["t-01"]}]
    speakers = [{"passage_id": "p1", "level": "S1", "code": "OK"}]
    screening = [_screen("p1", "t-01", "Un impôt sur la fortune rapporte 4 milliards.")]
    gates_rows = [
        {
            "statement_id": "p1|t-01",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        }
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
    )
    (run_dir / "documents_live.jsonl").unlink()
    locks = core.load_json(run_dir / "locks.json")
    locks.pop("documents_live.jsonl", None)
    core.write_json(run_dir / "locks.json", locks)
    mark_rows = [
        {
            "mask_key": mask.mask_key(SEED, "p1|t-01"),
            "fact": "yes",
            "testable": "yes",
            "marker": "m",
        }
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", mark_rows)
    core.lock(run_dir, "claim_marks.jsonl")

    pool = build_pool(run_dir, existing_path=None, codebook_path=codebook)
    assert len(pool) == 1
    assert pool[0]["doc_id"] == "d1"


def _m(key: str, fact: str, testable: str, marker: str) -> dict[str, Any]:
    return {"mask_key": key, "fact": fact, "testable": testable, "marker": marker}


def test_resolve_marks_majority_per_question() -> None:
    first = {
        "k1": _m("k1", "yes", "yes", "a"),
        "k2": _m("k2", "yes", "no", "a"),
        "k3": _m("k3", "no", "no", "a"),
        "k4": _m("k4", "yes", "yes", "a"),
        "k5": _m("k5", "yes", "yes", "a"),
    }
    second = {
        "k1": _m("k1", "yes", "yes", "b"),
        "k2": _m("k2", "yes", "yes", "b"),
        "k3": _m("k3", "yes", "yes", "b"),
        "k4": _m("k4", "no", "yes", "b"),
    }
    third = {
        "k2": _m("k2", "no", "yes", "c"),
        "k3": _m("k3", "no", "yes", "c"),
    }
    assert marks.tiebreak_keys(first, second) == ["k2", "k3", "k4"]
    rows, report = marks.resolve_marks(first, second, third)
    by = {r["mask_key"]: r for r in rows}
    assert by["k1"]["rule"] == "agree" and by["k1"]["markers"] == ["a", "b"]
    # k2: fact agrees (yes) and stays; testable differs, third says yes.
    assert (by["k2"]["fact"], by["k2"]["testable"]) == ("yes", "yes")
    # k3: both questions differ; third decides each one.
    assert (by["k3"]["fact"], by["k3"]["testable"]) == ("no", "yes")
    assert by["k3"]["markers"] == ["a", "b", "c"]
    # k4 needs a third mark and has none; k5 has no second mark: both are gaps.
    assert "k4" not in by and "k5" not in by
    assert report["no_third"] == 1 and report["no_second"] == 1
    assert report["disagree"] == 3 and report["with_second"] == 4
    assert report["decided_by_third"] == {"fact": 1, "testable": 2}
    assert report["third_sided_with"] == {"first": 1, "second": 2}
    assert report["eligible_yes_yes"] == 2


def test_final_marks_prefers_resolved(tmp_path: Path) -> None:
    assert marks.final_marks(tmp_path) == "claim_marks.jsonl"
    (tmp_path / "claim_marks_resolved.jsonl").write_text("", encoding="utf-8")
    assert marks.final_marks(tmp_path) == "claim_marks_resolved.jsonl"


def test_check_mark_lines_writes_lock_and_rejects(tmp_path: Path) -> None:
    lines = [
        {"mask_key": "k1", "fact": "yes", "testable": "no"},
        {"mask_key": "k1", "fact": "yes", "testable": "no"},
        {"mask_key": "k9", "fact": "yes", "testable": "no"},
        {"mask_key": "k2", "fact": "maybe", "testable": "no"},
    ]
    rejects = marks.check_mark_lines(tmp_path, lines, {"k1", "k2", "k3"}, "m.jsonl", "x")
    core.check_lock(tmp_path, "m.jsonl")
    assert [r["mask_key"] for r in core.read_jsonl(tmp_path / "m.jsonl")] == ["k1"]
    reasons = sorted(r["reason"] for r in rejects)
    assert reasons == ["bad_fact", "duplicate", "missing", "missing", "unknown_mask_key"]


def test_existing_quotes_read_export_records(tmp_path: Path) -> None:
    from french_elections.claims_v1.pool import _load_existing_quotes

    path = tmp_path / "claims.json"
    path.write_text(
        json.dumps({"schema_version": "1", "records": [{"verbatim_quote_fr": "Un  Deux"}]}),
        encoding="utf-8",
    )
    assert _load_existing_quotes(path) == [core.normalise("Un  Deux")]


def test_cost_test_keys_are_fixed_and_split() -> None:
    from french_elections.claims_v1.raw import cost_test_keys

    keys = [f"c-{i:03d}" for i in range(46)]
    first = cost_test_keys(keys, "seed-x")
    assert len(first) == 12 and first == sorted(first)
    assert cost_test_keys(list(reversed(keys)), "seed-x") == first
    assert cost_test_keys(keys, "seed-y") != first
    assert cost_test_keys(keys[:5], "seed-x") == sorted(keys[:5])


def test_blind_text_check_ignores_the_word_marche_with_accent() -> None:
    from french_elections import blinding
    from french_elections.claims_v1.score import _assert_clean_blind_text

    _assert_clean_blind_text("Les contrôles en marché imparfaitement concurrentiel.", "x")
    _assert_clean_blind_text("Les marchés EN MARCHÉS ouverts.", "x")
    with pytest.raises(blinding.IdentityLeakError):
        _assert_clean_blind_text("Le parti En Marche a voté.", "x")


def test_stage4_mask_hides_identity_tokens_and_keeps_market_word() -> None:
    from french_elections.claims_v1 import score

    item = {
        "blind_id": "b-1",
        "verified_citations": [
            {
                "authors": ["Groupe Rassemblement National (Assemblée nationale)"],
                "title": "Amendement",
            },
            {"authors": ["Behrang Shirizadeh"], "title": "en marché concurrentiel"},
        ],
    }
    masked, hits = score.mask_identity_tokens(item)
    assert masked["blind_id"] == "b-1"
    assert masked["verified_citations"][0]["authors"] == ["Groupe [masqué] (Assemblée nationale)"]
    assert masked["verified_citations"][1]["title"] == "en marché concurrentiel"
    assert len(hits) == 1 and "assemblement" in hits[0]
    text = json.dumps(masked, ensure_ascii=False)
    assert score.blinding.find_identity_leaks(score._MARKET_WORD.sub("marketword", text)) == []


def test_stage4_mask_uses_the_protocol_identity_table() -> None:
    from french_elections.claims_v1 import score

    item = {
        "blind_id": "b-2",
        "verified_citations": [
            {
                "id": "c-1",
                "title": "Proposition de loi de Teddy Riner",
                "venue": "Institut La Boétie",
            }
        ],
    }
    masked, hits = score.mask_identity_tokens(item)
    cit = masked["verified_citations"][0]
    assert cit["id"] == "c-1"
    assert "Riner" not in cit["title"] and "Boétie" not in cit["venue"]
    assert hits
    assert score._find_leaks(json.dumps(masked, ensure_ascii=False)) == []


def test_offline_or_foreign_audit_is_refused(tmp_path: Path) -> None:
    import pytest

    from french_elections.claims_v1 import score
    from french_elections.retrieval import core

    offline = tmp_path / "a.json"
    core.write_json(
        offline, {"mode": "dry_run", "source_file": "citations_gemini.json", "results": []}
    )
    with pytest.raises(ValueError, match="not a live audit"):
        score._index_audit_results(offline, "citations_gemini.json")
    other = tmp_path / "b.json"
    core.write_json(
        other, {"mode": "live", "source_file": "x/citations_claude.json", "results": []}
    )
    with pytest.raises(ValueError, match="checks"):
        score._index_audit_results(other, "citations_gemini.json")


def test_same_citation_id_for_two_sources_is_refused() -> None:
    import pytest

    from french_elections.claims_v1 import score

    same = score._merge_verified_citations(
        [{"id": "x", "doi": "10.1/A", "url": "https://doi.org/10.1/a"}],
        [{"id": "x", "doi": "10.1/a", "url": "https://www.aeaweb.org/a"}],
    )
    assert len(same) == 1
    with pytest.raises(ValueError, match="two different sources"):
        score._merge_verified_citations(
            [{"id": "insee-2023", "url": "https://www.insee.fr/a"}],
            [{"id": "insee-2023", "url": "https://www.oecd.org/b"}],
        )


def test_locked_file_is_not_overwritten(tmp_path: Path) -> None:
    import pytest

    from french_elections.retrieval import core

    core.write_json(tmp_path / "f.json", {"v": 1})
    core.lock(tmp_path, "f.json")
    core.write_json(tmp_path / "f.json", {"v": 1})  # same bytes: allowed
    with pytest.raises(ValueError, match="it was not written"):
        core.write_json(tmp_path / "f.json", {"v": 2})
    assert core.load_json(tmp_path / "f.json") == {"v": 1}
