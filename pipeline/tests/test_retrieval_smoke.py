"""Offline smoke test of the whole chain of the retrieval protocol v1.

A tiny fake run (2 candidates, 2 items, 4 documents) goes through each step with the
command line: init, finish-documents, find, mask, screening, selection, gates, coding A and B,
adjudication, agreement, evidence and replay. Fake agents read only their input folder and
write answers in the format of the real agents. No network and no model.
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
from french_elections.retrieval import cli as retrieval_cli
from french_elections.retrieval import core, freeze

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


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(retrieval_cli, "_fetch", _fake_fetch)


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


def build_run(run_dir: Path, work: Path) -> None:
    """Run every step up to the locked coding files and the adjudication."""
    step(run_dir, "init", "--lock-time", LOCK_TIME)
    make_documents(run_dir)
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
    step(run_dir, "screen-pairs", "--pairs", str(work / "pairs.json"))
    step(
        run_dir,
        "screen-batches",
        "--out-dir",
        str(work / "screen"),
        "--pairs",
        str(work / "pairs.json"),
        "--tasks",
        str(work / "tasks.json"),
    )
    scr = answers(work / "screen.jsonl", work / "screen", screener)
    step(run_dir, "check-screening", "--answers", str(scr), "--tasks", str(work / "tasks.json"))
    assert "selected" in step(run_dir, "select")
    step(run_dir, "gates", "--today", TODAY)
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


@pytest.mark.parametrize("name", ["screening.jsonl", "coding_b.jsonl", "gates.jsonl"])
def test_a_changed_locked_file_fails_the_replay(run_dir: Path, name: str) -> None:
    path = run_dir / name
    path.write_bytes(path.read_bytes() + b"\n")
    assert "FAILED" in step(run_dir, "replay", code=1)


def test_a_changed_evidence_file_fails_the_replay(run_dir: Path) -> None:
    step(run_dir, "evidence")
    path = run_dir / "evidence.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert "FAILED" in step(run_dir, "replay", code=1)
