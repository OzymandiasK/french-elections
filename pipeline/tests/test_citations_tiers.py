"""Tests of the P1-3 evidence tier rules (fix the tier rules) and P3-13 (question tiers).

Each test names the decision of the veracity review of 2026-12-20 that it checks.
All tests are offline.
"""

from __future__ import annotations

import pytest

from french_elections.citations import (
    EXECUTIVE_COMMUNICATION_DISCLOSURE,
    PRESS_ARTICLE_DISCLOSURE,
    TIER_4_ORIENTATION_DISCLOSURES,
    _parse_crossref_work,
    classify_evidence_tier,
    explain_evidence_tier,
    get_default_tier_4_disclosure,
)
from french_elections.schemas import EvidenceTier
from french_elections.typography import is_valid_french_typography

T1, T2, T3, T4 = (
    EvidenceTier.TIER_1,
    EvidenceTier.TIER_2,
    EvidenceTier.TIER_3,
    EvidenceTier.TIER_4,
)
FISCAL = "fiscal_legal_feasibility"


# ---------------------------------------------------------------------------
# Decision 1: no generic Tier 2 fallback for gouv.fr and europa.eu hosts.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://www.hcfea.gouv.fr/avis-sur-la-loi-immigration",
        "https://ofb.gouv.fr/strategie-ecophyto-2030",
        "https://www.devenirenseignant.gouv.fr/les-donnees-statistiques-des-concours",
        "https://www.sgdsn.gouv.fr/publications/revue-nationale-strategique-2025",
        "https://unknown-agency.europa.eu/report",
    ],
)
def test_unlisted_official_host_is_tier_3(url: str) -> None:
    decision = explain_evidence_tier(url=url)
    assert decision.tier == T3
    assert decision.rule in {"official_host_unlisted", "official_not_independent"}


def test_unlisted_official_host_is_not_promoted_by_venue() -> None:
    decision = explain_evidence_tier(
        url="https://www.hcfea.gouv.fr/rapport", venue_or_institution="Cour des comptes"
    )
    assert decision == explain_evidence_tier(url="https://www.hcfea.gouv.fr/rapport")


# ---------------------------------------------------------------------------
# Decision 2: independent statistics, audit, judicial and scientific bodies stay Tier 2.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "venue"),
    [
        ("https://www.insee.fr/fr/statistiques/7728903", "INSEE"),
        ("https://drees.solidarites-sante.gouv.fr/sites/default/files/er_1180.pdf", "DREES"),
        (
            "https://drees.solidarites-sante.gouv.fr/publications-communique-de-presse/"
            "etudes-et-resultats/251113_ER",
            "DREES",
        ),
        ("https://dares.travail-emploi.gouv.fr/donnees/chomage", "DARES"),
        ("https://www.statistiques.developpement-durable.gouv.fr/bilan-2024", "SDES"),
        ("https://archives-statistiques-depp.education.gouv.fr/doc.ashx", "DEPP"),
        ("https://ec.europa.eu/eurostat/statistics-explained/index.php", "Eurostat"),
        ("https://www.ccomptes.fr/fr/publications/rapport-public-2026", "Cour des comptes"),
        ("https://www.hcfp.fr/avis", "HCFP"),
        ("https://www.hautconseilclimat.fr/publications/rapport-2026/", "HCC"),
        ("https://assets.rte-france.com/prod/bilan.pdf", "RTE"),
        ("https://www.cae-eco.fr/les-notes-du-cae", "CAE"),
        ("https://www.ipp.eu/publication/reforme/", "IPP"),
        ("https://www.cor-retraites.fr/node/600", "COR"),
        ("https://www.cre.fr/fileadmin/Documents/CP_CRE.pdf", "CRE"),
        ("https://www.banque-france.fr/statistiques/credit", "Banque de France"),
        ("https://webstat.banque-france.fr/fr/", "Banque de France"),
        ("https://www.eca.europa.eu/fr/eu-budget-2028-2034", "Cour des comptes européenne"),
        ("https://www.conseil-etat.fr/avis-consultatifs/derniers-avis-rendus/x", "CE"),
        ("https://www.conseil-constitutionnel.fr/actualites/communique", "CC"),
        (
            "https://www.justice.gouv.fr/documentation/etudes-et-statistiques/chiffres-cles",
            "Ministère de la Justice",
        ),
        (
            "https://www.education.gouv.fr/sites/default/files/document/depp-ni-2026-40.pdf",
            "Ministère de l'Éducation nationale",
        ),
        (
            "https://www.enseignementsup-recherche.gouv.fr/sites/default/files/nf-sies-2025.pdf",
            "MESR",
        ),
        ("https://www.impots.gouv.fr/dgfip-statistiques-les-impots-de-production", "DGFiP"),
    ],
)
def test_independent_bodies_and_ssm_stay_tier_2(url: str, venue: str) -> None:
    assert classify_evidence_tier(url=url, venue_or_institution=venue) == T2


