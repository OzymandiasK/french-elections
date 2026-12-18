"""Offline tests of the freeze scripts (protocol v1, sections 2 and 3.1).

No network. A fake web gives fixture bytes. Fake runners replace ``yt-dlp``.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from french_elections.ingestion.youtube import CaptionNotFoundError, TranscriptSegment
from french_elections.retrieval import clean, core, freeze

FIX = Path(__file__).parent / "fixtures" / "retrieval" / "freeze"
SEED = "fe-retrieval-v1-2026-12-19"
T0 = "2026-12-19T00:00:00+01:00"
SLEEPS: list[float] = []

ATTAL = {
    "id": "attal",
    "name": "Gabriel Attal",
    "title_key": "attal",
    "slug_key": "attal",
    "official_hosts": ["a.example", "b.example"],
    "host_roles": {"a.example": "campaign", "b.example": "party"},
}
LEPEN = {
    "id": "lepen",
    "name": "Marine Le Pen",
    "title_key": "le pen",
    "slug_key": "le-pen",
    "official_hosts": ["c.example"],
}
FRAME: dict[str, Any] = {
    "candidates": [ATTAL, LEPEN],
    "streams": {
        "O": {"page_cap_per_candidate": 6},
        "V": {
            "min_seconds": 600,
            "cap_per_candidate_and_group": 8,
            "newest": 4,
            "playlist_end": 120,
            "groups": [
                {"group": "public", "channels": [{"handle": "chanA"}, {"handle": "chanB"}]},
                {"group": "other", "channels": [{"handle": "chanC"}]},
            ],
        },
        "P": {"document_cap_per_candidate": 3},
        "W": {
            "cap_per_candidate_and_group": 10,
            "newest": 5,
            "hosts": [
                {"host": "p.example", "group": "g1", "sitemap": "https://p.example/index.xml"},
                {"host": "q.example", "group": "g1", "sitemap": "https://q.example/index.xml"},
            ],
        },
    },
}


# ---------------------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------------------


def page(
    title: str,
    paragraphs: list[str] | None = None,
    published: str | None = None,
    ld: str | None = None,
    time: str | None = None,
    closed: bool = False,
    links: tuple[str, ...] = (),
) -> bytes:
    head = f"<title>{title}</title>"
    if published:
        head += f'<meta property="article:published_time" content="{published}">'
    if ld:
        data = json.dumps({"@type": "NewsArticle", "datePublished": ld})
        head += f'<script type="application/ld+json">{data}</script>'
    if closed:
        head += '<script type="application/ld+json">{"isAccessibleForFree": false}</script>'
    paragraphs = paragraphs or [
        f"Voici le texte principal de la page {title}, assez long pour que l'extraction le garde.",
        "Nous voulons baisser les impots et renforcer la securite des Francais dans chaque ville.",
    ]
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    if time:
        body += f'<time datetime="{time}">date</time>'
    body += "".join(f'<a href="{link}">lien</a>' for link in links)
    article = f"<article><h1>{title}</h1>{body}</article>"
    return f"<html><head>{head}</head><body>{article}</body></html>".encode()


def urlset(entries: list[tuple[str, str | None]]) -> bytes:
    rows = "".join(
        f"<url><loc>{u}</loc>" + (f"<lastmod>{m}</lastmod>" if m else "") + "</url>"
        for u, m in entries
    )
    return f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>'.encode()


def sitemap_index(children: list[tuple[str, str | None]]) -> bytes:
    rows = "".join(
        f"<sitemap><loc>{u}</loc>" + (f"<lastmod>{m}</lastmod>" if m else "") + "</sitemap>"
        for u, m in children
    )
    return f'<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</sitemapindex>'.encode()


class Web:
    """A fake ``Fetch``: a dict of URL to bytes, with ranges and a Wayback handler."""

    def __init__(self, pages: dict[str, bytes] | None = None) -> None:
        self.pages = dict(pages or {})
        self.captures: dict[str, str] = {}
        self.calls: list[str] = []

    def __call__(self, url: str, byte_range: str | None = None) -> freeze.Fetched:
        self.calls.append(url)
        if url.startswith(freeze.CDX_API):
            target = next(
                (
                    u
                    for u in self.captures
                    if f"url={u.replace(':', '%3A').replace('/', '%2F')}" in url
                ),
                None,
            )
            rows = [["timestamp"]] + ([[self.captures[target]]] if target else [])
            return freeze.Fetched(url, 200, json.dumps(rows).encode(), "OK")
        body = self.pages.get(url)
        if body is None:
            return freeze.Fetched(url, 404, b"", "A_gone")
        if byte_range:
            spec = byte_range.removeprefix("bytes=")
            if spec.startswith("-"):
                body = body[-int(spec[1:]) :]
            else:
                start, end = spec.split("-")
                body = body[int(start) : int(end) + 1]
        return freeze.Fetched(url, 200, body, "OK")


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    path = tmp_path / "run"
    path.mkdir()
    core.write_json(path / "run.json", {"run_id": "test-run", "t0": T0, "seed": SEED})
    return path


def official_world() -> Web:
    """Two hosts. a.example has 8 sitemap pages, b.example has 2."""
    web = Web()
    a = [
        ("https://a.example/programme/economie", "2024-09-01"),
        ("https://a.example/actualite/1", "2026-12-01"),
        ("https://a.example/actualite/2", "2026-11-01"),
        ("https://a.example/actualite/3", "2026-10-01"),
        ("https://a.example/actualite/4", "2026-09-01"),
        ("https://a.example/actualite/5", "2026-08-01"),
        ("https://a.example/mentions-legales", "2026-12-01"),
        ("https://a.example/tag/economie", "2026-12-01"),
        ("https://a.example/federations/nord", "2026-12-01"),
        ("https://a.example/projet/securite", "2024-08-01"),
        ("https://a.example/photo.jpg", None),
        ("https://other.example/actualite/9", "2026-12-01"),
    ]
    web.pages["https://a.example/sitemap.xml"] = urlset(a)
    b = [("https://b.example/actu/1", "2026-12-05"), ("https://b.example/actu/2", "2026-12-04")]
    web.pages["https://b.example/sitemap.xml"] = urlset(b)
    for url, _ in a + b:
        web.pages[url] = page(f"Page {url}", published="2025-05-05T10:00:00+02:00")
    return web


# ---------------------------------------------------------------------------------------
# Polite fetch
# ---------------------------------------------------------------------------------------


class FakeTransport:
    def __init__(self, answers: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.answers = answers
        self.calls: list[tuple[str, dict[str, str]]] = []

    def __call__(self, url: str, headers: Any) -> tuple[int, dict[str, str], bytes]:
        self.calls.append((url, dict(headers)))
        return self.answers.get(url, (404, {}, b""))


def test_robots_refusal(tmp_path: Path) -> None:
    transport = FakeTransport(
        {
            "https://s.example/robots.txt": (200, {}, b"User-agent: *\nDisallow: /private\n"),
            "https://s.example/public": (200, {}, b"<html>ok</html>"),
            "https://s.example/private/x": (200, {}, b"secret"),
        }
    )
    fetcher = freeze.PoliteFetcher(
        transport, tmp_path / "cache", freeze.Throttle(0, sleep=SLEEPS.append)
    )
    assert fetcher("https://s.example/private/x").code == "A_robots"
    assert fetcher("https://s.example/public").code == "OK"
    assert all(url != "https://s.example/private/x" for url, _ in transport.calls)
    agent = transport.calls[0][1]["User-Agent"]
    assert "@" not in agent
    assert agent == freeze.USER_AGENT


def test_robots_403_means_refused(tmp_path: Path) -> None:
    transport = FakeTransport({"https://w.example/robots.txt": (403, {}, b"no")})
    fetcher = freeze.PoliteFetcher(
        transport, tmp_path / "cache", freeze.Throttle(0, sleep=SLEEPS.append)
    )
    assert fetcher("https://w.example/page").code == "A_robots"


def test_two_second_wait_per_host(tmp_path: Path) -> None:
    now = [100.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        now[0] += seconds

    transport = FakeTransport(
        {
            "https://h1.example/robots.txt": (404, {}, b""),
            "https://h1.example/a": (200, {}, b"a"),
            "https://h1.example/b": (200, {}, b"b"),
            "https://h2.example/robots.txt": (404, {}, b""),
            "https://h2.example/a": (200, {}, b"a"),
        }
    )
    throttle = freeze.Throttle(2.0, clock=lambda: now[0], sleep=sleep)
    fetcher = freeze.PoliteFetcher(transport, tmp_path / "cache", throttle)
    fetcher("https://h1.example/a")  # robots.txt, then the page: one wait
    fetcher("https://h1.example/b")
    assert sleeps == [2.0, 2.0]
    fetcher("https://h2.example/a")  # another host: robots.txt and page wait once
    assert sleeps == [2.0, 2.0, 2.0]


def test_codes_and_cache(tmp_path: Path) -> None:
    transport = FakeTransport(
        {
            "https://x.example/robots.txt": (404, {}, b""),
            "https://x.example/ok": (200, {}, b"<html>fine</html>"),
            "https://x.example/wall": (403, {}, b""),
            "https://x.example/pay": (402, {}, b""),
            "https://x.example/many": (429, {}, b""),
            "https://x.example/chal": (200, {}, b"<html><title>Just a moment...</title></html>"),
            "https://x.example/err": (500, {}, b""),
        }
    )
    fetcher = freeze.PoliteFetcher(
        transport, tmp_path / "cache", freeze.Throttle(0, sleep=SLEEPS.append)
    )
    codes = {name: fetcher(f"https://x.example/{name}").code for name in
             ["ok", "wall", "pay", "many", "chal", "err", "missing"]}  # fmt: skip
    assert codes == {"ok": "OK", "wall": "A_wall", "pay": "A_wall", "many": "A_wall",
                     "chal": "A_wall", "err": "A_error", "missing": "A_gone"}  # fmt: skip
    before = len(transport.calls)
    assert fetcher("https://x.example/ok").body == b"<html>fine</html>"
    assert len(transport.calls) == before  # the raw cache answers


def test_redirect_obeys_robots(tmp_path: Path) -> None:
    transport = FakeTransport(
        {
            "https://r.example/robots.txt": (404, {}, b""),
            "https://r.example/go": (301, {"location": "https://t.example/in"}, b""),
            "https://t.example/robots.txt": (200, {}, b"User-agent: *\nDisallow: /"),
            "https://t.example/in": (200, {}, b"x"),
        }
    )
    fetcher = freeze.PoliteFetcher(
        transport, tmp_path / "cache", freeze.Throttle(0, sleep=SLEEPS.append)
    )
    assert fetcher("https://r.example/go").code == "A_robots"


# ---------------------------------------------------------------------------------------
# Small rules
# ---------------------------------------------------------------------------------------


def test_sitemap_index_and_gz() -> None:
    web = Web()
    web.pages["https://s.example/index.xml"] = sitemap_index(
        [
            ("https://s.example/2023-01.xml", "2023-01-31"),
            ("https://s.example/2024-08.xml.gz", "2024-08-31"),
            ("https://s.example/plain.xml", "2025-01-01"),
        ]
    )
    web.pages["https://s.example/2023-01.xml"] = urlset([("https://s.example/old", "2023-01-01")])
    web.pages["https://s.example/2024-08.xml.gz"] = gzip.compress(
        urlset(
            [("https://s.example/gz-page", "2024-08-30"), ("https://s.example/stale", "2024-01-01")]
        )
    )
    web.pages["https://s.example/plain.xml"] = urlset([("https://s.example/plain-page", None)])
    urls, status = freeze.read_sitemaps(web, ["https://s.example/index.xml"], core.WINDOW_START)
    assert status == 200
    assert urls == {"https://s.example/gz-page": "2024-08-30", "https://s.example/plain-page": None}
    assert "https://s.example/2023-01.xml" not in web.calls  # pruned by lastmod and year
    everything, _ = freeze.read_sitemaps(web, ["https://s.example/index.xml"])
    assert "https://s.example/old" in everything


@pytest.mark.parametrize(
    "path",
    [
        "/mentions-legales", "/politique-de-confidentialite", "/don", "/faire-un-don",
        "/boutique/tee-shirt", "/connexion", "/tag/economie", "/auteur/jean",
        "/federations/nord", "/fr/mentions-legales", "/image.png",
    ],
)  # fmt: skip
def test_excluded_paths(path: str) -> None:
    assert not freeze.keep_official_url(f"https://www.a.example{path}", "a.example")


def test_kept_paths() -> None:
    assert freeze.keep_official_url("https://www.a.example/programme", "a.example")
    assert freeze.keep_official_url("https://a.example/compte-rendu-reunion", "a.example")
    assert freeze.keep_official_url("https://a.example/files/plan.pdf", "a.example")
    assert not freeze.keep_official_url("https://sub.a.example/programme", "a.example")


def test_split_cap() -> None:
    assert freeze.split_cap(300, [500, 500]) == [150, 150]
    assert freeze.split_cap(300, [500, 40]) == [260, 40]
    assert freeze.split_cap(300, [10, 20]) == [10, 20]
    assert freeze.split_cap(5, [9, 9]) == [3, 2]
    assert freeze.split_cap(300, [0, 500]) == [0, 300]


def test_rank_priority_then_newest_then_seed() -> None:
    pool = {
        "https://a.example/news/old": "2024-01-01",
        "https://a.example/news/new": "2026-01-01",
        "https://a.example/programme/x": "2023-01-01",
        "https://a.example/undated/1": None,
        "https://a.example/undated/2": None,
    }
    ranked = freeze.rank_pages(pool, SEED)
    assert ranked[:3] == [
        "https://a.example/programme/x",
        "https://a.example/news/new",
        "https://a.example/news/old",
    ]
    tail = sorted(ranked[3:], key=lambda u: core.order_key(SEED, u))
    assert ranked[3:] == tail


def test_to_date_and_old_programme() -> None:
    assert clean.to_date("2024-07-07T23:30:00Z") == date(2024, 7, 8)  # Paris time
    assert clean.to_date("2025-03-01") == date(2025, 3, 1)
    assert clean.to_date("not a date") is None
    assert freeze.old_programme("/programme-2022")
    assert freeze.old_programme("Programme présidentiel 2017")
    assert freeze.old_programme("Marine 2022 : la présidentielle")
    assert not freeze.old_programme("Programme 2022-2027")
    assert not freeze.old_programme("Notre programme")
    assert not freeze.old_programme("Réunion de 2022")


# ---------------------------------------------------------------------------------------
# Stream O and the dates
# ---------------------------------------------------------------------------------------


def test_official_order_caps_and_host_roles(run_dir: Path) -> None:
    web = official_world()
    rows = freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, web)
    taken = [r for r in rows if r["taken"]]
    by_host = {h: [r for r in taken if r["group"] == h] for h in ("a.example", "b.example")}
    assert len(by_host["a.example"]) == 4 and len(by_host["b.example"]) == 2  # 6 places: 4 + 2
    first = [r["url"] for r in rows if r["group"] == "a.example"][:2]
    assert first == ["https://a.example/programme/economie", "https://a.example/projet/securite"]
    newest = [r["url"] for r in rows if r["group"] == "a.example" and r["rank"] in (3, 4)]
    assert newest == ["https://a.example/actualite/1", "https://a.example/actualite/2"]
    over = [r for r in rows if r["code"] == "D_over_limit"]
    assert {r["url"] for r in over} == {f"https://a.example/actualite/{n}" for n in (3, 4, 5)}
    urls = {r["url"] for r in rows}
    assert not any("mentions-legales" in u or "/tag/" in u or "federations" in u for u in urls)
    assert "https://other.example/actualite/9" not in urls
    assert {r["host_role"] for r in rows if r["group"] == "a.example"} == {"campaign"}
    assert {r["host_role"] for r in rows if r["group"] == "b.example"} == {"party"}
    assert all(r["stream"] == "O" and r["date_basis"] == "published" for r in taken)


def test_free_places_go_to_the_other_host(run_dir: Path) -> None:
    web = official_world()
    web.pages["https://b.example/sitemap.xml"] = urlset([("https://b.example/actu/1", None)])
    rows = freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, web)
    taken = [r["group"] for r in rows if r["taken"]]
    assert taken.count("b.example") == 1 and taken.count("a.example") == 5


def test_pdf_counts_as_one_page(run_dir: Path) -> None:
    web = Web()
    web.pages["https://c.example/sitemap.xml"] = urlset(
        [("https://c.example/news/1", "2026-01-01"), ("https://c.example/news/2", "2025-01-01")]
    )
    link = "https://c.example/files/programme-complet.pdf"
    web.pages["https://c.example/news/1"] = page(
        "Nouvelle un", links=(link,), published="2026-01-01"
    )
    web.pages["https://c.example/news/2"] = page("Nouvelle deux", published="2025-01-01")
    web.pages[link] = (FIX / "programme.pdf").read_bytes()
    frame = {**FRAME, "streams": {**FRAME["streams"], "O": {"page_cap_per_candidate": 2}}}
    rows = freeze.freeze_official(frame, LEPEN, SEED, run_dir, web)
    by_url = {r["url"]: r for r in rows}
    assert by_url[link]["type"] == "pdf" and by_url[link]["taken"]
    assert by_url[link]["title"] == "Programme national"
    assert by_url["https://c.example/news/1"]["taken"]
    assert by_url["https://c.example/news/2"]["code"] == "D_over_limit"
    assert sum(r["taken"] for r in rows) == 2


def test_home_links_when_no_sitemap(run_dir: Path) -> None:
    web = Web()
    web.pages["https://c.example/"] = page("Accueil", links=("/a", "/boutique/x", "/b.pdf"))
    web.pages["https://c.example/a"] = page("A", links=("/deep",), published="2026-01-01")
    web.pages["https://c.example/deep"] = page("Deep", published="2026-01-02")
    web.pages["https://c.example/b.pdf"] = (FIX / "programme.pdf").read_bytes()
    rows = freeze.freeze_official(FRAME, LEPEN, SEED, run_dir, web)
    urls = {r["url"] for r in rows if r["taken"]}
    assert urls == {"https://c.example/a", "https://c.example/deep", "https://c.example/b.pdf"}
    queries = core.load_json(run_dir / "parts" / "O-lepen.json")["queries"]
    assert queries[0]["tool"] == "home_links"


def test_date_rules(run_dir: Path) -> None:
    web = Web()
    base = "https://c.example"
    pages = {
        "meta": page("M", published="2024-07-07T23:30:00Z"),
        "ld": page("L", ld="2025-02-02T08:00:00+01:00"),
        "time": page("T", time="2025-03-03"),
        "undated": page("U"),
        "old-capture": page("O"),
        "no-capture": page("N"),
        "future": page("F", published="2027-01-10"),
        "programme-2022": page("Whatever"),
        "propositions": page("Programme présidentiel 2022"),
    }
    web.pages[f"{base}/sitemap.xml"] = urlset([(f"{base}/{n}", None) for n in pages])
    for name, body in pages.items():
        web.pages[f"{base}/{name}"] = body
    web.captures[f"{base}/undated"] = "20250310120000"
    web.captures[f"{base}/old-capture"] = "20230101000000"
    frame = {**FRAME, "streams": {**FRAME["streams"], "O": {"page_cap_per_candidate": 50}}}
    rows = {
        r["url"].rsplit("/", 1)[1]: r
        for r in freeze.freeze_official(frame, LEPEN, SEED, run_dir, web)
    }
    assert (rows["meta"]["date"], rows["meta"]["date_basis"]) == ("2024-07-08", "published")
    assert (rows["ld"]["date"], rows["ld"]["date_basis"]) == ("2025-02-02", "published")
    assert (rows["time"]["date"], rows["time"]["date_basis"]) == ("2025-03-03", "published")
    assert not rows["time"]["date_estimated"]
    assert (rows["undated"]["date"], rows["undated"]["date_basis"]) == ("2025-03-10", "wayback")
    assert rows["undated"]["date_estimated"]
    assert (rows["old-capture"]["date"], rows["old-capture"]["date_basis"]) == (
        "2024-07-08",
        "window_start",
    )
    assert (rows["no-capture"]["date"], rows["no-capture"]["date_basis"]) == ("2026-12-19", "t0")
    assert rows["future"]["code"] == "D_out_of_window"
    assert rows["programme-2022"]["code"] == "D_out_of_window"
    assert f"{base}/programme-2022" not in web.calls  # rejected before the fetch
    assert rows["propositions"]["code"] == "D_out_of_window"  # rejected by its title
    cdx = [c for c in web.calls if c.startswith(freeze.CDX_API)]
    assert len(cdx) == 3  # one request for each undated page, none for dated pages


# ---------------------------------------------------------------------------------------
# Stream W
# ---------------------------------------------------------------------------------------


def press_world() -> Web:
    web = Web()
    p_entries, q_entries = [], []
    for n in range(1, 13):
        url = f"https://p.example/politique/attal-{n:02d}"
        p_entries.append((url, f"2025-{n:02d}-15"))
        web.pages[url] = page(f"Attal {n}", published=f"2025-{n:02d}-15T09:00:00+01:00")
    q_entries.append(("https://q.example/actu/attal-nodate", "2025-06-01"))
    web.pages[q_entries[-1][0]] = page("Sans date")
    q_entries.append(("https://q.example/actu/attal-before", "2025-06-01"))
    web.pages[q_entries[-1][0]] = page("Avant", published="2024-06-01")
    q_entries.append(("https://q.example/actu/attal-closed", "2025-06-01"))
    web.pages[q_entries[-1][0]] = page(
        "Ferme", published="2025-06-01", closed=True, paragraphs=["Court."]
    )
    q_entries.append(("https://q.example/actu/attal-open", "2025-06-01"))
    web.pages[q_entries[-1][0]] = page(
        "Partie ouverte", published="2025-06-02", closed=True,
        paragraphs=[("Voici une partie ouverte longue. " * 20)],
    )  # fmt: skip
    p_entries += [
        ("https://p.example/tag/attal", "2025-01-01"),
        ("https://p.example/auteur/attal", "2025-01-01"),
        ("https://p.example/politique/macron-1", "2025-01-01"),
        ("https://p.example/politique/battalion-1", "2025-01-01"),
        ("https://p.example/politique/attal-ancien", "2023-01-01"),
    ]
    web.pages["https://p.example/index.xml"] = urlset(p_entries)
    web.pages["https://q.example/index.xml"] = urlset(q_entries)
    return web


def test_press_5_plus_5(run_dir: Path) -> None:
    web = press_world()
    rows = freeze.freeze_press(FRAME, ATTAL, SEED, run_dir, web)
    by_code: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_code.setdefault(row["code"], []).append(row)
    taken = sorted((r for r in rows if r["taken"]), key=lambda r: r["rank"])
    assert len(taken) == 10 and [r["rank"] for r in taken] == list(range(1, 11))
    assert all(r["group"] == "g1" and r["stream"] == "W" for r in rows)
    # 12 pages of p.example, 1 open page of q.example: 13 eligible, newest 5 first
    newest = [r["date"] for r in taken[:5]]
    assert newest == sorted(newest, reverse=True)
    assert newest[0] == "2025-12-15"
    rest_ids = [r["doc_id"] for r in taken[5:]]
    assert rest_ids == sorted(rest_ids, key=lambda d: core.order_key(SEED, d))
    assert len(by_code["D_over_limit"]) == 3
    assert [r["url"] for r in by_code["D_no_date"]] == ["https://q.example/actu/attal-nodate"]
    assert [r["url"] for r in by_code["D_out_of_window"]] == ["https://q.example/actu/attal-before"]
    assert [r["url"] for r in by_code["A_paywall"]] == ["https://q.example/actu/attal-closed"]
    urls = {r["url"] for r in rows}
    assert not urls & {
        "https://p.example/tag/attal", "https://p.example/politique/macron-1",
        "https://p.example/politique/battalion-1", "https://p.example/auteur/attal",
    }  # fmt: skip
    assert "https://p.example/politique/attal-ancien" not in urls  # lastmod before the window
    assert any(r["url"].endswith("attal-open") and r["taken"] for r in rows)  # open part is used


# ---------------------------------------------------------------------------------------
# Stream V
# ---------------------------------------------------------------------------------------


def vid(n: int) -> str:
    return f"vid{n:08d}"


class Runner:
    """A fake ``yt-dlp``. ``walled`` channels answer with an HTTP 429 text."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.walled: set[str] = set()
        self.meta: dict[str, dict[str, Any]] = {}
        self.channels: dict[str, list[dict[str, Any]]] = {}

    def __call__(self, args: list[str]) -> tuple[str, str]:
        self.calls.append(args)
        url = args[-1]
        if "--flat-playlist" in args:
            handle = url.split("/@")[1].split("/")[0]
            if handle in self.walled:
                return "", "ERROR: HTTP Error 429: Too Many Requests"
            return json.dumps({"entries": self.channels.get(handle, [])}), ""
        return json.dumps(self.meta[url.split("v=")[1]]), ""


