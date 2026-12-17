"""Tests of the verification gates G1 to G10 (protocol section 10). No network."""

from __future__ import annotations

import json
from datetime import datetime

import pytest

from french_elections.ingestion.youtube import TranscriptSegment
from french_elections.retrieval import core
from french_elections.retrieval.gates import (
    CDX_API,
    WAYBACK_API,
    capital_names,
    caption_window,
    check_statement,
    g1_exact,
    g2_captions,
    g3_terms,
    g4_speaker,
    g5_live,
    g6_archive,
    g7_date,
    g7_wayback,
    g8_typography,
    g9_identity,
    g10_schema,
    key_terms,
    names_differ,
    normalise_numbers,
)

T0 = datetime(2026, 12, 20, tzinfo=core.PARIS)
VIDEO = "abcdefghijk"
SEGMENTS = [
    TranscriptSegment(0.0, 4.0, "Bonjour à tous."),
    TranscriptSegment(12.0, 17.0, "Je ne veux pas augmenter les impôts"),
    TranscriptSegment(17.0, 21.0, "de 150 milliards d'euros, c'est clair."),
]
EXTRACT = "Je ne veux pas augmenter les impôts de 150 milliards d'euros"
STORED = "Le texte dit : « Je ne veux pas augmenter les impôts de 150 milliards d’euros. » Fin."


def fetcher(answers):
    calls = []

    def fetch(url):
        calls.append(url)
        answer = answers.get(url, (404, b""))
        if isinstance(answer, Exception):
            raise answer
        return answer

    fetch.calls = calls
    return fetch


def test_g1_exact_text_with_cuts():
    assert g1_exact(EXTRACT, STORED)[0]
    assert g1_exact("Je ne veux pas augmenter […] 150 milliards", STORED)[0]
    assert g1_exact("Je ne veux pas augmenter [...] 150 milliards", STORED)[0]
    assert not g1_exact("Je ne veux pas augmenter 150 milliards", STORED)[0]
    assert not g1_exact("150 milliards […] Je ne veux pas", STORED)[0]
    assert not g1_exact("e ne veux pas", STORED)[0]
    assert not g1_exact("", STORED)[0]


def test_caption_alignment_gives_the_start_time():
    assert caption_window(EXTRACT, SEGMENTS) == (12.0, core.normalise(EXTRACT))
    assert caption_window("pas dans les sous-titres", SEGMENTS) is None


def test_g2_captions_pass_and_fail():
    ok, url = g2_captions(EXTRACT, EXTRACT, SEGMENTS, VIDEO)
    assert ok and url == f"https://www.youtube.com/watch?v={VIDEO}&t=12s"
    assert not g2_captions("Une phrase tout à fait différente ici", EXTRACT, SEGMENTS, VIDEO)[0]
    assert not g2_captions(EXTRACT, "absent des sous-titres", SEGMENTS, VIDEO)[0]


@pytest.mark.parametrize(
    ("display", "group"),
    [
        ("Je veux augmenter les impôts de 150 milliards d'euros", "negation"),
        ("Je ne veux pas baisser les impôts de 150 milliards d'euros", "direction"),
        ("Je ne veux pas augmenter les impôts de 100 milliards d'euros", "number"),
        ("Je ne veux pas augmenter les impôts de 150 millions d'euros", "number"),
    ],
)
def test_g3_catches_the_three_changes_that_g2_accepts(display, group):
    assert g2_captions(display, EXTRACT, SEGMENTS, VIDEO)[0]
    ok, detail = g3_terms(display, EXTRACT, SEGMENTS)
    assert not ok and group in detail


def test_g3_passes_on_the_same_terms():
    assert g3_terms(
        "Je ne veux pas augmenter les impots de 150 milliards d’euros", EXTRACT, SEGMENTS
    )[0]


def _g3(display, caption):
    segments = [TranscriptSegment(0.0, 5.0, caption)]
    return g3_terms(display, caption, segments)


@pytest.mark.parametrize(
    ("display", "caption"),
    [
        ("Il faut aider l'Ukraine à se défendre.", "Il faut aider l'Ukraine à se défendre."),
        ("Je parle de Paris et de Marseille.", "Je parle de Paris et de Marseille."),
    ],
)
def test_g3_names_pass_on_the_same_names(display, caption):
    assert _g3(display, caption)[0]


