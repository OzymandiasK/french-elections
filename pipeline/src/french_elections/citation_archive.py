"""Archive the pages that claims cite (P1-8: archive each cited page), and find verbatim quotes.

Commands (Typer app ``app``; the main CLI can register it as ``fe-pipeline archive``):

    run       fetch each cited URL, save it in the Wayback Machine, write one ledger line
    apply     copy the ledger result into the archive fields of each citation
    verbatim  find exact source text for each excerpt (P1-7: verbatim passages)
    recheck   report the ledger status of a list of (claim, citation) pairs (P1-3: reopen pages)

Rules for the network:

- A fetch uses ``PoliteFetcher``: it reads robots.txt and waits between two requests to one host.
- The code never passes a wall, a CAPTCHA or a login. It sends only the project User-Agent.
- Wayback availability calls wait at least 1 second between two calls.
- Save Page Now (SPN) calls wait at least 5 seconds between two calls.
- SPN runs only for a page that the direct fetch opened. A walled page never goes to SPN.

The ledger is a JSON lines file. The last line for a URL is the current result.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import logging
import os
import re
import time
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from difflib import SequenceMatcher
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote, urldefrag, urljoin

import httpx
import typer

from french_elections.config import DATA_DIR, REPO_ROOT
from french_elections.retrieval.freeze import (
    USER_AGENT,
    Fetch,
    PoliteFetcher,
    Throttle,
    Transport,
)
from french_elections.retrieval.gates import WAYBACK_API
from french_elections.schemas import Claim

SAVE_API = "https://web.archive.org/save/"
SNAPSHOT_ROOT = "https://web.archive.org"
AVAILABILITY_GAP = 1.0
SPN_GAP = 5.0
SPN_RETRY_WAITS = (5.0, 10.0, 20.0)
SPN_BACKOFF = 60.0
AVAILABILITY_TRIES = 2
AVAILABILITY_TIMEOUT = 30.0
SPN_TIMEOUT = 120.0
MIN_PDF_TEXT_CHARS = 50
MAX_PDF_PAGES = 600
MIN_TRAFILATURA_CHARS = 200

MIN_EXACT_TOKENS = 5
MIN_FUZZY_TOKENS = 8
MIN_SIMILARITY = 0.85
MAX_VOTE_OCCURRENCES = 40
MAX_CANDIDATE_BUCKETS = 3

DEFAULT_CLAIMS = DATA_DIR / "processed" / "claims.json"
DEFAULT_LEDGER = DATA_DIR / "archive" / "citations-ledger.jsonl"
DEFAULT_COPIES = DATA_DIR / "cache" / "citation-archive"
DEFAULT_TEXT = DATA_DIR / "cache" / "citation-text"
DEFAULT_FETCH_CACHE = DATA_DIR / "cache" / "citation-fetch"

# A transport for the Wayback endpoints: (url, timeout) -> (status, headers, body).
# It must not follow redirects. The SPN answer carries the snapshot in a header.
WaybackTransport = Callable[[str, float], tuple[int, Mapping[str, str], bytes]]

app = typer.Typer(
    name="archive",
    help="Archive cited pages, keep a ledger, and find verbatim quotes in page text.",
    no_args_is_help=True,
)


# ---------------------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------------------


def normalise_url(url: str) -> str:
    """Strip the fragment and the outer spaces. Keep the query."""
    return urldefrag(url.strip())[0]


def sha256_bytes(data: bytes) -> str:
    """Return the hex SHA-256 of bytes."""
    return hashlib.sha256(data).hexdigest()


def url_key(url: str) -> str:
    """Return the file stem for a URL: the SHA-256 of the normalised URL."""
    return sha256_bytes(normalise_url(url).encode("utf-8"))


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _repo_relative(path: Path, root: Path = REPO_ROOT) -> str:
    """Return the path relative to the repository root. Return the path as given if outside."""
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _write_atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_bytes(data)
    temp.replace(path)


def _load_envelope(path: Path) -> dict[str, Any]:
    """Load claims.json. Return the envelope with a ``records`` list."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, list):
        return {"records": payload}
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise ValueError(f"{path}: expected an object with a 'records' list")
    return payload