def video_world() -> Runner:
    runner = Runner()
    entries = [
        {"id": vid(100), "title": "Gabriel Attal, trop court", "duration": 300},
        {"id": vid(101), "title": "Un autre invité", "duration": 1800},
    ]
    for n in range(1, 15):
        entries.append(
            {"id": vid(n), "title": f"Gabriel ATTAL face à la presse {n}", "duration": 1800}
        )
        day = f"2025{(n // 28) + 1:02d}{(n % 28) + 1:02d}"
        meta: dict[str, Any] = {"upload_date": day, "title": f"Attal {n}", "description": "d",
                                "subtitles": {"fr": [{}]}, "automatic_captions": {}}  # fmt: skip
        if n == 1:
            meta["upload_date"] = "20240501"
        if n == 2:
            meta["subtitles"] = {}
        if n == 5:
            meta["subtitles"], meta["automatic_captions"] = {}, {"fr-orig": [{}]}
        if n == 6:
            meta["subtitles"], meta["automatic_captions"] = {}, {"fr": [{}]}
            meta["language"] = "en"  # a machine translation of an English video
        runner.meta[vid(n)] = meta
    runner.channels["chanA"] = entries[:9]
    runner.channels["chanB"] = entries[9:]
    return runner


def guests_file(run_dir: Path, rows: list[dict[str, Any]], overrides: dict[str, str]) -> None:
    lines = [
        {"doc_id": r["doc_id"], "decision": overrides.get(r["video_id"], "guest"), "proof": "t",
         "banner_used": False, "checker": "test"}
        for r in rows if r["code"] == "OK"
    ]  # fmt: skip
    core.write_jsonl(run_dir / "guests.jsonl", lines)
    core.lock(run_dir, "guests.jsonl")


