"""Anthropic Message Batches for the model steps of the retrieval protocol v1.

The owner approved the Batches API for the Claude steps that need only their input
(P3, P3t, P4s, P4a, P4b, P7A, P8). One agent folder (``INSTRUCTION.md`` and input files)
gives one request. The script writes the requests and the answers as locked JSON lines,
so the replay test can read them without the network.

Access uses the owner's sign-in of the ``ant`` CLI (profile ``default``). The script reads
no key file, and it never prints, logs or copies a credential.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Final

from french_elections.retrieval import core

# Batch prices in USD per million tokens, read on 2026-12-17 from
# https://platform.claude.com/docs/en/about-claude/pricing (section "Batch processing").
BATCH_PRICES: Final[dict[str, tuple[float, float]]] = {
    "claude-sonnet-5-5": (1.0, 5.0),
    "claude-opus-5-5": (2.0, 10.0),
}
SETTINGS: Final[dict[str, dict[str, Any]]] = {
    # Owner decision of 2026-12-17: effort "medium" for every model step on API credits.
    # Thinking is adaptive (the default).
    "claude-sonnet-5-5": {"effort": "medium", "max_tokens": 32000},
    "claude-opus-5-5": {"effort": "medium", "max_tokens": 32000},
}


# A batch request has no tools. Without this note the model writes fake tool calls
# to make the file that the instruction asks for (seen 2026-12-18 in the guest check).
BATCH_NOTE: Final = """\
You run as one batch request without tools. You cannot run commands, read files or write files.
The input files are in the user message, each after a line `=== <name> ===`.
When the instruction below says to write the file `output.jsonl`, give its content as your answer:
only its lines, one JSON object on each line. Write no other text, no code fence and no tool call.

"""


def _client() -> Any:
    """Return a client that uses the owner's `ant` sign-in (profile in ``~/.config/anthropic``).

    ``ANTHROPIC_API_KEY`` and ``ANTHROPIC_AUTH_TOKEN`` win over the profile, also when they
    are empty, so the script refuses to run while one of them is set. Sign in again with
    ``ant auth login`` if the profile expired.
    """
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
        if name in os.environ:
            raise RuntimeError(f"Unset {name}: the batches use the ant profile")
    import anthropic

    return anthropic.Anthropic(max_retries=4)


def folder_request(folder: Path, model: str) -> dict[str, Any]:
    """Make one request from an agent folder: the instruction is the system prompt.

    ``BATCH_NOTE`` comes before the instruction: the answer text is ``output.jsonl``.

    The other files follow in sorted order, each after a line ``=== <name> ===``.
    """
    if model not in SETTINGS:
        raise ValueError(f"No settings for {model}")
    system = BATCH_NOTE + (folder / "INSTRUCTION.md").read_text(encoding="utf-8")
    parts = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if path.name == "INSTRUCTION.md":
            continue
        parts.append(f"=== {path.relative_to(folder).as_posix()} ===\n")
        parts.append(path.read_text(encoding="utf-8").rstrip("\n") + "\n")
    settings = SETTINGS[model]
    return {
        "custom_id": folder.name,
        "params": {
            "model": model,
            "max_tokens": settings["max_tokens"],
            "output_config": {"effort": settings["effort"]},
            "system": system,
            "messages": [{"role": "user", "content": "".join(parts)}],
        },
    }


def write_requests(folders: Iterable[Path], model: str, path: Path) -> str:
    """Write the requests of all folders, sorted by ``custom_id``, and return the hash."""
    rows = sorted((folder_request(f, model) for f in folders), key=lambda r: r["custom_id"])
    ids = [r["custom_id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError("Two folders have the same name")
    return core.write_jsonl(path, rows)


def count_tokens(requests_path: Path, client: Any = None) -> dict[str, int]:
    """Count the input tokens of each request with the free counting endpoint."""
    client = client or _client()
    counts = {}
    for row in core.read_jsonl(requests_path):
        p = row["params"]
        counts[row["custom_id"]] = client.messages.count_tokens(
            model=p["model"], system=p["system"], messages=p["messages"]
        ).input_tokens
    return counts


def estimate_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Return the batch price of a number of tokens."""
    price_in, price_out = BATCH_PRICES[model]
    return (input_tokens * price_in + output_tokens * price_out) / 1_000_000


def submit(requests_path: Path, client: Any = None) -> str:
    """Send the requests as one batch and write ``<name>.batch.json`` with its id."""
    client = client or _client()
    rows = list(core.read_jsonl(requests_path))
    batch = client.messages.batches.create(requests=rows)
    core.write_json(
        requests_path.with_suffix(".batch.json"),
        {"batch_id": batch.id, "requests_sha256": core.sha256_file(requests_path)},
    )
    return str(batch.id)


def collect(
    requests_path: Path,
    answers_path: Path,
    client: Any = None,
    sleep: Callable[[float], None] = time.sleep,
    poll_seconds: float = 60.0,
) -> dict[str, Any]:
    """Wait for the batch, then write the answers sorted by ``custom_id``.

    Each answer line holds the text, the stop reason, the model and the token usage.
    Return the totals and the cost.
    """
    client = client or _client()
    meta = core.load_json(requests_path.with_suffix(".batch.json"))
    while client.messages.batches.retrieve(meta["batch_id"]).processing_status != "ended":
        sleep(poll_seconds)
    rows = []
    for result in client.messages.batches.results(meta["batch_id"]):
        row: dict[str, Any] = {"custom_id": result.custom_id, "type": result.result.type}
        if result.result.type == "succeeded":
            msg = result.result.message
            row.update(
                text="".join(b.text for b in msg.content if b.type == "text"),
                stop_reason=msg.stop_reason,
                model=msg.model,
                input_tokens=msg.usage.input_tokens,
                output_tokens=msg.usage.output_tokens,
            )
        rows.append(row)
    rows.sort(key=lambda r: r["custom_id"])
    core.write_jsonl(answers_path, rows)
    return summary(requests_path, answers_path)


def summary(requests_path: Path, answers_path: Path) -> dict[str, Any]:
    """Count the results and the cost of a collected batch."""
    model = next(core.read_jsonl(requests_path))["params"]["model"]
    answers = list(core.read_jsonl(answers_path))
    tokens_in = sum(a.get("input_tokens", 0) for a in answers)
    tokens_out = sum(a.get("output_tokens", 0) for a in answers)
    return {
        "model": model,
        "requests": len(answers),
        "succeeded": sum(a["type"] == "succeeded" for a in answers),
        "max_tokens_stops": sum(a.get("stop_reason") == "max_tokens" for a in answers),
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "usd": round(estimate_usd(model, tokens_in, tokens_out), 4),
    }


def answer_lines(answer: dict[str, Any]) -> list[dict[str, Any]]:
    """Read the JSON lines that a model wrote in its answer text.

    Lines that are not JSON objects are skipped (for example a code fence). The check
    functions of the other modules then validate each object.
    """
    rows = []
    for line in str(answer.get("text", "")).splitlines():
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                rows.append(value)
    return rows