def test_ssm_venue_on_ministry_host_gives_tier_2_but_ministry_page_is_tier_3() -> None:
    ssm = explain_evidence_tier(
        url="https://www.education.gouv.fr/sites/default/files/document/panorama-521083.pdf",
        venue_or_institution="DEPP, ministère de l'Éducation nationale",
    )
    ministry = explain_evidence_tier(
        url="https://www.education.gouv.fr/sites/default/files/document/pisa-2025-presse.pdf",
        venue_or_institution="Ministère de l'Éducation nationale (document de presse)",
    )
    assert (ssm.tier, ssm.rule) == (T2, "ssm_venue_on_ministry_host")
    assert (ministry.tier, ministry.rule) == (T3, "official_not_independent")


def test_insee_working_paper_is_tier_3() -> None:
    decision = explain_evidence_tier(
        url="https://www.insee.fr/fr/statistiques/8000000",
        venue_or_institution="Insee, Documents de travail n° 2025-03",
    )
    assert (decision.tier, decision.rule) == (T3, "working_paper_venue")


# ---------------------------------------------------------------------------
# Decision 3: ministries, parliaments and secondary summaries are Tier 3.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "rule"),
    [
        ("https://www.senat.fr/rap/r24-807-1/r24-807-122.html", "parliament"),
        ("https://www.senat.fr/questions/base/2025/qSEQ250604955.html", "parliament"),
        ("https://www.senat.fr/leg/tas22-162.html", "parliament"),
        ("https://www.assemblee-nationale.fr/dyn/17/rapports/cion_fin/l17b0527.pdf", "parliament"),
        ("https://questions.assemblee-nationale.fr/q17/17-1234QE.htm", "parliament"),
        ("https://www2.assemblee-nationale.fr/static/17/PLF2025.pdf", "parliament"),
        ("https://oeil.europarl.europa.eu/oeil/en/document-summary?id=985", "parliament"),
        ("https://research.europarl.europa.eu/EPRS_BRI(2025)775908", "parliament"),
        ("https://www.bundestag.de/dokumente/textarchiv/2026/kw48", "parliament"),
        ("https://www.vie-publique.fr/en-bref/293835-rip", "secondary_summary"),
        ("https://www.vie-publique.fr/loi/284424-loi-lopmi", "secondary_summary"),
        ("https://www.vie-publique.fr/rapport/296839-cour-des-comptes-epr", "secondary_summary"),
        ("https://www.service-public.gouv.fr/particuliers/vosdroits/F2971", "secondary_summary"),
        (
            "https://www.ecologie.gouv.fr/politiques-publiques/zfe-que-prevoit-loi",
            "official_not_independent",
        ),
        ("https://sante.gouv.fr/IMG/pdf/rapport_securite.pdf", "official_not_independent"),
        ("https://igas.gouv.fr/sites/igas/files/2025-07/rapport.pdf", "official_not_independent"),
        ("https://bofip.impots.gouv.fr/bofip/14705-PGP.html", "official_not_independent"),
        ("https://www.data.gouv.fr/datasets/plf-2026", "official_not_independent"),
        (
            "https://www.immigration.interieur.gouv.fr/sites/dgef/files/rapport.pdf",
            "official_not_independent",
        ),
        ("https://climate.ec.europa.eu/eu-action/eu-ets_en", "official_not_independent"),
        ("https://data.consilium.europa.eu/doc/document/PE-6/en/pdf", "official_not_independent"),
        ("https://prd.frontex.europa.eu/wp-content/uploads/doc.pdf", "official_not_independent"),
        ("https://www.nato.int/en/official-texts/2025/declaration", "official_not_independent"),
        ("https://www.bmvg.de/de/aktuelles/deutschland-investiert", "official_not_independent"),
        ("https://www.cleiss.fr/docs/regimes/regime_france.html", "official_not_independent"),
    ],
)
def test_ministries_parliaments_and_summaries_are_tier_3(url: str, rule: str) -> None:
    decision = explain_evidence_tier(url=url, venue_or_institution="Sénat")
    assert (decision.tier, decision.rule) == (T3, rule)


