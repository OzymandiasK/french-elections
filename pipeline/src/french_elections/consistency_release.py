"""Parliamentary consistency for the v0.3.1 stances (retrieval v1, deviation 32).

The v0.3.0 file gives each (candidate, vote) entry a ``bill_polarity`` relative to the old
stance of that candidate. This module codes each vote once, without a candidate, against
the core_15 items of its domain, and then derives the polarity from the v0.3.1 stances:

1. ``vote_tasks``: one blind task for each vote (identity words masked).
2. ``check_codes``: validate the answers of one annotator.
3. ``resolve``: two annotators; a third decides where they differ; no majority means the
   vote is not scored.
4. ``rebuild``: new polarity = item polarity x sign of the v0.3.1 stance on that item. A vote
   with no item, or with a ``null`` or 0 stance, goes to the neutral context votes and keeps
   its old ``bill_polarity`` (the status rule does not use it there; the schema needs a
   non-zero value). The status rules of ``compare_program_vs_votes`` do not change.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from french_elections.claims_v1.score import mask_identity_tokens
from french_elections.ingestion.parliament import (
    VoteRecord,
    coerce_policy_domain,
    compare_program_vs_votes,
)
from french_elections.typography import format_french_typography

Row = dict[str, Any]

VOTE_LISTS = (
    "supporting_votes",
    "discrepancy_votes",
    "abstain_or_absent_votes",
    "neutral_context_votes",
)
NONE = "none"
LABELS_FR = {
    1.0: "d’accord",
    0.5: "plutôt d’accord",
    0.0: "neutre",
    -0.5: "plutôt pas d’accord",
    -1.0: "pas d’accord",
}

INSTRUCTION = """# Code each parliamentary vote against the quiz items of its domain

Each line of `tasks.jsonl` is one roll-call vote of the French Assemblée nationale, the
Sénat or the European Parliament. It gives the bill title, a short summary of what a vote
"for" does, the policy domain, and the core quiz items of that domain (`items`).

For each vote, decide:

1. `item_id`: the one item of `items` that the vote tests most directly. A vote tests an
   item when a vote "for" moves the law toward what the item statement asks, or away from
   it. Write `"none"` when no item of the list is tested.
2. `polarity_for`: `1` when a vote "for" moves toward the item statement (agrees with it),
   `-1` when a vote "for" moves away from it. Write `0` only with `"none"`.
3. `reason`: one short English sentence.

Rules:

- Judge only the content of the vote. Words in `[masqué]` are masked names; do not guess
  them. Do not use the web.
- A vote against a measure that the item asks for has `polarity_for = -1` for the measure
  itself: code what a vote "for" does.
- Write `output.jsonl`: one JSON line for each task, in task order, with exactly the keys
  `vote_id`, `item_id`, `polarity_for`, `reason`. No code fence.
"""


def _all_votes(consistency: Mapping[str, Any]) -> list[tuple[str, str, Row]]:
    """Return ``(candidate_id, domain, vote)`` for each vote entry of each check."""
    out = []
    for cand in consistency["candidates"]:
        for check in cand["checks"]:
            for key in VOTE_LISTS:
                for vote in check.get(key, []):
                    out.append((cand["candidate_id"], check["domain"], vote))
    return out


def core_items(quiz: Mapping[str, Any]) -> dict[str, list[Row]]:
    """Map each domain to its core_15 items (id and statement)."""
    out: dict[str, list[Row]] = {}
    for item in quiz["quiz_items"]:
        if item["tier"] == "core_15":
            out.setdefault(item["domain"], []).append(
                {
                    "item_id": item["id"],
                    "statement_fr": item["statement"]["fr"],
                    "statement_en": item["statement"]["en"],
                }  # fmt: skip
            )
    return out


def vote_tasks(consistency: Mapping[str, Any], quiz: Mapping[str, Any]) -> list[Row]:
    """Return one blind task for each vote id, sorted by vote id, with identity words masked."""
    items = core_items(quiz)
    seen: dict[str, Row] = {}
    for _, domain, vote in _all_votes(consistency):
        if vote["vote_id"] in seen:
            continue
        text = {"bill_title": vote["bill_title"], "summary": vote["summary"]}
        masked, _ = mask_identity_tokens(text)
        seen[vote["vote_id"]] = {
            "vote_id": vote["vote_id"],
            "chamber": vote["chamber"],
            "vote_date": vote["vote_date"],
            "domain": domain,
            "bill_title": masked["bill_title"],
            "summary": masked["summary"],
            "items": items.get(domain, []),
        }
    return [seen[k] for k in sorted(seen)]


def write_folder(tasks: Sequence[Mapping[str, Any]], folder: Path) -> None:
    """Write ``INSTRUCTION.md`` and ``tasks.jsonl`` for one annotator."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "INSTRUCTION.md").write_text(INSTRUCTION, encoding="utf-8")
    lines = "".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks)
    (folder / "tasks.jsonl").write_text(lines, encoding="utf-8")