@pytest.mark.parametrize(
    ("display", "caption"),
    [
        ("Il faut aider l'Russie à se défendre.", "Il faut aider l'Ukraine à se défendre."),
        ("On parle du Conseil d'État aujourd'hui.", "On parle du Sénat aujourd'hui."),
        ("C'est la faute de LFI et du socle.", "C'est la faute de RN et du socle."),
        ("Je veux dire à Jean-Luc Le Pen que non.", "Je veux dire à Jean-Luc Mélenchon que non."),
        # a name of the identity table that only the caption has
        ("Il faut le dire au maire du Havre.", "Il faut le dire au maire de Cannes."),
        ("Il en parle avec Marine hier.", "Il en parle avec hier."),
    ],
)
def test_g3_names_fail_on_a_changed_name(display, caption):
    ok, detail = _g3(display, caption)
    assert not ok and "name" in detail


def test_capital_names_skip_the_sentence_start():
    assert capital_names("Je vais à Paris. Il dit : Bonjour. Puis Jean-Luc Le Pen.") == [
        "jean luc",
        "le",
        "paris",
        "pen",
    ]
    assert capital_names("Voici l'Allemagne.") == ["allemagne"]
    assert capital_names("L'Allemagne gagne.") == ["allemagne"]
    assert capital_names("Allemagne gagne.") == []


def test_names_differ_uses_the_identity_table_in_both_directions():
    assert names_differ("Je parle", "je parle de marine")
    assert names_differ("Je parle de Marine", "je parle")
    assert not names_differ("Je parle de Marine", "je parle de marine")


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("investir", "désinvestir"),
        ("on va embaucher", "on va licencier"),
        ("on va accroître", "on va accru"),
        ("taxer les riches", "détaxer les riches"),
        ("nationaliser", "dénationaliser"),
        ("réguler", "dérégulation"),
        ("centraliser", "décentraliser"),
        ("armer", "désarmer"),
    ],
)
def test_direction_stems_count_a_prefix_change(one, other):
    assert key_terms(one)["direction"] != key_terms(other)["direction"]
    assert not _g3(f"Je veux {other} ici", f"Je veux {one} ici")[0]


def test_direction_stems_name_the_stem():
    assert key_terms("désinvestir")["direction"] == ["desinvesti"]
    assert key_terms("investissement")["direction"] == ["investi"]
    assert key_terms("les taxes")["direction"] == ["taxe"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("3 000 euros", "3000 euros"),
        ("3\u202f000 euros", "3000 euros"),
        ("2 300 000", "2300000"),
        ("en 2025 300 personnes", "en 2025 300 personnes"),
        ("un million", "1 million"),
        ("une fois par an, un an", "une fois par an, 1 an"),
        ("un, prendre des mesures", "un, prendre des mesures"),
        ("un homme", "un homme"),
        ("trois cent", "3 100"),
        ("vingt-deux ans", "22 ans"),
        ("trente et un euros", "31 euros"),
        ("quatre-vingts euros", "80 euros"),
        ("soixante-dix euros", "70 euros"),
        ("deux pour cent", "2 %"),
        ("2 pourcent", "2 %"),
    ],
)
def test_normalise_numbers(text, expected):
    assert normalise_numbers(text) == expected


def test_numbers_in_two_spellings_pass_g3():
    assert (
        _g3(
            "Il y a 3 000 euros et un million de gens.",
            "il y a trois mille euros et 1 million de gens",
        )[0]
        is False
    )
    assert _g3(
        "Il y a 3 000 euros et un million de gens.", "il y a 3000 euros et 1 million de gens"
    )[0]
    assert _g3("Il faut 5 % de plus.", "il faut cinq pour cent de plus")[0]
    assert _g3("Il faut 5 €.", "il faut 5 euros")[0]
    assert not _g3("Il faut 4 %.", "il faut cinq pour cent")[0]


def test_negation_stays_strict():
    # A dropped "ne" or "plus" fails: run B must see a removed negation.
    assert not _g3("Il y a pas de limite.", "il n'y a pas de limite")[0]
    assert not _g3("Je suis plus précis.", "je suis précis")[0]
    assert not _g3("Je veux le faire.", "je ne veux pas le faire")[0]


def test_g4_speaker():
    assert g4_speaker("S1", "Identified voice in the interview") == (True, "S1")
    assert not g4_speaker(None, "x")[0]
    assert not g4_speaker("S2", " ")[0]


def test_g5_live_url_and_archive():
    url = "https://example.org/a"
    assert g5_live(url, fetcher({url: (200, b"")}), None) == (True, url)
    assert g5_live(url, fetcher({}), "https://web.archive.org/web/1/x") == (
        True,
        "https://web.archive.org/web/1/x",
    )
    ok, detail = g5_live(url, fetcher({url: OSError("down")}), None)
    assert not ok and detail.startswith("A_gone")


