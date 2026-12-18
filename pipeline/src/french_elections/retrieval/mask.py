"""Mask the identity words of a text (protocol, section 6.1) and check that none stays.

The identity table has this form (file ``docs/protocol/retrieval-v1-identity.json``)::

    {"candidates": {"<candidate_id>": {"candidate": [...], "party": [...], "allies": [...],
                                       "offices": [...], "cities": [...], "books": [...],
                                       "slogans": [...]}}}

A mask never uses a model. The same text always gives the same masked text.
"""

from __future__ import annotations

import re
from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from functools import cache, lru_cache
from typing import Any, Final

from french_elections.blinding import DEFAULT_IDENTITY_TOKENS, find_identity_leaks
from french_elections.retrieval import core

IDENTITY_PATH: Final = core.PROTOCOL_DIR / "retrieval-v1-identity.json"

# The first category of a phrase wins when two lists hold the same phrase.
CATEGORIES: Final[tuple[tuple[str, str], ...]] = (
    ("candidate", "[CANDIDAT]"),
    ("party", "[PARTI]"),
    ("allies", "[ALLIÉ]"),
    ("offices", "[FONCTION]"),
    ("cities", "[VILLE]"),
    ("books", "[LIVRE]"),
    ("slogans", "[SLOGAN]"),
)
OTHER_PERSON: Final = "[AUTRE PERSONNE]"
OTHER_PARTY: Final = "[AUTRE PARTI]"
OTHER_UNKNOWN: Final = "[AUTRE]"
# Placeholder of the words of another candidate, for each list of the table. An office
# names one person. An ally can be a person or a party. The other lists have no kind.
OTHER_PLACEHOLDER: Final = {
    "candidate": OTHER_PERSON,
    "party": OTHER_PARTY,
    "allies": OTHER_UNKNOWN,
    "offices": OTHER_PERSON,
    "cities": OTHER_UNKNOWN,
    "books": OTHER_UNKNOWN,
    "slogans": OTHER_UNKNOWN,
}
# The default lexicon of ``blinding`` has three blocks: persons (and their adjectives),
# then parties, then slogans. The block limits are the first token of the next block.
_FIRST_PARTY: Final = DEFAULT_IDENTITY_TOKENS.index("LFI")
_FIRST_SLOGAN: Final = DEFAULT_IDENTITY_TOKENS.index("L'Avenir en commun")
LINK: Final = "[LIEN]"

# A PDF text can put a space after "://" (deviation 15): the space belongs to the link.
_URL = re.compile(r"(?:https?://\s*|www\.)[^\s<>\"')\]]+")
_DASHES = str.maketrans(dict.fromkeys("‐‑‒–—−", "-"))
_SEPARATORS = re.compile(r"[\s\-]+")
_WORD = re.compile(r"\S+")

Identity = Mapping[str, Any]
Span = tuple[int, int, str]


def load_identity() -> dict[str, Any]:
    """Read the identity table of the protocol."""
    return core.load_json(IDENTITY_PATH)


def mask_key(seed: str, key: str) -> str:
    """Return ``m-`` and the first 12 hex characters of ``sha256(seed + key)``.

    The key is a ``doc_id``, a ``passage_id`` or a cell.
    """
    return "m-" + core.order_key(seed, key)[:12]


def identity_words(identity: Identity) -> list[str]:
    """Return all words of the table, sorted, without duplicates."""
    words = {
        word
        for entry in identity["candidates"].values()
        for name, _ in CATEGORIES
        for word in entry.get(name, [])
    }
    return sorted(words)


@cache
def _fold_char(char: str) -> str:
    return core.normalise(char.translate(_DASHES))


def _fold(text: str) -> tuple[str, list[int]]:
    """Normalise a text and return, for each new character, the index of its old character."""
    out: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if char.isspace():
            if out and out[-1] != " ":
                out.append(" ")
                origin.append(index)
            continue
        for new in _fold_char(char):
            out.append(new)
            origin.append(index)
    return "".join(out), origin


def _phrase_key(phrase: str) -> str:
    return " ".join(w for w in _SEPARATORS.split(core.normalise(phrase.translate(_DASHES))) if w)


def _entries(candidate_id: str, identity: Identity) -> tuple[tuple[str, str], ...]:
    """Return the pairs (phrase key, placeholder).

    The own candidate comes first and wins. Then come the other candidates, then the
    default lexicon of ``blinding`` (gate G9).
    """
    candidates = identity["candidates"]
    if candidate_id not in candidates:
        raise ValueError(f"unknown candidate in the identity table: {candidate_id}")
    table: dict[str, str] = {}
    order = [candidate_id] + sorted(c for c in candidates if c != candidate_id)
    for cid in order:
        for name, placeholder in CATEGORIES:
            if cid != candidate_id:
                placeholder = OTHER_PLACEHOLDER[name]
            for phrase in candidates[cid].get(name, []):
                key = _phrase_key(phrase)
                if key:
                    table.setdefault(key, placeholder)
    for number, token in enumerate(DEFAULT_IDENTITY_TOKENS):
        if number < _FIRST_PARTY:
            placeholder = OTHER_PERSON
        elif number < _FIRST_SLOGAN:
            placeholder = OTHER_PARTY
        else:
            placeholder = OTHER_UNKNOWN
        key = _phrase_key(token)
        if key:
            table.setdefault(key, placeholder)
    return tuple(sorted(table.items()))


