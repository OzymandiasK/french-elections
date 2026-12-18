"""Statements and their selection (retrieval protocol v1, section 5).

A statement is one screened passage with the code ``OK`` for one item. The script joins the
run files into statements, sorts the statements of each clause and selects the packet. A
statement that fails a gate of section 10 leaves the packet, and the next one replaces it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from french_elections.retrieval import core
from french_elections.retrieval.mask import mask_key

LEVEL_RANK = {"S1": 0, "S2": 0, "S3": 1}
# G6 never removes a statement: section 10 stores null and the reason.
NOT_REJECTING_GATES = ("G6",)
OVERRIDE = "date_override="


def year_before(day: str) -> str:
    """Return the same day 12 months before, as ISO text. 29 February becomes 28 February."""
    d = date.fromisoformat(day)
    return d.replace(year=d.year - 1, day=min(d.day, 28) if d.month == 2 else d.day).isoformat()


def days_before(day: str, days: int) -> str:
    """Return the day ``days`` before ``day``, as ISO text."""
    return (date.fromisoformat(day) - timedelta(days=days)).isoformat()


def candidacy_starts(leaders: Mapping[str, Any]) -> dict[str, str | None]:
    """Return the first start of the role ``official_2027_candidate`` for each candidate."""
    starts: dict[str, str | None] = {}
    for row in leaders["candidates"]:
        days = [r["start"] for r in row["roles"] if r["role"] == "official_2027_candidate"]
        starts[row["candidate_id"]] = min((d for d in days if d), default=None)
    return starts


def first_domain(seed: str, codebook_path: Path = core.CODEBOOK_PATH) -> str:
    """Return the first domain of the run: the first domain in the seeded order."""
    domains = sorted({i["domain"] for i in core.load_json(codebook_path)["items"]})
    return core.seeded_order(seed, domains)[0]


def load_documents(run_dir: Path, before_live: bool = False) -> list[dict[str, Any]]:
    """Read documents.jsonl and documents_live.jsonl. Both files must exist.

    The steps before the live queries (find, read, speaker check, screening) use
    ``before_live``: then ``documents_live.jsonl`` is read only if it exists. The live
    stream comes after the first screening (protocol section 3.3).
    """
    names = ["documents.jsonl", "documents_live.jsonl"]
    if before_live and not (run_dir / names[1]).exists():
        names.pop()
    return [d for name in names for d in core.read_jsonl(run_dir / name)]


def load_statements(
    run_dir: Path,
    seed: str,
    candidacy_start: Mapping[str, str | None],
    codebook_path: Path = core.CODEBOOK_PATH,
    screening_files: Iterable[str] | None = None,
    before_live: bool = False,
) -> list[dict[str, Any]]:
    """Join screening, passages, documents and speakers into statements.

    ``screening_files`` names the screening files to read. A later wave of the screening
    reads the wave files before ``screening.jsonl`` exists. ``None`` reads the final file
    (:func:`core.final_screening`) and adds the statements of the live branch
    (:func:`core.live_inputs`). With ``before_live`` (the
    waves and the live queries), ``documents_live.jsonl`` is optional.

    Only screening lines with the code ``OK`` give a statement. A statement before
    2024-07-08 gets the flag ``before_window``. It is history only. A statement before the
    start of the candidacy, or of a candidate without a start, gets ``before_candidacy``.
    """
    domain = {i["id"]: i["domain"] for i in core.load_json(codebook_path)["items"]}
    docs = {d["doc_id"]: d for d in load_documents(run_dir, before_live)}
    passages = {p["passage_id"]: p for p in core.read_jsonl(run_dir / "passages.jsonl")}
    by_mask = {mask_key(seed, pid): pid for pid in passages}
    speakers = {s["passage_id"]: s for s in core.read_jsonl(run_dir / "speakers.jsonl")}
    statements = []
    with_live = screening_files is None and bool(core.live_inputs(run_dir))
    if screening_files is None:
        screening_files = (core.final_screening(run_dir),)
    for row in (r for name in screening_files for r in core.read_jsonl(run_dir / name)):
        if row["code"] != "OK":
            continue
        passage = passages[by_mask[row["mask_key"]]]
        doc = docs[passage["doc_id"]]
        if not doc["date"]:
            raise ValueError(f"{doc['doc_id']} has a statement but no date")
        speaker = speakers.get(passage["passage_id"], {})
        ok_speaker = speaker.get("code") == "OK" and speaker.get("level") in LEVEL_RANK
        start = candidacy_start.get(passage["candidate_id"])
        flags = set(row["flags"])
        flags.update(["date_estimated"] if doc["date_estimated"] else [])
        flags.update(["before_window"] if doc["date"] < core.WINDOW_START.isoformat() else [])
        flags.update(["before_candidacy"] if start is None or doc["date"] < start else [])
        statements.append(
            {
                "statement_id": f"{passage['passage_id']}|{row['item_id']}",
                "passage_id": passage["passage_id"],
                "cell": core.cell_id(passage["candidate_id"], row["item_id"]),
                "candidate_id": passage["candidate_id"],
                "item_id": row["item_id"],
                "domain": domain[row["item_id"]],
                "clauses": sorted(row["clauses"]),
                "level": speaker["level"] if ok_speaker else None,
                "proof": speaker.get("proof") if ok_speaker else None,
                "date": doc["date"],
                "date_basis": doc["date_basis"],
                "doc_id": doc["doc_id"],
                "url": doc["url"],
                "stream": doc["stream"],
                "group": doc["group"],
                "video_id": doc.get("video_id"),
                "flags": sorted(flags),
                "extract": row["extract"],
            }
        )
    live = run_dir / core.LIVE_DIR
    if with_live:
        for name in core.live_inputs(run_dir):
            core.check_lock(live, name)
        statements += load_statements(live, seed, candidacy_start, codebook_path, None, True)
    return sorted(statements, key=lambda s: s["statement_id"])


def apply_overrides(
    statements: Iterable[Mapping[str, Any]], gate_rows: Iterable[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Apply the date overrides of G7 to the statements.

    A G7 detail ``date_override=<day> basis=t0`` replaces the date and the date basis.
    """
    override = {}
    for row in gate_rows:
        if row["gate"] == "G7" and row["detail"].startswith(OVERRIDE):
            day, basis = row["detail"][len(OVERRIDE) :].split(" basis=")
            override[row["statement_id"]] = {"date": day, "date_basis": basis}
    return [{**s, **override.get(s["statement_id"], {})} for s in statements]


