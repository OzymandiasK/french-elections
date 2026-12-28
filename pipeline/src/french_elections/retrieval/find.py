"""Find passages in the frozen documents (protocol, section 3.2) and order them (section 4.4).

Channel 1 applies the find pattern of each item. Channel 2 checks the extracts that a reader
model lists. The union joins both channels. All functions are deterministic. No function has
network access or calls a model.

A word number always counts the words of ``text.split()`` of the original text of a document.
A passage has ``start_word`` and ``end_word`` (end excluded).
"""

from __future__ import annotations

import hashlib
import re
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any, Final

from french_elections.retrieval import core
from french_elections.retrieval.mask import Identity, mask_key, mask_words

PASSAGE_WORDS: Final = 250
WORDS_BEFORE: Final = 125
MIN_EXTRACT_WORDS: Final = 6
GRAM_WORDS: Final = 5
SCREEN_STEP: Final = 24
SCREEN_MAX: Final = 72
# The best level comes first when the copies of a passage compete (section 3.2).
LEVEL_RANK: Final = {"S1": 0, "S2": 1, "S3": 2}
# Channel 1 passages of a cell come in turn from these streams.
CELL_ROTATION: Final = ("O", "V", "P", "W", "L")

TextOf = Callable[[str], str]
Span = tuple[int, int, set[str], set[str]]


# --- ids and files ------------------------------------------------------------------------


def doc_id(url: str) -> str:
    """Return ``d-`` and the first 16 hex characters of ``sha256(url)``."""
    return "d-" + core.sha256_text(url)[:16]


def passage_id(doc: str, start_word: int, end_word: int) -> str:
    """Return the id of a passage."""
    return "p-" + core.sha256_text(f"{doc}:{start_word}:{end_word}")[:16]


def text_reader(text_dir: Path) -> TextOf:
    """Return a function that reads ``<text_dir>/<doc_id>.txt``."""

    def read(doc: str) -> str:
        return (text_dir / f"{doc}.txt").read_text(encoding="utf-8")

    return read


def load_items() -> list[dict[str, Any]]:
    """Read the 40 items of the codebook."""
    return core.load_json(core.CODEBOOK_PATH)["items"]


# --- words ---------------------------------------------------------------------------------


def _norm_words(words: Sequence[str]) -> list[str]:
    return [core.normalise(w) for w in words]


def _join(norm: Sequence[str]) -> tuple[str, list[int], list[int]]:
    """Join the normalised words that are not empty.

    Return the text, the start offset of each kept word and the number of each kept word.
    """
    kept = [(i, n) for i, n in enumerate(norm) if n]
    starts: list[int] = []
    position = 0
    for _, n in kept:
        starts.append(position)
        position += len(n) + 1
    return " ".join(n for _, n in kept), starts, [i for i, _ in kept]


def _word_at(starts: list[int], numbers: list[int], offset: int) -> int:
    return numbers[bisect_right(starts, offset) - 1]


def _cut(first: int, last: int, n_words: int) -> tuple[int, int]:
    """Cut 250 words: 125 before the first word, clipped at the ends.

    The cut always holds the last word of the match.
    """
    start = max(0, first - WORDS_BEFORE)
    return start, min(n_words, max(start + PASSAGE_WORDS, last + 1))


def _merge(spans: Iterable[Span]) -> list[Span]:
    """Merge the spans that overlap. A span that only touches another one stays alone."""
    merged: list[Span] = []
    for start, end, items, channels in sorted(spans, key=lambda s: (s[0], s[1])):
        if merged and start < merged[-1][1]:
            m = merged[-1]
            merged[-1] = (m[0], max(m[1], end), m[2] | items, m[3] | channels)
        else:
            merged.append((start, end, set(items), set(channels)))
    return merged


def _passage(doc: str, candidate_id: str, norm: Sequence[str], span: Span) -> dict[str, Any]:
    start, end, items, channels = span
    text = " ".join(n for n in norm[start:end] if n)
    return {
        "passage_id": passage_id(doc, start, end),
        "doc_id": doc,
        "candidate_id": candidate_id,
        "start_word": start,
        "end_word": end,
        "text_sha256": core.sha256_text(text),
        "channels": sorted(channels),
        "items": sorted(items),
        "duplicate_of": None,
        "other_urls": [],
    }


