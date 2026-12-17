"""Packets, coder batches, checks of the coder output, rule 6.3 and adjudication (section 6).

The coders see masked packets only. They write one code for each statement and each
clause. A script combines these codes into one code for each clause (rule 6.3). A third
model decides each difference and each ``contradiction``. No model writes a value.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

from french_elections.retrieval import core
from french_elections.retrieval.selection import days_before, mask_key, year_before
from french_elections.retrieval.value import CODES

PACKET_FLAGS = ("before_candidacy", "conditional")
DIRECTION = {
    "support": "support",
    "support_partial": "support",
    "oppose": "oppose",
    "oppose_partial": "oppose",
    "balance": "balance",
}
TIE_RANK = {"S1": 0, "S2": 1, "S3": 2}
CAP = {"support": "support_partial", "oppose": "oppose_partial"}
STRENGTH = {"support": 2, "support_partial": 1, "oppose": 2, "oppose_partial": 1, "balance": 1}
MAX_REASON_WORDS = 20
BATCH_STATEMENTS = 125

CODER_INSTRUCTION = """# Instruction for the stance coder

Use only the files in this folder. Do not use the web, other files or other agents.

## What you get

`packets.json` holds packets. Each packet has one quiz statement, its clauses and some
numbered statements. Each statement has its age in days before the freeze.

- Neutral words such as `[CANDIDAT]` and `[PARTI]` replace the names.
- Do not use what you know about a person, a party or a political family.
- The text of the packet is the only permitted basis.
- The flag `conditional` means "if X, then I will do Y". Use at most a partial code.
- The flag `before_candidacy` is information only. It does not change the code.

## What you do

Code each statement alone, on each clause of its packet. Use one of these codes:

| Code | Use it when the text ... |
|---|---|
| `support` | clearly asks for the clause or approves it |
| `support_partial` | approves a smaller, narrower or conditional version |
| `oppose` | clearly rejects the clause, or proposes a measure that cannot exist together with it |
| `oppose_partial` | rejects a part, or sets conditions that mostly block it |
| `balance` | clearly takes a middle position or refuses to choose |
| `null` | does not speak about the clause |

- Silence is always `null`. It is never `balance`.
- Support for the law in force, when the clause would change it, is opposition.
- A clause of kind `concession` says what the statement accepts. `oppose` means that the
  person refuses to accept it.
- Each code that is not `null` needs a reason of at most 20 words.
- Do not combine the statements. A script does this.

## What you write

Write `codes.jsonl`. Write one JSON line for each statement and each clause of each
packet, also for `null`:

`{"mask_key": "m-...", "n": 1, "clause_id": "A", "code": "support", "reason": "..."}`

Write `null` as the JSON value `null`. Write no value and no number for the cell.
"""

ADJUDICATOR_INSTRUCTION = """# Instruction for the stance adjudicator

Use only the files in this folder. Do not use the web, other files or other agents.

`cases.json` holds cases. Each case has one masked packet, one clause and two opinions
(opinion 1 and opinion 2) in a random order. An opinion has a clause code, its flags, and
the code and reason for each statement.

- Task `difference`: the two opinions give different codes. Decide the correct code.
- Task `contradiction`: statements of the 30 days before the newest one have different
  directions. Decide the last clear position. If no clear last position exists, decide
  `balance`.

Use the codes of the coder instruction: `support`, `support_partial`, `oppose`,
`oppose_partial`, `balance`, `null`. Silence is `null`, never `balance`. Use only the
text of the packet. Do not use what you know about a person or a party.

Write `decisions.jsonl`, one JSON line for each case:

`{"mask_key": "m-...", "clause_id": "A", "decision": "oppose", "reason": "..."}`