def fake_captions(url: str) -> list[TranscriptSegment]:
    return [TranscriptSegment(0.0, 2.0, "Bonjour"), TranscriptSegment(2.0, 4.0, f"à {url[-3:]}")]


def test_video_filters_and_4_plus_4(run_dir: Path, tmp_path: Path) -> None:
    runner = video_world()
    cache = tmp_path / "cache"
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, cache, SLEEPS.append)
    by_id = {r["video_id"]: r for r in rows}
    assert vid(100) not in by_id and vid(101) not in by_id  # too short, or no name in the title
    assert by_id[vid(1)]["code"] == "D_out_of_window"
    assert by_id[vid(2)]["code"] == "V_no_captions"
    assert by_id[vid(5)]["caption_lang"] == "fr-auto"
    assert by_id[vid(3)]["caption_lang"] == "fr"
    assert by_id[vid(6)]["code"] == "V_no_captions"  # automatic track of another language
    assert by_id[vid(3)]["date_basis"] == "upload" and by_id[vid(3)]["type"] == "video"
    assert freeze.write_guest_candidates(run_dir)
    candidates = list(core.read_jsonl(run_dir / "guest_candidates.jsonl"))
    assert {c["video_id"] for c in candidates} == {r["video_id"] for r in rows if r["code"] == "OK"}
    assert {"title", "description", "caption_lang", "date"} <= set(candidates[0])

    guests_file(run_dir, rows, {vid(3): "not_guest", vid(4): "unsure"})
    taken_rows = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, fake_captions, SLEEPS.append)
    by_id = {r["video_id"]: r for r in taken_rows}
    assert by_id[vid(3)]["code"] == "V_not_guest" and by_id[vid(4)]["code"] == "V_unsure"
    guests = [r for r in taken_rows if r["group"] == "public" and r["rank"]]
    # guests: videos 7..14 and 5 (6 has no usable captions): 9 videos, cap 8
    ranked = sorted(guests, key=lambda r: r["rank"])
    assert [r["video_id"] for r in ranked[:4]] == [vid(14), vid(13), vid(12), vid(11)]
    rest = [vid(n) for n in (5, 7, 8, 9, 10)]
    seeded = core.seeded_order(SEED, rest)
    assert [r["video_id"] for r in ranked[4:]] == seeded
    assert [r["code"] for r in ranked[:8]] == ["OK"] * 8 and all(r["taken"] for r in ranked[:8])
    assert ranked[8]["code"] == "D_over_limit" and not ranked[8]["taken"]
    doc = by_id[vid(14)]["doc_id"]
    segments = json.loads((run_dir / "text" / f"{doc}.json").read_text())
    assert segments == [[0.0, 2.0, "Bonjour"], [2.0, 4.0, "à 014"]]
    assert (run_dir / "text" / f"{doc}.txt").read_text() == "Bonjour à 014"
    queries = core.load_json(run_dir / "parts" / "V-attal.json")["queries"]
    assert {q["tool"] for q in queries} == {"yt_channel_search", "yt_metadata"}
    first = runner.calls[0]
    assert first[:4] == ["--flat-playlist", "-J", "--playlist-end", "120"]
    assert first[-1] == "https://www.youtube.com/@chanA/search?query=Gabriel%20Attal"


