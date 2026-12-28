"""Offline smoke test of the whole chain of the retrieval protocol v1.

A tiny fake run (2 candidates, 2 items, 4 documents) goes through each step with the
command line: init, the video stream (guest captions, guest check, take-videos),
finish-documents, find, mask, speaker check, screening, selection, gates (G2 and G3 for a video),
the video check (a fake Vertex AI answer), coding A and B, adjudication, agreement, evidence
and replay. Fake agents read only their input folder and write answers in the format of the
real agents. No network and no model.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from french_elections.cli import app
from french_elections.ingestion.youtube import CaptionNotFoundError, TranscriptSegment
from french_elections.retrieval import batches, core, find, freeze, gates
from french_elections.retrieval import cli as retrieval_cli

SMOKE = Path(__file__).parent / "fixtures" / "retrieval" / "smoke"
LOCK_TIME = "2026-12-17T20:50:00+01:00"
TODAY = "2026-12-18"
runner = CliRunner()

# (key, candidate, stream, group, outlet, url, date)
DOCS = [
    (
        "alpha-o",
        "alpha",
        "O",
        "jeandupuis2027.fr",
        "jeandupuis2027.fr",
        "https://jeandupuis2027.fr/projet",
        "2026-10-01",
    ),
    (
        "alpha-w",
        "alpha",
        "W",
        "press-a",
        "journal-a.example",
        "https://journal-a.example/entretien",
        "2026-06-15",
    ),
    (
        "beta-o",
        "beta",
        "O",
        "marielenoir.fr",
        "marielenoir.fr",
        "https://marielenoir.fr/action",
        "2026-09-10",
    ),
    (
        "beta-w",
        "beta",
        "W",
        "press-a",
        "journal-a.example",
        "https://journal-a.example/region",
        "2026-05-20",
    ),
]


# The video stream. Each video has fake caption segments (start, end, text).
GUEST_URL = "https://www.youtube.com/watch?v=guestvid001"
HOST_URL = "https://www.youtube.com/watch?v=hostvid0001"
QUOTE = "Je ne vois aucune raison de renoncer à rétablir un impôt sur la fortune."
SEGMENTS = {
    GUEST_URL: [
        (0.0, 5.0, "Bonjour et bienvenue dans cette matinale, nous recevons Jean Dupuis."),
        (5.0, 10.0, "Merci de m'accueillir, je suis heureux d'être ici ce matin."),
        (10.0, 16.0, QUOTE),
        (16.0, 22.0, "Il faut le dire clairement, car la justice fiscale ne peut plus attendre."),
    ],
    HOST_URL: [
        (0.0, 6.0, "Voici le portrait d'un maire de Lormont, devenu candidat."),
        (6.0, 12.0, "Il parle d'un impôt sur la fortune dans un extrait de son dernier discours."),
    ],
}
# (url, title, description) of the two videos of the candidate alpha.
VIDEOS = [
    (GUEST_URL, "Matinale du 5 novembre", "Jean Dupuis est l'invité de la matinale."),
    (HOST_URL, "Portrait de Jean Dupuis", "Portrait de Jean Dupuis par notre rédaction."),
]
CAPTION_CALLS: list[str] = []


def _fake_captions(url: str) -> list[TranscriptSegment]:
    """Return the fake segments of a video and note the call. No network."""
    CAPTION_CALLS.append(url)
    if url not in SEGMENTS:
        raise CaptionNotFoundError(url)
    return [TranscriptSegment(a, b, text) for a, b, text in SEGMENTS[url]]


def _fake_fetch() -> Any:
    """Answer each URL with HTTP 200 and a Wayback record. No network."""

    def fetch(url: str, byte_range: str | None = None) -> freeze.Fetched:
        body = {
            "archived_snapshots": {
                "closest": {
                    "available": True,
                    "status": "200",
                    "url": "https://web.archive.org/web/2026/x",
                }
            }
        }
        return freeze.Fetched(url, 200, json.dumps(body).encode(), "OK")

    return fetch


def _fake_vertex_post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    """Answer a clip of the guest video as Gemini does: the words and the speakers. No network."""
    texts = [t for _, _, t in SEGMENTS[GUEST_URL]]
    segments = [
        {"speaker": "journaliste", "how_known": "unknown", "start_sec": 0, "text": texts[0]},
        {"speaker": "Jean Dupuis", "how_known": "banner", "start_sec": 5,
         "text": " ".join(texts[1:])},
    ]  # fmt: skip
    text = json.dumps({"segments": segments, "banners": ["Jean Dupuis, candidat"]})
    answer = {
        "candidates": [{"content": {"parts": [{"text": text}]}}],
        "usageMetadata": {"promptTokenCount": 8000, "candidatesTokenCount": 300},
    }
    return 200, json.dumps(answer).encode()


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(retrieval_cli, "_fetch", _fake_fetch)
    monkeypatch.setattr(retrieval_cli, "_captions", lambda: _fake_captions)
    vertex = {"post": _fake_vertex_post, "token": lambda: "test-token", "sleep": lambda s: None}
    monkeypatch.setattr(retrieval_cli, "_vertex", lambda: vertex)
    CAPTION_CALLS.clear()


def options(run_dir: Path) -> list[str]:
    return [
        "retrieval",
        "--run-dir",
        str(run_dir),
        "--codebook",
        str(SMOKE / "codebook.json"),
        "--frame",
        str(SMOKE / "frame.json"),
        "--leaders",
        str(SMOKE / "leaders.json"),
        "--identity",
        str(SMOKE / "identity.json"),
        "--law",
        str(SMOKE / "law.json"),
    ]


def step(run_dir: Path, *args: str, code: int = 0) -> str:
    result = runner.invoke(app, [*options(run_dir), *args])
    assert result.exit_code == code, result.output
    return result.output


# --- fake agents ------------------------------------------------------------------------------


def answers(path: Path, folders: Path, agent: Any) -> Path:
    """Run a fake agent on each folder and write the answers file of ``batch-collect``."""
    rows = []
    for folder in sorted(p for p in folders.iterdir() if p.is_dir()):
        lines = agent(folder)
        text = "```\n" + "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n```"
        rows.append({"custom_id": folder.name, "type": "succeeded", "text": text})
    core.write_jsonl(path, rows)
    return path


def sentences(text: str) -> list[str]:
    return [x for x in re.split(r"(?<=[.!?])\s+", text) if x]


def reader(folder: Path) -> list[dict[str, Any]]:
    """Channel 2: list the sentence about the contributions of employers in each text."""
    out = []
    for path in sorted(folder.glob("m-*.txt")):
        for sentence in sentences(path.read_text(encoding="utf-8")):
            if "baisser les cotisations patronales" in sentence:
                start = sentence.index("baisser")
                out.append({"mask_key": path.stem, "item_id": "t-02", "extract": sentence[start:]})
    return out


def screener(folder: Path) -> list[dict[str, Any]]:
    keywords = {"t-01": "fortune", "t-02": "cotisations patronales"}
    out = []
    for line in (folder / "passages.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        for item in row["item_ids"]:
            hit = [s for s in sentences(row["text"]) if keywords[item] in s]
            base = {"mask_key": row["mask_key"], "item_id": item, "flags": [], "claim": None}
            if hit and "journaliste" in row["text"]:
                out.append({**base, "clauses": [], "extract": None, "code": "R5_paraphrase"})
            elif hit:
                out.append({**base, "clauses": ["A"], "extract": hit[0], "code": "OK"})
            else:
                out.append({**base, "clauses": [], "extract": None, "code": "R2_off_clause"})
    return out


def speaker(folder: Path) -> list[dict[str, Any]]:
    out = []
    for line in (folder / "tasks.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        proof = " ".join(row["text"].split()[:6])
        out.append({"passage_id": row["passage_id"], "level": "S1", "code": "OK", "proof": proof})
    return out


def guest(folder: Path) -> list[dict[str, Any]]:
    """Write ``guest`` if the description names the person as the guest, else ``not_guest``."""
    out = []
    for line in (folder / "tasks.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        is_guest = "invité" in row["description"]
        out.append(
            {
                "doc_id": row["doc_id"],
                "decision": "guest" if is_guest else "not_guest",
                "proof": row["description"],
                "banner_used": False,
            }
        )
    return out


def coder(second: bool) -> Any:
    """Return a fake coder. The second coder is milder on one packet."""

    def code(folder: Path) -> list[dict[str, Any]]:
        out = []
        for packet in json.loads((folder / "packets.json").read_text(encoding="utf-8")):
            for st in packet["statements"]:
                text = st["text"].lower()
                no = "refuse" in text or "ne rétablirons pas" in text
                value = "oppose" if no else "support"
                if second and no and packet["item_id"] == "t-01" and st["n"] == 1:
                    value = "oppose_partial"
                for clause in packet["clauses"]:
                    typed = value if clause["id"] == "A" else "null"
                    out.append(
                        {
                            "mask_key": packet["mask_key"],
                            "n": st["n"],
                            "clause_id": clause["id"],
                            "code": typed,
                            "reason": "Texte clair.",
                        }
                    )
        return out

    return code


def adjudicator(folder: Path) -> list[dict[str, Any]]:
    cases = json.loads((folder / "cases.json").read_text(encoding="utf-8"))
    return [
        {
            "mask_key": c["mask_key"],
            "clause_id": c["clause_id"],
            "decision": "oppose",
            "reason": "Le refus est net.",
        }
        for c in cases
    ]


# --- the chain --------------------------------------------------------------------------------


def make_documents(run_dir: Path) -> None:
    """Write the parts of the freeze and the raw texts, as the freeze scripts do."""
    by_candidate: dict[str, list[dict[str, Any]]] = {}
    for key, cand, stream, group, outlet, url, day in DOCS:
        row = {
            "doc_id": freeze.doc_id_for(url),
            "candidate_id": cand,
            "stream": stream,
            "group": group,
            "outlet": outlet,
            "url": url,
            "title": key,
            "date": day,
            "date_basis": "published",
            "date_estimated": False,
            "type": "page",
            "rank": 1,
            "taken": True,
            "code": "OK",
            "text_sha256": None,
            "words": 0,
        }
        by_candidate.setdefault(f"{stream}-{cand}", []).append(row)
        raw = run_dir / "text" / "raw" / f"{row['doc_id']}.txt"
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_text(
            (SMOKE / "texts" / f"{key}.txt").read_text(encoding="utf-8"), encoding="utf-8"
        )
    for name, rows in by_candidate.items():
        core.write_json(run_dir / "parts" / f"{name}.json", {"documents": rows, "queries": []})


def make_video_list(run_dir: Path) -> None:
    """Write the state of ``list-videos`` for the candidate alpha, as the listing does."""
    rows, guest_input = [], []
    for number, (url, title, description) in enumerate(VIDEOS):
        row = {
            "doc_id": freeze.doc_id_for(url),
            "candidate_id": "alpha",
            "stream": "V",
            "group": "interview",
            "outlet": "chaine-a",
            "url": url,
            "title": title,
            "date": f"2026-11-0{number + 5}",
            "date_basis": "upload",
            "date_estimated": False,
            "type": "video",
            "rank": None,
            "taken": False,
            "code": "OK",
            "text_sha256": None,
            "words": 0,
            "video_id": url.split("=")[1],
            "duration": 900,
            "caption_lang": "fr",
        }
        rows.append(row)
        guest_input.append(
            {
                "doc_id": row["doc_id"],
                "candidate_id": "alpha",
                "group": "interview",
                "outlet": "chaine-a",
                "video_id": row["video_id"],
                "url": url,
                "title": title,
                "description": description,
                "date": row["date"],
                "duration": 900,
                "caption_lang": "fr",
            }
        )
    state = {"complete": True, "documents": rows, "queries": [], "guest_input": guest_input}
    core.write_json(run_dir / "state" / "V-list-alpha.json", state)


def take_video_stream(run_dir: Path, work: Path) -> None:
    """The steps of stream V between the listing and finish-documents."""
    step(run_dir, "guest-candidates")
    assert '"downloaded":2' in step(run_dir, "guest-captions")
    step(run_dir, "guest-batches", "--out-dir", str(work / "guest"))
    step(
        run_dir,
        "check-guests",
        "--answers",
        str(answers(work / "guest.jsonl", work / "guest", guest)),
    )
    step(run_dir, "take-videos", "--candidate", "alpha")


def prepare_run(run_dir: Path, work: Path) -> None:
    """Run every step up to the locked passages (the list of passages after the dedupe)."""
    step(run_dir, "init", "--lock-time", LOCK_TIME)
    make_documents(run_dir)
    make_video_list(run_dir)
    take_video_stream(run_dir, work)
    core.write_json(work / "urls.json", {})
    step(run_dir, "finish-documents")
    step(run_dir, "freeze-live", "--urls", str(work / "urls.json"))
    step(run_dir, "find-patterns")
    step(run_dir, "read-batches", "--out-dir", str(work / "read"))
    step(
        run_dir,
        "check-reading",
        "--answers",
        str(answers(work / "read.jsonl", work / "read", reader)),
    )
    step(run_dir, "union")
    step(run_dir, "speaker-batches", "--out-dir", str(work / "speaker"))
    spk = answers(work / "speaker.jsonl", work / "speaker", speaker)
    step(run_dir, "check-speakers", "--answers", str(spk))
    step(run_dir, "dedupe")


def rejecter(folder: Path) -> list[dict[str, Any]]:
    """A fake screener that rejects each pair. It leaves a gap in each cell."""
    return [
        {**row, "code": "R2_off_clause", "clauses": [], "extract": None} for row in screener(folder)
    ]


def screen_wave(run_dir: Path, work: Path, wave: int, agent: Any = screener) -> str:
    """Choose the pairs of a wave, screen them with a fake screener and lock the wave file."""
    name = f"w{wave}"
    step(run_dir, "screen-pairs", "--wave", str(wave), "--pairs", str(work / f"pairs-{name}.json"))
    out = step(
        run_dir,
        "screen-batches",
        "--out-dir",
        str(work / f"screen-{name}"),
        "--pairs",
        str(work / f"pairs-{name}.json"),
        "--tasks",
        str(work / f"tasks-{name}.json"),
        "--prefix",
        f"screen{wave}",
    )
    scr = answers(work / f"screen-{name}.jsonl", work / f"screen-{name}", agent)
    step(
        run_dir,
        "check-screening",
        "--answers",
        str(scr),
        "--tasks",
        str(work / f"tasks-{name}.json"),
        "--wave",
        str(wave),
    )
    return out


def build_run(run_dir: Path, work: Path, video_result: str = '{"ok":1}') -> None:
    """Run every step up to the locked coding files and the adjudication."""
    prepare_run(run_dir, work)
    screen_wave(run_dir, work, 1)
    step(run_dir, "merge-screening")
    assert "selected" in step(run_dir, "select")
    step(run_dir, "gates", "--today", TODAY)
    assert "1 tasks" in step(run_dir, "video-tasks")
    step(run_dir, "video-ask", "--limit-usd", "1", "--yes")
    assert video_result in step(run_dir, "video-check")
    step(run_dir, "packets")
    for label in ("A", "B"):
        step(run_dir, "coder-batches", "--out-dir", str(work / f"coder-{label}"), "--coder", label)
        agent = coder(label == "B")
        ans = answers(work / f"coder-{label}.jsonl", work / f"coder-{label}", agent)
        step(run_dir, "check-coding", "--answers", str(ans), "--coder", label.lower())
    step(run_dir, "adjudication-batch", "--out-dir", str(work / "adj" / "adj-001"))
    ans = answers(work / "adj.jsonl", work / "adj", adjudicator)
    step(run_dir, "check-adjudication", "--answers", str(ans))


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    work = tmp_path / "work"
    work.mkdir()
    build_run(run, work)
    return run


def cells_of(run_dir: Path) -> dict[str, Any]:
    data = json.loads((run_dir / "evidence.json").read_text(encoding="utf-8"))
    return {c["cell"]: c for c in data["cells"]}


def test_the_chain_gives_values_and_a_stable_replay(run_dir: Path) -> None:
    assert "kappa" in step(run_dir, "agreement")
    assert "cells" in step(run_dir, "values")
    out = step(run_dir, "evidence")
    digest = out.split("sha256")[1].strip()
    cells = cells_of(run_dir)
    assert sorted(cells) == ["alpha|t-01", "alpha|t-02", "beta|t-01", "beta|t-02"]
    assert cells["beta|t-01"]["value"] == -1.0
    assert cells["alpha|t-02"]["value"] == 1.0
    # A typed null keeps its type, and the cell has no quote.
    typed = cells["beta|t-02"]
    assert typed["value"] is None and typed["null_type"] == "null_searched"
    assert typed["quote"] is None
    # The text "null" of a coder is a JSON null in the locked file.
    rows = list(core.read_jsonl(run_dir / "coding_a.jsonl"))
    assert any(r["clause_id"] == "B" and r["code"] is None for r in rows)
    # The replay gives the same bytes twice, and the same hash as evidence.json.
    assert step(run_dir, "replay").strip() == f"evidence.json: sha256 {digest}"
    assert core.sha256_file(run_dir / "evidence.json") == digest


def test_replay_gives_the_same_hash_for_two_hash_seeds(run_dir: Path) -> None:
    hashes = set()
    for seed in ("1", "4242"):
        result = subprocess.run(
            [sys.executable, "-m", "french_elections.cli", *options(run_dir), "replay"],
            capture_output=True,
            text=True,
            env={**os.environ, "PYTHONHASHSEED": seed},
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        hashes.add(result.stdout.strip())
    assert len(hashes) == 1


@pytest.mark.parametrize(
    "name", ["screening.jsonl", "coding_b.jsonl", "gates.jsonl", "video_checks.jsonl"]
)
def test_a_changed_locked_file_fails_the_replay(run_dir: Path, name: str) -> None:
    path = run_dir / name
    path.write_bytes(path.read_bytes() + b"\n")
    assert "FAILED" in step(run_dir, "replay", code=1)


def test_a_changed_evidence_file_fails_the_replay(run_dir: Path) -> None:
    step(run_dir, "evidence")
    path = run_dir / "evidence.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert "FAILED" in step(run_dir, "replay", code=1)


# --- the video stream -------------------------------------------------------------------------


def stored_segments(run_dir: Path, url: str) -> list[TranscriptSegment]:
    raw = json.loads((run_dir / "text" / f"{freeze.doc_id_for(url)}.json").read_text("utf-8"))
    return [TranscriptSegment(a, b, text) for a, b, text in raw]


def test_the_guest_check_and_the_captions_decide_which_video_is_taken(run_dir: Path) -> None:
    guest_id, host_id = (freeze.doc_id_for(u) for u in (GUEST_URL, HOST_URL))
    decisions = {r["doc_id"]: r["decision"] for r in core.read_jsonl(run_dir / "guests.jsonl")}
    assert decisions == {guest_id: "guest", host_id: "not_guest"}
    docs = {d["doc_id"]: d for d in core.read_jsonl(run_dir / "documents.jsonl")}
    assert (docs[guest_id]["taken"], docs[guest_id]["code"]) == (True, "OK")
    assert (docs[host_id]["taken"], docs[host_id]["code"]) == (False, "V_not_guest")
    # Each video was downloaded once. take-videos used the stored captions.
    assert CAPTION_CALLS == [GUEST_URL, HOST_URL]
    # The guest check saw the captions. The host video cannot give a passage.
    passages = list(core.read_jsonl(run_dir / "passages.jsonl"))
    assert {p["doc_id"] for p in passages if p["doc_id"] in (guest_id, host_id)} == {guest_id}


def test_gates_g2_and_g3_pass_for_the_video_quote_and_reject_a_changed_negation(
    run_dir: Path,
) -> None:
    guest_id = freeze.doc_id_for(GUEST_URL)
    passage_ids = {
        p["passage_id"]
        for p in core.read_jsonl(run_dir / "passages.jsonl")
        if p["doc_id"] == guest_id
    }
    rows = [
        g
        for g in core.read_jsonl(run_dir / "gates.jsonl")
        if g["statement_id"].split("|")[0] in passage_ids
    ]
    by_gate = {g["gate"]: g for g in rows}
    assert by_gate, "the video quote was not checked by the gates"
    assert by_gate["G2"]["pass"] and by_gate["G3"]["pass"]
    assert "t=" in by_gate["G2"]["detail"]  # the URL has the time parameter
    segments = stored_segments(run_dir, GUEST_URL)
    video_id = GUEST_URL.split("=")[1]
    # A removed negation keeps the similarity high, so G2 accepts it. G3 must reject it.
    changed = QUOTE.replace("Je ne vois aucune", "Je vois une")
    assert gates.g2_captions(changed, QUOTE, segments, video_id)[0]
    ok, detail = gates.g3_terms(changed, QUOTE, segments)
    assert not ok and "negation" in detail
    assert gates.g3_terms(QUOTE, QUOTE, segments)[0]


def test_a_video_quote_with_another_speaker_is_not_verified_and_leaves_the_packets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def other_speaker(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        status, data = _fake_vertex_post(url, body, headers)
        return status, data.replace(b"Jean Dupuis", b"Paul Verdier")

    vertex = {"post": other_speaker, "token": lambda: "test-token", "sleep": lambda s: None}
    monkeypatch.setattr(retrieval_cli, "_vertex", lambda: vertex)
    run, work = tmp_path / "run", tmp_path / "work"
    work.mkdir()
    build_run(run, work, '{"speaker":1}')
    (check,) = core.read_jsonl(run / "video_checks.jsonl")
    assert check["verdict"] == "not_verified" and "Paul Verdier" in check["gemini_speaker"]
    # The statement stays selected, but no packet holds it and it sets no value.
    selected = {
        r["statement_id"] for r in core.read_jsonl(run / "selection.jsonl") if r["selected"]
    }
    assert check["statement_id"] in selected
    index = {r["statement_id"] for r in core.read_jsonl(run / "packet_index.jsonl")}
    assert check["statement_id"] not in index
    step(run, "evidence")
    cell = cells_of(run)["alpha|t-01"]
    assert cell["not_verified"] == [check["statement_id"]]
    assert "youtube" not in json.dumps(cell["quote"])
    assert "evidence.json" in step(run, "replay")


# --- the screening waves ----------------------------------------------------------------------


def pairs_of(path: Path) -> set[tuple[str, str]]:
    return {(a, b) for a, b in core.load_json(path)}


def test_a_later_wave_has_its_own_file_and_the_merge_joins_the_waves(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(find, "SCREEN_STEP", 1)  # a wave screens one passage in each cell
    run, work = tmp_path / "run", tmp_path / "work"
    work.mkdir()
    prepare_run(run, work)
    # The first two waves reject each pair: each cell keeps a gap, so the next wave goes on.
    screen_wave(run, work, 1, rejecter)
    assert not (run / "screening.jsonl").exists()  # wave 2 reads the locked wave file
    screen_wave(run, work, 2, rejecter)
    screen_wave(run, work, 3)
    pairs = [pairs_of(work / f"pairs-w{n}.json") for n in (1, 2, 3)]
    assert all(pairs) and not (pairs[0] & pairs[1] or pairs[1] & pairs[2] or pairs[0] & pairs[2])
    waves = [list(core.read_jsonl(run / f"screening_w{n}.jsonl")) for n in (1, 2, 3)]
    assert [len(w) for w in waves] == [len(p) for p in pairs]
    # A wave did not overwrite an earlier wave, and each file is locked.
    for n in (1, 2, 3):
        core.check_lock(run, f"screening_w{n}.jsonl")
    out = step(run, "merge-screening")
    assert f"{sum(len(w) for w in waves)} lines" in out
    merged = list(core.read_jsonl(run / "screening.jsonl"))
    assert merged == sorted(
        (r for w in waves for r in w), key=lambda r: (r["mask_key"], r["item_id"])
    )
    core.check_lock(run, "screening.jsonl")
    # The merge is done once.
    assert "FileExistsError" in repr(
        runner.invoke(app, [*options(run), "merge-screening"]).exception
    )


def test_the_merge_refuses_a_pair_in_two_waves(run_dir: Path) -> None:
    (run_dir / "screening.jsonl").unlink()
    rows = list(core.read_jsonl(run_dir / "screening_w1.jsonl"))
    core.write_jsonl(run_dir / "screening_w2.jsonl", rows[:1])
    core.lock(run_dir, "screening_w2.jsonl")
    with pytest.raises(ValueError, match="more than one wave"):
        batches.merge_screening(run_dir)


def test_the_merge_refuses_a_gap_and_an_unlocked_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="gap or none"):
        batches.merge_screening(tmp_path)
    core.write_jsonl(tmp_path / "screening_w2.jsonl", [])
    with pytest.raises(ValueError, match="gap or none"):
        batches.merge_screening(tmp_path)
    core.write_jsonl(tmp_path / "screening_w1.jsonl", [])
    with pytest.raises(ValueError, match="not locked"):
        batches.merge_screening(tmp_path)


# --- commands for the checks after the screening ----------------------------------------------


def test_the_recall_test_has_a_command_for_each_step(run_dir: Path, tmp_path: Path) -> None:
    work = tmp_path / "work"
    chosen = work / "recall_docs.json"
    step(run_dir, "recall-documents", "--out", str(chosen))
    docs = core.load_json(chosen)
    # alpha: one page of O, one video of V, one page of W. beta: one page of O, one of W.
    assert docs == sorted(docs) and len(docs) == 5
    assert freeze.doc_id_for(HOST_URL) not in docs  # a video that is not taken
    # A second test does not take the same documents again.
    again = work / "recall_docs_2.json"
    step(run_dir, "recall-documents", "--out", str(again), "--exclude", str(chosen))
    assert core.load_json(again) == []
    out = step(
        run_dir,
        "read-batches",
        "--out-dir",
        str(work / "recall"),
        "--prefix",
        "recall",
        "--only",
        str(chosen),
    )
    assert "5 documents" in out
    ans = answers(work / "recall.jsonl", work / "recall", reader)
    step(
        run_dir,
        "check-reading",
        "--answers",
        str(ans),
        "--out",
        "extracts_recall.jsonl",
        "--rejected",
        "recall_rejected.jsonl",
    )
    # The extracts of the run are not changed.
    assert (run_dir / "extracts.jsonl").exists()
    out = step(run_dir, "recall")
    report = core.load_json(run_dir / "recall.json")
    assert report["pass"] is True and report["total"]["recall"] == 1.0
    assert '"pass":true' in out


def test_the_second_screening_has_commands_and_a_disagreement_report(
    run_dir: Path, tmp_path: Path
) -> None:
    work = tmp_path / "work"
    step(run_dir, "screen-pairs", "--second", "--pairs", str(work / "p2.json"))
    step(
        run_dir,
        "screen-batches",
        "--out-dir",
        str(work / "s2"),
        "--pairs",
        str(work / "p2.json"),
        "--tasks",
        str(work / "t2.json"),
        "--prefix",
        "screen2",
    )
    ans = answers(work / "s2.jsonl", work / "s2", screener)
    step(run_dir, "check-screening", "--answers", str(ans), "--tasks", str(work / "t2.json"),
         "--second")  # fmt: skip
    first = list(core.read_jsonl(run_dir / "screening.jsonl"))
    second = list(core.read_jsonl(run_dir / "screening_2.jsonl"))
    assert 0 < len(second) <= len(first)
    out = step(run_dir, "screening-disagreement")
    report = core.load_json(run_dir / "screening_disagreement.json")
    assert report["groups"]["total"]["cases"] == len(second)
    assert report["groups"]["total"]["differences"] == 0  # the same fake screener
    assert report["flagged"] == [] and '"flagged":[]' in out


def test_the_live_queries_have_a_builder_and_a_check(run_dir: Path, tmp_path: Path) -> None:
    out = step(run_dir, "live-queries")
    expected = core.load_json(run_dir / "live_queries.json")
    core.check_lock(run_dir, "live_queries.json")
    # The cell beta|t-02 has no statement. It gets the three queries L1, L2 and L3.
    assert "1 weak cells, 3 queries" in out
    assert [(q["candidate_id"], q["item_id"], q["nr"]) for q in expected] == [
        ("beta", "t-02", "L1"),
        ("beta", "t-02", "L2"),
        ("beta", "t-02", "L3"),
    ]
    assert expected[1]["query"] == '"Marie Lenoir" cotisations patronales'
    assert expected[1]["hosts"] == ["lcp.fr", "publicsenat.fr"]
    lines = [
        {
            "candidate_id": q["candidate_id"],
            "tool": q["tool"],
            "query": q["query"],
            "stream": "L",
            "outlet": "web",
            "n_results": 5,
            "http_code": 200,
        }
        for q in expected[:2]
    ]
    path = tmp_path / "lines.jsonl"
    core.write_jsonl(path, lines)
    out = step(run_dir, "check-live-queries", "--lines", str(path))
    assert "1 rejected lines" in out  # the query L3 is missing
    assert len(list(core.read_jsonl(run_dir / "queries_search.jsonl"))) == 2
    core.check_lock(run_dir, "queries_search.jsonl")


def test_the_reports_command_writes_the_three_report_files(run_dir: Path, tmp_path: Path) -> None:
    step(run_dir, "evidence")
    old = tmp_path / "old.json"
    core.write_json(old, {"alpha|t-01": 0.5, "beta|t-01": -1.0})
    out = step(run_dir, "reports", "--old", str(old))
    for name in ("comparison.jsonl", "owner_list.json", "bias.json"):
        assert (run_dir / name).exists() and name in out
