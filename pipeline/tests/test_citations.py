"""Offline unit tests for the anti-hallucination Citation Gate & 4-Tier Evidence Pyramid.

All external HTTP calls (Crossref, OpenAlex, HAL, institutional URLs, and Wayback
Machine) are mocked deterministically with `respx` so tests require zero network access.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

import httpx
import pytest
import respx

from french_elections.citations import (
    CELLAR_ACCEPT_HEADER,
    CELLAR_CELEX_API,
    CROSSREF_WORKS_API,
    HAL_SEARCH_API,
    OPENALEX_WORKS_API,
    TIER_4_ORIENTATION_DISCLOSURES,
    WAYBACK_AVAILABILITY_API,
    CitationGate,
    build_cellar_celex_url,
    classify_evidence_tier,
    compute_passage_overlap,
    extract_domain,
    extract_eurlex_celex_id,
    get_tier_4_orientation_disclosure,
    normalize_doi,
    reconstruct_openalex_abstract,
)
from french_elections.schemas import (
    BilingualText,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    EvidenceTier,
    PolicyDomain,
)
from french_elections.typography import is_valid_french_typography

NOW = datetime(2026, 12, 15, 18, 0, tzinfo=UTC)


def _make_citation(
    *,
    citation_id: str = "cit-1",
    title: str = "Minimum Wages and Employment: A Meta-Analysis",
    venue: str = "American Economic Review",
    tier: EvidenceTier = EvidenceTier.TIER_2,
    doi: str | None = None,
    url: str = "https://www.insee.fr/fr/statistiques/7728903",
    excerpt: str | None = None,
    stance: str = "supporting",
    orientation_disclosure: BilingualText | None = None,
) -> Citation:
    """Build a valid `Citation` test fixture."""
    return Citation(
        id=citation_id,
        title=title,
        authors=["A. Researcher"],
        year=2025,
        venue_or_institution=venue,
        tier=tier,
        doi=doi,
        url=url,  # type: ignore[arg-type]
        verified_at=NOW,
        excerpt=excerpt,
        stance=stance,  # type: ignore[arg-type]
        orientation_disclosure=orientation_disclosure,
    )


# ---------------------------------------------------------------------------
# 1. Pure helpers: DOI normalization, domain extraction, OpenAlex abstracts
# ---------------------------------------------------------------------------


class TestPureHelpers:
    """Verify deterministic DOI normalization, URL domain unwrapping, and text helpers."""

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("10.1257/AER.20190001", "10.1257/aer.20190001"),
            ("https://doi.org/10.1093/qje/qju018", "10.1093/qje/qju018"),
            ("http://dx.doi.org/10.1017/9781009325844.", "10.1017/9781009325844"),
            ("DOI: 10.3386/w31000;", "10.3386/w31000"),
            ("  https://doi.org/10.1002/14651858.CD000001  ", "10.1002/14651858.cd000001"),
            ("not-a-doi", None),
            ("10.12/short-prefix", None),
            ("", None),
            (None, None),
        ],
    )
    def test_normalize_doi(self, raw: str | None, expected: str | None) -> None:
        assert normalize_doi(raw) == expected

    def test_extract_domain_unwraps_wayback(self) -> None:
        archived = (
            "https://web.archive.org/web/20260501120000/"
            "https://www.insee.fr/fr/statistiques/7728903"
        )
        assert extract_domain(archived) == "insee.fr"
        assert extract_domain("https://WWW.CCOMPTES.FR/fr/rapport") == "ccomptes.fr"
        assert extract_domain(None) is None

    def test_reconstruct_openalex_abstract(self) -> None:
        inverted = {
            "French": [0],
            "pension": [1],
            "expenditure": [2],
            "reached": [3],
            "13.8%": [4],
            "of": [5],
            "GDP.": [6],
        }
        assert (
            reconstruct_openalex_abstract(inverted)
            == "French pension expenditure reached 13.8% of GDP."
        )
        assert reconstruct_openalex_abstract({}) is None
        assert reconstruct_openalex_abstract(None) is None


# ---------------------------------------------------------------------------
# 2. 4-Tier Evidence Pyramid classification & Tier 4 disclosure registry
# ---------------------------------------------------------------------------


class TestEvidenceTierClassification:
    """Verify deterministic 4-Tier Evidence Pyramid rules across all tiers (D09)."""

    @pytest.mark.parametrize(
        ("url", "doi", "venue", "is_meta", "is_pr"),
        [
            ("https://www.ipcc.ch/report/ar6/wg3/", None, "IPCC AR6 WG3", False, False),
            ("https://www.ipbes.net/global-assessment", None, "IPBES", False, False),
            (
                "https://www.cochranelibrary.com/cdsr/doi/10.1002/14651858.CD001234",
                "10.1002/14651858.CD001234",
                "Cochrane Database of Systematic Reviews",
                False,
                True,
            ),
            (
                "https://www.campbellcollaboration.org/better-evidence/review",
                None,
                "Campbell Collaboration",
                False,
                False,
            ),
            (
                "https://doi.org/10.1017/9781009325844",
                "10.1017/9781009325844",
                "Cambridge University Press",
                False,
                False,
            ),
            (
                "https://doi.org/10.59327/IPCC/AR6-9789291691647",
                "10.59327/IPCC/AR6-9789291691647",
                "GIEC",
                False,
                False,
            ),
            (
                "https://www.aeaweb.org/articles?id=10.1257/jel.2020",
                "10.1257/jel.2020",
                "Journal of Economic Literature",
                True,
                True,
            ),
            (None, None, "Méta-analyse sur le salaire minimum", False, False),
        ],
    )
    def test_tier_1_classification(
        self,
        url: str | None,
        doi: str | None,
        venue: str,
        is_meta: bool,
        is_pr: bool,
    ) -> None:
        assert (
            classify_evidence_tier(
                url=url,
                doi=doi,
                venue_or_institution=venue,
                is_meta_analysis=is_meta,
                is_peer_reviewed=is_pr,
            )
            == EvidenceTier.TIER_1
        )

    @pytest.mark.parametrize(
        ("url", "venue", "is_pr"),
        [
            ("https://www.insee.fr/fr/statistiques/7728903", "INSEE", False),
            ("https://ec.europa.eu/eurostat/databrowser/view/gov_10dd_edpt1", "Eurostat", False),
            (
                "https://www.ccomptes.fr/fr/publications/rapport-public-2026",
                "Cour des comptes",
                False,
            ),
            ("https://www.ipp.eu/publication/reforme-retraites-2025/", "IPP", False),
            ("https://www.cae-eco.fr/les-notes-du-cae", "Conseil d'analyse économique", False),
            ("https://www.rte-france.com/analyses-tendances-et-prospectives", "RTE", False),
            ("https://odre.opendatasoft.com/api/explore/v2.1/catalog", "RTE ODRE", False),
            ("https://www.hautconseilclimat.fr/publications/rapport-2026/", "HCC", False),
            ("https://www.conseil-etat.fr/avis-consultatifs", "Conseil d'État", False),
            (
                "https://www.conseil-constitutionnel.fr/decision/2026",
                "Conseil constitutionnel",
                False,
            ),
            ("https://www.vie-publique.fr/rapports/12345", "Vie-publique", False),
            ("https://drees.solidarites-sante.gouv.fr/publications/etudes", "DREES", False),
            ("https://dares.travail-emploi.gouv.fr/donnees/chomage", "DARES", False),
            ("https://www.cor-retraites.fr/node/600", "COR", False),
            ("https://publications.europa.eu/resource/cellar/abc/DOC_1", "EUR-Lex", False),
            ("https://curia.europa.eu/site/upload/docs/cp210192en.pdf", "CJEU", False),
            ("https://www.education.gouv.fr/sites/default/files/depp.pdf", "DEPP", False),
            ("https://www.justice.gouv.fr/sites/default/files/rapport.pdf", "Justice", False),
            ("https://www.data.gouv.fr/datasets/plf-2026", "data.gouv.fr", False),
            ("https://www.cre.fr/fileadmin/Documents/CP_CRE.pdf", "CRE", False),
            ("https://www2.assemblee-nationale.fr/static/17/PLF2025.pdf", "AN", False),
            ("https://en.asnr.fr/sites/enasnr/files/Report-2025.pdf", "ASNR", False),
            ("https://bofip.impots.gouv.fr/bofip/14705-PGP.html", "BOFiP", False),
            ("https://www.irdes.fr/documentation/syntheses/assistants.pdf", "IRDES", False),
            ("https://www.nao.org.uk/wp-content/uploads/2014/02/report.pdf", "NAO", False),
            ("https://www.acer.europa.eu/sites/default/files/assessment.pdf", "ACER", False),
            ("https://data.consilium.europa.eu/doc/document/PE-6/en/pdf", "Council EU", False),
            ("https://prd.frontex.europa.eu/wp-content/uploads/doc.pdf", "Frontex", False),
            ("https://economy-finance.ec.europa.eu/economic-surveillance/france_en", "EC", False),
            ("https://defence-industry-space.ec.europa.eu/asap_en", "EC DEFIS", False),
            ("https://www.senat.fr/rap/a25-654/a25-654-syn.pdf", "Sénat", False),
            (
                "https://www.service-public.gouv.fr/particuliers/vosdroits/F2971",
                "Service-public.gouv.fr (DILA)",
                False,
            ),
            (
                "https://www.statistiques.developpement-durable.gouv.fr/bilan-annuel-des-transports-en-2024",
                "SDES",
                False,
            ),
            (
                "https://www.fonction-publique.gouv.fr/files/files/publications/ra_2025.pdf",
                "DGAFP",
                False,
            ),
            (
                "https://www.enseignementsup-recherche.gouv.fr/sites/default/files/2025-11/nf-sies.pdf",
                "MESR-SIES",
                False,
            ),
            (
                "https://lekiosque.finances.gouv.fr/fichiers/etudes/thematiques/A2023.pdf",
                "DGDDI",
                False,
            ),
            ("https://sante.gouv.fr/IMG/pdf/rapport_securite.pdf", "Ministère de la Santé", False),
            (
                "https://ansm.sante.fr/qui-sommes-nous/rapport-dactivite-2025",
                "ANSM",
                False,
            ),
            ("https://igas.gouv.fr/sites/igas/files/2025-07/rapport.pdf", "IGAS", False),
            (
                "https://www.impots.gouv.fr/dgfip-statistiques-les-impots-de-production-en-2024",
                "DGFiP",
                False,
            ),
            (
                "https://www.entreprises.gouv.fr/files/files/presse/2026/barometre.pdf",
                "DGE",
                False,
            ),
            ("https://www.bmvg.de/de/aktuelles/deutschland-investiert", "BMVg", False),
            ("https://www.bundestag.de/dokumente/textarchiv/2026/kw48", "Bundestag", False),
            ("https://www.echr.coe.int/documents/d/echr/convention_eng", "ECHR", False),
            (
                "https://research.europarl.europa.eu/EPRS_BRI(2025)775908",
                "European Parliamentary Research Service",
                False,
            ),
            (
                "https://www.nato.int/en/about-us/official-texts-and-resources/official-texts/2025/06/25/the-hague-summit-declaration",
                "NATO",
                False,
            ),
            ("https://nces.ed.gov/programs/coe/indicator/cnu", "NCES", False),
            (
                "https://juricaf.org/arret/CONSEILDELEUROPE-COUREUROPEENNEDESDROITSDELHOMME-20210722-001211119",
                "Cour européenne des droits de l'homme (texte sur Juricaf)",
                False,
            ),
            (
                "https://www.elysee.fr/en/french-presidency/constitution-of-4-october-1958",
                "Presidency of the French Republic",
                False,
            ),
            (
                "https://www.elysee.fr/la-presidence/la-constitution-du-4-octobre-1958",
                "Présidence de la République",
                False,
            ),
            ("https://www.aeaweb.org/articles?id=10.1257/aer.2022", "AER", False),
            ("https://custom-journal.example/paper/42", "Revue Économique", True),
            (
                "https://web.archive.org/web/20260501/https://www.insee.fr/fr/statistiques/1",
                "Archive",
                False,
            ),
        ],
    )
    def test_tier_2_classification(self, url: str, venue: str, is_pr: bool) -> None:
        assert (
            classify_evidence_tier(
                url=url,
                doi=None,
                venue_or_institution=venue,
                is_peer_reviewed=is_pr,
            )
            == EvidenceTier.TIER_2
        )

    @pytest.mark.parametrize(
        ("url", "doi", "venue"),
        [
            ("https://www.nber.org/papers/w32000", "10.3386/w32000", "NBER"),
            ("https://cepr.org/publications/dp19000", None, "CEPR Discussion Paper"),
            ("https://hal.science/hal-04123456", None, "HAL Open Archive"),
            ("https://archives-ouvertes.fr/hal-03999999", None, "HAL"),
            ("https://www.iza.org/publications/dp/16500", None, "IZA"),
            ("https://papers.ssrn.com/sol3/papers.cfm?abstract_id=4500000", None, "SSRN"),
            (
                "https://www.oecd.org/en/publications/economic-outlook.html",
                "10.1787/eco-2026",
                "OECD",
            ),
            ("https://www.imf.org/en/Publications/WEO", "10.5089/979840020", "IMF"),
            ("https://www.worldbank.org/en/publication/wdr", None, "World Bank"),
            ("https://www.ecb.europa.eu/pub/economic-bulletin", None, "ECB"),
            ("https://www.ofce.sciences-po.fr/pdf/pbrief/2026/pbrief130.pdf", None, "OFCE"),
            ("https://ife.eco/ofce/publications/2026-budget", None, "Sciences Po"),
            ("https://www.ademe.fr/transitions-2050/", None, "ADEME"),
            (
                "https://www.banque-france.fr/fr/publications-et-statistiques",
                None,
                "Banque de France",
            ),
            (
                "https://www.strategie-plan.gouv.fr/en/publications/climate-action",
                None,
                "Haut-commissariat à la Stratégie et au Plan",
            ),
            (
                "https://doi.org/10.1101/2020.07.07.20147975",
                "10.1101/2020.07.07.20147975",
                "medRxiv",
            ),
            (
                "https://edworkingpapers.com/sites/default/files/ai25-1315.pdf",
                None,
                "Annenberg Institute at Brown University",
            ),
            (
                "https://www.povertyactionlab.org/evaluation/career-mentoring-secondary-students-france-actenses",
                None,
                "J-PAL",
            ),
            (
                "https://eurohealthobservatory.who.int/publications/i/netherlands-health-system-review-2016",
                None,
                "WHO European Observatory on Health Systems and Policies",
            ),
        ],
    )
    def test_tier_3_classification(
        self,
        url: str,
        doi: str | None,
        venue: str,
    ) -> None:
        assert (
            classify_evidence_tier(url=url, doi=doi, venue_or_institution=venue)
            == EvidenceTier.TIER_3
        )

    @pytest.mark.parametrize(
        ("url", "venue"),
        [
            ("https://www.institutmontaigne.org/analyses/budget-2027", "Institut Montaigne"),
            ("https://tnova.fr/economie-social/fiscalite-2027/", "Terra Nova"),
            ("https://www.ifrap.org/budget-et-fiscalite/depense-publique", "Fondation iFRAP"),
            ("https://institut-rousseau.fr/etude-transition-ecologique/", "Institut Rousseau"),
            ("https://www.cepii.fr/PDF_PUB/lettre/2026/let450.pdf", "CEPII"),
            ("https://www.fondapol.org/etude/retraites/", "Fondapol"),
            ("https://theshiftproject.org/article/plan-transformation/", "The Shift Project"),
            ("https://unknown-commentary-blog.example/opinion", "Editorial Blog"),
            # Explicitly retained as Tier 4: professional advocacy, third-party media/mirrors,
            # policy institute news briefs, and non-constitutional executive communications.
            (
                "https://www.ordre-infirmiers.fr/l-ordre-national-des-infirmiers-porte-la-voix-de-la-profession",
                "Ordre national des infirmiers",
            ),
            (
                "https://www.sistemapenale.it/pdf_contenuti/1729667293_cepej-evaluation-report.pdf",
                "Council of Europe, European Commission for the Efficiency of Justice (CEPEJ)",
            ),
            (
                "https://www.banquedesterritoires.fr/reindustrialisation-bpifrance-et-trendeo",
                "Localtis, Banque des Territoires",
            ),
            (
                "https://www.kielinstitut.de/media/news/eu-tariffs-against-china-redirect-trade/",
                "Kiel Institute for the World Economy",
            ),
            (
                "https://www.enssib.fr/bibliotheque-numerique/documents/72310-illettrisme.pdf",
                "ANLCI (copy hosted by enssib)",
            ),
            (
                "https://www.elysee.fr/emmanuel-macron/2026/05/01/discours-politique",
                "Présidence de la République",
            ),
        ],
    )
    def test_tier_4_classification(self, url: str, venue: str) -> None:
        assert (
            classify_evidence_tier(url=url, doi=None, venue_or_institution=venue)
            == EvidenceTier.TIER_4
        )

    def test_tier_4_think_tank_never_promoted_even_if_flagged_peer_reviewed(self) -> None:
        tier = classify_evidence_tier(
            url="https://www.institutmontaigne.org/analyses/chiffrage",
            doi=None,
            venue_or_institution="Institut Montaigne",
            is_meta_analysis=True,
            is_peer_reviewed=True,
        )
        assert tier == EvidenceTier.TIER_4

    @pytest.mark.parametrize(
        ("url", "venue", "expected"),
        [
            # Structural rule: hosts under gouv.fr and europa.eu are official sources (Tier 2).
            (
                "https://presse.economie.gouv.fr/communique-de-presse-budget-2026/",
                "Ministère de l'Économie (communiqué de presse)",
                EvidenceTier.TIER_2,
            ),
            (
                "https://climate.ec.europa.eu/eu-action/eu-emissions-trading-system-eu-ets_en",
                "European Commission, DG CLIMA",
                EvidenceTier.TIER_2,
            ),
            (
                "https://www.eea.europa.eu/en/analysis/indicators/greenhouse-gas-emissions",
                "European Environment Agency",
                EvidenceTier.TIER_2,
            ),
            (
                "https://www.hcfea.gouv.fr/sites/default/files/rapport-accueil-enfants.pdf",
                "Haut Conseil de la famille, de l'enfance et de l'âge",
                EvidenceTier.TIER_2,
            ),
            # Explicit Tier 2 entry: State public administrative body.
            (
                "https://www.cleiss.fr/docs/regimes/regime_france.html",
                "CLEISS",
                EvidenceTier.TIER_2,
            ),
            # Explicit Tier 3 entries: official agencies and local authority, not independent.
            (
                "https://www.anil.org/aj-loi-climat-resilience-logement/",
                "ANIL",
                EvidenceTier.TIER_3,
            ),
            (
                "https://www.apur.org/fr/nos-travaux/logements-vacants-paris",
                "Atelier parisien d'urbanisme",
                EvidenceTier.TIER_3,
            ),
            (
                "https://www.paris.fr/pages/le-budget-de-la-ville-de-paris-2026",
                "Ville de Paris",
                EvidenceTier.TIER_3,
            ),
            # Wayback copies of an official host keep the official tier.
            (
                "https://web.archive.org/web/20260501/https://www.eea.europa.eu/en/analysis",
                "Archive",
                EvidenceTier.TIER_2,
            ),
        ],
    )
    def test_official_public_bodies_are_not_tier_4(
        self, url: str, venue: str, expected: EvidenceTier
    ) -> None:
        assert classify_evidence_tier(url=url, doi=None, venue_or_institution=venue) == expected

    @pytest.mark.parametrize(
        ("url", "venue"),
        [
            # Press, news, law firms, blogs, advocacy and NGO legal databases stay Tier 4.
            ("https://www.publicsenat.fr/actualites/politique/budget-2026", "Public Sénat"),
            ("https://www.maire-info.com/finances-locales/article.asp?param=1", "Maire info"),
            (
                "https://localtis.banquedesterritoires.fr/habitat/logement-social",
                "Localtis, Banque des Territoires",
            ),
            ("https://www.touteleurope.eu/environnement/marche-carbone/", "Toute l'Europe"),
            (
                "https://www.connaissancedesenergies.org/fiche-pedagogique/ets",
                "Connaissance des Énergies",
            ),
            (
                "https://www.leclubdesjuristes.com/politique/loi-immigration/",
                "Le Club des juristes",
            ),
            ("https://www.dlapiper.com/en/insights/publications/2025/eu-ets", "DLA Piper"),
            (
                "https://blog.landot-avocats.net/2025/03/01/fonction-publique-territoriale/",
                "Landot & associés",
            ),
            (
                "https://www.asylumlawdatabase.eu/en/case-law/france-conseil-detat",
                "European Database of Asylum Law",
            ),
            # Look-alike hosts must not match the official suffixes.
            ("https://fakegouv.fr/communique", "Unknown"),
            ("https://presse.economie.gouv.fr.example.com/communique", "Unknown"),
            ("https://noteuropa.eu/analysis", "Unknown"),
            # Unknown non-official hosts still fall back to Tier 4.
            ("https://unknown-commentary-blog.example/opinion-budget", "Editorial Blog"),
        ],
    )
    def test_news_commentary_and_unknown_hosts_stay_tier_4(self, url: str, venue: str) -> None:
        assert (
            classify_evidence_tier(url=url, doi=None, venue_or_institution=venue)
            == EvidenceTier.TIER_4
        )

    def test_explicit_tier_3_entries_win_over_official_suffix_rule(self) -> None:
        assert (
            classify_evidence_tier(url="https://www.strategie.gouv.fr/publications/note")
            == EvidenceTier.TIER_3
        )
        assert (
            classify_evidence_tier(url="https://www.ecb.europa.eu/pub/economic-bulletin")
            == EvidenceTier.TIER_3
        )

    def test_tier_4_registry_wins_over_official_suffix_rule(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # A Tier 4 venue on an official host stays Tier 4 (registry check runs first).
        assert (
            classify_evidence_tier(
                url="https://www.hcfea.gouv.fr/sites/default/files/annexe.pdf",
                venue_or_institution="Institut Montaigne",
            )
            == EvidenceTier.TIER_4
        )
        # A registry host under an official suffix is never promoted.
        disclosure = TIER_4_ORIENTATION_DISCLOSURES["institutmontaigne.org"]
        monkeypatch.setitem(TIER_4_ORIENTATION_DISCLOSURES, "thinktank.europa.eu", disclosure)
        assert (
            classify_evidence_tier(url="https://thinktank.europa.eu/analysis/budget")
            == EvidenceTier.TIER_4
        )

    @respx.mock
    async def test_blog_titled_meta_analysis_is_not_promoted_to_tier_1(self) -> None:
        blog_url = "https://opinion-blog.example/meta-analyse-budget-2027"
        respx.get(blog_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Méta-analyse du budget 2027</title></head></html>",
            )
        )
        cit = _make_citation(
            citation_id="c-blog-meta",
            title="Méta-analyse du budget 2027",
            venue="Opinion Blog",
            tier=EvidenceTier.TIER_4,
            url=blog_url,
            orientation_disclosure=BilingualText(
                fr="Blog d'opinion indépendant (Tier 4).",
                en="Independent opinion blog (Tier 4).",
            ),
        )
        async with CitationGate() as gate:
            res = await gate.verify_citation(cit)

        assert res.verified is True
        assert res.classified_tier == EvidenceTier.TIER_4

    def test_tier_4_registry_disclosures_bilingual_and_valid_fr_typography(self) -> None:
        required_domains = {
            "institutmontaigne.org",
            "tnova.fr",
            "ifrap.org",
            "institut-rousseau.fr",
            "cepii.fr",
            "fondapol.org",
        }
        assert required_domains.issubset(TIER_4_ORIENTATION_DISCLOSURES.keys())
        for domain, disclosure in TIER_4_ORIENTATION_DISCLOSURES.items():
            assert disclosure.fr.strip(), f"Missing FR disclosure for {domain}"
            assert disclosure.en.strip(), f"Missing EN disclosure for {domain}"
            assert is_valid_french_typography(disclosure.fr), (
                f"Invalid French Imprimerie nationale typography in Tier 4 disclosure for "
                f"{domain}: {disclosure.fr!r}"
            )

        # Lookup by venue name alone and domain alias works.
        assert get_tier_4_orientation_disclosure(venue_or_institution="Terra Nova") is not None
        assert get_tier_4_orientation_disclosure(url="https://shiftproject.org/note") is not None
        assert get_tier_4_orientation_disclosure(url="https://random-blog.example/x") is None


# ---------------------------------------------------------------------------
# 3. Crossref, OpenAlex, HAL, Live URL, and Wayback Machine mocked APIs
# ---------------------------------------------------------------------------


class TestCitationGateApiResolution:
    """Verify Crossref -> OpenAlex fallback, HAL search, URL checks, and Wayback parsing."""

    @respx.mock
    async def test_crossref_hit_verifies_peer_reviewed_doi(self) -> None:
        doi = "10.1093/qje/qju018"
        route = respx.get(f"{CROSSREF_WORKS_API}/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "message": {
                        "DOI": "10.1093/QJE/QJU018",
                        "type": "journal-article",
                        "title": ["Capital is Back: Wealth-Income Ratios in Rich Countries"],
                        "container-title": ["The Quarterly Journal of Economics"],
                        "author": [
                            {"given": "Thomas", "family": "Piketty"},
                            {"given": "Gabriel", "family": "Zucman"},
                        ],
                        "issued": {"date-parts": [[2014, 8]]},
                        "URL": "https://doi.org/10.1093/qje/qju018",
                        "abstract": (
                            "<jats:p>We show that wealth-income ratios have risen sharply "
                            "in rich countries since 1970.</jats:p>"
                        ),
                    },
                },
            )
        )

        citation = _make_citation(
            title="Capital is Back: Wealth-Income Ratios in Rich Countries",
            venue="QJE",
            tier=EvidenceTier.TIER_3,  # Intentionally under-classified to test reclassification.
            doi="10.1093/QJE/QJU018",
            url="https://doi.org/10.1093/qje/qju018",
            excerpt="Wealth-income ratios have risen sharply in rich countries since 1970.",
        )

        async with CitationGate(mailto="research@french-elections.test") as gate:
            result = await gate.verify_citation(citation)

        assert route.called
        request = route.calls.last.request
        assert "french-elections/" in request.headers["User-Agent"]
        assert request.url.params["mailto"] == "research@french-elections.test"

        assert result.verified is True
        assert result.verification_source == "crossref"
        assert result.normalized_doi == doi
        assert result.classified_tier == EvidenceTier.TIER_2
        assert result.tier_reclassified is True
        assert result.passage_verified is True
        assert result.passage_overlap_score is not None and result.passage_overlap_score >= 0.8
        assert result.verified_citation is not None
        assert result.verified_citation.doi == doi
        assert result.verified_citation.tier == EvidenceTier.TIER_2
        assert result.verified_citation.verification_source == "crossref"

    @respx.mock
    async def test_crossref_404_falls_back_to_openalex(self) -> None:
        doi = "10.1038/s41558-023-01600-z"
        crossref_route = respx.get(f"{CROSSREF_WORKS_API}/{doi}").mock(
            return_value=httpx.Response(404, json={"status": "failed"})
        )
        openalex_route = respx.get(f"{OPENALEX_WORKS_API}/https://doi.org/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W4321000001",
                    "doi": f"https://doi.org/{doi}",
                    "title": "Decarbonization pathways for European electricity grids",
                    "publication_year": 2023,
                    "type": "article",
                    "authorships": [{"author": {"display_name": "Claire Dupont"}}],
                    "primary_location": {
                        "landing_page_url": "https://www.nature.com/articles/s41558-023-01600-z",
                        "source": {
                            "display_name": "Nature Climate Change",
                            "type": "journal",
                        },
                    },
                    "abstract_inverted_index": {
                        "European": [0],
                        "electricity": [1],
                        "decarbonization": [2],
                        "combines": [3],
                        "nuclear": [4],
                        "and": [5],
                        "renewables": [6],
                        "capacity.": [7],
                    },
                },
            )
        )

        citation = _make_citation(
            title="Decarbonization pathways for European electricity grids",
            venue="Nature Climate Change",
            tier=EvidenceTier.TIER_2,
            doi=doi,
            url="https://www.nature.com/articles/s41558-023-01600-z",
            excerpt=(
                "European electricity decarbonization combines nuclear and renewables capacity."
            ),
        )

        async with CitationGate(openalex_api_key="test-key-123") as gate:
            result = await gate.verify_citation(citation)

        assert crossref_route.call_count == 1  # 404 is not retried.
        assert openalex_route.call_count == 1
        assert openalex_route.calls.last.request.url.params["api_key"] == "test-key-123"
        assert result.verified is True
        assert result.verification_source == "openalex"
        assert result.classified_tier == EvidenceTier.TIER_2
        assert result.passage_verified is True
        assert result.resolved_url == "https://www.nature.com/articles/s41558-023-01600-z"

    @respx.mock
    async def test_total_doi_404_rejected(self) -> None:
        doi = "10.9999/hallucinated.2027.99999"
        respx.get(f"{CROSSREF_WORKS_API}/{doi}").mock(return_value=httpx.Response(404))
        respx.get(f"{OPENALEX_WORKS_API}/https://doi.org/{doi}").mock(
            return_value=httpx.Response(404)
        )

        citation = _make_citation(
            title="Fabricated Economic Consensus Study",
            venue="American Economic Review",
            tier=EvidenceTier.TIER_2,
            doi=doi,
            url=f"https://doi.org/{doi}",
        )

        async with CitationGate() as gate:
            result = await gate.verify_citation(citation)

        assert result.verified is False
        assert result.verified_citation is None
        assert any("Crossref and OpenAlex" in reason for reason in result.rejection_reasons)

    @respx.mock
    async def test_search_openalex_and_hal_parsing(self) -> None:
        respx.get(OPENALEX_WORKS_API).mock(
            return_value=httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org/W100",
                            "doi": "https://doi.org/10.1257/aer.20201000",
                            "title": "Fiscal Multipliers in Euro Area Economies",
                            "publication_year": 2024,
                            "type": "article",
                            "authorships": [{"author": {"display_name": "Jean Martin"}}],
                            "primary_location": {
                                "landing_page_url": "https://www.aeaweb.org/articles?id=10.1257/aer.20201000",
                                "source": {
                                    "display_name": "American Economic Review",
                                    "type": "journal",
                                },
                            },
                            "abstract_inverted_index": {"Fiscal": [0], "multipliers": [1]},
                        }
                    ]
                },
            )
        )
        respx.get(HAL_SEARCH_API).mock(
            return_value=httpx.Response(
                200,
                json={
                    "response": {
                        "numFound": 2,
                        "docs": [
                            {
                                "halId_s": "hal-04111111",
                                "title_s": ["Réforme des retraites en France : effets budgétaires"],
                                "authFullName_s": ["Antoine Bozio", "Simon Rabaté"],
                                "producedDateY_i": 2024,
                                "doiId_s": "10.3406/estat.2024.0001",
                                "uri_s": "https://hal.science/hal-04111111",
                                "journalTitle_s": "Économie et Statistique",
                                "docType_s": "ART",
                                "peerReviewing_s": "1",
                                "abstract_s": ["Analyse microsimulée du système de retraites."],
                            },
                            {
                                "halId_s": "hal-04222222",
                                "title_s": "Document de travail sur la fiscalité du capital",
                                "authFullName_s": "Camille Landais",
                                "publicationDateY_i": "2025",
                                "docType_s": "UNDEFINED",
                                "peerReviewing_s": "0",
                            },
                        ],
                    }
                },
            )
        )

        async with CitationGate() as gate:
            oa_works = await gate.search_openalex("fiscal multipliers euro area", limit=5)
            hal_works = await gate.search_hal("retraites france", limit=5)
            assert await gate.search_openalex("   ") == []
            assert await gate.search_hal("") == []

        assert len(oa_works) == 1
        assert oa_works[0].source == "openalex"
        assert oa_works[0].doi == "10.1257/aer.20201000"
        assert oa_works[0].is_peer_reviewed is True
        assert oa_works[0].abstract == "Fiscal multipliers"

        assert len(hal_works) == 2
        assert hal_works[0].source == "hal"
        assert hal_works[0].authors == ("Antoine Bozio", "Simon Rabaté")
        assert hal_works[0].is_peer_reviewed is True
        assert hal_works[0].url == "https://hal.science/hal-04111111"
        assert hal_works[0].abstract == "Analyse microsimulée du système de retraites."

        assert hal_works[1].authors == ("Camille Landais",)
        assert hal_works[1].year == 2025
        assert hal_works[1].url == "https://hal.science/hal-04222222"
        assert hal_works[1].venue == "HAL Open Archive"
        assert hal_works[1].is_peer_reviewed is False

    @respx.mock
    async def test_institutional_url_200_with_redirect_and_wayback(self) -> None:
        source_url = "https://www.insee.fr/fr/statistiques/old-slug"
        final_url = "https://www.insee.fr/fr/statistiques/7728903"
        archive_url = f"https://web.archive.org/web/20260501120000/{final_url}"

        respx.get(source_url).mock(
            return_value=httpx.Response(301, headers={"Location": final_url})
        )
        respx.get(final_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                text=(
                    "<html><head><title>Dette publique au sens de Maastricht — INSEE</title>"
                    "<script>var ignored = 'should not appear';</script></head>"
                    "<body><p>Au troisième trimestre 2026, la dette publique de la France "
                    "atteint 113,7 % du PIB selon les comptes nationaux trimestriels.</p>"
                    "</body></html>"
                ),
            )
        )
        respx.get(WAYBACK_AVAILABILITY_API).mock(
            return_value=httpx.Response(
                200,
                json={
                    "url": final_url,
                    "archived_snapshots": {
                        "closest": {
                            "status": "200",
                            "available": True,
                            "url": archive_url,
                            "timestamp": "20260501120000",
                        }
                    },
                },
            )
        )

        citation = _make_citation(
            title="Dette publique au sens de Maastricht",
            venue="INSEE",
            tier=EvidenceTier.TIER_2,
            url=source_url,
            excerpt=(
                "La dette publique de la France atteint 113,7 % du PIB "
                "selon les comptes nationaux."
            ),
        )

        async with CitationGate() as gate:
            result = await gate.verify_citation(citation, check_archive=True)

        assert result.verified is True
        assert result.verification_source == "http"
        assert result.http_status == 200
        assert result.resolved_url == final_url
        assert result.resolved_title == "Dette publique au sens de Maastricht — INSEE"
        assert result.archive_url == archive_url
        assert result.classified_tier == EvidenceTier.TIER_2
        assert result.passage_verified is True
        assert result.verified_citation is not None
        assert str(result.verified_citation.archive_url) == archive_url

    @respx.mock
    async def test_institutional_url_404_rejected_and_transient_503_retried(self) -> None:
        missing_url = "https://www.ccomptes.fr/fr/publications/rapport-inexistant-2027"
        respx.get(missing_url).mock(return_value=httpx.Response(404))

        flaky_url = "https://www.rte-france.com/bilan-electrique-2026"
        flaky_route = respx.get(flaky_url).mock(
            side_effect=[
                httpx.Response(503),
                httpx.Response(
                    200,
                    headers={"Content-Type": "text/html"},
                    text="<html><head><title>Bilan électrique 2026 — RTE</title></head></html>",
                ),
            ]
        )

        async with CitationGate(max_retries=2, retry_backoff_seconds=0.001) as gate:
            failed = await gate.verify_citation(
                _make_citation(venue="Cour des comptes", url=missing_url)
            )
            recovered = await gate.resolve_url(flaky_url)

        assert failed.verified is False
        assert failed.http_status == 404
        assert recovered.ok is True
        assert recovered.title == "Bilan électrique 2026 — RTE"
        assert flaky_route.call_count == 2

    @respx.mock
    async def test_wayback_unavailable_snapshot(self) -> None:
        url = "https://www.cor-retraites.fr/rapport-annuel-2026"
        respx.get(WAYBACK_AVAILABILITY_API).mock(
            return_value=httpx.Response(
                200,
                json={"url": url, "archived_snapshots": {}},
            )
        )
        async with CitationGate() as gate:
            snap = await gate.check_wayback_snapshot(url)

        assert snap.available is False
        assert snap.archive_url is None
        assert snap.error is None

    @respx.mock
    async def test_pdf_url_network_error_and_ipcc_doi_resolution(self) -> None:
        pdf_url = "https://www.ccomptes.fr/sites/default/files/rapport-2026.pdf"
        respx.get(pdf_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=b"%PDF-1.7 binary payload",
            )
        )
        respx.get(WAYBACK_AVAILABILITY_API).mock(
            return_value=httpx.Response(200, json={"url": pdf_url, "archived_snapshots": {}})
        )

        timeout_url = "https://www.vie-publique.fr/rapports/timeout-test"
        respx.get(timeout_url).mock(side_effect=httpx.ConnectTimeout("timed out"))

        ipcc_doi = "10.1017/9781009325844"
        respx.get(f"{CROSSREF_WORKS_API}/{ipcc_doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "message": {
                        "DOI": ipcc_doi,
                        "type": "book",
                        "title": ["Climate Change 2022 – Impacts, Adaptation and Vulnerability"],
                        "publisher": "Cambridge University Press",
                        "issued": {"date-parts": [[2023]]},
                        "URL": f"https://doi.org/{ipcc_doi}",
                    },
                },
            )
        )

        async with CitationGate(max_retries=0) as gate:
            pdf_res = await gate.verify_citation(
                _make_citation(
                    venue="Cour des comptes",
                    url=pdf_url,
                    excerpt="Le déficit public reste élevé en 2026.",
                ),
                check_archive=True,
            )
            net_res = await gate.verify_citation(
                _make_citation(venue="Vie-publique", url=timeout_url)
            )
            ipcc_res = await gate.verify_citation(
                _make_citation(
                    title="IPCC AR6 WG2",
                    venue="Cambridge University Press",
                    tier=EvidenceTier.TIER_2,
                    doi=ipcc_doi,
                    url="https://www.ipcc.ch/report/ar6/wg2/",
                    excerpt="Climate change impacts adaptation and vulnerability in Europe.",
                )
            )

        assert pdf_res.verified is True
        assert pdf_res.passage_verified is None
        assert any("No remote text" in w for w in pdf_res.warnings)
        assert any("Wayback Machine" in w for w in pdf_res.warnings)

        assert net_res.verified is False
        assert net_res.http_status is None
        assert any("ConnectTimeout" in r for r in net_res.rejection_reasons)

        assert ipcc_res.verified is True
        assert ipcc_res.classified_tier == EvidenceTier.TIER_1
        assert ipcc_res.tier_reclassified is True
        assert ipcc_res.passage_verified is True


# ---------------------------------------------------------------------------
# 4. Passage / title overlap anti-hallucination verification
# ---------------------------------------------------------------------------


class TestPassageOverlapVerification:
    """Verify excerpt token overlap catches spoofed DOIs and mismatched quotes."""

    def test_compute_passage_overlap_french_accents_and_asymmetry(self) -> None:
        score, shared = compute_passage_overlap(
            "Les émissions de gaz à effet de serre en France diminuent grâce à la décarbonation.",
            ["Rapport annuel : réduction des émissions de gaz à effet de serre et décarbonation"],
        )
        assert shared >= 4
        assert score >= 0.5

        zero_score, zero_shared = compute_passage_overlap(
            "La réforme des retraites relève l'âge légal à 64 ans.",
            ["Array programming with NumPy in scientific Python computing"],
        )
        assert zero_score == 0.0
        assert zero_shared == 0

    @respx.mock
    async def test_spoofed_doi_with_unrelated_excerpt_rejected(self) -> None:
        # Real DOI resolves (HTTP 200), but refers to NumPy while excerpt claims pension impact.
        doi = "10.1038/s41586-020-2649-2"
        respx.get(f"{CROSSREF_WORKS_API}/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "message": {
                        "DOI": doi,
                        "type": "journal-article",
                        "title": ["Array programming with NumPy"],
                        "container-title": ["Nature"],
                        "issued": {"date-parts": [[2020]]},
                        "URL": f"https://doi.org/{doi}",
                    },
                },
            )
        )
        oa_route = respx.get(f"{OPENALEX_WORKS_API}/https://doi.org/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W3085296827",
                    "doi": f"https://doi.org/{doi}",
                    "title": "Array programming with NumPy",
                    "publication_year": 2020,
                    "type": "article",
                    "abstract_inverted_index": {
                        "Array": [0],
                        "programming": [1],
                        "provides": [2],
                        "powerful": [3],
                        "scientific": [4],
                        "computing": [5],
                        "primitives": [6],
                        "in": [7],
                        "Python.": [8],
                    },
                },
            )
        )

        spoofed = _make_citation(
            title="Pension deficit reduction study",
            venue="Nature",
            tier=EvidenceTier.TIER_2,
            doi=doi,
            url=f"https://doi.org/{doi}",
            excerpt="Raising the French retirement age to 64 saves 17 billion euros annually.",
        )

        async with CitationGate() as gate:
            result = await gate.verify_citation(spoofed)

        assert oa_route.called
        assert result.verified is False
        assert result.passage_verified is False
        assert result.passage_overlap_score == 0.0
        assert any("overlap" in reason.lower() for reason in result.rejection_reasons)

    @respx.mock
    async def test_crossref_without_abstract_falls_back_to_openalex_for_overlap(self) -> None:
        doi = "10.1086/710558"
        respx.get(f"{CROSSREF_WORKS_API}/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "status": "ok",
                    "message": {
                        "DOI": doi,
                        "type": "journal-article",
                        "title": [
                            "What Goes Up May Not Come Down: Asymmetric Incidence of "
                            "Value-Added Taxes"
                        ],
                        "container-title": ["Journal of Political Economy"],
                        "issued": {"date-parts": [[2020]]},
                        "URL": f"https://doi.org/{doi}",
                    },
                },
            )
        )
        oa_route = respx.get(f"{OPENALEX_WORKS_API}/https://doi.org/{doi}").mock(
            return_value=httpx.Response(
                200,
                json={
                    "id": "https://openalex.org/W3012345678",
                    "doi": f"https://doi.org/{doi}",
                    "title": (
                        "What Goes Up May Not Come Down: Asymmetric Incidence of "
                        "Value-Added Taxes"
                    ),
                    "publication_year": 2020,
                    "type": "article",
                    "abstract_inverted_index": {
                        "Prices": [0],
                        "respond": [1],
                        "twice": [2],
                        "as": [3],
                        "much": [4],
                        "to": [5],
                        "VAT": [6],
                        "increases": [7],
                        "than": [8],
                        "decreases": [9],
                        "across": [10],
                        "European": [11],
                        "firms.": [12],
                    },
                },
            )
        )

        cit = _make_citation(
            citation_id="cit-oa-fallback",
            title="What Goes Up May Not Come Down: Asymmetric Incidence of Value-Added Taxes",
            venue="Journal of Political Economy",
            tier=EvidenceTier.TIER_2,
            doi=doi,
            url=f"https://doi.org/{doi}",
            excerpt="Prices respond twice as much to VAT increases as to VAT decreases.",
        )

        async with CitationGate() as gate:
            result = await gate.verify_citation(cit)

        assert oa_route.called
        assert result.verified is True
        assert result.verification_source == "crossref+openalex"
        assert result.classified_tier == EvidenceTier.TIER_2
        assert result.passage_verified is True
        assert result.passage_overlap_score is not None and result.passage_overlap_score >= 0.7


# ---------------------------------------------------------------------------
# 5. Tier 4 disclosure enforcement & claim-level consensus gating
# ---------------------------------------------------------------------------


class TestTier4DisclosureAndConsensusGating:
    """Verify Tier 4 disclosure enforcement, D09 non-override, and INSUFFICIENT_DATA downgrade."""

    @respx.mock
    async def test_tier_4_mislabeled_think_tank_auto_reclassified_and_labeled(self) -> None:
        url = "https://www.institutmontaigne.org/analyses/chiffrage-2027"
        respx.get(url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text=(
                    "<html><head><title>Chiffrage budgétaire 2027 — "
                    "Institut Montaigne</title></head></html>"
                ),
            )
        )
        # Constructed as Tier 2 with no disclosure to test deterministic reclassification.
        mislabeled = _make_citation(
            citation_id="cit-im",
            title="Chiffrage budgétaire 2027",
            venue="Institut Montaigne",
            tier=EvidenceTier.TIER_2,
            url=url,
            orientation_disclosure=None,
        )

        async with CitationGate(auto_attach_tier4_disclosure=True) as gate_auto:
            res_auto = await gate_auto.verify_citation(mislabeled)

        assert res_auto.verified is True
        assert res_auto.classified_tier == EvidenceTier.TIER_4
        assert res_auto.tier_reclassified is True
        assert res_auto.orientation_disclosure_attached is True
        assert res_auto.verified_citation is not None
        assert res_auto.verified_citation.tier == EvidenceTier.TIER_4
        assert res_auto.verified_citation.orientation_disclosure == (
            TIER_4_ORIENTATION_DISCLOSURES["institutmontaigne.org"]
        )

        # When auto-attach is disabled, missing Tier 4 disclosure is strictly rejected.
        async with CitationGate(auto_attach_tier4_disclosure=False) as gate_strict:
            res_strict = await gate_strict.verify_citation(mislabeled)

        assert res_strict.verified is False
        assert any("orientation_disclosure" in r for r in res_strict.rejection_reasons)

    @respx.mock
    async def test_unregistered_tier_4_without_disclosure_always_rejected(self) -> None:
        blog_url = "https://partisan-commentary.example/fiscal-opinion"
        respx.get(blog_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Opinion fiscale</title></head></html>",
            )
        )
        unregistered = _make_citation(
            citation_id="cit-blog",
            title="Opinion fiscale",
            venue="Partisan Commentary Blog",
            tier=EvidenceTier.TIER_3,
            url=blog_url,
            orientation_disclosure=None,
        )

        async with CitationGate(auto_attach_tier4_disclosure=True) as gate:
            result = await gate.verify_citation(unregistered)

        assert result.verified is False
        assert result.classified_tier == EvidenceTier.TIER_4
        assert any("orientation_disclosure" in r for r in result.rejection_reasons)

    @respx.mock
    async def test_gate_hard_downgrade_when_all_citations_fail(self) -> None:
        bad_doi = "10.9999/fake.doi"
        respx.get(f"{CROSSREF_WORKS_API}/{bad_doi}").mock(return_value=httpx.Response(404))
        respx.get(f"{OPENALEX_WORKS_API}/https://doi.org/{bad_doi}").mock(
            return_value=httpx.Response(404)
        )
        bad_url = "https://www.insee.fr/fr/statistiques/nonexistent-404"
        respx.get(bad_url).mock(return_value=httpx.Response(404))

        citations = [
            _make_citation(citation_id="c1", doi=bad_doi, url=f"https://doi.org/{bad_doi}"),
            _make_citation(citation_id="c2", venue="INSEE", url=bad_url),
        ]

        async with CitationGate() as gate:
            verified, results, consensus = await gate.gate_claim_citations(
                citations, ConsensusStrength.HIGH
            )

        assert verified == []
        assert len(results) == 2
        assert all(not r.verified for r in results)
        assert consensus == ConsensusStrength.INSUFFICIENT_DATA

        async with CitationGate() as gate:
            empty_ver, empty_res, empty_cons = await gate.gate_claim_citations(
                [], ConsensusStrength.MODERATE
            )
        assert empty_ver == []
        assert empty_res == []
        assert empty_cons == ConsensusStrength.INSUFFICIENT_DATA

    @respx.mock
    async def test_gate_hard_downgrade_when_only_tier_4_remains(self) -> None:
        failed_insee = "https://www.insee.fr/fr/statistiques/404-missing"
        ok_think_tank = "https://tnova.fr/economie-social/note-retraites/"
        respx.get(failed_insee).mock(return_value=httpx.Response(404))
        respx.get(ok_think_tank).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Note retraites — Terra Nova</title></head></html>",
            )
        )

        citations = [
            _make_citation(citation_id="c-insee", venue="INSEE", url=failed_insee),
            _make_citation(
                citation_id="c-tn",
                title="Note retraites",
                venue="Terra Nova",
                tier=EvidenceTier.TIER_4,
                url=ok_think_tank,
                orientation_disclosure=TIER_4_ORIENTATION_DISCLOSURES["tnova.fr"],
            ),
        ]

        async with CitationGate() as gate:
            for proposed in (ConsensusStrength.HIGH, ConsensusStrength.MODERATE):
                verified, results, consensus = await gate.gate_claim_citations(citations, proposed)
                assert [c.id for c in verified] == ["c-tn"]
                assert len(results) == 2
                assert consensus == ConsensusStrength.INSUFFICIENT_DATA

    @respx.mock
    async def test_gate_downgrades_high_to_moderate_when_only_tier_3_remains(self) -> None:
        nber_url = "https://www.nber.org/papers/w32500"
        respx.get(nber_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>NBER Working Paper 32500</title></head></html>",
            )
        )

        citations = [
            _make_citation(
                citation_id="c-nber",
                title="NBER Working Paper 32500",
                venue="NBER",
                tier=EvidenceTier.TIER_3,
                url=nber_url,
            )
        ]

        async with CitationGate() as gate:
            verified, _, consensus = await gate.gate_claim_citations(
                citations, ConsensusStrength.HIGH
            )

        assert len(verified) == 1
        assert consensus == ConsensusStrength.MODERATE

    @respx.mock
    async def test_gate_enforces_tier_4_cannot_override_tiers_1_2(self) -> None:
        insee_url = "https://www.insee.fr/fr/statistiques/8000001"
        ifrap_url = "https://www.ifrap.org/budget-et-fiscalite/analyse-2026"
        respx.get(insee_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Comptes publics 2026 — INSEE</title></head></html>",
            )
        )
        respx.get(ifrap_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Analyse budgétaire — iFRAP</title></head></html>",
            )
        )

        tier2_cit = _make_citation(
            citation_id="c-insee",
            title="Comptes publics 2026",
            venue="INSEE",
            tier=EvidenceTier.TIER_2,
            url=insee_url,
            stance="contradicting",
        )
        tier4_cit = _make_citation(
            citation_id="c-ifrap",
            title="Analyse budgétaire",
            venue="Fondation iFRAP",
            tier=EvidenceTier.TIER_4,
            url=ifrap_url,
            stance="supporting",
            orientation_disclosure=TIER_4_ORIENTATION_DISCLOSURES["ifrap.org"],
        )

        async with CitationGate() as gate:
            # Tier 4 cannot manufacture CONTESTED over unanimous Tier 1-2.
            verified_c, results_c, consensus_c = await gate.gate_claim_citations(
                [tier2_cit, tier4_cit], ConsensusStrength.CONTESTED
            )
            # Tier 4 cannot override HIGH consensus backed by Tier 1-2.
            verified_h, results_h, consensus_h = await gate.gate_claim_citations(
                [tier2_cit, tier4_cit], ConsensusStrength.HIGH
            )

        assert len(verified_c) == 2
        assert consensus_c == ConsensusStrength.MODERATE
        assert any("cannot alone override" in w for w in results_c[1].warnings)

        assert len(verified_h) == 2
        assert consensus_h == ConsensusStrength.HIGH
        assert any("cannot alone override" in w for w in results_h[1].warnings)

        # Verify gated output validates cleanly inside strict `schemas.Claim`.
        claim = Claim(
            id="claim-budget-001",
            blind_id=uuid4(),
            candidate_id="test-candidate",
            domain=PolicyDomain.BUDGET_DEBT,
            source_type=ClaimSourceType.OFFICIAL_PROGRAM,
            claim_type=ClaimType.EMPIRICAL_FACT,
            verbatim_quote_fr="Citation de test.",
            verbatim_quote_en="Test quote.",
            source_url="https://example.org/program",  # type: ignore[arg-type]
            statement_date=date(2026, 12, 1),
            neutral_proposition=BilingualText(
                fr="Proposition neutre de test.",
                en="Neutral test proposition.",
            ),
            evaluation=ClaimEvaluation(
                empirical_support_score=25.0,
                consensus_strength=consensus_h,
                synthesis=BilingualText(fr="Synthèse.", en="Synthesis."),
                steelman=BilingualText(fr="Meilleure lecture.", en="Steelman."),
                counter_evidence=BilingualText(fr="Contre-preuve.", en="Counter-evidence."),
                evaluated_at=NOW,
            ),
            citations=verified_h,
        )
        assert claim.evaluation is not None
        assert claim.evaluation.consensus_strength == ConsensusStrength.HIGH

    @respx.mock
    async def test_genuine_tier_1_to_3_disagreement_preserves_contested(self) -> None:
        ipp_url = "https://www.ipp.eu/publication/etude-a/"
        ofce_url = "https://www.ofce.sciences-po.fr/pdf/pbrief/2026/etude-b.pdf"
        respx.get(ipp_url).mock(
            return_value=httpx.Response(
                200, headers={"Content-Type": "text/html"}, text="<html></html>"
            )
        )
        respx.get(ofce_url).mock(
            return_value=httpx.Response(
                200, headers={"Content-Type": "application/pdf"}, content=b"%PDF"
            )
        )

        citations = [
            _make_citation(
                citation_id="c-ipp",
                venue="IPP",
                tier=EvidenceTier.TIER_2,
                url=ipp_url,
                stance="supporting",
            ),
            _make_citation(
                citation_id="c-ofce",
                venue="OFCE",
                tier=EvidenceTier.TIER_3,
                url=ofce_url,
                stance="contradicting",
            ),
        ]

        async with CitationGate() as gate:
            verified, _, consensus = await gate.gate_claim_citations(
                citations, ConsensusStrength.CONTESTED
            )

        assert len(verified) == 2
        assert consensus == ConsensusStrength.CONTESTED


# ---------------------------------------------------------------------------
# 6. Synchronous convenience wrappers
# ---------------------------------------------------------------------------


class TestSyncWrappers:
    """Verify sync convenience wrappers run cleanly with respx mocks."""

    @respx.mock
    def test_sync_verify_gate_hal_and_wayback(self) -> None:
        insee_url = "https://www.insee.fr/fr/statistiques/8123456"
        respx.get(insee_url).mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "text/html"},
                text="<html><head><title>Chômage en France — INSEE</title></head></html>",
            )
        )
        respx.get(HAL_SEARCH_API).mock(
            return_value=httpx.Response(
                200,
                json={
                    "response": {
                        "docs": [
                            {
                                "halId_s": "hal-04999999",
                                "title_s": ["Marché du travail en France"],
                                "authFullName_s": ["Lucie Bernard"],
                                "producedDateY_i": 2026,
                                "docType_s": "UNDEFINED",
                            }
                        ]
                    }
                },
            )
        )
        respx.get(WAYBACK_AVAILABILITY_API).mock(
            return_value=httpx.Response(
                200,
                json={
                    "url": insee_url,
                    "archived_snapshots": {
                        "closest": {
                            "status": "200",
                            "available": True,
                            "url": f"https://web.archive.org/web/20261201/{insee_url}",
                            "timestamp": "20261201000000",
                        }
                    },
                },
            )
        )

        gate = CitationGate()
        cit = _make_citation(
            title="Chômage en France",
            venue="INSEE",
            tier=EvidenceTier.TIER_2,
            url=insee_url,
        )

        ver = gate.verify_citation_sync(cit, check_archive=True)
        assert ver.verified is True
        assert ver.archive_url == f"https://web.archive.org/web/20261201/{insee_url}"

        verified_list, _, consensus = gate.gate_claim_citations_sync(
            [cit], ConsensusStrength.HIGH
        )
        assert len(verified_list) == 1
        assert consensus == ConsensusStrength.HIGH

        hal_records = gate.search_hal_sync("marché du travail")
        assert len(hal_records) == 1
        assert hal_records[0].title == "Marché du travail en France"

        snap = gate.check_wayback_snapshot_sync(insee_url)
        assert snap.available is True


# ---------------------------------------------------------------------------
# 7. EU Publications Office CELLAR API fallback for EUR-Lex CELEX URLs
# ---------------------------------------------------------------------------


class TestEurlexCellarFallback:
    """Offline tests for EUR-Lex CELEX extraction and CELLAR REST/RDF fallback."""

    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263",
                "32024R1263",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX%3A12012E123",
                "12012E123",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:12012E/TXT",
                "12012E/TXT",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A12012E%2FTXT",
                "12012E/TXT",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:12016E/PRO/22",
                "12016E/PRO/22",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=CELEX:32024R1747&qid=17123456&from=FR#art_1",
                "32024R1747",
            ),
            (
                "https://www.eur-lex.europa.eu/legal-content/FR/ALL/?uri=celex:32006l0112",
                "32006L0112",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:61964CJ0006",
                "61964CJ0006",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:52024AS106107",
                "52024AS106107",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:02006L0112-20250101",
                "02006L0112-20250101",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:32013R0575R(01)",
                "32013R0575R(01)",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/CELEX:32024R1263",
                "32024R1263",
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/CELEX%3A12012E123#art_1",
                "12012E123",
            ),
            (
                "https://eur-lex.europa.eu/resource/celex/32024R1263",
                "32024R1263",
            ),
            # Rejected: non-EUR-Lex hosts, non-CELEX URIs, and malformed CELEX IDs
            ("https://www.insee.fr/fr/statistiques/7728903?uri=CELEX:32024R1263", None),
            ("https://evil-eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263", None),
            ("https://eur-lex.europa.eu.evil.org/?uri=CELEX:32024R1263", None),
            ("https://publications.europa.eu/resource/celex/32024R1263", None),
            (
                "https://web.archive.org/web/20260501/https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263",
                None,
            ),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=LEGISSUM%3Aprimacy_of_eu_law",
                None,
            ),
            ("https://eur-lex.europa.eu/eli/reg/2024/1747/oj", None),
            ("https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:", None),
            ("https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:not-a-celex", None),
            ("https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R", None),
            (
                "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263/../secret",
                None,
            ),
            ("https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:99999999", None),
            ("https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263/", None),
            ("ftp://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263", None),
            ("", None),
            (None, None),
        ],
    )
    def test_extract_eurlex_celex_id(self, url: str | None, expected: str | None) -> None:
        assert extract_eurlex_celex_id(url) == expected

    def test_build_cellar_celex_url(self) -> None:
        assert (
            build_cellar_celex_url("32024R1263")
            == f"{CELLAR_CELEX_API}/32024R1263"
        )
        assert (
            build_cellar_celex_url("12012E/TXT")
            == f"{CELLAR_CELEX_API}/12012E%2FTXT"
        )
        with pytest.raises(ValueError, match="Invalid EU CELEX"):
            build_cellar_celex_url("not-a-celex")

    async def test_direct_eurlex_200_does_not_call_cellar(self) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263"
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            assert request.url.host == "eur-lex.europa.eu"
            return httpx.Response(
                200,
                headers={"Content-Type": "text/html; charset=utf-8"},
                text=(
                    "<html><head><title>Règlement (UE) 2024/1263 — gouvernance économique</title>"
                    "</head><body><p>Coordination efficace des politiques économiques et "
                    "surveillance budgétaire multilatérale.</p></body></html>"
                ),
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, retry_backoff_seconds=0.0)
            cit = _make_citation(
                citation_id="cit-eu-direct-200",
                title="Règlement (UE) 2024/1263 sur la gouvernance économique",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
            )
            res = await gate.verify_citation(cit)

        assert seen_urls == [eurlex_url]
        assert res.verified is True
        assert res.verification_source == "http"
        assert res.cellar_fallback_used is False
        assert res.cellar_celex_id is None
        assert res.notes == []
        assert res.resolved_url == eurlex_url

    async def test_eurlex_202_waf_falls_back_to_cellar_200_with_redirect(self) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263"
        cellar_url = f"{CELLAR_CELEX_API}/32024R1263"
        cellar_final = (
            "https://publications.europa.eu/resource/cellar/"
            "11111111-2222-3333-4444-555555555555.0009.03/DOC_1"
        )
        seen_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_requests.append(request)
            req_url = str(request.url)
            if req_url == eurlex_url:
                return httpx.Response(
                    202,
                    headers={
                        "Content-Type": "text/html",
                        "x-amzn-waf-action": "challenge",
                    },
                    text=(
                        "<html><script src='challenge.js'>"
                        "window.awsWafCookieDomainList=[]</script></html>"
                    ),
                )
            if req_url == cellar_url:
                assert request.headers["Accept"] == CELLAR_ACCEPT_HEADER
                assert "fr" in request.headers["Accept-Language"].lower()
                assert "french-elections/" in request.headers["User-Agent"]
                return httpx.Response(303, headers={"Location": cellar_final})
            if req_url == cellar_final:
                return httpx.Response(
                    200,
                    headers={"Content-Type": "application/xhtml+xml; charset=utf-8"},
                    text=(
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<html xmlns="http://www.w3.org/1999/xhtml"><head>'
                        "<title>L_202401263FR.000101.fmx.xml</title></head><body>"
                        "<p>RÈGLEMENT (UE) 2024/1263 DU PARLEMENT EUROPÉEN ET DU CONSEIL "
                        "relatif à la coordination efficace des politiques économiques et à "
                        "la surveillance budgétaire multilatérale.</p></body></html>"
                    ),
                )
            raise AssertionError(f"Unexpected URL requested: {req_url}")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, retry_backoff_seconds=0.0)
            cit = _make_citation(
                citation_id="cit-eu-202",
                title="Règlement (UE) 2024/1263 relatif à la surveillance budgétaire multilatérale",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
                excerpt=(
                    "Coordination efficace des politiques économiques et surveillance budgétaire."
                ),
            )
            res = await gate.verify_citation(cit)

        assert [str(r.url) for r in seen_requests] == [eurlex_url, cellar_url, cellar_final]
        assert res.verified is True
        assert res.http_status == 200
        assert res.verification_source == "eurlex_cellar"
        assert res.classified_tier == EvidenceTier.TIER_2
        assert res.resolved_url == eurlex_url
        assert res.verified_citation is not None
        assert str(res.verified_citation.url) == eurlex_url
        assert res.verified_citation.verification_source == "eurlex_cellar"
        assert res.cellar_fallback_used is True
        assert res.cellar_celex_id == "32024R1263"
        assert res.cellar_url == cellar_url
        assert res.cellar_http_status == 200
        assert res.passage_verified is True
        assert res.warnings == []
        assert len(res.notes) == 1
        assert "CELLAR" in res.notes[0]
        assert "32024R1263" in res.notes[0]
        assert cellar_url in res.notes[0]
        assert "200" in res.notes[0]
        # Formex filename `<title>` was promoted to readable opening legal notice text.
        assert res.resolved_title is not None
        assert "2024/1263" in res.resolved_title

    @pytest.mark.parametrize("direct_status", [403, 429])
    async def test_eurlex_403_and_429_fall_back_to_cellar_rdf_200(
        self,
        direct_status: int,
    ) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A12012E%2FTXT"
        cellar_url = f"{CELLAR_CELEX_API}/12012E%2FTXT"
        called_cellar = False

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal called_cellar
            if request.url.host == "eur-lex.europa.eu":
                return httpx.Response(direct_status, text="Access denied / rate limited")
            if str(request.url) == cellar_url:
                called_cellar = True
                assert request.headers["Accept-Language"].startswith("en")
                return httpx.Response(
                    200,
                    headers={"Content-Type": "application/rdf+xml; charset=utf-8"},
                    text=(
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" '
                        'xmlns:cdm="http://publications.europa.eu/ontology/cdm#">'
                        "<rdf:Description>"
                        '<cdm:expression_title xml:lang="en">'
                        "Consolidated version of the Treaty on the Functioning "
                        "of the European Union"
                        "</cdm:expression_title>"
                        "</rdf:Description></rdf:RDF>"
                    ),
                )
            raise AssertionError(f"Unexpected URL: {request.url}")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, max_retries=0, retry_backoff_seconds=0.0)
            cit = _make_citation(
                citation_id=f"cit-eu-{direct_status}",
                title="Treaty on the Functioning of the European Union (TFEU)",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
            )
            res = await gate.verify_citation(cit)

        assert called_cellar is True
        assert res.verified is True
        assert res.verification_source == "eurlex_cellar"
        assert res.cellar_fallback_used is True
        assert res.cellar_celex_id == "12012E/TXT"
        assert res.cellar_url == cellar_url
        assert res.cellar_http_status == 200
        assert res.resolved_url == eurlex_url
        assert res.resolved_title == (
            "Consolidated version of the Treaty on the Functioning of the European Union"
        )

    async def test_eurlex_200_waf_challenge_page_triggers_cellar_fallback(self) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:12016E123"
        cellar_url = f"{CELLAR_CELEX_API}/12016E123"

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "eur-lex.europa.eu":
                return httpx.Response(
                    200,
                    headers={"Content-Type": "text/html"},
                    text=(
                        "<html><head><title>Verification</title></head>"
                        "<body><script>AwsWafIntegration.getToken()</script></body></html>"
                    ),
                )
            if str(request.url) == cellar_url:
                return httpx.Response(
                    200,
                    headers={"Content-Type": "application/xhtml+xml; charset=utf-8"},
                    text=(
                        "<html><head><title>Article 123 TFUE</title></head>"
                        "<body><p>Il est interdit à la Banque centrale européenne d'accorder "
                        "des découverts ou tout autre type de crédit aux gouvernements.</p>"
                        "</body></html>"
                    ),
                )
            raise AssertionError(f"Unexpected URL: {request.url}")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, retry_backoff_seconds=0.0)
            res = await gate.resolve_url(eurlex_url)

        assert res.ok is True
        assert res.cellar_fallback_used is True
        assert res.cellar_celex_id == "12016E123"
        assert res.verification_source == "eurlex_cellar"
        assert res.final_url == eurlex_url

    @pytest.mark.parametrize(
        "cellar_behavior",
        ["404", "500", "timeout", "empty", "soft_404"],
    )
    async def test_eurlex_202_with_failing_cellar_stays_failed(
        self,
        cellar_behavior: str,
    ) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32099R9999"
        cellar_url = f"{CELLAR_CELEX_API}/32099R9999"

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "eur-lex.europa.eu":
                return httpx.Response(202, text="")
            if str(request.url) == cellar_url:
                if cellar_behavior == "404":
                    return httpx.Response(404, text="Resource not found")
                if cellar_behavior == "500":
                    return httpx.Response(500, text="Internal Server Error")
                if cellar_behavior == "timeout":
                    raise httpx.ConnectTimeout("CELLAR timed out")
                if cellar_behavior == "empty":
                    return httpx.Response(
                        200,
                        headers={"Content-Type": "application/xhtml+xml"},
                        text="   ",
                    )
                if cellar_behavior == "soft_404":
                    return httpx.Response(
                        200,
                        headers={"Content-Type": "text/html"},
                        text=(
                            "<html><head><title>404 Not Found</title></head>"
                            "<body>Resource not found</body></html>"
                        ),
                    )
            raise AssertionError(f"Unexpected URL: {request.url}")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, max_retries=0, retry_backoff_seconds=0.0)
            cit = _make_citation(
                citation_id=f"cit-fail-{cellar_behavior}",
                title="Fabricated Regulation 2099/9999",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
            )
            res = await gate.verify_citation(cit)

        assert res.verified is False
        assert res.verified_citation is None
        assert res.cellar_fallback_used is True
        assert res.cellar_celex_id == "32099R9999"
        assert res.cellar_url == cellar_url
        assert any("CELLAR" in reason for reason in res.rejection_reasons)

    async def test_disable_cellar_fallback_on_eurlex_202_fails_without_calling_cellar(
        self,
    ) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263"
        seen_hosts: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_hosts.append(request.url.host)
            if request.url.host == "publications.europa.eu":
                raise AssertionError("CELLAR must NOT be called when enable_cellar_fallback=False")
            return httpx.Response(202, headers={"x-amzn-waf-action": "challenge"}, text="")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            # Gate-level disable
            gate_off = CitationGate(
                client=client,
                enable_cellar_fallback=False,
                retry_backoff_seconds=0.0,
            )
            cit = _make_citation(
                citation_id="cit-eu-disabled",
                title="Règlement (UE) 2024/1263",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
            )
            res_gate_off = await gate_off.verify_citation(cit)

            # Per-call disable override on a gate with default enable_cellar_fallback=True
            gate_on = CitationGate(client=client, retry_backoff_seconds=0.0)
            res_call_off = await gate_on.verify_citation(cit, enable_cellar_fallback=False)

        assert seen_hosts == ["eur-lex.europa.eu", "eur-lex.europa.eu"]
        assert res_gate_off.verified is False
        assert res_gate_off.cellar_fallback_used is False
        assert res_gate_off.http_status == 202
        assert res_call_off.verified is False
        assert res_call_off.cellar_fallback_used is False
        assert res_call_off.http_status == 202

    @pytest.mark.parametrize("status_code", [202, 403])
    async def test_non_eurlex_202_and_403_fail_and_never_call_cellar(
        self,
        status_code: int,
    ) -> None:
        insee_url = "https://www.insee.fr/fr/statistiques/8000001?uri=CELEX:32024R1263"
        seen_hosts: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_hosts.append(request.url.host)
            if request.url.host == "publications.europa.eu":
                raise AssertionError("CELLAR must NEVER be called for non-EUR-Lex hosts")
            return httpx.Response(status_code, text="Blocked")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, max_retries=0, retry_backoff_seconds=0.0)
            cit = _make_citation(
                citation_id=f"cit-non-eu-{status_code}",
                title="Statistiques INSEE",
                venue="INSEE",
                tier=EvidenceTier.TIER_2,
                url=insee_url,
            )
            res = await gate.verify_citation(cit)

        assert seen_hosts == ["www.insee.fr"]
        assert res.verified is False
        assert res.cellar_fallback_used is False
        assert res.http_status == status_code

    async def test_cellar_fallback_still_rejects_spoofed_unrelated_excerpt(self) -> None:
        eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:12016E123"
        cellar_url = f"{CELLAR_CELEX_API}/12016E123"

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.host == "eur-lex.europa.eu":
                return httpx.Response(202, text="")
            if str(request.url) == cellar_url:
                return httpx.Response(
                    200,
                    headers={"Content-Type": "application/xhtml+xml; charset=utf-8"},
                    text=(
                        "<html><head><title>Article 123 TFUE</title></head>"
                        "<body><p>Interdiction du financement monétaire des déficits publics "
                        "par la Banque centrale européenne.</p></body></html>"
                    ),
                )
            raise AssertionError(f"Unexpected URL: {request.url}")

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gate = CitationGate(client=client, retry_backoff_seconds=0.0)
            spoofed = _make_citation(
                citation_id="cit-eu-spoofed",
                title="Article 123 TFUE",
                venue="EUR-Lex",
                tier=EvidenceTier.TIER_2,
                url=eurlex_url,
                excerpt="Unrelated fabricated quote about agricultural milk quotas in Brittany.",
            )
            res = await gate.verify_citation(spoofed)

        assert res.verified is False
        assert res.passage_verified is False
        assert res.cellar_fallback_used is True
        assert any("overlap" in reason.lower() for reason in res.rejection_reasons)


def test_government_communication_host_keeps_tier_4_fallback() -> None:
    from french_elections.citations import EvidenceTier, classify_evidence_tier

    assert classify_evidence_tier(url="https://www.info.gouv.fr/actualite/x") == EvidenceTier.TIER_4
    assert classify_evidence_tier(url="https://www.elysee.fr/x") == EvidenceTier.TIER_4
    assert (
        classify_evidence_tier(url="https://presse.economie.gouv.fr/x") == EvidenceTier.TIER_2
    )
