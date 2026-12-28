"""Values, public quote, evidence.json, replay, comparison and bias numbers (sections 5 to 9).

The replay reads only locked files. It never calls the network or a model. Two runs on
the same locked files give the same bytes of ``evidence.json``.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from french_elections.config import REPO_ROOT
from french_elections.retrieval import core
from french_elections.retrieval.agreement import agreement_report
from french_elections.retrieval.coding import (
    capped_codes,
    clause_results,
    combine,
    final_codes,
    packet_index,
    packet_statements,
    statement_codes,
)
from french_elections.retrieval.gates import public_text
from french_elections.retrieval.selection import (
    apply_overrides,
    candidacy_starts,
    failed_gates,
    load_documents,
    load_statements,
    mask_key,
    select,
)
from french_elections.retrieval.value import first_core_value, mean_value, stance_value
from french_elections.retrieval.video import not_verified, verified_only

LEADERS_PATH = core.PROTOCOL_DIR / "retrieval-v1-leaders.json"
CODING_INPUTS = (
    "run.json",
    "documents.jsonl",
    "documents_live.jsonl",
    "passages.jsonl",
    "speakers.jsonl",
    "screening.jsonl",
    "selection.jsonl",
    "gates.jsonl",
    "video_checks.jsonl",
    "packet_index.jsonl",
    "coding_a.jsonl",
    "coding_b.jsonl",
)
REPLAY_INPUTS = (*CODING_INPUTS, "adjudication.jsonl")
OWNER_SAMPLE = 0.05
REPORT_ONLY = ("packet", "value_a", "value_b")
Row = dict[str, Any]


def _core(clauses: Iterable[Mapping[str, Any]]) -> list[str]:
    return [c["id"] for c in clauses if c["kind"] == "independent" and c["core"]]


def check_hashes(run: Mapping[str, Any], *paths: Path) -> dict[str, str]:
    """Check each hash of ``run.json["hashes"]`` and return them.

    A key of ``hashes`` is a path relative to the repository root. Each file in ``paths``
    must be one of these files.
    """
    hashes = dict(sorted(run["hashes"].items()))
    for name, digest in hashes.items():
        if core.sha256_file(REPO_ROOT / name) != digest:
            raise ValueError(f"{name} differs from the hash in run.json")
    for path in paths:
        full = path.resolve()
        if (
            not full.is_relative_to(REPO_ROOT)
            or full.relative_to(REPO_ROOT).as_posix() not in hashes
        ):
            raise ValueError(f"{path.name} has no hash in run.json")
    return hashes


def load_run(
    run_dir: Path,
    names: Iterable[str] = REPLAY_INPUTS,
    domains: Iterable[str] | None = None,
    codebook_path: Path = core.CODEBOOK_PATH,
    frame_path: Path = core.FRAME_PATH,
    leaders_path: Path = LEADERS_PATH,
) -> dict[str, Any]:
    """Check the locks and the protocol hashes, then read the run files.

    Each file of ``names`` must exist and be locked. An empty file is locked too. The
    selection and the packet index are computed again and must equal the locked files.
    ``domains`` keeps only the items of these policy domains.
    """
    final = core.final_screening(run_dir)
    names = sorted(final if n == core.SCREENING_MERGED else n for n in names)
    for name in names:
        core.check_lock(run_dir, name)
    run = core.load_json(run_dir / "run.json")
    hashes = check_hashes(run, codebook_path, frame_path, leaders_path)
    locks = core.load_json(run_dir / "locks.json")
    seed = run["seed"]
    keep = None if domains is None else sorted(domains)
    items = {
        i["id"]: i
        for i in core.load_json(codebook_path)["items"]
        if keep is None or i["domain"] in keep
    }
    gates = list(core.read_jsonl(run_dir / "gates.jsonl"))
    statements = apply_overrides(
        load_statements(
            run_dir, seed, candidacy_starts(core.load_json(leaders_path)), codebook_path
        ),
        gates,
    )
    statements = [s for s in statements if s["item_id"] in items]
    selection = select(statements, seed, failed_gates(gates), keep)
    if selection != list(core.read_jsonl(run_dir / "selection.jsonl")):
        raise ValueError("selection.jsonl differs from the selection of the locked files")
    checked = {g["statement_id"] for g in gates}
    missing = sorted({r["statement_id"] for r in selection if r["selected"]} - checked)
    if missing:
        raise ValueError(f"selected statements without gates: {missing[:5]}")
    video_checks = list(core.read_jsonl(run_dir / "video_checks.jsonl"))
    packets = packet_statements(verified_only(statements, video_checks), selection, seed)
    if packet_index(packets, seed) != list(core.read_jsonl(run_dir / "packet_index.jsonl")):
        raise ValueError("packet_index.jsonl differs from the packets of the locked files")

    live = run_dir / core.LIVE_DIR
    live_names = core.live_inputs(run_dir)
    for name in live_names:
        core.check_lock(live, name)
    live_locks = core.load_json(live / "locks.json") if live_names else {}

    def rows(name: str, live_name: str | None = None) -> list[Row]:
        main = list(core.read_jsonl(run_dir / name)) if name in names else []
        extra = live_name or name
        return main + (list(core.read_jsonl(live / extra)) if extra in live_names else [])

    return {
        "run_id": run.get("run_id", seed),
        "seed": seed,
        "t0": run["t0"],
        "inputs": {
            **{name: locks[name] for name in names},
            **{f"{core.LIVE_DIR}/{n}": live_locks[n] for n in live_names},
            **hashes,
        },
        "items": items,
        "candidates": sorted(c["id"] for c in core.load_json(frame_path)["candidates"]),
        "documents": load_documents(run_dir),
        "passages": rows("passages.jsonl"),
        "screening": rows(final, core.final_screening(live) if live_names else None),
        "statements": statements,
        "selection": selection,
        "packets": packets,
        "gates": gates,
        "video_checks": video_checks,
        "coding_a": rows("coding_a.jsonl"),
        "coding_b": rows("coding_b.jsonl"),
        "adjudication": rows("adjudication.jsonl"),
    }


def coder_cells(run: Mapping[str, Any]) -> dict[str, Row]:
    """Apply the cap, rule 6.3 and the value rule for each coder, for each packet."""
    seed = run["seed"]
    raw = {"a": statement_codes(run["coding_a"]), "b": statement_codes(run["coding_b"])}
    cells = {}
    for cell, group in run["packets"].items():
        item = run["items"][cell.split("|")[1]]
        packet = {"mask_key": mask_key(seed, cell), "clauses": item["clauses"]}
        out: Row = {"group": group, "packet": packet, "codes": {}}
        for coder in ("a", "b"):
            result = clause_results(packet, group, raw[coder])
            out[coder] = result
            out["codes"][coder] = capped_codes(packet, group, raw[coder])
            out[f"value_{coder}"] = stance_value(
                item["clauses"], {k: r["code"] for k, r in result.items()}
            )[0]
        cells[cell] = out
    return cells


def write_agreement(
    run_dir: Path, domains: Iterable[str] | None = None, **paths: Path
) -> dict[str, Any]:
    """Compute the agreement of section 6.6 on the locked coding files and write it."""
    run = load_run(run_dir, CODING_INPUTS, domains, **paths)
    rows = [
        {
            "cell": cell,
            "candidate_id": cell.split("|")[0],
            "domain": run["items"][cell.split("|")[1]]["domain"],
            "value_a": c["value_a"],
            "value_b": c["value_b"],
        }
        for cell, c in coder_cells(run).items()
    ]
    report = agreement_report(rows)
    core.write_json(run_dir / "agreement.json", report)
    return report


def access_failures(documents: Iterable[Mapping[str, Any]]) -> set[str]:
    """Return the candidates with a stream where most documents have an access code.

    "Most" means more than half of the documents of the candidate in this stream.
    """
    counts: dict[tuple[str, str], list[int]] = {}
    for d in documents:
        count = counts.setdefault((d["candidate_id"], d["stream"]), [0, 0])
        count[0] += str(d["code"]).startswith("A_")
        count[1] += 1
    return {cand for (cand, _), (failed, total) in counts.items() if failed * 2 > total}


def _quote(s: Mapping[str, Any], gates: Mapping[tuple[str, str], Row]) -> Row:
    g2 = gates.get((s["statement_id"], "G2"))
    g6 = gates.get((s["statement_id"], "G6"))
    return {
        "text": public_text(s["extract"]),
        "url": g2["detail"] if g2 and g2["pass"] else s["url"],
        "archive_url": g6["detail"] if g6 and g6["pass"] else None,
        "date": s["date"],
        "level": s["level"],
        "doc_id": s["doc_id"],
    }


def public_quote(
    c: Mapping[str, Any], final: Mapping[str, str | None], value: float | None, reason: str
) -> tuple[Mapping[str, Any] | None, list[Mapping[str, Any]]]:
    """Choose the statement of the public quote and of the other side (section 5, end).

    A statement "has a code" when coder A or coder B gave it this code. Statements with
    the code from both coders come first. Inside each group the newest statement wins.
    """
    if value is None:
        return None, []
    group, codes, mk = c["group"], c["codes"], c["packet"]["mask_key"]
    core_ids = _core(c["packet"]["clauses"])

    def newest(clauses: list[str], test: Callable[[str | None], bool]) -> Mapping[str, Any] | None:
        for need in (2, 1):
            for n, s in enumerate(group, start=1):
                hits = [sum(test(codes[x][(mk, n, k)]) for x in ("a", "b")) for k in clauses]
                if max(hits) >= need:
                    return s
        return None

    def side(name: str) -> Callable[[str | None], bool]:
        return lambda code: code is not None and code.startswith(name)

    if value != 0:
        name = "support" if value > 0 else "oppose"
        k = next(k for k in core_ids if side(name)(final[k]))
        return newest([k], lambda code: code == final[k]) or newest([k], side(name)), []
    if reason == "balance_only":
        k = next(k for k in core_ids if final[k] == "balance")
        found = newest([k], lambda code: code == "balance")
        if found:
            return found, []
    pair = [s for s in (newest(core_ids, side("support")), newest(core_ids, side("oppose"))) if s]
    pair.sort(key=lambda s: group.index(s))
    return (pair[0] if pair else None), pair[1:]


def _counts(run: Mapping[str, Any]) -> dict[str, Counter[str]]:
    """Count documents by candidate, and passages, screened passages and statements by cell."""
    by_mask = {mask_key(run["seed"], p["passage_id"]): p for p in run["passages"]}
    counts: dict[str, Counter[str]] = {
        "documents": Counter(d["candidate_id"] for d in run["documents"] if d["taken"]),
        "passages": Counter(
            core.cell_id(p["candidate_id"], item)
            for p in run["passages"]
            if not p["duplicate_of"]
            for item in p["items"]
        ),
        "screened": Counter(
            core.cell_id(by_mask[r["mask_key"]]["candidate_id"], r["item_id"])
            for r in run["screening"]
        ),
        "statements": Counter(s["cell"] for s in run["statements"]),
    }
    return counts


def _campaign(s: Mapping[str, Any]) -> bool:
    own = s["stream"] == "O" or (s["stream"] == "L" and s.get("group") == "L1")
    return own and s["level"] == "S2"


def _history(
    c: Mapping[str, Any] | None,
    mine: list[Mapping[str, Any]],
    past: list[Row],
    flags: set[str],
) -> list[Row]:
    """Return the history of a cell.

    The history holds the statements before the window, the older statements in the window
    with another direction (flag ``changed``), and the passages with ``R7_past_only``.
    Add the flag ``programme_differs`` (section 2.8) when the statement that sets the
    direction is not from a campaign page, and a campaign page (stream O, S2) on the same
    clause has another direction.
    """
    history: dict[str, Row] = {h["statement_id"]: h for h in past}
    history |= {
        s["statement_id"]: {
            "statement_id": s["statement_id"],
            "date": s["date"],
            "url": s["url"],
            "reason": "before_window",
            "codes": {},
        }
        for s in mine
        if "before_window" in s["flags"]
    }
    for coder in ("a", "b") if c else ():
        for clause, result in c[coder].items():
            for h in result["history"]:
                s = c["group"][h["n"] - 1]
                entry = history.setdefault(
                    s["statement_id"],
                    {
                        "statement_id": s["statement_id"],
                        "date": s["date"],
                        "url": s["url"],
                        "reason": "other_direction",
                        "codes": {},
                    },
                )
                entry["codes"].setdefault(clause, {"a": None, "b": None})[coder] = h["code"]
                newest = c["group"][result["newest"] - 1]
                if _campaign(s) and not _campaign(newest):
                    flags.add("programme_differs")
    return sorted(history.values(), key=lambda h: (h["date"], h["statement_id"]))


def evidence_cells(run: Mapping[str, Any]) -> list[Row]:
    """Compute the final codes, the value, the null type and the quotes of all 480 cells.

    Each cell also holds ``value_a``, ``value_b`` and ``packet`` for the reports. The
    replay does not write these three fields.
    """
    coded = coder_cells(run)
    decisions = {(r["mask_key"], r["clause_id"]): r["decision"] for r in run["adjudication"]}
    gates = {(g["statement_id"], g["gate"]): g for g in run["gates"]}
    access = access_failures(run["documents"])
    selected = {r["statement_id"] for r in run["selection"] if r["selected"]}
    unverified = not_verified(run["statements"], run["selection"], run.get("video_checks", []))
    counts = _counts(run)
    docs = {d["doc_id"]: d for d in run["documents"]}
    by_mask = {mask_key(run["seed"], p["passage_id"]): p for p in run["passages"]}
    past: dict[str, list[Row]] = {}
    for r in run["screening"]:
        if r["code"] == "R7_past_only":
            p = by_mask[r["mask_key"]]
            doc = docs[p["doc_id"]]
            past.setdefault(core.cell_id(p["candidate_id"], r["item_id"]), []).append(
                {
                    "statement_id": f"{p['passage_id']}|{r['item_id']}",
                    "date": doc["date"],
                    "url": doc["url"],
                    "reason": "R7_past_only",
                    "codes": {},
                }
            )
    by_cell: dict[str, list[Mapping[str, Any]]] = {}
    for s in run["statements"]:
        by_cell.setdefault(s["cell"], []).append(s)
    cells = []
    for cand in run["candidates"]:
        for item_id, item in run["items"].items():
            cell = core.cell_id(cand, item_id)
            clauses = item["clauses"]
            mine = by_cell.get(cell, [])
            c = coded.get(cell)
            if c:
                res_a, res_b = c["a"], c["b"]
                final = final_codes(c["packet"], res_a, res_b, decisions)
            else:
                empty: Row = {"code": None, "flags": [], "history": []}
                res_a = res_b = {k["id"]: empty for k in clauses}
                final = {k["id"]: None for k in clauses}
            value, reason = stance_value(clauses, final)
            value = None if value is None else value + 0.0
            null_type = None
            if value is None:
                null_type = "null_off_clause" if c else "null_searched"
                null_type = "null_access" if cand in access else null_type
            quote, others = public_quote(c, final, value, reason) if c else (None, [])
            flags = {f for r in (*res_a.values(), *res_b.values()) for f in r["flags"]}
            if any(s["statement_id"] in selected and s["level"] == "S3" for s in mine):
                flags.add("party_only")
            for s in [quote, *others] if quote else []:
                flags.update(
                    set(s["flags"]) & {"before_candidacy", "conditional", "date_estimated"}
                )
            history = _history(c, mine, past.get(cell, []), flags)
            cells.append(
                {
                    "cell": cell,
                    "candidate_id": cand,
                    "item_id": item_id,
                    "value": value,
                    "value_reason": reason,
                    "null_type": null_type,
                    "clause_codes": {
                        k["id"]: {
                            "a": res_a[k["id"]]["code"],
                            "b": res_b[k["id"]]["code"],
                            "final": final[k["id"]],
                        }
                        for k in clauses
                    },
                    "flags": sorted(flags),
                    "quote": _quote(quote, gates) if quote else None,
                    "quotes_other_side": [_quote(s, gates) for s in others],
                    "history": history,
                    "not_verified": sorted(
                        s["statement_id"] for s in mine if s["statement_id"] in unverified
                    ),
                    "n": {
                        "documents": counts["documents"][cand],
                        "passages": counts["passages"][cell],
                        "screened": counts["screened"][cell],
                        "statements": counts["statements"][cell],
                    },
                    "value_a": c["value_a"] if c else None,
                    "value_b": c["value_b"] if c else None,
                    "packet": bool(c),
                }
            )
    return sorted(cells, key=lambda c: c["cell"])


def replay(run_dir: Path, domains: Iterable[str] | None = None, **paths: Path) -> bytes:
    """Compute selection, final codes, values and evidence.json again from the locked files.

    Return the bytes of evidence.json. The function reads only locked files and the
    protocol files whose hashes are in run.json.
    """
    run = load_run(run_dir, REPLAY_INPUTS, domains, **paths)
    evidence = {
        "run_id": run["run_id"],
        "seed": run["seed"],
        "t0": run["t0"],
        "inputs": run["inputs"],
        "cells": [
            {k: v for k, v in c.items() if k not in REPORT_ONLY} for c in evidence_cells(run)
        ],
    }
    return (json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def write_evidence(run_dir: Path, domains: Iterable[str] | None = None, **paths: Path) -> str:
    """Write evidence.json and lock it, or compare it with the locked file.

    Raise ``ValueError`` if a replay gives other bytes than the locked evidence.json.
    Return the SHA-256 of the file.
    """
    data = replay(run_dir, domains, **paths)
    path = run_dir / "evidence.json"
    if path.exists():
        core.check_lock(run_dir, "evidence.json")
        if path.read_bytes() != data:
            raise ValueError("the replay gives other bytes than the locked evidence.json")
        return core.sha256_file(path)
    path.write_bytes(data)
    return core.lock(run_dir, "evidence.json")


def _sign(v: float) -> int:
    return (v > 0) - (v < 0)


def comparison(cells: Iterable[Mapping[str, Any]], old: Mapping[str, float | None]) -> list[Row]:
    """Return the table of section 6.7: old value, new value and the reason of the change."""
    rows = []
    for c in sorted(cells, key=lambda c: c["cell"]):
        before, after = old.get(c["cell"]), c["value"]
        if before == after:
            change = "same"
        elif before is None:
            change = "new_value"
        elif after is None:
            change = "new_null"
        elif _sign(before) != _sign(after):
            # On the 5-point scale, each change of 1 point or more also changes the sign.
            change = "sign"
        else:
            change = "half_point"
        rows.append(
            {
                "cell": c["cell"],
                "old": before,
                "new": after,
                "change": change,
                "reason": c["null_type"] or c["value_reason"],
            }
        )
    return rows


def owner_list(
    cells: Iterable[Mapping[str, Any]],
    old: Mapping[str, float | None],
    packets: Mapping[str, Mapping[str, Any]],
    seed: str,
) -> list[Row]:
    """Return the masked list of section 6.7 for the owner, in seeded order.

    In the list: all opposite signs and all value-against-``null`` cases between the
    coders; all changes of 1 point or more and of sign against the old values; a seeded 5%
    of the other cells with a packet. ``packets`` maps a mask key to its masked packet.
    The list shows no candidate, no source, no old value and no reason.
    """
    must, others = [], []
    for c in cells:
        if not c["packet"]:
            continue
        a, b, before, after = c["value_a"], c["value_b"], old.get(c["cell"]), c["value"]
        coders_differ = (a is None) != (b is None) or (a is not None and a * b < 0)
        moved = (
            before is not None
            and after is not None
            and (abs(after - before) >= 1 or _sign(after) != _sign(before))
        )
        (must if coders_differ or moved else others).append(mask_key(seed, c["cell"]))
    sample = core.seeded_order(seed + "owner-sample", others)
    chosen = must + sample[: math.ceil(OWNER_SAMPLE * len(others))]
    by_key = {mask_key(seed, c["cell"]): c for c in cells}
    return [
        {
            "mask_key": key,
            "packet": packets[key],
            "clause_codes": by_key[key]["clause_codes"],
            "value": by_key[key]["value"],
        }
        for key in core.seeded_order(seed + "owner-list", chosen)
    ]


def _coder_value(
    c: Mapping[str, Any], coder: str, keep: Callable[[Mapping[str, Any]], bool]
) -> float | None:
    mk, clauses = c["packet"]["mask_key"], c["packet"]["clauses"]
    codes = c["codes"][coder]
    result = {
        k["id"]: combine(
            {"n": n, "date": s["date"], "level": s["level"], "code": codes[(mk, n, k["id"])]}
            for n, s in enumerate(c["group"], start=1)
            if keep(s)
        )["code"]
        for k in clauses
    }
    return stance_value(clauses, result)[0]


def bias_report(run: Mapping[str, Any], cells: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the numbers of section 9 that a script can compute alone."""
    coded = coder_cells(run)
    items = run["items"]
    finals = [c for c in cells if c["packet"]]
    rules = {"first_core": 0, "mean": 0}
    for c in finals:
        clauses = items[c["item_id"]]["clauses"]
        final = {k: v["final"] for k, v in c["clause_codes"].items()}
        rules["first_core"] += first_core_value(clauses, final) != c["value"]
        rules["mean"] += mean_value(clauses, final) != c["value"]
    groups: dict[str, int] = {}
    for c in coded.values():
        for s in c["group"]:
            groups[f"{s['stream']}:{s['group']}"] = groups.get(f"{s['stream']}:{s['group']}", 0) + 1
    total = sum(groups.values())
    without = {}
    for g in sorted(groups):
        keep = lambda s, g=g: f"{s['stream']}:{s['group']}" != g  # noqa: E731
        without[g] = {
            coder: sum(_coder_value(c, coder, keep) != c[f"value_{coder}"] for c in coded.values())
            for coder in ("a", "b")
        }
    valued = [c for c in finals if c["value"] is not None]
    s2_only = sum(all(s["level"] == "S2" for s in coded[c["cell"]]["group"]) for c in valued)
    effort = {
        cand: {
            key: sum(c["n"][key] for c in cells if c["candidate_id"] == cand)
            for key in ("passages", "screened", "statements")
        }
        | {"documents": _counts(run)["documents"][cand]}
        for cand in run["candidates"]
    }
    return {
        "value_rules_changed": rules,
        "n_cells_with_packet": len(finals),
        "statements_by_group": {
            g: {"n": n, "share": round(n / total, 6)} for g, n in sorted(groups.items())
        },
        "without_group_changed": without,
        "s2_only": {"n": s2_only, "share": round(s2_only / len(valued), 6) if valued else None},
        "effort_by_candidate": effort,
    }


def write_reports(
    run_dir: Path,
    old: Mapping[str, float | None],
    domains: Iterable[str] | None = None,
    **paths: Path,
) -> dict[str, str]:
    """Write comparison.jsonl, owner_list.json and bias.json after the lock of evidence.json.

    ``old`` maps each cell to its old value. The packets come from ``packets/``.
    """
    core.check_lock(run_dir, "evidence.json")
    run = load_run(run_dir, REPLAY_INPUTS, domains, **paths)
    cells = evidence_cells(run)
    packets = {p.stem: core.load_json(p) for p in sorted((run_dir / "packets").glob("*.json"))}
    return {
        "comparison.jsonl": core.write_jsonl(run_dir / "comparison.jsonl", comparison(cells, old)),
        "owner_list.json": core.write_json(
            run_dir / "owner_list.json", owner_list(cells, old, packets, run["seed"])
        ),
        "bias.json": core.write_json(run_dir / "bias.json", bias_report(run, cells)),
    }
