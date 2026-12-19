"""Anti-hallucination Citation Gate and 4-Tier Evidence Pyramid classifier.

Implements the deterministic source-grounding and evidence hierarchy rules specified in:
- `docs/methodology.md` (§2.2, §3 Four-Tier Evidence Pyramid & Citation Gate)
- `docs/decisions.md` (D09 Evidence Hierarchy, D14 Anti-Hallucination Citation Gate,
  D16 Longitudinal Claim Versioning / Wayback snapshots)

Every supporting or contradicting citation must pass programmatic resolution via
Crossref, OpenAlex, HAL, or live HTTP verification, optional Wayback Machine archive
lookup, passage/title token overlap verification when an excerpt is supplied, and
strict Tier 4 bilingual funding/orientation disclosure enforcement. Ungrounded claims
with zero verified Tier 1–3 citations are downgraded to
`ConsensusStrength.INSUFFICIENT_DATA`.
"""

from __future__ import annotations

import asyncio
import html
import re
import unicodedata
from collections.abc import Coroutine, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any, Final, Literal
from urllib.parse import parse_qs, quote, unquote, urlparse

import httpx

from french_elections.config import PROJECT_NAME, PROJECT_SLUG, SCHEMA_VERSION
from french_elections.schemas import (
    BilingualText,
    Citation,
    ConsensusStrength,
    EvidenceTier,
)

# ---------------------------------------------------------------------------
# API endpoints & polite HTTP defaults
# ---------------------------------------------------------------------------

CROSSREF_WORKS_API: Final[str] = "https://api.crossref.org/works"
OPENALEX_WORKS_API: Final[str] = "https://api.openalex.org/works"
HAL_SEARCH_API: Final[str] = "https://api.archives-ouvertes.fr/search/"
WAYBACK_AVAILABILITY_API: Final[str] = "https://archive.org/wayback/available"
CELLAR_CELEX_API: Final[str] = "https://publications.europa.eu/resource/celex"
CELLAR_ACCEPT_HEADER: Final[str] = (
    "application/xhtml+xml, text/html, application/xml, application/rdf+xml;q=0.9"
)

_ASCII_PROJECT_NAME: Final[str] = (
    PROJECT_NAME.replace("\u2014", "-").encode("ascii", "ignore").decode("ascii").strip()
)
DEFAULT_USER_AGENT: Final[str] = (
    f"{PROJECT_SLUG}/{SCHEMA_VERSION} ({_ASCII_PROJECT_NAME}; anti-hallucination-citation-gate)"
)
RETRYABLE_HTTP_STATUS_CODES: Final[frozenset[int]] = frozenset({429, 500, 502, 503, 504})
CELLAR_FALLBACK_TRIGGER_STATUS_CODES: Final[frozenset[int]] = frozenset(
    {202, 403, 429, 500, 502, 503, 504}
)
MAX_HTML_SNIPPET_CHARS: Final[int] = 50_000
MAX_CELLAR_READ_BYTES: Final[int] = 512_000

# ---------------------------------------------------------------------------
# Regular expressions for DOI normalization, archiving, and tokenization
# ---------------------------------------------------------------------------

_DOI_PREFIX_RE: Final[re.Pattern[str]] = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)",
    re.IGNORECASE,
)
_DOI_CORE_RE: Final[re.Pattern[str]] = re.compile(r"^10\.\d{4,9}/\S+$")
_WAYBACK_UNWRAP_RE: Final[re.Pattern[str]] = re.compile(
    r"^/web/\d+(?:[a-z_]+)?/(https?://.+)$",
    re.IGNORECASE,
)
_XML_TAG_RE: Final[re.Pattern[str]] = re.compile(r"<[^>]+>")
_TOKEN_RE: Final[re.Pattern[str]] = re.compile(r"[a-z0-9]+")
_EURLEX_HOSTS: Final[frozenset[str]] = frozenset({"eur-lex.europa.eu", "www.eur-lex.europa.eu"})
_CELEX_ID_RE: Final[re.Pattern[str]] = re.compile(
    r"^[0-9CE](?:19|20)\d{2}"
    r"(?:[A-Z]{1,4}(?:[0-9A-Z_-]+(?:\([0-9A-Z]+\))?|/[0-9A-Z_-]+)+|/\d{1,6})$"
)
_EURLEX_PATH_CELEX_RE: Final[re.Pattern[str]] = re.compile(
    r"/(?:celex:|resource/celex/|celex/)([^?#]+)$",
    re.IGNORECASE,
)
_EURLEX_LANG_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"/legal-content/([A-Za-z]{2})/",
    re.IGNORECASE,
)
_XML_TITLE_TAG_RE: Final[re.Pattern[str]] = re.compile(
    r"<(?:[A-Za-z0-9._-]+:)?(?P<tag>expression_title|work_title|title|prefLabel)"
    r"(?P<attrs>[^>]*)>(?P<value>.*?)</(?:[A-Za-z0-9._-]+:)?(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)
_XML_LANG_ATTR_RE: Final[re.Pattern[str]] = re.compile(
    r'xml:lang\s*=\s*["\']([A-Za-z-]+)["\']',
    re.IGNORECASE,
)
_CELLAR_ERROR_MARKERS: Final[tuple[str, ...]] = (
    "resource not found",
    "404 not found",
    "page not found",
    "celex not found",
    "no resource found",
    "<title>404",
    "<title>error</title>",
    "http status 404",
)
_CELLAR_FILENAME_TITLE_RE: Final[re.Pattern[str]] = re.compile(
    r"^[A-Za-z0-9_.-]+\.(?:fmx\.xml|xml|xhtml|html?)$",
    re.IGNORECASE,
)

# Bilingual French & English stopwords excluded from passage/title overlap scoring.
_STOPWORDS: Final[frozenset[str]] = frozenset(
    {
        # French
        "les",
        "des",
        "une",
        "dans",
        "pour",
        "par",
        "sur",
        "avec",
        "sans",
        "sous",
        "chez",
        "entre",
        "vers",
        "qui",
        "que",
        "quoi",
        "dont",
        "est",
        "sont",
        "etait",
        "etaient",
        "etre",
        "avoir",
        "aux",
        "plus",
        "moins",
        "tres",
        "tout",
        "tous",
        "toute",
        "toutes",
        "mais",
        "donc",
        "car",
        "cette",
        "cet",
        "ces",
        "celui",
        "celle",
        "ceux",
        "celles",
        "leur",
        "leurs",
        "notre",
        "votre",
        "nous",
        "vous",
        "ils",
        "elles",
        "elle",
        "comme",
        "aussi",
        "ainsi",
        "selon",
        "apres",
        "avant",
        "pendant",
        "depuis",
        "peut",
        "peuvent",
        "fait",
        "font",
        "ete",
        "pas",
        "non",
        "oui",
        # English
        "the",
        "and",
        "for",
        "that",
        "with",
        "from",
        "this",
        "these",
        "those",
        "are",
        "was",
        "were",
        "been",
        "being",
        "have",
        "has",
        "had",
        "not",
        "but",
        "into",
        "onto",
        "over",
        "under",
        "its",
        "their",
        "our",
        "your",
        "they",
        "them",
        "can",
        "could",
        "will",
        "would",
        "should",
        "may",
        "might",
        "about",
        "above",
        "below",
        "between",
        "through",
        "during",
        "before",
        "after",
        "which",
        "who",
        "whom",
        "what",
        "where",
        "when",
        "than",
        "then",
        "also",
        "such",
        "more",
        "most",
        "some",
        "other",
        "only",
        "both",
        "each",
    }
)

# ---------------------------------------------------------------------------
# 4-Tier Evidence Pyramid domain, DOI-prefix, and venue registries (D09)
# ---------------------------------------------------------------------------

TIER_1_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        "ipcc.ch",
        "ipbes.net",
        "cochranelibrary.com",
        "cochrane.org",
        "campbellcollaboration.org",
    }
)

TIER_1_DOI_PREFIXES: Final[tuple[str, ...]] = (
    "10.1002/14651858",  # Cochrane Database of Systematic Reviews
    "10.4073/",  # Campbell Systematic Reviews (legacy)
    "10.1002/cl2.",  # Campbell Systematic Reviews (Wiley)
    "10.1017/9781009157896",  # IPCC AR6 WG1
    "10.1017/9781009325844",  # IPCC AR6 WG2
    "10.1017/9781009157926",  # IPCC AR6 WG3
    "10.59327/ipcc/",  # IPCC Synthesis Reports
    "10.5281/zenodo.3831673",  # IPBES Global Assessment
)

_TIER_1_VENUE_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\bcochrane\b"),
    re.compile(r"\bcampbell\s+(?:collaboration|systematic)\b"),
    re.compile(r"\bipcc\b"),
    re.compile(r"\bgiec\b"),
    re.compile(r"\bipbes\b"),
    re.compile(r"\bmeta[\s-]?analy(?:sis|ses|se|tic)\b"),
    re.compile(r"\bsystematic\s+review(?:s)?\b"),
    re.compile(r"\brevue(?:s)?\s+systematique(?:s)?\b"),
    re.compile(r"\bumbrella\s+review(?:s)?\b"),
)

TIER_2_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        "insee.fr",
        "eurostat.ec.europa.eu",
        "ccomptes.fr",
        "ipp.eu",
        "cae-eco.fr",
        "rte-france.com",
        "odre.opendatasoft.com",
        "hautconseilclimat.fr",
        "conseil-etat.fr",
        "conseil-constitutionnel.fr",
        "vie-publique.fr",
        "drees.solidarites-sante.gouv.fr",
        "drees.social-sante.gouv.fr",
        "dares.travail-emploi.gouv.fr",
        "cor-retraites.fr",
        "hcfp.fr",
        "legifrance.gouv.fr",
        "ined.fr",
        "has-sante.fr",
        "santepubliquefrance.fr",
        "eur-lex.europa.eu",
        "publications.europa.eu",
        "curia.europa.eu",
        "education.gouv.fr",
        "justice.gouv.fr",
        "data.gouv.fr",
        "cre.fr",
        "assemblee-nationale.fr",
        "asnr.fr",
        "bofip.impots.gouv.fr",
        "irdes.fr",
        "nao.org.uk",
        "acer.europa.eu",
        "consilium.europa.eu",
        "frontex.europa.eu",
        "economy-finance.ec.europa.eu",
        "defence-industry-space.ec.europa.eu",
        # Sovereign parliamentary, judicial, ministerial, public-statistical,
        # and intergovernmental primary-text domains (v0.2.0 Batch 002 audit).
        "senat.fr",
        "service-public.gouv.fr",
        "statistiques.developpement-durable.gouv.fr",
        "fonction-publique.gouv.fr",
        "enseignementsup-recherche.gouv.fr",
        "lekiosque.finances.gouv.fr",
        "sante.gouv.fr",
        "ansm.sante.fr",
        "igas.gouv.fr",
        "impots.gouv.fr",
        "entreprises.gouv.fr",
        "bmvg.de",
        "bundestag.de",
        "echr.coe.int",
        "europarl.europa.eu",
        "nato.int",
        "nces.ed.gov",
        "juricaf.org",
        # Public bodies outside the official suffixes (see OFFICIAL_PUBLIC_HOST_SUFFIXES).
        # CLEISS: Centre des liaisons européennes et internationales de sécurité sociale,
        # a State public administrative body (EPA) that publishes official social-security data.
        "cleiss.fr",
    }
)

# Structural Tier 2 rule for official public hosts (D09 independent public bodies and
# official sources). The `gouv.fr` zone is reserved to French State services. The
# `europa.eu` zone is reserved to EU institutions, bodies and agencies. A ministry press
# release on these hosts is the official statement of the body, so it stays Tier 2.
# `classify_evidence_tier` applies this rule last, after the Tier 4 registry and every
# explicit Tier 1-3 list, so an explicit entry (e.g. strategie.gouv.fr, ecb.europa.eu
# in Tier 3) always wins. The rule only replaces the Tier 4 fallback.
OFFICIAL_PUBLIC_HOST_SUFFIXES: Final[tuple[str, ...]] = (
    "gouv.fr",
    "europa.eu",
)

# Hosts under an official suffix that carry political communication of the executive,
# not evidence. They keep the Tier 4 fallback, as elysee.fr does.
OFFICIAL_SUFFIX_POLITICAL_HOSTS: Final[frozenset[str]] = frozenset(
    {
        # Government spokesperson and government communication service.
        "info.gouv.fr",
    }
)