def test_video_wall_stops_the_channel_and_resumes(run_dir: Path, tmp_path: Path) -> None:
    runner = video_world()
    runner.walled = {"chanB"}
    cache = tmp_path / "cache"
    sleeps: list[float] = []
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, cache, sleeps.append)
    walls = [r for r in rows if r["code"] == "A_wall"]
    assert [r["outlet"] for r in walls] == ["chanB"]
    assert sleeps == [freeze.BACKOFF_SECONDS]
    state = core.load_json(run_dir / "state" / "V-list-attal.json")
    assert state["complete"] is False
    assert [q["http_code"] for q in state["queries"] if q["outlet"] == "chanB"] == [429]
    with pytest.raises(ValueError, match="not complete"):
        freeze.write_guest_candidates(run_dir)
    calls_a = sum(1 for c in runner.calls if "chanA" in c[-1])
    runner.walled = set()  # the wall is over: a new call goes on from the cache
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, cache, sleeps.append)
    assert not [r for r in rows if r["code"] == "A_wall"]
    assert core.load_json(run_dir / "state" / "V-list-attal.json")["complete"] is True
    assert sum(1 for c in runner.calls if "chanA" in c[-1]) == calls_a  # chanA came from the cache


def test_caption_wall_keeps_stored_captions(run_dir: Path, tmp_path: Path) -> None:
    runner = video_world()
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, tmp_path / "c", SLEEPS.append)
    guests_file(run_dir, rows, {})
    state = {"n": 0, "wall": True}

    def captions(url: str) -> list[TranscriptSegment]:
        state["n"] += 1
        if state["wall"] and state["n"] == 3:
            raise RuntimeError("HTTP Error 429: Too Many Requests")
        return fake_captions(url)

    sleeps: list[float] = []
    first = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, captions, sleeps.append)
    assert any(r["code"] == "A_wall" for r in first)
    assert sleeps == [freeze.BACKOFF_SECONDS]
    assert not (run_dir / "parts" / "V-attal.json").exists()
    state["wall"], state["n"] = False, 0
    second = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, captions, sleeps.append)
    assert not any(r["code"] == "A_wall" for r in second)
    assert state["n"] == 6  # 8 videos are taken; the 2 stored captions are not downloaded again
    assert (run_dir / "parts" / "V-attal.json").exists()


def test_caption_missing_gives_next_video_its_place(run_dir: Path, tmp_path: Path) -> None:
    runner = video_world()
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, tmp_path / "c", SLEEPS.append)
    guests_file(run_dir, rows, {})

    def captions(url: str) -> list[TranscriptSegment]:
        if url.endswith(vid(14)):
            raise CaptionNotFoundError("none")
        return fake_captions(url)

    out = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, captions, SLEEPS.append)
    by_id = {r["video_id"]: r for r in out}
    assert by_id[vid(14)]["code"] == "V_no_captions" and not by_id[vid(14)]["taken"]
    assert sum(r["taken"] for r in out) == 8


def test_take_videos_needs_the_lock(run_dir: Path, tmp_path: Path) -> None:
    runner = video_world()
    freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, tmp_path / "c", SLEEPS.append)
    with pytest.raises(ValueError, match="not locked"):
        freeze.take_videos(FRAME, ATTAL, SEED, run_dir, fake_captions, SLEEPS.append)


def test_guest_captions_come_before_the_guest_check_and_take_videos_reuses_them(
    run_dir: Path, tmp_path: Path
) -> None:
    runner = video_world()
    rows = freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, tmp_path / "c", SLEEPS.append)
    freeze.write_guest_candidates(run_dir)
    ok = [r for r in rows if r["code"] == "OK"]
    calls: list[str] = []

    def captions(url: str) -> list[TranscriptSegment]:
        calls.append(url)
        if url.endswith(vid(14)):
            raise CaptionNotFoundError("none")
        return fake_captions(url)

    # No guests.jsonl yet: the download needs no guest decision.
    counts = freeze.fetch_guest_captions(run_dir, captions=captions, sleep=SLEEPS.append)
    assert counts == {"downloaded": len(ok) - 1, "stored": 0, "failed": 1, "walled": 0}
    assert len(calls) == len(ok)
    assert len(list((run_dir / "text").glob("*.json"))) == len(ok) - 1
    # A second call downloads only the video that failed.
    calls.clear()
    counts = freeze.fetch_guest_captions(run_dir, captions=captions, sleep=SLEEPS.append)
    assert counts["stored"] == len(ok) - 1 and len(calls) == 1
    # take-videos does not download a stored caption again.
    guests_file(run_dir, rows, {})
    calls.clear()
    freeze.take_videos(FRAME, ATTAL, SEED, run_dir, captions, SLEEPS.append)
    assert all(u.endswith(vid(14)) for u in calls)  # only the video without stored captions


def test_guest_captions_stop_on_a_wall_and_keep_the_stored_files(
    run_dir: Path, tmp_path: Path
) -> None:
    runner = video_world()
    freeze.list_videos(FRAME, ATTAL, SEED, run_dir, runner, tmp_path / "c", SLEEPS.append)
    freeze.write_guest_candidates(run_dir)
    state = {"n": 0}

    def captions(url: str) -> list[TranscriptSegment]:
        state["n"] += 1
        if state["n"] == 3:
            raise RuntimeError("HTTP Error 429: Too Many Requests")
        return fake_captions(url)

    sleeps: list[float] = []
    counts = freeze.fetch_guest_captions(run_dir, captions=captions, sleep=sleeps.append)
    assert counts == {"downloaded": 2, "stored": 0, "failed": 0, "walled": 1}
    assert sleeps == [freeze.BACKOFF_SECONDS]
    assert len(list((run_dir / "text").glob("*.json"))) == 2
    # A candidate that is not in the list gets no download.
    state["n"] = 0
    assert freeze.fetch_guest_captions(run_dir, ["nobody"], captions, sleeps.append)["stored"] == 0
    assert state["n"] == 0


