"""Tests of P1-7 (passage check) in `CitationGate`.

They justify the thresholds:
- excerpt (paraphrase): overlap >= 0.6 and >= 5 shared content tokens;
- verbatim quote: shingle containment >= 0.65 and a contiguous run of >= 5 words;
- a PDF with no extractable text is not verified.

All HTTP calls are mocked with `respx`.
"""

from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
import respx

from french_elections.citations import (
    DEFAULT_MIN_PASSAGE_OVERLAP,
    DEFAULT_MIN_PASSAGE_SHARED_TOKENS,
    DEFAULT_MIN_VERBATIM_CONTAINMENT,
    DEFAULT_MIN_VERBATIM_RUN_WORDS,
    CitationGate,
    compute_passage_overlap,
    compute_verbatim_match,
)
from french_elections.schemas import Citation, EvidenceTier

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

# Source passage (INSEE-style page text).
SOURCE = (
    "Fin 2025, la dette publique au sens de Maastricht atteint 3 482 milliards d'euros, "
    "soit 115,6 % du produit intérieur brut. Le déficit public s'établit à 5,4 % du PIB. "
    "Les dépenses de protection sociale augmentent de 4,1 % sur un an, portées par les "
    "pensions de retraite et les dépenses de santé."
)
# A faithful paraphrase of the source.
PARAPHRASE = (
    "La dette publique de Maastricht atteint 115,6 % du produit intérieur brut fin 2025, "
    "avec un déficit public de 5,4 % du PIB."
)
# Fabricated excerpts on the same topic: they reuse budget words of the source but
# state a claim that the source does not make.
FABRICATED = (
    "La dette publique et le déficit public baisseront en 2027 grâce à la hausse des "
    "recettes de TVA et aux économies sur les collectivités."
)
FABRICATED_DENSE = (
    "Le déficit public et la dette publique en pourcentage du PIB baisseront dès 2027 "
    "grâce aux recettes de TVA."
)


def _pdf_with_text(text: str) -> bytes:
    """Build a minimal valid one-page PDF that holds `text` in a Helvetica text object."""
    content = f"BT /F1 12 Tf 72 712 Td ({text}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def _citation(
    *,
    url: str,
    excerpt: str | None = None,
    verbatim_quote: str | None = None,
    title: str = "Dette publique au sens de Maastricht",
) -> Citation:
    return Citation(
        id="cit-passage",
        title=title,
        authors=["INSEE"],
        year=2026,
        venue_or_institution="INSEE",
        tier=EvidenceTier.TIER_2,
        url=url,  # type: ignore[arg-type]
        verified_at=NOW,
        excerpt=excerpt,
        verbatim_quote=verbatim_quote,
        stance="supporting",
    )


# ---------------------------------------------------------------------------
# Threshold justification on the pure scoring functions.
# ---------------------------------------------------------------------------


def test_defaults_are_the_p1_7_values() -> None:
    assert DEFAULT_MIN_PASSAGE_OVERLAP == 0.6
    assert DEFAULT_MIN_PASSAGE_SHARED_TOKENS == 5
    assert DEFAULT_MIN_VERBATIM_CONTAINMENT == 0.65
    assert DEFAULT_MIN_VERBATIM_RUN_WORDS == 5
    gate = CitationGate()
    assert gate.min_passage_overlap == 0.6
    assert gate.min_passage_shared_tokens == 5


def test_paraphrase_passes_and_fabrication_fails_at_0_6_but_not_at_0_25() -> None:
    good_score, good_shared = compute_passage_overlap(PARAPHRASE, [SOURCE])
    bad_score, bad_shared = compute_passage_overlap(FABRICATED, [SOURCE])
    dense_score, dense_shared = compute_passage_overlap(FABRICATED_DENSE, [SOURCE])
    assert good_score >= 0.6 and good_shared >= 5
    # The old threshold (0.25, 2 shared tokens) accepted both fabrications.
    assert bad_score >= 0.25 and bad_shared >= 2
    assert dense_score >= 0.25 and dense_shared >= 2
    # The token floor (5) rejects the first one; the score floor (0.6) the second one.
    assert bad_shared < 5
    assert dense_shared >= 5 and dense_score < 0.6


def test_short_excerpt_cannot_reach_five_shared_tokens() -> None:
    score, shared = compute_passage_overlap("Dette publique 2025.", [SOURCE])
    assert score == 1.0
    assert shared < 5


def test_verbatim_match_ignores_case_accents_and_punctuation() -> None:
    quote = "le deficit public s etablit a 5,4 % du PIB ; les depenses de protection sociale"
    containment, run = compute_verbatim_match(quote, [SOURCE])
    assert containment == 1.0
    assert run >= 10


def test_verbatim_match_rejects_reordered_words_and_accepts_one_small_cut() -> None:
    reordered = "du PIB le déficit public 5,4 % s'établit à la dette publique atteint"
    containment, run = compute_verbatim_match(reordered, [SOURCE])
    assert containment < 0.65 or run < 5
    # A quote with one dropped word keeps most shingles and a long run.
    cut = (
        "Les dépenses de protection sociale augmentent de 4,1 % sur un an, "
        "portées par pensions de retraite et les dépenses de santé"
    )
    containment_cut, run_cut = compute_verbatim_match(cut, [SOURCE])
    assert containment_cut >= 0.65 and run_cut >= 5


