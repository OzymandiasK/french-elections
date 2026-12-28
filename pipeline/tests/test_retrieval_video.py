"""Tests of the video check on Vertex AI (decision D37). Offline: fake answers, no gcloud."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from french_elections.retrieval import core, video

SMOKE = Path(__file__).parent / "fixtures" / "retrieval" / "smoke"
QUOTE = "Je ne vois aucune raison de renoncer à rétablir un impôt sur la fortune."
INTRO = "Bonjour, nous recevons Jean Dupuis ce matin."
TASKS = {
    "agrees": QUOTE,
    "negation": QUOTE,
    "speaker": QUOTE,
    "missing": QUOTE,
    "words": "Nous baisserons les cotisations patronales de dix points dès la première année.",
}


def plain(text: str) -> str:
    """Remove the colour codes from the output of a command."""
    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def answer(
    text: str, speaker: str = "Jean Dupuis", known: str = "banner", role: str = "other"
) -> dict[str, Any]:
    """Return a Vertex AI answer in JSON form: a journalist, then the speaker."""
    segments = [
        {
            "speaker": "unknown",
            "how_known": "unknown",
            "role": "interviewer",
            "start_sec": 0,
            "text": INTRO,
        },
        {"speaker": speaker, "how_known": known, "role": role, "start_sec": 5, "text": text},
    ]
    body = json.dumps({"segments": segments, "banners": []}, ensure_ascii=False)
    return {
        "candidates": [{"content": {"parts": [{"text": body}]}}],
        "usageMetadata": {"promptTokenCount": 10000, "candidatesTokenCount": 1000},
    }


ANSWERS = {
    "agrees": answer("Merci. " + QUOTE.replace("rétablir", "rétablir enfin") + " Voilà."),
    "negation": answer(QUOTE.replace("Je ne vois aucune", "Je vois une")),
    "speaker": answer(QUOTE, speaker="unknown"),
    "words": answer("Nous parlerons de la dette publique et des retraites demain."),
}


def make_tasks(run_dir: Path) -> None:
    rows = [
        {"statement_id": f"{key}|t-01", "passage_id": key, "candidate_id": "alpha",
         "item_id": "t-01", "video_id": key, "t0": 10.0, "t1": 16.0, "clip": f"{key}-0-31",
         "display": text}
        for key, text in sorted(TASKS.items())
    ]  # fmt: skip
    core.write_jsonl(run_dir / "video_tasks.jsonl", rows)
    core.lock(run_dir, "video_tasks.jsonl")


def fake_post(answers: dict[str, Any], calls: list[str]) -> video.Post:
    def post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        assert url == video.ENDPOINT and headers["Authorization"] == "Bearer secret-token"
        request = json.loads(body)
        uri = request["contents"][0]["parts"][0]["fileData"]["fileUri"]
        key = uri.split("=")[1]
        calls.append(key)
        if key not in answers:
            return 404, b"not found secret-token"
        return 200, json.dumps(answers[key]).encode()

    return post


def ask(run_dir: Path, answers: dict[str, Any], calls: list[str], **kw: Any) -> dict[str, Any]:
    return video.ask_vertex(
        run_dir,
        kw.pop("limit_usd", 20),
        post=fake_post(answers, calls),
        token=lambda: "secret-token",
        sleep=lambda s: None,
        log=lambda line: calls.append("log " + line),
        **kw,
    )


def test_the_judge_gives_one_verdict_for_each_fake_answer(tmp_path: Path) -> None:
    make_tasks(tmp_path)
    calls: list[str] = []
    ask(tmp_path, ANSWERS, calls)
    rows = video.check_videos(tmp_path, SMOKE / "frame.json", SMOKE / "identity.json")
    verdicts = {r["statement_id"].split("|")[0]: (r["verdict"], r["reason"]) for r in rows}
    assert verdicts == {
        "agrees": ("verified", "ok"),
        "missing": ("not_verified", "no_answer"),
        "negation": ("not_verified", "misquote"),
        "speaker": ("not_verified", "speaker"),
        "words": ("not_verified", "words"),
    }
    ok = next(r for r in rows if r["reason"] == "ok")
    assert ok["gemini_speaker"] == "Jean Dupuis" and "enfin" in ok["gemini_text"]
    assert ok["prompt_sha256"] == core.sha256_text(video.PROMPT)
    core.check_lock(tmp_path, "video_checks.jsonl")
    # The token is not in a stored file or in the log.
    stored = "".join(p.read_text() for p in (tmp_path / "video").glob("*.json"))
    assert "secret-token" not in stored and "secret-token" not in "".join(calls)
    request = json.loads((tmp_path / "video" / "agrees-0-31.json").read_text())["request"]
    assert request["generationConfig"]["responseMimeType"] == "application/json"


def test_the_ask_resumes_and_stops_at_the_cost_limit(tmp_path: Path) -> None:
    make_tasks(tmp_path)
    calls: list[str] = []
    # One answer costs 10000 * 1.5e-6 + 1000 * 7.5e-6 = 0.0225 USD.
    # The clip "missing" gets HTTP 404: no file and no cost.
    result = ask(tmp_path, ANSWERS, calls, limit_usd=0.03)
    assert result["stop"] == "cost" and result["stored"] == 2
    assert [c for c in calls if not c.startswith("log")] == ["agrees", "missing", "negation"]
    # The resume skips each clip with a file.
    calls.clear()
    result = ask(tmp_path, ANSWERS, calls, max_clips=1)
    assert [c for c in calls if not c.startswith("log")] == ["missing"]
    assert result["stop"] == "max" and result["stored"] == 2
    calls.clear()
    result = ask(tmp_path, ANSWERS, calls)
    assert [c for c in calls if not c.startswith("log")] == ["missing", "speaker", "words"]
    assert result["stop"] == "" and result["stored"] == 4 and result["cost_usd"] == 0.09


def test_the_ask_refuses_a_limit_above_20_usd(tmp_path: Path) -> None:
    make_tasks(tmp_path)
    with pytest.raises(ValueError, match="20 or less"):
        ask(tmp_path, ANSWERS, [], limit_usd=20.01)


def test_the_ask_retries_an_error_5xx_and_stops_after_three_answers_429(tmp_path: Path) -> None:
    make_tasks(tmp_path)
    statuses = iter([503, 200, 429, 429, 429])
    sent: list[int] = []

    def post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
        status = next(statuses)
        sent.append(status)
        return status, json.dumps(ANSWERS["agrees"]).encode() if status == 200 else b"busy"

    result = video.ask_vertex(
        tmp_path, 20, post=post, token=lambda: "t", sleep=lambda s: None, log=lambda s: None
    )
    assert sent == [503, 200, 429, 429, 429]
    assert result["stop"] == "quota" and result["stored"] == 1


def test_only_verified_video_statements_go_to_the_packets() -> None:
    statements = [
        {"statement_id": "v1|t", "stream": "V"},
        {"statement_id": "v2|t", "stream": "V"},
        {"statement_id": "o1|t", "stream": "O"},
    ]
    checks = [
        {"statement_id": "v1|t", "verdict": "verified"},
        {"statement_id": "v2|t", "verdict": "not_verified"},
    ]
    kept = [s["statement_id"] for s in video.verified_only(statements, checks)]
    assert kept == ["v1|t", "o1|t"]
    selection = [{"statement_id": s["statement_id"], "selected": True} for s in statements]
    assert video.not_verified(statements, selection, checks) == {"v2|t"}
    assert video.not_verified(statements, selection, []) == {"v1|t", "v2|t"}


def test_the_command_needs_yes_and_a_limit_of_20_usd_or_less(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from french_elections.cli import app

    # GitHub Actions turns the colours on. A colour code can split "--yes".
    base = ["retrieval", "--run-dir", str(tmp_path), "video-ask"]
    result = CliRunner().invoke(app, [*base, "--limit-usd", "5"])
    assert result.exit_code != 0 and "--yes" in plain(result.output)
    result = CliRunner().invoke(app, [*base, "--limit-usd", "25", "--yes"])
    assert result.exit_code != 0 and "20 or less" in plain(result.output)


def test_a_speaker_named_without_a_banner_or_words_does_not_agree(tmp_path: Path) -> None:
    """No face or voice recognition: the name must come from a banner or from words."""
    make_tasks(tmp_path)
    answers = {**ANSWERS, "agrees": answer(QUOTE, known="face")}
    ask(tmp_path, answers, [])
    rows = video.check_videos(tmp_path, SMOKE / "frame.json", SMOKE / "identity.json")
    agrees = next(r for r in rows if r["statement_id"].startswith("agrees"))
    assert (agrees["verdict"], agrees["reason"]) == ("not_verified", "speaker")
    assert "Do not recognise a person by the face or the voice" in video.PROMPT


def test_the_single_interviewee_agrees_without_a_name(tmp_path: Path) -> None:
    """Way 2: the only person who answers is the guest that the guest check found."""
    make_tasks(tmp_path)
    answers = {
        **ANSWERS,
        "agrees": answer(QUOTE, speaker="unknown", known="unknown", role="interviewee"),
        "speaker": answer(QUOTE, speaker="unknown", known="unknown", role="interviewer"),
    }
    ask(tmp_path, answers, [])
    rows = video.check_videos(tmp_path, SMOKE / "frame.json", SMOKE / "identity.json")
    got = {r["statement_id"].split("|")[0]: r["reason"] for r in rows}
    assert got["agrees"] == "ok" and got["speaker"] == "speaker"
    # A second interviewee in the clip: the role alone is not enough.
    one = {"speaker": "unknown", "how_known": "unknown", "role": "interviewee", "text": "Oui."}
    two = {**one, "role": "second_interviewee"}
    names = {"part": [], "whole": []}
    assert video.speaker_agrees([one], 0, names)
    assert not video.speaker_agrees([one, two], 0, names)