# Path-scoped Tier 2 institutional rules: (domain, path_prefix).
TIER_2_PATH_PREFIXES: Final[tuple[tuple[str, str], ...]] = (
    ("ec.europa.eu", "/eurostat"),
    ("elysee.fr", "/en/french-presidency/constitution"),
    ("elysee.fr", "/la-presidence/la-constitution"),
)

# Recognized peer-reviewed academic journal publishers (Tier 2).
TIER_2_JOURNAL_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        "aeaweb.org",
        "nature.com",
        "science.org",
        "sciencemag.org",
        "thelancet.com",
        "nejm.org",
        "bmj.com",
        "academic.oup.com",
        "sciencedirect.com",
        "link.springer.com",
        "onlinelibrary.wiley.com",
        "journals.uchicago.edu",
        "pnas.org",
        "journals.sagepub.com",
        "tandfonline.com",
        "econometricsociety.org",
        "jstor.org",
        "annualreviews.org",
        "plos.org",
        "journals.plos.org",
    }
)

_TIER_2_VENUE_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\binsee\b"),
    re.compile(r"\beurostat\b"),
    re.compile(r"\bcour\s+des\s+comptes\b"),
    re.compile(r"\binstitut\s+des\s+politiques\s+publiques\b"),
    re.compile(r"\bipp\b"),
    re.compile(r"\bconseil\s+d['’]analyse\s+economique\b"),
    re.compile(r"\bcae\b"),
    re.compile(r"\brte\b"),
    re.compile(r"\bhaut\s+conseil\s+pour\s+le\s+climat\b"),
    re.compile(r"\bconseil\s+d['’]etat\b"),
    re.compile(r"\bconseil\s+constitutionnel\b"),
    re.compile(r"\bvie[\s-]publique\b"),
    re.compile(r"\bdrees\b"),
    re.compile(r"\bdares\b"),
    re.compile(r"\bconseil\s+d['’]orientation\s+des\s+retraites\b"),
    re.compile(r"^cor(?:\s*\(|$)"),
    re.compile(r"\bhaut\s+conseil\s+des\s+finances\s+publiques\b"),
    re.compile(r"\bhcfp\b"),
    re.compile(r"\bined\b"),
    re.compile(r"\bhaute\s+autorite\s+de\s+sante\b"),
    re.compile(r"\bcour\s+europeenne\s+des\s+droits\s+de\s+l['’]homme\b"),
    re.compile(r"\beuropean\s+court\s+of\s+human\s+rights\b"),
)

TIER_3_WORKING_PAPER_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        "nber.org",
        "cepr.org",
        "hal.science",
        "archives-ouvertes.fr",
        "iza.org",
        "ssrn.com",
        "arxiv.org",
        "ideas.repec.org",
        "econpapers.repec.org",
        "econstor.eu",
        "socarxiv.org",
        "edworkingpapers.com",
        "povertyactionlab.org",
    }
)

TIER_3_MACRO_MODEL_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        "oecd.org",
        "oecd-ilibrary.org",
        "imf.org",
        "worldbank.org",
        "openknowledge.worldbank.org",
        "ecb.europa.eu",
        "ofce.sciences-po.fr",
        "ademe.fr",
        "librairie.ademe.fr",
        "banque-france.fr",
        "bis.org",
        "iea.org",
        "strategie.gouv.fr",
        "strategie-plan.gouv.fr",
        "who.int",
    }
)

# Public agencies and local authorities that are official but not independent statistical,
# judicial or audit bodies (Tier 3 under D09). They are primary sources for their own
# studies, models and decisions, but they cannot count as Tier 1-2 evidence.
TIER_3_PUBLIC_AGENCY_DOMAINS: Final[frozenset[str]] = frozenset(
    {
        # ANIL: Agence nationale pour l'information sur le logement, a State-approved
        # association (not a public body in law) that publishes legal and housing studies.
        "anil.org",
        # APUR: Atelier parisien d'urbanisme, the urban-planning agency of Paris
        # (association funded by the City, the State and partners). Studies and models.
        "apur.org",
        # City of Paris: an elected local executive, not an independent body. Its site
        # also carries political communication of the municipal majority.
        "paris.fr",
    }
)

# Path-scoped Tier 3 rules (e.g., OFCE publications hosted under ife.eco/ofce/).
TIER_3_PATH_PREFIXES: Final[tuple[tuple[str, str], ...]] = (
    ("ife.eco", "/ofce"),
)

TIER_3_DOI_PREFIXES: Final[tuple[str, ...]] = (
    "10.3386/",  # NBER Working Papers
    "10.2139/ssrn",  # SSRN
    "10.1787/",  # OECD
    "10.5089/",  # IMF
    "10.1596/",  # World Bank
    "10.2866/",  # ECB
    "10.48550/",  # arXiv
    "10.1101/",  # bioRxiv / medRxiv preprints
)

_TIER_3_VENUE_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"\bnber\b"),
    re.compile(r"\bcepr\b"),
    re.compile(r"\bhal\b"),
    re.compile(r"\barchives[\s-]ouvertes\b"),
    re.compile(r"\biza\b"),
    re.compile(r"\bssrn\b"),
    re.compile(r"\barxiv\b"),
    re.compile(r"\bworking\s+paper(?:s)?\b"),
    re.compile(r"\bdocument(?:s)?\s+de\s+travail\b"),
    re.compile(r"\bpreprint\b"),
    re.compile(r"\boecd\b"),
    re.compile(r"\bocde\b"),
    re.compile(r"\bimf\b"),
    re.compile(r"\bfmi\b"),
    re.compile(r"\bworld\s+bank\b"),
    re.compile(r"\bbanque\s+mondiale\b"),
    re.compile(r"\becb\b"),
    re.compile(r"\bbce\b"),
    re.compile(r"\bofce\b"),
    re.compile(r"\bademe\b"),
    re.compile(r"\bbanque\s+de\s+france\b"),
)

# ---------------------------------------------------------------------------
# Tier 4 Think Tanks & Default Bilingual Orientation Disclosures (D09)
# Every French string uses Imprimerie nationale narrow no-break spaces (\u202f).
# ---------------------------------------------------------------------------

