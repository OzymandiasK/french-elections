"""Readers of the freeze: text, title, date and links from each source format.

These functions have no network access. They read bytes or text and return values.
The same input always gives the same output (protocol v1, sections 2 and 3.1).
"""

from __future__ import annotations

import html
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit

import pypdf
import trafilatura
from trafilatura.settings import use_config

from french_elections.retrieval import core

SPEECH_GAP_WORDS = 60
BOILERPLATE_PAGES = 3

_PAYWALL = re.compile(r'"isAccessibleForFree"\s*:\s*"?false', re.IGNORECASE)
_SPACE = re.compile(r"\s+")
_TAG = re.compile(r"<[^>]+>")
_AN_NS = "{http://schemas.assemblee-nationale.fr/referentiel}"

_CONFIG = use_config()
_CONFIG.set("DEFAULT", "MIN_EXTRACTED_SIZE", "50")


@dataclass(frozen=True)
class Page:
    """What the freeze reads in one HTML page."""

    title: str
    published: date | None
    text: str
    links: tuple[str, ...]
    closed: bool


@dataclass(frozen=True)
class Speech:
    """One floor speech: its sitting date, its id, its title and its text."""

    day: str
    speech_id: str
    title: str
    text: str


def to_date(value: str | None) -> date | None:
    """Read an ISO date or an ISO date and time. A time with an offset becomes Paris time."""
    if not value:
        return None
    value = value.strip()
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        match = re.match(r"(\d{4})-(\d{2})-(\d{2})", value)
        if not match:
            return None
        try:
            return date(*(int(part) for part in match.groups()))
        except ValueError:
            return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(core.PARIS)
    return moment.date()


_FRENCH_MONTHS = (
    ("janvier février mars avril mai juin") + (" juillet août septembre octobre novembre décembre")
).split()  # noqa: SIM905
_FRENCH_DATE = re.compile(r"(\d{1,2})(?:er)?\s+(\S+)\s+(\d{4})", re.IGNORECASE)


def read_text(text: str) -> Page:
    """Read a plain text file that the owner copied from a page.

    The title is the first line. The date is the first line that holds only a French date,
    such as "07 septembre 2026". A run of blank lines becomes one blank line.
    """
    lines = [line.strip() for line in text.splitlines()]
    title = next((line for line in lines if line), "")
    published = None
    for line in lines[:60]:
        match = _FRENCH_DATE.fullmatch(line)
        if match and match.group(2).lower() in _FRENCH_MONTHS:
            try:
                month = _FRENCH_MONTHS.index(match.group(2).lower()) + 1
                published = date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                continue
            break
    body = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return Page(title=title, published=published, text=body, links=(), closed=False)