# ---------------------------------------------------------------------------------------
# Stream P
# ---------------------------------------------------------------------------------------


def speech_world() -> Web:
    web = Web()
    an = (FIX / "an_sitting.xml").read_bytes()
    old = an.replace(b"<dateSeance>20241001", b"<dateSeance>20240601")
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xml/compteRendu/CRSANR5L17S2025O1N001.xml", an)
        z.writestr("xml/compteRendu/CRSANR5L17S2024O1N000.xml", old)
    web.pages[freeze.AN_ZIP] = archive.getvalue()
    senat = (FIX / "senat_sitting.xml").read_bytes()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("index.html", "<html></html>")
        z.writestr("cri/d20240718.xml", senat)
        z.writestr("cri/d20230101.xml", senat)
        z.writestr("cri/d20241001.xml", b"<cri:cri>" + b"x" * 5000 + b"</cri:cri>")
    web.pages[freeze.SENAT_ZIP] = archive.getvalue()
    ep = (FIX / "ep_speeches.json").read_bytes()
    query = (
        "&sitting-date-end=2026-12-19&parliamentary-term=10&language=fr"
        "&include-output=xml_fragment&format=application%2Fld%2Bjson&limit=100&offset=0"
    )
    web.pages[f"{freeze.EP_API}/speeches?person-id=197694&sitting-date=2024-07-08{query}"] = ep
    return web


MANDATES = [
    ("lepen", "an", "PA368", "2024-07-08", None),
    ("lepen", "senat", "04033B", date(2024, 7, 1), "2024-12-31"),
    ("lepen", "pe", "197694", None, None),
    ("attal", "an", "PA368", "2024-07-08", None),
]


def test_speeches_three_chambers(run_dir: Path) -> None:
    web = speech_world()
    rows = freeze.freeze_speeches(FRAME, LEPEN, SEED, run_dir, web, MANDATES)
    assert {r["group"] for r in rows} == {"an", "senat", "pe"}
    assert len(rows) == 5  # 1 AN, 2 Senat, 2 EP
    assert [r["words"] for r in rows] == sorted((r["words"] for r in rows), reverse=True)
    assert [r["rank"] for r in rows] == [1, 2, 3, 4, 5]
    assert [r["taken"] for r in rows] == [True] * 3 + [False] * 2
    assert [r["code"] for r in rows[3:]] == ["D_over_limit"] * 2
    first = rows[0]
    assert first["group"] == "an" and first["type"] == "speech" and first["date_basis"] == "sitting"
    assert (
        first["date"] == "2024-10-01" and first["title"] == "Déclaration du Gouvernement et débat"
    )
    assert first["url"].startswith(f"{freeze.AN_RECORD}/CRSANR5L17S2025O1N001.xml#p")
    assert (
        (run_dir / "text" / f"{first['doc_id']}.txt").read_text().startswith("Mesdames, messieurs")
    )
    assert not (run_dir / "text" / f"{rows[4]['doc_id']}.txt").exists()
    senat = [r for r in rows if r["group"] == "senat"]
    assert {r["date"] for r in senat} == {"2024-07-18"}  # the file of 2023 is before the mandate
    assert all(r["url"].startswith(f"{freeze.SENAT_ZIP}#cri/d20240718.xml/int_") for r in senat)
    pe = [r for r in rows if r["group"] == "pe"]
    assert all(r["url"].startswith(f"{freeze.EP_API}/speeches/MTG-PL-") for r in pe)
    queries = core.load_json(run_dir / "parts" / "P-lepen.json")["queries"]
    assert sorted(q["outlet"] for q in queries) == [
        "assemblee-nationale.fr", "europarl.europa.eu", "senat.fr",
    ]  # fmt: skip
    assert {q["tool"] for q in queries} == {"open_data"}


def test_speeches_mandate_dates_and_no_mandate(run_dir: Path) -> None:
    web = speech_world()
    short = [("lepen", "senat", "04033B", "2024-07-08", "2024-07-17")]
    assert freeze.freeze_speeches(FRAME, LEPEN, SEED, run_dir, web, short) == []
    # a candidate without a mandate has an empty stream P
    assert freeze.freeze_speeches(FRAME, ATTAL, SEED, run_dir, web, short) == []


def test_clean_speech_readers() -> None:
    xml = (FIX / "an_sitting.xml").read_bytes()
    speeches = clean.an_speeches(xml, "PA368")
    assert len(speeches) == 1  # the short interruptions of others do not end the speech
    assert speeches[0].speech_id.startswith("CRSANR5L17S2025O1N001#p")
    assert len(speeches[0].text.split()) == 500
    assert "Avec Retailleau" not in speeches[0].text  # words of the others are not in the speech
    senat = clean.senat_speeches((FIX / "senat_sitting.xml").read_bytes(), "2024-07-18", "04033b")
    assert [s.speech_id for s in senat] == ["d20240718/int_7", "d20240718/int_9"]
    assert senat[0].text.startswith("Monsieur le président")
    assert "Applaudissements" not in senat[0].text and "M. Bruno Retailleau" not in senat[0].text


# ---------------------------------------------------------------------------------------
# Text, files, determinism, resume, live
# ---------------------------------------------------------------------------------------


def test_remove_boilerplate() -> None:
    pages = {
        "d1": "Titre un\nBandeau commun\nSuivez-nous\nTexte un",
        "d2": "Titre deux\nBandeau  COMMUN\nSuivez-nous\nTexte deux",
        "d3": "Titre trois\nbandeau commun\nTexte trois",
    }
    out = clean.remove_boilerplate(pages)
    assert out["d1"] == "Titre un\nSuivez-nous\nTexte un"
    assert out["d3"] == "Titre trois\nTexte trois"  # "Suivez-nous" is on 2 pages only: kept in d1
    assert "Bandeau" not in out["d2"] and "Suivez-nous" in out["d2"]


def test_finish_documents_cleans_and_hashes(run_dir: Path) -> None:
    web = Web()
    entries = []
    banner = "Retrouvez toutes nos informations sur ce site officiel et nos reseaux."
    for n in range(1, 5):
        url = f"https://c.example/news/{n}"
        entries.append((url, f"2026-01-0{n}"))
        web.pages[url] = page(
            f"Actualite {n}",
            [
                f"Contenu unique numero {n} avec assez de mots pour etre garde par l'extraction.",
                banner,
            ]
            if n < 4
            else [
                f"Contenu unique numero {n} avec assez de mots pour etre garde par l'extraction."
            ],
            published=f"2026-01-0{n}",
        )
    web.pages["https://c.example/sitemap.xml"] = urlset(entries)
    freeze.freeze_official(FRAME, LEPEN, SEED, run_dir, web)
    digest = freeze.finish_documents(run_dir)
    assert digest == core.sha256_file(run_dir / "documents.jsonl")
    rows = list(core.read_jsonl(run_dir / "documents.jsonl"))
    assert len(rows) == 4
    for row in rows:
        text = (run_dir / "text" / f"{row['doc_id']}.txt").read_text()
        assert "Retrouvez toutes" not in text  # the block is on 3 pages of one host
        assert "Contenu unique" in text
        assert row["text_sha256"] == core.sha256_text(text) and row["words"] == len(text.split())
    first = next(r for r in rows if r["url"].endswith("/news/1"))
    raw = (run_dir / "text" / "raw" / f"{first['doc_id']}.txt").read_text()
    assert "Retrouvez toutes" in raw  # the raw text stays, so a later run cleans the same way


def full_run(run_dir: Path, web: Web) -> str:
    freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, web)
    freeze.freeze_press(FRAME, ATTAL, SEED, run_dir, web)
    return freeze.finish_documents(run_dir)


def test_two_runs_give_the_same_bytes(tmp_path: Path) -> None:
    world = official_world()
    world.pages.update(press_world().pages)
    outputs = []
    for name in ("one", "two"):
        run = tmp_path / name
        run.mkdir()
        core.write_json(run / "run.json", {"run_id": name, "t0": T0, "seed": SEED})
        full_run(run, world)
        outputs.append((run / "documents.jsonl").read_bytes())
    assert outputs[0] == outputs[1] and len(outputs[0]) > 1000
    rows = [json.loads(line) for line in outputs[0].decode().splitlines()]
    keys = [(r["candidate_id"], r["stream"], r["group"]) for r in rows]
    assert keys == sorted(keys)


class CrashingWeb(Web):
    def __init__(self, pages: dict[str, bytes], crash_after: int) -> None:
        super().__init__(pages)
        self.crash_after = crash_after

    def __call__(self, url: str, byte_range: str | None = None) -> freeze.Fetched:
        if len(self.calls) >= self.crash_after:
            raise KeyboardInterrupt
        return super().__call__(url, byte_range)


