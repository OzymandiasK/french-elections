"""Offline tests of the batch script of the retrieval protocol v1."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from french_elections.retrieval import batch, core


def _folder(root: Path, name: str) -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "INSTRUCTION.md").write_text("Lis et marque.\n", encoding="utf-8")
    (folder / "b.txt").write_text("deuxième\n", encoding="utf-8")
    (folder / "a.txt").write_text("premier\n", encoding="utf-8")
    return folder


def test_requests_are_sorted_and_stable(tmp_path: Path) -> None:
    folders = [_folder(tmp_path, "z2"), _folder(tmp_path, "a1")]
    first = batch.write_requests(folders, "claude-sonnet-5-5", tmp_path / "r1.jsonl")
    second = batch.write_requests(folders[::-1], "claude-sonnet-5-5", tmp_path / "r2.jsonl")
    assert first == second
    rows = list(core.read_jsonl(tmp_path / "r1.jsonl"))
    assert [r["custom_id"] for r in rows] == ["a1", "z2"]
    params = rows[0]["params"]
    assert params["system"] == "Lis et marque.\n"
    assert params["messages"][0]["content"] == "=== a.txt ===\npremier\n=== b.txt ===\ndeuxième\n"
    assert params["output_config"] == {"effort": "high"}


def test_unknown_model_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        batch.folder_request(_folder(tmp_path, "x"), "claude-unknown")


def test_key_is_read_from_env_file(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("OTHER=1\nexport ANTHROPIC_API_KEY='abc'\n", encoding="utf-8")
    assert batch._api_key(env) == "abc"
    env.write_text("OTHER=1\n", encoding="utf-8")
    with pytest.raises(RuntimeError):
        batch._api_key(env)


def test_estimate_uses_batch_prices() -> None:
    assert batch.estimate_usd("claude-sonnet-5-5", 1_000_000, 1_000_000) == 6.0
    assert batch.estimate_usd("claude-opus-5-5", 500_000, 100_000) == 2.0


def test_answer_lines_skip_text_that_is_not_json() -> None:
    text = '```\n{"a": 1}\nnot json\n{"b": \n[1]\n{"c": "x"}\n```'
    assert batch.answer_lines({"text": text}) == [{"a": 1}, {"c": "x"}]


def test_collect_writes_sorted_answers(tmp_path: Path) -> None:
    requests = tmp_path / "req.jsonl"
    batch.write_requests(
        [_folder(tmp_path, "b"), _folder(tmp_path, "a")], "claude-sonnet-5-5", requests
    )
    core.write_json(requests.with_suffix(".batch.json"), {"batch_id": "x", "requests_sha256": ""})

    def ok(custom_id: str) -> SimpleNamespace:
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

    states = iter(["in_progress", "ended"])
    fake = SimpleNamespace(
        messages=SimpleNamespace(
            batches=SimpleNamespace(
                retrieve=lambda _id: SimpleNamespace(processing_status=next(states)),
                results=lambda _id: [ok("b"), ok("a")],
            )
        )
    )
    result = batch.collect(requests, tmp_path / "ans.jsonl", client=fake, sleep=lambda _s: None)
    assert [r["custom_id"] for r in core.read_jsonl(tmp_path / "ans.jsonl")] == ["a", "b"]
    assert result["succeeded"] == 2
    assert result["usd"] == round(batch.estimate_usd("claude-sonnet-5-5", 200, 20), 4)