def test_parliament_venue_cour_des_comptes_does_not_promote() -> None:
    decision = explain_evidence_tier(
        url="https://www.senat.fr/rap/r24-901/r24-90126.html",
        venue_or_institution="Sénat (d'après la Cour des comptes et le HCFP)",
    )
    assert decision.tier == T3


@pytest.mark.parametrize(
    ("venue", "expected", "rule"),
    [
        ("Cour des comptes", T2, "hosted_copy_independent_body"),
        ("Haut Conseil pour le climat", T2, "hosted_copy_independent_body"),
        ("Inspection générale de la justice (publié sur vie-publique.fr)", T3, None),
        ("Vie-publique / DGEF", T3, "hosted_copy_official_body"),
    ],
)
def test_vie_publique_hosted_copy_takes_the_tier_of_the_author(
    venue: str, expected: EvidenceTier, rule: str | None
) -> None:
    decision = explain_evidence_tier(
        url="https://www.vie-publique.fr/files/rapport/pdf/297428.pdf",
        venue_or_institution=venue,
    )
    assert decision.tier == expected
    if rule is not None:
        assert decision.rule == rule


# ---------------------------------------------------------------------------
# Decision 4: press hosts are Tier 4; the venue never promotes a press host.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "venue"),
    [
        (
            "https://www.publicsenat.fr/actualites/societe/retraites-un-deficit",
            "Public Sénat (rapport de la Cour des comptes, 20 février 2025)",
        ),
        (
            "https://www.publicsenat.fr/actualites/politique/budget-incertain",
            "Public Sénat (audition du président du Haut Conseil des finances publiques)",
        ),
        ("https://fr.euronews.com/2026/01/01/ocde-perspectives", "Euronews (OECD Outlook)"),
        ("https://www.euronews.com/business/2026/oecd", "Euronews, OCDE"),
        ("https://www.world-nuclear-news.org/articles/epr2", "World Nuclear News (RTE data)"),
        ("https://lcp.fr/actualites/loi-conseil-constitutionnel", "LCP - Assemblée nationale"),
        ("https://observalgerie.com/2026/02/27/immigration/", "Observalgérie (INSEE data)"),
        (
            "https://www.banquedesterritoires.fr/reindustrialisation-bpifrance",
            "Localtis, Banque des Territoires (INSEE)",
        ),
    ],
)
def test_press_host_is_tier_4_whatever_the_venue(url: str, venue: str) -> None:
    decision = explain_evidence_tier(url=url, venue_or_institution=venue)
    assert (decision.tier, decision.rule) == (T4, "press_host")
    assert get_default_tier_4_disclosure(url=url, venue_or_institution=venue) == (
        PRESS_ARTICLE_DISCLOSURE
    )


def test_venue_applies_only_without_a_host_rule() -> None:
    assert classify_evidence_tier(url=None, venue_or_institution="Cour des comptes") == T2
    assert (
        classify_evidence_tier(
            url="https://mjp.univ-perp.fr/constit/fr1958.htm",
            venue_or_institution="Conseil constitutionnel",
        )
        == T2
    )
    assert (
        classify_evidence_tier(
            url="https://unknown-blog.example/x", venue_or_institution="Opinion Blog"
        )
        == T4
    )