def test_g6_archive_found_missing_and_three_tries():
    url = "https://example.org/a"
    api = WAYBACK_API + "https%3A%2F%2Fexample.org%2Fa"
    snapshot = {
        "archived_snapshots": {
            "closest": {
                "available": True,
                "status": "200",
                "url": "http://web.archive.org/web/2026/x",
            }
        }
    }
    assert g6_archive(url, fetcher({api: (200, json.dumps(snapshot).encode())})) == (
        True,
        "http://web.archive.org/web/2026/x",
    )
    empty = fetcher({api: (200, b'{"archived_snapshots": {}}')})
    assert g6_archive(url, empty) == (False, "no archive copy")
    assert len(empty.calls) == 1
    broken = fetcher({api: (503, b"")})
    ok, detail = g6_archive(url, broken)
    assert not ok and "503" in detail and len(broken.calls) == 3


def test_g7_date_window_and_basis():
    assert g7_date("2026-12-20", "t0", T0)[0]
    assert g7_date("2024-07-08", "window_start", T0)[0]
    assert not g7_date("2024-07-07", "published", T0)[0]
    assert not g7_date("2026-12-21", "published", T0)[0]
    assert not g7_date("2026-01-01", None, T0)[0]


def test_g7_wayback_capture_must_hold_the_extract():
    url = "https://attalpresident.fr/a"
    cdx = CDX_API + "https%3A%2F%2Fattalpresident.fr%2Fa"
    rows = json.dumps([["urlkey", "timestamp", "original"], ["k", "20250301000000", url]])
    page = f"https://web.archive.org/web/20250301000000id_/{url}"
    holds = fetcher({cdx: (200, rows.encode()), page: (200, f"<p>{STORED}</p>".encode())})
    assert g7_wayback(url, EXTRACT, "2025-03-01", T0, holds) == (
        True,
        "2025-03-01 (wayback 20250301000000)",
    )
    other = fetcher({cdx: (200, rows.encode()), page: (200, b"<p>Autre texte</p>")})
    assert g7_wayback(url, EXTRACT, "2025-03-01", T0, other) == (
        True,
        "date_override=2026-12-20 basis=t0",
    )
    assert g7_wayback(url, EXTRACT, "2025-03-01", T0, fetcher({}))[1].startswith("date_override")


def test_g8_typography_on_the_display_text():
    assert g8_typography("Il faut agir : maintenant !")[0]
    assert not g8_typography("Une baisse de 2.5 milliards")[0]


def test_g9_identity_uses_the_leak_function():
    def leaks(text):
        return ["attal"] if "Attal" in text else []

    assert g9_identity("[CANDIDAT] propose", leaks)[0]
    assert g9_identity("Gabriel Attal propose", leaks) == (False, "attal")


def test_g10_schema():
    assert g10_schema("attal", "Il faut baisser les impôts.", "https://example.org/a")[0]
    assert not g10_schema("attal", "Il faut baisser les impôts.", "pas une adresse")[0]


def statement(**changes):
    base = {
        "statement_id": "p1|q-core-03",
        "doc_id": "d1",
        "candidate_id": "attal",
        "extract": EXTRACT,
        "url": "https://www.youtube.com/watch?v=" + VIDEO,
        "video_id": VIDEO,
        "level": "S1",
        "proof": "voice",
        "date": "2026-11-01",
        "date_basis": "upload",
    }
    return base | changes


def test_check_statement_runs_the_gates_before_coding(tmp_path):
    (tmp_path / "d1.txt").write_text(" ".join(s.text for s in SEGMENTS), encoding="utf-8")
    (tmp_path / "d1.json").write_text(
        json.dumps([[s.start_sec, s.end_sec, s.text] for s in SEGMENTS]), encoding="utf-8"
    )
    fetch = fetcher({f"https://www.youtube.com/watch?v={VIDEO}&t=12s": (200, b"")})
    rows = check_statement(
        statement(),
        text_dir=tmp_path,
        t0=T0,
        mask=lambda t, c: t,
        leaks=lambda t: [],
        fetch=fetch,
        today="2026-12-21",
    )
    assert [(r["gate"], r["pass"]) for r in rows] == [
        ("G1", True),
        ("G2", True),
        ("G3", True),
        ("G4", True),
        ("G5", True),
        ("G6", False),
        ("G7", True),
        ("G9", True),
    ]
    assert rows[1]["detail"].endswith("&t=12s") and rows[0]["checked_on"] == "2026-12-21"
    failed = check_statement(
        statement(level=None),
        text_dir=tmp_path,
        t0=T0,
        mask=lambda t, c: t,
        leaks=lambda t: [],
        fetch=fetch,
        today="2026-12-21",
    )
    assert [r["gate"] for r in failed] == ["G1", "G2", "G3", "G4", "G7", "G9"]
    assert len(fetch.calls) == 4