def _sorted(passages: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(passages, key=lambda p: (p["candidate_id"], p["doc_id"], p["start_word"]))


# --- channel 1 -----------------------------------------------------------------------------


def find_pattern_passages(
    docs: Iterable[Mapping[str, Any]], text_of: TextOf, items: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Apply the find pattern of each item to each document (channel 1).

    Each document is normalised with ``core.normalise``, word by word. A match gives a
    passage of 250 words. Passages of one document that overlap become one passage.
    """
    patterns = [(item["id"], re.compile(item["find_regex"])) for item in items]
    passages: list[dict[str, Any]] = []
    for doc in sorted(docs, key=lambda d: d["doc_id"]):
        words = text_of(doc["doc_id"]).split()
        norm = _norm_words(words)
        joined, starts, numbers = _join(norm)
        spans: list[Span] = []
        for item_id, pattern in patterns:
            for m in pattern.finditer(joined):
                if m.end() > m.start():
                    first = _word_at(starts, numbers, m.start())
                    last = _word_at(starts, numbers, m.end() - 1)
                    start, end = _cut(first, last, len(words))
                    spans.append((start, end, {item_id}, {"pattern"}))
        passages += [_passage(doc["doc_id"], doc["candidate_id"], norm, s) for s in _merge(spans)]
    return _sorted(passages)


# --- channel 2 -----------------------------------------------------------------------------


def _reject(rejects: list[dict[str, Any]], reason: str, line: Any) -> None:
    rejects.append({"reason": reason, "line": line})


def write_rejects(path: Path, rejects: Iterable[dict[str, Any]]) -> None:
    """Write the rejected lines, sorted, as JSON lines."""
    rows = sorted(rejects, key=lambda r: (r["reason"], core.canonical_json(r["line"])))
    core.write_jsonl(path, rows)


def check_reading(
    lines: Iterable[Any],
    docs: Iterable[Mapping[str, Any]],
    text_of: TextOf,
    identity: Identity,
    seed: str,
    item_ids: Iterable[str],
    rejected_path: Path,
) -> list[dict[str, Any]]:
    """Check the lines of a reader (channel 2) and write the rejected lines.

    A line has ``mask_key``, ``item_id`` and ``extract``. The reader saw the masked text.
    So a line is kept only if ``core.normalise(extract)`` is a part of the normalised
    masked text and has at least 6 words. The first place of the extract gives its words.
    Return the kept extracts with their words in the original text, sorted, without
    duplicates. The fields are ``doc_id``, ``candidate_id``, ``item_id``, ``start_word``,
    ``end_word`` and ``doc_words``.
    """
    by_key = {mask_key(seed, d["doc_id"]): d for d in docs}
    valid_items = set(item_ids)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    rejects: list[dict[str, Any]] = []
    for line in lines:
        fields = ("mask_key", "item_id", "extract")
        if not isinstance(line, dict) or not all(isinstance(line.get(f), str) for f in fields):
            _reject(rejects, "bad_line", line)
        elif line["mask_key"] not in by_key:
            _reject(rejects, "unknown_mask_key", line)
        elif line["item_id"] not in valid_items:
            _reject(rejects, "unknown_item", line)
        else:
            grouped[line["mask_key"]].append(line)
    found: dict[tuple[str, str, int, int], dict[str, Any]] = {}
    for key in sorted(grouped):
        doc = by_key[key]
        text = text_of(doc["doc_id"])
        n_words = len(text.split())
        masked, origin = mask_words(text, doc["candidate_id"], identity)
        joined, starts, numbers = _join(_norm_words(masked))
        for line in grouped[key]:
            needle = core.normalise(line["extract"])
            place = joined.find(needle) if needle else -1
            if len(needle.split()) < MIN_EXTRACT_WORDS:
                _reject(rejects, "too_short", line)
            elif place < 0:
                _reject(rejects, "not_exact_copy", line)
            else:
                first = _word_at(starts, numbers, place)
                last = _word_at(starts, numbers, place + len(needle) - 1)
                start = origin[first]
                stop = origin[last + 1] if last + 1 < len(origin) else n_words
                stop = max(stop, origin[last] + 1)
                row = {
                    "doc_id": doc["doc_id"],
                    "candidate_id": doc["candidate_id"],
                    "item_id": line["item_id"],
                    "start_word": start,
                    "end_word": stop,
                    "doc_words": n_words,
                }
                found[(doc["doc_id"], line["item_id"], start, stop)] = row
    write_rejects(rejected_path, rejects)
    return [found[k] for k in sorted(found)]


def reading_passages(
    extracts: Iterable[Mapping[str, Any]], text_of: TextOf
) -> list[dict[str, Any]]:
    """Cut a passage of 250 words around each extract. Passages that overlap become one."""
    grouped: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for e in extracts:
        grouped[(e["doc_id"], e["candidate_id"])].append(e)
    passages: list[dict[str, Any]] = []
    for doc, candidate_id in sorted(grouped):
        rows = grouped[(doc, candidate_id)]
        spans: list[Span] = []
        for e in rows:
            start, end = _cut(e["start_word"], e["end_word"] - 1, e["doc_words"])
            spans.append((start, end, {e["item_id"]}, {"reading"}))
        norm = _norm_words(text_of(doc).split())
        passages += [_passage(doc, candidate_id, norm, s) for s in _merge(spans)]
    return _sorted(passages)


# --- union ---------------------------------------------------------------------------------


def _grams(text: str) -> list[int]:
    """Return the sorted 5-grams of words as 64-bit hashes, without duplicates."""
    words = text.split()
    if len(words) < GRAM_WORDS:
        grams = [" ".join(words)]
    else:
        grams = [" ".join(words[i : i + GRAM_WORDS]) for i in range(len(words) - GRAM_WORDS + 1)]
    digests = (hashlib.blake2b(g.encode(), digest_size=8).digest() for g in grams)
    return sorted({int.from_bytes(d, "big") for d in digests})


def _near_duplicates(texts: Sequence[str]) -> list[int]:
    """Return the group number of each text.

    Two texts are in one group if the Jaccard index of their 5-gram sets is 0.90 or more.
    Only texts that share a 5-gram are compared, through an index of the 5-grams.
    """
    parent = list(range(len(texts)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    index: dict[int, list[int]] = defaultdict(list)
    sizes: list[int] = []
    for i, text in enumerate(texts):
        grams = _grams(text)
        sizes.append(len(grams))
        shared: Counter[int] = Counter()
        for gram in grams:
            shared.update(index[gram])
            index[gram].append(i)
        for j, common in shared.items():
            if common * 10 >= 9 * (sizes[i] + sizes[j] - common):
                low, high = sorted((root(i), root(j)))
                parent[high] = low
    return [root(i) for i in range(len(texts))]


def _newest_first(date_text: str | None) -> int:
    return -int(date_text.replace("-", "")) if date_text else 0


def union(passages: Iterable[Mapping[str, Any]], text_of: TextOf) -> list[dict[str, Any]]:
    """Join the passages of both channels (section 3.2).

    Passages of one document that overlap become one passage. It keeps the items and the
    channels of all. This step does not compare documents. It does not choose a copy,
    because the speaker check comes first: see :func:`remove_duplicates`.
    """
    by_doc: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for p in passages:
        by_doc[(p["doc_id"], p["candidate_id"])].append(p)
    merged: list[dict[str, Any]] = []
    for doc, candidate_id in sorted(by_doc):
        norm = _norm_words(text_of(doc).split())
        spans = [
            (p["start_word"], p["end_word"], set(p["items"]), set(p["channels"]))
            for p in by_doc[(doc, candidate_id)]
        ]
        merged += [_passage(doc, candidate_id, norm, span) for span in _merge(spans)]
    return _sorted(merged)


def remove_duplicates(
    passages: Iterable[Mapping[str, Any]],
    docs: Iterable[Mapping[str, Any]],
    text_of: TextOf,
    levels: Mapping[str, str],
) -> list[dict[str, Any]]:
    """Mark the copies among the passages of different documents (section 3.2, union).

    Run this after ``speakers.jsonl`` exists. ``levels`` gives ``S1``, ``S2``, ``S3`` or
    ``none`` for each passage id. A passage with the level ``none`` is not compared: it is
    not a statement. Two passages of one candidate are copies if the normalised text is the
    same, or if the Jaccard index of their 5-gram sets is 0.90 or more. Of the copies, keep
    the best level (S1, then S2, then S3), then the newest date, then the smallest
    ``passage_id``. The kept passage gets the items, the channels and the other URLs of
    the copies. Each other copy gets ``duplicate_of``.
    """
    docs_by_id = {d["doc_id"]: d for d in docs}
    rows = [
        {**p, "items": list(p["items"]), "channels": list(p["channels"]), "duplicate_of": None}
        for p in passages
    ]
    for row in rows:
        row["other_urls"] = []
    norm_of: dict[str, list[str]] = {}
    by_candidate: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in _sorted(rows):
        if levels[row["passage_id"]] in LEVEL_RANK:
            by_candidate[row["candidate_id"]].append(row)
    for candidate_rows in by_candidate.values():
        texts = []
        for row in candidate_rows:
            if row["doc_id"] not in norm_of:
                norm_of.clear()
                norm_of[row["doc_id"]] = _norm_words(text_of(row["doc_id"]).split())
            norm = norm_of[row["doc_id"]][row["start_word"] : row["end_word"]]
            texts.append(" ".join(n for n in norm if n))
        groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for row, group in zip(candidate_rows, _near_duplicates(texts), strict=True):
            groups[group].append(row)
        for copies in groups.values():
            best, *others = sorted(copies, key=lambda p: _rank(p, docs_by_id, levels))
            urls = {docs_by_id[o["doc_id"]]["url"] for o in others}
            urls.discard(docs_by_id[best["doc_id"]]["url"])
            best["other_urls"] = sorted(urls)
            for other in others:
                other["duplicate_of"] = best["passage_id"]
                best["items"] = sorted(set(best["items"]) | set(other["items"]))
                best["channels"] = sorted(set(best["channels"]) | set(other["channels"]))
    return _sorted(rows)


def _rank(
    p: Mapping[str, Any], docs_by_id: Mapping[str, Mapping[str, Any]], levels: Mapping[str, str]
) -> tuple[int, int, str]:
    date_text = docs_by_id[p["doc_id"]].get("date")
    return LEVEL_RANK[levels[p["passage_id"]]], _newest_first(date_text), p["passage_id"]


# --- order of a cell -----------------------------------------------------------------------


def cell_order(
    passages: Iterable[Mapping[str, Any]],
    docs_by_id: Mapping[str, Mapping[str, Any]],
    candidate_id: str,
    item_id: str,
) -> list[str]:
    """Return the passage ids of a cell in the order of screening (section 3.2).

    First the passages of channel 2, newest first. Then the other passages in turn from
    the streams O, V, P, W (and L), newest first in each stream. Copies are not in the cell.
    """
    cell = [
        p
        for p in passages
        if p["candidate_id"] == candidate_id and item_id in p["items"] and not p["duplicate_of"]
    ]

    def newest(p: Mapping[str, Any]) -> tuple[int, str]:
        return _newest_first(docs_by_id[p["doc_id"]].get("date")), p["passage_id"]

    order = [p["passage_id"] for p in sorted(cell, key=newest) if "reading" in p["channels"]]
    queues: dict[str, list[str]] = {s: [] for s in CELL_ROTATION}
    for p in sorted(cell, key=newest):
        if "reading" not in p["channels"]:
            queues[docs_by_id[p["doc_id"]]["stream"]].append(p["passage_id"])
    for turn in range(max(len(q) for q in queues.values())):
        order += [queues[s][turn] for s in CELL_ROTATION if turn < len(queues[s])]
    return order


def months_before(day: date, months: int = 12) -> date:
    """Return the day that is some months before a day (29 February gives 28 February)."""
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    try:
        return date(year, month + 1, day.day)
    except ValueError:
        return date(year, month + 1, 28)


def core_gaps(
    item: Mapping[str, Any], statements: Iterable[Mapping[str, Any]], t0: date
) -> list[str]:
    """Return the core clauses without a statement of the 12 months before T0.

    A statement has ``clauses`` (clause ids) and ``date`` (``YYYY-MM-DD`` or ``None``).
    Section 4.4 point 4 and section 3.3 use this one rule.
    """
    since = months_before(t0).isoformat()
    covered = {
        c
        for s in statements
        if s.get("date") and since <= s["date"] <= t0.isoformat()
        for c in s["clauses"]
    }
    return sorted(c["id"] for c in item["clauses"] if c.get("core") and c["id"] not in covered)


def next_to_screen(order: Sequence[str], n_done: int, has_gap: bool) -> list[str]:
    """Return the next passage ids to screen in a cell (section 4.4, point 4).

    The first call (``n_done`` is 0) gives the first 24. A later call gives the next 24
    if a core clause has no statement of the 12 months before T0. The total stops at 72.
    """
    if n_done > 0 and not has_gap:
        return []
    return list(order[n_done : min(n_done + SCREEN_STEP, SCREEN_MAX)])


def weak_cells(
    items: Sequence[Mapping[str, Any]],
    candidate_ids: Iterable[str],
    statements_by_cell: Mapping[str, Sequence[Mapping[str, Any]]],
    t0: date,
) -> list[tuple[str, str]]:
    """Return the cells that get the live queries of section 3.3, sorted.

    A cell is weak if a core clause has no statement, or only statements from more than
    12 months before T0. ``statements_by_cell`` has the key ``core.cell_id``.
    """
    return sorted(
        (candidate, item["id"])
        for candidate in candidate_ids
        for item in items
        if core_gaps(item, statements_by_cell.get(core.cell_id(candidate, item["id"]), ()), t0)
    )


def wave_pairs(
    wave: int,
    orders: Mapping[str, Sequence[str]],
    items: Sequence[Mapping[str, Any]],
    statements_by_cell: Mapping[str, Sequence[Mapping[str, Any]]],
    t0: date,
    screened: Iterable[tuple[str, str]] = (),
) -> list[tuple[str, str]]:
    """Return the pairs (passage id, item id) to screen in a wave (section 4.4, point 4).

    Wave 1 takes the passages 1 to 24 of each cell. Wave 2 takes the passages 25 to 48,
    and wave 3 the passages 49 to 72. A later wave only takes the cells where a core clause
    has no statement of the 12 months before T0 after the wave before. A pair that is in
    ``screened`` is never given again. ``orders`` has the key ``core.cell_id`` and the
    passage ids of :func:`cell_order`.
    """
    item_by_id = {i["id"]: i for i in items}
    done = set(screened)
    pairs: set[tuple[str, str]] = set()
    for cell, order in orders.items():
        item_id = cell.split("|", 1)[1]
        gap = bool(core_gaps(item_by_id[item_id], statements_by_cell.get(cell, ()), t0))
        for pid in next_to_screen(order, SCREEN_STEP * (wave - 1), gap):
            if (pid, item_id) not in done:
                pairs.add((pid, item_id))
    return sorted(pairs)


# --- recall --------------------------------------------------------------------------------


def recall(
    extracts: Iterable[Mapping[str, Any]], passages: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """Compute the recall of the union on the extracts of the recall reader (section 3.4).

    An extract is found if a passage of the union has the same document, holds the same
    item and covers at least half of the words of the extract. Return the numbers in total
    and for each candidate, and ``pass``: recall 0.90 or more in total, and no candidate
    with 5 extracts or more below 0.75.
    """
    by_doc: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for p in passages:
        by_doc[p["doc_id"]].append(p)
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # extracts, found
    for e in extracts:
        size = e["end_word"] - e["start_word"]
        hit = any(
            e["item_id"] in p["items"]
            and 2 * (min(p["end_word"], e["end_word"]) - max(p["start_word"], e["start_word"]))
            >= size
            for p in by_doc[e["doc_id"]]
        )
        for key in ("", e["candidate_id"]):
            counts[key][0] += 1
            counts[key][1] += hit

    def row(n: int, found: int) -> dict[str, Any]:
        return {"extracts": n, "found": found, "recall": round(found / n, 4) if n else None}

    total_n, total_found = counts.pop("", [0, 0])
    by_candidate = {c: row(*counts[c]) for c in sorted(counts)}
    weak = [c for c, (n, f) in counts.items() if n >= 5 and 4 * f < 3 * n]
    return {
        "total": row(total_n, total_found),
        "by_candidate": by_candidate,
        "pass": total_n > 0 and 10 * total_found >= 9 * total_n and not weak,
    }