# ---------------------------------------------------------------------------
# Decision 5 and 11: working papers before the peer-review check; meta-analyses Tier 1.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "doi", "work_type"),
    [
        ("https://doi.org/10.5089/9781475576443.001", "10.5089/9781475576443.001", "report"),
        ("https://www.imf.org/en/Publications/WP/Issues/2012/wp12144", None, None),
        ("https://doi.org/10.17016/feds.2008.53", "10.17016/FEDS.2008.53", "report"),
        ("https://www.federalreserve.gov/econres/feds/2019086pap.pdf", None, None),
        ("https://www.nber.org/papers/w32000", "10.3386/w32000", "report"),
        ("https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1", "10.2139/ssrn.1", None),
        ("https://hal.science/hal-04123456", None, None),
    ],
)
def test_working_papers_are_tier_3_even_when_flagged_peer_reviewed(
    url: str, doi: str | None, work_type: str | None
) -> None:
    tier = classify_evidence_tier(
        url=url,
        doi=doi,
        venue_or_institution="IMF Working Papers",
        is_peer_reviewed=True,
        work_type=work_type,
    )
    assert tier == T3


@pytest.mark.parametrize(
    "work_type", ["book-chapter", "posted-content", "report", "book", "proceedings-article"]
)
def test_non_journal_crossref_types_are_tier_3(work_type: str) -> None:
    decision = explain_evidence_tier(
        url="https://doi.org/10.1007/978-3-030-92377-8_3",
        doi="10.1007/978-3-030-92377-8_3",
        venue_or_institution="IMISCOE Research Series",
        work_type=work_type,
    )
    assert (decision.tier, decision.rule) == (T3, "non_journal_work_type")


def test_journal_article_is_tier_2_and_meta_analysis_with_doi_is_tier_1() -> None:
    doi = "10.1093/oep/gpv027"
    article = explain_evidence_tier(
        url=f"https://doi.org/{doi}", doi=doi, is_peer_reviewed=True, work_type="journal-article"
    )
    meta = explain_evidence_tier(
        url=f"https://doi.org/{doi}",
        doi=doi,
        is_peer_reviewed=True,
        is_meta_analysis=True,
        work_type="journal-article",
    )
    assert (article.tier, article.rule) == (T2, "peer_reviewed_journal")
    assert (meta.tier, meta.rule) == (T1, "meta_analysis_doi")


def test_meta_analysis_without_doi_is_not_tier_1() -> None:
    assert (
        classify_evidence_tier(
            url="https://www.insee.fr/fr/statistiques/1",
            venue_or_institution="INSEE",
            is_meta_analysis=True,
        )
        == T2
    )
    assert classify_evidence_tier(venue_or_institution="Méta-analyse sur le SMIC") == T4


def test_crossref_parser_flags_only_journal_articles_as_peer_reviewed() -> None:
    def _record(work_type: str) -> bool:
        payload = {"message": {"DOI": "10.1007/x.1", "type": work_type, "title": ["T"]}}
        record = _parse_crossref_work(payload, 200)
        assert record is not None
        return record.is_peer_reviewed

    assert _record("journal-article") is True
    assert _record("book-chapter") is False
    assert _record("proceedings-article") is False
    assert _record("report") is False