def check_codes(path: Path, tasks: Sequence[Mapping[str, Any]]) -> list[Row]:
    """Validate an annotator's ``output.jsonl``: one line for each task, legal item codes."""
    allowed = {t["vote_id"]: {i["item_id"] for i in t["items"]} for t in tasks}
    rows: dict[str, Row] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("```"):
            continue
        row = json.loads(line)
        vid, item, pol = row["vote_id"], row["item_id"], int(row["polarity_for"])
        if vid not in allowed:
            raise ValueError(f"unknown vote {vid}")
        if vid in rows:
            raise ValueError(f"duplicate vote {vid}")
        if item == NONE:
            if pol != 0:
                raise ValueError(f"{vid}: 'none' needs polarity 0")
        elif item not in allowed[vid] or pol not in (1, -1):
            raise ValueError(f"{vid}: bad code {item} {pol}")
        rows[vid] = {"vote_id": vid, "item_id": item, "polarity_for": pol,
                     "reason": str(row.get("reason", ""))}  # fmt: skip
    missing = sorted(set(allowed) - set(rows))
    if missing:
        raise ValueError(f"{len(missing)} votes without a code, first {missing[0]}")
    return [rows[k] for k in sorted(rows)]


def _key(row: Mapping[str, Any]) -> tuple[str, int]:
    return (str(row["item_id"]), int(row["polarity_for"]))


def disagreements(a: Iterable[Mapping[str, Any]], b: Iterable[Mapping[str, Any]]) -> list[str]:
    """Return the vote ids where two annotators give a different (item, polarity) code."""
    bb = {r["vote_id"]: r for r in b}
    return sorted(r["vote_id"] for r in a if _key(r) != _key(bb[r["vote_id"]]))


def resolve(
    a: Iterable[Mapping[str, Any]],
    b: Iterable[Mapping[str, Any]],
    c: Iterable[Mapping[str, Any]] | None = None,
) -> list[Row]:
    """Return the final code of each vote: agreement of a and b, else the majority with c.

    A vote without a majority gets ``item_id = "none"`` and ``decided_by = "no majority"``.
    """
    bb = {r["vote_id"]: r for r in b}
    cc = {r["vote_id"]: r for r in (c or [])}
    out = []
    for row in a:
        vid = row["vote_id"]
        ka, kb = _key(row), _key(bb[vid])
        if ka == kb:
            item, pol, how = ka[0], ka[1], "a and b agree"
        else:
            if vid not in cc:
                raise ValueError(f"{vid}: a and b differ and no third code")
            kc = _key(cc[vid])
            if kc in (ka, kb):
                item, pol, how = kc[0], kc[1], "majority with c"
            else:
                item, pol, how = NONE, 0, "no majority"
        out.append({"vote_id": vid, "item_id": item, "polarity_for": pol, "decided_by": how})
    return sorted(out, key=lambda r: r["vote_id"])


def stances_by_candidate(seed: Mapping[str, Any]) -> dict[tuple[str, str], float | None]:
    """Map ``(candidate_id, item_id)`` to the stance of a stance seed."""
    out: dict[tuple[str, str], float | None] = {}
    for item_id, rows in seed["stances_by_quiz_item"].items():
        for row in rows:
            out[(row["candidate_id"], item_id)] = row.get("stance")
    return out


def _sign(value: float | None) -> int:
    if value is None or value == 0:
        return 0
    return 1 if value > 0 else -1


def _record(vote: Mapping[str, Any], polarity: float) -> VoteRecord:
    """Return a ``VoteRecord`` of a stored vote with the given polarity."""
    return VoteRecord(
        **{
            **vote,
            "vote_date": date.fromisoformat(str(vote["vote_date"])),
            "domain": coerce_policy_domain(vote["domain"]),
            "topic_tags": tuple(vote.get("topic_tags") or ()),
            "bill_polarity": polarity,
        }
    )


def stance_summary(cid: str, domain: str, items: Mapping[str, list[Row]], stances: Any) -> str:
    """Return the fixed French text of a candidate's v0.3.1 stances on a domain's core items."""
    parts = []
    for item in items.get(domain, []):
        value = stances.get((cid, item["item_id"]))
        label = "position non sourcée" if value is None else LABELS_FR[float(value)]
        number = "" if value is None else f" ({value:+.1f})".replace(".", ",")
        parts.append(f"{item['item_id']} « {item['statement_fr']} » : {label}{number}")
    return format_french_typography("Positions v0.3.1 : " + " ; ".join(parts) + ".")


