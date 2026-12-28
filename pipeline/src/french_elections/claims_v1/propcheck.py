"""Deterministic checks on neutral propositions: normative wording and duplicates by meaning.

P1-2 (the should/ought gate): a neutral proposition of a testable type must not tell what
somebody should do. ``normative_hits`` finds normative wording in French and English.

P1-1 (duplicates by meaning): ``meaning_duplicate`` compares two propositions after accent
and case folding, stopword removal and light stemming. It also compares the normalised
set of numbers with units. The text-similarity rule of the pool step (``SequenceMatcher``)
did not catch two duplicates of batch 004; this check catches both.

The checks use no model and no network. The same input always gives the same result.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from french_elections.retrieval import core

NORMATIVE_REASON: Final[str] = "normative wording"
TESTABLE_TYPES: Final[frozenset[str]] = frozenset(
    {"empirical_fact", "causal_policy", "fiscal_legal_feasibility"}
)

# The patterns apply to text that ``core.normalise`` folds (lower case, no accents).
_NORMATIVE_FR: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("devrait", re.compile(r"\bdevr(?:ait|aient)\b")),
    ("doit", re.compile(r"\bdoi(?:t|vent)\b")),
    ("il faut", re.compile(r"\bil (?:faut|faudrait|faudra)\b")),
    ("faut-il", re.compile(r"\bfaut[- ]il\b")),
    ("il convient de", re.compile(r"\bil convient (?:de|d')")),
    ("il est necessaire de", re.compile(r"\bil (?:est|serait) (?:necessaire|indispensable) de\b")),
)
_NORMATIVE_EN: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("should", re.compile(r"\bshould\b")),
    ("ought", re.compile(r"\bought\b")),
    ("must", re.compile(r"\bmust\b")),
    ("need to", re.compile(r"\bneeds? to\b")),
    ("has to be", re.compile(r"\b(?:has|have) to be\b")),
)


def normative_hits(text_fr: str = "", text_en: str = "") -> list[str]:
    """Return the sorted labels of normative wording found in the French or English text.

    French labels: devrait, doit, il faut, faut-il, il convient de, il est necessaire de.
    English labels: should, ought, must, need to, has to be.

    French "devrait" also states a forecast ("les effectifs devraient baisser": "are
    expected to fall"). So "devrait" counts only when the English text also has normative
    wording, or when there is no English text.
    """
    fr = core.normalise(text_fr or "")
    en = core.normalise(text_en or "")
    en_hits = {label for label, pattern in _NORMATIVE_EN if pattern.search(en)}
    fr_hits = {label for label, pattern in _NORMATIVE_FR if pattern.search(fr)}
    if "devrait" in fr_hits and en.strip() and not en_hits:
        fr_hits.discard("devrait")
    return sorted(fr_hits | en_hits)


def is_normative_proposition(claim_type: str, text_fr: str, text_en: str) -> bool:
    """Return True when a testable claim type has normative wording in FR or EN."""
    return claim_type in TESTABLE_TYPES and bool(normative_hits(text_fr, text_en))


# --- Duplicates by meaning -------------------------------------------------------------------

# Thresholds (tuned on data/processed/claims.json, 154 claims, 2026-12-20): both review
# pairs are flagged (Jaccard 0.3158 with 2 numbers, 0.1765 with 3 numbers). The highest
# Jaccard index of a pair with different numbers is 0.4194.
JACCARD_WITH_NUMBERS: Final[float] = 0.17
JACCARD_WITH_ONE_NUMBER: Final[float] = 0.25
JACCARD_ALONE: Final[float] = 0.50

_STOPWORD_TEXT: Final[str] = (
    # French function words, folded (no accents).
    "a au aux avec ce ces cet cette d dans de des du elle en entre est et etre il ils la le "
    "les leur leurs l lui mais meme ne ni nos notre nous on ou par pas plus pour qu que qui "
    "sa se ses si son sont sur ta te tes ton tous tout toute toutes un une vos votre vous y "
    "ete etait sera seront serait seraient a ont avait peut peuvent pourrait pourraient "
    "cela ceci ainsi alors aussi tres sous sans chaque tel telle tels telles dont "
    "actuellement encore pres environ deja "
    # English function words.
    "a an the of to in on at by for from with and or but not no is are was were be been "
    "being it its this that these those as than then so such can could would will may "
    "might do does did has have had into over under about which who whom whose there their "
    "they them he she his her we our you your i also only more most very each per "
    "currently still nearly around already"
)
_STOPWORDS: Final[frozenset[str]] = frozenset(_STOPWORD_TEXT.split())

_SUFFIXES: Final[tuple[str, ...]] = (
    # Longest first. Light stemming only: the goal is to join simple word forms.
    "issements",
    "issement",
    "ements",
    "ement",
    "ations",
    "ation",
    "ment",
    "ities",
    "ity",
    "ings",
    "ing",
    "ions",
    "ion",
    "ies",
    "ees",
    "ee",
    "es",
    "ed",
    "ly",
    "e",
    "s",
    "x",
)

_UNIT_WORDS: Final[dict[str, str]] = {
    "%": "%",
    "pourcent": "%",
    "pour cent": "%",
    "percent": "%",
    "per cent": "%",
    "points": "pt",
    "point": "pt",
    "pts": "pt",
    "mois": "month",
    "month": "month",
    "months": "month",
    "ans": "year",
    "an": "year",
    "annees": "year",
    "annee": "year",
    "years": "year",
    "year": "year",
    "jours": "day",
    "jour": "day",
    "days": "day",
    "day": "day",
    "heures": "hour",
    "heure": "hour",
    "hours": "hour",
    "hour": "hour",
    "euros": "eur",
    "euro": "eur",
    "eur": "eur",
    "€": "eur",
    "dollars": "usd",
    "$": "usd",
}

_SCALE_WORDS: Final[dict[str, float]] = {
    "mille": 1e3,
    "thousand": 1e3,
    "k": 1e3,
    "million": 1e6,
    "millions": 1e6,
    "m": 1e6,
    "md": 1e9,
    "mds": 1e9,
    "mrd": 1e9,
    "milliard": 1e9,
    "milliards": 1e9,
    "billion": 1e9,
    "billions": 1e9,
    "bn": 1e9,
    "trillion": 1e12,
    "trillions": 1e12,
}

# Number words count only before a unit word ("six mois", "five-year"), because words such
# as "un" or "one" are also articles and pronouns.
_NUMBER_WORDS: Final[dict[str, int]] = {
    "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
    "neuf": 9, "dix": 10, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30,
    "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30,
}  # fmt: skip
_NUMBER_WORD_UNITS: Final[frozenset[str]] = frozenset(
    {"mois", "month", "months", "ans", "annees", "years", "year", "jours", "days", "day"}
)

_SPACE_CHARS: Final[str] = " \u00a0\u202f\u2009"
_NUMBER_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<![\w.,])"
    r"(\d{1,3}(?:[" + _SPACE_CHARS + r"]\d{3})+(?:,\d+)?"  # 100 000 or 3 200,5 (French)
    r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?"  # 100,000 or 1,700.5 (English)
    r"|\d+(?:[.,]\d+)?)"  # 60, 3,5, 3.5, 2035
    r"(?![\d])"
)
_AFTER_RE: Final[re.Pattern[str]] = re.compile(
    r"^[" + _SPACE_CHARS + r"]*(%|€|\$|[a-z]+(?: cent)?)"
)
_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"[a-z]+")


def _number_value(raw: str) -> float:
    """Return the float value of one number text (French or English grouping)."""
    compact = re.sub(r"[" + _SPACE_CHARS + r"]", "", raw)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", compact) and "," in raw and " " not in raw:
        return float(compact.replace(",", ""))
    return float(compact.replace(",", "."))


def _format_value(value: float) -> str:
    """Return a stable text form of a number: no trailing zeros."""
    return f"{value:.6g}" if abs(value) < 1e6 else f"{value:.6e}"


def number_set(text: str) -> frozenset[str]:
    """Return the normalised set of numbers with units in ``text``.

    Each element is ``"<value>"`` or ``"<value> <unit>"``. Scale words multiply the value
    (``3 200 milliards`` and ``3.2 trillion`` give the same element). Units fold French
    and English forms (``mois`` and ``months`` give ``month``; ``%`` and ``percent`` give ``%``).
    """
    folded = core.normalise(text or "").replace("’", "'")
    out: set[str] = set()
    for match in _NUMBER_RE.finditer(folded):
        value = _number_value(match.group(1))
        rest = folded[match.end() :]
        unit = ""
        after = _AFTER_RE.match(rest)
        if after:
            word = after.group(1)
            if word in _SCALE_WORDS:
                value *= _SCALE_WORDS[word]
                rest = rest[after.end() :]
                rest = re.sub(r"^[" + _SPACE_CHARS + r"]*(?:d'|de |of )?", "", rest)
                after = _AFTER_RE.match(rest)
                word = after.group(1) if after else ""
            elif word.split(" ")[0] in _SCALE_WORDS:
                value *= _SCALE_WORDS[word.split(" ")[0]]
                word = ""
            unit = _UNIT_WORDS.get(word, _UNIT_WORDS.get(word.split(" ")[0], ""))
        element = _format_value(value)
        out.add(f"{element} {unit}" if unit else element)
    for word, unit_word in re.findall(r"\b([a-z]+)[- ]([a-z]+)\b", folded.replace("-", " ")):
        if word in _NUMBER_WORDS and unit_word in _NUMBER_WORD_UNITS:
            out.add(f"{_format_value(float(_NUMBER_WORDS[word]))} {_UNIT_WORDS[unit_word]}")
    return frozenset(out)


def _stem(token: str) -> str:
    """Remove one common French or English suffix when the stem keeps 4 or more letters."""
    for suffix in _SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def content_tokens(text: str) -> frozenset[str]:
    """Return folded, stemmed content tokens of ``text`` without stopwords and numbers."""
    folded = core.normalise(text or "")
    tokens = set()
    for token in _TOKEN_RE.findall(folded):
        if len(token) < 2 or token in _STOPWORDS:
            continue
        tokens.add(_stem(token))
    return frozenset(tokens)


def jaccard(first: frozenset[str], second: frozenset[str]) -> float:
    """Return the Jaccard index of two sets (0.0 when both sets are empty)."""
    union = first | second
    return len(first & second) / len(union) if union else 0.0


@dataclass(frozen=True)
class MeaningMatch:
    """Result of one pair comparison in one language."""

    flagged: bool
    jaccard: float
    same_numbers: bool
    language: str


def compare_texts(first: str, second: str, language: str = "fr") -> MeaningMatch:
    """Compare two texts of one language with the duplicate-by-meaning rule.

    A pair is flagged in three cases:

    - both number sets are equal with 2 or more numbers and the Jaccard index of content
      tokens is at least ``JACCARD_WITH_NUMBERS``;
    - both number sets are equal with 1 number and the index is at least
      ``JACCARD_WITH_ONE_NUMBER``;
    - the index alone is at least ``JACCARD_ALONE``.
    """
    j = jaccard(content_tokens(first), content_tokens(second))
    nums_a, nums_b = number_set(first), number_set(second)
    same = bool(nums_a) and nums_a == nums_b
    floor = JACCARD_WITH_NUMBERS if len(nums_a) >= 2 else JACCARD_WITH_ONE_NUMBER
    flagged = (same and j >= floor) or j >= JACCARD_ALONE
    return MeaningMatch(flagged=flagged, jaccard=round(j, 4), same_numbers=same, language=language)


def meaning_duplicate(first: Mapping[str, str], second: Mapping[str, str]) -> MeaningMatch | None:
    """Compare two bilingual propositions (``fr`` and ``en`` keys).

    Returns the flagged comparison with the highest Jaccard index, or ``None`` when no
    language is flagged.
    """
    best: MeaningMatch | None = None
    for lang in ("fr", "en"):
        a, b = first.get(lang) or "", second.get(lang) or ""
        if not a.strip() or not b.strip():
            continue
        match = compare_texts(a, b, lang)
        if match.flagged and (best is None or match.jaccard > best.jaccard):
            best = match
    return best


def _records(data: Any) -> list[Mapping[str, Any]]:
    """Return claim records from the export layout (``records``), ``claims`` or a list."""
    if isinstance(data, list):
        return data
    if isinstance(data, Mapping):
        for key in ("records", "claims"):
            if isinstance(data.get(key), list):
                return data[key]  # type: ignore[no-any-return]
    raise ValueError("unsupported claims JSON format")


def _proposition(record: Mapping[str, Any]) -> dict[str, str]:
    prop = record.get("neutral_proposition") or {}
    return {
        "fr": str(prop.get("fr") or "") if isinstance(prop, Mapping) else "",
        "en": str(prop.get("en") or "") if isinstance(prop, Mapping) else "",
    }


def dedup_report(claims: Any) -> dict[str, Any]:
    """Return every flagged pair of neutral propositions in a claims file.

    Pairs of the same candidate and cross-candidate pairs are listed apart. The order is
    fixed: by Jaccard index (high first), then by the two claim ids.
    """
    records = [r for r in _records(claims) if isinstance(r, Mapping) and r.get("id")]
    records.sort(key=lambda r: str(r["id"]))
    props = [(r, _proposition(r)) for r in records]
    same: list[dict[str, Any]] = []
    cross: list[dict[str, Any]] = []
    for i, (rec_a, prop_a) in enumerate(props):
        for rec_b, prop_b in props[i + 1 :]:
            match = meaning_duplicate(prop_a, prop_b)
            if match is None:
                continue
            row = {
                "id_a": rec_a["id"],
                "id_b": rec_b["id"],
                "candidate_a": rec_a.get("candidate_id"),
                "candidate_b": rec_b.get("candidate_id"),
                "language": match.language,
                "jaccard": match.jaccard,
                "same_numbers": match.same_numbers,
                "proposition_a": prop_a[match.language],
                "proposition_b": prop_b[match.language],
            }
            target = same if rec_a.get("candidate_id") == rec_b.get("candidate_id") else cross
            target.append(row)
    for rows in (same, cross):
        rows.sort(key=lambda r: (-r["jaccard"], r["id_a"], r["id_b"]))
    return {
        "rule": {
            "jaccard_with_numbers": JACCARD_WITH_NUMBERS,
            "jaccard_with_one_number": JACCARD_WITH_ONE_NUMBER,
            "jaccard_alone": JACCARD_ALONE,
        },
        "claims": len(records),
        "same_candidate": same,
        "cross_candidate": cross,
    }


def normative_report(claims: Any) -> list[dict[str, Any]]:
    """Return every claim whose neutral proposition has normative wording, sorted by id."""
    rows = []
    for record in _records(claims):
        if not isinstance(record, Mapping):
            continue
        prop = _proposition(record)
        hits = normative_hits(prop["fr"], prop["en"])
        if hits:
            rows.append(
                {
                    "id": record.get("id"),
                    "claim_type": record.get("claim_type"),
                    "hits": hits,
                    "proposition_en": prop["en"],
                }
            )
    return sorted(rows, key=lambda r: str(r["id"]))


def duplicates_against(
    text: str, others: Iterable[str], language: str = "fr"
) -> list[tuple[int, MeaningMatch]]:
    """Return ``(index, match)`` for each text in ``others`` that ``text`` duplicates."""
    out = []
    for index, other in enumerate(others):
        if not other.strip():
            continue
        match = compare_texts(text, other, language)
        if match.flagged:
            out.append((index, match))
    return out


__all__: Sequence[str] = (
    "JACCARD_ALONE",
    "JACCARD_WITH_NUMBERS",
    "JACCARD_WITH_ONE_NUMBER",
    "NORMATIVE_REASON",
    "MeaningMatch",
    "compare_texts",
    "content_tokens",
    "dedup_report",
    "duplicates_against",
    "is_normative_proposition",
    "jaccard",
    "meaning_duplicate",
    "normative_hits",
    "normative_report",
    "number_set",
)