TIER_4_ORIENTATION_DISCLOSURES: Final[dict[str, BilingualText]] = {
    "institutmontaigne.org": BilingualText(
        fr=(
            "Think tank français d'orientation libérale, financé majoritairement par des "
            "entreprises privées (Tier 4\u202f: ne peut se substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "French market-liberal think tank primarily funded by private corporations "
            "(Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "tnova.fr": BilingualText(
        fr=(
            "Think tank français progressiste proche du centre gauche, financé par des "
            "cotisations, dons et partenariats (Tier 4\u202f: ne peut se substituer seul "
            "aux Tiers 1 et 2)."
        ),
        en=(
            "French progressive center-left think tank funded by memberships, donations, "
            "and partnerships (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "ifrap.org": BilingualText(
        fr=(
            "Fondation française d'orientation libérale-conservatrice prônant la baisse de "
            "la dépense publique, financée par des dons privés (Tier 4\u202f: ne peut se "
            "substituer seule aux Tiers 1 et 2)."
        ),
        en=(
            "French fiscally conservative free-market foundation advocating lower public "
            "spending, funded by private donations (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "institut-rousseau.fr": BilingualText(
        fr=(
            "Think tank français d'orientation keynésienne, écologique et interventionniste, "
            "financé par des dons citoyens et mécénats (Tier 4\u202f: ne peut se substituer "
            "seul aux Tiers 1 et 2)."
        ),
        en=(
            "French Keynesian, ecological, and state-interventionist think tank funded by "
            "citizen donations and patronage (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "cepii.fr": BilingualText(
        fr=(
            "Centre français de recherche et d'expertise en économie internationale rattaché "
            "aux services du Premier ministre\u202f; ses notes de politique publique sont "
            "classées en Tier 4 (ne peuvent se substituer seules aux Tiers 1 et 2)."
        ),
        en=(
            "French international economics research and policy center attached to the Prime "
            "Minister's services; policy briefs are classified as Tier 4 (cannot override "
            "Tiers 1–2 on their own)."
        ),
    ),
    "fondapol.org": BilingualText(
        fr=(
            "Fondation française d'orientation libérale, progressiste et européenne (centre "
            "droit), reconnue d'utilité publique avec financements publics et privés "
            "(Tier 4\u202f: ne peut se substituer seule aux Tiers 1 et 2)."
        ),
        en=(
            "French center-right liberal and pro-European public-interest foundation funded "
            "by public subsidies and private support (Tier 4: cannot override Tiers 1–2 "
            "on its own)."
        ),
    ),
    "jean-jaures.org": BilingualText(
        fr=(
            "Fondation politique française proche de la social-démocratie (gauche), reconnue "
            "d'utilité publique (Tier 4\u202f: ne peut se substituer seule aux Tiers 1 et 2)."
        ),
        en=(
            "French social-democratic political foundation (center-left), recognized as a "
            "public-interest foundation (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "institutsapiens.fr": BilingualText(
        fr=(
            "Think tank français d'orientation libérale axé sur la compétitivité et "
            "l'innovation, financé par des entreprises et mécènes privés (Tier 4\u202f: "
            "ne peut se substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "French market-liberal think tank focused on competitiveness and innovation, "
            "funded by private firms and patrons (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "institutmolinari.org": BilingualText(
        fr=(
            "Think tank franco-belge d'orientation libérale classique axé sur la fiscalité "
            "et les libertés économiques, financé par des dons privés (Tier 4\u202f: ne peut "
            "se substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "Franco-Belgian classical-liberal think tank focused on taxation and economic "
            "freedom, funded by private donations (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "institutdelors.eu": BilingualText(
        fr=(
            "Think tank européen pro-intégration fondé par Jacques Delors, financé par des "
            "subventions européennes, fondations et partenaires (Tier 4\u202f: ne peut se "
            "substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "Pro-integration European think tank founded by Jacques Delors, funded by EU "
            "grants, foundations, and partners (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "ifri.org": BilingualText(
        fr=(
            "Institut français indépendant de recherche sur les relations internationales, "
            "financé par des entreprises, partenaires publics et fondations (Tier 4\u202f: "
            "ne peut se substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "Independent French international relations think tank funded by corporate "
            "partners, public grants, and foundations (Tier 4: cannot override Tiers 1–2 "
            "on its own)."
        ),
    ),
    "bruegel.org": BilingualText(
        fr=(
            "Think tank économique européen basé à Bruxelles, financé par des États membres "
            "de l'UE et des entreprises internationales (Tier 4\u202f: ne peut se substituer "
            "seul aux Tiers 1 et 2)."
        ),
        en=(
            "Brussels-based European economic think tank funded by EU member states and "
            "international corporations (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "theshiftproject.org": BilingualText(
        fr=(
            "Think tank français dédié à la décarbonation de l'économie, financé par des "
            "entreprises mécènes et dons (Tier 4\u202f: ne peut se substituer seul aux "
            "Tiers 1 et 2)."
        ),
        en=(
            "French decarbonization-focused think tank funded by corporate sponsors and "
            "donations (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
    "iddri.org": BilingualText(
        fr=(
            "Institut indépendant d'analyse politique sur le développement durable et le "
            "climat, financé par des partenaires publics, fondations et entreprises "
            "(Tier 4\u202f: ne peut se substituer seul aux Tiers 1 et 2)."
        ),
        en=(
            "Independent policy research institute on sustainable development and climate, "
            "funded by public partners, foundations, and corporations (Tier 4: cannot "
            "override Tiers 1–2 on its own)."
        ),
    ),
    "generationlibre.eu": BilingualText(
        fr=(
            "Think tank français d'orientation libérale économique et culturelle, financé "
            "par des dons privés et entreprises (Tier 4\u202f: ne peut se substituer seul "
            "aux Tiers 1 et 2)."
        ),
        en=(
            "French economically and culturally liberal think tank funded by private "
            "donations and corporate sponsors (Tier 4: cannot override Tiers 1–2 on its own)."
        ),
    ),
}

# Alias domain -> canonical registry key.
_TIER_4_DOMAIN_ALIASES: Final[dict[str, str]] = {
    "shiftproject.org": "theshiftproject.org",
    "notre-europe.eu": "institutdelors.eu",
}

# Normalized venue keyword -> canonical Tier 4 registry key.
_TIER_4_VENUE_ALIASES: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\binstitut\s+montaigne\b"), "institutmontaigne.org"),
    (re.compile(r"\bterra\s+nova\b"), "tnova.fr"),
    (re.compile(r"\bifrap\b"), "ifrap.org"),
    (re.compile(r"\binstitut\s+rousseau\b"), "institut-rousseau.fr"),
    (re.compile(r"\bcepii\b"), "cepii.fr"),
    (re.compile(r"\bfondapol\b"), "fondapol.org"),
    (re.compile(r"\bfondation\s+pour\s+l['’]innovation\s+politique\b"), "fondapol.org"),
    (re.compile(r"\bfondation\s+jean[\s-]jaures\b"), "jean-jaures.org"),
    (re.compile(r"\binstitut\s+sapiens\b"), "institutsapiens.fr"),
    (re.compile(r"\binstitut\s+(?:economique\s+)?molinari\b"), "institutmolinari.org"),
    (re.compile(r"\binstitut\s+jacques\s+delors\b"), "institutdelors.eu"),
    (re.compile(r"\bifri\b"), "ifri.org"),
    (re.compile(r"\bbruegel\b"), "bruegel.org"),
    (re.compile(r"\bshift\s+project\b"), "theshiftproject.org"),
    (re.compile(r"\biddri\b"), "iddri.org"),
    (re.compile(r"\bgeneration\s*libre\b"), "generationlibre.eu"),
)

TIER_4_THINK_TANK_DOMAINS: Final[frozenset[str]] = frozenset(
    set(TIER_4_ORIENTATION_DISCLOSURES.keys()) | set(_TIER_4_DOMAIN_ALIASES.keys())
)


# ---------------------------------------------------------------------------
# Pure text, DOI, URL, and evidence-tier helper functions
# ---------------------------------------------------------------------------


def _fold_text(text: str) -> str:
    """Lowercase text and strip Unicode diacritics for accent-insensitive matching."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return stripped.replace("œ", "oe").replace("æ", "ae")


def normalize_doi(doi: str | None) -> str | None:
    """Normalize a raw DOI string or DOI URL into canonical lowercase `10.xxxx/...` form.

    Args:
        doi: Raw DOI identifier or resolver URL (e.g., `"https://doi.org/10.1257/AER.2020"`
            or `"doi:10.1257/aer.2020"`).

    Returns:
        Canonical lowercase DOI string matching `^10\\.\\d{4,9}/\\S+$`, or `None` if empty
        or syntactically invalid.
    """
    if doi is None:
        return None
    cleaned = unquote(doi.strip())
    cleaned = _DOI_PREFIX_RE.sub("", cleaned).strip()
    cleaned = cleaned.rstrip(".,;)")
    if not cleaned:
        return None
    normalized = cleaned.lower()
    if not _DOI_CORE_RE.match(normalized):
        return None
    return normalized


def _extract_host_and_path(url: str | None) -> tuple[str | None, str]:
    """Extract normalized `(host, path)` from a URL, unwrapping Wayback Machine prefixes."""
    if not url:
        return None, ""
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    path = (parsed.path or "").lower()
    if host.startswith("www."):
        host = host[4:]

    # Unwrap Wayback Machine snapshot URLs so the true origin domain is classified.
    if host == "web.archive.org":
        match = _WAYBACK_UNWRAP_RE.match(parsed.path or "")
        if match:
            inner = urlparse(match.group(1))
            inner_host = (inner.hostname or "").lower()
            if inner_host.startswith("www."):
                inner_host = inner_host[4:]
            return (inner_host or None), (inner.path or "").lower()

    return (host or None), path


def extract_domain(url: str | None) -> str | None:
    """Return the normalized lowercase hostname (without `www.`) for a URL.

    Args:
        url: HTTP/HTTPS URL string (including Wayback Machine URLs, which are unwrapped).

    Returns:
        Normalized hostname such as `"insee.fr"`, or `None` if missing/unparseable.
    """
    host, _ = _extract_host_and_path(url)
    return host


def _validate_celex_id(raw: str) -> str | None:
    """Validate and normalize a candidate EU CELEX identifier to canonical uppercase form."""
    candidate = raw.strip().upper()
    if not candidate or ".." in candidate or "//" in candidate:
        return None
    if not _CELEX_ID_RE.match(candidate):
        return None
    return candidate


def extract_eurlex_celex_id(url: str | None) -> str | None:
    """Extract a canonical EU CELEX identifier from an `eur-lex.europa.eu` URL.

    Supports canonical EUR-Lex hostnames (`eur-lex.europa.eu` / `www.eur-lex.europa.eu`)
    and CELEX URI forms in query parameters (`?uri=CELEX:32024R1263`,
    `?uri=CELEX%3A12012E123`, `?uri=CELEX:12012E/TXT`,
    `/legal-content/FR/TXT/HTML/?uri=CELEX:12016E/PRO/22&qid=1#art_1`) or path segments
    (`/legal-content/FR/TXT/CELEX:32024R1263`, `/resource/celex/32024R1263`).

    Rejects non-EUR-Lex hosts, non-CELEX EUR-Lex URIs (such as `LEGISSUM:` or `OJ:`),
    and malformed CELEX identifiers.

    Args:
        url: Candidate URL string.

    Returns:
        Canonical uppercase CELEX ID (e.g. `"32024R1263"`, `"12012E123"`, `"12012E/TXT"`),
        or `None` if the URL is not a valid EUR-Lex CELEX URL.
    """
    if not url or not isinstance(url, str):
        return None
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"http", "https"}:
        return None
    host = (parsed.hostname or "").lower()
    if host not in _EURLEX_HOSTS:
        return None

    # 1. Inspect query parameters (`?uri=CELEX:...` or percent-encoded `?uri=CELEX%3A...`)
    if parsed.query:
        query_params = parse_qs(parsed.query, keep_blank_values=False)
        for key, values in query_params.items():
            if key.lower() != "uri":
                continue
            for raw_val in values:
                cleaned = raw_val.strip()
                if "#" in cleaned:
                    cleaned = cleaned.split("#", 1)[0].strip()
                if cleaned.lower().startswith("celex:"):
                    return _validate_celex_id(cleaned[6:])

    # 2. Inspect path-based CELEX forms (`/legal-content/.../CELEX:...` or `/celex/...`)
    decoded_path = unquote(parsed.path or "").strip()
    if decoded_path:
        match = _EURLEX_PATH_CELEX_RE.search(decoded_path)
        if match:
            raw_path_celex = match.group(1).strip()
            # Allow a single trailing slash on path-terminated CELEX URLs if clean,
            # while rejecting double slashes or malformed segments.
            if raw_path_celex.endswith("/") and not raw_path_celex.endswith("//"):
                raw_path_celex = raw_path_celex[:-1]
            return _validate_celex_id(raw_path_celex)

    return None


def build_cellar_celex_url(celex_id: str) -> str:
    """Build the official EU Publications Office CELLAR REST URI for a CELEX ID.

    Percent-encodes internal slashes (e.g. `12012E/TXT` -> `12012E%2FTXT`), which the
    Publications Office CELLAR endpoint requires for treaty and protocol CELEX IDs.

    Args:
        celex_id: Validated canonical CELEX identifier.

    Returns:
        Official CELLAR endpoint URL `https://publications.europa.eu/resource/celex/<id>`.
    """
    validated = _validate_celex_id(celex_id)
    if validated is None:
        raise ValueError(f"Invalid EU CELEX identifier: {celex_id!r}")
    return f"{CELLAR_CELEX_API}/{quote(validated, safe='')}"


def _extract_eurlex_accept_language(url: str) -> str:
    """Derive a polite `Accept-Language` header from an EUR-Lex URL path (`/FR/`, `/EN/`)."""
    match = _EURLEX_LANG_PATH_RE.search(urlparse(url).path or "")
    if match:
        lang = match.group(1).lower()
        if lang == "en":
            return "en, fr;q=0.9"
        if lang == "fr":
            return "fr, en;q=0.9"
        return f"{lang}, fr;q=0.9, en;q=0.8"
    return "fr, en;q=0.9"


def _is_waf_challenge_response(
    status_code: int,
    headers: Mapping[str, str],
    body_prefix: str = "",
) -> bool:
    """Return True if an HTTP response is a WAF/bot-challenge stub (e.g. AWS WAF 202)."""
    if status_code == 202:
        return True
    lower_headers = {k.lower(): v.lower() for k, v in headers.items()}
    if lower_headers.get("x-amzn-waf-action") in {"challenge", "captcha"}:
        return True
    if lower_headers.get("cf-mitigated") in {"challenge", "captcha"}:
        return True
    if body_prefix:
        sample = body_prefix[:8192].lower()
        if any(
            marker in sample
            for marker in (
                "awswafintegration",
                "awswafcookiedomainlist",
                "gokuprops",
                "cdn-cgi/challenge-platform",
                "<title>just a moment...</title>",
            )
        ):
            return True
        if "challenge.js" in sample and ("aws" in sample or "waf" in sample):
            return True
        if "verify that you're not a robot" in sample and "javascript" in sample:
            return True
    return False


def _extract_xml_or_rdf_metadata(text: str) -> tuple[str | None, str | None]:
    """Extract a representative title and cleaned text snippet from CELLAR XML/RDF payloads."""
    candidates: list[tuple[int, str]] = []
    for match in _XML_TITLE_TAG_RE.finditer(text[:200_000]):
        val = _strip_markup(match.group("value"))
        if not val:
            continue
        attrs = match.group("attrs") or ""
        lang_match = _XML_LANG_ATTR_RE.search(attrs)
        lang = lang_match.group(1).lower() if lang_match else ""
        # Prefer French or English legal titles when multiple language tags exist.
        priority = 0 if lang.startswith("fr") else (1 if lang.startswith("en") else 2)
        candidates.append((priority, val))

    title: str | None = None
    if candidates:
        candidates.sort(key=lambda item: item[0])
        title = candidates[0][1]

    snippet = _strip_markup(text[: MAX_HTML_SNIPPET_CHARS * 4])
    if snippet:
        snippet = snippet[:MAX_HTML_SNIPPET_CHARS]
    return title, snippet


def _host_matches(host: str | None, domains: Sequence[str] | frozenset[str]) -> bool:
    """Return True if `host` equals or is a subdomain of any domain in `domains`."""
    if not host:
        return False
    return any(host == domain or host.endswith(f".{domain}") for domain in domains)


def _match_tier_4_registry_key(
    url: str | None = None,
    venue_or_institution: str | None = None,
) -> str | None:
    """Resolve a URL or venue string to its canonical key in `TIER_4_ORIENTATION_DISCLOSURES`."""
    host = extract_domain(url)
    if host:
        for domain in TIER_4_ORIENTATION_DISCLOSURES:
            if host == domain or host.endswith(f".{domain}"):
                return domain
        for alias, canonical in _TIER_4_DOMAIN_ALIASES.items():
            if host == alias or host.endswith(f".{alias}"):
                return canonical

    if venue_or_institution:
        folded = _fold_text(venue_or_institution)
        for pattern, canonical in _TIER_4_VENUE_ALIASES:
            if pattern.search(folded):
                return canonical

    return None


def get_tier_4_orientation_disclosure(
    url: str | None = None,
    venue_or_institution: str | None = None,
) -> BilingualText | None:
    """Look up the default bilingual funding/orientation disclosure for a known Tier 4 source.

    Args:
        url: Source URL (optional).
        venue_or_institution: Think tank or institution name (optional).

    Returns:
        Bilingual `BilingualText` orientation disclosure if the source is in the Tier 4
        think-tank registry, otherwise `None`.
    """
    key = _match_tier_4_registry_key(url=url, venue_or_institution=venue_or_institution)
    return TIER_4_ORIENTATION_DISCLOSURES.get(key) if key else None


def classify_evidence_tier(
    url: str | None = None,
    doi: str | None = None,
    venue_or_institution: str | None = None,
    is_meta_analysis: bool = False,
    is_peer_reviewed: bool = False,
) -> EvidenceTier:
    """Deterministically classify a citation on the 4-Tier Evidence Pyramid (D09).

    Classification hierarchy:
    - **Tier 1:** Peer-reviewed meta-analyses, systematic reviews, Cochrane/Campbell,
      IPCC/GIEC, IPBES.
    - **Tier 2:** Peer-reviewed journal articles and independent French/EU public
      statistical, scientific, judicial, and audit institutions (INSEE, Eurostat, Cour
      des comptes, IPP, CAE, RTE, Haut Conseil pour le Climat, Conseil d'État, Conseil
      constitutionnel, Vie-publique, DREES, DARES, COR).
    - **Tier 3:** Academic working-paper repositories (NBER, CEPR, HAL, IZA, SSRN),
      major intergovernmental/institutional macro models (OECD, IMF, World Bank, ECB,
      OFCE, ADEME, Banque de France), and official public agencies or local authorities
      that are not independent bodies (`TIER_3_PUBLIC_AGENCY_DOMAINS`: ANIL, APUR,
      City of Paris).
    - **Tier 2 (structural rule):** Any other host under an official public suffix
      (`OFFICIAL_PUBLIC_HOST_SUFFIXES`: `gouv.fr` for French State services, `europa.eu`
      for EU institutions, bodies and agencies), including ministry press releases, except
      the executive's political communication hosts (`OFFICIAL_SUFFIX_POLITICAL_HOSTS`).
      This rule runs after the Tier 4 registry and all explicit Tier 1-3 rules, so it
      never promotes a listed think tank and never overrides an explicit entry. It only
      replaces the Tier 4 fallback for official hosts.
    - **Tier 4:** Think tanks & expert commentary (Institut Montaigne, Terra Nova,
      iFRAP, Institut Rousseau, CEPII, Fondapol, etc.) and conservative fallback for
      all other unclassified sources (press, law firms, blogs, advocacy sites).

    Args:
        url: Source URL string (optional).
        doi: Raw or normalized DOI string (optional).
        venue_or_institution: Journal, repository, public body, or think tank name.
        is_meta_analysis: Whether metadata identifies a meta-analysis or systematic review.
        is_peer_reviewed: Whether metadata confirms peer-reviewed journal publication.

    Returns:
        Deterministic `EvidenceTier` (`TIER_1` through `TIER_4`).
    """
    host, path = _extract_host_and_path(url)
    norm_doi = normalize_doi(doi)
    folded_venue = _fold_text(venue_or_institution) if venue_or_institution else ""

    # --- Tier 1: Authoritative meta-analysis / climate assessment domains & DOIs ---
    if _host_matches(host, TIER_1_DOMAINS):
        return EvidenceTier.TIER_1
    if norm_doi and any(norm_doi.startswith(prefix) for prefix in TIER_1_DOI_PREFIXES):
        return EvidenceTier.TIER_1

    # --- Explicit Tier 4 think tank check (never promoted to Tiers 1-3) ---
    if _match_tier_4_registry_key(url=url, venue_or_institution=venue_or_institution) is not None:
        return EvidenceTier.TIER_4

    # --- Tier 1: Peer-reviewed meta-analyses, systematic reviews, Cochrane/IPCC venues ---
    if is_meta_analysis:
        return EvidenceTier.TIER_1
    if folded_venue and any(pat.search(folded_venue) for pat in _TIER_1_VENUE_PATTERNS):
        return EvidenceTier.TIER_1

    # --- Tier 2: Independent French/EU statistical & audit bodies ---
    if _host_matches(host, TIER_2_DOMAINS):
        return EvidenceTier.TIER_2
    if host and any(
        (host == domain or host.endswith(f".{domain}")) and path.startswith(prefix)
        for domain, prefix in TIER_2_PATH_PREFIXES
    ):
        return EvidenceTier.TIER_2
    if folded_venue and any(pat.search(folded_venue) for pat in _TIER_2_VENUE_PATTERNS):
        return EvidenceTier.TIER_2

    # --- Tier 2: Peer-reviewed journals ---
    if is_peer_reviewed:
        return EvidenceTier.TIER_2
    if _host_matches(host, TIER_2_JOURNAL_DOMAINS):
        return EvidenceTier.TIER_2

    # --- Tier 3: Academic working papers & institutional macro models ---
    if (
        _host_matches(host, TIER_3_WORKING_PAPER_DOMAINS)
        or _host_matches(host, TIER_3_MACRO_MODEL_DOMAINS)
        or _host_matches(host, TIER_3_PUBLIC_AGENCY_DOMAINS)
    ):
        return EvidenceTier.TIER_3
    if host and any(
        (host == domain or host.endswith(f".{domain}")) and path.startswith(prefix)
        for domain, prefix in TIER_3_PATH_PREFIXES
    ):
        return EvidenceTier.TIER_3
    if norm_doi and any(norm_doi.startswith(prefix) for prefix in TIER_3_DOI_PREFIXES):
        return EvidenceTier.TIER_3
    if folded_venue and any(pat.search(folded_venue) for pat in _TIER_3_VENUE_PATTERNS):
        return EvidenceTier.TIER_3

    # --- Tier 2: Structural rule for official public hosts (gouv.fr, europa.eu) ---
    # Runs after the Tier 4 registry and all explicit lists: it only replaces the fallback.
    if _host_matches(host, OFFICIAL_PUBLIC_HOST_SUFFIXES) and not _host_matches(
        host, OFFICIAL_SUFFIX_POLITICAL_HOSTS
    ):
        return EvidenceTier.TIER_2

    # --- Tier 4: Conservative fallback for commentary / unclassified sources ---
    return EvidenceTier.TIER_4


def reconstruct_openalex_abstract(
    inverted_index: Mapping[str, Sequence[int]] | None,
) -> str | None:
    """Reconstruct plain-text abstract from OpenAlex's `abstract_inverted_index`.

    Args:
        inverted_index: Mapping from word token to list of zero-based token indices.

    Returns:
        Reconstructed abstract string, or `None` if input is empty/missing.
    """
    if not inverted_index:
        return None
    positioned: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions:
            positioned.append((pos, word))
    if not positioned:
        return None
    positioned.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positioned).strip() or None


def _tokenize_content(text: str) -> set[str]:
    """Extract normalized content tokens (excluding FR/EN stopwords) for overlap checks."""
    folded = _fold_text(text)
    raw_tokens = _TOKEN_RE.findall(folded)
    content = {
        tok
        for tok in raw_tokens
        if tok not in _STOPWORDS and (len(tok) >= 3 or (tok.isdigit() and len(tok) >= 2))
    }
    if content:
        return content
    return {tok for tok in raw_tokens if len(tok) >= 2}


def compute_passage_overlap(
    excerpt: str,
    reference_texts: Sequence[str | None],
) -> tuple[float, int]:
    """Compute token overlap score between a citation excerpt and remote source text.

    Uses the Szymkiewicz-Simpson overlap coefficient `|E ∩ R| / min(|E|, |R|)` over
    accent-folded, stopword-filtered FR/EN tokens so that both:
    - a long excerpt checked against a short Crossref/OpenAlex title, and
    - a short excerpt checked against a long institutional HTML page
    are evaluated fairly without penalizing legitimate length asymmetry.

    Args:
        excerpt: Claimed verbatim or paraphrased excerpt from the citation.
        reference_texts: Externally fetched strings (resolved title, abstract, HTML body).

    Returns:
        Tuple `(overlap_score, shared_token_count)` where `overlap_score` is in `[0.0, 1.0]`.
    """
    excerpt_tokens = _tokenize_content(excerpt)
    combined_ref = " ".join(t for t in reference_texts if t and t.strip())
    ref_tokens = _tokenize_content(combined_ref)
    if not excerpt_tokens or not ref_tokens:
        return 0.0, 0

    shared = excerpt_tokens & ref_tokens
    denom = min(len(excerpt_tokens), len(ref_tokens))
    return round(len(shared) / denom, 4), len(shared)


def _strip_markup(text: str | None) -> str | None:
    """Remove JATS/HTML tags and unescape entities from an abstract or title string."""
    if not text:
        return None
    cleaned = html.unescape(_XML_TAG_RE.sub(" ", text))
    normalized = " ".join(cleaned.split())
    return normalized or None


class _HtmlMetadataExtractor(HTMLParser):
    """Minimal stdlib HTML parser extracting page `<title>` and visible text snippet."""

    _SKIP_TAGS: Final[frozenset[str]] = frozenset(
        {"script", "style", "noscript", "svg", "template"}
    )

    def __init__(self, max_chars: int = MAX_HTML_SNIPPET_CHARS) -> None:
        super().__init__(convert_charrefs=True)
        self._max_chars = max_chars
        self._in_title = False
        self._skip_depth = 0
        self._title_parts: list[str] = []
        self._meta_title: str | None = None
        self._meta_description: str | None = None
        self._text_parts: list[str] = []
        self._text_len = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower == "title":
            self._in_title = True
        elif lower in self._SKIP_TAGS:
            self._skip_depth += 1
        elif lower == "meta":
            attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
            key = (attr_map.get("name") or attr_map.get("property") or "").lower()
            content = attr_map.get("content", "")
            if content:
                if key in {"citation_title", "dc.title", "og:title"} and not self._meta_title:
                    self._meta_title = content
                elif (
                    key in {"description", "og:description", "citation_abstract"}
                    and not self._meta_description
                ):
                    self._meta_description = content

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower == "title":
            self._in_title = False
        elif lower in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not data or not data.strip():
            return
        if self._in_title:
            self._title_parts.append(data)
        elif self._skip_depth == 0 and self._text_len < self._max_chars:
            chunk = data.strip()
            self._text_parts.append(chunk)
            self._text_len += len(chunk) + 1

    @property
    def title(self) -> str | None:
        raw = " ".join(" ".join(self._title_parts).split())
        if raw:
            return raw
        return " ".join(self._meta_title.split()) if self._meta_title else None

    @property
    def text_snippet(self) -> str | None:
        parts: list[str] = []
        if self._meta_description:
            parts.append(self._meta_description)
        if self._text_parts:
            parts.append(" ".join(self._text_parts))
        combined = " ".join(" ".join(parts).split())
        if not combined:
            return None
        return combined[: self._max_chars]


# ---------------------------------------------------------------------------
# Verification & resolution dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AcademicWorkRecord:
    """Normalized bibliographic record resolved from Crossref, OpenAlex, or HAL."""

    source: Literal["crossref", "openalex", "hal"]
    title: str | None
    authors: tuple[str, ...] = ()
    year: int | None = None
    venue: str | None = None
    doi: str | None = None
    url: str | None = None
    work_type: str | None = None
    is_peer_reviewed: bool = False
    is_meta_analysis: bool = False
    abstract: str | None = None
    http_status: int | None = None


@dataclass(frozen=True, slots=True)
class UrlResolutionResult:
    """Result of a live HTTP reachability and title/text check for an institutional URL."""

    ok: bool
    requested_url: str
    final_url: str | None = None
    status_code: int | None = None
    content_type: str | None = None
    title: str | None = None
    text_snippet: str | None = None
    error: str | None = None
    verification_source: str = "http"
    cellar_fallback_used: bool = False
    cellar_celex_id: str | None = None
    cellar_url: str | None = None
    cellar_http_status: int | None = None
    direct_http_status: int | None = None
    fallback_note: str | None = None


@dataclass(frozen=True, slots=True)
class WaybackSnapshot:
    """Result of querying the Internet Archive Wayback Machine availability API."""

    available: bool
    archive_url: str | None = None
    timestamp: str | None = None
    status: str | None = None
    error: str | None = None


@dataclass(slots=True)
class CitationVerificationResult:
    """Structured outcome of validating a single `Citation` through `CitationGate`."""

    citation_id: str
    verified: bool
    normalized_doi: str | None = None
    resolved_url: str | None = None
    archive_url: str | None = None
    verification_source: str | None = None
    http_status: int | None = None
    resolved_title: str | None = None
    classified_tier: EvidenceTier = EvidenceTier.TIER_4
    tier_reclassified: bool = False
    passage_overlap_score: float | None = None
    passage_verified: bool | None = None
    orientation_disclosure_attached: bool = False
    rejection_reasons: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    cellar_fallback_used: bool = False
    cellar_celex_id: str | None = None
    cellar_url: str | None = None
    cellar_http_status: int | None = None
    verified_citation: Citation | None = None
    verified_at: datetime = field(default_factory=lambda: datetime.now(UTC))


# ---------------------------------------------------------------------------
# External API response parsers
# ---------------------------------------------------------------------------


def _detect_meta_analysis_text(*texts: str | None) -> bool:
    """Return True if any provided title/venue/abstract signals a meta-analysis or review."""
    for text in texts:
        if not text:
            continue
        folded = _fold_text(text)
        if any(pat.search(folded) for pat in _TIER_1_VENUE_PATTERNS):
            return True
    return False


def _parse_crossref_work(
    payload: Mapping[str, object],
    http_status: int,
) -> AcademicWorkRecord | None:
    """Parse a Crossref `/works/{doi}` JSON payload into an `AcademicWorkRecord`."""
    message = payload.get("message")
    if not isinstance(message, Mapping):
        return None

    titles = message.get("title")
    title: str | None = None
    if isinstance(titles, list) and titles:
        title = _strip_markup(str(titles[0]))
    elif isinstance(titles, str):
        title = _strip_markup(titles)

    container = message.get("container-title")
    venue: str | None = None
    if isinstance(container, list) and container:
        venue = _strip_markup(str(container[0]))
    elif isinstance(container, str):
        venue = _strip_markup(container)
    elif isinstance(message.get("publisher"), str):
        venue = _strip_markup(str(message["publisher"]))

    authors_list: list[str] = []
    raw_authors = message.get("author")
    if isinstance(raw_authors, list):
        for entry in raw_authors:
            if not isinstance(entry, Mapping):
                continue
            given = str(entry.get("given") or "").strip()
            family = str(entry.get("family") or "").strip()
            org_name = str(entry.get("name") or "").strip()
            full = " ".join(part for part in (given, family) if part) or org_name
            if full:
                authors_list.append(full)

    year: int | None = None
    for date_key in ("issued", "published", "published-print", "published-online", "created"):
        date_obj = message.get(date_key)
        if isinstance(date_obj, Mapping):
            parts = date_obj.get("date-parts")
            if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                candidate_year = parts[0][0]
                if isinstance(candidate_year, int):
                    year = candidate_year
                    break

    norm_doi = normalize_doi(str(message.get("DOI")) if message.get("DOI") else None)
    url = str(message.get("URL")) if isinstance(message.get("URL"), str) else None
    work_type = str(message.get("type")).lower() if message.get("type") else None
    abstract = _strip_markup(
        str(message["abstract"]) if isinstance(message.get("abstract"), str) else None
    )

    is_peer_reviewed = work_type in {"journal-article", "proceedings-article", "book-chapter"}
    is_meta = _detect_meta_analysis_text(title, venue)

    return AcademicWorkRecord(
        source="crossref",
        title=title,
        authors=tuple(authors_list),
        year=year,
        venue=venue,
        doi=norm_doi,
        url=url,
        work_type=work_type,
        is_peer_reviewed=is_peer_reviewed,
        is_meta_analysis=is_meta,
        abstract=abstract,
        http_status=http_status,
    )


def _parse_openalex_work(
    payload: Mapping[str, object],
    http_status: int,
) -> AcademicWorkRecord | None:
    """Parse an OpenAlex work JSON object into an `AcademicWorkRecord`."""
    if not isinstance(payload, Mapping) or not (payload.get("id") or payload.get("title")):
        return None

    raw_title = payload.get("title") or payload.get("display_name")
    title = _strip_markup(str(raw_title)) if isinstance(raw_title, str) else None

    authors_list: list[str] = []
    authorships = payload.get("authorships")
    if isinstance(authorships, list):
        for entry in authorships:
            if not isinstance(entry, Mapping):
                continue
            author_obj = entry.get("author")
            if isinstance(author_obj, Mapping):
                name = str(author_obj.get("display_name") or "").strip()
                if name:
                    authors_list.append(name)

    pub_year = payload.get("publication_year")
    year = pub_year if isinstance(pub_year, int) else None

    venue: str | None = None
    landing_url: str | None = None
    source_type: str | None = None
    primary_location = payload.get("primary_location")
    if isinstance(primary_location, Mapping):
        if isinstance(primary_location.get("landing_page_url"), str):
            landing_url = primary_location["landing_page_url"]
        source_obj = primary_location.get("source")
        if isinstance(source_obj, Mapping):
            if isinstance(source_obj.get("display_name"), str):
                venue = _strip_markup(source_obj["display_name"])
            if isinstance(source_obj.get("type"), str):
                source_type = source_obj["type"].lower()

    norm_doi = normalize_doi(str(payload.get("doi")) if payload.get("doi") else None)
    url = landing_url or (f"https://doi.org/{norm_doi}" if norm_doi else None)
    if url is None and isinstance(payload.get("id"), str):
        url = payload["id"]

    work_type = str(payload.get("type")).lower() if payload.get("type") else None
    inv_idx = payload.get("abstract_inverted_index")
    abstract = (
        reconstruct_openalex_abstract(inv_idx)  # type: ignore[arg-type]
        if isinstance(inv_idx, Mapping)
        else None
    )

    is_peer_reviewed = (
        source_type == "journal"
        and work_type in {"article", "review", "journal-article"}
    )
    is_meta = _detect_meta_analysis_text(title, venue)

    return AcademicWorkRecord(
        source="openalex",
        title=title,
        authors=tuple(authors_list),
        year=year,
        venue=venue,
        doi=norm_doi,
        url=url,
        work_type=work_type,
        is_peer_reviewed=is_peer_reviewed,
        is_meta_analysis=is_meta,
        abstract=abstract,
        http_status=http_status,
    )


def _first_str(value: object) -> str | None:
    """Return the first non-empty string from a HAL scalar or list field."""
    if isinstance(value, str):
        stripped = _strip_markup(value)
        return stripped
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str) and item.strip():
                return _strip_markup(item)
    return None


def _parse_hal_doc(
    doc: Mapping[str, object],
    http_status: int,
) -> AcademicWorkRecord:
    """Parse a single HAL Solr document into an `AcademicWorkRecord`."""
    title = _first_str(doc.get("title_s")) or _first_str(doc.get("en_title_s"))
    abstract = _first_str(doc.get("abstract_s")) or _first_str(doc.get("en_abstract_s"))

    raw_authors = doc.get("authFullName_s")
    authors: tuple[str, ...]
    if isinstance(raw_authors, list):
        authors = tuple(str(a).strip() for a in raw_authors if str(a).strip())
    elif isinstance(raw_authors, str) and raw_authors.strip():
        authors = (raw_authors.strip(),)
    else:
        authors = ()

    year: int | None = None
    for ykey in ("publicationDateY_i", "producedDateY_i"):
        val = doc.get(ykey)
        if isinstance(val, int):
            year = val
            break
        if isinstance(val, str) and val.isdigit():
            year = int(val)
            break

    hal_id = _first_str(doc.get("halId_s"))
    uri = _first_str(doc.get("uri_s")) or (f"https://hal.science/{hal_id}" if hal_id else None)
    norm_doi = normalize_doi(_first_str(doc.get("doiId_s")))
    journal_title = _first_str(doc.get("journalTitle_s"))
    venue = journal_title or "HAL Open Archive"
    doc_type = _first_str(doc.get("docType_s"))
    peer_flag = str(doc.get("peerReviewing_s", "")).strip()
    is_peer_reviewed = peer_flag == "1" and (doc_type or "").upper() in {"ART", "COMM", "COUV"}
    is_meta = _detect_meta_analysis_text(title, venue)

    return AcademicWorkRecord(
        source="hal",
        title=title,
        authors=authors,
        year=year,
        venue=venue,
        doi=norm_doi,
        url=uri,
        work_type=doc_type,
        is_peer_reviewed=is_peer_reviewed,
        is_meta_analysis=is_meta,
        abstract=abstract,
        http_status=http_status,
    )


# ---------------------------------------------------------------------------
# Anti-Hallucination CitationGate
# ---------------------------------------------------------------------------


class CitationGate:
    """Programmatic anti-hallucination validator for academic & institutional citations.

    Resolves DOIs via Crossref with automatic OpenAlex fallback, searches OpenAlex and
    HAL repositories, validates live institutional URLs with redirect and HTML title/body
    extraction, queries Wayback Machine snapshots, checks excerpt token overlap against
    externally resolved text, and enforces both the 4-Tier Evidence Pyramid and the
    Tier-4-cannot-override-Tiers-1-2 consensus rule (D09, D14, D16).

    Can be used as an async context manager (`async with CitationGate() as gate:`) for
    connection pooling, directly via `await gate.verify_citation(...)`, or through the
    `*_sync` convenience wrappers.
    """

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        timeout: float = 15.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.25,
        user_agent: str | None = None,
        mailto: str | None = None,
        openalex_api_key: str | None = None,
        min_passage_overlap: float = 0.25,
        auto_attach_tier4_disclosure: bool = True,
        enable_cellar_fallback: bool = True,
    ) -> None:
        """Initialize the CitationGate HTTP configuration and verification thresholds.

        Args:
            client: Optional externally managed `httpx.AsyncClient`.
            timeout: Per-request HTTP timeout in seconds.
            max_retries: Number of retries for transient network errors or 429/5xx codes.
            retry_backoff_seconds: Base exponential backoff delay between retries.
            user_agent: Polite HTTP `User-Agent` header value.
            mailto: Optional contact email sent to Crossref/OpenAlex polite pools.
            openalex_api_key: Optional free OpenAlex API key for dedicated daily budget.
            min_passage_overlap: Minimum overlap score in `[0, 1]` required when an
                excerpt is checked against externally resolved text.
            auto_attach_tier4_disclosure: When `True`, known Tier 4 think tanks missing
                an explicit `orientation_disclosure` receive the canonical bilingual
                disclosure from `TIER_4_ORIENTATION_DISCLOSURES`. Unknown Tier 4 sources
                without disclosure are always rejected.
            enable_cellar_fallback: When `True` (default), EUR-Lex CELEX URLs that fail
                direct HTTP verification with WAF/challenge or bot-block responses
                (`202`, `403`, `429`, `5xx`, or WAF challenge HTML) fall back to the
                official EU Publications Office CELLAR REST/RDF API
                (`https://publications.europa.eu/resource/celex/<CELEX_ID>`).
        """
        if timeout <= 0:
            raise ValueError(f"timeout must be > 0, got {timeout}")
        if max_retries < 0:
            raise ValueError(f"max_retries must be >= 0, got {max_retries}")
        if not (0.0 <= min_passage_overlap <= 1.0):
            raise ValueError(
                f"min_passage_overlap must be within [0, 1], got {min_passage_overlap}"
            )

        self._external_client = client
        self._managed_client: httpx.AsyncClient | None = None
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self.mailto = mailto.strip() if mailto else None
        self.openalex_api_key = openalex_api_key.strip() if openalex_api_key else None
        if user_agent is not None:
            self.user_agent = user_agent
        elif self.mailto:
            self.user_agent = f"{DEFAULT_USER_AGENT} (mailto:{self.mailto})"
        else:
            self.user_agent = DEFAULT_USER_AGENT
        self.min_passage_overlap = min_passage_overlap
        self.auto_attach_tier4_disclosure = auto_attach_tier4_disclosure
        self.enable_cellar_fallback = enable_cellar_fallback

    def _build_client(self) -> httpx.AsyncClient:
        """Create a configured `httpx.AsyncClient` with polite headers and timeouts."""
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self.timeout),
            follow_redirects=True,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
            },
        )

    async def __aenter__(self) -> CitationGate:
        if self._external_client is None and self._managed_client is None:
            self._managed_client = self._build_client()
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        """Close the internally managed `httpx.AsyncClient`, if one was opened."""
        if self._managed_client is not None:
            await self._managed_client.aclose()
            self._managed_client = None

    @asynccontextmanager
    async def _http_client(self):
        """Yield an active `httpx.AsyncClient`, creating an ephemeral one if needed."""
        if self._external_client is not None:
            yield self._external_client
            return
        if self._managed_client is not None:
            yield self._managed_client
            return
        async with self._build_client() as ephemeral:
            yield ephemeral

    async def _get_with_retry(
        self,
        url: str,
        *,
        params: Mapping[str, str | int] | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        """Execute an HTTP GET request with bounded exponential backoff on transient failures."""
        last_exc: Exception | None = None
        async with self._http_client() as client:
            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.get(url, params=params, headers=headers)
                    if (
                        response.status_code in RETRYABLE_HTTP_STATUS_CODES
                        and attempt < self.max_retries
                    ):
                        await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                        continue
                    return response
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_exc = exc
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                        continue
                    raise
        assert last_exc is not None  # pragma: no cover
        raise last_exc

    async def _get_bounded_with_retry(
        self,
        url: str,
        *,
        headers: Mapping[str, str] | None = None,
        max_bytes: int = MAX_CELLAR_READ_BYTES,
    ) -> tuple[httpx.Response, bytes]:
        """Execute a bounded-read HTTP GET request with redirects and exponential backoff.

        Prevents very large EU Publications Office CELLAR manifestations (some Commission
        XHTML communications exceed tens of megabytes with embedded graphics) from
        exhausting memory or per-request timeouts while preserving full headers and
        opening legal text/metadata.
        """
        last_exc: Exception | None = None
        async with self._http_client() as client:
            for attempt in range(self.max_retries + 1):
                try:
                    async with client.stream(
                        "GET",
                        url,
                        headers=headers,
                        follow_redirects=True,
                    ) as response:
                        if (
                            response.status_code in RETRYABLE_HTTP_STATUS_CODES
                            and attempt < self.max_retries
                        ):
                            await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                            continue
                        buf = bytearray()
                        async for chunk in response.aiter_bytes():
                            remaining = max_bytes - len(buf)
                            if remaining <= 0:
                                break
                            buf.extend(chunk[:remaining])
                            if len(buf) >= max_bytes:
                                break
                        return response, bytes(buf)
                except (httpx.TimeoutException, httpx.NetworkError) as exc:
                    last_exc = exc
                    if attempt < self.max_retries:
                        await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                        continue
                    raise
        assert last_exc is not None  # pragma: no cover
        raise last_exc

    # -----------------------------------------------------------------------
    # External academic & archival API methods (async)
    # -----------------------------------------------------------------------

    async def resolve_doi_crossref(self, doi: str) -> AcademicWorkRecord | None:
        """Resolve a DOI against the Crossref REST API (`https://api.crossref.org/works/{doi}`).

        Args:
            doi: Raw or normalized DOI string.

        Returns:
            Parsed `AcademicWorkRecord` on HTTP 200, or `None` if invalid, 404, or unreachable.
        """
        norm_doi = normalize_doi(doi)
        if norm_doi is None:
            return None
        encoded = quote(norm_doi, safe="/")
        url = f"{CROSSREF_WORKS_API}/{encoded}"
        params = {"mailto": self.mailto} if self.mailto else None
        try:
            response = await self._get_with_retry(
                url,
                params=params,
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError:
            return None

        if response.status_code != 200:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        if not isinstance(payload, Mapping):
            return None
        return _parse_crossref_work(payload, response.status_code)

    async def resolve_doi_openalex(self, doi: str) -> AcademicWorkRecord | None:
        """Resolve a DOI via OpenAlex (`https://api.openalex.org/works/https://doi.org/{doi}`).

        Args:
            doi: Raw or normalized DOI string.

        Returns:
            Parsed `AcademicWorkRecord` on HTTP 200, or `None` if invalid, 404, or unreachable.
        """
        norm_doi = normalize_doi(doi)
        if norm_doi is None:
            return None
        encoded = quote(norm_doi, safe="/")
        url = f"{OPENALEX_WORKS_API}/https://doi.org/{encoded}"
        params: dict[str, str | int] = {}
        if self.mailto:
            params["mailto"] = self.mailto
        if self.openalex_api_key:
            params["api_key"] = self.openalex_api_key
        try:
            response = await self._get_with_retry(
                url,
                params=params or None,
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError:
            return None

        if response.status_code != 200:
            return None
        try:
            payload = response.json()
        except ValueError:
            return None
        if not isinstance(payload, Mapping):
            return None
        return _parse_openalex_work(payload, response.status_code)

    async def search_openalex(
        self,
        query: str,
        limit: int = 10,
    ) -> list[AcademicWorkRecord]:
        """Search OpenAlex works by free-text query for grounded evidence retrieval.

        Args:
            query: Search string (French or English).
            limit: Maximum number of records to return (clamped to `[1, 50]`).

        Returns:
            List of parsed `AcademicWorkRecord` matches (empty list on error/no hits).
        """
        cleaned = query.strip()
        if not cleaned:
            return []
        capped = max(1, min(limit, 50))
        params: dict[str, str | int] = {"search": cleaned, "per-page": capped}
        if self.mailto:
            params["mailto"] = self.mailto
        if self.openalex_api_key:
            params["api_key"] = self.openalex_api_key
        try:
            response = await self._get_with_retry(
                OPENALEX_WORKS_API,
                params=params,
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError:
            return []

        if response.status_code != 200:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        if not isinstance(payload, Mapping):
            return []
        results = payload.get("results")
        if not isinstance(results, list):
            return []

        records: list[AcademicWorkRecord] = []
        for item in results:
            if isinstance(item, Mapping):
                parsed = _parse_openalex_work(item, response.status_code)
                if parsed is not None:
                    records.append(parsed)
        return records

    async def search_hal(
        self,
        query: str,
        limit: int = 10,
    ) -> list[AcademicWorkRecord]:
        """Search the French HAL open archive (`https://api.archives-ouvertes.fr/search/`).

        Args:
            query: Search query string.
            limit: Maximum number of HAL records to return (clamped to `[1, 50]`).

        Returns:
            List of parsed `AcademicWorkRecord` entries from HAL.
        """
        cleaned = query.strip()
        if not cleaned:
            return []
        capped = max(1, min(limit, 50))
        params: dict[str, str | int] = {
            "q": cleaned,
            "rows": capped,
            "wt": "json",
            "fl": (
                "halId_s,title_s,en_title_s,authFullName_s,producedDateY_i,"
                "publicationDateY_i,doiId_s,uri_s,journalTitle_s,docType_s,"
                "peerReviewing_s,abstract_s,en_abstract_s"
            ),
        }
        try:
            response = await self._get_with_retry(
                HAL_SEARCH_API,
                params=params,
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError:
            return []

        if response.status_code != 200:
            return []
        try:
            payload = response.json()
        except ValueError:
            return []
        if not isinstance(payload, Mapping):
            return []
        resp_block = payload.get("response")
        if not isinstance(resp_block, Mapping):
            return []
        docs = resp_block.get("docs")
        if not isinstance(docs, list):
            return []

        return [
            _parse_hal_doc(doc, response.status_code)
            for doc in docs
            if isinstance(doc, Mapping)
        ]

    async def _resolve_eurlex_cellar(
        self,
        celex_id: str,
        *,
        original_url: str,
        direct_http_status: int | None,
    ) -> UrlResolutionResult:
        """Verify an EUR-Lex CELEX document via the official EU Publications Office CELLAR API.

        Used strictly as an authenticated-source fallback when `eur-lex.europa.eu` blocks
        direct automated retrieval with AWS WAF `202 Accepted`, `403`, `429`, or challenge
        pages. Preserves `original_url` as `final_url` and requires HTTP `200 OK` with real
        non-empty legal/RDF/HTML/XML content (never passing 404s, errors, or empty pages).
        """
        cellar_url = build_cellar_celex_url(celex_id)
        request_headers = {
            "User-Agent": self.user_agent,
            "Accept": CELLAR_ACCEPT_HEADER,
            "Accept-Language": _extract_eurlex_accept_language(original_url),
        }
        try:
            response, raw_bytes = await self._get_bounded_with_retry(
                cellar_url,
                headers=request_headers,
                max_bytes=MAX_CELLAR_READ_BYTES,
            )
        except httpx.HTTPError as exc:
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=direct_http_status,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback failed ({type(exc).__name__}: {exc})"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=None,
                direct_http_status=direct_http_status,
            )

        content_type = response.headers.get("content-type", "")
        lower_ct = content_type.lower()
        if response.status_code != 200:
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=response.status_code,
                content_type=content_type or None,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback returned HTTP {response.status_code} for CELEX:{celex_id}"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=response.status_code,
                direct_http_status=direct_http_status,
            )

        if not raw_bytes or not raw_bytes.strip():
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=response.status_code,
                content_type=content_type or None,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback returned empty body for CELEX:{celex_id}"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=response.status_code,
                direct_http_status=direct_http_status,
            )

        is_pdf = "application/pdf" in lower_ct or raw_bytes[:5] == b"%PDF-"
        encoding = response.encoding or "utf-8"
        decoded_text = "" if is_pdf else raw_bytes.decode(encoding, errors="replace")

        if not is_pdf and _is_waf_challenge_response(
            response.status_code, response.headers, decoded_text
        ):
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=response.status_code,
                content_type=content_type or None,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback returned WAF/bot challenge for CELEX:{celex_id}"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=response.status_code,
                direct_http_status=direct_http_status,
            )

        stripped_text = decoded_text.strip()
        if not is_pdf:
            lower_sample = stripped_text[:2048].lower()
            if len(stripped_text) < 1024 and any(
                marker in lower_sample for marker in _CELLAR_ERROR_MARKERS
            ):
                return UrlResolutionResult(
                    ok=False,
                    requested_url=original_url,
                    final_url=original_url,
                    status_code=response.status_code,
                    content_type=content_type or None,
                    error=(
                        f"Direct EUR-Lex HTTP {direct_http_status}; "
                        f"CELLAR fallback returned error/not-found content for CELEX:{celex_id}"
                    ),
                    verification_source="eurlex_cellar",
                    cellar_fallback_used=True,
                    cellar_celex_id=celex_id,
                    cellar_url=cellar_url,
                    cellar_http_status=response.status_code,
                    direct_http_status=direct_http_status,
                )

        title: str | None = None
        text_snippet: str | None = None
        if is_pdf:
            pass
        elif "rdf" in lower_ct or "<rdf:rdf" in stripped_text[:1024].lower():
            title, text_snippet = _extract_xml_or_rdf_metadata(stripped_text)
        elif "html" in lower_ct or "<html" in stripped_text[:1024].lower():
            parser = _HtmlMetadataExtractor()
            parser.feed(stripped_text[:MAX_CELLAR_READ_BYTES])
            parser.close()
            title = parser.title
            text_snippet = parser.text_snippet
            # Official Journal CELLAR XHTML often puts Formex filenames (e.g.
            # `L_202401747FR.000101.fmx.xml`) in `<title>`; promote opening text when available.
            if title and _CELLAR_FILENAME_TITLE_RE.match(title) and text_snippet:
                title = text_snippet[:180].strip()
        elif "xml" in lower_ct or stripped_text.startswith("<?xml"):
            title, text_snippet = _extract_xml_or_rdf_metadata(stripped_text)
        elif lower_ct.startswith("text/") or "json" in lower_ct:
            cleaned = " ".join(stripped_text.split())
            text_snippet = cleaned[:MAX_HTML_SNIPPET_CHARS] or None
        else:
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=response.status_code,
                content_type=content_type or None,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback returned unrecognized content-type {content_type!r}"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=response.status_code,
                direct_http_status=direct_http_status,
            )

        if not is_pdf and not title and not text_snippet:
            return UrlResolutionResult(
                ok=False,
                requested_url=original_url,
                final_url=original_url,
                status_code=response.status_code,
                content_type=content_type or None,
                error=(
                    f"Direct EUR-Lex HTTP {direct_http_status}; "
                    f"CELLAR fallback returned no extractable legal content for CELEX:{celex_id}"
                ),
                verification_source="eurlex_cellar",
                cellar_fallback_used=True,
                cellar_celex_id=celex_id,
                cellar_url=cellar_url,
                cellar_http_status=response.status_code,
                direct_http_status=direct_http_status,
            )

        fallback_note = (
            f"Verified via EU Publications Office CELLAR API fallback "
            f"(celex_id={celex_id}, fallback_url={cellar_url}, "
            f"cellar_http_status={response.status_code}, "
            f"direct_http_status={direct_http_status})"
        )
        return UrlResolutionResult(
            ok=True,
            requested_url=original_url,
            final_url=original_url,
            status_code=response.status_code,
            content_type=content_type or None,
            title=title,
            text_snippet=text_snippet,
            verification_source="eurlex_cellar",
            cellar_fallback_used=True,
            cellar_celex_id=celex_id,
            cellar_url=cellar_url,
            cellar_http_status=response.status_code,
            direct_http_status=direct_http_status,
            fallback_note=fallback_note,
        )

    async def resolve_url(
        self,
        url: str,
        *,
        enable_cellar_fallback: bool | None = None,
    ) -> UrlResolutionResult:
        """Check live HTTP reachability, redirect destination, and HTML title/body text.

        When `enable_cellar_fallback` is active (default `True` via `CitationGate`) and a
        canonical `eur-lex.europa.eu` CELEX URL fails direct retrieval due to WAF/bot
        challenge or non-200 status (`202`, `403`, `429`, `5xx`, or WAF challenge HTML),
        automatically verifies the document against the official EU Publications Office
        CELLAR REST/RDF API (`https://publications.europa.eu/resource/celex/<CELEX_ID>`)
        while preserving the original canonical `eur-lex.europa.eu` URL.

        Args:
            url: Target institutional or publication URL.
            enable_cellar_fallback: Optional per-call override for EUR-Lex CELLAR fallback.

        Returns:
            `UrlResolutionResult` capturing status code, final redirected URL, HTML
            title, extracted visible text snippet, CELLAR fallback metadata, and any error.
        """
        use_cellar = (
            self.enable_cellar_fallback
            if enable_cellar_fallback is None
            else enable_cellar_fallback
        )
        celex_id = extract_eurlex_celex_id(url)

        try:
            response = await self._get_with_retry(url)
        except httpx.HTTPError as exc:
            return UrlResolutionResult(
                ok=False,
                requested_url=url,
                error=f"{type(exc).__name__}: {exc}",
            )

        final_url = str(response.url)
        if celex_id is None:
            celex_id = extract_eurlex_celex_id(final_url)

        content_type = response.headers.get("content-type", "")
        lower_ct = content_type.lower()
        status_code = response.status_code

        waf_sample = ""
        if status_code == 200 and (
            not lower_ct
            or "html" in lower_ct
            or "xml" in lower_ct
            or lower_ct.startswith("text/")
        ):
            waf_sample = response.text[:8192]
        is_waf = _is_waf_challenge_response(status_code, response.headers, waf_sample)
        ok = status_code in {200, 203, 206} and not is_waf

        if not ok:
            if (
                use_cellar
                and celex_id is not None
                and (is_waf or status_code in CELLAR_FALLBACK_TRIGGER_STATUS_CODES)
            ):
                return await self._resolve_eurlex_cellar(
                    celex_id,
                    original_url=url,
                    direct_http_status=status_code,
                )
            error_msg = (
                f"HTTP {status_code} (WAF/bot challenge)" if is_waf else f"HTTP {status_code}"
            )
            return UrlResolutionResult(
                ok=False,
                requested_url=url,
                final_url=final_url,
                status_code=status_code,
                content_type=content_type or None,
                error=error_msg,
                direct_http_status=status_code,
            )

        title: str | None = None
        text_snippet: str | None = None
        if "html" in lower_ct or "xml" in lower_ct or (
            not lower_ct and "<html" in response.text[:512].lower()
        ):
            parser = _HtmlMetadataExtractor()
            parser.feed(response.text[:500_000])
            parser.close()
            title = parser.title
            text_snippet = parser.text_snippet
        elif lower_ct.startswith("text/plain"):
            cleaned = " ".join(response.text.split())
            text_snippet = cleaned[:MAX_HTML_SNIPPET_CHARS] or None

        return UrlResolutionResult(
            ok=True,
            requested_url=url,
            final_url=final_url,
            status_code=status_code,
            content_type=content_type or None,
            title=title,
            text_snippet=text_snippet,
            verification_source="http",
            direct_http_status=status_code,
        )

    async def check_wayback_snapshot(self, url: str) -> WaybackSnapshot:
        """Query the Wayback Machine availability API for an archived snapshot (D16).

        Args:
            url: Source URL to check on `archive.org`.

        Returns:
            `WaybackSnapshot` indicating whether a closest snapshot exists and its URL.
        """
        try:
            response = await self._get_with_retry(
                WAYBACK_AVAILABILITY_API,
                params={"url": url},
                headers={"Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            return WaybackSnapshot(
                available=False,
                error=f"{type(exc).__name__}: {exc}",
            )

        if response.status_code != 200:
            return WaybackSnapshot(
                available=False,
                error=f"HTTP {response.status_code}",
            )
        try:
            payload = response.json()
        except ValueError:
            return WaybackSnapshot(available=False, error="Invalid JSON from Wayback API")

        if not isinstance(payload, Mapping):
            return WaybackSnapshot(available=False, error="Unexpected Wayback payload")

        snapshots = payload.get("archived_snapshots")
        if not isinstance(snapshots, Mapping):
            return WaybackSnapshot(available=False)
        closest = snapshots.get("closest")
        if not isinstance(closest, Mapping):
            return WaybackSnapshot(available=False)

        available = bool(closest.get("available")) and isinstance(closest.get("url"), str)
        if not available:
            return WaybackSnapshot(available=False)

        return WaybackSnapshot(
            available=True,
            archive_url=str(closest["url"]),
            timestamp=str(closest["timestamp"]) if closest.get("timestamp") else None,
            status=str(closest["status"]) if closest.get("status") else None,
        )

    # -----------------------------------------------------------------------
    # Core citation verification & claim-level consensus gating (async)
    # -----------------------------------------------------------------------

    async def verify_citation(
        self,
        citation: Citation,
        *,
        check_archive: bool = False,
        enable_cellar_fallback: bool | None = None,
    ) -> CitationVerificationResult:
        """Verify a single `Citation` against live bibliographic/institutional sources.

        Verification pipeline:
        1. Normalizes any DOI; rejects malformed DOIs immediately.
        2. Resolves DOIs via Crossref first, falling back to OpenAlex on miss/404.
           Resolves DOI-free institutional citations via live HTTP GET with redirects
           (plus optional EU Publications Office CELLAR API fallback for EUR-Lex CELEX
           URLs encountering WAF/bot-challenge responses).
        3. Classifies the citation deterministically on the 4-Tier Evidence Pyramid.
        4. When `citation.excerpt` is provided and remote text/title is available,
           enforces passage/title token overlap to catch hallucinated quotes or spoofed DOIs.
        5. Enforces mandatory bilingual `orientation_disclosure` for Tier 4 sources
           (attaching registered defaults when `auto_attach_tier4_disclosure=True`, and
           rejecting unlabeled unknown Tier 4 sources).
        6. Optionally queries the Wayback Machine for an archival snapshot URL.

        Args:
            citation: Candidate `Citation` model to verify.
            check_archive: If `True`, queries `archive.org` when `archive_url` is unset.
            enable_cellar_fallback: Optional per-call override for EUR-Lex CELLAR fallback.

        Returns:
            `CitationVerificationResult` containing verification status, reasons,
            normalized metadata, and `verified_citation` on success.
        """
        now = datetime.now(UTC)
        rejection_reasons: list[str] = []
        warnings: list[str] = []
        notes: list[str] = []
        cellar_fallback_used = False
        cellar_celex_id: str | None = None
        cellar_url: str | None = None
        cellar_http_status: int | None = None

        raw_url = str(citation.url)
        norm_doi: str | None = None
        if citation.doi is not None:
            norm_doi = normalize_doi(citation.doi)
            if norm_doi is None:
                classified = classify_evidence_tier(
                    url=raw_url,
                    doi=None,
                    venue_or_institution=citation.venue_or_institution,
                )
                return CitationVerificationResult(
                    citation_id=citation.id,
                    verified=False,
                    normalized_doi=None,
                    resolved_url=raw_url,
                    classified_tier=classified,
                    tier_reclassified=classified != citation.tier,
                    rejection_reasons=[f"Malformed DOI: {citation.doi!r}"],
                    verified_at=now,
                )

        resolved_url: str = raw_url
        resolved_title: str | None = None
        verification_source: str | None = None
        http_status: int | None = None
        remote_texts: list[str] = []
        effective_venue = citation.venue_or_institution
        is_peer_reviewed = False
        is_meta_analysis = False
        crossref_missing_abstract = False

        # --- Step 1: External DOI or URL resolution ---
        if norm_doi is not None:
            work = await self.resolve_doi_crossref(norm_doi)
            if work is None:
                work = await self.resolve_doi_openalex(norm_doi)

            if work is None:
                classified = classify_evidence_tier(
                    url=raw_url,
                    doi=norm_doi,
                    venue_or_institution=citation.venue_or_institution,
                )
                return CitationVerificationResult(
                    citation_id=citation.id,
                    verified=False,
                    normalized_doi=norm_doi,
                    resolved_url=raw_url,
                    classified_tier=classified,
                    tier_reclassified=classified != citation.tier,
                    rejection_reasons=[
                        f"DOI '{norm_doi}' failed resolution on both Crossref and OpenAlex"
                    ],
                    verified_at=now,
                )

            verification_source = work.source
            http_status = work.http_status or 200
            resolved_title = work.title
            resolved_url = work.url or raw_url
            if work.venue:
                effective_venue = work.venue
            is_peer_reviewed = work.is_peer_reviewed
            is_meta_analysis = work.is_peer_reviewed and (
                work.is_meta_analysis
                or _detect_meta_analysis_text(citation.title, work.title, work.venue)
            )
            if work.title:
                remote_texts.append(work.title)
            if work.abstract:
                remote_texts.append(work.abstract)
            elif work.source == "crossref":
                crossref_missing_abstract = True
        else:
            url_res = await self.resolve_url(
                raw_url,
                enable_cellar_fallback=enable_cellar_fallback,
            )
            http_status = url_res.status_code
            resolved_url = (
                raw_url if url_res.cellar_fallback_used else (url_res.final_url or raw_url)
            )
            resolved_title = url_res.title
            cellar_fallback_used = url_res.cellar_fallback_used
            cellar_celex_id = url_res.cellar_celex_id
            cellar_url = url_res.cellar_url
            cellar_http_status = url_res.cellar_http_status
            if not url_res.ok:
                classified = classify_evidence_tier(
                    url=resolved_url,
                    doi=None,
                    venue_or_institution=citation.venue_or_institution,
                )
                return CitationVerificationResult(
                    citation_id=citation.id,
                    verified=False,
                    normalized_doi=None,
                    resolved_url=resolved_url,
                    http_status=http_status,
                    classified_tier=classified,
                    tier_reclassified=classified != citation.tier,
                    cellar_fallback_used=cellar_fallback_used,
                    cellar_celex_id=cellar_celex_id,
                    cellar_url=cellar_url,
                    cellar_http_status=cellar_http_status,
                    rejection_reasons=[
                        f"URL resolution failed for '{raw_url}' ({url_res.error or 'unreachable'})"
                    ],
                    verified_at=now,
                )
            verification_source = url_res.verification_source
            if url_res.fallback_note:
                notes.append(url_res.fallback_note)
            # Only infer Tier 1 from page title on non-Tier-4 institutional/academic hosts;
            # think-tank commentary or arbitrary blogs titled "meta-analysis" stay Tier 4.
            base_tier = classify_evidence_tier(
                url=resolved_url,
                doi=None,
                venue_or_institution=effective_venue,
            )
            is_meta_analysis = (
                base_tier <= EvidenceTier.TIER_2
                and _detect_meta_analysis_text(url_res.title, citation.title)
            )
            if url_res.title:
                remote_texts.append(url_res.title)
            if url_res.text_snippet:
                remote_texts.append(url_res.text_snippet)

        # --- Step 2: Deterministic 4-Tier Evidence Pyramid classification ---
        classified_tier = classify_evidence_tier(
            url=resolved_url,
            doi=norm_doi,
            venue_or_institution=effective_venue,
            is_meta_analysis=is_meta_analysis,
            is_peer_reviewed=is_peer_reviewed,
        )
        # Also honor input URL domain if DOI resolved to a generic doi.org redirect URL.
        if classified_tier == EvidenceTier.TIER_4 and raw_url != resolved_url:
            alt_tier = classify_evidence_tier(
                url=raw_url,
                doi=norm_doi,
                venue_or_institution=citation.venue_or_institution,
                is_meta_analysis=is_meta_analysis,
                is_peer_reviewed=is_peer_reviewed,
            )
            if alt_tier < classified_tier:
                classified_tier = alt_tier

        tier_reclassified = classified_tier != citation.tier
        if tier_reclassified:
            warnings.append(
                f"Citation tier reclassified deterministically from "
                f"Tier {int(citation.tier)} to Tier {int(classified_tier)}"
            )

        # --- Step 3: Passage / title token overlap verification ---
        passage_overlap_score: float | None = None
        passage_verified: bool | None = None
        if citation.excerpt is not None:
            if remote_texts:
                overlap_score, shared_count = compute_passage_overlap(
                    citation.excerpt, remote_texts
                )
                excerpt_token_count = len(_tokenize_content(citation.excerpt))
                ref_token_count = len(_tokenize_content(" ".join(remote_texts)))
                min_tokens = min(excerpt_token_count, ref_token_count)
                min_shared_required = 2 if min_tokens >= 2 else 1

                passage_overlap_score = overlap_score
                passage_verified = (
                    overlap_score >= self.min_passage_overlap
                    and shared_count >= min_shared_required
                )
                if not passage_verified and crossref_missing_abstract and norm_doi is not None:
                    oa_work = await self.resolve_doi_openalex(norm_doi)
                    if oa_work is not None:
                        added_oa_text = False
                        if oa_work.title and oa_work.title not in remote_texts:
                            remote_texts.append(oa_work.title)
                            added_oa_text = True
                        if oa_work.abstract:
                            remote_texts.append(oa_work.abstract)
                            added_oa_text = True
                        if added_oa_text:
                            overlap_score, shared_count = compute_passage_overlap(
                                citation.excerpt, remote_texts
                            )
                            ref_token_count = len(_tokenize_content(" ".join(remote_texts)))
                            min_tokens = min(excerpt_token_count, ref_token_count)
                            min_shared_required = 2 if min_tokens >= 2 else 1
                            passage_overlap_score = overlap_score
                            passage_verified = (
                                overlap_score >= self.min_passage_overlap
                                and shared_count >= min_shared_required
                            )
                            if passage_verified:
                                verification_source = "crossref+openalex"
                if not passage_verified:
                    rejection_reasons.append(
                        f"Excerpt failed passage/title overlap verification "
                        f"(score={overlap_score:.2f}, shared_tokens={shared_count}, "
                        f"threshold={self.min_passage_overlap:.2f})"
                    )
            else:
                warnings.append(
                    "No remote text/title extracted to verify citation excerpt overlap"
                )
        elif resolved_title:
            title_overlap, _ = compute_passage_overlap(citation.title, [resolved_title])
            if title_overlap == 0.0 and cellar_fallback_used and remote_texts:
                title_overlap, _ = compute_passage_overlap(citation.title, remote_texts)
            if title_overlap == 0.0:
                warnings.append(
                    f"Citation title has zero token overlap with resolved title "
                    f"({resolved_title!r}); verify citation alignment"
                )

        # --- Step 4: Tier 4 bilingual orientation disclosure enforcement ---
        effective_disclosure = citation.orientation_disclosure
        orientation_disclosure_attached = False
        if classified_tier == EvidenceTier.TIER_4 and effective_disclosure is None:
            registered_disclosure = get_tier_4_orientation_disclosure(
                url=resolved_url,
                venue_or_institution=effective_venue,
            ) or get_tier_4_orientation_disclosure(
                url=raw_url,
                venue_or_institution=citation.venue_or_institution,
            )
            if registered_disclosure is not None and self.auto_attach_tier4_disclosure:
                effective_disclosure = registered_disclosure
                orientation_disclosure_attached = True
                warnings.append(
                    "Attached default bilingual Tier 4 orientation disclosure from registry"
                )
            else:
                rejection_reasons.append(
                    "Tier 4 citation requires an explicit bilingual orientation_disclosure"
                )

        # --- Step 5: Optional Wayback Machine archival snapshot lookup (D16) ---
        archive_url_str: str | None = (
            str(citation.archive_url) if citation.archive_url is not None else None
        )
        if check_archive and archive_url_str is None and not rejection_reasons:
            snapshot = await self.check_wayback_snapshot(resolved_url)
            if snapshot.available and snapshot.archive_url:
                archive_url_str = snapshot.archive_url
            else:
                warnings.append("No Wayback Machine snapshot available for source URL")

        verified = len(rejection_reasons) == 0
        verified_citation: Citation | None = None
        if verified:
            update_payload: dict[str, object] = {
                "doi": norm_doi,
                "tier": classified_tier,
                "verified_at": now,
                "verification_source": verification_source,
                "orientation_disclosure": effective_disclosure,
            }
            if archive_url_str is not None:
                update_payload["archive_url"] = archive_url_str
            merged_data = citation.model_dump()
            merged_data.update(update_payload)
            verified_citation = Citation.model_validate(merged_data)

        return CitationVerificationResult(
            citation_id=citation.id,
            verified=verified,
            normalized_doi=norm_doi,
            resolved_url=resolved_url,
            archive_url=archive_url_str,
            verification_source=verification_source,
            http_status=http_status,
            resolved_title=resolved_title,
            classified_tier=classified_tier,
            tier_reclassified=tier_reclassified,
            passage_overlap_score=passage_overlap_score,
            passage_verified=passage_verified,
            orientation_disclosure_attached=orientation_disclosure_attached,
            rejection_reasons=rejection_reasons,
            warnings=warnings,
            notes=notes,
            cellar_fallback_used=cellar_fallback_used,
            cellar_celex_id=cellar_celex_id,
            cellar_url=cellar_url,
            cellar_http_status=cellar_http_status,
            verified_citation=verified_citation,
            verified_at=now,
        )

    async def gate_claim_citations(
        self,
        citations: Sequence[Citation],
        proposed_consensus: ConsensusStrength,
        *,
        check_archive: bool = False,
        enable_cellar_fallback: bool | None = None,
    ) -> tuple[list[Citation], list[CitationVerificationResult], ConsensusStrength]:
        """Verify all citations for a claim and enforce epistemic consensus gating rules.

        Enforces:
        1. Rejects any citation failing DOI/URL resolution, passage overlap, or Tier 4
           orientation disclosure requirements.
        2. Hard-downgrades consensus to `ConsensusStrength.INSUFFICIENT_DATA` whenever
           zero verified Tier 1–3 citations remain (including when only Tier 4 sources
           pass verification).
        3. Downgrades `ConsensusStrength.HIGH` to `ConsensusStrength.MODERATE` when zero
           verified Tier 1–2 citations remain (only Tier 3 verified), preserving the strict
           `schemas.Claim` invariant.
        4. Enforces the D09 rule that Tier 4 citations cannot alone override unanimous
           Tier 1–2 evidence: if all directional Tier 1–2 citations share one stance,
           zero Tier 1–3 citations hold the opposing stance, and only Tier 4 citations
           contradict them, a `CONTESTED` label is rejected in favor of `MODERATE` and
           explicit non-override warnings are logged on those Tier 4 results.

        Args:
            citations: Candidate citations attached to a claim evaluation.
            proposed_consensus: Consensus strength proposed prior to citation gating.
            check_archive: If `True`, queries Wayback Machine for unarchived URLs.

        Returns:
            Tuple `(verified_citations, verification_results, gated_consensus)`.
        """
        results: list[CitationVerificationResult] = []
        verified_pairs: list[tuple[Citation, CitationVerificationResult]] = []

        for citation in citations:
            result = await self.verify_citation(
                citation,
                check_archive=check_archive,
                enable_cellar_fallback=enable_cellar_fallback,
            )
            results.append(result)
            if result.verified and result.verified_citation is not None:
                verified_pairs.append((result.verified_citation, result))

        verified_citations = [cit for cit, _ in verified_pairs]
        tier_1_2 = [cit for cit in verified_citations if cit.tier <= EvidenceTier.TIER_2]
        tier_1_3 = [cit for cit in verified_citations if cit.tier <= EvidenceTier.TIER_3]

        # Rule 1: Zero verified Tier 1-3 citations -> mandatory INSUFFICIENT_DATA downgrade.
        if not tier_1_3:
            if proposed_consensus != ConsensusStrength.INSUFFICIENT_DATA:
                for _, res in verified_pairs:
                    res.warnings.append(
                        "Downgraded claim consensus to insufficient_data: "
                        "zero verified Tier 1–3 citations remain (D09/D14)"
                    )
            return verified_citations, results, ConsensusStrength.INSUFFICIENT_DATA

        gated_consensus = proposed_consensus

        # Rule 2: HIGH consensus requires at least one verified Tier 1 or Tier 2 citation.
        if gated_consensus == ConsensusStrength.HIGH and not tier_1_2:
            gated_consensus = ConsensusStrength.MODERATE
            for _, res in verified_pairs:
                res.warnings.append(
                    "Downgraded consensus from high to moderate: "
                    "no verified Tier 1–2 citation remains"
                )

        # Rule 3: Tier 4 cannot alone override unanimous Tier 1-2 evidence (D09).
        directional_t12 = {
            cit.stance for cit in tier_1_2 if cit.stance in {"supporting", "contradicting"}
        }
        if len(directional_t12) == 1:
            dominant_stance = next(iter(directional_t12))
            opposite_stance = (
                "contradicting" if dominant_stance == "supporting" else "supporting"
            )
            has_t13_opposition = any(
                cit.stance == opposite_stance for cit in tier_1_3
            )
            opposing_t4 = [
                res
                for cit, res in verified_pairs
                if cit.tier == EvidenceTier.TIER_4 and cit.stance == opposite_stance
            ]
            if opposing_t4 and not has_t13_opposition:
                for res in opposing_t4:
                    res.warnings.append(
                        "Tier 4 citation cannot alone override unanimous Tier 1–2 evidence (D09)"
                    )
                if gated_consensus == ConsensusStrength.CONTESTED:
                    gated_consensus = ConsensusStrength.MODERATE

        return verified_citations, results, gated_consensus

    # -----------------------------------------------------------------------
    # Synchronous convenience wrappers
    # -----------------------------------------------------------------------

    def _run_sync[T](self, coro: Coroutine[Any, Any, T]) -> T:
        """Run an async gate coroutine synchronously in a dedicated event loop."""
        return asyncio.run(coro)

    def resolve_doi_crossref_sync(self, doi: str) -> AcademicWorkRecord | None:
        """Synchronous wrapper for `resolve_doi_crossref`."""
        return self._run_sync(self.resolve_doi_crossref(doi))

    def resolve_doi_openalex_sync(self, doi: str) -> AcademicWorkRecord | None:
        """Synchronous wrapper for `resolve_doi_openalex`."""
        return self._run_sync(self.resolve_doi_openalex(doi))

    def search_openalex_sync(self, query: str, limit: int = 10) -> list[AcademicWorkRecord]:
        """Synchronous wrapper for `search_openalex`."""
        return self._run_sync(self.search_openalex(query, limit=limit))

    def search_hal_sync(self, query: str, limit: int = 10) -> list[AcademicWorkRecord]:
        """Synchronous wrapper for `search_hal`."""
        return self._run_sync(self.search_hal(query, limit=limit))

    def resolve_url_sync(
        self,
        url: str,
        *,
        enable_cellar_fallback: bool | None = None,
    ) -> UrlResolutionResult:
        """Synchronous wrapper for `resolve_url`."""
        return self._run_sync(
            self.resolve_url(url, enable_cellar_fallback=enable_cellar_fallback)
        )

    def check_wayback_snapshot_sync(self, url: str) -> WaybackSnapshot:
        """Synchronous wrapper for `check_wayback_snapshot`."""
        return self._run_sync(self.check_wayback_snapshot(url))

    def verify_citation_sync(
        self,
        citation: Citation,
        *,
        check_archive: bool = False,
        enable_cellar_fallback: bool | None = None,
    ) -> CitationVerificationResult:
        """Synchronous wrapper for `verify_citation`."""
        return self._run_sync(
            self.verify_citation(
                citation,
                check_archive=check_archive,
                enable_cellar_fallback=enable_cellar_fallback,
            )
        )

    def gate_claim_citations_sync(
        self,
        citations: Sequence[Citation],
        proposed_consensus: ConsensusStrength,
        *,
        check_archive: bool = False,
        enable_cellar_fallback: bool | None = None,
    ) -> tuple[list[Citation], list[CitationVerificationResult], ConsensusStrength]:
        """Synchronous wrapper for `gate_claim_citations`."""
        return self._run_sync(
            self.gate_claim_citations(
                citations,
                proposed_consensus,
                check_archive=check_archive,
                enable_cellar_fallback=enable_cellar_fallback,
            )
        )


__all__ = [
    "AcademicWorkRecord",
    "CELLAR_ACCEPT_HEADER",
    "CELLAR_CELEX_API",
    "CELLAR_FALLBACK_TRIGGER_STATUS_CODES",
    "CROSSREF_WORKS_API",
    "CitationGate",
    "CitationVerificationResult",
    "DEFAULT_USER_AGENT",
    "HAL_SEARCH_API",
    "MAX_CELLAR_READ_BYTES",
    "OFFICIAL_PUBLIC_HOST_SUFFIXES",
    "OFFICIAL_SUFFIX_POLITICAL_HOSTS",
    "OPENALEX_WORKS_API",
    "TIER_1_DOMAINS",
    "TIER_2_DOMAINS",
    "TIER_2_JOURNAL_DOMAINS",
    "TIER_2_PATH_PREFIXES",
    "TIER_3_MACRO_MODEL_DOMAINS",
    "TIER_3_PATH_PREFIXES",
    "TIER_3_PUBLIC_AGENCY_DOMAINS",
    "TIER_3_WORKING_PAPER_DOMAINS",
    "TIER_4_ORIENTATION_DISCLOSURES",
    "TIER_4_THINK_TANK_DOMAINS",
    "UrlResolutionResult",
    "WAYBACK_AVAILABILITY_API",
    "WaybackSnapshot",
    "build_cellar_celex_url",
    "classify_evidence_tier",
    "compute_passage_overlap",
    "extract_domain",
    "extract_eurlex_celex_id",
    "get_tier_4_orientation_disclosure",
    "normalize_doi",
    "reconstruct_openalex_abstract",
]
