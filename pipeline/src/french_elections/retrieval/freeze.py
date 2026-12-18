"""Freeze of the document set (protocol v1, section 3.1) and the dates of section 2.

The functions of this module make ``documents.jsonl``, ``queries.jsonl`` and the page
texts in a run folder. Each stream has one entry point for each candidate:

- ``freeze_official`` (stream O), ``freeze_press`` (stream W), ``freeze_speeches`` (stream P)
- ``list_videos``, ``fetch_guest_captions`` and ``take_videos`` (stream V)
- ``import_owner_files`` (files that the owner saved by hand, as rows of stream O)
- ``finish_documents`` (clean the texts and write the files and ``programmes.json``)

Each function reads the network only through an injected ``fetch`` function or a
``runner`` function. A test gives it fixture bytes. ``PoliteFetcher`` is the real
``fetch``: it obeys robots.txt, waits between two requests and keeps a raw cache.

State on disk: ``parts/<stream>-<candidate>.json`` holds a finished part. A new start
skips the finished parts. The raw cache makes an unfinished part cheap to repeat.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import struct
import subprocess
import time
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from french_elections.config import DATA_DIR
from french_elections.ingestion.youtube import (
    CaptionNotFoundError,
    TranscriptSegment,
    fetch_ytdlp_captions,
)
from french_elections.retrieval import clean, core

USER_AGENT = "fe-retrieval/1.0 (research reader; obeys robots.txt)"
MIN_WAIT_SECONDS = 2.0
CACHE_DIR = DATA_DIR / "cache" / core.PROTOCOL
WALL_STATUSES = frozenset({401, 402, 403, 405, 429})
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS = 5
MAX_SITEMAP_FILES = 400
MAX_DISCOVERY_FETCHES = 300
OVER_LIMIT_ROWS = 300
MIN_OPEN_WORDS = 50
MAX_ROUNDS = 3
YOUTUBE_HOST = "www.youtube.com"

AN_ZIP = (
    "https://data.assemblee-nationale.fr/static/openData/repository/17/vp/syceronbrut/"
    "syseron.xml.zip"
)
AN_RECORD = "https://www.assemblee-nationale.fr/dyn/opendata"
SENAT_ZIP = "https://data.senat.fr/data/debats/cri.zip"
EP_API = "https://data.europarl.europa.eu/api/v2"
CDX_API = "https://web.archive.org/cdx/search/cdx"
CHAMBERS = {
    "an": "assemblee-nationale.fr",
    "senat": "senat.fr",
    "pe": "europarl.europa.eu",
}

PRIORITY_WORDS = ("programme", "projet", "propositions", "mesures", "priorites")
# Words of a path that mark a page type we remove. A word must be a whole path segment,
# or the start of one before "-", "_" or ".".
SKIP_WORDS = (
    # legal and privacy
    "mentions-legales", "mentions", "legal", "legales", "cgu", "cgv", "conditions-generales",
    "cookies", "confidentialite", "politique-de-confidentialite", "privacy", "rgpd",
    "donnees-personnelles", "protection-des-donnees", "plan-du-site", "accessibilite",
    # donation
    "don", "dons", "donation", "donations", "donner", "faire-un-don",
    # shop
    "boutique", "shop", "store", "panier", "cart", "checkout", "commande",
    # login
    "login", "logout", "wp-login", "wp-admin", "connexion", "mon-compte", "inscription",
    "register", "signin", "mot-de-passe", "espace-militant", "espace-adherent",
    # tag and author
    "tag", "tags", "etiquette", "mot-cle", "mots-cles", "auteur", "auteurs", "author",
    "authors",
    # local federation
    "federation", "federations", "fede", "circonscription", "circonscriptions", "comites",
)  # fmt: skip
PRESS_SKIP_WORDS = (
    "tag", "tags", "auteur", "auteurs", "author", "authors", "sujet", "sujets", "topic",
    "topics", "dossier", "dossiers", "personne", "personnes", "theme", "themes",
)  # fmt: skip
ASSET_SUFFIXES = (
    ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".ico", ".css", ".js", ".json", ".xml",
    ".rss", ".zip", ".mp3", ".mp4", ".webm", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
)  # fmt: skip
CHALLENGE = re.compile(
    rb"just a moment\.\.\.|cf-chl|captcha-delivery\.com|px-captcha"
    rb"|attention required! \| cloudflare|enable javascript and cookies to continue",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------------------
# Polite fetch
# ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Fetched:
    """Result of one fetch. ``code`` is ``OK`` or an access code (``A_robots``, ``A_wall``...)."""

    url: str
    status: int
    body: bytes
    code: str


class Fetch(Protocol):
    """A function that fetches a URL. ``byte_range`` is the value of a Range header."""

    def __call__(self, url: str, byte_range: str | None = None) -> Fetched: ...


class Throttle:
    """Keep at least ``wait`` seconds between two requests to one host."""

    def __init__(
        self,
        wait: float = MIN_WAIT_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.wait_seconds = wait
        self.clock = clock
        self.sleep = sleep
        self._last: dict[str, float] = {}

    def wait(self, host: str) -> None:
        """Sleep until a new request to ``host`` is allowed."""
        if host in self._last:
            gap = self.wait_seconds - (self.clock() - self._last[host])
            if gap > 0:
                self.sleep(gap)

    def mark(self, host: str) -> None:
        """Record the end of a request to ``host``."""
        self._last[host] = self.clock()


YOUTUBE_THROTTLE = Throttle()

Transport = Callable[[str, Mapping[str, str]], tuple[int, Mapping[str, str], bytes]]


def _httpx_transport(url: str, headers: Mapping[str, str]) -> tuple[int, Mapping[str, str], bytes]:
    # HTTP/2 when the host offers it: the AN open data host is very slow over HTTP/1.1.
    with httpx.Client(http2=True, timeout=30, follow_redirects=False) as client:
        response = client.get(url, headers=dict(headers))
    return (
        response.status_code,
        {k.lower(): v for k, v in response.headers.items()},
        response.content,
    )


def _classify(status: int, body: bytes) -> str:
    if status in (200, 206):
        return "A_wall" if CHALLENGE.search(body[:20000]) else "OK"
    if status in WALL_STATUSES:
        return "A_wall"
    if status in (404, 410):
        return "A_gone"
    return "A_error"


class PoliteFetcher:
    """A ``Fetch`` function that obeys robots.txt, waits and keeps a raw cache.

    It follows a redirect by hand, so robots.txt and the wait apply to each hop.
    It never tries to pass a wall: it gives the code ``A_wall`` and goes on.
    The cache holds answers with the code ``OK`` only.
    """

    def __init__(
        self,
        transport: Transport = _httpx_transport,
        cache_dir: Path = CACHE_DIR,
        throttle: Throttle | None = None,
    ) -> None:
        self.transport = transport
        self.cache_dir = cache_dir
        self.throttle = throttle or Throttle()
        self._robots: dict[str, RobotFileParser] = {}
        self._walled: set[str] = set()

    def __call__(self, url: str, byte_range: str | None = None) -> Fetched:
        return self._get(url, byte_range, check_robots=True)

    def _get(self, url: str, byte_range: str | None, *, check_robots: bool) -> Fetched:
        key = core.sha256_text(f"{url}|{byte_range or ''}")
        body_path, meta_path = self.cache_dir / f"{key}.bin", self.cache_dir / f"{key}.json"
        if body_path.exists() and meta_path.exists():
            meta = core.load_json(meta_path)
            return Fetched(meta["url"], meta["status"], body_path.read_bytes(), "OK")
        for _ in range(MAX_REDIRECTS + 1):
            if check_robots and not self._allowed(url):
                root = "{0.scheme}://{0.netloc}".format(urlsplit(url))
                return Fetched(url, 0, b"", "A_wall" if root in self._walled else "A_robots")
            status, headers, body = self._request(url, byte_range)
            location = headers.get("location")
            if status in REDIRECT_STATUSES and location:
                url = urljoin(url, location)
                continue
            break
        code = _classify(status, body)
        if code == "OK":
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            body_path.write_bytes(body)
            core.write_json(meta_path, {"url": url, "status": status})
        return Fetched(url, status, body, code)

    def _request(self, url: str, byte_range: str | None) -> tuple[int, Mapping[str, str], bytes]:
        headers = {"User-Agent": USER_AGENT, "Accept-Language": "fr,en;q=0.5"}
        if byte_range:
            headers.update({"Range": byte_range, "Accept-Encoding": "identity"})
        host = urlsplit(url).netloc.lower()
        self.throttle.wait(host)
        try:
            return self.transport(url, headers)
        except (httpx.HTTPError, OSError):
            return 0, {}, b""
        finally:
            self.throttle.mark(host)

    def _allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        root = f"{parts.scheme}://{parts.netloc}"
        if root not in self._robots:
            parser = RobotFileParser()
            got = self._get(f"{root}/robots.txt", None, check_robots=False)
            if got.code == "OK":
                parser.parse(got.body.decode("utf-8", "replace").splitlines())
            elif got.status in (404, 410):
                parser.allow_all = True
            else:
                parser.disallow_all = True
                if got.code == "A_wall" and CHALLENGE.search(got.body[:20000]):
                    self._walled.add(root)  # a bot check, not a robots.txt rule
            self._robots[root] = parser
        return self._robots[root].can_fetch(USER_AGENT, url)


# ---------------------------------------------------------------------------------------
# Run state, rows and queries
# ---------------------------------------------------------------------------------------


@dataclass
class _Ctx:
    """What one entry point needs while it works on one candidate."""

    run_dir: Path
    run_id: str
    t0: datetime
    seed: str
    fetch: Fetch
    candidate: dict[str, Any]
    stream: str
    queries: list[dict[str, Any]] = field(default_factory=list)
    complete: bool = True

    @property
    def t0_day(self) -> date:
        return self.t0.astimezone(core.PARIS).date()

    def query(self, outlet: str, tool: str, query: str, n_results: int, http_code: int) -> None:
        """Add one line for ``queries.jsonl``."""
        self.queries.append(
            {
                **core.log_fields(self.run_id, "script"),
                "candidate_id": self.candidate["id"],
                "stream": self.stream,
                "outlet": outlet,
                "tool": tool,
                "query": query,
                "n_results": n_results,
                "http_code": http_code,
            }
        )


def _ctx(run_dir: Path, seed: str, fetch: Fetch, candidate: dict[str, Any], stream: str) -> _Ctx:
    info = core.load_json(run_dir / "run.json")
    return _Ctx(
        run_dir,
        info.get("run_id", run_dir.name),
        datetime.fromisoformat(info["t0"]),
        seed,
        fetch,
        candidate,
        stream,
    )


def _write_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    core.write_json(temp, value)
    temp.replace(path)


def _part(ctx: _Ctx, name: str, build: Callable[[], list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Return the rows of a finished part. Build and save the part if it is new.

    A build can set ``ctx.complete`` to false (a wall stopped it). Then the part is not saved,
    and the next call builds it again from the cache on disk.
    """
    path = ctx.run_dir / "parts" / f"{name}.json"
    if path.exists():
        return core.load_json(path)["documents"]
    rows = build()
    if ctx.complete:
        _write_atomic(path, {"documents": rows, "queries": ctx.queries})
    return rows