The reason has at most 20 words.
"""


def packet_statements(
    statements: Iterable[Mapping[str, Any]], selection: Iterable[Mapping[str, Any]], seed: str
) -> dict[str, list[Mapping[str, Any]]]:
    """Return the selected statements of each cell in packet order: newest first, then seed.

    The statement number ``n`` is the position in this list, from 1.
    """
    selected = {r["statement_id"] for r in selection if r["selected"]}
    cells: dict[str, list[Mapping[str, Any]]] = {}
    for s in statements:
        if s["statement_id"] in selected:
            cells.setdefault(s["cell"], []).append(s)
    for group in cells.values():
        group.sort(key=lambda s: core.order_key(seed, s["passage_id"]))
        group.sort(key=lambda s: s["date"], reverse=True)
    return dict(sorted(cells.items()))


def packet_index(cells: Mapping[str, list[Mapping[str, Any]]], seed: str) -> list[dict[str, Any]]:
    """Return the rows of packet_index.jsonl: the statement of each number of each packet."""
    return [
        {"cell": cell, "mask_key": mask_key(seed, cell), "n": n, "statement_id": s["statement_id"]}
        for cell, group in sorted(cells.items())
        for n, s in enumerate(group, start=1)
    ]


def write_packet_index(
    run_dir: Path, cells: Mapping[str, list[Mapping[str, Any]]], seed: str
) -> str:
    """Write packet_index.jsonl and lock it. This file stays outside the blind folders."""
    core.write_jsonl(run_dir / "packet_index.jsonl", packet_index(cells, seed))
    return core.lock(run_dir, "packet_index.jsonl")


def build_packets(
    cells: Mapping[str, list[Mapping[str, Any]]],
    items: Mapping[str, Mapping[str, Any]],
    seed: str,
    t0: datetime,
    mask: Callable[[str, str], str],
) -> dict[str, dict[str, Any]]:
    """Build the masked packet of each cell (section 6.1). ``mask(text, candidate_id)``."""
    t0_day = t0.astimezone(core.PARIS).date()
    packets = {}
    for cell, group in cells.items():
        candidate_id, item_id = cell.split("|")
        item = items[item_id]
        packets[cell] = {
            "mask_key": mask_key(seed, cell),
            "item_id": item_id,
            "statement_fr": item["statement_fr"],
            "clauses": [
                {"id": c["id"], "kind": c["kind"], "text_fr": c["text_fr"]} for c in item["clauses"]
            ],
            "statements": [
                {
                    "n": n,
                    "text": mask(s["extract"], candidate_id),
                    "age_days": (t0_day - datetime.fromisoformat(s["date"]).date()).days,
                    "flags": [f for f in s["flags"] if f in PACKET_FLAGS],
                }
                for n, s in enumerate(group, start=1)
            ],
        }
    return packets


def write_packets(run_dir: Path, packets: Mapping[str, Mapping[str, Any]]) -> None:
    """Write ``packets/<mask_key>.json`` for each packet."""
    for packet in packets.values():
        core.write_json(run_dir / "packets" / f"{packet['mask_key']}.json", packet)


def build_coder_batches(
    packets: Mapping[str, Mapping[str, Any]], seed: str, coder: str, out_dir: Path
) -> list[Path]:
    """Write the batch folders of one coder (``A`` or ``B``) and return them.

    The order of the packets is ``seeded_order(seed + coder, mask_keys)``. All domains and
    candidates are mixed. A batch closes when it holds 125 statements or more.
    """
    by_key = {p["mask_key"]: p for p in packets.values()}
    batches: list[list[Mapping[str, Any]]] = [[]]
    for key in core.seeded_order(seed + coder, by_key):
        if sum(len(p["statements"]) for p in batches[-1]) >= BATCH_STATEMENTS:
            batches.append([])
        batches[-1].append(by_key[key])
    folders = []
    for number, batch in enumerate(batches, start=1):
        if not batch:
            continue
        folder = out_dir / f"coder-{coder}-batch-{number:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "INSTRUCTION.md").write_text(CODER_INSTRUCTION, encoding="utf-8")
        core.write_json(folder / "packets.json", batch)
        folders.append(folder)
    return folders


def _reason_errors(where: str, code: str | None, reason: object) -> list[str]:
    if not isinstance(reason, str):
        return [f"{where}: reason is not text"]
    if len(reason.split()) > MAX_REASON_WORDS:
        return [f"{where}: reason has more than {MAX_REASON_WORDS} words"]
    if code is not None and not reason.strip():
        return [f"{where}: code {code} has no reason"]
    return []


def check_coding(
    run_dir: Path,
    name: str,
    rows: Iterable[Mapping[str, Any]],
    packets: Mapping[str, Mapping[str, Any]],
    coder: str,
) -> str:
    """Check the output of one coder, write ``name`` (``coding_a.jsonl``) and lock it.

    Each statement and each clause of each packet needs exactly one line. Each code must
    be valid, and a reason has at most 20 words. The text ``"null"`` becomes ``null``.
    Raise ``ValueError`` with all errors. Return the hash of the lock.
    """
    by_key = {p["mask_key"]: p for p in packets.values()}
    expected = {
        (p["mask_key"], s["n"], c["id"])
        for p in by_key.values()
        for s in p["statements"]
        for c in p["clauses"]
    }
    keys = {"mask_key", "n", "clause_id", "code", "reason"}
    seen: dict[tuple[str, int, str], dict[str, Any]] = {}
    errors = []
    for i, row in enumerate(rows, start=1):
        if set(row) - {"coder"} != keys:
            errors.append(f"line {i}: fields must be {sorted(keys)}")
            continue
        code = None if row["code"] == "null" else row["code"]
        key = (row["mask_key"], row["n"], row["clause_id"])
        if key not in expected:
            errors.append(f"line {i}: no such packet, statement or clause {key}")
        elif key in seen:
            errors.append(f"line {i}: second line for {key}")
        if code not in CODES:
            errors.append(f"line {i}: unknown code {row['code']!r}")
        errors += _reason_errors(f"line {i}", code, row["reason"])
        seen[key] = {**row, "code": code, "coder": coder}
    errors += [f"no line for {key}" for key in sorted(expected - set(seen))]
    if errors:
        raise ValueError(f"{name}: {len(errors)} errors: " + "; ".join(errors[:20]))
    core.write_jsonl(run_dir / name, (seen[k] for k in sorted(seen)))
    return core.lock(run_dir, name)


def combine(entries: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Apply rule 6.3 to the codes of one coder on one clause.

    ``entries`` holds ``n``, ``date``, ``level`` and ``code`` for each statement of the
    packet. For equal dates, the level (S1, S2, S3) and then the packet order decide. The
    packet order of equal dates is the order of ``core.order_key(seed, passage_id)``.

    1. The newest coded statement sets the direction. ``null`` does not count.
    2. The code is the strongest one of this direction in the 12 months before the newest.
       If the newest one is weaker, set ``weaker_later``.
    3. A statement with another direction sets ``changed`` and goes to the history.
    4. If such a statement is from the 30 days before the newest, set ``contradiction``.
       The provisional code is then ``balance``.
    """
    coded = sorted(
        (e for e in entries if e["code"] is not None),
        key=lambda e: (
            -date.fromisoformat(e["date"]).toordinal(),
            TIE_RANK.get(e["level"], 3),
            e["n"],
        ),
    )
    if not coded:
        return {"code": None, "flags": [], "history": [], "newest": None}
    newest = coded[0]
    direction = DIRECTION[newest["code"]]
    start = year_before(newest["date"])
    same = [e["code"] for e in coded if DIRECTION[e["code"]] == direction and e["date"] >= start]
    code = max(same, key=lambda c: STRENGTH[c])
    flags = ["weaker_later"] if STRENGTH[newest["code"]] < STRENGTH[code] else []
    others = [e for e in coded if DIRECTION[e["code"]] != direction]
    if others:
        flags.append("changed")
    if any(e["date"] >= days_before(newest["date"], 30) for e in others):
        flags.append("contradiction")
        code = "balance"
    history = [{"n": e["n"], "code": e["code"], "date": e["date"]} for e in others]
    return {"code": code, "flags": sorted(flags), "history": history, "newest": newest["n"]}


