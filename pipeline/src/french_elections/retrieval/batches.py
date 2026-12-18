"""Input folders for the model agents, and checks of their output (protocol, sections 3 and 4).

Each ``build_*`` function writes one folder for each batch. A folder holds only the input
of one agent: an ``INSTRUCTION.md``, data files and nothing else. The agent writes its
answer to ``output.jsonl`` in the same folder. Each ``check_*`` function reads these lines,
keeps the valid ones in a run file and returns the rejected ones as
``{"reason": ..., "line": ...}``. A model only reads and marks. A script chooses and checks.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from french_elections.retrieval import core
from french_elections.retrieval.find import TextOf
from french_elections.retrieval.mask import (
    Identity,
    mask_key,
    mask_text,
    mask_words,
    masked_leaks,
    masked_passage,
)

READING_WORDS: Final = 25_000  # words of one reading batch (channel 2)
SCREEN_PASSAGES: Final = 160
GUEST_BATCH: Final = 40
SPEAKER_BATCH: Final = 100
CAPTION_WORDS: Final = 300
CONTEXT_WORDS: Final = 100  # words before and after a passage of stream V
SAMPLE_SHARE: Final = 10  # 10 percent
DISAGREEMENT_MAX: Final = 5  # percent
DISAGREEMENT_MIN_CASES: Final = 5

SCREEN_CODES: Final = (
    "OK",
    "R1_not_candidate",
    "R2_off_clause",
    "R3_context",
    "R4_speaker_unclear",
    "R5_paraphrase",
    "R6_not_own_position",
    "R7_past_only",
)
SCREEN_FLAGS: Final = ("conditional",)
GUEST_DECISIONS: Final = ("guest", "not_guest", "unsure")
SPEAKER_CODES: Final = {"S1": ("OK",), "none": ("R1_not_candidate", "R4_speaker_unclear")}
PARTY_ROLES: Final = (
    "party_president",
    "party_leader_without_title",
    "founder",
    "official_2027_candidate",
)


# --- shared helpers --------------------------------------------------------------------


def _chunks(rows: Sequence[Any], size: int) -> list[Sequence[Any]]:
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _write_folder(folder: Path, instruction: str, files: Mapping[str, str]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "INSTRUCTION.md").write_text(instruction, encoding="utf-8")
    for name, content in files.items():
        (folder / name).write_text(content, encoding="utf-8")


def _jsonl(rows: Iterable[Mapping[str, Any]]) -> str:
    return "".join(core.canonical_json(r) + "\n" for r in rows)


def read_output(folder: Path) -> list[Any]:
    """Read ``output.jsonl`` of an agent. A line that is not JSON stays a string."""
    lines: list[Any] = []
    for line in (folder / "output.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                lines.append(json.loads(line))
            except ValueError:
                lines.append(line)
    return lines


def _is_object(line: Any, fields: Mapping[str, type]) -> bool:
    return isinstance(line, dict) and all(
        isinstance(line.get(name), kind) for name, kind in fields.items()
    )


def _norm_in(part: str, whole: str) -> bool:
    needle = core.normalise(part)
    return bool(needle) and needle in core.normalise(whole)


def law_lines(law: Mapping[str, Any]) -> dict[str, str]:
    """Return ``law_fr`` for each item of ``retrieval-v1-law.json``."""
    return {row["item_id"]: row["law_fr"] for row in law["items"]}


def _items_json(
    items: Sequence[Mapping[str, Any]], clauses_and_law: Mapping[str, str] | None = None
) -> str:
    """Write the items. With a table of law lines, add the clauses and the law in force."""
    rows = []
    for item in sorted(items, key=lambda i: i["id"]):
        row: dict[str, Any] = {"item_id": item["id"], "statement_fr": item["statement_fr"]}
        if clauses_and_law is not None:
            row["law_fr"] = clauses_and_law[item["id"]]
            row["clauses"] = [{"id": c["id"], "text_fr": c["text_fr"]} for c in item["clauses"]]
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"


def _domain_items(
    items: Sequence[Mapping[str, Any]], domains: Iterable[str] | None
) -> list[Mapping[str, Any]]:
    """Return the items of the domains. ``None`` gives all items."""
    keep = None if domains is None else set(domains)
    return [i for i in items if keep is None or i["domain"] in keep]


def _write_run_file(path: Path, rows: Iterable[Mapping[str, Any]], sort_key: Any) -> None:
    core.write_jsonl(path, sorted(rows, key=sort_key))


# --- channel 2 and recall: complete reading ----------------------------------------------

READER_INSTRUCTION: Final = """\
# Task: read the documents and list the extracts

This folder holds this file, the file `items.json` and one text file for each document.
Use no web, no other file and no other agent.

1. Read each text file completely. The name of the file is the key of the document.
2. Read `items.json`. It holds 40 statements.
3. List each extract that states a position on one of the 40 statements.
4. List also each proposal that cannot exist together with a statement.
5. Do not write a direction. Do not write a value.
6. Do not use what you know about a person or a party. Use only the text.

Write the file `output.jsonl` in this folder. Write one JSON object on each line:

    {"mask_key": "<name of the file without .txt>", "item_id": "<id>", "extract": "<text>"}

