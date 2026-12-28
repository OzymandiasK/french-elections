"""Supplement search of v0.3.1 (owner decision of 2026-12-18, deviation 22).

The owner asked for an extra search for the empty cells. For equity, each candidate gets
the same thing: a seeded random sample of at most 10 of their ``null`` cells. A searcher
agent finds public statements from 2022-01-01 to the freeze. Scripts then check each
statement (page fetched, exact text, date). A speaker checker, the two blind coders and
the adjudicator then work as in P4, P7 and P8. The supplement never changes a cell that
has a value.

1. :func:`sample_cells`: the seeded sample (``sha256(seed + "supplement|" + cell)``).
2. :func:`search_folders`: one folder for each candidate for the searcher.
3. :func:`verify`: the script check of each found statement.
4. :func:`speaker_folders`: the masked-free folders of the speaker checker.
5. :func:`packets`: the masked packets for the coders, in the format of P7.
6. :func:`evidence_cells`: rule 6.3, the decisions, the value rule and the public quote.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

from french_elections.retrieval import coding, core, evidence, gates, mask, value
from french_elections.retrieval.freeze import on_host

PER_CANDIDATE: Final[int] = 10
SALT: Final[str] = "supplement|"
START: Final[str] = "2022-01-01"
END: Final[str] = "2026-12-19"  # the day of T0 (Paris)
MAX_PER_CELL: Final[int] = 3
CONTEXT_CHARS: Final[int] = 1500

SEARCH_INSTRUCTION: Final[str] = """\
# Instruction for the supplement searcher

`cells.json` lists quiz cells of one person. Each cell has a quiz statement in French, its
clauses, and the full name of the person. Find public statements of this person on the
statement or on one of its clauses.

## Rules