def validity(
    consistency: Mapping[str, Any],
    codes: Iterable[Mapping[str, Any]],
    old_stances: Mapping[tuple[str, str], float | None],
) -> Row:
    """Compare the item polarity with the v0.2.0 curation (old polarity x old stance sign).

    Counts only entries whose item is not "none" and whose old stance is not null or 0.
    """
    by = {r["vote_id"]: r for r in codes}
    agree = total = 0
    for cid, _, vote in _all_votes(consistency):
        code = by[vote["vote_id"]]
        if code["item_id"] == NONE:
            continue
        sign = _sign(old_stances.get((cid, code["item_id"])))
        if sign == 0:
            continue
        total += 1
        agree += int(round(vote["bill_polarity"]) * sign == code["polarity_for"])
    return {"compared": total, "agree": agree, "rate": round(agree / total, 4) if total else None}


def check_summaries(check: Mapping[str, Any]) -> tuple[str, str]:
    """Return the French and English summaries of one rebuilt check.

    The total counts every vote of the check, context votes included. A check without a
    scored vote never says that the stance is neutral: it says that no vote compares with
    the v0.3.1 positions.
    """
    aligned = len(check["supporting_votes"])
    contra = len(check["discrepancy_votes"])
    absent = len(check["abstain_or_absent_votes"])
    context = len(check["neutral_context_votes"])
    total = aligned + contra + absent + context
    if aligned + contra + absent == 0:
        fr = f"Aucun scrutin comparable aux positions v0.3.1 : {context} scrutin(s) en contexte."
        en = f"No ballot compares with the v0.3.1 positions: {context} ballot(s) kept as context."
        return format_french_typography(fr), en
    if check["status"] == "aligned":
        fr = (
            f"Cohérent : {aligned} vote(s) aligné(s) sur {total} scrutin(s) analysé(s)"
            f" ({absent} abstention(s) ou absence(s)"
        )
        en = (
            f"Aligned: {aligned} aligned vote(s) out of {total} matched ballot(s)"
            f" ({absent} abstention(s) or absence(s)"
        )
    elif check["status"] == "contradicted":
        fr = (
            f"Contradiction constatée : {contra} vote(s) opposé(s) à la position déclarée"
            f" sur {total} scrutin(s) analysé(s) ({absent} abstention(s) ou absence(s)"
        )
        en = (
            f"Contradicted: {contra} vote(s) opposing the stated position across {total}"
            f" matched ballot(s) ({absent} abstention(s) or absence(s)"
        )
    else:
        fr = (
            f"Bilan nuancé : {aligned} vote(s) aligné(s), {contra} vote(s) en contradiction"
            f" sur {total} scrutin(s) analysé(s) ({absent} abstention(s) ou absence(s)"
        )
        en = (
            f"Nuanced record: {aligned} aligned vote(s), {contra} contradicting vote(s)"
            f" across {total} matched ballot(s) ({absent} abstention(s) or absence(s)"
        )
    if context:
        fr += f", {context} scrutin(s) en contexte"
        en += f", {context} ballot(s) kept as context"
    return format_french_typography(fr + ")."), en + ")."


def rebuild(
    consistency: Mapping[str, Any],
    codes: Iterable[Mapping[str, Any]],
    seed: Mapping[str, Any],
    quiz: Mapping[str, Any],
    generated_at: str,
    as_of: str,
) -> Row:
    """Return the consistency file with polarities, statuses and summaries from v0.3.1."""
    by = {r["vote_id"]: r for r in codes}
    stances = stances_by_candidate(seed)
    items = core_items(quiz)
    candidates = []
    for cand in consistency["candidates"]:
        cid = cand["candidate_id"]
        checks = []
        for check in cand["checks"]:
            domain = check["domain"]
            scored: list[VoteRecord] = []
            neutral: list[VoteRecord] = []
            for key in VOTE_LISTS:
                for vote in check.get(key, []):
                    code = by[vote["vote_id"]]
                    sign = _sign(stances.get((cid, code["item_id"])))
                    if code["item_id"] == NONE or sign == 0:
                        neutral.append(_record(vote, float(vote["bill_polarity"])))
                    else:
                        scored.append(_record(vote, float(code["polarity_for"] * sign)))
            summary = stance_summary(cid, domain, items, stances)
            stance = {"domain": domain, "summary": summary, "expected_direction": "for"}
            # Only scored votes enter the comparison. Every vote with item "none" or a
            # null or 0 stance, abstentions included, is a context vote (deviation 32, rule 4).
            payload = compare_program_vs_votes(cid, [stance], scored)["results"][0].to_dict()
            if not scored:
                payload["status"] = "nuanced"
            payload["neutral_context_votes"] = [v.to_dict() for v in neutral]
            payload["matched_vote_count"] = len(scored) + len(neutral)
            payload["summary_fr"], payload["summary_en"] = check_summaries(payload)
            checks.append({k: payload[k] for k in check})
        candidates.append({**cand, "checks": checks})
    return {
        **consistency,
        "generated_at": generated_at,
        "as_of_date": as_of,
        "candidates": candidates,
    }