Rules for the extract:

- Copy the words exactly. Do not change, add or remove a word.
- Use at least 6 words.
- Write one line for each extract and each statement. One extract can have more lines.
- A document can have no extract.
"""


def build_reading_batches(
    out_dir: Path,
    docs: Iterable[Mapping[str, Any]],
    text_of: TextOf,
    identity: Identity,
    items: Sequence[Mapping[str, Any]],
    seed: str,
    prefix: str = "read",
    max_words: int = READING_WORDS,
    domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Write the folders of channel 2 (section 3.2) or of the recall test (section 3.4).

    The documents of all candidates are masked and mixed with ``core.seeded_order``.
    A batch has about 60,000 words. A document is never cut. A folder has no name, no URL
    and no date. ``domains`` limits ``items.json`` to the items of these domains.
    Return one row ``{"batch", "docs", "words"}`` for each batch.
    """
    shown = _domain_items(items, domains)
    by_id = {d["doc_id"]: d for d in docs}
    batches: list[list[tuple[str, str]]] = [[]]
    words_in_batch = 0
    for doc_id in core.seeded_order(seed, by_id):
        text = mask_text(text_of(doc_id), by_id[doc_id]["candidate_id"], identity)
        n_words = len(text.split())
        if batches[-1] and words_in_batch + n_words > max_words:
            batches.append([])
            words_in_batch = 0
        batches[-1].append((mask_key(seed, doc_id), text))
        words_in_batch += n_words
    manifest = []
    for number, batch in enumerate(b for b in batches if b):
        files = {f"{key}.txt": text for key, text in batch}
        files["items.json"] = _items_json(shown)
        name = f"{prefix}-{number + 1:03d}"
        _write_folder(out_dir / name, READER_INSTRUCTION, files)
        words = sum(len(text.split()) for _, text in batch)
        manifest.append({"batch": name, "docs": len(batch), "words": words})
    _assert_clean(out_dir, identity)
    return manifest


def _assert_clean(out_dir: Path, identity: Identity) -> None:
    """Raise an error if a folder holds an identity word or a link."""
    for path in sorted(out_dir.rglob("*")):
        if path.is_file():
            text = path.read_text(encoding="utf-8")
            leaks = masked_leaks(text, identity, table_only=True)
            if leaks or "http://" in text or "https://" in text or "www." in text:
                raise ValueError(f"{path} holds an identity word or a link: {leaks}")


def recall_documents(
    docs: Iterable[Mapping[str, Any]], seed: str, exclude: Iterable[str] = ()
) -> list[str]:
    """Choose the documents of the recall test by seeded order (section 3.4).

    Each candidate has 2 documents of stream O, 2 of stream V and 1 of stream P or W.
    A candidate with fewer documents in a stream gets fewer. A document in ``exclude``
    (the first test) is not chosen again.
    """
    skip = set(exclude)
    pools: dict[tuple[str, str], list[str]] = defaultdict(list)
    stream_group = {"O": "O", "V": "V", "P": "PW", "W": "PW"}
    for d in docs:
        if d["doc_id"] not in skip and d.get("taken") and d["stream"] in stream_group:
            pools[(d["candidate_id"], stream_group[d["stream"]])].append(d["doc_id"])
    chosen: list[str] = []
    for (_, group), ids in sorted(pools.items()):
        count = 1 if group == "PW" else 2
        chosen += core.seeded_order(seed + "|recall", ids)[:count]
    return sorted(chosen)


# --- guest check (section 4.2, P2) -------------------------------------------------------

GUEST_INSTRUCTION: Final = """\
# Task: guest check of videos

The file `tasks.jsonl` has one line for each video. A line has `doc_id`, `candidate_name`,
`title`, `description` and `captions` (the first 300 words).

Decide for each video if the person `candidate_name` speaks as a guest in it.

- Write `guest` if the title, the description or the captions show that this person is a guest.
- Write `not_guest` if they show that this person is not a guest. A video about the person,
  and a video of a host who talks about the person, are `not_guest`.
- Write `unsure` if the text does not show it.
- Use only the text of the line. Do not use other knowledge.

Write the file `output.jsonl` in this folder. Write one JSON object on each line:

    {"doc_id": "<id>", "decision": "guest|not_guest|unsure", "proof": "<exact words>",
     "banner_used": false}

`proof` is an exact copy of the words of the title, the description or the captions that
show the decision. `banner_used` is `false` in this step.
"""


def guest_tasks(
    docs: Iterable[Mapping[str, Any]],
    names: Mapping[str, str],
    descriptions: Mapping[str, str],
    text_of: TextOf,
) -> list[dict[str, Any]]:
    """Return one task for each video: names, title, description and 300 words of captions."""
    tasks = []
    for d in sorted(docs, key=lambda d: d["doc_id"]):
        if d["type"] == "video":
            captions = " ".join(text_of(d["doc_id"]).split()[:CAPTION_WORDS])
            tasks.append(
                {
                    "doc_id": d["doc_id"],
                    "candidate_name": names[d["candidate_id"]],
                    "title": d["title"],
                    "description": descriptions.get(d["doc_id"], ""),
                    "captions": captions,
                }
            )
    return tasks