- Use web search and open each page that you use. Use only text that you read on the page.
- Period: from 2022-01-01 to 2026-12-19. The date is the date of the statement.
- Accept only these kinds:
  - `own_words`: the person speaks or writes (interview, speech, article signed by the
    person, statement of the person on the web page of a newspaper, of a chamber or of the
    person's party);
  - `campaign_site`: a page of the person's own campaign site;
  - `programme`: a programme or a platform signed by the person.
- Do not use: YouTube, pages behind a login or a paywall, social networks that need an
  account, pages that report the position in the words of a journalist only.
- Copy the quote **exactly**, character for character, from the page: one to three
  sentences. Do not translate. Do not shorten. Do not correct spelling.
- Never invent a URL, a quote or a date. If you find nothing for a cell, say so.
- At most 3 statements for each cell, the newest first.
- Search for each cell with the same care. Do not search more for some cells.

## Output

Write `output.jsonl`. One JSON line for each statement:

`{"cell": "attal|q-core-01", "url": "https://...", "quote": "...", "date": "2025-03-14",
"kind": "own_words", "speaker_proof": "words on the page that show the speaker"}`

For a cell without a statement, write one line: `{"cell": "attal|q-core-01", "url": null}`.
"""

SPEAKER_INSTRUCTION: Final[str] = """\
# Instruction for the speaker checker (supplement)

`tasks.jsonl` holds statements. Each task has the name of a person, the URL host, a quote,
and the text around the quote on the page (`before`, `after`).

For each task, decide if the quote is the person's own words or the text of the person's
own campaign site or signed programme.

- `S1`: the person says or writes the quote (interview, speech, signed text).
- `S2`: the quote is on the person's campaign site or in a programme signed by the person.
- `none`: another person says it, a journalist reports it in his own words, or the text
  does not show who speaks.

Copy as `proof` the exact words of `before`, `quote` or `after` that show the speaker.

Write `output.jsonl`, one JSON line for each task:

`{"task_id": "...", "level": "S1", "proof": "..."}`
"""


def null_cells(evidence: Mapping[str, Any]) -> dict[str, list[str]]:
    """Return the ``null`` cells of each candidate."""
    out: dict[str, list[str]] = {}
    for c in evidence["cells"]:
        if c["value"] is None:
            out.setdefault(c["candidate_id"], []).append(c["cell"])
    return out


def sample_cells(evidence: Mapping[str, Any], seed: str) -> list[str]:
    """Return the seeded sample: at most ``PER_CANDIDATE`` ``null`` cells of each candidate."""
    chosen = []
    for _cand, cells in sorted(null_cells(evidence).items()):
        chosen += core.seeded_order(seed + SALT, cells)[:PER_CANDIDATE]
    return sorted(chosen)


def search_folders(
    cells: Sequence[str],
    items: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str],
    out_dir: Path,
) -> list[Path]:
    """Write one search folder for each candidate and return the folders."""
    by_cand: dict[str, list[str]] = {}
    for cell in cells:
        by_cand.setdefault(cell.split("|")[0], []).append(cell)
    folders = []
    for cand, group in sorted(by_cand.items()):
        folder = out_dir / f"search-{cand}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "INSTRUCTION.md").write_text(SEARCH_INSTRUCTION, encoding="utf-8")
        rows = []
        for cell in group:
            item = items[cell.split("|")[1]]
            rows.append(
                {
                    "cell": cell,
                    "person": names[cand],
                    "statement_fr": item["statement_fr"],
                    "clauses": [c["text_fr"] for c in item["clauses"]],
                }
            )
        core.write_json(folder / "cells.json", rows)
        folders.append(folder)
    return folders


def read_found(path: Path) -> list[dict[str, Any]]:
    """Read the JSON lines of the searchers. Return the rows with a URL."""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("```"):
            row = json.loads(line)
            if row.get("url"):
                rows.append(row)
    return rows


def _in_period(day: str | None) -> bool:
    try:
        return bool(day) and START <= date.fromisoformat(str(day)).isoformat() <= END
    except ValueError:
        return False


PARTY_ROLES: Final[frozenset[str]] = frozenset(
    {"party_president", "party_leader_without_title", "founder", "official_2027_candidate"}
)


def statement_date(
    page_day: str | None, first_capture: Callable[[str], str | None], url: str
) -> tuple[str, str]:
    """Return ``(day, basis)`` with protocol rule 2.7, adapted to the supplement period.

    A page with a date keeps it (``page``). Without a date, the first Wayback capture
    gives the day (``wayback``); a capture before the period gives the first day of the
    period (``period_start``). Without a capture, the day is T0 (``t0``). The date that the
    searcher wrote is never used.
    """
    if page_day:
        return page_day, "page"
    capture = first_capture(url)
    if capture is None:
        return END, "t0"
    if capture < START:
        return START, "period_start"
    return capture, "wayback"


def script_level(
    cand: str,
    url: str,
    day: str,
    hosts: Mapping[str, Mapping[str, str]],
    leaders: Mapping[str, Sequence[Mapping[str, Any]]],
) -> tuple[str | None, str | None]:
    """Return ``(level, proof)`` by script, as ``batches.script_speaker_rows`` does in P4.

    A campaign host of the candidate is S2. A party host is S3 only if ``day`` is in a
    period where the candidate leads the party (roles of ``PARTY_ROLES``), else ``none``.
    Other hosts return ``(None, None)``: the speaker checker decides.
    """
    role = next((r for h, r in hosts.get(cand, {}).items() if on_host(url, h)), None)
    if role == "campaign":
        return "S2", f"campaign host of the candidate: {url}"
    if role == "party":
        led = any(
            (r["start"] or "") <= day and (r["end"] is None or day <= r["end"])
            for r in leaders.get(cand, [])
            if r["role"] in PARTY_ROLES
        )
        return (
            "S3" if led else "none"
        ), f"party host, {'leader' if led else 'not leader'} on {day}"
    return None, None


def verify(
    found: Iterable[Mapping[str, Any]],
    read_page: Callable[[str], tuple[str, str | None]],
    hosts: Mapping[str, Mapping[str, str]],
    leaders: Mapping[str, Sequence[Mapping[str, Any]]],
    first_capture: Callable[[str], str | None],
    sample: Iterable[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check each found statement by script. Return (kept, rejected).

    ``read_page(url)`` returns the page text and the page date (or ``None``); it raises
    ``OSError`` if the page cannot be read. Checks, in order:

    1. the cell is in the sample and the kind is allowed;
    2. the page can be read (polite fetch, robots.txt);
    3. gate G1: the quote is in the page text, after normalisation;
    4. the date (rule 2.7, :func:`statement_date`) is in the period.

    The level of a campaign or party host of the candidate comes from :func:`script_level`.
    A statement with the level ``none`` is rejected. Other statements go to the speaker
    checker.
    """
    allowed = set(sample)
    kept, rejected = [], []
    seen: set[tuple[str, str]] = set()
    per_cell: dict[str, int] = {}
    for row in found:
        cell, url, quote = str(row["cell"]), str(row["url"]), str(row.get("quote") or "")
        cand = cell.split("|")[0]
        base = {"cell": cell, "url": url, "quote": quote}
        if cell not in allowed:
            rejected.append({**base, "reason": "cell not in the sample"})
            continue
        if row.get("kind") not in ("own_words", "campaign_site", "programme") or not quote:
            rejected.append({**base, "reason": "kind or quote"})
            continue
        if (cell, quote) in seen or per_cell.get(cell, 0) >= MAX_PER_CELL:
            rejected.append({**base, "reason": "double or more than 3"})
            continue
        try:
            text, page_day = read_page(url)
        except OSError as error:
            rejected.append({**base, "reason": f"page: {error}"[:200]})
            continue
        ok, _ = gates.g1_exact(quote, text)
        if not ok:
            rejected.append({**base, "reason": "G1: quote not in the page"})
            continue
        day, basis = statement_date(page_day, first_capture, url)
        if not START <= day <= END:
            rejected.append({**base, "reason": f"date {day} outside {START} to {END}"})
            continue
        level, proof = script_level(cand, url, day, hosts, leaders)
        if level == "none":
            rejected.append({**base, "reason": f"G4: {proof}"})
            continue
        seen.add((cell, quote))
        per_cell[cell] = per_cell.get(cell, 0) + 1
        norm, nquote = core.normalise(text), core.normalise(quote)
        at = norm.find(nquote[:60])
        kept.append(
            {
                **base,
                "statement_id": f"sup-{core.sha256_text(cell + url + quote)[:16]}",
                "date": day,
                "date_basis": basis,
                "searcher_date": row.get("date"),
                "kind": row["kind"],
                "level": level,
                "proof": proof,
                "before": norm[max(0, at - CONTEXT_CHARS) : at] if at >= 0 else "",
                "after": norm[at + len(nquote) : at + len(nquote) + CONTEXT_CHARS]
                if at >= 0
                else "",
            }
        )
    return kept, rejected


def speaker_folders(
    kept: Sequence[Mapping[str, Any]], names: Mapping[str, str], out_dir: Path
) -> Path | None:
    """Write the folder of the speaker checker for the statements without a level."""
    tasks = [
        {
            "task_id": s["statement_id"],
            "person": names[s["cell"].split("|")[0]],
            "host": s["url"].split("/")[2],
            "quote": s["quote"],
            "before": s["before"][-600:],
            "after": s["after"][:600],
        }
        for s in kept
        if s["level"] is None
    ]
    if not tasks:
        return None
    folder = out_dir / "speakers"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "INSTRUCTION.md").write_text(SPEAKER_INSTRUCTION, encoding="utf-8")
    core.write_jsonl(folder / "tasks.jsonl", tasks)
    return folder


