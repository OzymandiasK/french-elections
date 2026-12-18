"""Verification gates G1 to G10 of the retrieval protocol v1 (section 10).

G1 to G7 and G9 run on each selected statement before the coding. G8 runs on the display
text of the public quote. G10 runs on the seed file at the integration step. It does not
remove statements. The network gates take a ``fetch(url) -> (http_status, body)``
function, so the tests give fixture bytes. The replay reads ``gates.jsonl`` and never
calls the network.
"""

from __future__ import annotations

import html
import json
import re
from bisect import bisect_right
from collections.abc import Callable, Mapping
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import quote

from pydantic import ValidationError

from french_elections.ingestion.youtube import TranscriptSegment, verify_quote_against_transcript
from french_elections.retrieval import core, mask
from french_elections.retrieval.selection import OVERRIDE
from french_elections.schemas import CandidateStance
from french_elections.typography import check_french_typography, format_french_typography

Fetch = Callable[[str], tuple[int, bytes]]
WAYBACK_API = "https://archive.org/wayback/available?url="
CDX_API = "https://web.archive.org/cdx/search/cdx?output=json&limit=1&filter=statuscode:200&url="
ARCHIVE_TRIES = 3
CUT = "[…]"


def _words(text: str) -> list[str]:
    return text.split()


# Word lists of G3. The script compares them on the tokens of the normalised text.
NEGATION_WORDS = frozenset(
    _words(
        "aucun aucune aucunes aucuns aucunement guere jamais n ne ni non nul nulle nullement "
        "pas personne plus moins rien sans"
    )
)
NUMBER_WORDS = frozenset(
    _words(
        "deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize "
        "vingt trente quarante cinquante soixante cent cents mille million millions milliard "
        "milliards"
    )
)
UNIT_WORDS = frozenset(
    _words(
        "% € $ euro euros dollars pourcent point points an ans annee annees mois semaine semaines "
        "jour jours heure heures km kilometres degre degres tonne tonnes"
    )
)
DIRECTION_STEMS = tuple(
    sorted(
        _words(
            "augment baiss abaiss hauss rehauss relev diminu redui reduis reduct supprim suppress "
            "aboli abrog retabl renforc affaibl allong raccourc recul ferm ouvr interdi autoris "
            "legalis penalis depenalis limit plafonn gel bloqu creer creation privatis nationalis "
            "maint conserv garder sortir quitt rejoindr investi desinvesti embauch licenci accroi "
            "accru taxe detaxe regul deregul centralis decentralis denationalis "
            "renationalis relocalis delocalis industrialis desindustrialis reindustrialis arm "
            "desarm mobilis demobilis"
        ),
        key=lambda s: (-len(s), s),
    )
)
_TOKEN = re.compile(r"[a-z0-9]+|[%€$]")
_TOKEN_PLAIN = re.compile(r"[a-z0-9]+")
# Number rules. A number word is a digit string. Larger words (mille, million) stay words.
_DIGITS = {
    "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
    "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
    "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100,
}  # fmt: skip
_TENS = ("vingt", "trente", "quarante", "cinquante", "soixante")
_ONES = "|".join(w for w, n in _DIGITS.items() if n < 10) + "|un|une"
_COMPOUND = re.compile(rf"\b({'|'.join(_TENS)})(?:-| et |-et-)({_ONES})\b")
_EIGHTY = re.compile(r"\bquatre-vingts?\b")
_SEVENTY = re.compile(r"\bsoixante-dix\b")
_GROUPS = re.compile(r"\b(\d{1,3})((?:[ \u00a0\u202f]\d{3})+)\b")
_PERCENT = re.compile(r"\bpour ?cent\b")
_ONE = re.compile(r"\b(un|une)\b(?= (?:" + "|".join(sorted(UNIT_WORDS - {"%", "€", "$"})) + r"|"
                  + "|".join(sorted(NUMBER_WORDS)) + r")\b)")  # fmt: skip
_CURRENCY = {"€": "euros", "$": "dollars", "euro": "euros", "dollar": "dollars"}


def public_text(text: str) -> str:
    """Return the display form of a quote: the French typography of the project."""
    return format_french_typography(text)


def g1_exact(extract: str, stored: str) -> tuple[bool, str]:
    """G1: each part of the extract is in the stored text, in order, after normalisation.

    A cut in the extract needs ``[…]``. Each part must start and end at a word boundary.
    """
    found = find_parts(extract, core.normalise(stored))
    if not found:
        return False, "the extract is not in the stored text, in this order"
    return True, ""