def build_guest_batches(out_dir: Path, tasks: Sequence[Mapping[str, Any]]) -> list[str]:
    """Write the folders of the guest check. Return the folder names."""
    names = []
    for number, chunk in enumerate(_chunks(tasks, GUEST_BATCH)):
        name = f"guest-{number + 1:03d}"
        _write_folder(out_dir / name, GUEST_INSTRUCTION, {"tasks.jsonl": _jsonl(chunk)})
        names.append(name)
    return names


def check_guests(
    lines: Iterable[Any], tasks: Sequence[Mapping[str, Any]], checker: str, out_path: Path
) -> list[dict[str, Any]]:
    """Check the lines of the guest check and write ``guests.jsonl``.

    The proof must be an exact copy (after ``core.normalise``) of the title, the description
    or the captions, unless the banner was used. Each video has one line.
    """
    by_id = {t["doc_id"]: t for t in tasks}
    fields = {"doc_id": str, "decision": str, "proof": str, "banner_used": bool}
    kept: dict[str, dict[str, Any]] = {}
    rejects: list[dict[str, Any]] = []
    for line in lines:
        if not _is_object(line, fields):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        task = by_id.get(line["doc_id"])
        if task is None:
            reason = "unknown_doc"
        elif line["doc_id"] in kept:
            reason = "duplicate"
        elif line["decision"] not in GUEST_DECISIONS:
            reason = "bad_decision"
        elif not line["proof"].strip() or (
            not line["banner_used"]
            and not _norm_in(
                line["proof"], " ".join((task["title"], task["description"], task["captions"]))
            )
        ):
            reason = "bad_proof"
        else:
            kept[line["doc_id"]] = {**{k: line[k] for k in fields}, "checker": checker}
            continue
        rejects.append({"reason": reason, "line": line})
    rejects += [
        {"reason": "missing", "line": {"doc_id": d}} for d in sorted(by_id.keys() - kept.keys())
    ]
    _write_run_file(out_path, kept.values(), lambda r: r["doc_id"])
    return rejects


# --- speaker check (section 4.4.1, P4s) --------------------------------------------------

SPEAKER_INSTRUCTION: Final = """\
# Task: speaker check of passages

The file `tasks.jsonl` has one line for each passage. A line has `passage_id`,
`candidate_name`, `title` (of the document), `text` and, for a video, `before` and `after`.
`before` and `after` are the 100 words around the passage. They are context only: they help
you tell the host from the guest. Judge the speaker of `text`.

Decide if the person `candidate_name` is the speaker of the words of `text`.

- Write level `S1` and code `OK` if the person speaks: a direct quote, or an identified
  voice in a video.
- Write level `none` and code `R1_not_candidate` if another person speaks: a host, a
  journalist, a spokesperson, an ally or a guest. A question of a host is not the person.
- Write level `none` and code `R4_speaker_unclear` if the host can be the speaker, or if
  the text does not show who speaks. Captions do not mark the speaker.
- Use only the text of the line. Do not use other knowledge.

Write the file `output.jsonl` in this folder. Write one JSON object on each line:

    {"passage_id": "<id>", "level": "S1|none", "code": "<code>", "proof": "<exact words>"}

`proof` is an exact copy of the words of the title, `before`, `text` or `after` that show
the decision.
"""