def test_resume_after_a_stop(run_dir: Path) -> None:
    world = official_world()
    freeze.freeze_press(FRAME, ATTAL, SEED, run_dir, press_world())
    crashing = CrashingWeb(world.pages, crash_after=6)
    with pytest.raises(KeyboardInterrupt):
        freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, crashing)
    assert not (run_dir / "parts" / "O-attal.json").exists()
    assert (run_dir / "parts" / "W-attal.json").exists()  # the finished part stays
    freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, world)
    assert (run_dir / "parts" / "O-attal.json").exists()
    again = Web({})
    rows = freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, again)
    assert again.calls == [] and len(rows) > 5  # a finished part is not built again
    resumed = freeze.finish_documents(run_dir)
    clean_run = run_dir.parent / "clean"
    clean_run.mkdir()
    core.write_json(clean_run / "run.json", {"run_id": "x", "t0": T0, "seed": SEED})
    freeze.freeze_press(FRAME, ATTAL, SEED, clean_run, press_world())
    freeze.freeze_official(FRAME, ATTAL, SEED, clean_run, world)
    assert freeze.finish_documents(clean_run) == resumed


def test_live_documents(run_dir: Path, tmp_path: Path) -> None:
    web = official_world()
    web.pages.update(press_world().pages)
    freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, web)
    freeze.finish_documents(run_dir)
    core.lock(run_dir, "documents.jsonl")
    known = "https://a.example/actualite/1"
    new_official = [f"https://a.example/live/{n}" for n in range(1, 8)]
    for url in new_official:
        web.pages[url] = page(f"Live {url[-1]}", published="2026-02-02")
    web.pages["https://www.publicsenat.fr/actualites/attal"] = page(
        "Public Senat", published="2025-04-04"
    )
    web.pages["https://www.publicsenat.fr/actualites/undated"] = page("Sans date")
    runner = video_world()
    runner.meta[vid(90)] = {**runner.meta[vid(14)], "duration": 1200, "uploader_id": "@chanA"}
    runner.meta[vid(91)] = {**runner.meta[vid(14)], "duration": 120, "uploader_id": "@chanA"}
    urls = {
        "attal|ITEM1": {
            "L1": [known, *new_official],
            "L2": ["https://www.publicsenat.fr/actualites/attal",
                   "https://www.publicsenat.fr/actualites/undated"],
            "L3": [f"https://www.youtube.com/watch?v={vid(90)}",
                   f"https://www.youtube.com/watch?v={vid(91)}"],
        }
    }  # fmt: skip
    rows = freeze.fetch_live_documents(
        FRAME, urls, SEED, run_dir, web, runner, tmp_path / "yt", fake_captions, SLEEPS.append
    )
    l1 = [r for r in rows if r["group"] == "L1"]
    assert [r["url"] for r in l1] == new_official[:5]  # the known URL is skipped, then the first 5
    assert [r["rank"] for r in l1] == [1, 2, 3, 4, 5] and all(r["taken"] for r in l1)
    assert {r["host_role"] for r in l1} == {"campaign"}
    l2 = {r["url"].rsplit("/", 1)[1]: r for r in rows if r["group"] == "L2"}
    assert l2["attal"]["code"] == "OK" and l2["undated"]["code"] == "D_no_date"
    l3 = {r["video_id"]: r for r in rows if r["group"] == "L3"}
    assert l3[vid(90)]["code"] == "OK" and l3[vid(90)]["taken"] and l3[vid(90)]["outlet"] == "chanA"
    assert l3[vid(91)]["code"] == "D_type"  # shorter than 600 seconds
    assert all(r["stream"] == "L" and r["candidate_id"] == "attal" for r in rows)
    written = list(core.read_jsonl(run_dir / "documents_live.jsonl"))
    assert len(written) == len(rows)
    taken_page = next(r for r in written if r["taken"] and r["type"] == "page")
    assert taken_page["text_sha256"] == core.sha256_text(
        (run_dir / "text" / f"{taken_page['doc_id']}.txt").read_text()
    )
    assert (run_dir / "guest_candidates_live.jsonl").exists()
    # the main list stays as it was locked
    core.check_lock(run_dir, "documents.jsonl")


def test_live_needs_a_locked_list(run_dir: Path, tmp_path: Path) -> None:
    with pytest.raises((ValueError, FileNotFoundError)):
        freeze.fetch_live_documents(FRAME, {}, SEED, run_dir, Web(), video_world(), tmp_path)


def test_ids_and_fields(run_dir: Path) -> None:
    assert (
        freeze.doc_id_for("https://a.example/x")
        == "d-" + core.sha256_text("https://a.example/x")[:16]
    )
    rows = freeze.freeze_official(FRAME, ATTAL, SEED, run_dir, official_world())
    expected = {
        "doc_id", "candidate_id", "stream", "group", "outlet", "url", "title", "date", "date_basis",
        "date_estimated", "type", "rank", "taken", "code", "text_sha256", "words", "host_role",
        "programme", "file_sha256", "owner_assisted",
    }  # fmt: skip
    assert all(set(r) == expected for r in rows)
    assert [r for r in rows if r["taken"] and r["date"] is None] == []


# ---------------------------------------------------------------------------------------
# Programmes, walls and files of the owner
# ---------------------------------------------------------------------------------------

PDF = (FIX / "programme.pdf").read_bytes()
BIG = {**FRAME, "streams": {**FRAME["streams"], "O": {"page_cap_per_candidate": 5}}}
MELENCHON = {
    "id": "melenchon",
    "name": "Jean-Luc Mélenchon",
    "title_key": "melenchon",
    "slug_key": "melenchon",
    "official_hosts": ["m.example"],
    "host_roles": {"m.example": "campaign"},
}


def programme_world() -> Web:
    """c.example links a programme PDF on a CDN and an old 2022 programme."""
    web = Web()
    web.pages["https://c.example/sitemap.xml"] = urlset(
        [("https://c.example/actualite/1", "2026-12-01"), ("https://c.example/", None)]
    )
    web.pages["https://c.example/actualite/1"] = page(
        "Actualite un",
        links=(
            "https://cdn.example/files/programme-2027.pdf",
            "https://cdn.example/files/rapport.pdf",
            "https://c.example/documents/programme-2022.pdf",
            "https://c.example/dons/programme.pdf",
            "/programme",
        ),
        published="2026-12-01",
    )
    web.pages["https://c.example/"] = page("Accueil", published="2026-12-01")
    web.pages["https://c.example/programme"] = page("Notre programme", published="2026-11-01")
    web.pages["https://cdn.example/files/programme-2027.pdf"] = PDF
    web.pages["https://cdn.example/files/rapport.pdf"] = PDF
    web.pages["https://c.example/documents/programme-2022.pdf"] = PDF
    return web


def test_programme_file_on_a_file_host_is_taken_with_its_hash(run_dir: Path) -> None:
    web = programme_world()
    rows = freeze.freeze_official(BIG, LEPEN, SEED, run_dir, web)
    by_url = {r["url"]: r for r in rows}
    cdn = by_url["https://cdn.example/files/programme-2027.pdf"]
    assert cdn["taken"] and cdn["type"] == "pdf" and cdn["group"] == "c.example"
    assert cdn["programme"] == "current" and cdn["owner_assisted"] is False
    assert cdn["file_sha256"] == hashlib.sha256(PDF).hexdigest()
    assert (run_dir / "files" / f"{cdn['doc_id']}.pdf").read_bytes() == PDF
    assert "https://cdn.example/files/rapport.pdf" not in by_url  # other host, no programme name
    assert "https://c.example/dons/programme.pdf" not in by_url  # skip words still apply
    assert by_url["https://c.example/programme"]["programme"] == "current"
    assert by_url["https://c.example/programme"]["file_sha256"] is None
    first = [r["url"] for r in rows][:2]
    assert "https://cdn.example/files/programme-2027.pdf" in first  # top priority


def test_old_programme_is_marked_and_not_taken(run_dir: Path) -> None:
    web = programme_world()
    rows = freeze.freeze_official(BIG, LEPEN, SEED, run_dir, web)
    old = next(r for r in rows if r["url"].endswith("programme-2022.pdf"))
    assert old["code"] == "D_out_of_window" and not old["taken"] and old["programme"] == "old"
    assert "https://c.example/documents/programme-2022.pdf" not in web.calls


def test_programme_pdf_takes_a_place_of_the_cap(run_dir: Path) -> None:
    web = programme_world()
    frame = {**FRAME, "streams": {**FRAME["streams"], "O": {"page_cap_per_candidate": 1}}}
    rows = freeze.freeze_official(frame, LEPEN, SEED, run_dir, web)
    taken = [r["url"] for r in rows if r["taken"]]
    assert taken == ["https://cdn.example/files/programme-2027.pdf"]


