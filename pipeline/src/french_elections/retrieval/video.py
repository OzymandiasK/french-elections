"""Video check of stream V on Vertex AI (owner decision D37).

The captions find the passages (gates G2 and G3). Then ``gemini-3.8-flash`` watches each clip
of a video quote that passed the gates and gives the words and the speakers. A video quote
counts only when the words and the speaker of the model agree with it. Each other video
quote stays "not verified" and does not go to the coders.

The steps:
1. :func:`video_tasks` writes ``video_tasks.jsonl`` (locked).
2. :func:`ask_vertex` sends each clip to Vertex AI and stores one file in ``video/``.
3. :func:`check_videos` judges the stored answers and writes ``video_checks.jsonl`` (locked).

Only step 2 uses the network. The tests give a fake ``post`` and a fake ``token``.
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from french_elections.ingestion.youtube import TranscriptSegment
from french_elections.retrieval import core, gates, mask
from french_elections.retrieval.selection import failed_gates

MODEL = "gemini-3.8-flash"
PROJECT = "french-elections-video"
ENDPOINT = (
    f"https://aiplatform.googleapis.com/v1/projects/{PROJECT}/locations/global"
    f"/publishers/google/models/{MODEL}:generateContent"
)
LEAD = 15
TAIL = 15
MAX_LIMIT_USD = 20.0
PRICE_INPUT = 1.50e-6
PRICE_OUTPUT = 7.50e-6
QUOTA_STOPS = 3
TRIES = 4
MIN_WORDS = 85  # percent of the display words that must be in the span, in order
PROMPT = """Watch this video clip. Use the video itself, picture and sound. Do not use captions or a transcript.

Answer these points:
1. Write word for word, in French, what is said in the clip. Start a new line each time the speaker changes, and begin the line with the speaker.
2. Name each speaker. Say how you know: "banner" (a name banner on screen), "other_person" (another person says the name), "self" (the speaker says the name), or "unknown". Do not recognise a person by the face or the voice. If no banner and no words give the name, write "unknown".
3. Give the role of each speaker in the talk: "interviewer" (asks the questions), "interviewee" (the person who answers), "second_interviewee" (a second person who also answers), "other", or "unknown".
4. Write the exact text of any name banner shown on screen.
5. Give the time in the video where each speaker starts.