def find_parts(extract: str, text: str) -> list[re.Match[str]]:
    """Find each part of the extract in the normalised text, in order, at word boundaries.

    The parts are the pieces between the cuts ``[…]``. Return an empty list if a part
    is missing or if the extract is empty.
    """
    parts = [core.normalise(p) for p in extract.replace("[...]", CUT).split(CUT)]
    found, position = [], 0
    for part in (p for p in parts if p):
        match = re.compile(rf"(?<!\w){re.escape(part)}(?!\w)").search(text, position)
        if not match:
            return []
        found.append(match)
        position = match.end()
    return found


def caption_window(extract: str, segments: list[TranscriptSegment]) -> tuple[float, str] | None:
    """Align the extract with the caption segments.

    Return the start time of the segment where the extract starts, and the caption text of
    each part of the extract. Return ``None`` if a part is not in the captions.
    """
    starts, found = _align(extract, segments)
    if not found:
        return None
    start = segments[bisect_right(starts, found[0].start()) - 1].start_sec
    return start, " ".join(m.group(0) for m in found)


def _align(
    extract: str, segments: list[TranscriptSegment]
) -> tuple[list[int], list[re.Match[str]]]:
    """Return the start offset of each segment in the joined captions, and the parts found."""
    texts = [core.normalise(s.text) for s in segments]
    starts, offset = [], 0
    for t in texts:
        starts.append(offset)
        offset += len(t) + 1
    return starts, find_parts(extract, " ".join(texts))


def caption_times(extract: str, segments: list[TranscriptSegment]) -> tuple[float, float] | None:
    """Return the start of the first segment and the end of the last segment of the match.

    The alignment is the alignment of :func:`caption_window`. Return ``None`` if a part of
    the extract is not in the captions.
    """
    starts, found = _align(extract, segments)
    if not found:
        return None
    first = segments[bisect_right(starts, found[0].start()) - 1]
    last = segments[bisect_right(starts, found[-1].end() - 1) - 1]
    return first.start_sec, last.end_sec


def g2_captions(
    display: str, extract: str, segments: list[TranscriptSegment], video_id: str
) -> tuple[bool, str]:
    """G2: the display spelling matches the captions (time ≤ 10 s, similarity ≥ 0.72).

    The start time comes from the alignment of the extract with the captions. The detail
    is the URL with the parameter ``t``, or the reason of the failure.
    """
    window = caption_window(extract, segments)
    if window is None:
        return False, "extract is not in the captions"
    result = verify_quote_against_transcript(display, window[0], segments, video_id=video_id)
    if not result.verified:
        return False, str(result.failure_reason)
    return True, str(result.timestamped_url)


def normalise_numbers(text: str) -> str:
    """Write the numbers of a normalised text in one form, so two spellings compare equal.

    Rules, in this order:
    - ``pour cent`` and ``pourcent`` become ``%``.
    - Digit groups split by a space join: ``3 000`` becomes ``3000``.
    - A tens word with a ones word becomes one number: ``vingt-deux`` becomes ``22``.
    - ``quatre-vingt(s)`` and ``soixante-dix`` become ``80`` and ``70``.
    - ``un`` and ``une`` become ``1`` only before a unit or a number word.
    - A single number word up to ``cent`` becomes digits.
    """
    text = _PERCENT.sub("%", text)
    text = _GROUPS.sub(lambda m: m.group(1) + re.sub(r"\D", "", m.group(2)), text)
    ones = {**_DIGITS, "un": 1, "une": 1}
    text = _COMPOUND.sub(lambda m: str(_DIGITS[m.group(1)] + ones[m.group(2)]), text)
    text = _EIGHTY.sub("80", _SEVENTY.sub("70", text))
    text = _ONE.sub("1", text)
    return re.sub(r"\b(" + "|".join(_DIGITS) + r")\b", lambda m: str(_DIGITS[m.group(1)]), text)


def key_terms(text: str) -> dict[str, list[str]]:
    """Return the negation words, the numbers with units and the direction verbs of a text."""
    tokens = [_CURRENCY.get(t, t) for t in _TOKEN.findall(normalise_numbers(core.normalise(text)))]
    stems = [next((s for s in DIRECTION_STEMS if t.startswith(s)), "") for t in tokens]
    return {
        "negation": sorted(t for t in tokens if t in NEGATION_WORDS),
        "number": sorted(t for t in tokens if t.isdigit() or t in NUMBER_WORDS or t in UNIT_WORDS),
        "direction": sorted(s for s in stems if s),
    }