# ---------------------------------------------------------------------------
# Gate behaviour.
# ---------------------------------------------------------------------------


@respx.mock
async def test_gate_accepts_paraphrase_and_rejects_fabrication() -> None:
    url = "https://www.insee.fr/fr/statistiques/9000001"
    respx.get(url).mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "text/html"},
            text=f"<html><head><title>Dette publique</title></head><body>{SOURCE}</body></html>",
        )
    )
    async with CitationGate() as gate:
        good = await gate.verify_citation(_citation(url=url, excerpt=PARAPHRASE))
        bad = await gate.verify_citation(_citation(url=url, excerpt=FABRICATED))
        dense = await gate.verify_citation(_citation(url=url, excerpt=FABRICATED_DENSE))
        # The same fabrication passes under the old setting (0.25, 2 tokens).
    async with CitationGate(min_passage_overlap=0.25, min_passage_shared_tokens=2) as old_gate:
        old_bad = await old_gate.verify_citation(_citation(url=url, excerpt=FABRICATED))
    assert good.verified is True and good.passage_verified is True
    assert bad.verified is False and bad.passage_verified is False
    assert dense.verified is False and dense.passage_verified is False
    assert any("5 shared tokens" in r for r in bad.rejection_reasons)
    assert old_bad.verified is True


@respx.mock
async def test_gate_checks_verbatim_quote_against_page_text() -> None:
    url = "https://www.insee.fr/fr/statistiques/9000002"
    respx.get(url).mock(
        return_value=httpx.Response(
            200, headers={"Content-Type": "text/html"}, text=f"<html><body>{SOURCE}</body></html>"
        )
    )
    exact = "Le déficit public s'établit à 5,4 % du PIB."
    invented = "Le déficit public sera ramené à 3 % du PIB dès 2027 grâce aux réformes."
    async with CitationGate() as gate:
        ok = await gate.verify_citation(_citation(url=url, verbatim_quote=exact))
        ko = await gate.verify_citation(_citation(url=url, verbatim_quote=invented))
    assert ok.verified is True and ok.passage_verified is True
    assert ko.verified is False and ko.passage_verified is False
    assert any("Verbatim quote not found" in r for r in ko.rejection_reasons)


@respx.mock
async def test_gate_parses_pdf_text_and_checks_the_quote() -> None:
    url = "https://www.ccomptes.fr/sites/default/files/rapport-2026.pdf"
    respx.get(url).mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "application/pdf"},
            content=_pdf_with_text("La dette publique atteint 115,6 pour cent du PIB fin 2025."),
        )
    )
    async with CitationGate() as gate:
        resolved = await gate.resolve_url(url)
        result = await gate.verify_citation(
            _citation(url=url, verbatim_quote="la dette publique atteint 115,6 pour cent du PIB")
        )
    assert resolved.is_pdf is True and resolved.pdf_text_extracted is True
    assert resolved.text_snippet is not None and "115,6" in resolved.text_snippet
    assert result.verified is True and result.passage_verified is True


@pytest.mark.parametrize("excerpt", [None, "La dette publique atteint 115,6 % du PIB fin 2025."])
@respx.mock
async def test_pdf_without_text_is_not_verified(excerpt: str | None) -> None:
    url = "https://www.ccomptes.fr/sites/default/files/scan-2026.pdf"
    respx.get(url).mock(
        return_value=httpx.Response(
            200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.7 scanned image"
        )
    )
    async with CitationGate() as gate:
        result = await gate.verify_citation(_citation(url=url, excerpt=excerpt))
    assert result.verified is False
    assert any("PDF has no extractable text" in r for r in result.rejection_reasons)


@respx.mock
async def test_verbatim_quote_on_doi_metadata_only_gives_a_warning() -> None:
    doi = "10.1257/aer.20990001"
    respx.get(f"https://api.crossref.org/works/{doi}").mock(
        return_value=httpx.Response(
            200,
            json={
                "message": {
                    "DOI": doi,
                    "type": "journal-article",
                    "title": ["Public Debt and Growth in France"],
                    "container-title": ["American Economic Review"],
                    "URL": f"https://doi.org/{doi}",
                }
            },
        )
    )
    citation = Citation(
        id="cit-doi",
        title="Public Debt and Growth in France",
        authors=["A. Author"],
        year=2025,
        venue_or_institution="American Economic Review",
        tier=EvidenceTier.TIER_2,
        doi=doi,
        url=f"https://doi.org/{doi}",  # type: ignore[arg-type]
        verified_at=NOW,
        verbatim_quote="A sentence from the body of the article that no abstract contains.",
        stance="supporting",
    )
    async with CitationGate() as gate:
        result = await gate.verify_citation(citation)
    assert result.verified is True
    assert result.passage_verified is None
    assert any("Verbatim quote not checked" in w for w in result.warnings)


def test_gate_rejects_bad_thresholds() -> None:
    with pytest.raises(ValueError):
        CitationGate(min_verbatim_containment=1.5)
    with pytest.raises(ValueError):
        CitationGate(min_passage_shared_tokens=0)