Do not correct or shorten the speech. Write "not audible" where you cannot hear.
Give the answer as JSON: "segments" (one for each speaker turn: "speaker", "how_known", "role", "start_sec", "text") and "banners" (the banner texts)."""  # noqa: E501
_STRING = {"type": "STRING"}
# No face or voice recognition (limit of the owner): a speaker counts only if a banner or words
# on the clip give the name.
KNOWN_FROM = ("banner", "other_person", "self")
# The guest check found that the candidate is the guest of the video. So the single person who
# answers the questions in the clip is the candidate, unless a banner or words name another one.
ROLES = ("interviewer", "interviewee", "second_interviewee", "other", "unknown")
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "segments": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "speaker": _STRING,
                    "how_known": {
                        "type": "STRING",
                        "enum": [*KNOWN_FROM, "unknown"],
                    },
                    "role": {"type": "STRING", "enum": list(ROLES)},
                    "start_sec": {"type": "NUMBER"},
                    "text": _STRING,
                },
                "required": ["speaker", "how_known", "role", "start_sec", "text"],
            },
        },
        "banners": {"type": "ARRAY", "items": _STRING},
    },
    "required": ["segments", "banners"],
}

Post = Callable[[str, bytes, dict[str, str]], tuple[int, bytes]]
Row = dict[str, Any]


# --- tasks ------------------------------------------------------------------------------------


def video_tasks(run_dir: Path, statements: Iterable[Mapping[str, Any]]) -> list[Row]:
    """Write ``video_tasks.jsonl`` and lock it: one row for each selected video quote.

    A row is a statement of stream V that is selected and that passed all gates. ``t0`` is
    the start of the first caption segment of the G2 match, ``t1`` the end of the last one.
    Statements with the same clip share one ``clip`` key, so the model sees each clip once.
    """
    for name in ("selection.jsonl", "gates.jsonl"):
        core.check_lock(run_dir, name)
    selected = {r["statement_id"] for r in core.read_jsonl(run_dir / "selection.jsonl")
                if r["selected"]}  # fmt: skip
    gate_rows = list(core.read_jsonl(run_dir / "gates.jsonl"))
    checked = {g["statement_id"] for g in gate_rows}
    failed = failed_gates(gate_rows)
    rows = []
    for s in statements:
        sid = s["statement_id"]
        if s["stream"] != "V" or sid not in selected or sid not in checked or sid in failed:
            continue
        raw = core.load_json(run_dir / "text" / f"{s['doc_id']}.json")
        segments = [TranscriptSegment(float(a), float(b), str(t)) for a, b, t in raw]
        times = gates.caption_times(s["extract"], segments)
        if times is None:
            raise ValueError(f"{sid} passed G2 but is not in the captions")
        t0, t1 = times
        start, end = max(0, int(t0) - LEAD), int(t1) + TAIL
        rows.append(
            {
                "statement_id": sid,
                "passage_id": s["passage_id"],
                "candidate_id": s["candidate_id"],
                "item_id": s["item_id"],
                "video_id": s["video_id"],
                "t0": t0,
                "t1": t1,
                "clip": f"{s['video_id']}-{start}-{end}",
                "display": gates.public_text(s["extract"]),
            }
        )
    rows.sort(key=lambda r: r["statement_id"])
    core.write_jsonl(run_dir / "video_tasks.jsonl", rows)
    core.lock(run_dir, "video_tasks.jsonl")
    return rows


# --- Vertex AI --------------------------------------------------------------------------------


def request_body(video_id: str, start: int, end: int) -> Row:
    """Return the request body of one clip: the YouTube URL, the offsets, the prompt, JSON."""
    return {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "fileData": {
                            "fileUri": f"https://www.youtube.com/watch?v={video_id}",
                            "mimeType": "video/mp4",
                        },
                        "videoMetadata": {"startOffset": f"{start}s", "endOffset": f"{end}s"},
                    },
                    {"text": PROMPT},
                ],
            }
        ],
        "generationConfig": {"responseMimeType": "application/json", "responseSchema": SCHEMA},
    }


def cost_usd(usage: Mapping[str, Any]) -> float:
    """Return the cost of one answer from its ``usageMetadata``."""
    output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
    return float(usage.get("promptTokenCount", 0) * PRICE_INPUT + output * PRICE_OUTPUT)


def spent_usd(run_dir: Path) -> float:
    """Return the cost count of all stored answers."""
    files = sorted((run_dir / "video").glob("*.json"))
    return sum(cost_usd(core.load_json(f)["usage"]) for f in files)


def _post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, bytes]:
    """Send one request. Return the HTTP status (0 for a network error) and the body."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=600) as r:
            return int(r.status), r.read()
    except urllib.error.HTTPError as error:
        return int(error.code), error.read()
    except OSError as error:
        return 0, str(error).encode()


def _token() -> str:
    """Return the access token of the gcloud sign-in. Never print or store it."""
    out = subprocess.run(
        ["gcloud", "auth", "print-access-token"], capture_output=True, text=True, check=True
    )
    return out.stdout.strip()