def speaker_tasks(
    passages: Iterable[Mapping[str, Any]],
    docs_by_id: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str],
    text_of: TextOf,
    seed: str,
    items: Sequence[Mapping[str, Any]],
    domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Return one task for each passage of stream V or W or a live L2 page, in seeded order.

    The task has the names and the title. It has no item. A passage of stream V also has
    100 words before and 100 words after. ``domains`` keeps the passages that have an item
    of these domains.
    """
    keep = {i["id"] for i in _domain_items(items, domains)}
    chosen = {
        p["passage_id"]: p
        for p in passages
        if needs_speaker_check(docs_by_id[p["doc_id"]]) and keep & set(p["items"])
    }
    tasks = []
    for pid in core.seeded_order(seed, chosen):
        p = chosen[pid]
        doc = docs_by_id[p["doc_id"]]
        words = text_of(p["doc_id"]).split()
        start, end = p["start_word"], p["end_word"]
        before = after = ""
        if doc["stream"] == "V":
            before = " ".join(words[max(0, start - CONTEXT_WORDS) : start])
            after = " ".join(words[end : end + CONTEXT_WORDS])
        tasks.append(
            {
                "passage_id": pid,
                "candidate_name": names[p["candidate_id"]],
                "title": doc["title"],
                "before": before,
                "text": " ".join(words[start:end]),
                "after": after,
            }
        )
    return tasks


def build_speaker_batches(
    out_dir: Path, tasks: Sequence[Mapping[str, Any]], prefix: str = "speaker"
) -> list[str]:
    """Write the folders of the speaker check. Return the folder names.

    A second call for the missing or rejected lines uses another ``prefix``.
    """
    names = []
    for number, chunk in enumerate(_chunks(tasks, SPEAKER_BATCH)):
        name = f"{prefix}-{number + 1:03d}"
        _write_folder(out_dir / name, SPEAKER_INSTRUCTION, {"tasks.jsonl": _jsonl(chunk)})
        names.append(name)
    return names


def official_host(doc: Mapping[str, Any]) -> str:
    """Return the official host of a document of stream O or of a live L1 page, else "".

    A live L1 page comes from a search limited to the official hosts of the candidate, so
    it gets the rule of stream O (deviation 16). Its host is the host of its URL without
    ``www.``.
    """
    if doc["stream"] == "O":
        return str(doc["group"])
    if doc["stream"] == "L" and doc.get("group") == "L1":
        host = urlsplit(str(doc["url"])).hostname or ""
        return host.removeprefix("www.")
    return ""


def needs_speaker_check(doc: Mapping[str, Any]) -> bool:
    """Say if a role checks the speaker: streams V and W, and the live L2 pages (deviation 16)."""
    return doc["stream"] in ("V", "W") or (doc["stream"] == "L" and doc.get("group") == "L2")


def script_speaker_rows(
    passages: Iterable[Mapping[str, Any]],
    docs_by_id: Mapping[str, Mapping[str, Any]],
    frame: Mapping[str, Any],
    leaders: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Return the speaker lines of streams P and O and of live L1 pages, by a script (4.4.1).

    A floor speech (stream P) is S1. For stream O the group of the document is its host.
    ``frame["candidates"][i]["host_roles"]`` gives ``campaign`` or ``party`` for each host.
    A campaign host is S2. A party host is S3 only if the date of the document is in a
    period of ``leaders`` where the candidate has the role ``party_president``,
    ``party_leader_without_title``, ``founder`` or ``official_2027_candidate``. The end
    ``null`` means that the period is open. Else the level is ``none`` with
    ``R1_not_candidate``. A host without a role is ``none`` with ``R4_speaker_unclear``.
    ``leaders`` has the form of ``retrieval-v1-leaders.json``.
    """
    roles_of = {c["id"]: c.get("host_roles", {}) for c in frame["candidates"]}
    periods_of = {
        c["candidate_id"]: [r for r in c["roles"] if r["role"] in PARTY_ROLES]
        for c in leaders["candidates"]
    }
    rows = []
    for p in passages:
        doc = docs_by_id[p["doc_id"]]
        level, code, proof = "", "OK", ""
        if doc["stream"] == "P":
            level, proof = "S1", "stream P: floor speech"
        elif official_host(doc):
            host, day = official_host(doc), doc.get("date") or ""
            role = roles_of[p["candidate_id"]].get(host)
            if role == "campaign":
                level, proof = "S2", f"campaign host {host}"
            elif role == "party":
                led = bool(day) and any(
                    (r["start"] or "") <= day and (r["end"] is None or day <= r["end"])
                    for r in periods_of[p["candidate_id"]]
                )
                level = "S3" if led else "none"
                code = "OK" if led else "R1_not_candidate"
                proof = f"party host {host}, {'leader' if led else 'not leader'} on {day}"
            else:
                level, code, proof = "none", "R4_speaker_unclear", f"host {host} has no role"
        if level:
            rows.append(
                {
                    "passage_id": p["passage_id"],
                    "level": level,
                    "code": code,
                    "proof": proof,
                    "checker": "script",
                }
            )
    return sorted(rows, key=lambda r: r["passage_id"])


def check_speakers(
    lines: Iterable[Any],
    tasks: Sequence[Mapping[str, Any]],
    checker: str,
    script_rows: Iterable[Mapping[str, Any]],
    out_path: Path,
) -> list[dict[str, Any]]:
    """Check the lines of the speaker check and write ``speakers.jsonl``.

    The level is ``S1`` with ``OK``, or ``none`` with ``R1_not_candidate`` or
    ``R4_speaker_unclear``. The proof is an exact copy of the title, the passage or its context.
    The run file also holds the lines of the script.
    """
    by_id = {t["passage_id"]: t for t in tasks}
    fields = {"passage_id": str, "level": str, "code": str, "proof": str}
    kept: dict[str, dict[str, Any]] = {}
    rejects: list[dict[str, Any]] = []
    for line in lines:
        if not _is_object(line, fields):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        task = by_id.get(line["passage_id"])
        if task is None:
            reason = "unknown_passage"
        elif line["passage_id"] in kept:
            reason = "duplicate"
        elif line["code"] not in SPEAKER_CODES.get(line["level"], ()):
            reason = "bad_level_or_code"
        elif not _norm_in(
            line["proof"], " ".join((task["title"], task["before"], task["text"], task["after"]))
        ):
            reason = "bad_proof"
        else:
            kept[line["passage_id"]] = {**{k: line[k] for k in fields}, "checker": checker}
            continue
        rejects.append({"reason": reason, "line": line})
    rejects += [
        {"reason": "missing", "line": {"passage_id": p}} for p in sorted(by_id.keys() - kept.keys())
    ]
    _write_run_file(out_path, [*kept.values(), *script_rows], lambda r: r["passage_id"])
    return rejects


# --- screening (section 4.4, P4a and P4b) ------------------------------------------------