def doc_id_for(url: str) -> str:
    """Return the doc id of a URL: ``d-`` and 16 hex characters."""
    return "d-" + core.sha256_text(url)[:16]


def _doc(ctx: _Ctx, group: str, outlet: str, url: str, kind: str, **fields: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "doc_id": doc_id_for(url),
        "candidate_id": ctx.candidate["id"],
        "stream": ctx.stream,
        "group": group,
        "outlet": outlet,
        "url": url,
        "title": "",
        "date": None,
        "date_basis": None,
        "date_estimated": False,
        "type": kind,
        "rank": None,
        "taken": False,
        "code": "OK",
        "text_sha256": None,
        "words": 0,
    }
    row.update(fields)
    return row


def _store(run_dir: Path, doc_id: str, text: str, *, raw: bool) -> None:
    """Write a text. Raw page text goes in ``text/raw/`` until ``finish_documents`` cleans it."""
    path = run_dir / "text" / ("raw" if raw else "") / f"{doc_id}.txt"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------------------
# Pages: sitemaps, paths, order, caps
# ---------------------------------------------------------------------------------------


def _word_regex(words: Iterable[str]) -> re.Pattern[str]:
    return re.compile(r"(?:^|/)(?:" + "|".join(map(re.escape, words)) + r")(?=$|[/?#._-])")


_SKIP = _word_regex(SKIP_WORDS)
_PRESS_SKIP = _word_regex(PRESS_SKIP_WORDS)


def _bare_host(netloc: str) -> str:
    return netloc.lower().removeprefix("www.")


def on_host(url: str, host: str) -> bool:
    """Tell if a URL belongs to a host. ``www.`` does not count."""
    return _bare_host(urlsplit(url).netloc) == _bare_host(host)


def _is_pdf(url: str) -> bool:
    return urlsplit(url).path.lower().endswith(".pdf")


_PROGRAMME_PATH = re.compile(r"(?:^|/)programme(?=$|[/?#._-])")


def _named_programme(url: str, title: str = "") -> bool:
    """Tell if a path has a segment that starts with ``programme``. A PDF title can say it too."""
    path = core.normalise(urlsplit(url).path)
    return bool(_PROGRAMME_PATH.search(path)) or (
        _is_pdf(url) and "programme" in core.normalise(title)
    )


def programme_kind(url: str, title: str = "") -> str | None:
    """Return ``current`` or ``old`` for a document that is named like a programme, else ``None``.

    The 2022 rule decides ``old`` (see ``old_programme``).
    """
    if not _named_programme(url, title):
        return None
    return "old" if old_programme(urlsplit(url).path, title) else "current"


def keep_official_url(url: str, host: str) -> bool:
    """Tell if a URL of an official host can be a page of stream O."""
    path = urlsplit(url).path.lower()
    return (
        on_host(url, host)
        and not (path.endswith(ASSET_SUFFIXES) and not _is_pdf(url))
        and not _SKIP.search(path)
    )


def _decode(body: bytes) -> bytes:
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def read_sitemaps(
    fetch: Fetch, starts: Sequence[str], prune_before: date | None = None
) -> tuple[dict[str, str | None], int]:
    """Read sitemaps and sitemap indexes (also ``.gz``). Return ``{url: lastmod}`` and a status.

    With ``prune_before`` the reader skips a child sitemap or a URL that its ``lastmod``
    puts before that date, and a child sitemap whose address holds an earlier year.
    The ``lastmod`` is for this skip and for the order of pages. It is never a date.
    """
    urls: dict[str, str | None] = {}
    queue, seen, first_status = list(starts), set(), 0
    while queue and len(seen) < MAX_SITEMAP_FILES:
        link = queue.pop(0)
        if link in seen:
            continue
        seen.add(link)
        got = fetch(link)
        first_status = first_status or got.status
        if got.code != "OK":
            continue
        try:
            root = ET.fromstring(_decode(got.body))
        except (ET.ParseError, OSError, EOFError):
            continue
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag not in ("sitemap", "url"):
                continue
            fields = {child.tag.rsplit("}", 1)[-1]: (child.text or "").strip() for child in node}
            loc, lastmod = fields.get("loc"), fields.get("lastmod") or None
            if not loc:
                continue
            day = clean.to_date(lastmod)
            if prune_before and day and day < prune_before:
                continue
            if tag == "sitemap":
                year = re.search(r"(?<!\d)(20\d\d)(?!\d)", loc)
                if not (prune_before and year and int(year.group(1)) < prune_before.year):
                    queue.append(loc)
            else:
                urls[loc] = lastmod
    return urls, first_status