def test_programmes_json(run_dir: Path) -> None:
    web = programme_world()
    web.pages["https://m.example/sitemap.xml"] = urlset(
        [("https://m.example/programme-2022", None)]
    )
    web.pages["https://m.example/programme-2022"] = page("Programme 2022")
    freeze.freeze_official(BIG, LEPEN, SEED, run_dir, web)
    freeze.freeze_official(BIG, MELENCHON, SEED, run_dir, web)
    freeze.finish_documents(run_dir, ["attal", "lepen", "melenchon"])
    report = core.load_json(run_dir / "programmes.json")["candidates"]
    assert [c["candidate_id"] for c in report] == ["attal", "lepen", "melenchon"]
    found = {c["candidate_id"]: c["found_2027"] for c in report}
    assert found == {"attal": "no", "lepen": "yes", "melenchon": "only_old"}
    lepen = report[1]["files"]
    urls = [f["url"] for f in lepen]
    assert urls == sorted(urls) and "https://cdn.example/files/programme-2027.pdf" in urls
    cdn = next(f for f in lepen if f["url"].endswith("programme-2027.pdf"))
    assert cdn["file_sha256"] and cdn["text_sha256"] and cdn["date"] and cdn["taken"]
    assert report[0]["files"] == []


def test_walled_host_is_recorded_as_a_wall(run_dir: Path) -> None:
    class Walled(Web):
        def __call__(self, url: str, byte_range: str | None = None) -> freeze.Fetched:
            self.calls.append(url)
            if url.startswith("https://m.example/"):
                return freeze.Fetched(url, 403, b"Just a moment...", "A_wall")
            return super().__call__(url, byte_range)

    web = Walled()
    rows = freeze.freeze_official(BIG, MELENCHON, SEED, run_dir, web)
    assert [(r["url"], r["code"], r["taken"]) for r in rows] == [
        ("https://m.example/", "A_wall", False)
    ]
    freeze.finish_documents(run_dir, ["melenchon"])
    entry = core.load_json(run_dir / "programmes.json")["candidates"][0]
    assert entry["found_2027"] == "no"


def test_bot_check_on_robots_gives_a_wall_and_no_retry(tmp_path: Path) -> None:
    challenge = (403, {}, b"<title>Just a moment...</title>")
    transport = FakeTransport({"https://w.example/robots.txt": challenge})
    fetcher = freeze.PoliteFetcher(transport, tmp_path / "cache", freeze.Throttle(0))
    assert fetcher("https://w.example/").code == "A_wall"
    assert fetcher("https://w.example/programme").code == "A_wall"
    assert [url for url, _ in transport.calls] == ["https://w.example/robots.txt"]


def owner_folder(tmp_path: Path, entries: list[dict[str, str]]) -> Path:
    folder = tmp_path / "owner"
    folder.mkdir()
    (folder / "programme.pdf").write_bytes(PDF)
    (folder / "page.html").write_bytes(page("Notre projet", published="2026-10-10"))
    (folder / "old.html").write_bytes(page("Programme 2022"))
    (folder / "future.html").write_bytes(page("Futur", published="2027-01-01"))
    core.write_json(folder / "sources.json", entries)
    return folder


def test_owner_files_follow_the_rules_of_stream_o(run_dir: Path, tmp_path: Path) -> None:
    entries = [
        {
            "file": "programme.pdf",
            "url": "https://m.example/media/programme.pdf",
            "date_seen": "2026-12-18",
        },
        {"file": "page.html", "url": "https://m.example/projet", "date_seen": "2026-12-18"},
        {"file": "old.html", "url": "https://m.example/vieux", "date_seen": "2026-12-18"},
        {"file": "future.html", "url": "https://m.example/futur", "date_seen": "2026-12-18"},
    ]
    folder = owner_folder(tmp_path, entries)
    web = Web()
    rows = freeze.import_owner_files(MELENCHON, SEED, run_dir, web, folder)
    by_url = {r["url"]: r for r in rows}
    pdf = by_url["https://m.example/media/programme.pdf"]
    assert pdf["owner_assisted"] and pdf["taken"] and pdf["stream"] == "O" and pdf["type"] == "pdf"
    assert pdf["programme"] == "current" and pdf["date_seen"] == "2026-12-18"
    assert pdf["date_basis"] == "t0" and pdf["host_role"] == "campaign"  # no capture: T0
    page_row = by_url["https://m.example/projet"]
    assert page_row["date"] == "2026-10-10" and page_row["date_basis"] == "published"
    assert by_url["https://m.example/vieux"]["code"] == "D_out_of_window"  # title: 2022 programme
    assert by_url["https://m.example/futur"]["code"] == "D_out_of_window"  # after T0
    digest = freeze.finish_documents(run_dir, ["melenchon"])
    assert digest == core.sha256_file(run_dir / "documents.jsonl")
    final = {r["url"]: r for r in core.read_jsonl(run_dir / "documents.jsonl")}
    text = (run_dir / "text" / f"{pdf['doc_id']}.txt").read_text()
    assert final[pdf["url"]]["text_sha256"] == core.sha256_text(text)
    assert final[pdf["url"]]["file_sha256"] and len(text.split()) == final[pdf["url"]]["words"]
    entry = core.load_json(run_dir / "programmes.json")["candidates"][0]
    assert entry["found_2027"] == "yes"
    assert any(f["owner_assisted"] for f in entry["files"])


def test_owner_file_wins_over_a_walled_row_and_loses_to_a_taken_row(
    run_dir: Path, tmp_path: Path
) -> None:
    url = "https://m.example/media/programme.pdf"
    folder = owner_folder(
        tmp_path, [{"file": "programme.pdf", "url": url, "date_seen": "2026-12-18"}]
    )
    walled = {"documents": [], "queries": []}
    walled["documents"] = [
        {
            **freeze._doc(
                freeze._ctx(run_dir, SEED, Web(), MELENCHON, "O"),
                "m.example",
                "m.example",
                url,
                "pdf",
            ),
            "code": "A_wall",
        }
    ]
    (run_dir / "parts").mkdir()
    core.write_json(run_dir / "parts" / "O-melenchon.json", walled)
    freeze.import_owner_files(MELENCHON, SEED, run_dir, Web(), folder)
    freeze.finish_documents(run_dir)
    rows = list(core.read_jsonl(run_dir / "documents.jsonl"))
    assert len(rows) == 1 and rows[0]["owner_assisted"] and rows[0]["taken"]
    # A taken row of a script is skipped by a new import.
    walled["documents"][0].update(code="OK", taken=True)
    core.write_json(run_dir / "parts" / "O-melenchon.json", walled)
    assert freeze.import_owner_files(MELENCHON, SEED, run_dir, Web(), folder) == []


def test_owner_file_off_host_is_refused(run_dir: Path, tmp_path: Path) -> None:
    entry = {"file": "page.html", "url": "https://elsewhere.example/x", "date_seen": "2026-12-18"}
    folder = owner_folder(tmp_path, [entry])
    with pytest.raises(ValueError, match="official host"):
        freeze.import_owner_files(MELENCHON, SEED, run_dir, Web(), folder)


def test_meta_tag_without_name_is_skipped() -> None:
    html = (
        '<html><head><meta charset="utf-8"><meta http-equiv="refresh" content="5">'
        '<meta property="article:published_time" content="2026-10-10"><title>T</title>'
        "</head><body><p>Texte</p></body></html>"
    )
    got = clean.read_html(html, "https://m.example/")
    assert got.title == "T" and got.published == date(2026, 10, 10)


def _senat_zip() -> tuple[bytes, tuple[str, int, int, int]]:
    xml = (FIX / "senat_sitting.xml").read_bytes()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("index.bin", bytes(range(256)) * 20, zipfile.ZIP_STORED)
        z.writestr("cri/d20240718.xml", xml)
    whole = archive.getvalue()
    web = Web({freeze.SENAT_ZIP: whole})
    entry = freeze._zip_index(web, freeze.SENAT_ZIP)[1]
    return whole, entry


def _answer(status: int, body: bytes, code: str = "OK") -> Any:
    return lambda url, byte_range=None: freeze.Fetched(url, status, body, code)


def test_zip_member_reads_a_ranged_answer_and_a_whole_file() -> None:
    whole, entry = _senat_zip()
    xml = (FIX / "senat_sitting.xml").read_bytes()
    assert freeze._zip_member(Web({freeze.SENAT_ZIP: whole}), freeze.SENAT_ZIP, entry) == xml
    full = _answer(200, whole)  # the server ignored the range
    assert freeze._zip_member(full, freeze.SENAT_ZIP, entry) == xml


def test_zip_member_gives_none_for_a_bad_answer() -> None:
    whole, entry = _senat_zip()
    for fetch in (
        _answer(206, b"PK\x03\x04short"),
        _answer(206, b""),
        _answer(206, b"x" * 400),
        _answer(206, whole[: entry[3] + 40]),
        _answer(0, b"", "A_robots"),
    ):
        assert freeze._zip_member(fetch, freeze.SENAT_ZIP, entry) is None