def apply_speakers(
    kept: Sequence[Mapping[str, Any]], answers: Iterable[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Set the level from the speaker answers. A proof must be a copy of the shown text."""
    by_id = {a["task_id"]: a for a in answers}
    out = []
    for s in kept:
        row = dict(s)
        if row["level"] is None:
            a = by_id.get(row["statement_id"], {})
            proof = str(a.get("proof") or "")
            shown = core.normalise(
                row["before"][-600:] + " " + row["quote"] + " " + row["after"][:600]
            )
            if a.get("level") in ("S1", "S2") and proof and core.normalise(proof) in shown:
                row["level"], row["proof"] = a["level"], proof
            else:
                row["level"] = "none"
        out.append(row)
    return out


def packets(
    statements: Sequence[Mapping[str, Any]],
    items: Mapping[str, Mapping[str, Any]],
    identity: mask.Identity,
    seed: str,
    t0: datetime,
    candidacy: Mapping[str, str | None],
) -> tuple[dict[str, dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Return the masked packets and the statement groups of the cells with a level S1 to S3.

    The statements of a cell are sorted newest first, then by seed, as in P6. A statement
    before 2024-07-08 gets the flag ``before_window``; the owner accepted 2022 as the start
    (deviation 22). A date that the page does not show (rule 2.7) gets ``date_estimated``. A
    statement before the start of the candidacy (``selection.candidacy_starts``) gets
    ``before_candidacy``, as in P6; the coders see this flag.
    """
    groups: dict[str, list[dict[str, Any]]] = {}
    for s in statements:
        if s["level"] in ("S1", "S2", "S3"):
            flags = ["before_window"] if s["date"] < core.WINDOW_START.isoformat() else []
            if s.get("date_basis") != "page":
                flags.append("date_estimated")
            start = candidacy.get(s["cell"].split("|")[0])
            if start is None or s["date"] < start:
                flags.append("before_candidacy")
            groups.setdefault(s["cell"], []).append(
                {
                    **s,
                    "passage_id": s["statement_id"],
                    "extract": s["quote"],
                    "stream": "S",
                    "flags": flags,
                }
            )
    for group in groups.values():
        group.sort(key=lambda s: core.order_key(seed, s["passage_id"]))
        group.sort(key=lambda s: s["date"], reverse=True)
    built = coding.build_packets(
        groups, items, seed + SALT, t0, lambda text, cand: mask.mask_text(text, cand, identity)
    )
    return built, groups


def _public(s: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "text": gates.public_text(s["quote"]),
        "url": s["url"],
        "archive_url": None,
        "date": s["date"],
        "level": s["level"],
        "doc_id": None,
    }


def evidence_cells(
    built: Mapping[str, Mapping[str, Any]],
    groups: Mapping[str, list[Mapping[str, Any]]],
    rows_a: Iterable[Mapping[str, Any]],
    rows_b: Iterable[Mapping[str, Any]],
    decisions: Mapping[tuple[str, str], str | None],
    items: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return the supplement cells in the form of the cells of ``evidence.json``.

    The public quote follows the rule of the main run (``evidence.public_quote``). Each
    cell has the flag ``supplement``. A cell without a value gets ``null_off_clause``.
    """
    raw = {"a": coding.statement_codes(rows_a), "b": coding.statement_codes(rows_b)}
    out = []
    for cell, packet in sorted(built.items()):
        group = groups[cell]
        cand, item_id = cell.split("|")
        res = {x: coding.clause_results(packet, group, raw[x]) for x in ("a", "b")}
        final = coding.final_codes(packet, res["a"], res["b"], decisions)
        clauses = items[item_id]["clauses"]
        val, reason = value.stance_value(clauses, final)
        val = None if val is None else val + 0.0
        c = {
            "group": group,
            "packet": {"mask_key": packet["mask_key"], "clauses": clauses},
            "codes": {x: coding.capped_codes(packet, group, raw[x]) for x in ("a", "b")},
        }
        quote, others = evidence.public_quote(c, final, val, reason)
        if val is not None and quote is None:
            # The adjudicator chose a side that no coder gave to one statement. Take the
            # newest statement with a code on a core clause (deviation 22, review fix).
            core_ids = [k["id"] for k in clauses if k["kind"] == "independent" and k["core"]]
            quote = next(
                st
                for n, st in enumerate(group, start=1)
                if any(
                    c["codes"][x][(packet["mask_key"], n, k)] for x in ("a", "b") for k in core_ids
                )
            )
        flags = {f for r in (*res["a"].values(), *res["b"].values()) for f in r["flags"]}
        flags.add("supplement")
        for st in [quote, *others] if quote else []:
            flags.update(
                set(st["flags"])
                & {"before_window", "date_estimated", "before_candidacy", "conditional"}
            )
        history = evidence._history({**c, **res}, [], [], flags)
        out.append(
            {
                "cell": cell,
                "candidate_id": cand,
                "item_id": item_id,
                "value": val,
                "value_reason": reason,
                "null_type": None if val is not None else "null_off_clause",
                "clause_codes": {
                    k["id"]: {
                        "a": res["a"][k["id"]]["code"],
                        "b": res["b"][k["id"]]["code"],
                        "final": final[k["id"]],
                    }
                    for k in clauses
                },
                "flags": sorted(flags),
                "quote": _public(quote) if quote else None,
                "quotes_other_side": [_public(st) for st in others],
                "history": history,
                "not_verified": [],
                "n": {"documents": 0, "passages": 0, "screened": 0, "statements": len(group)},
            }
        )
    return out