def statement_codes(rows: Iterable[Mapping[str, Any]]) -> dict[tuple[str, int, str], str | None]:
    """Return the code of each ``(mask_key, n, clause_id)`` of a coding file."""
    return {(r["mask_key"], r["n"], r["clause_id"]): r["code"] for r in rows}


def cap(code: str | None, statement: Mapping[str, Any]) -> str | None:
    """Cap ``support`` and ``oppose`` to the partial code for a ``conditional`` statement."""
    return CAP.get(str(code), code) if "conditional" in statement["flags"] else code


def capped_codes(
    packet: Mapping[str, Any],
    group: list[Mapping[str, Any]],
    codes: Mapping[tuple[str, int, str], str | None],
) -> dict[tuple[str, int, str], str | None]:
    """Return the codes of one packet after the cap of section 4.3 for conditional statements."""
    key = packet["mask_key"]
    return {
        (key, n, c["id"]): cap(codes[(key, n, c["id"])], s)
        for n, s in enumerate(group, start=1)
        for c in packet["clauses"]
    }


def clause_results(
    packet: Mapping[str, Any],
    group: list[Mapping[str, Any]],
    codes: Mapping[tuple[str, int, str], str | None],
) -> dict[str, dict[str, Any]]:
    """Apply the cap and rule 6.3 to each clause of one packet for one coder.

    A clause gets the flag ``conditional_capped`` if the cap changed a code.
    """
    key = packet["mask_key"]
    capped = capped_codes(packet, group, codes)
    results = {}
    for c in packet["clauses"]:
        entries = [
            {"n": n, "date": s["date"], "level": s["level"], "code": capped[(key, n, c["id"])]}
            for n, s in enumerate(group, start=1)
        ]
        result = combine(entries)
        if any(
            capped[(key, n, c["id"])] != codes[(key, n, c["id"])] for n in range(1, len(group) + 1)
        ):
            result["flags"] = sorted([*result["flags"], "conditional_capped"])
        results[c["id"]] = result
    return results


