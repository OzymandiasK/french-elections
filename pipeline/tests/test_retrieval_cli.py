"""Offline tests of the retrieval command line and of the run init step."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from french_elections.cli import app
from french_elections.retrieval import batch, core, freeze, run
from french_elections.retrieval import cli as retrieval_cli

SMOKE = Path(__file__).parent / "fixtures" / "retrieval" / "smoke"
LOCK = datetime.fromisoformat("2026-12-17T20:50:00+01:00")
runner = CliRunner()
COMMANDS = [
    "init",
    "freeze-official",
    "freeze-press",
    "list-videos",
    "guest-captions",
    "take-videos",
    "freeze-speeches",
    "import-owner-files",
    "finish-documents",
    "find-patterns",
    "read-batches",
    "check-reading",
    "recall-documents",
    "recall",
    "union",
    "speaker-batches",
    "dedupe",
    "screen-batches",
    "check-screening",
    "merge-screening",
    "screening-disagreement",
    "live-queries",
    "check-live-queries",
    "live-branch",
    "select",
    "gates",
    "coder-batches",
    "check-coding",
    "batch-requests",
    "batch-count",
    "batch-submit",
    "batch-collect",
    "values",
    "agreement",
    "evidence",
    "reports",
    "replay",
]


def files() -> list[Path]:
    return [SMOKE / "codebook.json", SMOKE / "frame.json"]


def test_init_writes_a_canonical_locked_run_json(tmp_path: Path) -> None:
    codebook = SMOKE / "codebook.json"
    first = run.init_run(tmp_path / "a", LOCK, files=files(), codebook_path=codebook)
    run.init_run(tmp_path / "b", LOCK, files=files(), codebook_path=codebook)
    assert (tmp_path / "a" / "run.json").read_bytes() == (tmp_path / "b" / "run.json").read_bytes()
    assert first["t0"] == "2026-12-18T00:00:00+01:00"
    assert first["seed"] == first["run_id"] == "fe-retrieval-v1-2026-12-18"
    assert first["first_domain"] == "economy_tax"
    assert first["models"] == {"claude": batch.SETTINGS, "coder_b": "gemini-hydrogen"}
    hashes = first["hashes"]
    assert isinstance(hashes, dict)
    names = {Path(k).name for k in hashes}
    assert {"codebook.json", "frame.json", "core.py", "run.py", "cli.py"} <= names
    assert set(first["instructions"]) == set(run.INSTRUCTIONS)  # type: ignore[arg-type]
    core.check_lock(tmp_path / "a", "run.json")


def test_init_refuses_a_second_run_json_and_takes_a_given_domain(tmp_path: Path) -> None:
    run.init_run(tmp_path, LOCK, "health", files=files())
    assert core.load_json(tmp_path / "run.json")["first_domain"] == "health"
    before = (tmp_path / "run.json").read_bytes()
    with pytest.raises(FileExistsError):
        run.init_run(tmp_path, LOCK, files=files())
    assert (tmp_path / "run.json").read_bytes() == before


def test_init_needs_a_time_zone(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="time zone"):
        run.init_run(tmp_path, datetime(2026, 12, 17, 20, 50), files=files())


def test_every_step_has_a_command() -> None:
    result = runner.invoke(app, ["retrieval", "--help"])
    assert result.exit_code == 0
    for name in COMMANDS:
        assert name in result.output
    assert "retrieval" in runner.invoke(app, ["--help"]).output


def test_replay_exits_with_1_when_a_lock_is_missing(tmp_path: Path) -> None:
    args = ["retrieval", "--run-dir", str(tmp_path), "replay"]
    result = runner.invoke(app, args)
    assert result.exit_code == 1 and "FAILED" in result.output


def _folder(root: Path, name: str) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "INSTRUCTION.md").write_text("Lis.\n", encoding="utf-8")
    (folder / "a.txt").write_text("texte\n", encoding="utf-8")
    return folder


def _fake_client(calls: list[str]) -> SimpleNamespace:
    def result(custom_id: str) -> SimpleNamespace:
        usage = SimpleNamespace(input_tokens=100, output_tokens=10)
        message = SimpleNamespace(
            content=[SimpleNamespace(type="text", text='{"k": 1}')],
            stop_reason="end_turn",
            model="claude-sonnet-5-5",
            usage=usage,
        )
        return SimpleNamespace(
            custom_id=custom_id, result=SimpleNamespace(type="succeeded", message=message)
        )

    def create(requests: list[dict[str, str]]) -> SimpleNamespace:
        calls.append("create")
        return SimpleNamespace(id="msgbatch_test")

    batches = SimpleNamespace(
        create=create,
        retrieve=lambda _id: SimpleNamespace(processing_status="ended"),
        results=lambda _id: [result("a1")],
    )
    messages = SimpleNamespace(
        count_tokens=lambda **_: SimpleNamespace(input_tokens=500), batches=batches
    )
    return SimpleNamespace(messages=messages)


def test_batch_commands_need_yes_and_print_no_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(batch, "_client", lambda: _fake_client(calls))
    _folder(tmp_path / "f", "a1")
    req, ans = tmp_path / "req.jsonl", tmp_path / "ans.jsonl"
    out = runner.invoke(
        app,
        ["retrieval", "batch-requests", "--folders", str(tmp_path / "f"), "--requests", str(req)],
    )
    assert out.exit_code == 0 and "1 requests" in out.output
    assert (
        "input tokens 500"
        in runner.invoke(app, ["retrieval", "batch-count", "--requests", str(req)]).output
    )
    refused = runner.invoke(app, ["retrieval", "batch-submit", "--requests", str(req)])
    assert refused.exit_code == 2 and calls == []
    sent = runner.invoke(app, ["retrieval", "batch-submit", "--requests", str(req), "--yes"])
    assert "msgbatch_test" in sent.output and calls == ["create"]
    done = runner.invoke(
        app, ["retrieval", "batch-collect", "--requests", str(req), "--answers", str(ans)]
    )
    assert done.exit_code == 0 and '"succeeded":1' in done.output
    assert [r["custom_id"] for r in core.read_jsonl(ans)] == ["a1"]


def test_an_environment_key_stops_the_batch_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _folder(tmp_path / "f", "a1")
    req = tmp_path / "req.jsonl"
    batch.write_requests([tmp_path / "f" / "a1"], "claude-sonnet-5-5", req)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret-value-for-test")
    out = runner.invoke(app, ["retrieval", "batch-count", "--requests", str(req)])
    assert out.exit_code == 1 and "ANTHROPIC_API_KEY" in out.output
    assert "secret-value-for-test" not in out.output


def test_import_owner_files_then_finish_documents_writes_programmes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_dir, folder = tmp_path / "run", tmp_path / "owner"
    run_dir.mkdir()
    folder.mkdir()
    core.write_json(
        run_dir / "run.json",
        {"run_id": "t", "seed": "fe-retrieval-v1-2026-12-19", "t0": "2026-12-19T00:00:00+01:00"},
    )
    core.lock(run_dir, "run.json")
    fixture = Path(__file__).parent / "fixtures" / "retrieval" / "freeze" / "programme.pdf"
    (folder / "programme.pdf").write_bytes(fixture.read_bytes())
    core.write_json(
        folder / "sources.json",
        [
            {
                "file": "programme.pdf",
                "url": "https://marielenoir.fr/programme.pdf",
                "date_seen": "2026-12-18",
            }
        ],
    )
    monkeypatch.setattr(
        retrieval_cli,
        "_fetch",
        lambda: lambda url, byte_range=None: freeze.Fetched(url, 404, b"", "A_gone"),
    )
    base = ["retrieval", "--run-dir", str(run_dir), "--frame", str(SMOKE / "frame.json")]
    out = runner.invoke(
        app, [*base, "import-owner-files", "--folder", str(folder), "--candidate", "beta"]
    )
    assert out.exit_code == 0 and "beta: 1 rows, 1 taken" in out.output
    out = runner.invoke(app, [*base, "finish-documents"])
    assert out.exit_code == 0 and "programme beta: yes" in out.output
    assert "programme alpha: no" in out.output
    assert (run_dir / "programmes.json").exists()
    core.check_lock(run_dir, "programmes.json")
    bad = runner.invoke(
        app, [*base, "import-owner-files", "--folder", str(tmp_path), "--candidate", "beta"]
    )
    assert bad.exit_code == 1 and "FAILED" in bad.output


def test_live_branch_copies_run_json_documents_and_texts(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    (run_dir / "text").mkdir(parents=True)
    core.write_json(run_dir / "run.json", {"run_id": "t", "seed": "s", "t0": "2026-12-19"})
    core.lock(run_dir, "run.json")
    rows = [{"doc_id": "d-1", "taken": True}, {"doc_id": "d-2", "taken": False}]
    core.write_jsonl(run_dir / "documents_live.jsonl", rows)
    (run_dir / "text" / "d-1.txt").write_text("texte\n", encoding="utf-8")
    base = ["retrieval", "--run-dir", str(run_dir)]
    refused = runner.invoke(app, [*base, "live-branch"])
    assert refused.exit_code != 0  # documents_live.jsonl is not locked
    core.lock(run_dir, "documents_live.jsonl")
    out = runner.invoke(app, [*base, "live-branch"])
    assert out.exit_code == 0 and "live: 1 documents" in out.output
    live = run_dir / core.LIVE_DIR
    core.check_lock(live, "run.json")
    core.check_lock(live, "documents.jsonl")
    assert [d["doc_id"] for d in core.read_jsonl(live / "documents.jsonl")] == ["d-1"]
    assert (live / "text" / "d-1.txt").read_text(encoding="utf-8") == "texte\n"
    assert runner.invoke(app, [*base, "live-branch"]).exit_code != 0  # never twice