def _save_envelope(path: Path, envelope: dict[str, Any]) -> None:
    """Write the envelope with the same layout as claims.json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(envelope, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _iter_citations(records: Iterable[Mapping[str, Any]]) -> Iterable[tuple[str, dict[str, Any]]]:
    """Yield (claim id, citation dict) for each citation of each record."""
    for record in records:
        for citation in record.get("citations") or []:
            yield str(record.get("id")), citation


def cited_urls(records: Iterable[Mapping[str, Any]]) -> list[str]:
    """Return the unique normalised citation URLs, in order of first appearance."""
    seen: dict[str, None] = {}
    for _, citation in _iter_citations(records):
        url = citation.get("url")
        if url:
            seen.setdefault(normalise_url(str(url)), None)
    return list(seen)


def read_ledger(path: Path) -> dict[str, dict[str, Any]]:
    """Read the ledger. The last line for a URL wins. A broken line is skipped."""
    rows: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue  # a partial last line after a crash
            if isinstance(row, dict) and row.get("url"):
                rows[str(row["url"])] = row
    return rows


# ---------------------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------------------


class _HeaderCapture:
    """Wrap a fetch transport. Keep the headers of the last answer for each URL."""

    def __init__(self, transport: Transport) -> None:
        self.transport = transport
        self.headers: dict[str, Mapping[str, str]] = {}

    def __call__(
        self, url: str, headers: Mapping[str, str]
    ) -> tuple[int, Mapping[str, str], bytes]:
        status, answer, body = self.transport(url, headers)
        self.headers[url] = answer
        return status, answer, body


def _wayback_transport(url: str, timeout: float) -> tuple[int, Mapping[str, str], bytes]:
    """Send one GET to a Wayback endpoint. Do not follow redirects."""
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        response = client.get(url, headers={"User-Agent": USER_AGENT})
    return (
        response.status_code,
        {k.lower(): v for k, v in response.headers.items()},
        response.content,
    )


# ---------------------------------------------------------------------------------------
# Wayback client
# ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Snapshot:
    """One Wayback snapshot: its address and its 14 digit timestamp."""

    url: str
    timestamp: str


_SNAPSHOT_PATH = re.compile(r"/web/(\d{14})[a-z_]*/")


def _https(url: str) -> str:
    return "https://" + url[len("http://") :] if url.startswith("http://") else url


def raw_snapshot_url(snapshot: Snapshot, original: str) -> str:
    """Return the address of the archived bytes without the Wayback page frame (``id_``)."""
    return f"{SNAPSHOT_ROOT}/web/{snapshot.timestamp}id_/{original}"


class WaybackClient:
    """Ask the Wayback Machine for a copy. Save a page with SPN when no copy exists.

    The clock and the sleep function are parameters, so a test can run without a delay.
    """

    def __init__(
        self,
        transport: WaybackTransport = _wayback_transport,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        availability_gap: float = AVAILABILITY_GAP,
        spn_gap: float = SPN_GAP,
        retry_waits: Sequence[float] = SPN_RETRY_WAITS,
        backoff: float = SPN_BACKOFF,
    ) -> None:
        self.transport = transport
        self.sleep = sleep
        self.retry_waits = tuple(retry_waits)
        self.backoff = backoff
        self._availability = Throttle(availability_gap, clock, sleep)
        self._spn = Throttle(spn_gap, clock, sleep)
        self.spn_disabled: str | None = None

    def _call(self, throttle: Throttle, url: str, timeout: float) -> tuple[int, Mapping, bytes]:
        throttle.wait("wayback")
        try:
            return self.transport(url, timeout)
        except (httpx.HTTPError, OSError):
            return 0, {}, b""
        finally:
            throttle.mark("wayback")

    def closest(self, url: str) -> tuple[Snapshot | None, str]:
        """Return the closest snapshot with status 200, or None with the reason."""
        reason = "availability_error"
        for _ in range(AVAILABILITY_TRIES):
            status, _, body = self._call(
                self._availability, WAYBACK_API + quote(url, safe=""), AVAILABILITY_TIMEOUT
            )
            if status != 200:
                reason = f"availability_http_{status}"
                continue
            try:
                found = json.loads(body)["archived_snapshots"].get("closest") or {}
            except (ValueError, KeyError, AttributeError):
                reason = "availability_bad_answer"
                continue
            if found.get("available") and str(found.get("status")) == "200" and found.get("url"):
                stamp = str(found.get("timestamp") or "")
                if not stamp:
                    match = _SNAPSHOT_PATH.search(str(found["url"]))
                    stamp = match.group(1) if match else ""
                return Snapshot(_https(str(found["url"])), stamp), ""
            return None, "no_snapshot"
        return None, reason

    def save(self, url: str) -> tuple[str, Snapshot | None]:
        """Send one SPN request. Return a status label and the snapshot if the answer names one."""
        if self.spn_disabled:
            return "disabled", None
        for attempt in range(2):
            status, headers, _ = self._call(self._spn, SAVE_API + url, SPN_TIMEOUT)
            if status != 429:
                break
            if attempt == 0:
                self.sleep(self.backoff)
        else:
            self.spn_disabled = "spn_rate_limited"
            return "http_429", None
        if status == 0:
            return "error", None
        if 200 <= status < 400:
            for name in ("location", "content-location"):
                value = headers.get(name) or ""
                match = _SNAPSHOT_PATH.search(value)
                if match:
                    return "saved", Snapshot(_https(urljoin(SNAPSHOT_ROOT, value)), match.group(1))
            return "accepted", None
        return f"http_{status}", None

    def find_or_save(
        self, url: str, alternate: str | None, *, save: bool
    ) -> tuple[Snapshot | None, str, str | None, str]:
        """Return (snapshot, source, spn_status, reason).

        ``source`` is ``availability`` or ``spn``. ``reason`` explains a refusal.
        ``save`` allows an SPN request. The caller allows it for an open page only.
        """
        reason = ""
        for candidate in dict.fromkeys(u for u in (url, alternate) if u):
            snapshot, reason = self.closest(candidate)
            if snapshot:
                return snapshot, "availability", None, ""
        if not save:
            return None, "", None, reason or "no_snapshot"
        label, snapshot = self.save(url)
        if snapshot:
            return snapshot, "spn", label, ""
        if label == "accepted":
            for wait in self.retry_waits:
                self.sleep(wait)
                snapshot, reason = self.closest(url)
                if snapshot:
                    return snapshot, "spn", label, ""
            return None, "", label, "spn_no_snapshot_after_wait"
        if label == "disabled":
            return None, "", None, f"{self.spn_disabled}: {reason}"
        return None, "", label, f"spn_{label}"


# ---------------------------------------------------------------------------------------
# Page kind and text
# ---------------------------------------------------------------------------------------


def sniff_kind(body: bytes, content_type: str, url: str) -> str:
    """Return ``pdf``, ``html``, ``text`` or ``other`` from the bytes, then the headers."""
    head = body[:2048]
    if b"%PDF-" in head[:1024]:
        return "pdf"
    kind = content_type.lower()
    if "html" in kind or "xml" in kind:
        return "html"
    if kind.startswith("text/"):
        return "text"
    if not kind and re.search(rb"<\s*(html|body|head|div|p)\b", head, re.IGNORECASE):
        return "html"
    if not kind and url.lower().split("?")[0].endswith((".htm", ".html")):
        return "html"
    return "other"


_COPY_EXT = {"pdf": "pdf", "html": "html", "text": "txt", "other": "bin"}


class _TagStripper(HTMLParser):
    """Strip tags. Skip scripts and styles. Put a line break after a block tag."""

    _SKIP = frozenset({"script", "style", "noscript", "svg", "template", "head"})
    _BREAK = frozenset(
        {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}
    )

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP:
            self._depth += 1
        elif tag in self._BREAK:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP and self._depth:
            self._depth -= 1
        elif tag in self._BREAK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._depth:
            self.parts.append(data)


def _decode(body: bytes, content_type: str) -> str:
    """Decode bytes with the header charset, then the meta charset, then UTF-8."""
    found = re.search(r"charset=([\w-]+)", content_type, re.IGNORECASE)
    if not found:
        found = re.search(
            r"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096].decode("latin-1"), re.IGNORECASE
        )
    for charset in ([found.group(1)] if found else []) + ["utf-8"]:
        try:
            return body.decode(charset)
        except (UnicodeDecodeError, LookupError):
            continue
    return body.decode("cp1252", "replace")


def strip_tags(html_text: str) -> str:
    """Return the visible text of an HTML string. Collapse blank lines."""
    stripper = _TagStripper()
    try:
        stripper.feed(html_text)
        stripper.close()
    except Exception:  # noqa: BLE001 - a broken page must not stop the run
        pass
    lines = (" ".join(line.split()) for line in "".join(stripper.parts).splitlines())
    return "\n".join(line for line in lines if line)


def extract_html_text(body: bytes, content_type: str = "") -> str:
    """Extract the main text of an HTML page. Use trafilatura, then strip tags."""
    text = ""
    try:
        import trafilatura

        text = trafilatura.extract(body, favor_recall=True, include_tables=True) or ""
    except Exception:  # noqa: BLE001 - trafilatura can fail on odd pages
        text = ""
    if len(text.strip()) < MIN_TRAFILATURA_CHARS:
        fallback = strip_tags(_decode(body, content_type))
        if len(fallback) > len(text):
            text = fallback
    return text


def extract_pdf_text(body: bytes) -> tuple[str, int]:
    """Extract the text of a PDF with pypdf. Return (text, page count)."""
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = PdfReader(io.BytesIO(body))
        if reader.is_encrypted:
            reader.decrypt("")
        pages = reader.pages
        count = len(pages)
        parts: list[str] = []
        for index in range(min(count, MAX_PDF_PAGES)):
            try:
                parts.append(pages[index].extract_text() or "")
            except Exception:  # noqa: BLE001 - one bad page must not stop the file
                parts.append("")
        return "\n\n".join(parts), count
    except Exception:  # noqa: BLE001 - a broken PDF has no text
        return "", 0


def extract_text(body: bytes, kind: str, content_type: str = "") -> tuple[str, int | None]:
    """Return (text, PDF page count or None). The text uses Unicode NFC and no NUL bytes."""
    pages: int | None = None
    if kind == "pdf":
        text, pages = extract_pdf_text(body)
    elif kind == "html":
        text = extract_html_text(body, content_type)
    elif kind == "text":
        text = _decode(body, content_type)
    else:
        text = ""
    text = unicodedata.normalize("NFC", text.replace("\x00", "")).replace("\r\n", "\n")
    return text, pages


# ---------------------------------------------------------------------------------------
# Archive one URL
# ---------------------------------------------------------------------------------------


@dataclass
class Tools:
    """Everything that ``process_url`` needs. A test passes fakes here."""

    fetch: Fetch
    wayback: WaybackClient
    copies_dir: Path
    text_dir: Path
    spn: bool = True
    now: Callable[[], datetime] = _utc_now
    root: Path = REPO_ROOT
    headers: _HeaderCapture | None = None


def _blank_row(url: str, tools: Tools) -> dict[str, Any]:
    return {
        "url": url,
        "fetched_at": _stamp(tools.now()),
        "fetch_code": None,
        "status": None,
        "final_url": None,
        "content_type": None,
        "kind": None,
        "bytes": None,
        "sha256": None,
        "text_file": None,
        "text_chars": 0,
        "text_source": None,
        "pdf_has_text": None,
        "pdf_pages": None,
        "wayback_url": None,
        "wayback_timestamp": None,
        "wayback_source": None,
        "spn_status": None,
        "wayback_reason": None,
        "local_path": None,
        "snapshot_status": None,
        "snapshot_bytes": None,
        "snapshot_sha256": None,
        "note": None,
    }


SOFT_WALL = re.compile(
    r"javascript|\bjs\b|cookies|captcha|robot|access denied|acc[eè]s refus[eé]|just a moment",
    re.IGNORECASE,
)
SOFT_WALL_MAX_CHARS = 400


def is_soft_wall(kind: str, text: str) -> bool:
    """A short HTML page that asks for JavaScript, cookies or a bot check is a wall.

    The server answers 200, but the page holds no content.
    """
    return (
        kind == "html" and len(text.strip()) < SOFT_WALL_MAX_CHARS and bool(SOFT_WALL.search(text))
    )


def _store_text(row: dict[str, Any], tools: Tools, text: str, pages: int | None, kind: str) -> None:
    """Write the text to the text folder. Set the text fields of the row."""
    if kind == "pdf":
        row["pdf_pages"] = pages
        row["pdf_has_text"] = len(text.strip()) >= MIN_PDF_TEXT_CHARS
    row["text_chars"] = len(text)
    if text.strip():
        name = f"{url_key(row['url'])}.txt"
        _write_atomic_bytes(tools.text_dir / name, text.encode("utf-8"))
        row["text_file"] = name


def _content_type(tools: Tools, final_url: str) -> str:
    if tools.headers is None:
        return ""
    return str(tools.headers.headers.get(final_url, {}).get("content-type", ""))


def process_url(url: str, tools: Tools) -> dict[str, Any]:
    """Archive one URL. Return the ledger row. Do not raise for a page error."""
    row = _blank_row(url, tools)
    try:
        fetched = tools.fetch(url)
    except Exception as error:  # noqa: BLE001 - one URL must not stop the run
        row.update(fetch_code="A_error", status=0, note=f"{type(error).__name__}: {error}")
        fetched = None
    body = b""
    if fetched is not None:
        body = fetched.body
        row.update(fetch_code=fetched.code, status=fetched.status, final_url=fetched.url)
    opened = row["fetch_code"] == "OK"
    kind = "other"
    if opened:
        content_type = _content_type(tools, str(row["final_url"]))
        kind = sniff_kind(body, content_type, url)
        text, pages = extract_text(body, kind, content_type)
        if is_soft_wall(kind, text):
            row.update(fetch_code="A_wall", note="soft wall: a short page asks for JS or cookies")
            opened = False
        else:
            row.update(content_type=content_type, bytes=len(body), sha256=sha256_bytes(body))
            _store_text(row, tools, text, pages, kind)
            row.update(kind=kind, text_source="live" if row["text_file"] else None)

    alternate = row["final_url"] if row["final_url"] and row["final_url"] != url else None
    snapshot, source, spn_status, reason = tools.wayback.find_or_save(
        url, alternate, save=tools.spn and opened
    )
    row["spn_status"] = spn_status
    if snapshot:
        row.update(
            wayback_url=snapshot.url,
            wayback_timestamp=snapshot.timestamp,
            wayback_source=source,
        )
    else:
        reason = reason or "no_snapshot"
        if not opened:
            reason += f"; page not open ({row['fetch_code']}), no SPN"
        elif not tools.spn:
            reason += "; SPN off"
        row["wayback_reason"] = reason

    if not snapshot and opened:
        ext = _COPY_EXT[kind]
        path = tools.copies_dir / f"{row['sha256']}.{ext}.gz"
        if not path.exists():
            _write_atomic_bytes(path, gzip.compress(body, mtime=0))
        row["local_path"] = _repo_relative(path, tools.root)
    if snapshot and not opened:
        _read_snapshot(row, tools, snapshot, url)
    return row


def _read_snapshot(row: dict[str, Any], tools: Tools, snapshot: Snapshot, url: str) -> None:
    """Fetch the archived bytes of a snapshot. Hash them and extract the text."""
    try:
        got = tools.fetch(raw_snapshot_url(snapshot, url))
    except Exception as error:  # noqa: BLE001 - keep the row if the snapshot fails
        row["note"] = f"snapshot fetch: {type(error).__name__}: {error}"
        return
    row["snapshot_status"] = got.status
    if got.code != "OK":
        row["note"] = f"snapshot fetch code {got.code}"
        return
    content_type = _content_type(tools, got.url)
    row.update(snapshot_bytes=len(got.body), snapshot_sha256=sha256_bytes(got.body))
    kind = sniff_kind(got.body, content_type, url)
    text, pages = extract_text(got.body, kind, content_type)
    if is_soft_wall(kind, text):
        # The Wayback Machine saved the wall page. It cannot prove what the page said.
        row.update(
            snapshot_sha256=None,
            wayback_url=None,
            wayback_timestamp=None,
            wayback_source=None,
            wayback_reason="the Wayback snapshot is a wall page (JS or cookies)",
        )
        return
    _store_text(row, tools, text, pages, kind)
    row.update(kind=kind, text_source="wayback" if row["text_file"] else None)


# ---------------------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------------------


def select_urls(
    records: Sequence[Mapping[str, Any]], ids: Collection[str] | None = None
) -> list[str]:
    """Return the unique URLs, in order. With ``ids``, keep the URLs of matching citations.

    An id matches a claim id, a citation id or a URL.
    """
    if not ids:
        return cited_urls(records)
    wanted = {normalise_url(i) for i in ids} | set(ids)
    chosen: dict[str, None] = {}
    for claim_id, citation in _iter_citations(records):
        url = normalise_url(str(citation.get("url") or ""))
        if url and ({claim_id, str(citation.get("id")), url} & wanted):
            chosen.setdefault(url, None)
    return list(chosen)


def run_archive(
    urls: Sequence[str],
    ledger_path: Path,
    tools: Tools,
    *,
    limit: int | None = None,
    redo: bool = False,
    echo: Callable[[str], None] = lambda line: None,
) -> dict[str, int]:
    """Archive each URL that the ledger does not hold. Append one flushed line for each URL."""
    done = set() if redo else set(read_ledger(ledger_path))
    todo = [u for u in urls if u not in done]
    if limit is not None:
        todo = todo[:limit]
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    with ledger_path.open("a", encoding="utf-8") as handle:
        if ledger_path.stat().st_size and not _ends_with_newline(ledger_path):
            handle.write("\n")  # close a partial line that a crash left
        for index, url in enumerate(todo, 1):
            row = process_url(url, tools)
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
            where = "wayback" if row["wayback_url"] else "local" if row["local_path"] else "none"
            counts[row["fetch_code"]] += 1
            counts[f"copy_{where}"] += 1
            echo(
                f"[{index}/{len(todo)}] {row['fetch_code']} {row['status']} {where} "
                f"text={row['text_chars']} {url}"
            )
    counts["processed"] = len(todo)
    counts["already_in_ledger"] = sum(1 for u in urls if u in done)
    return dict(counts)


def _ends_with_newline(path: Path) -> bool:
    with path.open("rb") as handle:
        handle.seek(-1, os.SEEK_END)
        return handle.read(1) == b"\n"


def default_tools(
    copies_dir: Path,
    text_dir: Path,
    *,
    spn: bool,
    fetch_cache: Path = DEFAULT_FETCH_CACHE,
) -> Tools:
    """Build the live tools: a polite fetcher and a Wayback client."""
    from french_elections.retrieval.freeze import _httpx_transport

    capture = _HeaderCapture(_httpx_transport)
    fetcher = PoliteFetcher(transport=capture, cache_dir=fetch_cache)
    return Tools(
        fetch=fetcher,
        wayback=WaybackClient(),
        copies_dir=copies_dir,
        text_dir=text_dir,
        spn=spn,
        headers=capture,
    )


def _read_ids(path: Path | None) -> list[str] | None:
    if path is None:
        return None
    lines = (line.strip() for line in path.read_text(encoding="utf-8").splitlines())
    return [line for line in lines if line and not line.startswith("#")]


@app.command()
def run(
    claims: Annotated[Path, typer.Option(help="claims.json to read.")] = DEFAULT_CLAIMS,
    ledger: Annotated[Path, typer.Option(help="Ledger file (JSON lines).")] = DEFAULT_LEDGER,
    copies_dir: Annotated[Path, typer.Option(help="Folder for gzip copies.")] = DEFAULT_COPIES,
    text_dir: Annotated[Path, typer.Option(help="Folder for page text.")] = DEFAULT_TEXT,
    limit: Annotated[int | None, typer.Option(help="Process at most N new URLs.")] = None,
    ids_file: Annotated[
        Path | None, typer.Option(help="File of claim ids, citation ids or URLs.")
    ] = None,
    spn: Annotated[bool, typer.Option("--spn/--no-spn", help="Use Save Page Now.")] = True,
    redo: Annotated[bool, typer.Option(help="Process URLs that the ledger already holds.")] = False,
    fetch_cache: Annotated[Path, typer.Option(help="Raw fetch cache.")] = DEFAULT_FETCH_CACHE,
) -> None:
    """Fetch, archive and record each cited URL."""
    records = _load_envelope(claims)["records"]
    urls = select_urls(records, _read_ids(ids_file))
    tools = default_tools(copies_dir, text_dir, spn=spn, fetch_cache=fetch_cache)
    counts = run_archive(urls, ledger, tools, limit=limit, redo=redo, echo=typer.echo)
    typer.echo(json.dumps({"urls": len(urls), **counts}, sort_keys=True))


# ---------------------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------------------


def apply_ledger(
    envelope: dict[str, Any], ledger: Mapping[str, Mapping[str, Any]]
) -> dict[str, int]:
    """Fill the archive fields of each citation from the ledger. Return counts.

    The code never removes or replaces a value that exists.
    """
    counts: Counter[str] = Counter()
    for _, citation in _iter_citations(envelope["records"]):
        counts["citations"] += 1
        row = ledger.get(normalise_url(str(citation.get("url") or "")))
        if not row:
            counts["no_ledger_row"] += 1
            continue
        if row.get("wayback_url") and not citation.get("archive_url"):
            citation["archive_url"] = row["wayback_url"]
            counts["archive_url_set"] += 1
        sha = row.get("sha256") or row.get("snapshot_sha256")
        if sha and not citation.get("archive_sha256"):
            citation["archive_sha256"] = sha
            counts["archive_sha256_set"] += 1
        if row.get("local_path") and not citation.get("archive_local_path"):
            citation["archive_local_path"] = row["local_path"]
            counts["archive_local_path_set"] += 1
    return dict(counts)


def validate_records(envelope: Mapping[str, Any]) -> None:
    """Check each record with the Claim schema. Raise ValueError for the first failure."""
    for index, record in enumerate(envelope["records"]):
        try:
            Claim.model_validate(record)
        except Exception as error:
            raise ValueError(f"record {index} ({record.get('id')}): {error}") from error


@app.command()
def apply(
    claims: Annotated[Path, typer.Option(help="claims.json to read.")] = DEFAULT_CLAIMS,
    ledger: Annotated[Path, typer.Option(help="Ledger file.")] = DEFAULT_LEDGER,
    out: Annotated[Path, typer.Option(help="claims.json to write.")] = DEFAULT_CLAIMS,
) -> None:
    """Copy the ledger result into the archive fields of each citation."""
    envelope = _load_envelope(claims)
    counts = apply_ledger(envelope, read_ledger(ledger))
    validate_records(envelope)
    _save_envelope(out, envelope)
    typer.echo(json.dumps(counts, sort_keys=True))


# ---------------------------------------------------------------------------------------
# verbatim
# ---------------------------------------------------------------------------------------

_TOKEN = re.compile(r"[^\W_]+(?:(?:\u00ad|-[ \t]*\n[ \t]*)(?=[a-zà-öø-ÿœæ])[^\W_]+)*")
_JOIN = re.compile(r"\u00ad|-[ \t]*\n[ \t]*")


def fold_token(token: str) -> str:
    """Fold a token: join a line-end hyphen, drop accents, lower the case."""
    joined = _JOIN.sub("", token)
    decomposed = unicodedata.normalize("NFKD", joined.lower())
    plain = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return plain.replace("œ", "oe").replace("æ", "ae").replace("ß", "ss")


def tokenise(text: str) -> tuple[list[str], list[tuple[int, int]]]:
    """Return the folded tokens of a text and the character span of each token."""
    tokens: list[str] = []
    spans: list[tuple[int, int]] = []
    for match in _TOKEN.finditer(text):
        tokens.append(fold_token(match.group()))
        spans.append(match.span())
    return tokens, spans


class PageIndex:
    """Folded tokens of one page with an index from a token to its positions."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.tokens, self.spans = tokenise(text)
        self.positions: dict[str, list[int]] = {}
        for position, token in enumerate(self.tokens):
            self.positions.setdefault(token, []).append(position)


