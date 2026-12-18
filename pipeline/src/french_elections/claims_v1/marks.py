"""Claim marking batches, output validation, and second-marker disagreement (protocol 11.1).

Part A screening does not ask the claim questions of section 11.1 (deviation 2).
This module masks accepted S1 and S2 extracts, writes folders for two yes/no questions,
validates model answers, and measures second-marker disagreement.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from french_elections.retrieval import batch, core, mask

MARK_BATCH_SIZE: Final[int] = 60
SECOND_SHARE: Final[int] = 10
SECOND_MIN_COUNT: Final[int] = 20
DISAGREEMENT_MAX_RATE: Final[float] = 0.05
MARK_VALUES: Final[tuple[str, str]] = ("yes", "no")
ELIGIBLE_LEVELS: Final[tuple[str, str]] = ("S1", "S2")

MARK_INSTRUCTION: Final[str] = """\
# Task: mark candidate extracts for checkable claims

The file `extracts.jsonl` holds masked extracts from candidate statements. Each line has
`mask_key` and `text`. Neutral words such as `[CANDIDAT]` and `[PARTI]` replace names.
Use no web, no other file, and no other agent.

Answer two yes/no questions for each extract:

1. `fact`: Does the extract state a fact, a cause or a number?
2. `testable`: Can a published source measure or test this sentence?

Rules:

- Answer `"yes"` or `"no"` for each question.
- A wish, a value judgement, and a promise without a measurable effect get `"no"`.
- Judge only the text. Do not guess the speaker.

Write one JSON object per line inside a fenced `jsonl` code block:

```jsonl
{"mask_key": "<key>", "fact": "yes", "testable": "no"}
```
"""


def _chunks(rows: Sequence[Any], size: int) -> list[Sequence[Any]]:
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _assert_clean_dir(out_dir: Path, identity: mask.Identity) -> None:
    """Raise an error if a folder holds an identity word or a link."""
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        leaks = mask.masked_leaks(text, identity, table_only=True)
        if leaks or "http://" in text or "https://" in text or "www." in text:
            raise ValueError(f"{path} holds an identity word or a link: {leaks}")


def _load_eligible_rows(run_dir: Path) -> tuple[str, list[dict[str, Any]]]:
    """Read locked Part A files and return seed plus eligible S1/S2 extracts."""
    for name in ("run.json", "screening.jsonl", "passages.jsonl", "speakers.jsonl"):
        core.check_lock(run_dir, name)
    seed = str(core.load_json(run_dir / "run.json")["seed"])
    passages = list(core.read_jsonl(run_dir / "passages.jsonl"))
    by_passage_mask = {mask.mask_key(seed, p["passage_id"]): p for p in passages}
    speakers = {s["passage_id"]: s for s in core.read_jsonl(run_dir / "speakers.jsonl")}
    rows_by_key: dict[str, dict[str, Any]] = {}
    for row in core.read_jsonl(run_dir / "screening.jsonl"):
        if row.get("code") != "OK":
            continue
        passage = by_passage_mask.get(row["mask_key"])
        if passage is None:
            raise ValueError(f"unknown passage mask_key in screening.jsonl: {row['mask_key']}")
        pid = passage["passage_id"]
        speaker = speakers.get(pid, {})
        if speaker.get("code", "OK") != "OK" or speaker.get("level") not in ELIGIBLE_LEVELS:
            continue
        statement_id = f"{pid}|{row['item_id']}"
        extract_key = mask.mask_key(seed, statement_id)
        if extract_key in rows_by_key:
            raise ValueError(f"duplicate extract mask_key {extract_key} for {statement_id}")
        rows_by_key[extract_key] = {
            "mask_key": extract_key,
            "statement_id": statement_id,
            "passage_id": pid,
            "item_id": row["item_id"],
            "candidate_id": passage["candidate_id"],
            "level": speaker["level"],
            "extract": row["extract"],
        }
    ordered = [rows_by_key[k] for k in core.seeded_order(seed, rows_by_key)]
    return seed, ordered


def eligible_extracts(run_dir: Path, identity: mask.Identity) -> tuple[str, list[dict[str, Any]]]:
    """Return seed and masked eligible S1/S2 extracts in seeded order.

    Raise ``ValueError`` if any identity word or URL remains after masking.
    """
    seed, rows = _load_eligible_rows(run_dir)
    masked_rows: list[dict[str, Any]] = []
    for row in rows:
        masked = mask.mask_text(row["extract"], row["candidate_id"], identity)
        leaks = mask.masked_leaks(masked, identity)
        if leaks or "http://" in masked or "https://" in masked or "www." in masked:
            raise ValueError(f"identity words or links remain in {row['mask_key']}: {leaks}")
        masked_rows.append(
            {
                "mask_key": row["mask_key"],
                "statement_id": row["statement_id"],
                "passage_id": row["passage_id"],
                "item_id": row["item_id"],
                "text": masked,
            }
        )
    return seed, masked_rows


def second_sample(extracts: Sequence[Mapping[str, Any]], seed: str) -> list[dict[str, Any]]:
    """Select 10% of extracts (at least 20, or all if fewer) in seeded order."""
    if not extracts:
        return []
    count = len(extracts)
    target = min(count, max(SECOND_MIN_COUNT, -(-count * SECOND_SHARE // 100)))
    by_key = {row["mask_key"]: dict(row) for row in extracts}
    chosen_keys = core.seeded_order(seed + "|mark2", by_key)[:target]
    return [by_key[key] for key in chosen_keys]


def build_mark_batches(
    run_dir: Path,
    out_dir: Path,
    *,
    second: bool = False,
    prefix: str | None = None,
    identity_path: Path = mask.IDENTITY_PATH,
    batch_size: int = MARK_BATCH_SIZE,
) -> list[dict[str, Any]]:
    """Write masked agent folders for claim marking and return task records.

    Each folder holds ``INSTRUCTION.md`` and ``extracts.jsonl`` with at most
    ``batch_size`` extracts. Set ``second=True`` to build the second-marker sample.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    identity = core.load_json(identity_path)
    seed, rows = eligible_extracts(run_dir, identity)
    if second:
        rows = second_sample(rows, seed)
    folder_prefix = prefix or ("mark2" if second else "mark")
    tasks: list[dict[str, Any]] = []
    for number, chunk in enumerate(_chunks(rows, batch_size), start=1):
        name = f"{folder_prefix}-{number:03d}"
        folder = out_dir / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "INSTRUCTION.md").write_text(MARK_INSTRUCTION, encoding="utf-8")
        lines = "".join(
            core.canonical_json({"mask_key": r["mask_key"], "text": r["text"]}) + "\n"
            for r in chunk
        )
        (folder / "extracts.jsonl").write_text(lines, encoding="utf-8")
        for r in chunk:
            tasks.append({"batch": name, **r})
    _assert_clean_dir(out_dir, identity)
    return tasks


def read_answers(answers_path: Path) -> list[dict[str, Any]]:
    """Read model output objects from a batch answers JSONL file."""
    answers = sorted(core.read_jsonl(answers_path), key=lambda row: str(row.get("custom_id", "")))
    return [
        line
        for answer in answers
        if answer.get("type") == "succeeded"
        for line in batch.answer_lines(answer)
    ]


def _is_mark_object(line: Any) -> bool:
    return (
        isinstance(line, dict)
        and isinstance(line.get("mask_key"), str)
        and isinstance(line.get("fact"), str)
        and isinstance(line.get("testable"), str)
    )