@lru_cache(maxsize=64)
def _compiled(entries: tuple[tuple[str, str], ...]) -> tuple[re.Pattern[str], dict[str, str]]:
    keys = sorted((k for k, _ in entries), key=lambda k: (-len(k), k))
    parts = [r"[ \-]+".join(re.escape(w) for w in re.split(r"[ \-]+", k)) for k in keys]
    pattern = re.compile(r"(?<![a-z0-9])(?:" + "|".join(parts) + r")(?![a-z0-9])")
    return pattern, dict(entries)


def _spans(text: str, candidate_id: str, identity: Identity) -> list[Span]:
    """Return the spans to replace as (start, end, placeholder), sorted, without overlap."""
    found: list[Span] = [(m.start(), m.end(), LINK) for m in _URL.finditer(text)]
    entries = _entries(candidate_id, identity)
    if entries:
        pattern, table = _compiled(entries)
        folded, origin = _fold(text)
        for m in pattern.finditer(folded):
            key = re.sub(r"[ \-]+", " ", m.group())
            found.append((origin[m.start()], origin[m.end() - 1] + 1, table[key]))
    spans: list[Span] = []
    last_end = 0
    for start, end, placeholder in sorted(found, key=lambda s: (s[0], -s[1])):
        if start >= last_end:
            spans.append((start, end, placeholder))
            last_end = end
    return spans


def _apply(text: str, spans: list[Span]) -> str:
    out: list[str] = []
    position = 0
    for start, end, placeholder in spans:
        out.append(text[position:start])
        out.append(placeholder)
        position = end
    out.append(text[position:])
    return "".join(out)


def mask_text(text: str, candidate_id: str, identity: Identity) -> str:
    """Replace the identity words of a text by placeholders (section 6.1).

    The own candidate gets ``[CANDIDAT]``, ``[PARTI]``, ``[ALLIÉ]``, ``[FONCTION]``,
    ``[VILLE]``, ``[LIVRE]`` and ``[SLOGAN]``. The lexicon is the union of the table and
    ``DEFAULT_IDENTITY_TOKENS``, so ``masked_leaks`` finds nothing after the mask. The words
    of the other candidates and the default tokens get ``[AUTRE PERSONNE]`` for a person,
    ``[AUTRE PARTI]`` for a party and ``[AUTRE]`` if the kind is not known.
    A link becomes ``[LIEN]``. The longest phrase wins.
    """
    return _apply(text, _spans(text, candidate_id, identity))


def mask_words(text: str, candidate_id: str, identity: Identity) -> tuple[list[str], list[int]]:
    """Return the words of the masked text and, for each word, the number of its source word.

    The source number is the index of the word of ``text.split()`` where the masked word
    starts. A placeholder that replaces many words has the number of the first one.
    """
    spans = _spans(text, candidate_id, identity)
    masked = _apply(text, spans)
    starts: list[int] = []  # start of each span in the masked text
    ends: list[int] = []  # end of each span in the masked text
    shift = 0
    for start, end, placeholder in spans:
        starts.append(start + shift)
        ends.append(start + shift + len(placeholder))
        shift += len(placeholder) - (end - start)
    source_starts = [m.start() for m in _WORD.finditer(text)]
    words: list[str] = []
    origin: list[int] = []
    for m in _WORD.finditer(masked):
        k = bisect_right(starts, m.start()) - 1
        if k < 0:
            offset = m.start()
        elif m.start() < ends[k]:
            offset = spans[k][0]
        else:
            offset = spans[k][1] + m.start() - ends[k]
        words.append(m.group())
        origin.append(bisect_right(source_starts, offset) - 1)
    return words, origin


def masked_passage(words: list[str], origin: list[int], start: int, end: int) -> str:
    """Return the masked words of the source words ``start`` to ``end`` (end excluded)."""
    return " ".join(words[bisect_left(origin, start) : bisect_left(origin, end)])


def masked_leaks(text: str, identity: Identity, *, table_only: bool = False) -> list[str]:
    """Return the identity words found in a text (gate G9).

    The check uses ``find_identity_leaks`` with all words of the table as extra tokens.
    With ``table_only`` it uses the words of the table and not the default lexicon.
    """
    kwargs: dict[str, Any] = {"base_tokens": ()} if table_only else {}
    return find_identity_leaks(text, identity_words(identity), **kwargs)