@dataclass(frozen=True)
class Match:
    """A quote found in a page. ``kind`` is ``exact`` or ``partial``."""

    kind: str
    similarity: float
    coverage: float
    quote: str
    start: int
    end: int


def _trim_blocks(blocks: list[Any]) -> list[Any]:
    """Drop a one-token block at an edge when a gap of 3 or more tokens separates it."""
    blocks = list(blocks)
    while len(blocks) > 1 and blocks[0].size == 1:
        if blocks[1].b - (blocks[0].b + 1) < 3:
            break
        blocks.pop(0)
    while len(blocks) > 1 and blocks[-1].size == 1:
        if blocks[-1].b - (blocks[-2].b + blocks[-2].size) < 3:
            break
        blocks.pop()
    return blocks


def find_quote(excerpt: str, page: PageIndex) -> tuple[Match | None, float, int]:
    """Find the best window of the page for an excerpt.

    Return (match or None, best similarity, excerpt token count).
    Similarity is ``2*M/(m+span)``: M tokens match, m excerpt tokens, span window tokens.
    The rule: an exact run of 5 tokens or more, or a similarity and a coverage
    (M/m) of 0.85 or more with 8 excerpt tokens or more.
    """
    wanted, _ = tokenise(excerpt)
    m = len(wanted)
    if m < MIN_EXACT_TOKENS or not page.tokens:
        return None, 0.0, m
    size = max(m, MIN_FUZZY_TOKENS)
    votes: Counter[int] = Counter()
    for offset, token in enumerate(wanted):
        places = page.positions.get(token, ())
        if not places or len(places) > MAX_VOTE_OCCURRENCES:
            continue
        for place in places:
            votes[(place - offset) // size] += 1
    best: tuple[float, float, int, int, int] | None = None  # sim, cover, M, start, end
    for bucket, _ in votes.most_common(MAX_CANDIDATE_BUCKETS):
        low = max(0, (bucket - 1) * size)
        high = min(len(page.tokens), (bucket + 2) * size + 2 * m)
        matcher = SequenceMatcher(None, wanted, page.tokens[low:high], autojunk=False)
        blocks = _trim_blocks([b for b in matcher.get_matching_blocks() if b.size])
        if not blocks:
            continue
        matched = sum(b.size for b in blocks)
        span = blocks[-1].b + blocks[-1].size - blocks[0].b
        similarity = 2 * matched / (m + span)
        candidate = (
            similarity,
            matched / m,
            matched,
            low + blocks[0].b,
            low + blocks[-1].b + blocks[-1].size,
        )
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        return None, 0.0, m
    similarity, coverage, matched, start, end = best
    exact = matched == m and end - start == m
    strong = m >= MIN_FUZZY_TOKENS and similarity >= MIN_SIMILARITY and coverage >= MIN_SIMILARITY
    if not (exact or strong):
        return None, round(similarity, 4), m
    first, last = page.spans[start][0], page.spans[end - 1][1]
    match = Match(
        "exact" if exact else "partial",
        round(similarity, 4),
        round(coverage, 4),
        page.text[first:last].strip(),
        first,
        last,
    )
    return match, match.similarity, m


def _page_text(row: Mapping[str, Any] | None, text_dir: Path, url: str) -> str | None:
    """Return the stored page text of a URL, or None."""
    names = [row.get("text_file")] if row and row.get("text_file") else []
    names.append(f"{url_key(url)}.txt")
    for name in names:
        path = text_dir / str(name)
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return None


def apply_verbatim(
    envelope: dict[str, Any],
    ledger: Mapping[str, Mapping[str, Any]],
    text_dir: Path,
) -> dict[str, Any]:
    """Set ``verbatim_quote`` where the excerpt is in the page text. Return the report."""
    counts: Counter[str] = Counter()
    items: list[dict[str, Any]] = []
    by_url: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    for claim_id, citation in _iter_citations(envelope["records"]):
        counts["citations"] += 1
        by_url.setdefault(normalise_url(str(citation.get("url") or "")), []).append(
            (claim_id, citation)
        )
    for url, group in by_url.items():
        page: PageIndex | None = None
        loaded = False
        for claim_id, citation in group:
            excerpt = str(citation.get("excerpt") or "").strip()
            item = {"claim_id": claim_id, "citation_id": citation.get("id"), "url": url}
            if not excerpt:
                status = "no_excerpt"
            elif citation.get("verbatim_quote"):
                status = "already_set"
            elif fold_join(excerpt) == fold_join(str(citation.get("title") or "")):
                status = "title_only"
            else:
                if not loaded:
                    text = _page_text(ledger.get(url), text_dir, url)
                    page = PageIndex(text) if text else None
                    loaded = True
                if page is None:
                    status = "no_text"
                else:
                    match, similarity, tokens = find_quote(excerpt, page)
                    item.update(similarity=similarity, excerpt_tokens=tokens)
                    if match:
                        status = match.kind
                        citation["verbatim_quote"] = match.quote
                        item["quote_chars"] = len(match.quote)
                    else:
                        status = "short" if tokens < MIN_EXACT_TOKENS else "not_found"
            counts[status] += 1
            items.append({**item, "result": status})
    return {"counts": dict(counts), "items": items}


def fold_join(text: str) -> str:
    """Return the folded tokens of a text joined with one space."""
    return " ".join(tokenise(text)[0])


@app.command()
def verbatim(
    claims: Annotated[Path, typer.Option(help="claims.json to read.")] = DEFAULT_CLAIMS,
    ledger: Annotated[Path, typer.Option(help="Ledger file.")] = DEFAULT_LEDGER,
    text_dir: Annotated[Path, typer.Option(help="Folder of page text.")] = DEFAULT_TEXT,
    out: Annotated[Path, typer.Option(help="claims.json to write.")] = DEFAULT_CLAIMS,
    report: Annotated[Path, typer.Option(help="JSON report to write.")] = Path("verbatim.json"),
) -> None:
    """Find exact source text for each excerpt. Write the quotes and a report."""
    envelope = _load_envelope(claims)
    result = apply_verbatim(envelope, read_ledger(ledger), text_dir)
    validate_records(envelope)
    _save_envelope(out, envelope)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    typer.echo(json.dumps(result["counts"], sort_keys=True))


# ---------------------------------------------------------------------------------------
# recheck
# ---------------------------------------------------------------------------------------


def read_pairs(path: Path) -> list[tuple[str, str]]:
    """Read (claim id, citation id) pairs. Accept JSON, or lines split by comma, tab or space."""
    raw = path.read_text(encoding="utf-8").strip()
    pairs: list[tuple[str, str]] = []
    if raw.startswith("["):
        for entry in json.loads(raw):
            if isinstance(entry, Mapping):
                pairs.append((str(entry["claim_id"]), str(entry["citation_id"])))
            else:
                pairs.append((str(entry[0]), str(entry[1])))
        return pairs
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = [f for f in re.split(r"[,\t ]+", line) if f]
        if len(fields) >= 2:
            pairs.append((fields[0], fields[1]))
    return pairs


def recheck_pairs(
    records: Sequence[Mapping[str, Any]],
    ledger: Mapping[str, Mapping[str, Any]],
    pairs: Sequence[tuple[str, str]],
) -> dict[str, Any]:
    """Report the ledger status of each pair: opened, text, Wayback, local copy."""
    index = {(cid, str(c.get("id"))): c for cid, c in _iter_citations(records)}
    items: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for claim_id, citation_id in pairs:
        citation = index.get((claim_id, citation_id))
        item: dict[str, Any] = {"claim_id": claim_id, "citation_id": citation_id}
        if citation is None:
            item["state"] = "pair_not_in_claims"
        else:
            url = normalise_url(str(citation.get("url") or ""))
            row = ledger.get(url)
            item["url"] = url
            if row is None:
                item["state"] = "not_in_ledger"
            else:
                has_text = bool(row.get("text_chars")) and row.get("pdf_has_text") is not False
                item.update(
                    state="checked",
                    opened=row.get("fetch_code") == "OK",
                    fetch_code=row.get("fetch_code"),
                    status=row.get("status"),
                    has_text=has_text,
                    text_source=row.get("text_source"),
                    wayback=bool(row.get("wayback_url")),
                    wayback_url=row.get("wayback_url"),
                    local_copy=bool(row.get("local_path")),
                    reason=row.get("wayback_reason"),
                )
        counts[item["state"]] += 1
        if item["state"] == "checked":
            counts["opened" if item["opened"] else "not_opened"] += 1
            counts["has_text" if item["has_text"] else "no_text"] += 1
            counts["wayback" if item["wayback"] else "no_wayback"] += 1
        items.append(item)
    return {"counts": dict(counts), "items": items}


@app.command()
def recheck(
    claims: Annotated[Path, typer.Option(help="claims.json to read.")] = DEFAULT_CLAIMS,
    ledger: Annotated[Path, typer.Option(help="Ledger file.")] = DEFAULT_LEDGER,
    pairs_file: Annotated[Path, typer.Option(help="File of claim id, citation id pairs.")] = Path(
        "pairs.txt"
    ),
    report: Annotated[Path, typer.Option(help="JSON report to write.")] = Path("recheck.json"),
) -> None:
    """Report the ledger status of a list of (claim, citation) pairs."""
    result = recheck_pairs(
        _load_envelope(claims)["records"], read_ledger(ledger), read_pairs(pairs_file)
    )
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    typer.echo(json.dumps(result["counts"], sort_keys=True))


if __name__ == "__main__":  # pragma: no cover
    app()