SCREEN_INSTRUCTION: Final = """\
# Task: screen passages

The file `items.json` has the 5 statements of one domain. Each statement has clauses with
a letter, and `law_fr`: the law in force. The file `passages.jsonl` has one line for each
passage: `mask_key`, `item_ids` and `text`. The names are hidden.
Use no web, no other file and no other agent.

For each passage and each id in `item_ids`, write one line. Judge only the text. Never use
what you know about a person or a party. Do not write a direction or a value.

Write the file `output.jsonl` in this folder. Write one JSON object on each line:

    {"mask_key": "<key>", "item_id": "<id>", "clauses": ["A"], "flags": [], "extract": "<text>",
     "code": "OK", "claim": null}

- `clauses`: the letters of the clauses that the passage addresses. Use `[]` if none.
- `flags`: `[]`, or `["conditional"]` for a position with "if ... then".
- `extract`: the shortest extract that shows the position. Copy the words exactly.
  Use `null` for a rejected passage if no extract helps. `code` `OK` needs an extract.
- `claim`: always `null`.
- `code`: one code of the table below.

| Case | Code |
|---|---|
| Direct quote: the quoted words alone, at least 6 words, show the position | `OK` |
| "Yes" or "no" to a question, and the question and the answer are in the passage | `OK` |
| A concrete proposal that cannot exist together with the clause | `OK` |
| Support for the law in force (`law_fr`), when the clause would change it (opposition) | `OK` |
| Conditional ("if X, then I will do Y") | `OK` and the flag `conditional` |
| Paraphrase by a journalist | `R5_paraphrase` |
| Question or summary by the host, or words of another person | `R1_not_candidate` |
| Irony, joke, report of the opinion of another person | `R6_not_own_position` |
| Past action without a present position | `R7_past_only` |
| Criticism of a government without a position on the clause | `R2_off_clause` |
| Context too short to understand the direction | `R3_context` |
| The speaker is unclear | `R4_speaker_unclear` |

## Difficult cases (correction after the second screening, protocol 4.4, point 6)

1. Some passages are texts of the candidate in their own name: a programme line, a heading,
   a list item, a slogan, or a text in the first person ("je", "nous"). If no journalist,
   host or other person reports the words, they are the words of the candidate. They need
   no quotation marks.
2. Such a text can be short. "Baisse de la majorité pénale à 16 ans" is `OK` for a clause
   on the age of criminal majority. A plan, a number or a target on the subject of a
   clause also shows a direction: "Un plan de 150 Mds€ d'économies" is `OK` for a clause
   on lower public spending.
3. Use `R3_context` only if you cannot tell if the text is for or against the clause.
   A short text with a clear direction is not `R3_context`.
4. A position against a clause is a position. A concrete proposal that cannot exist
   together with the clause is `OK`. Use `R2_off_clause` only if the text is neither for
   nor against a clause of the item.
5. Use `R5_paraphrase` only if another person reports the position in their own words,
   for example "il veut", "elle propose", "[AUTRE PERSONNE] propose". A text of the
   candidate in their own name is not a paraphrase.
"""