@cache
def _identity_names() -> tuple[str, ...]:
    """Return the words of the identity table as normalised token strings, sorted."""
    words = mask.identity_words(mask.load_identity())
    names = {" ".join(_TOKEN_PLAIN.findall(core.normalise(w))) for w in words}
    return tuple(sorted(names - {""}))


def _padded(text: str) -> str:
    return " " + " ".join(_TOKEN_PLAIN.findall(core.normalise(text))) + " "


def capital_names(text: str) -> list[str]:
    """Return the capitalised words of a text that do not start a sentence, normalised.

    A word after an elision (``l'Allemagne``) counts, also at the start of a sentence.
    A word after ``.``, ``!``, ``?``, ``:``, a quote or a dash does not count.
    """
    names = []
    for m in re.finditer(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", text):
        pieces = re.split(r"['’]", m.group())
        word = pieces[-1]
        before = text[: m.start()].rstrip()
        starts = not before or before[-1] in '.!?…:«"“—–-'
        if word[0].isupper() and (len(pieces) > 1 or not starts):
            names.append(" ".join(_TOKEN_PLAIN.findall(core.normalise(word))))
    return sorted(set(names))


def names_differ(display: str, window: str) -> bool:
    """Compare the names of the display text with the caption window (a normalised text).

    A name of the identity table fails if only one text has it. A capitalised word of the
    display text fails if the window does not have it. The window has no capitals.
    """
    shown, found = _padded(display), _padded(window)
    for phrase in _identity_names():
        if (f" {phrase} " in shown) != (f" {phrase} " in found):
            return True
    return any(f" {n} " not in found for n in capital_names(display) if n)


def g3_terms(display: str, extract: str, segments: list[TranscriptSegment]) -> tuple[bool, str]:
    """G3: the display text and the caption window have the same key terms and names."""
    window = caption_window(extract, segments)
    if window is None:
        return False, "extract is not in the captions"
    a, b = key_terms(display), key_terms(window[1])
    differ = [k for k in a if a[k] != b[k]]
    if names_differ(display, window[1]):
        differ.append("name")
    return not differ, "" if not differ else "different " + ", ".join(differ)


def g4_speaker(level: str | None, proof: str | None) -> tuple[bool, str]:
    """G4: the level of section 4.1 is set, with the text that proves it."""
    if level not in ("S1", "S2", "S3"):
        return False, "no level"
    if not proof or not proof.strip():
        return False, "no proof"
    return True, level


def _status(fetch: Fetch, url: str) -> tuple[int | None, bytes]:
    try:
        return fetch(url)
    except OSError as error:
        return None, str(error).encode()


def _get(fetch: Fetch, url: str) -> tuple[int | None, bytes]:
    """Fetch an archive address. Try at most 3 times."""
    status, body = None, b""
    for _ in range(ARCHIVE_TRIES):
        status, body = _status(fetch, url)
        if status == 200:
            break
    return status, body


def g6_archive(url: str, fetch: Fetch) -> tuple[bool, str]:
    """G6: find a Wayback address. After 3 failed tries, the detail holds the reason."""
    reason = ""
    for _ in range(ARCHIVE_TRIES):
        status, body = _status(fetch, WAYBACK_API + quote(url, safe=""))
        if status != 200:
            reason = f"archive error: HTTP {status}"
            continue
        try:
            closest = json.loads(body)["archived_snapshots"].get("closest") or {}
        except (ValueError, KeyError, AttributeError):
            reason = "archive error: bad answer"
            continue
        if closest.get("available") and str(closest.get("status")) == "200":
            return True, str(closest["url"])
        return False, "no archive copy"
    return False, reason


def g5_live(url: str, fetch: Fetch, archive_url: str | None) -> tuple[bool, str]:
    """G5: HTTP 200 today. If the page is gone, a working archive address is enough."""
    status, _ = _status(fetch, url)
    if status == 200:
        return True, url
    if archive_url:
        return True, archive_url
    return False, f"A_gone: HTTP {status}"


def g7_date(day: str | None, basis: str | None, t0: datetime) -> tuple[bool, str]:
    """G7: the date is in the window, and it has a basis."""
    end = t0.astimezone(core.PARIS).date().isoformat()
    if not day or not basis:
        return False, "no date or no basis"
    if not core.WINDOW_START.isoformat() <= day <= end:
        return False, f"{day} is not in the window"
    return True, f"{day} ({basis})"


def g7_wayback(url: str, extract: str, day: str, t0: datetime, fetch: Fetch) -> tuple[bool, str]:
    """G7 for a date from the Wayback Machine: the first capture must hold the extract.

    If it does not, or if the archive fails, the date becomes T0 (section 2.7). The detail
    then holds ``date_override=<T0 day> basis=t0``. The statement stays.
    """
    status, body = _get(fetch, CDX_API + quote(url, safe=""))
    try:
        timestamp, original = json.loads(body)[1][1:3] if status == 200 else ("", "")
    except (ValueError, IndexError, TypeError):
        timestamp, original = "", ""
    if timestamp:
        status, body = _get(fetch, f"https://web.archive.org/web/{timestamp}id_/{original}")
        page = html.unescape(re.sub(r"<[^>]+>", " ", body.decode("utf-8", "replace")))
        if status == 200 and g1_exact(extract, page)[0]:
            return True, f"{day} (wayback {timestamp})"
    t0_day = t0.astimezone(core.PARIS).date().isoformat()
    return True, f"{OVERRIDE}{t0_day} basis=t0"


def g8_typography(display: str) -> tuple[bool, str]:
    """G8: ``check_french_typography`` gives 0 errors on the public text."""
    issues = check_french_typography(public_text(display))
    return not issues, "; ".join(str(i) for i in issues)


def g9_identity(masked: str, leaks: Callable[[str], list[str]]) -> tuple[bool, str]:
    """G9: the leak function gives 0 errors on the masked text."""
    found = leaks(masked)
    return not found, ", ".join(sorted(found))


def g10_schema(candidate_id: str, display: str, url: str) -> tuple[bool, str]:
    """G10: the Pydantic ``CandidateStance`` accepts a record with this quote and URL."""
    record = {
        "candidate_id": candidate_id,
        "stance": 1.0,
        "source_urls": [url],
        "verbatim_quote_fr": public_text(display),
    }
    try:
        CandidateStance.model_validate(record)
    except ValidationError as error:
        return False, f"{error.error_count()} schema errors"
    return True, ""


def check_statement(
    statement: Mapping[str, Any],
    *,
    text_dir: Path,
    t0: datetime,
    mask: Callable[[str, str], str],
    leaks: Callable[[str], list[str]],
    fetch: Fetch,
    today: str,
) -> list[dict[str, Any]]:
    """Run G1 to G7 and G9 on one statement and return its rows of gates.jsonl.

    The display text is ``public_text(extract)``. G2 and G3 apply only to videos. The
    network steps (the Wayback check of G7, G6 and G5) run only if the other gates pass.
    """
    extract = statement["extract"]
    display = public_text(extract)
    doc_id = statement["doc_id"]
    results: dict[str, tuple[bool, str]] = {
        "G1": g1_exact(extract, (text_dir / f"{doc_id}.txt").read_text(encoding="utf-8")),
    }
    url = statement["url"]
    if statement.get("video_id"):
        raw = json.loads((text_dir / f"{doc_id}.json").read_text(encoding="utf-8"))
        segments = [TranscriptSegment(float(a), float(b), str(t)) for a, b, t in raw]
        results["G2"] = g2_captions(display, extract, segments, statement["video_id"])
        results["G3"] = g3_terms(display, extract, segments)
        if results["G2"][0]:
            url = results["G2"][1]
    results["G4"] = g4_speaker(statement["level"], statement["proof"])
    results["G7"] = g7_date(statement["date"], statement["date_basis"], t0)
    results["G9"] = g9_identity(mask(extract, statement["candidate_id"]), leaks)
    if all(ok for ok, _ in results.values()):
        if statement["date_basis"] == "wayback":
            results["G7"] = g7_wayback(statement["url"], extract, statement["date"], t0, fetch)
        results["G6"] = g6_archive(statement["url"], fetch)
        archive = results["G6"][1] if results["G6"][0] else None
        results["G5"] = g5_live(url, fetch, archive)
    return [
        {
            "statement_id": statement["statement_id"],
            "gate": gate,
            "pass": ok,
            "detail": detail,
            "checked_on": today,
        }
        for gate, (ok, detail) in sorted(results.items(), key=lambda kv: int(kv[0][1:]))
    ]