def check_marks(
    run_dir: Path,
    answers: Path | Iterable[Any],
    *,
    second: bool = False,
    marker: str = "claude-sonnet-5-5",
) -> list[dict[str, Any]]:
    """Validate claim marks, write and lock the output file, and write rejects.

    Accepts either an answers file path (parsed with ``retrieval.batch.answer_lines``)
    or an iterable of parsed lines. Returns the list of rejected records.
    """
    seed, rows = _load_eligible_rows(run_dir)
    if second:
        rows = second_sample(rows, seed)
    expected = {r["mask_key"] for r in rows}
    raw_lines = read_answers(answers) if isinstance(answers, Path) else answers

    kept: dict[str, dict[str, Any]] = {}
    rejects: list[dict[str, Any]] = []
    for line in raw_lines:
        if not _is_mark_object(line):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        key = line["mask_key"]
        if key not in expected:
            reason = "unknown_mask_key"
        elif key in kept:
            reason = "duplicate"
        elif line["fact"] not in MARK_VALUES:
            reason = "bad_fact"
        elif line["testable"] not in MARK_VALUES:
            reason = "bad_testable"
        else:
            kept[key] = {
                "mask_key": key,
                "fact": line["fact"],
                "testable": line["testable"],
                "marker": marker,
            }
            continue
        rejects.append({"reason": reason, "line": line})

    for key in sorted(expected - set(kept)):
        rejects.append({"reason": "missing", "line": {"mask_key": key}})

    out_name = "claim_marks_2.jsonl" if second else "claim_marks.jsonl"
    rej_name = "claim_marks_2.rejected.jsonl" if second else "claim_marks.rejected.jsonl"
    sorted_rows = [kept[k] for k in sorted(kept)]
    core.write_jsonl(run_dir / out_name, sorted_rows)
    core.lock(run_dir, out_name)
    core.write_jsonl(run_dir / rej_name, rejects)
    return rejects


def _stat(cases: int, diffs: int) -> dict[str, Any]:
    return {
        "cases": cases,
        "differences": diffs,
        "rate": round(diffs / cases, 4) if cases else 0.0,
        "flagged": (diffs * 100 > 5 * cases) if cases else False,
    }


def marks_disagreement(run_dir: Path) -> dict[str, Any]:
    """Compare locked ``claim_marks.jsonl`` and ``claim_marks_2.jsonl`` and lock report.

    A case disagrees when ``fact`` or ``testable`` differs between the two markers.
    The report also records per-question rates and eligibility (both ``"yes"``) agreement.
    """
    core.check_lock(run_dir, "claim_marks.jsonl")
    core.check_lock(run_dir, "claim_marks_2.jsonl")
    first = {row["mask_key"]: row for row in core.read_jsonl(run_dir / "claim_marks.jsonl")}
    second = {row["mask_key"]: row for row in core.read_jsonl(run_dir / "claim_marks_2.jsonl")}

    cases = 0
    any_diffs = 0
    fact_diffs = 0
    testable_diffs = 0
    eligible_diffs = 0
    for key in sorted(set(first) & set(second)):
        a, b = first[key], second[key]
        cases += 1
        f_diff = a["fact"] != b["fact"]
        t_diff = a["testable"] != b["testable"]
        e_diff = (a["fact"] == "yes" and a["testable"] == "yes") != (
            b["fact"] == "yes" and b["testable"] == "yes"
        )
        fact_diffs += int(f_diff)
        testable_diffs += int(t_diff)
        any_diffs += int(f_diff or t_diff)
        eligible_diffs += int(e_diff)

    report = {
        **_stat(cases, any_diffs),
        "limit": DISAGREEMENT_MAX_RATE,
        "by_question": {
            "fact": _stat(cases, fact_diffs),
            "testable": _stat(cases, testable_diffs),
        },
        "eligible": _stat(cases, eligible_diffs),
    }
    core.write_json(run_dir / "claim_marks_disagreement.json", report)
    core.lock(run_dir, "claim_marks_disagreement.json")
    return report


__all__ = [
    "DISAGREEMENT_MAX_RATE",
    "MARK_BATCH_SIZE",
    "MARK_INSTRUCTION",
    "MARK_VALUES",
    "SECOND_MIN_COUNT",
    "SECOND_SHARE",
    "build_mark_batches",
    "check_marks",
    "eligible_extracts",
    "marks_disagreement",
    "read_answers",
    "second_sample",
]