def failed_gates(gate_rows: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Return the first failed gate of each statement. G6 does not count."""
    failed: dict[str, str] = {}
    for row in sorted(gate_rows, key=lambda r: (r["statement_id"], int(r["gate"][1:]))):
        if not row["pass"] and row["gate"] not in NOT_REJECTING_GATES:
            failed.setdefault(row["statement_id"], row["gate"])
    return failed


def _sort_key(seed: str) -> Callable[[Mapping[str, Any]], tuple[int, int, str]]:
    def key(s: Mapping[str, Any]) -> tuple[int, int, str]:
        rank = LEVEL_RANK.get(s["level"], 0)
        return (
            rank,
            -date.fromisoformat(s["date"]).toordinal(),
            core.order_key(seed, s["passage_id"]),
        )

    return key


def select(
    statements: Iterable[Mapping[str, Any]],
    seed: str,
    failed: Mapping[str, str],
    domains: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Select the statements of each clause (section 5) and return the rows of selection.jsonl.

    1. Sort by level (S1 and S2 before S3), newest date, then ``order_key(seed, passage_id)``.
    2. Remove the statements that failed a gate. Use S3 only if no S1 or S2 statement stays.
    3. Take the first 2 statements from different documents.
    4. Add the oldest statement if it is 12 months or more older than the newest one.

    ``domains`` keeps only the statements of these policy domains.
    """
    keep = None if domains is None else set(domains)
    by_clause: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for s in statements:
        if "before_window" not in s["flags"] and (keep is None or s["domain"] in keep):
            for clause in s["clauses"]:
                by_clause[(s["cell"], clause)].append(s)
    rows = []
    for (cell, clause), group in sorted(by_clause.items()):
        group = sorted(group, key=_sort_key(seed))
        usable = [s for s in group if s["statement_id"] not in failed]
        if any(s["level"] in ("S1", "S2") for s in usable):
            usable = [s for s in usable if s["level"] != "S3"]
        chosen: dict[str, str] = {}
        docs: list[str] = []
        for s in usable:
            if len(chosen) < 2 and s["doc_id"] not in docs:
                chosen[s["statement_id"]] = "top2"
                docs.append(s["doc_id"])
        if usable:
            newest = max(s["date"] for s in usable)
            oldest = min(usable, key=lambda s: s["date"])
            if oldest["date"] <= year_before(newest):
                chosen.setdefault(oldest["statement_id"], "oldest")
        for order, s in enumerate(group, start=1):
            sid = s["statement_id"]
            reason = chosen.get(sid) or (
                f"gate_failed:{failed[sid]}" if sid in failed else "not_selected"
            )
            rows.append(
                {
                    "cell": cell,
                    "clause_id": clause,
                    "statement_id": sid,
                    "order": order,
                    "selected": sid in chosen,
                    "reason": reason,
                }
            )
    return rows


def select_with_gates(
    statements: list[dict[str, Any]],
    seed: str,
    check: Callable[[dict[str, Any]], list[dict[str, Any]]],
    domains: Iterable[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Select, check each new selected statement with ``check``, and select again.

    ``check`` returns the gate rows of one statement. The loop stops when each selected
    statement has gate rows. It returns the rows of selection.jsonl, the rows of
    gates.jsonl, and the statements with the date overrides of G7.
    """
    domains = None if domains is None else sorted(domains)
    by_id = {s["statement_id"]: s for s in statements}
    gate_rows: list[dict[str, Any]] = []
    checked: set[str] = set()
    while True:
        current = apply_overrides(statements, gate_rows)
        rows = select(current, seed, failed_gates(gate_rows), domains)
        todo = sorted({r["statement_id"] for r in rows if r["selected"]} - checked)
        if not todo:
            gate_rows.sort(key=lambda r: (r["statement_id"], int(r["gate"][1:])))
            return rows, gate_rows, current
        for sid in todo:
            gate_rows.extend(check(by_id[sid]))
            checked.add(sid)