def adjudication_cases(
    packets: Mapping[str, Mapping[str, Any]],
    results_a: Mapping[str, Mapping[str, Mapping[str, Any]]],
    results_b: Mapping[str, Mapping[str, Mapping[str, Any]]],
) -> list[dict[str, Any]]:
    """List each clause with a difference between the coders, or with a ``contradiction``."""
    cases = []
    for cell, packet in sorted(packets.items()):
        for c in packet["clauses"]:
            a, b = results_a[cell][c["id"]], results_b[cell][c["id"]]
            contradiction = "contradiction" in a["flags"] + b["flags"]
            if a["code"] != b["code"] or contradiction:
                cases.append(
                    {
                        "cell": cell,
                        "mask_key": packet["mask_key"],
                        "clause_id": c["id"],
                        "task": "difference" if a["code"] != b["code"] else "contradiction",
                        "code_a": a["code"],
                        "code_b": b["code"],
                    }
                )
    return cases


def build_adjudication(
    cases: list[Mapping[str, Any]],
    packets: Mapping[str, Mapping[str, Any]],
    results: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]],
    coding: Mapping[str, Iterable[Mapping[str, Any]]],
    seed: str,
    out_dir: Path,
) -> Path:
    """Write the input folder of the adjudicator and return it.

    ``results`` and ``coding`` have the keys ``A`` and ``B``. For each case the two
    opinions come in the order ``seeded_order(seed, [case + "|A", case + "|B"])``. The
    folder holds no coder name.
    """
    reasons = {
        coder: {(r["mask_key"], r["n"], r["clause_id"]): r for r in rows}
        for coder, rows in coding.items()
    }
    out = []
    for case in cases:
        packet = packets[case["cell"]]
        name = f"{case['mask_key']}|{case['clause_id']}"
        opinions = []
        for label in core.seeded_order(seed, [f"{name}|A", f"{name}|B"]):
            coder = label[-1]
            result = results[coder][case["cell"]][case["clause_id"]]
            opinions.append(
                {
                    "code": result["code"],
                    "flags": result["flags"],
                    "statements": [
                        {
                            k: reasons[coder][(case["mask_key"], s["n"], case["clause_id"])][k]
                            for k in ("code", "reason")
                        }
                        | {"n": s["n"]}
                        for s in packet["statements"]
                    ],
                }
            )
        out.append(
            {
                "mask_key": case["mask_key"],
                "clause_id": case["clause_id"],
                "task": case["task"],
                "packet": packet,
                "opinions": opinions,
            }
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "INSTRUCTION.md").write_text(ADJUDICATOR_INSTRUCTION, encoding="utf-8")
    core.write_json(out_dir / "cases.json", out)
    return out_dir


def check_adjudication(
    run_dir: Path,
    rows: Iterable[Mapping[str, Any]],
    cases: list[Mapping[str, Any]],
    adjudicator: str,
) -> str:
    """Check the decisions, write ``adjudication.jsonl`` with both codes and lock it."""
    by_case = {(c["mask_key"], c["clause_id"]): c for c in cases}
    keys = {"mask_key", "clause_id", "decision", "reason"}
    out: dict[tuple[str, str], dict[str, Any]] = {}
    errors = []
    for i, row in enumerate(rows, start=1):
        if set(row) - {"adjudicator"} != keys:
            errors.append(f"line {i}: fields must be {sorted(keys)}")
            continue
        key = (row["mask_key"], row["clause_id"])
        decision = None if row["decision"] == "null" else row["decision"]
        if key not in by_case or key in out:
            errors.append(f"line {i}: unknown or second line for {key}")
        if decision not in CODES:
            errors.append(f"line {i}: unknown decision {row['decision']!r}")
        errors += _reason_errors(f"line {i}", decision, row["reason"])
        case = by_case.get(key, {})
        out[key] = {
            **row,
            "decision": decision,
            "code_a": case.get("code_a"),
            "code_b": case.get("code_b"),
            "adjudicator": adjudicator,
        }
    errors += [f"no decision for {key}" for key in sorted(set(by_case) - set(out))]
    if errors:
        raise ValueError(f"adjudication: {len(errors)} errors: " + "; ".join(errors[:20]))
    core.write_jsonl(run_dir / "adjudication.jsonl", (out[k] for k in sorted(out)))
    return core.lock(run_dir, "adjudication.jsonl")


def final_codes(
    packet: Mapping[str, Any],
    result_a: Mapping[str, Mapping[str, Any]],
    result_b: Mapping[str, Mapping[str, Any]],
    decisions: Mapping[tuple[str, str], str | None],
) -> dict[str, str | None]:
    """Return the final code of each clause: the decision, or else the agreed code."""
    final = {}
    for c in packet["clauses"]:
        key = (packet["mask_key"], c["id"])
        a, b = result_a[c["id"]], result_b[c["id"]]
        if key in decisions:
            final[c["id"]] = decisions[key]
        elif a["code"] == b["code"] and "contradiction" not in a["flags"] + b["flags"]:
            final[c["id"]] = a["code"]
        else:
            raise ValueError(f"no decision for {key}")
    return final