def split_cap(cap: int, supplies: Sequence[int]) -> list[int]:
    """Share ``cap`` places in equal parts. A host with less supply gives its free places away."""
    given = [0] * len(supplies)
    open_hosts = [i for i, supply in enumerate(supplies) if supply > 0]
    left = cap
    while left > 0 and open_hosts:
        share = max(left // len(open_hosts), 1)
        for i in list(open_hosts):
            step = min(share, supplies[i] - given[i], left)
            given[i] += step
            left -= step
            if given[i] >= supplies[i]:
                open_hosts.remove(i)
    return given


def rank_pages(pool: Mapping[str, str | None], seed: str) -> list[str]:
    """Order the pages of one host.

    A PDF with a priority word in its path comes first. Then come the other priority paths,
    then the newest pages, then the seeded order.
    """

    def key(url: str) -> tuple[bool, bool, bool, int, str]:
        path = core.normalise(urlsplit(url).path)
        day = clean.to_date(pool[url])
        priority = any(word in path for word in PRIORITY_WORDS)
        return (
            not (priority and _is_pdf(url)),
            not priority,
            day is None,
            -day.toordinal() if day else 0,
            core.order_key(seed, url),
        )

    return sorted(pool, key=key)


def _home_links(fetch: Fetch, host: str) -> tuple[dict[str, str | None], int]:
    """Read the links of the home page to a depth of 2."""
    root = f"https://{host}/"
    found: dict[str, str | None] = {}
    frontier, status = [root], 0
    for depth in range(2):
        following: set[str] = set()
        for url in frontier[:MAX_DISCOVERY_FETCHES]:
            got = fetch(url)
            status = status or got.status
            if got.code != "OK":
                continue
            page = clean.read_html(got.body.decode("utf-8", "replace"), got.url)
            following.update(
                link
                for link in page.links
                if keep_official_url(link, host) and link not in found and link != root
            )
        found.update(dict.fromkeys(sorted(following)))
        frontier = sorted(link for link in following if not _is_pdf(link)) if depth == 0 else []
    return found, status


def _discover(ctx: _Ctx, host: str) -> dict[str, str | None]:
    """Find the pages of one official host: sitemap first, else the links of the home page."""
    root = f"https://{host}/"
    robots = ctx.fetch(root + "robots.txt")
    declared = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", robots.body.decode("utf-8", "replace"))
    starts = declared or [root + "sitemap.xml", root + "sitemap_index.xml"]
    urls, status = read_sitemaps(ctx.fetch, starts)
    tool = "sitemap"
    if not urls:
        urls, status = _home_links(ctx.fetch, host)
        tool, starts = "home_links", [root]
    ctx.query(host, tool, starts[0], len(urls), status)
    if not urls:
        urls = {root: None}  # the home page gives the access code (for example A_wall)
    return {url: mod for url, mod in urls.items() if keep_official_url(url, host)}


# ---------------------------------------------------------------------------------------
# Dates (protocol section 2)
# ---------------------------------------------------------------------------------------

_OLD_YEAR = re.compile(r"(?<!\d)(?:19\d\d|20[01]\d|202[0-2])(?!\d)")
_LATER_YEAR = re.compile(r"(?<!\d)20(?:2[3-9]|[3-9]\d)(?!\d)")


def old_programme(*texts: str) -> bool:
    """Tell if a title or a path names a programme or an election of 2022 or earlier.

    A later year in the same text (for example ``2022-2027``) cancels the rule.
    """
    text = core.normalise(" ".join(texts))
    return (
        ("programme" in text or "presidentielle" in text)
        and bool(_OLD_YEAR.search(text))
        and not _LATER_YEAR.search(text)
    )


def _first_capture(ctx: _Ctx, url: str) -> date | None:
    """Return the day of the first Wayback capture of a URL. One request."""
    query = (
        f"{CDX_API}?url={quote(url, safe='')}"
        "&output=json&limit=1&fl=timestamp&filter=statuscode:200"
    )
    got = ctx.fetch(query)
    captures: list[Any] = []
    if got.code == "OK":
        try:
            captures = json.loads(got.body)[1:]
        except json.JSONDecodeError:
            captures = []
    ctx.query("web.archive.org", "open_data", url, len(captures), got.status)
    if not captures:
        return None
    stamp = str(captures[0][0])
    return clean.to_date(f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}")


def official_date(ctx: _Ctx, url: str, published: date | None) -> tuple[date, str, bool]:
    """Return ``(day, basis, estimated)`` for a page or a PDF of stream O.

    A page with a date keeps it. Without a date, the first Wayback capture gives the day.
    Without a capture, the day is T0. A capture before the window gives the first day of
    the window.
    """
    if published:
        return published, "published", False
    capture = _first_capture(ctx, url)
    if capture is None:
        return ctx.t0_day, "t0", True
    if capture < core.WINDOW_START:
        return core.WINDOW_START, "window_start", True
    return capture, "wayback", True


# ---------------------------------------------------------------------------------------
# Read one page or PDF
# ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Read:
    code: str
    title: str = ""
    kind: str = "page"
    text: str = ""
    day: date | None = None
    links: tuple[str, ...] = ()
    raw: bytes = b""


def _parse(url: str, body: bytes, kind: str) -> _Read:
    """Read the title, text, publication date and links of a page or a PDF that we have."""
    closed, day, links = False, None, ()
    if kind == "pdf" or body[:5] == b"%PDF-":
        kind = "pdf"
        title, text = clean.read_pdf(body)
    elif kind == "text":
        kind = "page"  # the row type stays "page": the text came from a page
        page = clean.read_text(body.decode("utf-8", "replace"))
        title, text, day = page.title, page.text, page.published
    else:
        page = clean.read_html(body.decode("utf-8", "replace"), url)
        title, text, day, links, closed = (
            page.title,
            page.text,
            page.published,
            page.links,
            page.closed,
        )
    if closed and len(text.split()) < MIN_OPEN_WORDS:
        return _Read("A_paywall", title, kind)
    if not text.strip():
        return _Read("D_type", title, kind)
    return _Read("OK", title, kind, text, day, links, body if kind == "pdf" else b"")


def _read(fetch: Fetch, url: str) -> _Read:
    """Fetch one URL and read its title, text, publication date and links."""
    got = fetch(url)
    kind = "pdf" if _is_pdf(url) else "page"
    if got.code != "OK":
        return _Read(got.code, kind=kind)
    return _parse(got.url, got.body, kind)


# ---------------------------------------------------------------------------------------
# Stream O
# ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Got:
    fields: dict[str, Any]
    text: str
    links: tuple[str, ...]
    raw: bytes = b""


def _official_fields(ctx: _Ctx, url: str, read: _Read) -> _Got:
    """Apply the rules of stream O (old programme, dates, window) to a page that we read."""
    fields: dict[str, Any] = {"code": read.code, "title": read.title, "type": read.kind}
    if read.code != "OK":
        return _Got(fields, "", ())
    if old_programme(read.title):
        return _Got({**fields, "code": "D_out_of_window"}, "", ())
    day, basis, estimated = official_date(ctx, url, read.day)
    if day > ctx.t0_day:
        fields["code"] = "D_out_of_window"
    fields.update(date=day.isoformat(), date_basis=basis, date_estimated=estimated)
    return _Got(fields, read.text, read.links, read.raw)


def _official_got(ctx: _Ctx, url: str) -> _Got:
    if old_programme(urlsplit(url).path):
        return _Got({"code": "D_out_of_window", "type": "pdf" if _is_pdf(url) else "page"}, "", ())
    return _official_fields(ctx, url, _read(ctx.fetch, url))


def _store_file(run_dir: Path, doc_id: str, raw: bytes, suffix: str) -> str:
    """Keep a raw file in ``files/`` and return its SHA-256."""
    path = run_dir / "files" / f"{doc_id}{suffix}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _programme_pool_host(link: str, hosts: Sequence[str], from_host: str) -> str | None:
    """Return the host whose pool gets a link of a page, or ``None``.

    A PDF or a page named like a programme on an official host goes to the pool of that host.
    A PDF named like a programme on another host (a file host) goes to the pool of the
    official host whose page links it.
    """
    for host in hosts:
        if on_host(link, host):
            keep = keep_official_url(link, host) and (_is_pdf(link) or _named_programme(link))
            return host if keep else None
    return from_host if _is_pdf(link) and _named_programme(link) else None


def freeze_official(
    frame: Mapping[str, Any], candidate: dict[str, Any], seed: str, run_dir: Path, fetch: Fetch
) -> list[dict[str, Any]]:
    """Freeze stream O for one candidate and return its document rows.

    Each official host gets an equal part of the page cap. A host with less supply gives
    its free places to the other host. A PDF linked from a page counts as one page.
    """
    ctx = _ctx(run_dir, seed, fetch, candidate, "O")
    cap = frame["streams"]["O"]["page_cap_per_candidate"]
    hosts = list(candidate["official_hosts"])

    def plan(
        pool: Mapping[str, Mapping[str, str | None]],
    ) -> tuple[dict[str, list[str]], dict[str, int]]:
        ranked = {host: rank_pages(pool[host], seed) for host in hosts}
        parts = split_cap(cap, [len(ranked[host]) for host in hosts])
        return ranked, dict(zip(hosts, parts, strict=True))

    def build() -> list[dict[str, Any]]:
        pool = {host: _discover(ctx, host) for host in hosts}
        got: dict[str, _Got] = {}
        for _ in range(MAX_ROUNDS):
            ranked, share = plan(pool)
            added = False
            for host in hosts:
                done = 0
                for url in ranked[host]:
                    if done >= share[host]:
                        break
                    got[url] = got.get(url) or _official_got(ctx, url)
                    done += got[url].fields["code"] == "OK"
                    for link in got[url].links:
                        target = _programme_pool_host(link, hosts, host)
                        if target and link not in pool[target]:
                            pool[target][link], added = None, True
            if not added:
                break
        ranked, share = plan(pool)
        rows = []
        for host in hosts:
            done = 0
            for rank, url in enumerate(ranked[host], 1):
                if url in got:
                    fields = dict(got[url].fields)
                    if fields["code"] == "OK" and done >= share[host]:
                        fields["code"] = "D_over_limit"
                    elif fields["code"] == "OK":
                        done += 1
                        fields["taken"] = True
                        _store(run_dir, doc_id_for(url), got[url].text, raw=True)
                        if got[url].raw:
                            fields["file_sha256"] = _store_file(
                                run_dir, doc_id_for(url), got[url].raw, ".pdf"
                            )
                elif rank <= share[host] + OVER_LIMIT_ROWS:
                    fields = {"code": "D_over_limit", "type": "pdf" if _is_pdf(url) else "page"}
                else:
                    continue
                role = candidate.get("host_roles", {}).get(host)
                kind = fields.pop("type")
                rows.append(
                    _doc(
                        ctx,
                        host,
                        host,
                        url,
                        kind,
                        rank=rank,
                        host_role=role,
                        **{
                            "programme": programme_kind(url, fields.get("title", "")),
                            "file_sha256": None,
                            "owner_assisted": False,
                            **fields,
                        },
                    )
                )
        return rows

    return _part(ctx, f"O-{candidate['id']}", build)


# ---------------------------------------------------------------------------------------
# Stream W
# ---------------------------------------------------------------------------------------


def _press_fields(ctx: _Ctx, read: _Read) -> dict[str, Any]:
    """Row fields of a press page. It needs a publication date in the window."""
    fields: dict[str, Any] = {"code": read.code, "title": read.title, "type": read.kind}
    if read.code == "OK":
        if read.day is None:
            fields["code"] = "D_no_date"
        else:
            fields.update(date=read.day.isoformat(), date_basis="published")
            if not core.WINDOW_START <= read.day <= ctx.t0_day:
                fields["code"] = "D_out_of_window"
    return fields


def freeze_press(
    frame: Mapping[str, Any], candidate: dict[str, Any], seed: str, run_dir: Path, fetch: Fetch
) -> list[dict[str, Any]]:
    """Freeze stream W for one candidate and return its document rows.

    A page is kept when its path holds the ``slug_key`` and it is no tag, author or topic
    page. A page needs a publication date in the window. In each group, the newest 5 pages
    come first, then 5 pages in the seeded order.
    """
    ctx = _ctx(run_dir, seed, fetch, candidate, "W")
    spec = frame["streams"]["W"]
    slug = re.compile(r"(?<![a-z0-9])" + re.escape(candidate["slug_key"]) + r"(?![a-z0-9])")

    def build() -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        texts: dict[str, str] = {}
        eligible: dict[str, list[dict[str, Any]]] = {}
        for entry in spec["hosts"]:
            host, group = entry["host"], entry["group"]
            urls, status = read_sitemaps(fetch, [entry["sitemap"]], core.WINDOW_START)
            matches = sorted(
                url
                for url in urls
                if on_host(url, host)
                and slug.search(urlsplit(url).path.lower())
                and not _PRESS_SKIP.search(urlsplit(url).path.lower())
            )
            ctx.query(host, "sitemap", entry["sitemap"], len(matches), status)
            for url in matches:
                read = _read(fetch, url)
                fields = _press_fields(ctx, read)
                row = _doc(ctx, group, host, url, fields.pop("type"), **fields)
                rows.append(row)
                if row["code"] == "OK":
                    eligible.setdefault(group, []).append(row)
                    texts[row["doc_id"]] = read.text
        for group_rows in eligible.values():
            for rank, row in enumerate(_newest_then_seeded(group_rows, seed, spec), 1):
                row["rank"] = rank
                if rank <= spec["cap_per_candidate_and_group"]:
                    row["taken"] = True
                    _store(run_dir, row["doc_id"], texts[row["doc_id"]], raw=True)
                else:
                    row["code"] = "D_over_limit"
        return sorted(rows, key=lambda r: (r["group"], r["url"]))

    return _part(ctx, f"W-{candidate['id']}", build)


def _newest_then_seeded(
    rows: list[dict[str, Any]], seed: str, spec: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """Order rows: the newest ones first, then the others by ``core.order_key`` on the doc id."""
    by_date = sorted(rows, key=lambda r: (r["date"], r["doc_id"]), reverse=True)
    rest = sorted(by_date[spec["newest"] :], key=lambda r: core.order_key(seed, r["doc_id"]))
    return by_date[: spec["newest"]] + rest


# ---------------------------------------------------------------------------------------
# Stream V
# ---------------------------------------------------------------------------------------

Runner = Callable[[list[str]], tuple[str, str]]
WALL_TEXT = re.compile(r"http error 429|too many requests|not a bot|captcha", re.IGNORECASE)
BACKOFF_SECONDS = 120.0
YT_FRENCH = ["--extractor-args", "youtube:lang=fr"]  # French titles, not machine translations


def run_ytdlp(args: list[str]) -> tuple[str, str]:
    """Run ``yt-dlp`` with a timeout. Return its output and its error text.

    The function keeps 2 seconds between two calls. After a time-out it returns empty texts.
    """
    YOUTUBE_THROTTLE.wait(YOUTUBE_HOST)
    try:
        done = subprocess.run(["yt-dlp", *args], capture_output=True, text=True, timeout=180)
        return done.stdout, done.stderr
    except (subprocess.TimeoutExpired, OSError):
        return "", ""
    finally:
        YOUTUBE_THROTTLE.mark(YOUTUBE_HOST)


def _ytdlp(runner: Runner, args: list[str], cache_dir: Path) -> tuple[dict[str, Any] | None, bool]:
    """Run ``yt-dlp`` through the cache. Return the JSON (or ``None``) and a wall flag.

    The wall flag is true when the error text shows an HTTP 429 or a bot check.
    Only a good answer goes in the cache, so a later call tries a failed call again.
    """
    path = cache_dir / "yt" / f"{core.sha256_text(chr(0).join(args))}.json"
    cached = path.exists()
    out, err = (path.read_text(encoding="utf-8"), "") if cached else runner(args)
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        data = None
    if data is None:  # yt-dlp prints "null" when it fails: never cache it, look for a wall
        return None, bool(WALL_TEXT.search(err))
    if not cached:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(out, encoding="utf-8")
    return (data if isinstance(data, dict) else None), False


def _watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def _caption_lang(info: Mapping[str, Any]) -> str | None:
    """Return ``fr`` for a manual French track, ``fr-auto`` for an automatic one, else ``None``."""
    if any(str(key).lower().startswith("fr") for key in info.get("subtitles") or {}):
        return "fr"
    spoken = str(info.get("language") or "fr").lower()
    auto = info.get("automatic_captions") or {}
    if spoken.startswith("fr") and any(str(key).lower().startswith("fr") for key in auto):
        return "fr-auto"
    return None


def list_videos(
    frame: Mapping[str, Any],
    candidate: dict[str, Any],
    seed: str,
    run_dir: Path,
    runner: Runner = run_ytdlp,
    cache_dir: Path = CACHE_DIR,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    """Search the channels for one candidate and read the metadata of each long video.

    A video stays when it lasts 600 seconds or more and its normalised title holds the
    ``title_key``. The result goes to ``state/V-list-<candidate>.json``. A video with an
    upload date in the window and a French caption track gets the code ``OK``. These videos
    also go to the guest check input (see ``write_guest_candidates``).

    On an HTTP 429 or a bot check the function logs ``A_wall`` for the channel, waits
    ``BACKOFF_SECONDS`` and stops that channel. The state file then has ``complete: false``.
    A new call reads the good answers from the cache and tries the failed calls again.
    """
    path = run_dir / "state" / f"V-list-{candidate['id']}.json"
    if path.exists() and core.load_json(path)["complete"]:
        return core.load_json(path)["documents"]
    ctx = _ctx(run_dir, seed, _no_fetch, candidate, "V")
    spec = frame["streams"]["V"]
    key = core.normalise(candidate["title_key"])
    rows: dict[str, dict[str, Any]] = {}
    guest_input: list[dict[str, Any]] = []
    for group in spec["groups"]:
        for channel in group["channels"]:
            handle = channel["handle"]
            search = f"https://www.youtube.com/@{handle}/search?query={quote(candidate['name'])}"
            args = [
                "--flat-playlist",
                "-J",
                "--playlist-end",
                str(spec["playlist_end"]),
                *YT_FRENCH,
                search,
            ]
            data, walled = _ytdlp(runner, args, cache_dir)
            entries = [e for e in (data or {}).get("entries") or [] if e and e.get("id")]
            ctx.query(handle, "yt_channel_search", search, len(entries), _http_code(data, walled))
            if walled:
                ctx.complete = False
                wall = _doc(ctx, group["group"], handle, search, "page", code="A_wall")
                rows[wall["doc_id"]] = wall
                sleep(BACKOFF_SECONDS)
                continue
            kept = sorted(
                (
                    e
                    for e in entries
                    if (e.get("duration") or 0) >= spec["min_seconds"]
                    and key in core.normalise(e.get("title") or "")
                ),
                key=lambda e: e["id"],
            )
            for entry in kept:
                url = _watch_url(entry["id"])
                info, walled = _ytdlp(runner, ["-J", "--no-playlist", *YT_FRENCH, url], cache_dir)
                ctx.query(handle, "yt_metadata", url, 1 if info else 0, _http_code(info, walled))
                if walled:
                    ctx.complete = False
                    row = _doc(ctx, group["group"], handle, url, "video", code="A_wall")
                    row.update(video_id=entry["id"], duration=0, caption_lang=None)
                    rows[row["doc_id"]] = row
                    sleep(BACKOFF_SECONDS)
                    break
                row = _video_row(ctx, group["group"], handle, entry, info, guest_input)
                rows.setdefault(row["doc_id"], row)
    ordered = sorted(rows.values(), key=lambda r: (r["group"], r["outlet"], r["url"]))
    _write_atomic(
        path,
        {
            "complete": ctx.complete,
            "documents": ordered,
            "queries": ctx.queries,
            "guest_input": guest_input,
        },
    )
    return ordered


def _no_fetch(url: str, byte_range: str | None = None) -> Fetched:
    return Fetched(url, 0, b"", "A_error")


def _http_code(data: object, walled: bool) -> int:
    return 429 if walled else (200 if data else 0)


def _video_row(
    ctx: _Ctx,
    group: str,
    handle: str,
    entry: Mapping[str, Any],
    info: Mapping[str, Any] | None,
    guest_input: list[dict[str, Any]],
    min_seconds: int = 0,
) -> dict[str, Any]:
    url = _watch_url(entry["id"])
    info = info or {}
    stamp = str(info.get("upload_date") or "")
    day = clean.to_date(f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}") if len(stamp) == 8 else None
    lang = _caption_lang(info)
    code = "OK"
    if not info:
        code = "A_error"
    elif day is None:
        code = "D_no_date"
    elif not core.WINDOW_START <= day <= ctx.t0_day:
        code = "D_out_of_window"
    elif lang is None:
        code = "V_no_captions"
    elif int(entry.get("duration") or 0) < min_seconds:
        code = "D_type"
    row = _doc(
        ctx, group, handle, url, "video",
        title=info.get("title") or entry.get("title") or "",
        date=day.isoformat() if day else None,
        date_basis="upload" if day else None,
        code=code,
        video_id=entry["id"],
        duration=int(entry.get("duration") or 0),
        caption_lang=lang,
    )  # fmt: skip
    if code == "OK":
        guest_input.append(
            {
                "doc_id": row["doc_id"], "candidate_id": ctx.candidate["id"], "group": group,
                "outlet": handle, "video_id": entry["id"], "url": url, "title": row["title"],
                "description": info.get("description") or "", "date": row["date"],
                "duration": row["duration"], "caption_lang": lang,
            }
        )  # fmt: skip
    return row


def write_guest_candidates(run_dir: Path) -> str:
    """Write ``guest_candidates.jsonl``, the input of the guest check (P2). Return its SHA-256."""
    rows: list[dict[str, Any]] = []
    for path in sorted((run_dir / "state").glob("V-list-*.json")):
        state = core.load_json(path)
        if not state["complete"]:
            raise ValueError(f"{path.name} is not complete: a wall stopped the listing")
        rows += state["guest_input"]
    rows.sort(key=lambda r: (r["candidate_id"], r["group"], r["video_id"]))
    return core.write_jsonl(run_dir / "guest_candidates.jsonl", rows)


def fetch_polite_captions(url: str) -> list[TranscriptSegment]:
    YOUTUBE_THROTTLE.wait(YOUTUBE_HOST)
    try:
        return fetch_ytdlp_captions(url, "fr")
    finally:
        YOUTUBE_THROTTLE.mark(YOUTUBE_HOST)


def fetch_captions(
    row: Mapping[str, Any],
    run_dir: Path,
    captions: Callable[[str], list[TranscriptSegment]] = fetch_polite_captions,
) -> list[list[Any]]:
    """Return the caption segments ``[[start, end, text], ...]`` of a video and store them.

    ``text/<doc_id>.json`` holds the segments. ``text/<doc_id>.txt`` holds the same text
    joined with one space. A stored file is not downloaded again.
    """
    base = run_dir / "text" / row["doc_id"]
    if base.with_suffix(".json").exists():
        return json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    segments = [[s.start_sec, s.end_sec, s.text] for s in captions(row["url"])]
    base.parent.mkdir(parents=True, exist_ok=True)
    base.with_suffix(".json").write_text(core.canonical_json(segments) + "\n", encoding="utf-8")
    base.with_suffix(".txt").write_text(" ".join(s[2] for s in segments), encoding="utf-8")
    return segments


def fetch_guest_captions(
    run_dir: Path,
    candidate_ids: Collection[str] = (),
    captions: Callable[[str], list[TranscriptSegment]] = fetch_polite_captions,
    sleep: Callable[[float], None] = time.sleep,
    doc_ids: Collection[str] = (),
) -> dict[str, int]:
    """Download the captions of the guest candidates before the guest check (P2).

    The guest check needs the first 300 words of the captions. This function reads
    ``guest_candidates.jsonl`` and stores the captions of each video with ``fetch_captions``.
    It uses the same pacing as ``take_videos``. A stored file is not downloaded again,
    so ``take_videos`` reuses it. ``candidate_ids`` limits the work to some candidates.
    ``doc_ids`` limits the work to some videos (the queue of ``guest_queue``).
    A video without captions stays without files: the guest check gets an empty text.
    On an HTTP 429 or a bot check the function waits and stops. Then ``walled`` is 1.
    Return the counts ``downloaded``, ``stored``, ``failed`` and ``walled``.
    """
    counts = {"downloaded": 0, "stored": 0, "failed": 0, "walled": 0}
    for row in core.read_jsonl(run_dir / "guest_candidates.jsonl"):
        if candidate_ids and row["candidate_id"] not in candidate_ids:
            continue
        if doc_ids and row["doc_id"] not in doc_ids:
            continue
        if (run_dir / "text" / f"{row['doc_id']}.json").exists():
            counts["stored"] += 1
            continue
        try:
            fetch_captions(row, run_dir, captions)
            counts["downloaded"] += 1
        except CaptionNotFoundError:
            counts["failed"] += 1
        except Exception as error:  # noqa: BLE001 - yt-dlp and httpx raise many types
            if WALL_TEXT.search(str(error)):
                counts["walled"] = 1
                sleep(BACKOFF_SECONDS)
                break
            counts["failed"] += 1
    return counts


def _guest_walk(
    rows: Sequence[dict[str, Any]],
    decisions: Mapping[str, str],
    seed: str,
    spec: Mapping[str, Any],
    has_text: Callable[[str], bool],
) -> list[dict[str, Any]]:
    """Return the undecided rows of one group that the selection of ``take_videos`` can reach.

    The walk is the walk of ``take_videos``: the newest guests first, then the seeded order,
    up to the cap. An undecided row counts as a guest with captions. A decided guest counts
    only if its captions are stored. So the walk can reach more rows, never fewer.
    """
    ok = [r for r in rows if decisions.get(r["doc_id"], "guest") == "guest"]
    by_date = sorted(ok, key=lambda r: (r["date"], r["video_id"]), reverse=True)
    rest = sorted(by_date[spec["newest"] :], key=lambda r: core.order_key(seed, r["video_id"]))
    reached: list[dict[str, Any]] = []
    taken = 0
    for row in by_date[: spec["newest"]] + rest:
        if taken >= spec["cap_per_candidate_and_group"]:
            break
        undecided = row["doc_id"] not in decisions
        if undecided:
            reached.append(row)
        if undecided or has_text(row["doc_id"]):
            taken += 1
    return reached


def guest_queue(
    frame: Mapping[str, Any],
    candidate_ids: Sequence[str],
    seed: str,
    run_dir: Path,
    decisions: Mapping[str, str],
) -> list[str]:
    """Return the videos that need a guest decision before ``take_videos`` can run.

    The selection of stream V takes at most 8 guest videos in each group. Only the videos
    that the walk of the selection reaches need a decision. Call this function again after
    each round of guest checks, until it returns an empty list. The taken set is the same
    as with a decision for every video, because the seeded order is a sort by
    ``sha256(seed + video_id)``: it does not depend on the other videos.
    """
    spec = frame["streams"]["V"]

    def has_text(doc_id: str) -> bool:
        return (run_dir / "text" / f"{doc_id}.json").exists()

    queue: list[str] = []
    for candidate_id in candidate_ids:
        state = core.load_json(run_dir / "state" / f"V-list-{candidate_id}.json")
        rows = [r for r in state["documents"] if r["code"] == "OK"]
        for group in sorted({r["group"] for r in rows}):
            in_group = [r for r in rows if r["group"] == group]
            queue += [r["doc_id"] for r in _guest_walk(in_group, decisions, seed, spec, has_text)]
    return sorted(queue)


def _cannot_be_reached(
    row: Mapping[str, Any],
    by_date: Sequence[Mapping[str, Any]],
    last: Mapping[str, Any] | None,
    seed: str,
    newest: int,
) -> bool:
    """Say if an undecided video cannot change the taken set, even as a guest."""
    if len(by_date) < newest or last is None:
        return False
    edge = by_date[newest - 1]
    if (row["date"], row["video_id"]) > (edge["date"], edge["video_id"]):
        return False  # it would be one of the newest guests
    if any(last is r for r in by_date[:newest]):
        return True
    return core.order_key(seed, row["video_id"]) > core.order_key(seed, last["video_id"])


CLOSED_FILE = "captions_closed.json"


def close_captions(run_dir: Path, closed_at_utc: str, reason: str) -> str:
    """Stop all caption downloads of the run. Write ``captions_closed.json`` and lock it.

    After this step ``take_videos`` downloads nothing. A video without stored captions
    gets ``A_wall`` and gives its place to the next video. Use it only when the caption
    source refuses all calls (HTTP 429) and the owner chose not to wait. Return the hash.
    """
    core.write_json(run_dir / CLOSED_FILE, {"closed_at_utc": closed_at_utc, "reason": reason})
    return core.lock(run_dir, CLOSED_FILE)


def take_videos(
    frame: Mapping[str, Any],
    candidate: dict[str, Any],
    seed: str,
    run_dir: Path,
    captions: Callable[[str], list[TranscriptSegment]] = fetch_polite_captions,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    """Take the videos of one candidate after the guest check and download their captions.

    In each group, the 4 newest guest videos come first. Then 4 more come in the order of
    ``core.seeded_order``. A video whose captions fail gives its place to the next video.
    On an HTTP 429 or a bot check the function logs ``A_wall``, waits, and stops that group.
    The part is then not saved. A new call keeps the stored captions and goes on.
    A video without a guest decision gets ``V_not_checked``, but only if it cannot change
    the taken set even as a guest (see ``guest_queue``). Else the function raises.
    After ``close_captions``, a video without stored captions gets ``A_wall``, also when it
    has no guest decision, and the walk goes on.
    """
    core.check_lock(run_dir, "guests.jsonl")
    closed = (run_dir / CLOSED_FILE).exists()
    if closed:
        core.check_lock(run_dir, CLOSED_FILE)

    def stored(row: Mapping[str, Any]) -> bool:
        return (run_dir / "text" / f"{row['doc_id']}.json").exists()

    state = core.load_json(run_dir / "state" / f"V-list-{candidate['id']}.json")
    if not state["complete"]:
        raise ValueError("the video list is not complete: run list_videos again")
    ctx = _ctx(run_dir, seed, _no_fetch, candidate, "V")
    ctx.queries = state["queries"]
    spec = frame["streams"]["V"]
    decisions = {r["doc_id"]: r["decision"] for r in core.read_jsonl(run_dir / "guests.jsonl")}

    def build() -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = state["documents"]
        for group in sorted({r["group"] for r in rows}):
            ok, undecided = [], []
            for row in (r for r in rows if r["group"] == group and r["code"] == "OK"):
                decision = decisions.get(row["doc_id"])
                if closed and decision in (None, "guest") and not stored(row):
                    row["code"] = "A_wall"  # the caption source is closed (close_captions)
                elif decision is None:
                    undecided.append(row)
                elif decision == "guest":
                    ok.append(row)
                else:
                    row["code"] = "V_not_guest" if decision == "not_guest" else "V_unsure"
            by_date = sorted(ok, key=lambda r: (r["date"], r["video_id"]), reverse=True)
            rest = by_date[spec["newest"] :]
            seeded = core.seeded_order(seed, [r["video_id"] for r in rest])
            order = by_date[: spec["newest"]] + sorted(
                rest, key=lambda r: seeded.index(r["video_id"])
            )
            taken, last = 0, None
            for rank, row in enumerate(order, 1):
                row["rank"] = rank
                if taken >= spec["cap_per_candidate_and_group"]:
                    row["code"] = "D_over_limit"
                    continue
                try:
                    fetch_captions(row, run_dir, captions)
                    row["taken"] = True
                    taken += 1
                    if taken == spec["cap_per_candidate_and_group"]:
                        last = row
                except CaptionNotFoundError:
                    row["code"] = "V_no_captions"
                except Exception as error:  # noqa: BLE001 - yt-dlp and httpx raise many types
                    if WALL_TEXT.search(str(error)):
                        row["code"] = "A_wall"
                        ctx.complete = False
                        sleep(BACKOFF_SECONDS)
                        break
                    row["code"] = "A_error"
            if not ctx.complete:
                continue  # the part is not saved: a new call decides again
            for row in undecided:
                if not _cannot_be_reached(row, by_date, last, seed, spec["newest"]):
                    raise ValueError(f"guests.jsonl has no decision for {row['doc_id']}")
                row["code"] = "V_not_checked"
        return rows

    return _part(ctx, f"V-{candidate['id']}", build)


# ---------------------------------------------------------------------------------------
# Stream P
# ---------------------------------------------------------------------------------------

Mandate = tuple[str, str, str, "date | str | None", "date | str | None"]


def _zip_index(fetch: Fetch, url: str) -> list[tuple[str, int, int, int]]:
    """Read the file list of a remote ZIP with ranged requests: ``(name, method, size, offset)``."""
    tail = fetch(url, "bytes=-65536").body
    pos = tail.rfind(b"PK\x05\x06")
    if pos < 0:
        return []
    count, size = struct.unpack("<HI", tail[pos + 10 : pos + 16])
    after = len(tail) - pos
    if size + after > len(tail):
        tail = fetch(url, f"bytes=-{size + after}").body
        pos = tail.rfind(b"PK\x05\x06")
    directory = tail[pos - size : pos]
    entries, at = [], 0
    for _ in range(count):
        (method,) = struct.unpack("<H", directory[at + 10 : at + 12])
        (packed,) = struct.unpack("<I", directory[at + 20 : at + 24])
        name_len, extra_len, note_len = struct.unpack("<HHH", directory[at + 28 : at + 34])
        (offset,) = struct.unpack("<I", directory[at + 42 : at + 46])
        name = directory[at + 46 : at + 46 + name_len].decode("utf-8", "replace")
        entries.append((name, method, packed, offset))
        at += 46 + name_len + extra_len + note_len
    return entries


def _zip_member(fetch: Fetch, url: str, entry: tuple[str, int, int, int]) -> bytes | None:
    """Read one file of a remote ZIP with one ranged request. Return ``None`` if it fails.

    A server can ignore the range and send the whole file (status 200).
    Then the body is longer than the range, and the member starts at its offset.
    """
    _, method, packed, offset = entry
    want = 30 + 1024 + packed
    got = fetch(url, f"bytes={offset}-{offset + want}")
    body = got.body[offset:] if got.status == 200 and len(got.body) > want + 1 else got.body
    if got.code != "OK" or len(body) < 30 or body[:4] != b"PK\x03\x04":
        return None
    name_len, extra_len = struct.unpack("<HH", body[26:30])
    start = 30 + name_len + extra_len
    data = body[start : start + packed]
    if len(data) < packed:
        return None
    try:
        return zlib.decompress(data, -15) if method == 8 else data
    except zlib.error:
        return None


def _as_day(value: date | str | None, default: date) -> date:
    if isinstance(value, str):
        return clean.to_date(value) or default
    return value or default


def _speeches_an(ctx: _Ctx, person: str, start: date, end: date) -> list[clean.Speech]:
    got = ctx.fetch(AN_ZIP)
    found: list[clean.Speech] = []
    if got.code == "OK":
        with zipfile.ZipFile(io.BytesIO(got.body)) as archive:
            for name in sorted(n for n in archive.namelist() if n.endswith(".xml")):
                xml = archive.read(name)
                day = clean.to_date(clean.an_sitting_day(xml))
                if day and start <= day <= end and person.encode() in xml:
                    found += clean.an_speeches(xml, person)
    ctx.query(CHAMBERS["an"], "open_data", f"an:{person}:{start}:{end}", len(found), got.status)
    return found


def _speeches_senat(ctx: _Ctx, matricule: str, start: date, end: date) -> list[clean.Speech]:
    found: list[clean.Speech] = []
    skipped = 0
    index = _zip_index(ctx.fetch, SENAT_ZIP)
    for entry in index:
        match = re.fullmatch(r"cri/d(\d{4})(\d{2})(\d{2})\.xml", entry[0])
        if match and start <= date(*(int(p) for p in match.groups())) <= end:
            day = "-".join(match.groups())
            xml = _zip_member(ctx.fetch, SENAT_ZIP, entry)
            if xml is None:
                skipped += 1
            else:
                found += clean.senat_speeches(xml, day, matricule)
    gap = f":skipped={skipped}" if skipped else ""
    ctx.query(
        CHAMBERS["senat"],
        "open_data",
        f"senat:{matricule}:{start}:{end}{gap}",
        len(found),
        200 if index else 0,
    )
    return found


def _speeches_pe(ctx: _Ctx, mep: str, start: date, end: date) -> list[clean.Speech]:
    found: list[clean.Speech] = []
    offset, status = 0, 0
    while True:
        url = (
            f"{EP_API}/speeches?person-id={mep}&sitting-date={start}&sitting-date-end={end}"
            f"&parliamentary-term=10&language=fr&include-output=xml_fragment"
            f"&format=application%2Fld%2Bjson&limit=100&offset={offset}"
        )
        got = ctx.fetch(url)
        status = status or got.status
        if got.code != "OK":
            break
        payload = json.loads(got.body)
        items = payload.get("data") or []
        for item in items:
            fragment = (
                (item.get("recorded_in_a_realization_of") or [{}])[0].get("api:xmlFragment") or {}
            ).get("fr")
            text = clean.pe_speech_text(fragment) if fragment else ""
            if text:
                title = (item.get("activity_label") or {}).get("fr", "")
                found.append(clean.Speech(item["activity_date"], item["activity_id"], title, text))
        offset += len(items)
        if not items or offset >= (payload.get("meta") or {}).get("total", 0):
            break
    ctx.query(CHAMBERS["pe"], "open_data", f"pe:{mep}:{start}:{end}", len(found), status)
    return found


def _speech_url(chamber: str, speech: clean.Speech) -> str:
    if chamber == "an":
        return f"{AN_RECORD}/{speech.speech_id.replace('#', '.xml#')}"
    if chamber == "senat":
        return f"{SENAT_ZIP}#cri/{speech.speech_id.replace('/', '.xml/')}"
    return f"{EP_API}/speeches/{speech.speech_id}"


def freeze_speeches(
    frame: Mapping[str, Any],
    candidate: dict[str, Any],
    seed: str,
    run_dir: Path,
    fetch: Fetch,
    mandates: Sequence[Mandate],
) -> list[dict[str, Any]]:
    """Freeze stream P for one candidate: the longest floor speeches in the time of a mandate.

    ``mandates`` holds ``(candidate_id, chamber, person_id, start, end)``. The chamber is
    ``an``, ``senat`` or ``pe``. The person id is the ``PA`` id, the Sénat matricule or
    the MEP id of ``data/raw/parliamentary_ids.json``. A candidate without a mandate has
    no rows. The cap of the frame counts all chambers together.
    """
    ctx = _ctx(run_dir, seed, fetch, candidate, "P")
    readers = {"an": _speeches_an, "senat": _speeches_senat, "pe": _speeches_pe}

    def build() -> list[dict[str, Any]]:
        found: list[tuple[str, clean.Speech]] = []
        for _, chamber, person, start, end in sorted(
            (m for m in mandates if m[0] == candidate["id"]), key=lambda m: m[1:3]
        ):
            first = max(_as_day(start, core.WINDOW_START), core.WINDOW_START)
            last = min(_as_day(end, ctx.t0_day), ctx.t0_day)
            found += [(chamber, s) for s in readers[chamber](ctx, person, first, last)]
        rows = []
        for chamber, speech in found:
            url = _speech_url(chamber, speech)
            title = speech.title or f"{CHAMBERS[chamber]}, {speech.day}"
            rows.append(
                (
                    _doc(
                        ctx,
                        chamber,
                        CHAMBERS[chamber],
                        url,
                        "speech",
                        title=title,
                        date=speech.day,
                        date_basis="sitting",
                        words=len(speech.text.split()),
                    ),  # fmt: skip
                    speech.text,
                )
            )
        rows.sort(key=lambda r: (-r[0]["words"], core.order_key(seed, r[0]["doc_id"])))
        cap = frame["streams"]["P"]["document_cap_per_candidate"]
        for rank, (row, text) in enumerate(rows, 1):
            row["rank"] = rank
            if rank <= cap:
                row["taken"] = True
                _store(run_dir, row["doc_id"], text, raw=False)
            else:
                row["code"] = "D_over_limit"
        return [row for row, _ in rows]

    return _part(ctx, f"P-{candidate['id']}", build)


# ---------------------------------------------------------------------------------------
# Finish
# ---------------------------------------------------------------------------------------


def _raw_text(run_dir: Path, doc_id: str) -> str:
    return (run_dir / "text" / "raw" / f"{doc_id}.txt").read_text(encoding="utf-8")


def _is_taken_page(row: Mapping[str, Any]) -> bool:
    return bool(row["taken"]) and row["type"] in ("page", "pdf")


def _clean_and_seal(
    run_dir: Path, rows: list[dict[str, Any]], context: Iterable[Mapping[str, Any]] = ()
) -> None:
    """Clean the page texts of ``rows`` and store the SHA-256 and the word count in each row.

    A block that occurs on 3 or more pages of one outlet goes out. The count uses the pages
    of ``rows`` and of ``context`` (rows that are already locked). Only ``rows`` change.
    """
    pages: dict[str, dict[str, str]] = {}
    for row in (*context, *rows):
        if _is_taken_page(row):
            pages.setdefault(row["outlet"], {})[row["doc_id"]] = _raw_text(run_dir, row["doc_id"])
    mine = {row["doc_id"] for row in rows if _is_taken_page(row)}
    for outlet_pages in pages.values():
        for doc_id, text in clean.remove_boilerplate(outlet_pages).items():
            if doc_id in mine:
                _store(run_dir, doc_id, text, raw=False)
    for row in rows:
        if row["taken"]:
            text = (run_dir / "text" / f"{row['doc_id']}.txt").read_text(encoding="utf-8")
            row["text_sha256"], row["words"] = core.sha256_text(text), len(text.split())


def _sorted_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        rows,
        key=lambda r: (
            r["candidate_id"], r["stream"], r["group"], r["rank"] is None, r["rank"] or 0, r["url"]
        ),
    )  # fmt: skip


def _sorted_queries(queries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        queries,
        key=lambda q: (q["candidate_id"], q["stream"], q["outlet"], q["tool"], q["query"]),
    )


def _merge_owner_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop the second row of a URL that both a script and the owner gave.

    A taken row of a script wins. An owner row that is taken wins over a script row that is not.
    """

    def key(row: Mapping[str, Any]) -> tuple[str, str, str]:
        return row["candidate_id"], row["stream"], row["doc_id"]

    auto = {key(r): r["taken"] for r in rows if not r.get("owner_assisted")}
    owner_taken = {key(r) for r in rows if r.get("owner_assisted") and r["taken"]}
    kept = []
    for row in rows:
        if row.get("owner_assisted"):
            if key(row) in auto and (auto[key(row)] or key(row) not in owner_taken):
                continue
        elif not row["taken"] and key(row) in owner_taken:
            continue
        kept.append(row)
    return kept


def programme_report(
    rows: Iterable[Mapping[str, Any]], candidate_ids: Iterable[str]
) -> dict[str, Any]:
    """Return the content of ``programmes.json`` (the programme files of each candidate).

    ``found_2027`` is ``yes`` if a programme of the current election is taken, ``only_old`` if
    only a programme of 2022 or earlier exists, else ``no``. The files list holds each
    document that is named like a programme, with its code, dates and hashes.
    """
    mine = [r for r in rows if r["stream"] == "O" and r.get("programme")]
    people = sorted({*candidate_ids, *(r["candidate_id"] for r in mine)})
    report = []
    for person in people:
        files = sorted(
            (r for r in mine if r["candidate_id"] == person), key=lambda r: (r["url"], r["doc_id"])
        )
        if any(r["programme"] == "current" and r["taken"] for r in files):
            found = "yes"
        elif any(r["programme"] == "old" for r in files):
            found = "only_old"
        else:
            found = "no"
        report.append(
            {
                "candidate_id": person,
                "found_2027": found,
                "files": [
                    {
                        "url": r["url"],
                        "host": r["group"],
                        "type": r["type"],
                        "programme": r["programme"],
                        "code": r["code"],
                        "taken": r["taken"],
                        "date": r["date"],
                        "date_basis": r["date_basis"],
                        "file_sha256": r.get("file_sha256"),
                        "text_sha256": r["text_sha256"],
                        "owner_assisted": bool(r.get("owner_assisted")),
                    }
                    for r in files
                ],
            }
        )
    return {"candidates": report}


def finish_documents(run_dir: Path, candidate_ids: Iterable[str] = ()) -> str:
    """Clean the page texts. Write ``documents.jsonl``, ``queries.jsonl``, ``programmes.json``.

    Remove each block that occurs on 3 or more pages of one outlet, over the whole run.
    Store the cleaned text, its SHA-256 and its word count in each taken row. Sort all rows.
    ``candidate_ids`` names the candidates of ``programmes.json``; each candidate that has a
    row is in the file too. Return the SHA-256 of ``documents.jsonl``.
    """
    rows: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    for path in sorted((run_dir / "parts").glob("*.json")):
        part = core.load_json(path)
        rows += part["documents"]
        queries += part["queries"]
    rows = _merge_owner_rows(rows)
    _clean_and_seal(run_dir, rows)
    core.write_jsonl(run_dir / "queries.jsonl", _sorted_queries(queries))
    core.write_json(run_dir / "programmes.json", programme_report(rows, candidate_ids))
    return core.write_jsonl(run_dir / "documents.jsonl", _sorted_rows(rows))


# ---------------------------------------------------------------------------------------
# Files that the owner saved by hand
# ---------------------------------------------------------------------------------------


def import_owner_files(
    candidate: dict[str, Any], seed: str, run_dir: Path, fetch: Fetch, folder: Path
) -> list[dict[str, Any]]:
    """Import the files that the owner saved by hand and return their document rows.

    ``folder/sources.json`` is a list of ``{"file", "url", "date_seen"}``. ``file`` is an HTML,
    PDF or plain text (``.txt``) file in the folder.
    The URL must be on an official host of the candidate.
    Each row is a row of stream O with ``owner_assisted`` true. It follows the same rules as
    stream O: the 2022 rule, the dates, the window, the hash and the text cleaning.
    ``date_seen`` is for the record only. It never sets the date of a document.
    A URL that a script already took is skipped. A new call replaces the earlier owner rows
    of this candidate. Run this step before ``finish_documents``.
    """
    ctx = _ctx(run_dir, seed, fetch, candidate, "O")
    entries = core.load_json(folder / "sources.json")
    auto_path = run_dir / "parts" / f"O-{candidate['id']}.json"
    auto = core.load_json(auto_path)["documents"] if auto_path.exists() else []
    skip = {r["url"] for r in auto if r["taken"]}
    rows: list[dict[str, Any]] = []
    for entry in sorted(entries, key=lambda e: e["url"]):
        url, seen = entry["url"], clean.to_date(entry["date_seen"])
        host = next((h for h in candidate["official_hosts"] if on_host(url, h)), None)
        if host is None or seen is None:
            raise ValueError(
                f"{entry['file']}: the URL is not on an official host, or no date_seen"
            )
        if url in skip:
            continue
        body = (folder / entry["file"]).read_bytes()
        kind = "pdf" if body[:5] == b"%PDF-" or _is_pdf(entry["file"]) else "page"
        if kind == "page" and entry["file"].lower().endswith(".txt"):
            kind = "text"
        if old_programme(urlsplit(url).path):
            got = _Got({"code": "D_out_of_window", "type": kind}, "", ())
        else:
            got = _official_fields(ctx, url, _parse(url, body, kind))
        fields = dict(got.fields)
        suffix = {"pdf": ".pdf", "text": ".txt"}.get(kind, ".html")
        fields["file_sha256"] = _store_file(run_dir, doc_id_for(url), body, suffix)
        if fields["code"] == "OK":
            fields["taken"] = True
            _store(run_dir, doc_id_for(url), got.text, raw=True)
        rows.append(
            _doc(
                ctx,
                host,
                host,
                url,
                fields.pop("type"),
                host_role=candidate.get("host_roles", {}).get(host),
                programme=programme_kind(url, fields.get("title", "")),
                owner_assisted=True,
                date_seen=seen.isoformat(),
                **fields,
            )
        )
    _write_atomic(
        run_dir / "parts" / f"O-owner-{candidate['id']}.json",
        {"documents": rows, "queries": ctx.queries},
    )
    return rows


# ---------------------------------------------------------------------------------------
# Live documents (protocol section 3.3)
# ---------------------------------------------------------------------------------------

LIVE_NEW_URLS = 5


def _live_page_row(
    ctx: _Ctx, group: str, url: str, rank: int, texts: dict[str, str]
) -> dict[str, Any]:
    """Read one live result page. A page of an official host follows the rules of stream O."""
    host = next((h for h in ctx.candidate["official_hosts"] if on_host(url, h)), None)
    if host:
        got = _official_got(ctx, url)
        fields, text, outlet = dict(got.fields), got.text, host
        fields["host_role"] = ctx.candidate.get("host_roles", {}).get(host)
    else:
        read = _read(ctx.fetch, url)
        fields, text, outlet = _press_fields(ctx, read), read.text, _bare_host(urlsplit(url).netloc)
    row = _doc(ctx, group, outlet, url, fields.pop("type"), rank=rank, **fields)
    if row["code"] == "OK":
        row["taken"] = True
        texts[row["doc_id"]] = text
    return row


def _live_video_row(
    ctx: _Ctx, url: str, rank: int, spec: Mapping[str, Any], runner: Runner, cache_dir: Path,
    guest_input: list[dict[str, Any]],
) -> dict[str, Any]:  # fmt: skip
    """Read one live YouTube result. The video rules apply. The guest check comes later."""
    match = re.search(r"(?:v=|youtu\.be/)([\w-]{11})", url)
    video_id = match.group(1) if match else ""
    info, walled = _ytdlp(
        runner, ["-J", "--no-playlist", *YT_FRENCH, _watch_url(video_id)], cache_dir
    )
    ctx.query("youtube.com", "yt_metadata", url, 1 if info else 0, _http_code(info, walled))
    entry = {
        "id": video_id,
        "duration": (info or {}).get("duration"),
        "title": (info or {}).get("title"),
    }
    outlet = str((info or {}).get("uploader_id") or "youtube").lstrip("@")
    row = _video_row(ctx, "L3", outlet, entry, info, guest_input, spec["min_seconds"])
    if walled:
        row["code"], ctx.complete = "A_wall", False
    row["rank"] = rank
    return row


def fetch_live_documents(
    frame: Mapping[str, Any],
    urls_by_cell: Mapping[str, Mapping[str, Sequence[str]]],
    seed: str,
    run_dir: Path,
    fetch: Fetch,
    runner: Runner = run_ytdlp,
    cache_dir: Path = CACHE_DIR,
    captions: Callable[[str], list[TranscriptSegment]] = fetch_polite_captions,
    sleep: Callable[[float], None] = time.sleep,
) -> list[dict[str, Any]]:
    """Freeze the live results and write ``documents_live.jsonl`` (stream ``L``).

    ``urls_by_cell`` maps a cell (``candidate_id|item_id``) to ``{"L1": [urls], "L2": [...],
    "L3": [...]}``, the result URLs in the order that the searcher gave them. For each query
    the function opens the first 5 URLs that are not in ``documents.jsonl`` yet. It uses the
    same fetch, date rules and text cleaning as the other streams. A video needs 600 seconds,
    a French caption track and a date in the window. The guest check comes later
    (``guest_candidates_live.jsonl`` is its input). A wall stops the run: no file is written
    and a new call goes on from the caches.
    """
    core.check_lock(run_dir, "documents.jsonl")
    main = list(core.read_jsonl(run_dir / "documents.jsonl"))
    known = {(row["doc_id"], row["candidate_id"]) for row in main}
    people = {c["id"]: c for c in frame["candidates"]}
    rows: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    texts: dict[str, str] = {}
    guest_input: list[dict[str, Any]] = []
    complete = True
    for cell in sorted(urls_by_cell):
        candidate = people[cell.split("|")[0]]
        ctx = _ctx(run_dir, seed, fetch, candidate, "L")
        ctx.queries = queries
        for group in ("L1", "L2", "L3"):
            fresh: list[str] = []
            for url in urls_by_cell[cell].get(group, ()):
                key = (doc_id_for(url), candidate["id"])
                if key not in known:
                    known.add(key)
                    fresh.append(url)
                if len(fresh) == LIVE_NEW_URLS:
                    break
            for rank, url in enumerate(fresh, 1):
                if group == "L3":
                    row = _live_video_row(
                        ctx, url, rank, frame["streams"]["V"], runner, cache_dir, guest_input
                    )
                    if row["code"] == "OK":
                        try:
                            fetch_captions(row, run_dir, captions)
                            row["taken"] = True
                        except CaptionNotFoundError:
                            row["code"] = "V_no_captions"
                        except Exception as error:  # noqa: BLE001 - yt-dlp raises many types
                            walled = bool(WALL_TEXT.search(str(error)))
                            row["code"] = "A_wall" if walled else "A_error"
                            ctx.complete = ctx.complete and not walled
                    if row["code"] == "A_wall":
                        sleep(BACKOFF_SECONDS)
                else:
                    row = _live_page_row(ctx, group, url, rank, texts)
                rows.append(row)
            complete = complete and ctx.complete
    if complete:
        for row in rows:
            if row["taken"] and row["type"] in ("page", "pdf"):
                _store(run_dir, row["doc_id"], texts[row["doc_id"]], raw=True)
        _clean_and_seal(run_dir, rows, context=[r for r in main if _is_taken_page(r)])
        core.write_jsonl(run_dir / "queries_live.jsonl", _sorted_queries(queries))
        live_guests = sorted(guest_input, key=lambda r: (r["candidate_id"], r["video_id"]))
        core.write_jsonl(run_dir / "guest_candidates_live.jsonl", live_guests)
        core.write_jsonl(run_dir / "documents_live.jsonl", _sorted_rows(rows))
    return rows