def status_table(consistency: Mapping[str, Any]) -> Counter[str]:
    """Count the check statuses of a consistency file."""
    return Counter(ch["status"] for c in consistency["candidates"] for ch in c["checks"])


# --- Command line ---------------------------------------------------------------------------

app = typer.Typer(help="Parliamentary consistency for the v0.3.1 stances (deviation 32).")

REPO = Path(__file__).resolve().parents[3]
CONSISTENCY = REPO / "data" / "processed" / "parliamentary_consistency.json"
QUIZ = REPO / "data" / "seeds" / "quiz_items_seed.json"
SEED = REPO / "data" / "seeds" / "candidate_stances_seed.json"


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


Opt = typer.Option
Consistency = Annotated[Path, Opt("--consistency", help="v0.3.0 consistency file.")]
Quiz = Annotated[Path, Opt("--quiz", help="Quiz items seed.")]
Codes = Annotated[list[Path], Opt("--codes", help="output.jsonl of an annotator; repeat it.")]
Folder = Annotated[Path, Opt("--folder", help="Annotator folder to write.")]


@app.command("tasks")
def cmd_tasks(folder: Folder, consistency: Consistency = CONSISTENCY, quiz: Quiz = QUIZ) -> None:
    """Write the blind vote tasks and the instruction into --folder."""
    tasks = vote_tasks(_load(consistency), _load(quiz))
    write_folder(tasks, folder)
    typer.echo(f"{len(tasks)} vote tasks in {folder}")


@app.command("disagree")
def cmd_disagree(
    codes: Codes, folder: Folder, consistency: Consistency = CONSISTENCY, quiz: Quiz = QUIZ
) -> None:
    """Write the tasks where the first two annotators differ into --folder."""
    tasks = vote_tasks(_load(consistency), _load(quiz))
    a, b = (check_codes(p, tasks) for p in codes)
    ids = set(disagreements(a, b))
    write_folder([t for t in tasks if t["vote_id"] in ids], folder)
    typer.echo(f"{len(ids)} disagreements in {folder}")


@app.command("rebuild")
def cmd_rebuild(
    codes: Codes,
    out: Annotated[Path, Opt("--out", help="Consistency file to write.")],
    generated_at: Annotated[str, Opt("--generated-at", help="ISO time of the rebuild.")],
    as_of: Annotated[str, Opt("--as-of", help="Day of the data (YYYY-MM-DD).")],
    old_seed: Annotated[Path, Opt("--old-seed", help="v0.3.0 stance seed (validity check).")],
    resolved_out: Annotated[Path, Opt("--resolved-out", help="Final codes JSONL to write.")],
    consistency: Consistency = CONSISTENCY,
    quiz: Quiz = QUIZ,
    seed: Annotated[Path, Opt("--seed", help="v0.3.1 stance seed.")] = SEED,
) -> None:
    """Resolve the codes (a, b, then c), write the final codes and the rebuilt file."""
    old, quiz_data = _load(consistency), _load(quiz)
    tasks = vote_tasks(old, quiz_data)
    if len(codes) not in (2, 3):
        raise typer.BadParameter("give two or three --codes files (a, b, then c)")
    checked = [check_codes(p, tasks) for p in codes[:2]]
    # Annotator c codes only the votes where a and b differ.
    split = set(disagreements(checked[0], checked[1]))
    third = None
    if len(codes) == 3:
        third = check_codes(codes[2], [t for t in tasks if t["vote_id"] in split])
    final = resolve(checked[0], checked[1], third)
    resolved_out.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in final), encoding="utf-8"
    )
    new = rebuild(old, final, _load(seed), quiz_data, generated_at, as_of)
    out.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    old_stances = stances_by_candidate(_load(old_seed))
    typer.echo(f"a/b disagreements: {len(disagreements(checked[0], checked[1]))}")
    typer.echo(f"decided: {dict(Counter(r['decided_by'] for r in final))}")
    typer.echo(f"items none: {sum(r['item_id'] == NONE for r in final)}")
    typer.echo(f"validity vs v0.2.0: {validity(old, final, old_stances)}")
    typer.echo(f"status old {dict(status_table(old))} new {dict(status_table(new))}")