# ---------------------------------------------------------------------------
# Decision 6 (P3-13): question-specific tiers for fiscal_legal_feasibility claims.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "venue", "rule"),
    [
        (
            "https://www.legifrance.gouv.fr/jorf/id/JORFTEXT000049040245",
            "JORF",
            "primary_legal_text",
        ),
        (
            "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32003L0086",
            "EUR-Lex",
            "primary_legal_text",
        ),
        (
            "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:12016E045",
            "EUR-Lex",
            "primary_legal_text",
        ),
        (
            "https://publications.europa.eu/resource/cellar/b81af559.0004.01/DOC_1",
            "Official Journal of the European Union",
            "primary_legal_text",
        ),
        (
            "https://www.elysee.fr/la-presidence/la-constitution-du-4-octobre-1958",
            "Présidence de la République",
            "primary_legal_text",
        ),
        (
            "https://juricaf.org/arret/FRANCE-CONSEILCONSTITUTIONNEL-19930813-93325",
            "Conseil constitutionnel (texte sur Juricaf)",
            "court_decision",
        ),
        (
            "https://juricaf.org/arret/FRANCE-CONSEILDETAT-20190201-427386",
            "Conseil d'État, via Juricaf",
            "court_decision",
        ),
        (
            "https://www.conseil-etat.fr/fr/arianeweb/CE/decision/2022-02-24/457798",
            "CE",
            "court_decision",
        ),
        (
            "https://www.conseil-constitutionnel.fr/decision/2024/20246QPC.htm",
            "Conseil constitutionnel",
            "court_decision",
        ),
        ("https://www.hcfp.fr/avis/avis-2026-1", "HCFP", "audited_accounts"),
        (
            "https://www.ccomptes.fr/fr/publications/le-budget-de-letat-en-2025-resultats-et-gestion",
            "Cour des comptes",
            "audited_accounts",
        ),
    ],
)
def test_legal_texts_are_tier_1_only_for_fiscal_legal_claims(
    url: str, venue: str, rule: str
) -> None:
    other = explain_evidence_tier(url=url, venue_or_institution=venue, claim_type="causal_policy")
    fiscal = explain_evidence_tier(url=url, venue_or_institution=venue, claim_type=FISCAL)
    assert (other.tier, other.rule) == (T2, rule)
    assert (fiscal.tier, fiscal.rule) == (T1, f"{rule}_fiscal")


@pytest.mark.parametrize(
    ("url", "venue", "expected", "rule"),
    [
        (
            "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:52024DC0950",
            "EUR-Lex",
            T3,
            "eu_preparatory_document",
        ),
        (
            "https://eur-lex.europa.eu/legal-content/FR/TXT/HTML/?uri=LEGISSUM%3Aprimacy_of_eu_law",
            "EUR-Lex",
            T3,
            "secondary_summary",
        ),
        (
            "https://publications.europa.eu/resource/cellar/c18baf55.0010.03/DOC_1",
            "European Commission",
            T3,
            "eu_preparatory_document",
        ),
        (
            "https://curia.europa.eu/jcms/upload/docs/application/pdf/2014-09/cp140120en.pdf",
            "Court of Justice of the European Union",
            T2,
            "court_or_judicial_body",
        ),
        (
            "https://www.ccomptes.fr/fr/publications/rapport-public-2026",
            "Cour des comptes",
            T2,
            None,
        ),
        ("https://juricaf.org/recherche/conseil", "Juricaf", T3, "legal_database_page"),
    ],
)
def test_non_decision_legal_pages_keep_their_tier_for_fiscal_claims(
    url: str, venue: str, expected: EvidenceTier, rule: str | None
) -> None:
    decision = explain_evidence_tier(url=url, venue_or_institution=venue, claim_type=FISCAL)
    assert decision.tier == expected
    if rule is not None:
        assert decision.rule == rule


def test_vie_publique_copy_of_hcfp_opinion_is_tier_1_for_fiscal_claims() -> None:
    url = "https://www.vie-publique.fr/files/rapport/pdf/300000.pdf"
    venue = "Haut Conseil des finances publiques"
    assert classify_evidence_tier(url=url, venue_or_institution=venue, claim_type=FISCAL) == T1
    assert classify_evidence_tier(url=url, venue_or_institution=venue) == T2


# ---------------------------------------------------------------------------
# Decision 12: executive political communication is Tier 4 with a disclosure.
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "https://presse.economie.gouv.fr/le-gouvernement-publie-la-ppe3/",
        "https://www.info.gouv.fr/actualite/budget-2027",
        "https://www.gouvernement.fr/actualite/x",
        "https://www.elysee.fr/emmanuel-macron/2026/05/01/discours",
        "https://www.economie.gouv.fr/actualites/plan-industrie",
        "https://www.entreprises.gouv.fr/files/files/presse/2026/barometre.pdf",
        "https://www.ecologie.gouv.fr/communiques-de-presse/zfe",
        "https://france.representation.ec.europa.eu/informations/combien-nous-coute-leurope",
    ],
)
def test_executive_communication_is_tier_4(url: str) -> None:
    decision = explain_evidence_tier(url=url, venue_or_institution="Gouvernement")
    assert (decision.tier, decision.rule) == (T4, "executive_communication")
    assert get_default_tier_4_disclosure(url=url) == EXECUTIVE_COMMUNICATION_DISCLOSURE