class _Scan(HTMLParser):
    """Collect the title, the date sources and the links of one HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.metas: dict[str, str] = {}
        self.title = ""
        self.ld: list[str] = []
        self.times: list[str] = []
        self.hrefs: list[str] = []
        self._inside: str | None = None
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        if tag == "meta":
            key = (values.get("property") or values.get("name") or "").lower()
            if key and "content" in values:
                self.metas.setdefault(key, values["content"])
        elif tag == "time" and values.get("datetime"):
            self.times.append(values["datetime"])
        elif tag == "a" and values.get("href"):
            self.hrefs.append(values["href"])
        elif tag == "title" and not self.title:
            self._inside, self._buffer = "title", []
        elif tag == "script" and "ld+json" in values.get("type", "").lower():
            self._inside, self._buffer = "ld", []

    def handle_data(self, data: str) -> None:
        if self._inside:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._inside == "title" and tag == "title":
            self.title = _SPACE.sub(" ", "".join(self._buffer)).strip()
        elif self._inside == "ld" and tag == "script":
            self.ld.append("".join(self._buffer))
        if tag in ("title", "script"):
            self._inside = None


def _find_key(node: object, key: str) -> str | None:
    """Return the first string value of a key in a JSON value, in document order."""
    if isinstance(node, dict):
        if isinstance(node.get(key), str):
            return node[key]
        node = list(node.values())
    if isinstance(node, list):
        for child in node:
            found = _find_key(child, key)
            if found:
                return found
    return None


def read_html(html_text: str, base_url: str) -> Page:
    """Read one HTML page: title, publication date, main text and absolute links.

    The publication date comes from ``article:published_time``, then from the JSON-LD
    key ``datePublished``, then from the first ``<time datetime>``.
    """
    scan = _Scan()
    scan.feed(html_text)
    scan.close()
    published = to_date(scan.metas.get("article:published_time"))
    for block in scan.ld:
        if published:
            break
        try:
            published = to_date(_find_key(json.loads(block), "datePublished"))
        except json.JSONDecodeError:
            continue
    if not published:
        published = next((d for d in map(to_date, scan.times) if d), None)
    text = trafilatura.extract(
        html_text,
        url=base_url,
        output_format="txt",
        include_comments=False,
        include_tables=True,
        deduplicate=False,
        config=_CONFIG,
    )
    links = sorted(
        {
            urldefrag(urljoin(base_url, href))[0]
            for href in scan.hrefs
            if urlsplit(urljoin(base_url, href)).scheme in ("http", "https")
        }
    )
    return Page(
        title=scan.title or scan.metas.get("og:title", ""),
        published=published,
        text=text or "",
        links=tuple(links),
        closed=any(_PAYWALL.search(block) for block in scan.ld),
    )


def read_pdf(data: bytes) -> tuple[str, str]:
    """Return the title and the text of a PDF. Each page is one block of text.

    A file that cannot be read gives two empty strings.
    """
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
        title = str((reader.metadata.title if reader.metadata else "") or "")
        pages = [_SPACE.sub(" ", page.extract_text() or "").strip() for page in reader.pages]
    except Exception:  # noqa: BLE001 - a broken or locked PDF is a normal case
        return "", ""
    return title.strip(), "\n".join(page for page in pages if page)


def remove_boilerplate(texts: Mapping[str, str]) -> dict[str, str]:
    """Remove each block that occurs on 3 or more pages of one host.

    ``texts`` maps a doc id to the text of one page of one host. A block is one line.
    Two blocks are the same block when ``core.normalise`` gives the same string.
    """
    counts: Counter[str] = Counter()
    for text in texts.values():
        counts.update({core.normalise(line) for line in text.splitlines() if line.strip()})
    return {
        doc_id: "\n".join(
            line.strip()
            for line in text.splitlines()
            if line.strip() and counts[core.normalise(line)] < BOILERPLATE_PAGES
        )
        for doc_id, text in texts.items()
    }


def _words(text: str) -> int:
    return len(text.split())


def _an_plain(element: ET.Element) -> str:
    """Return the text of an Assemblée element without the italic stage directions."""
    parts = [element.text or ""]
    for child in element:
        if not child.tag.endswith("italique"):
            parts.append(_an_plain(child))
        parts.append(child.tail or "")
    return _SPACE.sub(" ", "".join(parts)).strip()


def an_sitting_day(xml: bytes) -> str | None:
    """Return the sitting date (``YYYY-MM-DD``) of an Assemblée nationale record."""
    match = re.search(rb"<dateSeance>(\d{4})(\d{2})(\d{2})", xml)
    return "-".join(part.decode() for part in match.groups()) if match else None


def an_speeches(xml: bytes, person_id: str) -> list[Speech]:
    """Return the speeches of one deputy in one Assemblée nationale record.

    A speech is the run of paragraphs of one speaker in one agenda point. Other speakers
    can interrupt it. A run ends when others say ``SPEECH_GAP_WORDS`` words or more.
    """
    root = ET.fromstring(xml)
    day = an_sitting_day(xml) or ""
    uid = root.findtext(f"{_AN_NS}uid") or ""
    found: list[Speech] = []
    for point in root.iter():
        title_node = point.find(f"{_AN_NS}texte")
        title = _an_plain(title_node) if title_node is not None else ""
        runs: list[tuple[str, list[str]]] = []
        gap = SPEECH_GAP_WORDS
        for para in point.findall(f"{_AN_NS}paragraphe"):
            speakers = para.find(f"{_AN_NS}orateurs")
            text_node = para.find(f"{_AN_NS}texte")
            text = _an_plain(text_node) if text_node is not None else ""
            if speakers is None or not len(speakers) or not text:
                continue
            if para.get("id_acteur") == person_id:
                if gap >= SPEECH_GAP_WORDS:
                    runs.append((para.get("id_syceron", ""), []))
                runs[-1][1].append(text)
                gap = 0
            else:
                gap += _words(text)
        found += [Speech(day, f"{uid}#p{first}", title, "\n".join(parts)) for first, parts in runs]
    return found


def senat_speeches(xml: bytes, day: str, matricule: str) -> list[Speech]:
    """Return the speeches of one senator in one Sénat record.

    Each ``cri:intervenant`` block is one speech. The name of the speaker and the stage
    directions in brackets are not part of the text.
    """
    text = xml.decode("iso-8859-1")
    found: list[Speech] = []
    for match in re.finditer(
        r"<cri:intervenant (?P<attrs>[^>]*)>(?P<body>.*?)</cri:intervenant>", text, re.DOTALL
    ):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', match["attrs"]))
        if attrs.get("mat", "").upper() != matricule.upper():
            continue
        paragraphs = []
        for para in re.findall(r"<p[ >].*?</p>", match["body"], re.DOTALL):
            para = re.sub(r"<cri:orateurnom>.*?</cri:orateurnom>", "", para, flags=re.DOTALL)
            para = re.sub(
                r"<cri:infoentreparentheses>.*?</cri:infoentreparentheses>",
                "",
                para,
                flags=re.DOTALL,
            )
            clean = _SPACE.sub(" ", html.unescape(_TAG.sub("", para)).replace("\xa0", " ")).strip()
            if clean:
                paragraphs.append(clean)
        if paragraphs:
            found.append(
                Speech(
                    day, f"d{day.replace('-', '')}/{attrs.get('id', '')}", "", "\n".join(paragraphs)
                )
            )
    return found


def pe_speech_text(fragment: str) -> str:
    """Return the text of an European Parliament XML fragment (the ``<p>`` blocks)."""
    root = ET.fromstring(fragment)
    blocks = (_SPACE.sub(" ", "".join(p.itertext())).strip() for p in root.iter("p"))
    return "\n".join(block for block in blocks if block)
