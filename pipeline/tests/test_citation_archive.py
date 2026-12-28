"""Tests for the citation archive module. No test uses the network: all transports are fakes."""

from __future__ import annotations

import gzip
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest
from typer.testing import CliRunner

from french_elections import citation_archive as ca
from french_elections.config import REPO_ROOT
from french_elections.retrieval.freeze import USER_AGENT, PoliteFetcher, Throttle

PAGE = "https://site.example/page"
HTML = (
    "<html><head><title>T</title></head><body><nav>menu</nav><article>"
    "<p>Le Premier ministre a présenté la réforme des retraites devant l'Assemblée nationale "
    "ce matin, avec une hausse progressive de l'âge légal jusqu'à 64 ans en 2030, selon le "
    "texte du gouvernement publié hier.</p>"
    "<p>Les syndicats ont annoncé une journée de grève nationale pour la semaine suivante, "
    "afin de protester contre cette mesure jugée injuste par plusieurs organisations.</p>"
    "</article></body></html>"
).encode()


class Clock:
    """A fake clock. ``sleep`` moves time forward."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


class FakeWeb:
    """A fake transport for the page fetcher. An unknown URL gives 404."""

    def __init__(self, pages: Mapping[str, tuple[int, Mapping[str, str], bytes]]) -> None:
        self.pages = dict(pages)
        self.calls: list[str] = []
        self.agents: set[str] = set()

    def __call__(
        self, url: str, headers: Mapping[str, str]
    ) -> tuple[int, Mapping[str, str], bytes]:
        self.calls.append(url)
        self.agents.add(headers["User-Agent"])
        return self.pages.get(url, (404, {}, b"not found"))


class FakeWayback:
    """A fake Wayback transport. It records the clock time of each call."""

    def __init__(self, clock: Clock, snapshots: Mapping[str, str] | None = None) -> None:
        self.clock = clock
        self.snapshots = dict(snapshots or {})  # original URL -> 14 digit timestamp
        self.availability_times: list[float] = []
        self.spn_times: list[float] = []
        self.spn_urls: list[str] = []
        self.spn_answer: Any = (302, {"location": "/web/20261220101010/{url}"}, b"")
        self.spn_saves = True

    def __call__(self, url: str, timeout: float) -> tuple[int, Mapping[str, str], bytes]:
        if url.startswith(ca.WAYBACK_API):
            self.availability_times.append(self.clock())
            original = url[len(ca.WAYBACK_API) :]
            for known, stamp in self.snapshots.items():
                if quote(known, safe="") == original:
                    closest = {
                        "available": True,
                        "status": "200",
                        "timestamp": stamp,
                        "url": f"http://web.archive.org/web/{stamp}/{known}",
                    }
                    return (
                        200,
                        {},
                        json.dumps({"archived_snapshots": {"closest": closest}}).encode(),
                    )
            return 200, {}, b'{"archived_snapshots": {}}'
        assert url.startswith(ca.SAVE_API)
        self.spn_times.append(self.clock())
        target = url[len(ca.SAVE_API) :]
        self.spn_urls.append(target)
        status, headers, body = self.spn_answer
        headers = {k: v.format(url=target) for k, v in headers.items()}
        if status < 400 and self.spn_saves and headers.get("location"):
            self.snapshots[target] = "20261220101010"
        return status, headers, body


def make_tools(
    tmp_path: Path,
    pages: Mapping[str, tuple[int, Mapping[str, str], bytes]],
    *,
    snapshots: Mapping[str, str] | None = None,
    spn: bool = True,
    **wayback_args: Any,
) -> tuple[ca.Tools, FakeWeb, FakeWayback, Clock]:
    clock = Clock()
    web = FakeWeb(pages)
    capture = ca._HeaderCapture(web)
    fetcher = PoliteFetcher(
        capture, cache_dir=tmp_path / "fetch-cache", throttle=Throttle(2.0, clock, clock.sleep)
    )
    wayback_transport = FakeWayback(clock, snapshots)
    client = ca.WaybackClient(wayback_transport, clock, clock.sleep, **wayback_args)
    tools = ca.Tools(
        fetch=fetcher,
        wayback=client,
        copies_dir=tmp_path / "copies",
        text_dir=tmp_path / "text",
        spn=spn,
        now=lambda: ca.datetime(2026, 12, 20, 12, 0, 0, tzinfo=ca.UTC),
        root=tmp_path,
        headers=capture,
    )
    return tools, web, wayback_transport, clock


def html_answer(body: bytes = HTML) -> tuple[int, Mapping[str, str], bytes]:
    return 200, {"content-type": "text/html; charset=utf-8"}, body


def make_pdf(lines: list[str]) -> bytes:
    """Build a small valid PDF with one page of text."""
    stream = "BT /F1 12 Tf 14 TL 50 700 Td " + " T* ".join(f"({t}) Tj" for t in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("latin-1")
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    )
    return out


# ---------------------------------------------------------------------------------------
# URLs, ledger, rates
# ---------------------------------------------------------------------------------------


def test_normalise_url_strips_fragment_and_keeps_query() -> None:
    assert ca.normalise_url(" https://a.example/x?id=3#part ") == "https://a.example/x?id=3"
    records = [
        {"citations": [{"url": "https://a.example/x#a"}, {"url": "https://a.example/x#b"}]},
        {"citations": [{"url": "https://a.example/x?q=1"}, {"url": "https://a.example/x"}]},
    ]
    assert ca.cited_urls(records) == ["https://a.example/x", "https://a.example/x?q=1"]


def test_open_page_with_wayback_copy(tmp_path: Path) -> None:
    tools, web, _, _ = make_tools(
        tmp_path, {PAGE: html_answer()}, snapshots={PAGE: "20260101000000"}
    )
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "OK"
    assert row["status"] == 200
    assert row["sha256"] == ca.sha256_bytes(HTML)
    assert row["bytes"] == len(HTML)
    assert row["content_type"].startswith("text/html")
    assert row["kind"] == "html"
    assert row["wayback_url"] == f"https://web.archive.org/web/20260101000000/{PAGE}"
    assert row["wayback_timestamp"] == "20260101000000"
    assert row["wayback_source"] == "availability"
    assert row["local_path"] is None
    assert row["spn_status"] is None
    assert row["fetched_at"] == "2026-12-20T12:00:00Z"
    text = (tools.text_dir / row["text_file"]).read_text(encoding="utf-8")
    assert "réforme des retraites" in text
    assert row["text_chars"] == len(text)
    assert web.agents == {USER_AGENT}


def test_availability_calls_wait_one_second(tmp_path: Path) -> None:
    tools, _, wayback, clock = make_tools(tmp_path, {PAGE: html_answer()}, spn=False)
    for name in ("a", "b", "c"):
        tools.wayback.closest(f"https://x.example/{name}")
    times = wayback.availability_times
    assert len(times) == 3
    assert all(b - a >= 1.0 for a, b in zip(times, times[1:], strict=False))


def test_spn_runs_when_no_snapshot_and_keeps_five_seconds(tmp_path: Path) -> None:
    other = "https://site.example/other"
    pages = {
        PAGE: html_answer(),
        other: html_answer(b"<html><body>" + b"mot " * 80 + b"</body></html>"),
    }
    tools, _, wayback, _ = make_tools(tmp_path, pages)
    first = ca.process_url(PAGE, tools)
    second = ca.process_url(other, tools)
    assert first["wayback_source"] == "spn"
    assert first["spn_status"] == "saved"
    assert first["wayback_url"] == f"https://web.archive.org/web/20261220101010/{PAGE}"
    assert first["local_path"] is None
    assert second["spn_status"] == "saved"
    assert wayback.spn_urls == [PAGE, other]
    assert wayback.spn_times[1] - wayback.spn_times[0] >= 5.0


def test_spn_accepted_then_availability_with_waits(tmp_path: Path) -> None:
    tools, _, wayback, clock = make_tools(tmp_path, {PAGE: html_answer()})
    wayback.spn_answer = (200, {}, b"")  # no snapshot header
    wayback.spn_saves = False
    row = ca.process_url(PAGE, tools)
    assert row["spn_status"] == "accepted"
    assert row["wayback_url"] is None
    assert row["wayback_reason"].startswith("spn_no_snapshot_after_wait")
    assert row["local_path"] is not None  # no Wayback copy: keep a local copy
    assert {5.0, 10.0, 20.0} <= set(clock.sleeps)


def test_spn_rate_limit_disables_spn(tmp_path: Path) -> None:
    other = "https://site.example/other"
    pages = {PAGE: html_answer(), other: html_answer()}
    tools, _, wayback, clock = make_tools(tmp_path, pages)
    wayback.spn_answer = (429, {}, b"")
    first = ca.process_url(PAGE, tools)
    calls_after_first = len(wayback.spn_urls)
    second = ca.process_url(other, tools)
    assert first["spn_status"] == "http_429"
    assert calls_after_first == 2  # one try, a back-off, one retry
    assert 60.0 in clock.sleeps
    assert len(wayback.spn_urls) == 2  # SPN is off for the second URL
    assert "spn_rate_limited" in second["wayback_reason"]
    assert first["local_path"] and second["local_path"]


def test_no_spn_keeps_local_copy_with_hash(tmp_path: Path) -> None:
    tools, _, wayback, _ = make_tools(tmp_path, {PAGE: html_answer()}, spn=False)
    row = ca.process_url(PAGE, tools)
    assert wayback.spn_urls == []
    digest = ca.sha256_bytes(HTML)
    assert row["local_path"] == f"copies/{digest}.html.gz"
    assert gzip.decompress((tmp_path / row["local_path"]).read_bytes()) == HTML
    assert row["sha256"] == digest
    assert "SPN off" in row["wayback_reason"]


def test_walled_page_never_goes_to_spn(tmp_path: Path) -> None:
    tools, _, wayback, _ = make_tools(tmp_path, {PAGE: (403, {}, b"denied")})
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_wall"
    assert row["sha256"] is None
    assert wayback.spn_urls == []
    assert row["local_path"] is None
    assert "A_wall" in row["wayback_reason"]
    assert row["text_chars"] == 0


def test_robots_refusal_is_recorded(tmp_path: Path) -> None:
    pages = {
        "https://site.example/robots.txt": (200, {}, b"User-agent: *\nDisallow: /\n"),
        PAGE: html_answer(),
    }
    tools, web, _, _ = make_tools(tmp_path, pages)
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_robots"
    assert PAGE not in web.calls


def test_closed_page_with_snapshot_reads_the_snapshot(tmp_path: Path) -> None:
    raw = f"https://web.archive.org/web/20260101000000id_/{PAGE}"
    pages = {PAGE: (403, {}, b"denied"), raw: html_answer()}
    tools, _, _, _ = make_tools(tmp_path, pages, snapshots={PAGE: "20260101000000"})
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_wall"
    assert row["sha256"] is None
    assert row["snapshot_sha256"] == ca.sha256_bytes(HTML)
    assert row["text_source"] == "wayback"
    assert row["text_chars"] > 100


def test_gone_page_is_recorded(tmp_path: Path) -> None:
    tools, _, _, _ = make_tools(tmp_path, {})
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_gone"
    assert row["status"] == 404


def test_transport_error_is_recorded(tmp_path: Path) -> None:
    tools, _, _, _ = make_tools(tmp_path, {})

    def boom(url: str, byte_range: str | None = None) -> Any:
        raise RuntimeError("bad url")

    tools.fetch = boom
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_error"
    assert "bad url" in row["note"]


# ---------------------------------------------------------------------------------------
# Text extraction
# ---------------------------------------------------------------------------------------


def test_pdf_text_and_empty_pdf(tmp_path: Path) -> None:
    url = "https://site.example/doc.pdf"
    scan = "https://site.example/scan.pdf"
    good = make_pdf(
        ["Le budget de la defense augmente de dix pour cent en 2027,", "selon le rapport."]
    )
    pages = {
        url: (200, {"content-type": "application/pdf"}, good),
        scan: (200, {"content-type": "application/pdf"}, make_pdf([])),
    }
    tools, _, _, _ = make_tools(tmp_path, pages, spn=False)
    row = ca.process_url(url, tools)
    empty = ca.process_url(scan, tools)
    assert row["kind"] == "pdf"
    assert row["pdf_has_text"] is True
    assert row["pdf_pages"] == 1
    assert row["local_path"].endswith(".pdf.gz")
    assert "budget de la defense" in (tools.text_dir / row["text_file"]).read_text()
    assert empty["pdf_has_text"] is False
    assert empty["text_file"] is None
    assert empty["text_chars"] == 0


def test_strip_tags_skips_scripts() -> None:
    text = ca.strip_tags("<html><script>var a=1;</script><p>Un</p><p>Deux &amp; trois</p></html>")
    assert text == "Un\nDeux & trois"


# ---------------------------------------------------------------------------------------
# run: resume, limit, ids
# ---------------------------------------------------------------------------------------


def test_run_resumes_and_flushes(tmp_path: Path) -> None:
    urls = [f"https://site.example/p{i}" for i in range(4)]
    pages = {u: html_answer() for u in urls}
    tools, web, _, _ = make_tools(tmp_path, pages, snapshots={u: "20260101000000" for u in urls})
    ledger = tmp_path / "archive" / "ledger.jsonl"
    lines: list[str] = []
    first = ca.run_archive(urls, ledger, tools, limit=2, echo=lines.append)
    assert first["processed"] == 2
    assert len(ledger.read_text().splitlines()) == 2
    # A crash can leave a partial last line. The reader skips it.
    with ledger.open("a", encoding="utf-8") as handle:
        handle.write('{"url": "https://site.exa')
    seen = len([c for c in web.calls if not c.endswith("robots.txt")])
    second = ca.run_archive(urls, ledger, tools)
    assert second["processed"] == 2
    assert second["already_in_ledger"] == 2
    assert len([c for c in web.calls if not c.endswith("robots.txt")]) == seen + 2
    assert set(ca.read_ledger(ledger)) == set(urls)
    third = ca.run_archive(urls, ledger, tools)
    assert third["processed"] == 0
    assert len(lines) == 2


def test_run_redo_appends_and_last_line_wins(tmp_path: Path) -> None:
    tools, _, _, _ = make_tools(tmp_path, {PAGE: html_answer()}, snapshots={PAGE: "20260101000000"})
    ledger = tmp_path / "ledger.jsonl"
    ca.run_archive([PAGE], ledger, tools)
    ca.run_archive([PAGE], ledger, tools, redo=True)
    assert len(ledger.read_text().splitlines()) == 2
    assert len(ca.read_ledger(ledger)) == 1


def test_select_urls_by_ids() -> None:
    records = [
        {"id": "c1", "citations": [{"id": "x1", "url": "https://a.example/1"}]},
        {"id": "c2", "citations": [{"id": "x2", "url": "https://a.example/2#f"}]},
        {"id": "c3", "citations": [{"id": "x3", "url": "https://a.example/3"}]},
    ]
    assert ca.select_urls(records) == [f"https://a.example/{i}" for i in (1, 2, 3)]
    assert ca.select_urls(records, ["c1", "x3"]) == ["https://a.example/1", "https://a.example/3"]
    assert ca.select_urls(records, ["https://a.example/2"]) == ["https://a.example/2"]


# ---------------------------------------------------------------------------------------
# apply
# ---------------------------------------------------------------------------------------


def _sample_envelope(count: int = 2) -> dict[str, Any]:
    path = REPO_ROOT / "data" / "processed" / "claims.json"
    if not path.exists():
        pytest.skip("claims.json is not in this checkout")
    envelope = ca._load_envelope(path)
    envelope["records"] = [r for r in envelope["records"] if r.get("citations")][:count]
    return envelope


def test_apply_fills_archive_fields_and_validates() -> None:
    envelope = _sample_envelope()
    first = envelope["records"][0]["citations"][0]
    second = envelope["records"][0]["citations"][-1]
    # The sample comes from the live claims, which already hold archive fields (v0.3.3).
    for citation in (first, second):
        citation["archive_sha256"] = None
        citation["archive_local_path"] = None
    first["archive_url"] = None
    first_url = ca.normalise_url(first["url"])
    ledger = {
        first_url: {
            "url": first_url,
            "wayback_url": "https://web.archive.org/web/20260101000000/" + first_url,
            "sha256": "a" * 64,
            "local_path": None,
        }
    }
    if second is not first:
        second["archive_url"] = "https://web.archive.org/web/2020/x"
        second_url = ca.normalise_url(second["url"])
        ledger[second_url] = {
            "url": second_url,
            "wayback_url": "https://web.archive.org/web/20260101000000/new",
            "snapshot_sha256": "b" * 64,
            "local_path": "data/cache/citation-archive/" + "b" * 64 + ".pdf.gz",
        }
    counts = ca.apply_ledger(envelope, ledger)
    ca.validate_records(envelope)
    assert first["archive_url"].startswith("https://web.archive.org/web/20260101000000/")
    assert first["archive_sha256"] == "a" * 64
    if second is not first:
        assert second["archive_url"] == "https://web.archive.org/web/2020/x"  # kept
        assert second["archive_sha256"] == "b" * 64
        assert second["archive_local_path"].endswith(".pdf.gz")
    assert counts["archive_url_set"] >= 1


def test_apply_command_writes_same_envelope(tmp_path: Path) -> None:
    envelope = _sample_envelope(1)
    claims = tmp_path / "claims.json"
    ca._save_envelope(claims, envelope)
    url = ca.normalise_url(envelope["records"][0]["citations"][0]["url"])
    ledger = tmp_path / "ledger.jsonl"
    ledger.write_text(
        json.dumps(
            {"url": url, "wayback_url": "https://web.archive.org/web/1/x", "sha256": "c" * 64}
        )
        + "\n"
    )
    out = tmp_path / "out.json"
    result = CliRunner().invoke(
        ca.app, ["apply", "--claims", str(claims), "--ledger", str(ledger), "--out", str(out)]
    )
    assert result.exit_code == 0, result.output
    written = json.loads(out.read_text(encoding="utf-8"))
    assert list(written) == list(envelope)
    assert written["records"][0]["citations"][0]["archive_sha256"] == "c" * 64
    ca.validate_records(written)


# ---------------------------------------------------------------------------------------
# verbatim
# ---------------------------------------------------------------------------------------

PAGE_TEXT = (
    "Le gouvernement a présenté hier un projet de loi. Selon le texte, l’âge légal de départ "
    "à la retraite passera progressivement de 62 à 64 ans d’ici 2030, tandis que la durée de "
    "cotisation sera accélérée. Les syndicats ont dénoncé une réforme injuste.\n\n"
    "Par ailleurs, le ministre de l'Économie a rappelé que le déficit public atteindrait "
    "5,5 % du PIB en 2024 si aucune mesure n'était prise."
)


def index(text: str = PAGE_TEXT) -> ca.PageIndex:
    return ca.PageIndex(text)


def test_exact_quote_with_accents_and_case_folded() -> None:
    excerpt = (
        "L'AGE LEGAL de depart a la retraite passera progressivement de 62 a 64 ans d'ici 2030"
    )
    match, similarity, tokens = ca.find_quote(excerpt, index())
    assert match is not None
    assert match.kind == "exact"
    assert similarity == 1.0
    assert (
        match.quote
        == "l’âge légal de départ à la retraite passera progressivement de 62 à 64 ans d’ici 2030"
    )
    assert match.quote in PAGE_TEXT  # an exact substring of the original text
    assert PAGE_TEXT[match.start : match.end] == match.quote


def test_partial_quote_with_one_changed_word() -> None:
    excerpt = (
        "l'âge légal de départ à la retraite passera lentement de 62 à 64 ans d'ici 2030, "
        "tandis que la durée de cotisation sera accélérée"
    )
    match, similarity, _ = ca.find_quote(excerpt, index())
    assert match is not None
    assert match.kind == "partial"
    assert 0.85 <= similarity < 1.0
    assert "progressivement" in match.quote  # the source word, not the coder's word
    assert match.quote in PAGE_TEXT


def test_pdf_line_breaks_and_hyphenation() -> None:
    text = (
        "Le rapport indique que la réforme de l'assurance chô-\nmage entrera en vigueur au\n"
        "premier janvier 2027 pour tous les\nnouveaux demandeurs d'emploi."
    )
    excerpt = (
        "la réforme de l'assurance chômage entrera en vigueur au premier janvier 2027 "
        "pour tous les nouveaux demandeurs d'emploi"
    )
    match, _, _ = ca.find_quote(excerpt, ca.PageIndex(text))
    assert match is not None
    assert match.kind == "exact"
    assert match.quote.startswith("la réforme de l'assurance chô-\nmage")
    assert match.quote in text


def test_soft_hyphen_in_page_text() -> None:
    text = "Le gou\u00advernement annonce une baisse des impôts pour les ménages modestes dès 2026."
    match, _, _ = ca.find_quote(
        "gouvernement annonce une baisse des impôts pour les ménages", ca.PageIndex(text)
    )
    assert match is not None
    assert match.kind == "exact"


def test_paraphrase_is_not_a_quote() -> None:
    excerpt = (
        "Les partis de gauche critiquent la réforme des retraites car ils pensent que "
        "travailler plus longtemps est injuste pour les ouvriers"
    )
    match, similarity, _ = ca.find_quote(excerpt, index())
    assert match is None
    assert similarity < 0.85


def test_negative_fragments_far_apart_do_not_merge() -> None:
    text = (
        "Le déficit public atteindrait cinq points du PIB cette année selon les calculs. "
        + "Texte de remplissage sans intérêt. " * 40
        + "Les syndicats ont dénoncé une réforme injuste devant le ministère."
    )
    excerpt = (
        "le déficit public atteindrait cinq points du PIB cette année selon les calculs "
        "les syndicats ont dénoncé une réforme injuste devant le ministère"
    )
    match, _, _ = ca.find_quote(excerpt, ca.PageIndex(text))
    assert match is None


def test_short_exact_and_too_short() -> None:
    page = index()
    match, _, _ = ca.find_quote("déficit public atteindrait 5,5 % du PIB", page)
    assert match is not None and match.kind == "exact"
    short, _, tokens = ca.find_quote("déficit public", page)
    assert short is None and tokens == 2


def test_apply_verbatim_counts_and_never_overwrites(tmp_path: Path) -> None:
    url_a, url_b, url_c = (f"https://s.example/{n}" for n in "abc")
    text_dir = tmp_path / "text"
    text_dir.mkdir()
    (text_dir / f"{ca.url_key(url_a)}.txt").write_text(PAGE_TEXT, encoding="utf-8")
    envelope = {
        "records": [
            {
                "id": "c1",
                "citations": [
                    {
                        "id": "k-exact",
                        "url": url_a,
                        "title": "Titre A",
                        "excerpt": "le déficit public atteindrait 5,5 % du PIB en 2024 si aucune",
                    },
                    {
                        "id": "k-para",
                        "url": url_a,
                        "title": "Titre A",
                        "excerpt": "les syndicats sont très en colère contre ce projet",
                    },
                    {
                        "id": "k-title",
                        "url": url_a,
                        "title": "Réforme des retraites",
                        "excerpt": "Réforme des retraites",
                    },
                    {"id": "k-none", "url": url_a, "title": "Titre A"},
                    {
                        "id": "k-set",
                        "url": url_a,
                        "title": "T",
                        "verbatim_quote": "déjà",
                        "excerpt": "le déficit public atteindrait 5,5 % du PIB",
                    },
                    {
                        "id": "k-notext",
                        "url": url_b,
                        "title": "B",
                        "excerpt": "un texte quelconque assez long pour être cherché dans la page",
                    },
                    {"id": "k-short", "url": url_a, "title": "T", "excerpt": "déficit public"},
                ],
            },
            {
                "id": "c2",
                "citations": [{"id": "k-c", "url": url_c, "title": "C", "excerpt": "x y z"}],
            },
        ]
    }
    ledger = {url_a: {"url": url_a, "text_file": f"{ca.url_key(url_a)}.txt"}}
    report = ca.apply_verbatim(envelope, ledger, text_dir)
    counts = report["counts"]
    assert counts["exact"] == 1
    assert counts["not_found"] == 1
    assert counts["title_only"] == 1
    assert counts["no_excerpt"] == 1
    assert counts["already_set"] == 1
    assert counts["no_text"] == 2
    assert counts["short"] == 1
    quotes = {c["id"]: c.get("verbatim_quote") for c in envelope["records"][0]["citations"]}
    assert quotes["k-exact"] in PAGE_TEXT
    assert quotes["k-set"] == "déjà"
    assert quotes["k-para"] is None
    assert quotes["k-title"] is None


# ---------------------------------------------------------------------------------------
# recheck, CLI
# ---------------------------------------------------------------------------------------


def test_recheck_pairs(tmp_path: Path) -> None:
    records = [
        {
            "id": "c1",
            "citations": [
                {"id": "k1", "url": "https://a.example/1"},
                {"id": "k2", "url": "https://a.example/2"},
                {"id": "k3", "url": "https://a.example/3"},
            ],
        }
    ]
    ledger = {
        "https://a.example/1": {
            "fetch_code": "OK",
            "status": 200,
            "text_chars": 900,
            "wayback_url": "w",
        },
        "https://a.example/2": {
            "fetch_code": "A_wall",
            "status": 403,
            "text_chars": 0,
            "wayback_reason": "no_snapshot",
        },
    }
    pairs_file = tmp_path / "pairs.txt"
    pairs_file.write_text("# pairs\nc1,k1\nc1 k2\nc1\tk3\nc9,k9\n")
    result = ca.recheck_pairs(records, ledger, ca.read_pairs(pairs_file))
    states = [i["state"] for i in result["items"]]
    assert states == ["checked", "checked", "not_in_ledger", "pair_not_in_claims"]
    assert result["items"][0]["opened"] and result["items"][0]["has_text"]
    assert not result["items"][1]["opened"] and not result["items"][1]["wayback"]
    assert result["counts"]["opened"] == 1 and result["counts"]["not_opened"] == 1


def test_read_pairs_json(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    path.write_text(json.dumps([["c1", "k1"], {"claim_id": "c2", "citation_id": "k2"}]))
    assert ca.read_pairs(path) == [("c1", "k1"), ("c2", "k2")]


def test_cli_lists_four_commands() -> None:
    result = CliRunner().invoke(ca.app, ["--help"])
    assert result.exit_code == 0
    for name in ("run", "apply", "verbatim", "recheck"):
        assert name in result.output


def test_soft_wall_page_counts_as_wall(tmp_path: Path) -> None:
    wall = html_answer(b"<html><body>This website requires JS enabled and cookies</body></html>")
    tools, _, wayback, _ = make_tools(tmp_path, {PAGE: wall})
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_wall"
    assert row["status"] == 200
    assert row["sha256"] is None
    assert row["text_file"] is None
    assert row["local_path"] is None
    assert wayback.spn_urls == []
    assert "soft wall" in row["note"]


def test_wayback_snapshot_that_is_a_wall_is_not_kept(tmp_path: Path) -> None:
    raw = f"https://web.archive.org/web/20260101000000id_/{PAGE}"
    wall = html_answer(b"<html><body>This website requires JS enabled and cookies</body></html>")
    tools, _, _, _ = make_tools(
        tmp_path, {PAGE: wall, raw: wall}, snapshots={PAGE: "20260101000000"}
    )
    row = ca.process_url(PAGE, tools)
    assert row["fetch_code"] == "A_wall"
    assert row["wayback_url"] is None
    assert row["snapshot_sha256"] is None
    assert row["text_file"] is None
    assert "wall page" in row["wayback_reason"]