def test_independent_bodies_keep_tier_2_on_press_paths() -> None:
    assert (
        classify_evidence_tier(
            url="https://drees.solidarites-sante.gouv.fr/communique-de-presse-jeux-de-donnees/x"
        )
        == T2
    )
    assert (
        classify_evidence_tier(url="https://www.conseil-etat.fr/actualites/qualite-de-l-air") == T2
    )


def test_default_disclosures_are_bilingual_with_french_typography() -> None:
    for disclosure in (PRESS_ARTICLE_DISCLOSURE, EXECUTIVE_COMMUNICATION_DISCLOSURE):
        assert disclosure.fr.strip() and disclosure.en.strip()
        assert is_valid_french_typography(disclosure.fr)
    # The think-tank registry wins over the generic defaults.
    assert (
        get_default_tier_4_disclosure(url="https://www.institutmontaigne.org/analyses/x")
        == TIER_4_ORIENTATION_DISCLOSURES["institutmontaigne.org"]
    )
    assert get_default_tier_4_disclosure(url="https://unknown-blog.example/x") is None


# ---------------------------------------------------------------------------
# Rule names: each decision names the rule that gave the tier.
# ---------------------------------------------------------------------------


def test_every_decision_has_a_rule_name() -> None:
    urls = [
        "https://www.ipcc.ch/report/ar6/wg3/",
        "https://www.institutmontaigne.org/x",
        "https://www.publicsenat.fr/x",
        "https://www.nber.org/papers/w1",
        "https://www.insee.fr/x",
        "https://www.senat.fr/x",
        "https://www.oecd.org/x",
        "https://www.info.gouv.fr/x",
        "https://www.paris.fr/x",
        "https://x.gouv.fr/x",
        "https://unknown.example/x",
    ]
    rules = [explain_evidence_tier(url=u).rule for u in urls]
    assert all(rules)
    assert rules == [
        "tier1_assessment_host",
        "tier4_think_tank",
        "press_host",
        "working_paper_host",
        "independent_public_body",
        "parliament",
        "macro_model_institution",
        "executive_communication",
        "official_not_independent",
        "official_host_unlisted",
        "unclassified_fallback",
    ]


# --- Final review of v0.3.3 -------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "rule"),
    [
        ("https://www.cairn.info/revue-economique-2020-1-page-1.htm", "scholarly_platform"),
        ("https://www.persee.fr/doc/estat_0336-1454_1998_num_311_1_2604", "scholarly_platform"),
        ("https://www.unedic.org/publications/x", "official_not_independent"),
        ("https://www.urssaf.org/accueil/statistiques.html", "official_not_independent"),
        ("https://www.francetravail.org/statistiques-analyses/x", "official_not_independent"),
        ("https://ourworldindata.org/grapher/x", "secondary_summary"),
    ],
)
def test_common_hosts_are_not_left_to_the_fallback(url: str, rule: str) -> None:
    decision = explain_evidence_tier(url=url)
    assert decision.rule == rule
    assert decision.tier == EvidenceTier.TIER_3


def test_eli_address_of_an_eu_act_is_a_primary_legal_text() -> None:
    url = "https://data.europa.eu/eli/reg/2026/2280/oj"
    fiscal = explain_evidence_tier(url=url, claim_type="fiscal_legal_feasibility")
    assert (fiscal.tier, fiscal.rule) == (EvidenceTier.TIER_1, "primary_legal_text_fiscal")
    assert explain_evidence_tier(url=url).tier == EvidenceTier.TIER_2
    dataset = explain_evidence_tier(url="https://data.europa.eu/data/datasets/x")
    assert dataset.tier == EvidenceTier.TIER_3


def test_fallback_tier_4_source_needs_a_written_disclosure() -> None:
    url = "https://unknown-blog.example/post"
    assert explain_evidence_tier(url=url).rule == "unclassified_fallback"
    assert get_default_tier_4_disclosure(url=url) is None