def test_senat_speeches_count_a_member_that_fails() -> None:
    class Broken(Web):
        def __call__(self, url: str, byte_range: str | None = None) -> freeze.Fetched:
            got = super().__call__(url, byte_range)
            if url == freeze.SENAT_ZIP and byte_range and not byte_range.startswith("bytes=-"):
                return freeze.Fetched(url, 206, got.body[:10], "OK")
            return got

    broken = Broken(speech_world().pages)
    ctx = freeze._Ctx(
        Path("."), "r", freeze.datetime(2026, 12, 18, tzinfo=core.PARIS), SEED, broken,
        {"id": "lepen"}, "P",
    )  # fmt: skip
    found = freeze._speeches_senat(ctx, "04033B", date(2024, 7, 1), date(2024, 12, 31))
    assert found == []
    assert ctx.queries[0]["query"].endswith(":skipped=2")


def test_owner_text_file_is_read_as_kind_text(run_dir: Path, tmp_path: Path) -> None:
    folder = tmp_path / "owner"
    folder.mkdir()
    raw = (FIX / "owner_letter.txt").read_bytes()
    (folder / "lettre.txt").write_bytes(raw)
    url = "https://m.example/lettres/buralistes"
    core.write_json(
        folder / "sources.json",
        [{"file": "lettre.txt", "url": url, "date_seen": "2026-12-18"}],
    )
    (row,) = freeze.import_owner_files(MELENCHON, SEED, run_dir, Web(), folder)
    assert row["type"] == "page" and row["code"] == "OK" and row["taken"]
    assert row["owner_assisted"] and row["date_seen"] == "2026-12-18"
    assert row["date"] == "2026-09-07" and row["date_basis"] == "published"
    assert row["title"] == "Lettre ouverte aux buralistes."
    assert row["file_sha256"] == hashlib.sha256(raw).hexdigest()
    assert (run_dir / "files" / f"{row['doc_id']}.txt").read_bytes() == raw
    freeze.finish_documents(run_dir, ["melenchon"])
    text = (run_dir / "text" / f"{row['doc_id']}.txt").read_text()
    assert "Madame, Monsieur," in text and "\n\n\n" not in text


def test_ytdlp_null_answer_is_not_cached_and_shows_a_wall(tmp_path: Path) -> None:
    """yt-dlp prints "null" when it fails. The answer is not cached and a bot check is a wall."""
    args = ["-J", "--no-playlist", "https://www.youtube.com/watch?v=abcdefghijk"]

    def walled(_: list[str]) -> tuple[str, str]:
        return "null", "ERROR: Sign in to confirm you're not a bot"

    def failed(_: list[str]) -> tuple[str, str]:
        return "null", "ERROR: some other fault"

    assert freeze._ytdlp(walled, args, tmp_path) == (None, True)
    assert freeze._ytdlp(failed, args, tmp_path) == (None, False)
    assert not (tmp_path / "yt").exists()


def big_video_world() -> Runner:
    """The video world with 26 more guest videos in the group ``public``."""
    runner = video_world()
    for n in range(15, 41):
        runner.channels["chanB"].append(
            {"id": vid(n), "title": f"Gabriel ATTAL face à la presse {n}", "duration": 1800}
        )
        runner.meta[vid(n)] = {"upload_date": f"2025{(n // 28) + 1:02d}{(n % 28) + 1:02d}",
                               "title": f"Attal {n}", "description": "d",
                               "subtitles": {"fr": [{}]}, "automatic_captions": {}}  # fmt: skip
    return runner


def _taken(run_dir: Path, rows: list[dict[str, Any]], decisions: dict[str, str]) -> set[str]:
    lines = [
        {"doc_id": r["doc_id"], "decision": decisions[r["doc_id"]], "proof": "t",
         "banner_used": False, "checker": "test"}
        for r in rows if r["code"] == "OK" and r["doc_id"] in decisions
    ]  # fmt: skip
    locks_path = run_dir / "locks.json"
    locks = core.load_json(locks_path) if locks_path.exists() else {}
    locks.pop("guests.jsonl", None)  # a new trial: a new guest file
    core.write_json(locks_path, locks)
    core.write_jsonl(run_dir / "guests.jsonl", lines)
    core.lock(run_dir, "guests.jsonl")
    (run_dir / "parts" / "V-attal.json").unlink(missing_ok=True)
    out = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, fake_captions, SLEEPS.append)
    return {r["video_id"] for r in out if r["taken"]}


def test_guest_queue_gives_the_same_taken_set_as_a_full_guest_check(
    run_dir: Path, tmp_path: Path
) -> None:
    """Decide only the videos of the queue, round by round: the taken set does not change."""
    import random

    rows = freeze.list_videos(
        FRAME, ATTAL, SEED, run_dir, big_video_world(), tmp_path / "c", SLEEPS.append
    )
    ok = [r for r in rows if r["code"] == "OK"]
    assert len(ok) > 30
    for trial in range(25):
        rng = random.Random(trial)
        truth = {r["doc_id"]: rng.choice(["guest", "guest", "not_guest", "unsure"]) for r in ok}
        full = _taken(run_dir, rows, truth)
        decided: dict[str, str] = {}
        asked = 0
        for _ in range(20):
            queue = freeze.guest_queue(FRAME, ["attal"], SEED, run_dir, decided)
            if not queue:
                break
            asked += len(queue)
            decided.update({d: truth[d] for d in queue})
        assert not freeze.guest_queue(FRAME, ["attal"], SEED, run_dir, decided)
        assert _taken(run_dir, rows, decided) == full
        assert asked < len(ok)
        out = core.load_json(run_dir / "parts" / "V-attal.json")["documents"]
        assert {r["doc_id"] for r in out if r["code"] == "V_not_checked"} == (
            {r["doc_id"] for r in ok} - decided.keys()
        )


def test_take_videos_raises_when_a_needed_decision_is_missing(
    run_dir: Path, tmp_path: Path
) -> None:
    rows = freeze.list_videos(
        FRAME, ATTAL, SEED, run_dir, big_video_world(), tmp_path / "c", SLEEPS.append
    )
    ok = [r for r in rows if r["code"] == "OK"]
    newest = max(ok, key=lambda r: (r["date"], r["video_id"]))
    decisions = {r["doc_id"]: "guest" for r in ok if r is not newest}
    with pytest.raises(ValueError, match="no decision"):
        _taken(run_dir, rows, decisions)


def test_guest_captions_only_downloads_the_queue(run_dir: Path, tmp_path: Path) -> None:
    rows = freeze.list_videos(
        FRAME, ATTAL, SEED, run_dir, big_video_world(), tmp_path / "c", SLEEPS.append
    )
    freeze.write_guest_candidates(run_dir)
    queue = freeze.guest_queue(FRAME, ["attal"], SEED, run_dir, {})
    assert 0 < len(queue) <= 16  # at most 8 in each of the 2 groups
    calls: list[str] = []

    def captions(url: str) -> list[TranscriptSegment]:
        calls.append(url)
        return fake_captions(url)

    counts = freeze.fetch_guest_captions(
        run_dir, captions=captions, sleep=SLEEPS.append, doc_ids=set(queue)
    )
    assert counts["downloaded"] == len(queue) == len(calls)
    assert len([r for r in rows if r["code"] == "OK"]) > len(queue)


def test_closed_captions_take_only_stored_videos_and_never_download(
    run_dir: Path, tmp_path: Path
) -> None:
    """After close_captions: no download, A_wall for each video without text, no raise."""
    rows = freeze.list_videos(
        FRAME, ATTAL, SEED, run_dir, big_video_world(), tmp_path / "c", SLEEPS.append
    )
    ok = [r for r in rows if r["code"] == "OK"]
    stored = sorted(ok, key=lambda r: core.order_key("s", r["video_id"]))[:5]
    for row in stored:
        freeze.fetch_captions(row, run_dir, fake_captions)
    decisions = {r["doc_id"]: "guest" for r in stored}
    decisions[stored[0]["doc_id"]] = "not_guest"
    freeze.close_captions(run_dir, "2026-12-18T10:00:00Z", "test")
    calls: list[str] = []

    def captions(url: str) -> list[TranscriptSegment]:
        calls.append(url)
        raise AssertionError("no download after close_captions")

    lines = [
        {"doc_id": d, "decision": v, "proof": "t", "banner_used": False, "checker": "test"}
        for d, v in decisions.items()
    ]
    core.write_jsonl(run_dir / "guests.jsonl", lines)
    core.lock(run_dir, "guests.jsonl")
    out = freeze.take_videos(FRAME, ATTAL, SEED, run_dir, captions, SLEEPS.append)
    assert not calls
    taken = {r["doc_id"] for r in out if r["taken"]}
    assert taken == {r["doc_id"] for r in stored[1:]}
    walled = {r["doc_id"] for r in out if r["code"] == "A_wall"}
    assert walled == {r["doc_id"] for r in ok} - {r["doc_id"] for r in stored}
    assert not any(r["code"] == "V_not_checked" for r in out)
    with pytest.raises(ValueError):
        freeze.close_captions(run_dir, "2026-12-18T11:00:00Z", "another time")