def build_screening_batches(
    out_dir: Path,
    pairs: Iterable[tuple[str, str]],
    passages: Iterable[Mapping[str, Any]],
    text_of: TextOf,
    identity: Identity,
    items: Sequence[Mapping[str, Any]],
    law: Mapping[str, str],
    seed: str,
    prefix: str = "screen",
    per_batch: int = SCREEN_PASSAGES,
    domains: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Write the folders of the screening (first or second) from pairs (passage id, item id).

    A batch holds about 160 masked passages of one domain. The candidates are mixed in
    seeded order. A folder holds the 5 items of the domain with their clauses and the law in
    force (``law`` has ``law_fr`` for each item id: see :func:`law_lines`), the masked
    passages with a ``mask_key``, and the instruction with the codes. ``domains`` keeps the
    pairs of these domains. Return the tasks:
    ``batch``, ``mask_key``, ``passage_id``, ``candidate_id``, ``item_ids`` and ``text``.
    """
    passage_by_id = {p["passage_id"]: p for p in passages}
    item_by_id = {i["id"]: i for i in _domain_items(items, domains)}
    wanted: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for pid, item_id in sorted(set(pairs)):
        if item_id not in item_by_id:
            continue
        wanted[item_by_id[item_id]["domain"]][pid].append(item_id)
    tasks: list[dict[str, Any]] = []
    cache: dict[str, tuple[list[str], list[int]]] = {}
    for domain in sorted(wanted):
        rows = []
        for pid in sorted(wanted[domain], key=lambda x: passage_by_id[x]["doc_id"]):
            p = passage_by_id[pid]
            if p["doc_id"] not in cache:
                cache.clear()
                text = text_of(p["doc_id"])
                cache[p["doc_id"]] = mask_words(text, p["candidate_id"], identity)
            words, origin = cache[p["doc_id"]]
            rows.append(
                {
                    "mask_key": mask_key(seed, pid),
                    "passage_id": pid,
                    "candidate_id": p["candidate_id"],
                    "item_ids": sorted(wanted[domain][pid]),
                    "text": masked_passage(words, origin, p["start_word"], p["end_word"]),
                }
            )
        row_of = {r["passage_id"]: r for r in rows}
        ordered = [row_of[pid] for pid in core.seeded_order(seed, row_of)]
        domain_items = [i for i in item_by_id.values() if i["domain"] == domain]
        for number, chunk in enumerate(_chunks(ordered, per_batch)):
            name = f"{prefix}-{domain}-{number + 1:03d}"
            files = {
                "items.json": _items_json(domain_items, law),
                "passages.jsonl": _jsonl(
                    {"mask_key": r["mask_key"], "item_ids": r["item_ids"], "text": r["text"]}
                    for r in chunk
                ),
            }
            _write_folder(out_dir / name, SCREEN_INSTRUCTION, files)
            tasks += [{"batch": name, **r} for r in chunk]
    _assert_clean(out_dir, identity)
    return tasks


def check_screening(
    lines: Iterable[Any],
    tasks: Sequence[Mapping[str, Any]],
    items: Sequence[Mapping[str, Any]],
    screener: str,
    out_path: Path,
) -> list[dict[str, Any]]:
    """Check the lines of a screener and write a wave file or ``screening_2.jsonl``.

    A line must be for a passage and an item of the tasks, once. The code and the flags
    must be valid, each clause must exist in the item, and ``claim`` must be ``null``.
    The extract must be an exact copy of the masked passage after ``core.normalise``.
    ``OK`` needs an extract and one clause or more.
    """
    expected = {(t["mask_key"], i): t for t in tasks for i in t["item_ids"]}
    clauses_of = {i["id"]: {c["id"] for c in i["clauses"]} for i in items}
    fields = {"mask_key": str, "item_id": str, "clauses": list, "flags": list, "code": str}
    kept: dict[tuple[str, str], dict[str, Any]] = {}
    rejects: list[dict[str, Any]] = []
    for line in lines:
        if not _is_object(line, fields) or "extract" not in line or line.get("claim") is not None:
            rejects.append({"reason": "bad_line", "line": line})
            continue
        key = (line["mask_key"], line["item_id"])
        extract = line["extract"]
        if key not in expected:
            reason = "unknown_passage_or_item"
        elif key in kept:
            reason = "duplicate"
        elif line["code"] not in SCREEN_CODES:
            reason = "bad_code"
        elif not set(line["flags"]) <= set(SCREEN_FLAGS):
            reason = "bad_flag"
        elif not all(c in clauses_of[line["item_id"]] for c in line["clauses"]):
            reason = "bad_clause"
        elif extract is not None and not (
            isinstance(extract, str) and _norm_in(extract, expected[key]["text"])
        ):
            reason = "extract_not_exact"
        elif line["code"] == "OK" and (extract is None or not line["clauses"]):
            reason = "ok_needs_extract_and_clause"
        else:
            kept[key] = {
                "mask_key": key[0],
                "item_id": key[1],
                "clauses": sorted(set(line["clauses"])),
                "flags": sorted(set(line["flags"])),
                "extract": extract,
                "code": line["code"],
                "claim": None,
                "screener": screener,
            }
            continue
        rejects.append({"reason": reason, "line": line})
    for mask, item_id in sorted(expected.keys() - kept.keys()):
        rejects.append({"reason": "missing", "line": {"mask_key": mask, "item_id": item_id}})
    _write_run_file(out_path, kept.values(), lambda r: (r["mask_key"], r["item_id"]))
    return rejects


def wave_file(wave: int) -> str:
    """Return the file name of one screening wave: ``screening_w1.jsonl`` to ``_w3.jsonl``."""
    if wave not in (1, 2, 3):
        raise ValueError("a wave is 1, 2 or 3")
    return f"screening_w{wave}.jsonl"


def wave_files(run_dir: Path, up_to: int = 3) -> list[str]:
    """Return the names of the wave files up to a wave. The waves must have no gap."""
    names = [wave_file(w) for w in range(1, up_to + 1)]
    found = [n for n in names if (run_dir / n).exists()]
    if not found or found != names[: len(found)]:
        raise ValueError(f"the wave files have a gap or none exists: {found}")
    return found


def merge_screening(run_dir: Path) -> list[dict[str, Any]]:
    """Join the locked wave files into ``screening.jsonl`` (not locked yet) and return its rows.

    Each wave file must be locked. A pair (passage, item) must be in one wave only.
    The rows are sorted by ``mask_key`` and ``item_id``. The function refuses to write over
    an existing ``screening.jsonl``: the merge is done once, after the last wave.
    """
    if (run_dir / "screening.jsonl").exists():
        raise FileExistsError("screening.jsonl exists: the merge is done once")
    merged: dict[tuple[str, str], dict[str, Any]] = {}
    for name in wave_files(run_dir):
        core.check_lock(run_dir, name)
        for row in core.read_jsonl(run_dir / name):
            key = (row["mask_key"], row["item_id"])
            if key in merged:
                raise ValueError(f"{key} is in more than one wave")
            merged[key] = row
    rows = [merged[k] for k in sorted(merged)]
    core.write_jsonl(run_dir / "screening.jsonl", rows)
    return rows


def keep_cells(
    pairs: Iterable[tuple[str, str]],
    passages: Iterable[Mapping[str, Any]],
    queries: Iterable[Mapping[str, Any]],
) -> list[tuple[str, str]]:
    """Keep the pairs (passage id, item id) whose cell has a live query (deviation 13).

    The live branch screens only the weak cells of section 3.3. A live document never adds a
    statement to a cell that did not get the live queries.
    """
    keep = {core.cell_id(q["candidate_id"], q["item_id"]) for q in queries}
    owner = {p["passage_id"]: p["candidate_id"] for p in passages}
    return [(pid, item) for pid, item in pairs if core.cell_id(owner[pid], item) in keep]


def full_second_pairs(
    first_rows: Iterable[Mapping[str, Any]],
    second_rows: Iterable[Mapping[str, Any]],
    passages: Iterable[Mapping[str, Any]],
    stream_of: Mapping[str, str],
    streams: Iterable[str],
    seed: str,
) -> list[tuple[str, str]]:
    """Return the pairs of the merged screening in ``streams`` that have no second line yet.

    Deviation 12: after two failed second screenings, every pair of the failing stream gets
    a second line. ``stream_of`` maps a doc id to its stream. The pairs are sorted.
    """
    keep = set(streams)
    pid_of = {mask_key(seed, p["passage_id"]): p for p in passages}
    done = {(r["mask_key"], r["item_id"]) for r in second_rows}
    return sorted(
        (pid_of[r["mask_key"]]["passage_id"], r["item_id"])
        for r in first_rows
        if (r["mask_key"], r["item_id"]) not in done
        and stream_of[pid_of[r["mask_key"]]["doc_id"]] in keep
    )


def tiebreak_pairs(
    first_rows: Iterable[Mapping[str, Any]],
    second_rows: Iterable[Mapping[str, Any]],
    passages: Iterable[Mapping[str, Any]],
    seed: str,
) -> list[tuple[str, str]]:
    """Return the pairs where the first and the second line disagree (``OK`` against not)."""
    pid_of = {mask_key(seed, p["passage_id"]): p["passage_id"] for p in passages}
    first = {(r["mask_key"], r["item_id"]): r["code"] == "OK" for r in first_rows}
    return sorted(
        (pid_of[r["mask_key"]], r["item_id"])
        for r in second_rows
        if (r["mask_key"], r["item_id"]) in first
        and first[(r["mask_key"], r["item_id"])] != (r["code"] == "OK")
    )


def resolve_screening(
    first_rows: Iterable[Mapping[str, Any]],
    second_rows: Iterable[Mapping[str, Any]],
    third_rows: Iterable[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Decide each pair by the majority of three screeners (deviation 12).

    A pair without a second line, or where the first and second line agree on ``OK``
    against not, keeps the first line. Where they disagree, the third line decides: the
    line (first or second) that agrees with the third is kept. Without a third line the
    first line stays, and the report counts the pair. Return the rows, sorted, and a report.
    """
    second = {(r["mask_key"], r["item_id"]): dict(r) for r in second_rows}
    third = {(r["mask_key"], r["item_id"]): r for r in third_rows}
    rows: list[dict[str, Any]] = []
    report = {"pairs": 0, "with_second": 0, "disagree": 0, "second_kept": 0, "no_third": 0}
    for r in first_rows:
        key = (r["mask_key"], r["item_id"])
        row = dict(r)
        report["pairs"] += 1
        other = second.get(key)
        if other is not None:
            report["with_second"] += 1
            if (r["code"] == "OK") != (other["code"] == "OK"):
                report["disagree"] += 1
                if key not in third:
                    report["no_third"] += 1
                elif (third[key]["code"] == "OK") == (other["code"] == "OK"):
                    row = other
                    report["second_kept"] += 1
        rows.append(row)
    rows.sort(key=lambda x: (x["mask_key"], x["item_id"]))
    n = report["with_second"]
    report["rate"] = round(report["disagree"] / n, 4) if n else None
    return rows, report


def _ceil_share(count: int) -> int:
    return -(-count * SAMPLE_SHARE // 100)


def second_screening_pairs(
    first_rows: Iterable[Mapping[str, Any]], passages: Iterable[Mapping[str, Any]], seed: str
) -> list[tuple[str, str]]:
    """Choose the pairs (passage id, item id) of the second screening (section 4.4, point 5).

    Take by seeded order 10% of the accepted lines and 10% of the rejected lines (rounded
    up). Take also all rejected lines of the cells without an accepted line.
    """
    passage_by_key = {mask_key(seed, p["passage_id"]): p for p in passages}
    rows = {(r["mask_key"], r["item_id"]): r["code"] == "OK" for r in first_rows}
    cell_ok: dict[tuple[str, str], bool] = defaultdict(bool)
    for (key, item_id), ok in rows.items():
        cell = (passage_by_key[key]["candidate_id"], item_id)
        cell_ok[cell] = cell_ok[cell] or ok

    def sample(keys: list[tuple[str, str]]) -> list[tuple[str, str]]:
        labels = {f"screen2:{k[0]}|{k[1]}": k for k in keys}
        return [labels[x] for x in core.seeded_order(seed, labels)[: _ceil_share(len(keys))]]

    accepted = [k for k, ok in rows.items() if ok]
    rejected = [k for k, ok in rows.items() if not ok]
    chosen = set(sample(accepted)) | set(sample(rejected))
    chosen |= {k for k in rejected if not cell_ok[(passage_by_key[k[0]]["candidate_id"], k[1])]}
    return sorted((passage_by_key[k[0]]["passage_id"], k[1]) for k in chosen)


def disagreement(
    first_rows: Iterable[Mapping[str, Any]],
    second_rows: Iterable[Mapping[str, Any]],
    passages: Iterable[Mapping[str, Any]],
    items: Sequence[Mapping[str, Any]],
    seed: str,
) -> dict[str, Any]:
    """Compute the disagreement of the two screenings (section 4.4, point 6).

    Two lines disagree if one is ``OK`` and the other is not. Return the numbers in total,
    by domain and by candidate, and ``flagged``: the groups above 5% with 5 cases or more.
    """
    candidate_of = {mask_key(seed, p["passage_id"]): p["candidate_id"] for p in passages}
    domain_of = {i["id"]: i["domain"] for i in items}
    first = {(r["mask_key"], r["item_id"]): r["code"] == "OK" for r in first_rows}
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # cases, differences
    for r in second_rows:
        key = (r["mask_key"], r["item_id"])
        if key in first:
            differ = first[key] != (r["code"] == "OK")
            labels = ("total", f"domain:{domain_of[key[1]]}", f"candidate:{candidate_of[key[0]]}")
            for label in labels:
                counts[label][0] += 1
                counts[label][1] += differ
    groups = {
        label: {"cases": n, "differences": d, "rate": round(d / n, 4)}
        for label, (n, d) in sorted(counts.items())
    }
    flagged = [
        label
        for label, (n, d) in sorted(counts.items())
        if n >= DISAGREEMENT_MIN_CASES and 100 * d > DISAGREEMENT_MAX * n
    ]
    return {"groups": groups, "flagged": flagged}


# --- live queries (section 3.3) ----------------------------------------------------------

LIVE_TOOLS: Final = {"L1": "web_search", "L2": "web_search", "L3": "yt_search"}


def live_queries(
    weak: Iterable[tuple[str, str]],
    frame: Mapping[str, Any],
    items: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Return the exact queries L1, L2 and L3 for each weak cell, sorted.

    ``{name}`` is the full name of the candidate in the frame. ``{q}`` is the
    ``live_query_fr`` of the item. L1 is limited to the official hosts of the candidate,
    L2 to the hosts of ``live_query_hosts``, and L3 to the YouTube channels of the frame.
    """
    candidates = {c["id"]: c for c in frame["candidates"]}
    query_of = {i["id"]: i["live_query_fr"] for i in items}
    rows = []
    for candidate_id, item_id in sorted(weak):
        name, q = candidates[candidate_id]["name"], query_of[item_id]
        texts = {"L1": f"{name} {q}", "L2": f'"{name}" {q}', "L3": f"{name} {q}"}
        hosts = {
            "L1": sorted(candidates[candidate_id]["official_hosts"]),
            "L2": sorted(frame["live_query_hosts"]["L2"]),
            "L3": None,
        }
        for number in ("L1", "L2", "L3"):
            rows.append(
                {
                    "candidate_id": candidate_id,
                    "item_id": item_id,
                    "nr": number,
                    "tool": LIVE_TOOLS[number],
                    "hosts": hosts[number],
                    "query": texts[number],
                }
            )
    return rows


def check_live_queries(
    lines: Iterable[Any], expected: Sequence[Mapping[str, Any]], out_path: Path
) -> list[dict[str, Any]]:
    """Check that the ``queries.jsonl`` lines of the live searcher have exactly the queries.

    Each line needs the fields of ``queries.jsonl``. Its ``candidate_id``, ``tool`` and
    ``query`` must be one of the expected queries, once. Write the valid lines.
    """
    fields = {"candidate_id": str, "tool": str, "query": str}
    open_slots: dict[tuple[str, str, str], int] = defaultdict(int)
    for e in expected:
        open_slots[(e["candidate_id"], e["tool"], e["query"])] += 1
    kept: list[dict[str, Any]] = []
    rejects: list[dict[str, Any]] = []
    for line in lines:
        required = ("stream", "outlet", "n_results", "http_code")
        if not _is_object(line, fields) or any(f not in line for f in required):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        key = (line["candidate_id"], line["tool"], line["query"])
        if open_slots.get(key, 0) < 1:
            rejects.append({"reason": "unexpected_query", "line": line})
        else:
            open_slots[key] -= 1
            kept.append(line)
    for (candidate_id, tool, query), n in sorted(open_slots.items()):
        for _ in range(n):
            line = {"candidate_id": candidate_id, "tool": tool, "query": query}
            rejects.append({"reason": "missing", "line": line})
    _write_run_file(out_path, kept, core.canonical_json)
    return rejects


def candidate_names(frame: Mapping[str, Any]) -> dict[str, str]:
    """Return the full name of each candidate of the frame."""
    return {c["id"]: c["name"] for c in frame["candidates"]}