def ask_vertex(
    run_dir: Path,
    limit_usd: float,
    max_clips: int | None = None,
    *,
    post: Post = _post,
    token: Callable[[], str] = _token,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> Row:
    """Send each clip of ``video_tasks.jsonl`` without a stored answer to Vertex AI.

    Store each answer in ``video/<clip>.json``. Retry an error 5xx or a network error. Stop
    after 3 answers 429, or before a request when the cost count reaches ``limit_usd``.
    Return the counts.
    """
    if limit_usd > MAX_LIMIT_USD:
        raise ValueError(f"limit_usd must be {MAX_LIMIT_USD:g} or less")
    core.check_lock(run_dir, "video_tasks.jsonl")
    clips = {t["clip"]: t for t in core.read_jsonl(run_dir / "video_tasks.jsonl")}
    sent, quota, stop = 0, 0, ""
    for clip, task in sorted(clips.items()):
        path = run_dir / "video" / f"{clip}.json"
        if path.exists():
            continue
        if max_clips is not None and sent >= max_clips:
            stop = "max"
            break
        if spent_usd(run_dir) >= limit_usd:
            stop = "cost"
            break
        start, end = (int(x) for x in clip.rsplit("-", 2)[1:])
        body = request_body(task["video_id"], start, end)
        sent += 1
        for attempt in range(TRIES):
            key = token()
            headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
            status, data = post(ENDPOINT, json.dumps(body).encode(), headers)
            message = data[:200].decode("utf-8", "replace").replace(key, "[KEY]")
            if status == 200:
                answer = json.loads(data)
                core.write_json(
                    path,
                    {
                        "clip": clip,
                        "model": MODEL,
                        "prompt": PROMPT,
                        "prompt_sha256": core.sha256_text(PROMPT),
                        "request": body,
                        "response": answer,
                        "usage": answer.get("usageMetadata", {}),
                    },
                )
                log(f"{clip}: 200")
                break
            log(f"{clip}: HTTP {status} {message}")
            if status == 429:
                quota += 1
                break
            if status and status < 500:
                break
            if attempt < TRIES - 1:
                sleep(30 * (attempt + 1))
        if quota >= QUOTA_STOPS:
            stop = "quota"
            break
    stored = sum((run_dir / "video" / f"{c}.json").exists() for c in clips)
    return {"clips": len(clips), "sent": sent, "stored": stored,
            "cost_usd": round(spent_usd(run_dir), 4), "stop": stop}  # fmt: skip


# --- the judge --------------------------------------------------------------------------------


def _tokens(text: str) -> list[str]:
    """Return the words of a text, normalised as gate G3 does."""
    return gates._TOKEN.findall(gates.normalise_numbers(core.normalise(text)))


def _lcs(a: list[str], b: list[str]) -> list[int]:
    """Return the indices in ``b`` of one longest common subsequence of ``a`` and ``b``.

    The earliest match wins at each step, so the result is always the same.
    """
    n, m = len(a), len(b)
    table = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            if a[i] == b[j]:
                table[i][j] = table[i + 1][j + 1] + 1
            else:
                table[i][j] = max(table[i + 1][j], table[i][j + 1])
    out, i, j = [], 0, 0
    while i < n and j < m:
        if a[i] == b[j]:
            out.append(j)
            i, j = i + 1, j + 1
        elif table[i + 1][j] >= table[i][j + 1]:
            i += 1
        else:
            j += 1
    return out


def best_span(display: list[str], words: list[str]) -> list[int]:
    """Return the indices of the words of the model that match the display words.

    Each window starts at a display word and has the length of the display text plus
    a quarter plus 2 (the model can hear words that the captions do not have). The window
    with the most matched words wins. For equal counts, the first window wins.
    """
    width = len(display) + len(display) // 4 + 2
    known = set(display)
    best: list[int] = []
    for start in range(len(words)):
        if words[start] not in known:
            continue
        found = _lcs(display, words[start : start + width])
        if len(found) > len(best):
            best = [start + j for j in found]
    return best


def answer_segments(path: Path) -> list[Row] | None:
    """Return the segments of a stored answer, or ``None`` if there is no usable answer."""
    if not path.exists():
        return None
    response = core.load_json(path)["response"]
    text = "".join(
        part.get("text", "")
        for cand in response.get("candidates", [])[:1]
        for part in cand.get("content", {}).get("parts", [])
    )
    try:
        segments = json.loads(text)["segments"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(segments, list) or not segments:
        return None
    return [s for s in segments if isinstance(s, dict)] or None


def speaker_names(candidate_id: str, frame: Mapping[str, Any], identity: Mapping[str, Any]) -> Row:
    """Return the names that identify a candidate as a speaker.

    ``part``: the full name and the surname of the frame (the name without the first word).
    A speaker that holds one of them agrees. ``whole``: the ``candidate`` words of the
    identity table. A speaker that is exactly one of them agrees. All are padded tokens.
    """
    name = next(c["name"] for c in frame["candidates"] if c["id"] == candidate_id)
    part = {gates._padded(name), gates._padded(name.split(" ", 1)[-1])}
    whole = {gates._padded(w) for w in identity["candidates"][candidate_id].get("candidate", [])}
    return {"part": sorted(part - {"  "}), "whole": sorted(whole - {"  "})}


def names_candidate(speaker: str, names: Mapping[str, list[str]]) -> bool:
    """Return ``True`` if the speaker text names the candidate."""
    padded = gates._padded(speaker)
    return any(p in padded for p in names["part"]) or padded in names["whole"]


def speaker_agrees(segments: list[Row], turn: int, names: Mapping[str, Any]) -> bool:
    """Return ``True`` if the speaker of one turn is the candidate, without face or voice.

    Way 1: a banner or words of the clip give the name of the candidate.
    Way 2: the turn is of the single interviewee of the clip (no second interviewee), and no
    banner or words give another name. The guest check of the video found the candidate.
    """
    seg = segments[turn]
    named = seg.get("how_known") in KNOWN_FROM
    if named:
        return names_candidate(str(seg.get("speaker", "")), names)
    single = all(s.get("role") != "second_interviewee" for s in segments)
    return seg.get("role") == "interviewee" and single


def judge(task: Mapping[str, Any], segments: list[Row] | None, names: Mapping[str, Any]) -> Row:
    """Judge one task. Return the verdict, the reason, the matched text and the speakers."""
    result: Row = {"verdict": "not_verified", "reason": "no_answer", "gemini_text": "",
                   "gemini_speaker": ""}  # fmt: skip
    if segments is None:
        return result
    words, owner = [], []
    for number, seg in enumerate(segments):
        found = _tokens(str(seg.get("text", "")))
        words += found
        owner += [number] * len(found)
    display = _tokens(task["display"])
    span = best_span(display, words)
    turns = sorted({owner[i] for i in span})
    if span:
        result["gemini_text"] = " ".join(words[span[0] : span[-1] + 1])
        result["gemini_speaker"] = " | ".join(str(segments[t].get("speaker", "")) for t in turns)
    if not display or len(span) * 100 < MIN_WORDS * len(display):
        return {**result, "reason": "words"}
    a, b = gates.key_terms(task["display"]), gates.key_terms(result["gemini_text"])
    if a != b or gates.names_differ(task["display"], result["gemini_text"]):
        return {**result, "reason": "misquote"}
    if not all(speaker_agrees(segments, t, names) for t in turns):
        return {**result, "reason": "speaker"}
    return {**result, "verdict": "verified", "reason": "ok"}


def check_videos(
    run_dir: Path, frame_path: Path = core.FRAME_PATH, identity_path: Path = mask.IDENTITY_PATH
) -> list[Row]:
    """Judge each task of ``video_tasks.jsonl``, write ``video_checks.jsonl`` and lock it.

    The words agree when at least 85 % of the display words are in the best span of the
    model text, in order, and the G3 terms and names of both texts are equal. The speaker
    agrees when each speaker turn of the span names the candidate. No model is called.
    """
    core.check_lock(run_dir, "video_tasks.jsonl")
    frame = core.load_json(frame_path)
    identity = core.load_json(identity_path)
    rows = []
    for task in core.read_jsonl(run_dir / "video_tasks.jsonl"):
        path = run_dir / "video" / f"{task['clip']}.json"
        names = speaker_names(task["candidate_id"], frame, identity)
        result = judge(task, answer_segments(path), names)
        sha = core.load_json(path)["prompt_sha256"] if path.exists() else ""
        rows.append({"statement_id": task["statement_id"], "clip": task["clip"], **result,
                     "prompt_sha256": sha})  # fmt: skip
    rows.sort(key=lambda r: r["statement_id"])
    core.write_jsonl(run_dir / "video_checks.jsonl", rows)
    core.lock(run_dir, "video_checks.jsonl")
    return rows


def verified_only(
    statements: Iterable[Mapping[str, Any]], checks: Iterable[Mapping[str, Any]]
) -> list[Mapping[str, Any]]:
    """Remove each statement of stream V without a ``verified`` row. Keep the other streams."""
    ok = {r["statement_id"] for r in checks if r["verdict"] == "verified"}
    return [s for s in statements if s["stream"] != "V" or s["statement_id"] in ok]


def not_verified(
    statements: Iterable[Mapping[str, Any]],
    selection: Iterable[Mapping[str, Any]],
    checks: Iterable[Mapping[str, Any]],
) -> set[str]:
    """Return the selected statements of stream V that ``verified_only`` removes."""
    selected = {r["statement_id"] for r in selection if r["selected"]}
    kept = {s["statement_id"] for s in verified_only(statements, checks)}
    return {s["statement_id"] for s in statements if s["statement_id"] in selected} - kept
