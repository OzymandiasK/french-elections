"""Parliamentary & European Union voting record ingestion and consistency checks (D15).

Implements clients and parsers for French and European legislative open data sources:
- Assemblée nationale / Datan JSON (`parse_datan_votes`, `fetch_datan_votes`)
- NosDéputés JSON (`parse_nosdeputes_votes`, `fetch_nosdeputes_votes`)
- Sénat open data JSON (`parse_senat_votes`, `fetch_senat_votes`)
- European Parliament (`howtheyvote.eu` & EP Open Data API v2)

Also implements `compare_program_vs_votes` to evaluate "Stated Program vs. Voting Record"
consistency per policy domain (`aligned`, `contradicted`, `nuanced`, `no_vote_record`)
with structured discrepancy citations.
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
import xml.etree.ElementTree as ET
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from html import unescape
from typing import Any, Final, Literal

import httpx

from french_elections.schemas import PolicyDomain
from french_elections.typography import format_french_typography

Chamber = Literal["assemblee_nationale", "senat", "european_parliament"]
VotePosition = Literal["for", "against", "abstain", "absent", "non_voting"]
ConsistencyStatus = Literal["aligned", "contradicted", "nuanced", "no_vote_record"]

ASSEMBLEE_SCRUTINS_ZIP_URL: Final[str] = (
    "https://data.assemblee-nationale.fr/static/openData/repository/17/loi/scrutins/"
    "Scrutins.json.zip"
)
DATAN_BASE_URL: Final[str] = "https://datan.fr/api"
NOSDEPUTES_BASE_URL: Final[str] = "https://www.nosdeputes.fr"
NOSPARLEMENTAIRES_DATASET_URL: Final[str] = (
    "https://www.data.gouv.fr/api/1/datasets/"
    "votes-et-activite-des-parlementaires-francais-17e-legislature-nosparlementaires/"
)
SENAT_BASE_URL: Final[str] = "https://data.senat.fr"
SENAT_API_BASE_URL: Final[str] = "https://www.senat.fr/api-senat"
SENAT_WEB_BASE_URL: Final[str] = "https://www.senat.fr"
HOWTHEYVOTE_BASE_URL: Final[str] = "https://howtheyvote.eu/api"
EP_API_V2_BASE_URL: Final[str] = "https://data.europarl.europa.eu/api/v2"
DEFAULT_HTTP_TIMEOUT_SEC: Final[float] = 15.0

_FRENCH_MONTHS: Final[dict[str, int]] = {
    "janvier": 1,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "decembre": 12,
}

# Word-boundary regex patterns used as fallback when upstream parliamentary feeds
# omit an explicit PolicyDomain. Short acronyms/tokens require full word boundaries
# (`\b...\b`) so substrings like `plf` in `plfss`, `eu` in `milieu`/`enjeu`, `eau` in
# `bureau`/`nouveau`, `arme` in `alarmes`, or `isf` in `satisfaction` never false-match.
_DOMAIN_PATTERNS: Final[dict[PolicyDomain, tuple[re.Pattern[str], ...]]] = {
    PolicyDomain.BUDGET_DEBT: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bplf\b",
            r"\bplfr\b",
            r"\blois? de finances\b",
            r"\bbudget\w*",
            r"\bdette\w*",
            r"\bdeficit\w*",
            r"\bfinances publiques\b",
            r"\bcomptes publics\b",
            r"\bprogrammation des finances\b",
        )
    ),
    PolicyDomain.ECONOMY_TAX: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bimpot\w*",
            r"\bfiscal\w*",
            r"\btva\b",
            r"\bisf\b",
            r"\bretraite\w*",
            r"\bsmic\b",
            r"\bpouvoir d[' ]achat\b",
            r"\bsalaire\w*",
            r"\btravail\w*",
            r"\bemploi\w*",
            r"\bentreprise\w*",
            r"\bindustrie\w*",
            r"\btaxe\w*",
            r"\bcommerce\w*",
            r"\bagricultur\w*",
            r"\beconomic\w*",
            r"\btaxation\b",
        )
    ),
    PolicyDomain.ENERGY_CLIMATE: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bnucleaire\w*",
            r"\benergie\w*",
            r"\bclimat\w*",
            r"\brenouvelable\w*",
            r"\bcarbone\w*",
            r"\benvironnement\w*",
            r"\bbiodiversite\b",
            r"\bpesticide\w*",
            r"\beau\b",
            r"\beaux\b",
            r"\beolien\w*",
            r"\bsolaire\w*",
            r"\bdecarbonation\b",
            r"\bgreen deal\b",
            r"\bemissions?\b",
            r"\bclimate\b",
            r"\benergy\b",
        )
    ),
    PolicyDomain.IMMIGRATION: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bimmigration\b",
            r"\basile\b",
            r"\betranger\w*",
            r"\bfrontiere\w*",
            r"\boqtf\b",
            r"\bmigration\w*",
            r"\bschengen\b",
            r"\bnationalite\w*",
            r"\btitres? de sejour\b",
            r"\basylum\b",
            r"\bdroit du sol\b",
            r"\bretention administrative\b",
            r"\baccords? franco-algeriens?\b",
        )
    ),
    PolicyDomain.SECURITY_JUSTICE: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bsecurite\b(?!\s+sociale\b)",
            r"\bjustice\b",
            r"\bpolice\w*",
            r"\bgendarmerie\w*",
            r"\bpenal\w*",
            r"\bprison\w*",
            r"\bcriminalite\b",
            r"\bterroris\w*",
            r"\bnarcotrafic\w*",
            r"\bmagistrat\w*",
            r"\bdelinquance\b",
            r"\barmes?\b",
            r"\bsecurity\b",
            r"\bjuridiction\w*",
            r"\bcriminel\w*",
            r"\brecidive\b",
            r"\brenseignement\b",
            r"\bforces de l[' ]ordre\b",
            r"\bsurete\b",
        )
    ),
    PolicyDomain.EDUCATION: tuple(
        re.compile(pattern)
        for pattern in (
            r"\beducation\b",
            r"\becole\w*",
            r"\buniversite\w*",
            r"\benseignant\w*",
            r"\blycee\w*",
            r"\bcollege\w*",
            r"\bparcoursup\b",
            r"\brecherche\b",
            r"\bformation professionnelle\b",
            r"\bscolaire\w*",
            r"\benseignement\w*",
            r"\betudiant\w*",
            r"\beleves?\b",
        )
    ),
    PolicyDomain.HEALTH: tuple(
        re.compile(pattern)
        for pattern in (
            r"\bsante\b",
            r"\bhopita(?:l|ux)\b",
            r"\bplfss\b",
            r"\bsecurite sociale\b",
            r"\bassurance maladie\b",
            r"\bmedecin\w*",
            r"\bmedicament\w*",
            r"\bfin de vie\b",
            r"\bsoins?\b",
            r"\behpad\b",
            r"\bhealth\b",
            r"\baide a mourir\b",
            r"\bsoins? palliatifs?\b",
            r"\bmaladies?\b",
            r"\bdeserts? medicaux?\b",
        )
    ),
    PolicyDomain.EUROPE_FOREIGN: tuple(
        re.compile(pattern)
        for pattern in (
            r"\beurope\w*",
            r"\bunion europeenne\b",
            r"\bukraine\b",
            r"(?<!legitime\s)\bdefen[cs]e\b",
            r"\botan\b",
            r"\bdiplomatie\w*",
            r"\baffaires etrangeres\b",
            r"\btraite\w*",
            r"\bmercosur\b",
            r"\binternational\w*",
            r"\bforeign\b",
            r"\beu\b",
            r"\bue\b",
        )
    ),
}

_POSITION_MAP: Final[dict[str, VotePosition]] = {
    "pour": "for",
    "for": "for",
    "yes": "for",
    "oui": "for",
    "in_favor": "for",
    "in favour": "for",
    "favorable": "for",
    "adopt": "for",
    "1": "for",
    "+1": "for",
    "contre": "against",
    "against": "against",
    "no": "against",
    "non": "against",
    "defavorable": "against",
    "reject": "against",
    "-1": "against",
    "abstention": "abstain",
    "abstentions": "abstain",
    "abstain": "abstain",
    "abstenu": "abstain",
    "s'est abstenu": "abstain",
    "0": "abstain",
    "absent": "absent",
    "absente": "absent",
    "did_not_vote": "absent",
    "did not vote": "absent",
    "excused": "absent",
    "excuse": "absent",
    "non-votant": "non_voting",
    "non votant": "non_voting",
    "non_votant": "non_voting",
    "non_voting": "non_voting",
    "ne prend pas part au vote": "non_voting",
    "n'a pas pris part au vote": "non_voting",
}


def _strip_accents_lower(text: str) -> str:
    """Return lowercased ASCII-folded text for resilient French/English token matching."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(stripped.lower().split())


def normalize_vote_position(raw_position: str) -> VotePosition:
    """Normalize a French or English parliamentary vote position string.

    Args:
        raw_position: Upstream vote value (e.g. ``"pour"``, ``"CONTRE"``,
            ``"ABSTENTION"``, ``"DID_NOT_VOTE"``, ``"Ne prend pas part au vote"``).

    Returns:
        Canonical ``VotePosition`` literal.

    Raises:
        ValueError: If the vote position string is empty or unrecognized.
    """
    normalized = _strip_accents_lower(raw_position).replace("-", " ")
    if normalized in _POSITION_MAP:
        return _POSITION_MAP[normalized]
    dashed = normalized.replace(" ", "-")
    if dashed in _POSITION_MAP:
        return _POSITION_MAP[dashed]
    underscored = normalized.replace(" ", "_")
    if underscored in _POSITION_MAP:
        return _POSITION_MAP[underscored]
    raise ValueError(f"Unrecognized parliamentary vote position: {raw_position!r}")


def coerce_policy_domain(domain: PolicyDomain | str) -> PolicyDomain:
    """Convert a ``PolicyDomain`` enum or string slug into a canonical ``PolicyDomain``."""
    if isinstance(domain, PolicyDomain):
        return domain
    cleaned = domain.strip().lower()
    try:
        return PolicyDomain(cleaned)
    except ValueError as exc:
        raise ValueError(f"Unknown PolicyDomain: {domain!r}") from exc


def infer_policy_domain(
    text: str,
    explicit_domain: PolicyDomain | str | None = None,
    *,
    default: PolicyDomain = PolicyDomain.ECONOMY_TAX,
) -> PolicyDomain:
    """Resolve a bill's ``PolicyDomain`` from explicit metadata or title/theme keywords.

    Args:
        text: Bill title, summary, or committee labels.
        explicit_domain: Optional explicit domain override.
        default: Fallback domain if no keyword matches.

    Returns:
        Matched ``PolicyDomain`` enum value.
    """
    if explicit_domain is not None:
        return coerce_policy_domain(explicit_domain)

    folded = _strip_accents_lower(text)
    best_domain: PolicyDomain | None = None
    best_hits = 0
    for domain, patterns in _DOMAIN_PATTERNS.items():
        hits = sum(1 for pat in patterns if pat.search(folded))
        if hits > best_hits:
            best_hits = hits
            best_domain = domain
    return best_domain if best_domain is not None else default


def _parse_iso_date(raw: str | date | datetime) -> date:
    """Parse an ISO date or timestamp string into a ``datetime.date``."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    cleaned = raw.strip()
    if not cleaned:
        raise ValueError("Vote date string cannot be empty")
    if "T" in cleaned:
        cleaned = cleaned.split("T", 1)[0]
    elif " " in cleaned:
        cleaned = cleaned.split(" ", 1)[0]
    return date.fromisoformat(cleaned)


def _extract_localized_str(value: Any) -> str:
    """Extract a French-preferred string from a scalar or localized dict."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, Mapping):
        for key in ("fr", "FR", "en", "EN"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
            if isinstance(candidate, list) and candidate and isinstance(candidate[0], str):
                return candidate[0].strip()
        for val in value.values():
            if isinstance(val, str) and val.strip():
                return val.strip()
    return ""


@dataclass(frozen=True, slots=True)
class VoteRecord:
    """Normalized parliamentary or European Parliament roll-call vote record (D15).

    Attributes:
        vote_id: Stable identifier for the ballot/scrutin (e.g. ``"an-16-1234"``).
        chamber: Legislative chamber (``assemblee_nationale``, ``senat``,
            or ``european_parliament``).
        legislature_or_term: Legislature or parliamentary term label (e.g. ``"16"``, ``"EP10"``).
        vote_date: Date the roll-call vote occurred.
        bill_title: Official title or subject of the bill/amendment.
        domain: Canonical 8-domain ``PolicyDomain`` classification.
        candidate_id: Candidate slug matching ``schemas.Candidate.id``.
        member_name: Name of the MP/Senator/MEP as recorded by the assembly.
        position: Normalized roll-call position (``for``, ``against``, ``abstain``,
            ``absent``, ``non_voting``).
        source_url: Official parliamentary or open-data source URL for the scrutin.
        bill_polarity: Orientation of a ``"for"`` vote relative to the linked stance
            (``+1.0`` = voting ``"for"`` supports the stance direction; ``-1.0`` = voting
            ``"for"`` opposes it, e.g. a motion of rejection).
        summary: Optional brief contextual description of the vote.
        archive_url: Optional Wayback/archived snapshot URL.
        group_or_party: Optional parliamentary group acronym or name.
        topic_tags: Normalized lowercase tags for fine-grained topic matching within a domain.
    """

    vote_id: str
    chamber: Chamber
    legislature_or_term: str
    vote_date: date
    bill_title: str
    domain: PolicyDomain
    candidate_id: str
    member_name: str
    position: VotePosition
    source_url: str
    bill_polarity: float = 1.0
    summary: str | None = None
    archive_url: str | None = None
    group_or_party: str | None = None
    topic_tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.vote_id.strip():
            raise ValueError("vote_id must be non-empty")
        if not self.bill_title.strip():
            raise ValueError("bill_title must be non-empty")
        if not self.candidate_id.strip():
            raise ValueError("candidate_id must be non-empty")
        if not self.source_url.strip():
            raise ValueError("source_url must be non-empty")
        if isinstance(self.bill_polarity, bool) or not isinstance(
            self.bill_polarity, (int, float)
        ):
            raise TypeError(
                "bill_polarity must be a finite non-zero number, "
                f"got {type(self.bill_polarity).__name__}"
            )
        if not math.isfinite(self.bill_polarity) or self.bill_polarity == 0.0:
            raise ValueError(
                f"bill_polarity must be finite and non-zero (+1.0 or -1.0), "
                f"got {self.bill_polarity!r}"
            )

    def to_citation_dict(self) -> dict[str, Any]:
        """Serialize this vote record into a structured citation entry."""
        return {
            "vote_id": self.vote_id,
            "chamber": self.chamber,
            "legislature_or_term": self.legislature_or_term,
            "vote_date": self.vote_date.isoformat(),
            "bill_title": self.bill_title,
            "domain": self.domain.value,
            "position": self.position,
            "bill_polarity": self.bill_polarity,
            "source_url": self.source_url,
            "archive_url": self.archive_url,
            "group_or_party": self.group_or_party,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation of this vote record."""
        data = self.to_citation_dict()
        data.update(
            {
                "candidate_id": self.candidate_id,
                "member_name": self.member_name,
                "summary": self.summary,
                "topic_tags": list(self.topic_tags),
            }
        )
        return data


@dataclass(frozen=True, slots=True)
class StatedStance:
    """Structured stated program position compared against parliamentary votes.

    Attributes:
        domain: Policy domain of the stated stance.
        summary: Concise description of the candidate's stated position.
        expected_direction: Direction of the stance: ``"for"`` (or positive float),
            ``"against"`` (or negative float), or ``"neutral"`` / ``0.0``.
        topic_tags: Optional tags narrowing which votes inside ``domain`` apply.
        vote_ids: Optional explicit vote IDs linked to this stance.
        source_url: Optional manifesto or statement source URL.
        claim_id: Optional linked ``Claim.id``.
    """

    domain: PolicyDomain
    summary: str
    expected_direction: Literal["for", "against", "neutral"] | float
    topic_tags: tuple[str, ...] = ()
    vote_ids: tuple[str, ...] = ()
    source_url: str | None = None
    claim_id: str | None = None


@dataclass(frozen=True, slots=True)
class ConsistencyCheckResult:
    """Domain-level consistency comparison between stated program and voting record (D15).

    Attributes:
        candidate_id: Candidate slug.
        domain: Audited ``PolicyDomain``.
        status: One of ``aligned``, ``contradicted``, ``nuanced``, or ``no_vote_record``.
        stated_stance_summary: Summary of the stated program stance.
        matched_vote_count: Total matched votes (including abstentions/absences).
        aligned_vote_count: Number of decisive votes matching the stated stance.
        contradicted_vote_count: Number of decisive votes opposing the stated stance.
        abstain_or_absent_count: Number of abstentions, absences, or non-voting entries.
        alignment_ratio: ``aligned_vote_count / (aligned + contradicted)``, or ``None``
            when no decisive votes exist.
        supporting_votes: Matched votes aligned with the stated stance.
        discrepancy_votes: Matched votes contradicting the stated stance.
        abstain_or_absent_votes: Matched votes where the candidate abstained or was absent.
        discrepancy_citations: Structured citation dicts for every contradicting vote.
        summary_fr: French editorial summary compliant with Imprimerie nationale typography.
        summary_en: English editorial summary.
    """

    candidate_id: str
    domain: PolicyDomain
    status: ConsistencyStatus
    stated_stance_summary: str
    matched_vote_count: int
    aligned_vote_count: int
    contradicted_vote_count: int
    abstain_or_absent_count: int
    alignment_ratio: float | None
    supporting_votes: tuple[VoteRecord, ...] = ()
    discrepancy_votes: tuple[VoteRecord, ...] = ()
    abstain_or_absent_votes: tuple[VoteRecord, ...] = ()
    neutral_context_votes: tuple[VoteRecord, ...] = ()
    discrepancy_citations: tuple[dict[str, Any], ...] = ()
    summary_fr: str = ""
    summary_en: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable dictionary representation."""
        return {
            "candidate_id": self.candidate_id,
            "domain": self.domain.value,
            "status": self.status,
            "stated_stance_summary": self.stated_stance_summary,
            "matched_vote_count": self.matched_vote_count,
            "aligned_vote_count": self.aligned_vote_count,
            "contradicted_vote_count": self.contradicted_vote_count,
            "abstain_or_absent_count": self.abstain_or_absent_count,
            "alignment_ratio": self.alignment_ratio,
            "supporting_votes": [v.to_dict() for v in self.supporting_votes],
            "discrepancy_votes": [v.to_dict() for v in self.discrepancy_votes],
            "abstain_or_absent_votes": [v.to_dict() for v in self.abstain_or_absent_votes],
            "neutral_context_votes": [v.to_dict() for v in self.neutral_context_votes],
            "discrepancy_citations": list(self.discrepancy_citations),
            "summary_fr": self.summary_fr,
            "summary_en": self.summary_en,
        }


# ---------------------------------------------------------------------------
# Source-specific parsers (pure functions, 100% offline testable)
# ---------------------------------------------------------------------------


def _extract_tags(raw_tags: Any) -> tuple[str, ...]:
    if not raw_tags:
        return ()
    if isinstance(raw_tags, str):
        parts = [p.strip() for p in raw_tags.split(",") if p.strip()]
        return tuple(_strip_accents_lower(p) for p in parts)
    if isinstance(raw_tags, Sequence):
        tags = [_strip_accents_lower(str(t)) for t in raw_tags if str(t).strip()]
        return tuple(dict.fromkeys(tags))
    return ()


def _as_list(value: Any) -> list[Any]:
    """Normalize XML-derived JSON fields that may be a single dict, list, or None."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def parse_assemblee_scrutin_json(
    payload: Mapping[str, Any],
    *,
    actor_pa_id: str,
    candidate_id: str,
    member_name: str = "",
    domain_override: PolicyDomain | str | None = None,
    organe_labels: Mapping[str, str] | None = None,
    include_congres: bool = False,
) -> VoteRecord | None:
    """Parse an official Assemblée nationale ``Scrutins*.json.zip`` record (14e–17e législatures).

    Extracts the roll-call vote of a specific deputy identified by their official
    ``acteurRef`` (e.g. ``"PA720614"``) across plural (15e–17e: ``pours``, ``contres``,
    ``abstentions``), singular (14e & Congrès: ``pour``, ``contre``, ``abstention``),
    ``nonVotants``, and ``nonVotantsVolontaires`` buckets. Coerces the ``"PO0"``
    unclassified group sentinel to ``None``, optionally maps ``organeRef`` via
    ``organe_labels``, and guards against Congrès de Versailles (``VTCGR...``) ID
    collisions with regular Assemblée nationale scrutins.

    Args:
        payload: Deserialized JSON object from an official AN scrutin file
            (either wrapped under ``{"scrutin": {...}}`` or unwrapped).
        actor_pa_id: Official Assemblée nationale actor identifier (e.g. ``"PA720614"``).
        candidate_id: Canonical candidate slug.
        member_name: Human-readable deputy name for attribution.
        domain_override: Optional forced ``PolicyDomain``.
        organe_labels: Optional mapping from ``organeRef`` IDs (e.g. ``"PO845401"``)
            to human-readable group acronyms (e.g. ``"RN"``).
        include_congres: If ``False`` (default), skips Congrès de Versailles ballots
            (``VTCGR...``) so they never collide with regular ``an-{leg}-{num}`` IDs.

    Returns:
        Normalized ``VoteRecord`` if ``actor_pa_id`` appears in the scrutin, else ``None``.
    """
    scrutin = payload.get("scrutin", payload)
    if not isinstance(scrutin, Mapping):
        return None

    target_pa = actor_pa_id.strip()
    if not target_pa:
        raise ValueError("actor_pa_id must be non-empty")

    uid = str(scrutin.get("uid") or "").strip()
    is_congres = uid.upper().startswith("VTCGR")
    if is_congres and not include_congres:
        return None

    ventilation = scrutin.get("ventilationVotes")
    if not isinstance(ventilation, Mapping):
        return None
    organe = ventilation.get("organe")
    if not isinstance(organe, Mapping):
        return None
    groupes_wrap = organe.get("groupes")
    if not isinstance(groupes_wrap, Mapping):
        return None

    bucket_to_position: tuple[tuple[str, VotePosition], ...] = (
        ("pours", "for"),
        ("pour", "for"),
        ("contres", "against"),
        ("contre", "against"),
        ("abstentions", "abstain"),
        ("abstention", "abstain"),
        ("nonVotants", "non_voting"),
        ("nonVotantsVolontaires", "non_voting"),
    )

    matched_position: VotePosition | None = None
    matched_group: str | None = None

    for groupe in _as_list(groupes_wrap.get("groupe")):
        if not isinstance(groupe, Mapping):
            continue
        vote_block = groupe.get("vote")
        if not isinstance(vote_block, Mapping):
            continue
        decompte = vote_block.get("decompteNominatif")
        if not isinstance(decompte, Mapping):
            continue

        for bucket_key, position in bucket_to_position:
            bucket = decompte.get(bucket_key)
            if not isinstance(bucket, Mapping):
                continue
            for votant in _as_list(bucket.get("votant")):
                if (
                    isinstance(votant, Mapping)
                    and str(votant.get("acteurRef", "")).strip() == target_pa
                ):
                    matched_position = position
                    raw_ref = str(groupe.get("organeRef") or "").strip()
                    if not raw_ref or raw_ref == "PO0":
                        matched_group = None
                    elif organe_labels is not None:
                        matched_group = organe_labels.get(raw_ref, raw_ref)
                    else:
                        matched_group = raw_ref
                    break
            if matched_position is not None:
                break
        if matched_position is not None:
            break

    if matched_position is None:
        return None

    legislature = str(scrutin.get("legislature") or "17").strip()
    numero = str(scrutin.get("numero") or uid or "").strip()
    raw_date = scrutin.get("dateScrutin")
    title = str(scrutin.get("titre") or "").strip()
    if not numero or not raw_date or not title:
        return None

    if is_congres:
        vote_id = f"congres-{legislature}-{numero}"
        source_url = (
            f"https://www.assemblee-nationale.fr/dyn/{legislature}/congres/scrutins/{numero}"
        )
    else:
        vote_id = f"an-{legislature}-{numero}" if not numero.startswith("an-") else numero
        source_url = f"https://www.assemblee-nationale.fr/dyn/{legislature}/scrutins/{numero}"

    domain = infer_policy_domain(title, explicit_domain=domain_override)

    return VoteRecord(
        vote_id=vote_id,
        chamber="assemblee_nationale",
        legislature_or_term=legislature,
        vote_date=_parse_iso_date(raw_date),
        bill_title=title,
        domain=domain,
        candidate_id=candidate_id,
        member_name=member_name.strip() or target_pa,
        position=matched_position,
        source_url=source_url,
        group_or_party=matched_group,
    )


def parse_assemblee_scrutins_payload(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    actor_pa_id: str,
    candidate_id: str,
    member_name: str = "",
    domain_override: PolicyDomain | str | None = None,
    organe_labels: Mapping[str, str] | None = None,
    include_congres: bool = False,
) -> list[VoteRecord]:
    """Parse single-scrutin or multi-scrutin (e.g. 14e ``Scrutins_XIV.json``) AN payloads."""
    items: list[Mapping[str, Any]]
    if isinstance(payload, Mapping):
        scrutins_wrap = payload.get("scrutins")
        if isinstance(scrutins_wrap, Mapping):
            items = [s for s in _as_list(scrutins_wrap.get("scrutin")) if isinstance(s, Mapping)]
        elif isinstance(scrutins_wrap, Sequence) and not isinstance(scrutins_wrap, (str, bytes)):
            items = [s for s in scrutins_wrap if isinstance(s, Mapping)]
        else:
            items = [payload]
    else:
        items = [s for s in payload if isinstance(s, Mapping)]

    records: list[VoteRecord] = []
    for item in items:
        rec = parse_assemblee_scrutin_json(
            item,
            actor_pa_id=actor_pa_id,
            candidate_id=candidate_id,
            member_name=member_name,
            domain_override=domain_override,
            organe_labels=organe_labels,
            include_congres=include_congres,
        )
        if rec is not None:
            records.append(rec)
    return records


def parse_datan_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    default_legislature: str = "17",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse Assemblée nationale / Datan JSON vote payloads into ``VoteRecord`` objects.

    Supports both raw list responses and envelope dicts (`{"votes": [...]}` or `{"data": [...]}`).

    Args:
        payload: Deserialized JSON payload from Datan or Assemblée nationale open data.
        candidate_id: Canonical candidate slug.
        member_name: Fallback deputy name if omitted in individual records.
        default_legislature: Fallback legislature identifier (e.g. ``"16"`` or ``"17"``).
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        List of normalized ``VoteRecord`` entries.
    """
    items: Sequence[Mapping[str, Any]]
    if isinstance(payload, Mapping):
        items = payload.get("votes") or payload.get("data") or payload.get("scrutins") or []
    else:
        items = payload

    records: list[VoteRecord] = []
    for raw in items:
        numero = str(
            raw.get("voteNumero")
            or raw.get("numero")
            or raw.get("scrutin_id")
            or raw.get("id")
            or ""
        ).strip()
        legislature = str(raw.get("legislature") or default_legislature).strip()
        vote_id = (
            numero
            if numero.startswith("an-")
            else f"an-{legislature}-{numero}"
            if numero
            else ""
        )
        raw_date = raw.get("dateScrutin") or raw.get("date") or raw.get("vote_date")
        if not vote_id or not raw_date:
            continue

        title = str(raw.get("titre") or raw.get("title") or raw.get("objet") or "").strip()
        raw_pos = str(raw.get("position") or raw.get("vote") or "").strip()
        if not title or not raw_pos:
            continue

        position = normalize_vote_position(raw_pos)
        source_url = str(
            raw.get("url")
            or raw.get("scrutinUrl")
            or raw.get("url_scrutin")
            or f"https://datan.fr/votes/legislature-{legislature}/vote_{numero}"
        ).strip()
        deputy = str(
            raw.get("depute") or raw.get("mpName") or raw.get("nom") or member_name or candidate_id
        ).strip()
        group = raw.get("groupe") or raw.get("party") or raw.get("libelleAbrev")
        theme_parts = (
            title,
            raw.get("theme") or "",
            raw.get("category") or "",
            raw.get("summary") or "",
        )
        theme_hint = " ".join(str(x) for x in theme_parts if x)
        explicit_dom = domain_override or raw.get("domain")
        domain = infer_policy_domain(theme_hint, explicit_domain=explicit_dom)
        tags = _extract_tags(raw.get("topic_tags") or raw.get("tags") or raw.get("theme"))
        polarity = float(raw.get("bill_polarity", 1.0))

        records.append(
            VoteRecord(
                vote_id=vote_id,
                chamber="assemblee_nationale",
                legislature_or_term=legislature,
                vote_date=_parse_iso_date(raw_date),
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=deputy,
                position=position,
                source_url=source_url,
                bill_polarity=polarity,
                summary=str(raw["summary"]).strip() if raw.get("summary") else None,
                archive_url=str(raw["archive_url"]).strip() if raw.get("archive_url") else None,
                group_or_party=str(group).strip() if group else None,
                topic_tags=tags,
            )
        )
    return records


def parse_nosdeputes_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    legislature: str = "16",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse NosDéputés (`nosdeputes.fr`) JSON payloads into ``VoteRecord`` objects.

    Handles the canonical nested ``{"votes": [{"vote": {"scrutin": {...}, "position": ...}}]}``
    format as well as flattened record lists.

    Args:
        payload: Deserialized JSON payload from NosDéputés.
        candidate_id: Canonical candidate slug.
        member_name: Fallback deputy name.
        legislature: Legislature number (default ``"16"``).
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        List of normalized ``VoteRecord`` entries.
    """
    raw_items: Sequence[Mapping[str, Any]] = (
        payload.get("votes") or [] if isinstance(payload, Mapping) else payload
    )

    records: list[VoteRecord] = []
    for entry in raw_items:
        vote_obj = entry.get("vote", entry) if isinstance(entry, Mapping) else {}
        if not isinstance(vote_obj, Mapping):
            continue
        scrutin = vote_obj.get("scrutin")
        if not isinstance(scrutin, Mapping):
            scrutin = vote_obj

        numero = str(scrutin.get("numero") or vote_obj.get("scrutin_numero") or "").strip()
        raw_date = scrutin.get("date") or vote_obj.get("date")
        title = str(scrutin.get("titre") or vote_obj.get("titre") or "").strip()
        raw_pos = str(vote_obj.get("position") or "").strip()
        if not numero or not raw_date or not title or not raw_pos:
            continue

        position = normalize_vote_position(raw_pos)
        source_url = str(
            scrutin.get("url_institution")
            or scrutin.get("url_nosdeputes")
            or f"{NOSDEPUTES_BASE_URL}/{legislature}/scrutin/{numero}"
        ).strip()
        deputy = str(
            vote_obj.get("parlementaire_nom")
            or vote_obj.get("parlementaire_slug")
            or member_name
            or candidate_id
        ).strip()
        group = vote_obj.get("parlementaire_groupe_acronyme") or vote_obj.get("groupe")
        explicit_dom = domain_override or vote_obj.get("domain") or scrutin.get("domain")
        domain = infer_policy_domain(title, explicit_domain=explicit_dom)
        tags = _extract_tags(vote_obj.get("topic_tags") or scrutin.get("topic_tags"))
        polarity = float(vote_obj.get("bill_polarity", scrutin.get("bill_polarity", 1.0)))

        records.append(
            VoteRecord(
                vote_id=f"nosdeputes-{legislature}-{numero}",
                chamber="assemblee_nationale",
                legislature_or_term=legislature,
                vote_date=_parse_iso_date(raw_date),
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=deputy,
                position=position,
                source_url=source_url,
                bill_polarity=polarity,
                summary=str(scrutin["description"]).strip() if scrutin.get("description") else None,
                archive_url=(
                    str(vote_obj["archive_url"]).strip() if vote_obj.get("archive_url") else None
                ),
                group_or_party=str(group).strip() if group else None,
                topic_tags=tags,
            )
        )
    return records


def build_senat_scrutin_url(session: str, numero: str) -> str:
    """Build the live official ``senat.fr`` scrutin-public HTML URL.

    Official Sénat URLs use the 4-digit session start year in both directory and
    filename: ``https://www.senat.fr/scrutin-public/2023/scr2023-109.html``.
    """
    clean_session = session.strip()
    start_year = clean_session.split("-", 1)[0]
    clean_num = numero.strip()
    if clean_num.startswith("senat-"):
        clean_num = clean_num.rsplit("-", 1)[-1]
    if clean_num.startswith("scr"):
        clean_num = clean_num[3:]
    if start_year and clean_num.startswith(f"{start_year}-"):
        scr_stem = clean_num
    elif start_year.isdigit() and len(start_year) == 4:
        scr_stem = f"{start_year}-{clean_num}"
    else:
        scr_stem = clean_num
    return f"{SENAT_WEB_BASE_URL}/scrutin-public/{start_year}/scr{scr_stem}.html"


def parse_senat_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    default_session: str = "2024-2025",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse French Sénat open data JSON vote payloads into ``VoteRecord`` objects.

    Args:
        payload: Deserialized JSON payload from ``data.senat.fr`` or civic mirrors.
        candidate_id: Canonical candidate slug.
        member_name: Fallback senator name.
        default_session: Fallback parliamentary session label.
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        List of normalized ``VoteRecord`` entries.
    """
    items: Sequence[Mapping[str, Any]]
    if isinstance(payload, Mapping):
        items = payload.get("scrutins") or payload.get("votes") or payload.get("results") or []
    else:
        items = payload

    records: list[VoteRecord] = []
    for raw in items:
        numero = str(raw.get("numero") or raw.get("scrutin_id") or raw.get("id") or "").strip()
        session = str(raw.get("session") or raw.get("legislature") or default_session).strip()
        raw_date = raw.get("date_scrutin") or raw.get("date")
        title = str(raw.get("intitule") or raw.get("objet") or raw.get("titre") or "").strip()
        raw_pos = str(raw.get("vote") or raw.get("position") or "").strip()
        if not numero or not raw_date or not title or not raw_pos:
            continue

        vote_id = numero if numero.startswith("senat-") else f"senat-{session}-{numero}"
        position = normalize_vote_position(raw_pos)
        source_url = str(
            raw.get("url_scrutin")
            or raw.get("url")
            or build_senat_scrutin_url(session, numero)
        ).strip()
        senator = str(
            raw.get("senateur") or raw.get("nom") or member_name or candidate_id
        ).strip()
        group = raw.get("groupe") or raw.get("groupe_politique")
        theme_hint = " ".join(
            str(x) for x in (title, raw.get("theme") or "", raw.get("commission") or "") if x
        )
        explicit_dom = domain_override or raw.get("domain")
        domain = infer_policy_domain(theme_hint, explicit_domain=explicit_dom)
        tags = _extract_tags(raw.get("topic_tags") or raw.get("tags") or raw.get("theme"))
        polarity = float(raw.get("bill_polarity", 1.0))

        records.append(
            VoteRecord(
                vote_id=vote_id,
                chamber="senat",
                legislature_or_term=session,
                vote_date=_parse_iso_date(raw_date),
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=senator,
                position=position,
                source_url=source_url,
                bill_polarity=polarity,
                summary=str(raw["summary"]).strip() if raw.get("summary") else None,
                archive_url=str(raw["archive_url"]).strip() if raw.get("archive_url") else None,
                group_or_party=str(group).strip() if group else None,
                topic_tags=tags,
            )
        )
    return records


def _parse_french_senat_date(text: str) -> date:
    """Parse a French Sénat séance date (e.g. ``'séance du 19 décembre 2023'``)."""
    folded = _strip_accents_lower(text)
    match = re.search(r"seance du\s+(\d{1,2})(?:er)?\s+([a-z]+)\s+(\d{4})", folded)
    if not match:
        raise ValueError(f"Could not extract French séance date from: {text!r}")
    day = int(match.group(1))
    month_name = match.group(2)
    year = int(match.group(3))
    month = _FRENCH_MONTHS.get(month_name)
    if month is None:
        raise ValueError(f"Unrecognized French month name: {month_name!r}")
    return date(year, month, day)


def _senat_session_for_date(vote_date: date) -> str:
    """Return the French Sénat ordinary session label (Oct–Sept), e.g. ``'2023-2024'``."""
    start_year = vote_date.year if vote_date.month >= 10 else vote_date.year - 1
    return f"{start_year}-{start_year + 1}"


def parse_senat_scrutin_html(
    html: str,
    *,
    senator_slug: str,
    candidate_id: str,
    member_name: str = "",
    source_url: str = "",
    domain_override: PolicyDomain | str | None = None,
    bill_polarity: float = 1.0,
    exclude_constitutional_incompatibility: bool = True,
) -> VoteRecord | None:
    """Parse an official ``www.senat.fr/scrutin-public/{year}/scr{year}-{n}.html`` page.

    Matches a specific senator deterministically via their canonical profile link
    ``/senateur/{senator_slug}.html`` inside the ``Analyse détaillée`` accordion
    buckets (``Ont voté pour``, ``Ont voté contre``, ``Abstentions``, and
    ``N'ont pas pris part au vote``).

    Args:
        html: Raw HTML body from an official ``senat.fr`` scrutin-public page.
        senator_slug: Official Sénat profile slug (e.g. ``"retailleau_bruno04033b"``).
        candidate_id: Canonical candidate slug.
        member_name: Optional fallback senator display name.
        source_url: Optional explicit canonical scrutin URL (auto-built if omitted).
        domain_override: Optional forced ``PolicyDomain``.
        bill_polarity: Orientation of a ``"for"`` vote relative to the linked stance.
        exclude_constitutional_incompatibility: When ``True`` (default), returns
            ``None`` if the senator is listed under a constitutional-incompatibility
            sub-heading (e.g. cabinet minister under L.O.153 or MEP under L.O.297).

    Returns:
        Normalized ``VoteRecord`` if the senator appears in the scrutin, else ``None``.
    """
    target_slug = senator_slug.strip().removesuffix(".html").rsplit("/", 1)[-1]
    if not target_slug:
        raise ValueError("senator_slug must be non-empty")

    m_h1 = re.search(r'<h1[^>]*class="[^"]*page-title[^"]*"[^>]*>(.*?)</h1>', html, re.S | re.I)
    if not m_h1:
        m_h1 = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.S | re.I)
    if not m_h1:
        return None
    h1_text = " ".join(re.sub(r"<[^>]+>", " ", unescape(m_h1.group(1))).split())
    m_num = re.search(r"scrutin\s+n[°o]\s*(\d+)", _strip_accents_lower(h1_text))
    if not m_num:
        return None
    numero = m_num.group(1)
    vote_date = _parse_french_senat_date(h1_text)
    session = _senat_session_for_date(vote_date)

    m_lead = re.search(r'<p[^>]*class="[^"]*page-lead[^"]*"[^>]*>(.*?)</p>', html, re.S | re.I)
    if not m_lead:
        return None
    bill_title = " ".join(re.sub(r"<[^>]+>", " ", unescape(m_lead.group(1))).split())
    if not bill_title:
        return None

    m_det = re.search(r"Analyse d[^<]*</h2>(.*?)</section>", html, re.S | re.I)
    if not m_det:
        return None

    bucket_to_position: tuple[tuple[str, VotePosition], ...] = (
        ("ont vote pour", "for"),
        ("ont vote contre", "against"),
        ("abstentions", "abstain"),
        ("n'ont pas pris part au vote", "non_voting"),
    )
    needle = f"/senateur/{target_slug}.html"
    matched_position: VotePosition | None = None
    parsed_name = ""

    for item in re.split(r'<div[^>]*class="[^"]*accordion-item[^"]*"[^>]*>', m_det.group(1))[1:]:
        idx = item.find(needle)
        if idx == -1:
            continue
        m_hdr = re.search(r"<h3[^>]*>(.*?)</h3>", item, re.S | re.I)
        if not m_hdr:
            continue
        hdr_folded = _strip_accents_lower(re.sub(r"<[^>]+>", " ", unescape(m_hdr.group(1))))
        for key, pos in bucket_to_position:
            if key in hdr_folded:
                matched_position = pos
                break
        if matched_position is None:
            continue

        if exclude_constitutional_incompatibility and matched_position == "non_voting":
            prior_paragraphs = re.findall(r"<p[^>]*>(.*?)</p>", item[:idx], re.S | re.I)
            if prior_paragraphs:
                last_p = _strip_accents_lower(
                    re.sub(r"<[^>]+>", " ", unescape(prior_paragraphs[-1]))
                )
                if "ne peut prendre part au vote" in last_p or "membre du gouvernement" in last_p:
                    return None

        m_span = re.search(
            rf'href="{re.escape(needle)}"[^>]*>.*?<span[^>]*>(.*?)</span>',
            item,
            re.S | re.I,
        )
        if m_span:
            parsed_name = " ".join(unescape(m_span.group(1)).split())
        break

    if matched_position is None:
        return None

    resolved_name = parsed_name or member_name.strip() or target_slug
    group_name: str | None = None
    m_grp = re.search(r"Analyse par groupes politiques(.*?)Analyse d", html, re.S | re.I)
    if m_grp:
        folded_name = _strip_accents_lower(resolved_name)
        last_token = folded_name.split()[-1] if folded_name else ""
        for gitem in re.split(
            r'<div[^>]*class="[^"]*accordion-item[^"]*"[^>]*>', m_grp.group(1)
        )[1:]:
            unesc = unescape(gitem)
            folded_item = _strip_accents_lower(re.sub(r"<[^>]+>", " ", unesc))
            if (folded_name and folded_name in folded_item) or (
                last_token and re.search(rf"\b{re.escape(last_token)}\b", folded_item)
            ):
                m_gh = re.search(r"<h3[^>]*>(.*?)</h3>", unesc, re.S | re.I)
                if m_gh:
                    gh = " ".join(re.sub(r"<[^>]+>", " ", m_gh.group(1)).split())
                    group_name = gh.split(":", 1)[0].strip() or None
                break

    resolved_url = source_url.strip() or build_senat_scrutin_url(session, numero)
    domain = infer_policy_domain(bill_title, explicit_domain=domain_override)

    return VoteRecord(
        vote_id=f"senat-{session}-{numero}",
        chamber="senat",
        legislature_or_term=session,
        vote_date=vote_date,
        bill_title=bill_title,
        domain=domain,
        candidate_id=candidate_id,
        member_name=resolved_name,
        position=matched_position,
        source_url=resolved_url,
        bill_polarity=bill_polarity,
        group_or_party=group_name,
    )


def _extract_label_strings(raw_items: Any) -> list[str]:
    """Extract strings from HowTheyVote scalar or dict lists (geo_areas, topics, subjects)."""
    if not raw_items:
        return []
    if isinstance(raw_items, str):
        return [raw_items.strip()] if raw_items.strip() else []
    if not isinstance(raw_items, Sequence):
        return []
    labels: list[str] = []
    for item in raw_items:
        if isinstance(item, str) and item.strip():
            labels.append(item.strip())
        elif isinstance(item, Mapping):
            val = item.get("label") or item.get("short_label") or item.get("code")
            if isinstance(val, str) and val.strip():
                labels.append(val.strip())
    return labels


def _infer_ep_term(
    explicit_term: Any,
    *,
    reference: str = "",
    vote_date: date | None = None,
    default_term: str = "EP10",
) -> str:
    """Resolve EP term label from explicit field, document reference, or vote date."""
    if explicit_term and str(explicit_term).strip():
        return str(explicit_term).strip()
    ref_upper = reference.strip().upper()
    for prefixes, term_label in (
        (("A10-", "B10-", "C10-", "RC-B10-"), "EP10"),
        (("A9-", "B9-", "C9-", "RC-B9-"), "EP9"),
        (("A8-", "B8-", "C8-", "RC-B8-"), "EP8"),
        (("A7-", "B7-", "C7-", "RC-B7-"), "EP7"),
    ):
        if ref_upper.startswith(prefixes):
            return term_label
    if vote_date is not None:
        if vote_date >= date(2024, 7, 16):
            return "EP10"
        if vote_date >= date(2019, 7, 2):
            return "EP9"
        if vote_date >= date(2014, 7, 1):
            return "EP8"
        if vote_date >= date(2009, 7, 14):
            return "EP7"
    return default_term


def parse_howtheyvote_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    default_term: str = "EP10",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse European Parliament ``howtheyvote.eu`` JSON payloads into ``VoteRecord`` objects.

    Handles both live ``/api/members/{mep_id}/votes`` payloads (where ``geo_areas``,
    ``topics``, ``oeil_subjects``, and ``eurovoc_concepts`` are lists of dicts and ``term``
    is omitted) and legacy nested ``{"vote": {...}, "member": {...}}`` envelopes.

    Args:
        payload: Deserialized JSON payload from ``howtheyvote.eu``.
        candidate_id: Canonical candidate slug.
        member_name: Fallback MEP name.
        default_term: Parliamentary term label (e.g. ``"EP9"`` or ``"EP10"``).
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        List of normalized ``VoteRecord`` entries.
    """
    items: Sequence[Mapping[str, Any]]
    if isinstance(payload, Mapping):
        items = payload.get("results") or payload.get("votes") or payload.get("data") or []
    else:
        items = payload

    records: list[VoteRecord] = []
    for raw in items:
        vote_meta = raw.get("vote") if isinstance(raw.get("vote"), Mapping) else raw
        raw_id = str(vote_meta.get("id") or raw.get("vote_id") or "").strip()
        raw_ts = vote_meta.get("timestamp") or raw.get("timestamp") or raw.get("date")
        title = str(
            vote_meta.get("display_title")
            or vote_meta.get("description")
            or raw.get("title")
            or ""
        ).strip()
        raw_pos = str(raw.get("position") or "").strip()
        if not raw_id or not raw_ts or not title or not raw_pos:
            continue

        vote_id = raw_id if raw_id.startswith("ep-") else f"ep-htv-{raw_id}"
        position = normalize_vote_position(raw_pos)
        parsed_date = _parse_iso_date(raw_ts)
        source_url = str(
            vote_meta.get("url")
            or raw.get("source_url")
            or f"https://howtheyvote.eu/votes/{raw_id}"
        ).strip()

        member_obj = raw.get("member") if isinstance(raw.get("member"), Mapping) else {}
        if member_obj:
            first = str(member_obj.get("first_name") or "").strip()
            last = str(member_obj.get("last_name") or "").strip()
            mep_name = f"{first} {last}".strip() or member_name or candidate_id
            grp_obj = member_obj.get("group")
            if isinstance(grp_obj, Mapping):
                raw_grp = grp_obj.get("short_label") or grp_obj.get("code") or grp_obj.get("label")
                group = str(raw_grp or "").strip() or None
            else:
                group = str(grp_obj or "").strip() or None
        else:
            mep_name = str(raw.get("member_name") or member_name or candidate_id).strip()
            group = str(raw["group"]).strip() if raw.get("group") else None

        reference = str(vote_meta.get("reference") or "").strip()
        term = _infer_ep_term(
            vote_meta.get("term") or raw.get("term"),
            reference=reference,
            vote_date=parsed_date,
            default_term=default_term,
        )

        geo_labels = _extract_label_strings(vote_meta.get("geo_areas"))
        topic_labels = _extract_label_strings(vote_meta.get("topics"))
        oeil_labels = _extract_label_strings(vote_meta.get("oeil_subjects"))
        eurovoc_labels = _extract_label_strings(vote_meta.get("eurovoc_concepts"))

        theme_hint = " ".join(
            part
            for part in (
                title,
                str(vote_meta.get("description") or ""),
                reference,
                " ".join(geo_labels),
                " ".join(topic_labels),
                " ".join(oeil_labels),
                " ".join(eurovoc_labels),
            )
            if part
        )
        explicit_dom = domain_override or raw.get("domain") or vote_meta.get("domain")
        domain = infer_policy_domain(
            theme_hint,
            explicit_domain=explicit_dom,
            default=PolicyDomain.EUROPE_FOREIGN,
        )
        raw_tags = raw.get("topic_tags") or vote_meta.get("tags") or topic_labels
        tags = _extract_tags(raw_tags)
        polarity = float(raw.get("bill_polarity", vote_meta.get("bill_polarity", 1.0)))

        records.append(
            VoteRecord(
                vote_id=vote_id,
                chamber="european_parliament",
                legislature_or_term=term,
                vote_date=parsed_date,
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=mep_name,
                position=position,
                source_url=source_url,
                bill_polarity=polarity,
                summary=(
                    str(vote_meta["description"]).strip()
                    if vote_meta.get("description") and vote_meta.get("description") != title
                    else None
                ),
                archive_url=str(raw["archive_url"]).strip() if raw.get("archive_url") else None,
                group_or_party=group,
                topic_tags=tags,
            )
        )
    return records


def parse_howtheyvote_bulk_csv(
    votes_csv: str,
    member_votes_csv: str,
    *,
    mep_id: str | int,
    candidate_id: str,
    member_name: str = "",
    main_only: bool = False,
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse weekly ``HowTheyVote/data`` GitHub bulk CSV exports for a specific MEP."""
    target_mep = str(mep_id).strip()
    if not target_mep:
        raise ValueError("mep_id must be non-empty")

    votes_by_id: dict[str, dict[str, str]] = {}
    for row in csv.DictReader(io.StringIO(votes_csv)):
        vid = (row.get("id") or "").strip()
        if vid:
            votes_by_id[vid] = row

    records: list[VoteRecord] = []
    for mv in csv.DictReader(io.StringIO(member_votes_csv)):
        if (mv.get("member_id") or "").strip() != target_mep:
            continue
        vid = (mv.get("vote_id") or "").strip()
        vmeta = votes_by_id.get(vid)
        if not vmeta:
            continue
        if main_only and (vmeta.get("is_main") or "").strip().lower() != "true":
            continue
        raw_ts = (vmeta.get("timestamp") or "").strip()
        title = (
            vmeta.get("display_title")
            or vmeta.get("procedure_title")
            or vmeta.get("description")
            or ""
        ).strip()
        raw_pos = (mv.get("position") or "").strip()
        if not raw_ts or not title or not raw_pos:
            continue

        parsed_date = _parse_iso_date(raw_ts)
        reference = (vmeta.get("reference") or "").strip()
        term = _infer_ep_term(None, reference=reference, vote_date=parsed_date)
        group = (mv.get("group_short_label") or mv.get("group_code") or "").strip() or None
        theme_parts = (
            title,
            vmeta.get("description") or "",
            vmeta.get("procedure_title") or "",
        )
        theme_hint = " ".join(part for part in theme_parts if part)
        domain = infer_policy_domain(
            theme_hint,
            explicit_domain=domain_override,
            default=PolicyDomain.EUROPE_FOREIGN,
        )
        records.append(
            VoteRecord(
                vote_id=f"ep-htv-{vid}",
                chamber="european_parliament",
                legislature_or_term=term,
                vote_date=parsed_date,
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=member_name.strip() or target_mep,
                position=normalize_vote_position(raw_pos),
                source_url=f"https://howtheyvote.eu/votes/{vid}",
                summary=(vmeta.get("description") or "").strip() or None,
                group_or_party=group,
            )
        )
    return records


def parse_ep_api_v2_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    mep_id: str | int | None = None,
    default_term: str = "EP10",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse European Parliament Open Data API v2 JSON-LD payloads into ``VoteRecord`` objects.

    Supports both pre-attributed vote records (``vote_position``) and live
    ``/api/v2/meetings/{meeting_id}/decisions`` JSON-LD responses containing
    ``had_voter_favor`` / ``had_voter_against`` / ``had_voter_abstention`` arrays
    when ``mep_id`` is provided.

    Args:
        payload: Deserialized JSON-LD payload from ``data.europarl.europa.eu/api/v2``.
        candidate_id: Canonical candidate slug.
        member_name: Fallback MEP name.
        mep_id: Optional numeric MEP ID to extract roll-call votes from meeting decisions.
        default_term: Parliamentary term label.
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        List of normalized ``VoteRecord`` entries.
    """
    items: Sequence[Mapping[str, Any]]
    if isinstance(payload, Mapping):
        items = payload.get("data") or payload.get("results") or []
    else:
        items = payload

    mep_str = str(mep_id).strip() if mep_id is not None else ""
    target_person_uri = f"person/{mep_str}" if mep_str else None

    records: list[VoteRecord] = []
    for raw in items:
        raw_id = str(
            raw.get("activity_id") or raw.get("identifier") or raw.get("id") or ""
        ).strip()
        raw_date = raw.get("activity_date") or raw.get("date")
        heading = _extract_localized_str(raw.get("headingLabel"))
        label = _extract_localized_str(
            raw.get("activity_label") or raw.get("label") or raw.get("title")
        )
        if heading and label and label not in heading:
            title = f"{heading} — {label}"
        else:
            title = label or heading

        raw_pos = str(
            raw.get("vote_position") or raw.get("position") or raw.get("decision") or ""
        ).strip()
        if not raw_pos and target_person_uri is not None:
            method = str(raw.get("decision_method") or "")
            if method and "ROLLCALL" not in method.upper():
                continue
            for field_name, pos_str in (
                ("had_voter_favor", "for"),
                ("had_voter_against", "against"),
                ("had_voter_abstention", "abstain"),
            ):
                voters = raw.get(field_name)
                if isinstance(voters, Sequence) and target_person_uri in voters:
                    raw_pos = pos_str
                    break

        if not raw_id or not raw_date or not title or not raw_pos:
            continue

        clean_id = raw_id.rsplit("/", 1)[-1]
        vote_id = clean_id if clean_id.startswith("ep-") else f"ep-v2-{clean_id}"
        position = normalize_vote_position(raw_pos)
        parsed_date = _parse_iso_date(raw_date)
        raw_id_url = (
            raw["id"] if isinstance(raw.get("id"), str) and raw["id"].startswith("http") else ""
        )
        source_url = str(
            raw.get("source_url") or raw_id_url or f"{EP_API_V2_BASE_URL}/meetings/{clean_id}"
        ).strip()
        term = _infer_ep_term(
            raw.get("parliamentary_term"),
            vote_date=parsed_date,
            default_term=default_term,
        )
        mep_name = str(raw.get("mep_name") or raw.get("participant") or member_name or candidate_id)
        group = str(raw["political_group"]).strip() if raw.get("political_group") else None
        explicit_dom = domain_override or raw.get("domain")
        domain = infer_policy_domain(
            title,
            explicit_domain=explicit_dom,
            default=PolicyDomain.EUROPE_FOREIGN,
        )
        tags = _extract_tags(raw.get("topic_tags") or raw.get("eurovoc"))
        polarity = float(raw.get("bill_polarity", 1.0))

        records.append(
            VoteRecord(
                vote_id=vote_id,
                chamber="european_parliament",
                legislature_or_term=term,
                vote_date=parsed_date,
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=mep_name.strip(),
                position=position,
                source_url=source_url,
                bill_polarity=polarity,
                summary=_extract_localized_str(raw.get("summary")) or None,
                archive_url=str(raw["archive_url"]).strip() if raw.get("archive_url") else None,
                group_or_party=group,
                topic_tags=tags,
            )
        )
    return records


def parse_ep_rcv_xml(
    xml_text: str,
    *,
    candidate_id: str,
    member_name: str,
    mep_xml_id: str | None = None,
    pers_id: str | None = None,
    exact_member_label: str | None = None,
    term: str = "EP8",
    source_url: str | None = None,
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse official EP plenary Roll-Call Vote XML (``PV-{term}-YYYY-MM-DD-RCV-FNL_fr.xml``).

    Supports EP8 ``MepId`` attributes (e.g. ``"5332"`` for ``Le Pen Marine`` vs ``"1529"``
    for ``Le Pen Jean-Marie``), EP9/EP10 ``PersId`` attributes, and exact normalized name
    label matching.
    """
    if not any((mep_xml_id, pers_id, exact_member_label)):
        raise ValueError("Provide at least one of mep_xml_id, pers_id, or exact_member_label")

    root = ET.fromstring(xml_text)
    sitting_date = (root.attrib.get("Sitting.Date") or "").strip()
    ep_ref = (root.attrib.get("EP.Reference") or "").strip()
    default_url = source_url or (
        f"https://data.europarl.europa.eu/distribution/reds_iPlPv_Rcv/{ep_ref}/{ep_ref}-FNL_fr.xhtml"
        if ep_ref
        else f"{EP_API_V2_BASE_URL}/plenary-session-documents"
    )
    term_slug = term.strip().lower()
    want_label = _strip_accents_lower(exact_member_label) if exact_member_label else None
    result_buckets: tuple[tuple[str, str], ...] = (
        ("Result.For", "for"),
        ("Result.Against", "against"),
        ("Result.Abstention", "abstain"),
    )

    records: list[VoteRecord] = []
    for res in root.findall(".//RollCallVote.Result"):
        vid = (res.attrib.get("Identifier") or "").strip()
        raw_dt = (res.attrib.get("Date") or sitting_date).strip()
        desc_el = res.find("RollCallVote.Description.Text")
        title = " ".join("".join(desc_el.itertext()).split()) if desc_el is not None else ""
        if not vid or not raw_dt or not title:
            continue

        matched_pos: str | None = None
        matched_group: str | None = None
        for tag, pos in result_buckets:
            sec = res.find(tag)
            if sec is None:
                continue
            for grp in sec.findall("Result.PoliticalGroup.List"):
                gcode = (grp.attrib.get("Identifier") or "").strip() or None
                for mem in grp.findall("PoliticalGroup.Member.Name"):
                    m_pers = (mem.attrib.get("PersId") or "").strip()
                    m_xml = (mem.attrib.get("MepId") or "").strip()
                    m_txt = _strip_accents_lower((mem.text or "").strip())
                    is_match = (
                        (pers_id and m_pers == str(pers_id).strip())
                        or (mep_xml_id and m_xml == str(mep_xml_id).strip())
                        or (want_label and m_txt == want_label)
                    )
                    if is_match:
                        matched_pos = pos
                        matched_group = gcode
                        break
                if matched_pos is not None:
                    break
            if matched_pos is not None:
                break

        if matched_pos is None:
            continue

        parsed_date = _parse_iso_date(raw_dt)
        domain = infer_policy_domain(
            title,
            explicit_domain=domain_override,
            default=PolicyDomain.EUROPE_FOREIGN,
        )
        records.append(
            VoteRecord(
                vote_id=f"ep-{term_slug}-{vid}",
                chamber="european_parliament",
                legislature_or_term=term,
                vote_date=parsed_date,
                bill_title=title,
                domain=domain,
                candidate_id=candidate_id,
                member_name=member_name.strip(),
                position=normalize_vote_position(matched_pos),
                source_url=default_url,
                group_or_party=matched_group,
            )
        )
    return records


# ---------------------------------------------------------------------------
# HTTPX client wrapper (cleanly mockable with respx)
# ---------------------------------------------------------------------------


class ParliamentaryVoteClient:
    """Synchronous ``httpx`` client for French & European parliamentary vote APIs.

    Accepts an optional pre-configured ``httpx.Client`` for dependency injection,
    custom headers, or ``respx`` offline test mocking.
    """

    def __init__(
        self,
        *,
        http_client: httpx.Client | None = None,
        timeout: float = DEFAULT_HTTP_TIMEOUT_SEC,
        datan_base_url: str = DATAN_BASE_URL,
        nosdeputes_base_url: str = NOSDEPUTES_BASE_URL,
        senat_base_url: str = SENAT_BASE_URL,
        howtheyvote_base_url: str = HOWTHEYVOTE_BASE_URL,
        ep_api_v2_base_url: str = EP_API_V2_BASE_URL,
    ) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            timeout=timeout,
            follow_redirects=True,
            headers={"Accept": "application/json", "User-Agent": "french-elections-pipeline/0.1"},
        )
        self.datan_base_url = datan_base_url.rstrip("/")
        self.nosdeputes_base_url = nosdeputes_base_url.rstrip("/")
        self.senat_base_url = senat_base_url.rstrip("/")
        self.howtheyvote_base_url = howtheyvote_base_url.rstrip("/")
        self.ep_api_v2_base_url = ep_api_v2_base_url.rstrip("/")

    def close(self) -> None:
        """Close the underlying ``httpx.Client`` if owned by this instance."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> ParliamentaryVoteClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def fetch_datan_votes(
        self,
        deputy_id: str,
        *,
        candidate_id: str,
        member_name: str = "",
        legislature: str = "17",
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse Assemblée nationale / Datan JSON votes for a deputy."""
        url = f"{self.datan_base_url}/deputes/{deputy_id}/votes"
        response = self._client.get(url, params={"legislature": legislature})
        response.raise_for_status()
        return parse_datan_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            default_legislature=legislature,
            domain_override=domain_override,
        )

    def fetch_nosdeputes_votes(
        self,
        deputy_slug: str,
        *,
        candidate_id: str,
        member_name: str = "",
        legislature: str = "16",
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse NosDéputés JSON votes for a deputy slug.

        Note: Live probes on 2026-12-15 showed legacy ``nosdeputes.fr`` TLS timeouts;
        prefer official Assemblée nationale 17e législature ``Scrutins.json.zip``
        (``parse_assemblee_scrutin_json``), ``nosparlementaires.fr`` on data.gouv.fr,
        or Datan for live 17th-legislature ingestion.
        """
        url = f"{self.nosdeputes_base_url}/{deputy_slug}/votes/json"
        response = self._client.get(url)
        response.raise_for_status()
        return parse_nosdeputes_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            legislature=legislature,
            domain_override=domain_override,
        )

    def fetch_senat_votes(
        self,
        senator_id: str,
        *,
        candidate_id: str,
        member_name: str = "",
        session: str = "2024-2025",
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse Sénat open data JSON votes for a senator.

        Note: Live probes on 2026-12-16 confirmed ``data.senat.fr/api/senateurs/.../votes.json``
        returns HTTP 404 (the Sénat publishes no JSON votes REST API). Prefer
        ``fetch_senat_scrutin_html()`` against official ``www.senat.fr/scrutin-public/`` pages.
        """
        url = f"{self.senat_base_url}/api/senateurs/{senator_id}/votes.json"
        response = self._client.get(url, params={"session": session})
        response.raise_for_status()
        return parse_senat_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            default_session=session,
            domain_override=domain_override,
        )

    def fetch_senat_scrutin_html(
        self,
        session: str,
        numero: str | int,
        *,
        senator_slug: str,
        candidate_id: str,
        member_name: str = "",
        domain_override: PolicyDomain | str | None = None,
        bill_polarity: float = 1.0,
        exclude_constitutional_incompatibility: bool = True,
    ) -> VoteRecord | None:
        """Fetch and parse an official ``senat.fr`` HTML scrutin page for a senator."""
        url = build_senat_scrutin_url(session, str(numero))
        response = self._client.get(url, headers={"Accept": "text/html"})
        response.raise_for_status()
        return parse_senat_scrutin_html(
            response.text,
            senator_slug=senator_slug,
            candidate_id=candidate_id,
            member_name=member_name,
            source_url=url,
            domain_override=domain_override,
            bill_polarity=bill_polarity,
            exclude_constitutional_incompatibility=exclude_constitutional_incompatibility,
        )

    def fetch_howtheyvote_votes(
        self,
        mep_id: str | int,
        *,
        candidate_id: str,
        member_name: str = "",
        term: str = "EP10",
        page: int = 1,
        page_size: int = 100,
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse European Parliament votes from ``howtheyvote.eu``.

        Note: Only EP9/EP10 (from 2019-07-15) are indexed by HowTheyVote; for full bulk
        syncs prefer weekly ``HowTheyVote/data`` GitHub CSV releases via
        ``parse_howtheyvote_bulk_csv()``.
        """
        url = f"{self.howtheyvote_base_url}/members/{mep_id}/votes"
        params: dict[str, int] = {"page_size": page_size}
        if page != 1:
            params["page"] = page
        response = self._client.get(url, params=params)
        response.raise_for_status()
        return parse_howtheyvote_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            default_term=term,
            domain_override=domain_override,
        )

    def fetch_howtheyvote_votes_feed(
        self,
        *,
        candidate_id: str,
        member_name: str = "",
        page: int = 1,
        page_size: int = 50,
        term: str = "EP10",
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse the ``howtheyvote.eu/api/votes`` paginated catalog feed.

        Note: Live ``/api/votes`` items omit per-MEP ``position``; use
        ``fetch_howtheyvote_votes()`` or ``parse_howtheyvote_bulk_csv()`` for member votes.
        """
        url = f"{self.howtheyvote_base_url}/votes"
        response = self._client.get(url, params={"page": page, "page_size": page_size})
        response.raise_for_status()
        return parse_howtheyvote_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            default_term=term,
            domain_override=domain_override,
        )

    def fetch_ep_api_v2_votes(
        self,
        mep_id: str | int,
        *,
        candidate_id: str,
        member_name: str = "",
        term: str = "EP10",
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse European Parliament Open Data API v2 votes for an MEP.

        Note: Live probes on 2026-12-16 confirmed ``/api/v2/meps/{mep_id}/votes`` returns
        HTTP 404; use ``fetch_ep_api_v2_meeting_decisions()`` for EP9/EP10 JSON-LD
        roll-call decisions or ``parse_ep_rcv_xml()`` for official EP8 RCV XML archives.
        """
        url = f"{self.ep_api_v2_base_url}/meps/{mep_id}/votes"
        response = self._client.get(url, params={"format": "application/ld+json"})
        response.raise_for_status()
        return parse_ep_api_v2_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            default_term=term,
            domain_override=domain_override,
        )

    def fetch_ep_api_v2_meeting_decisions(
        self,
        meeting_id: str,
        *,
        mep_id: str | int,
        candidate_id: str,
        member_name: str = "",
        term: str = "EP10",
        limit: int = 500,
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch live EP Open Data API v2 ``/meetings/{meeting_id}/decisions`` roll-call votes."""
        url = f"{self.ep_api_v2_base_url}/meetings/{meeting_id}/decisions"
        response = self._client.get(
            url,
            params={"format": "application/ld+json", "limit": limit},
        )
        response.raise_for_status()
        return parse_ep_api_v2_votes(
            response.json(),
            candidate_id=candidate_id,
            member_name=member_name,
            mep_id=mep_id,
            default_term=term,
            domain_override=domain_override,
        )


# ---------------------------------------------------------------------------
# Stated Program vs. Voting Record consistency comparator (D15)
# ---------------------------------------------------------------------------


def _coerce_stated_stances(
    stated_stances: Sequence[StatedStance | Mapping[str, Any]]
    | Mapping[PolicyDomain | str, StatedStance | Mapping[str, Any]],
) -> list[StatedStance]:
    """Normalize flexible caller inputs (sequence or domain-keyed dict) into ``StatedStance``."""
    coerced: list[StatedStance] = []

    if isinstance(stated_stances, Mapping):
        iterable: list[tuple[PolicyDomain | str | None, Any]] = list(stated_stances.items())
    else:
        iterable = [(None, item) for item in stated_stances]

    for key_domain, entry in iterable:
        if isinstance(entry, StatedStance):
            coerced.append(entry)
            continue
        if not isinstance(entry, Mapping):
            raise TypeError(f"Expected StatedStance or mapping, got {type(entry).__name__}")

        raw_domain = entry.get("domain", key_domain)
        if raw_domain is None:
            raise ValueError("Each stated stance must define a 'domain'")
        domain = coerce_policy_domain(raw_domain)

        summary = str(
            entry.get("summary")
            or entry.get("stated_stance_summary")
            or entry.get("proposition_fr")
            or entry.get("proposition")
            or ""
        ).strip()
        if not summary:
            raise ValueError(f"Stated stance for domain {domain.value!r} requires a summary")

        raw_dir = entry.get("expected_direction")
        if raw_dir is None:
            raw_dir = entry.get("direction", entry.get("expected_vote", entry.get("stance")))
        if raw_dir is None:
            raise ValueError(
                f"Stated stance for domain {domain.value!r} requires 'expected_direction' "
                "(or 'direction'/'expected_vote'/'stance')"
            )

        tags = _extract_tags(entry.get("topic_tags") or entry.get("tags"))
        raw_vote_ids = entry.get("vote_ids") or ()
        vote_ids = tuple(str(v).strip() for v in raw_vote_ids if str(v).strip())
        coerced.append(
            StatedStance(
                domain=domain,
                summary=summary,
                expected_direction=raw_dir,
                topic_tags=tags,
                vote_ids=vote_ids,
                source_url=str(entry["source_url"]).strip() if entry.get("source_url") else None,
                claim_id=str(entry["claim_id"]).strip() if entry.get("claim_id") else None,
            )
        )
    return coerced


def _direction_to_sign(direction: Literal["for", "against", "neutral"] | float | str) -> float:
    """Convert a stated stance direction into ``+1.0``, ``-1.0``, or ``0.0``."""
    if isinstance(direction, bool):
        raise TypeError("Boolean is not a valid stance direction")
    if isinstance(direction, (int, float)):
        if not math.isfinite(direction):
            raise ValueError(f"Stated stance direction must be finite, got {direction!r}")
        if direction > 0:
            return 1.0
        if direction < 0:
            return -1.0
        return 0.0
    folded = _strip_accents_lower(str(direction))
    if folded in ("for", "pour", "yes", "oui", "support", "favorable", "+1", "1"):
        return 1.0
    if folded in ("against", "contre", "no", "non", "oppose", "defavorable", "-1"):
        return -1.0
    if folded in ("neutral", "neutre", "mixed", "nuanced", "0"):
        return 0.0
    raise ValueError(f"Unsupported stated stance direction: {direction!r}")


def _build_domain_summaries(
    status: ConsistencyStatus,
    aligned_count: int,
    contradicted_count: int,
    abstain_count: int,
    *,
    neutral_decisive_count: int = 0,
) -> tuple[str, str]:
    """Generate clean bilingual summaries (with Imprimerie nationale FR typography)."""
    total = aligned_count + contradicted_count + abstain_count + neutral_decisive_count
    if status == "no_vote_record":
        fr = "Aucun scrutin parlementaire correspondant trouvé pour ce domaine."
        en = "No matching parliamentary roll-call vote record found for this domain."
        return format_french_typography(fr), en

    if status == "aligned":
        fr = (
            f"Cohérent : {aligned_count} vote(s) aligné(s) sur {total} scrutin(s) analysé(s)"
            f" ({abstain_count} abstention(s) ou absence(s))."
        )
        en = (
            f"Aligned: {aligned_count} aligned vote(s) out of {total} matched ballot(s)"
            f" ({abstain_count} abstention(s) or absence(s))."
        )
    elif status == "contradicted":
        fr = (
            f"Contradiction constatée : {contradicted_count} vote(s) opposé(s) à la position"
            f" déclarée sur {total} scrutin(s) analysé(s)."
        )
        en = (
            f"Contradicted: {contradicted_count} vote(s) opposing the stated position"
            f" across {total} matched ballot(s)."
        )
    elif neutral_decisive_count > 0:
        fr = (
            f"Position déclarée neutre : {neutral_decisive_count} vote(s) décisif(s) recensé(s)"
            f" et {abstain_count} abstention(s) ou absence(s) sur {total} scrutin(s) analysé(s)."
        )
        en = (
            f"Neutral stated stance: {neutral_decisive_count} decisive vote(s) recorded"
            f" and {abstain_count} abstention(s) or absence(s) across {total} matched ballot(s)."
        )
    else:
        fr = (
            f"Bilan nuancé : {aligned_count} vote(s) aligné(s), {contradicted_count} vote(s)"
            f" en contradiction et {abstain_count} abstention(s) ou absence(s)."
        )
        en = (
            f"Nuanced record: {aligned_count} aligned vote(s), {contradicted_count}"
            f" contradicting vote(s), and {abstain_count} abstention(s) or absence(s)."
        )
    return format_french_typography(fr), en


def compare_program_vs_votes(
    candidate_id: str,
    stated_stances: Sequence[StatedStance | Mapping[str, Any]]
    | Mapping[PolicyDomain | str, StatedStance | Mapping[str, Any]],
    vote_records: Sequence[VoteRecord],
) -> dict[str, Any]:
    """Compare a candidate's stated program stances against parliamentary/EU voting records.

    Consistency classification rules per domain:
    - ``no_vote_record``: zero roll-call votes matched for the candidate in that domain/topic.
    - ``aligned``: at least one decisive vote, zero contradicting votes, and strictly more
      aligned votes than abstentions/absences.
    - ``contradicted``: at least one contradicting decisive vote and zero aligned votes.
    - ``nuanced``: mixed decisive votes (both aligned and contradicting), neutral stated
      stance with decisive votes, or only/mostly abstentions and absences.

    Args:
        candidate_id: Canonical candidate slug to evaluate.
        stated_stances: Sequence of ``StatedStance`` / dicts or mapping keyed by
            ``PolicyDomain`` (or domain slug).
        vote_records: Candidate (or multi-candidate) parliamentary ``VoteRecord`` sequence.
            Records belonging to other candidates are automatically ignored.

    Returns:
        Structured dictionary containing:
        - ``candidate_id``: candidate slug
        - ``overall_status``: aggregated ``ConsistencyStatus`` across evaluated stances
        - ``total_domains_checked``: count of evaluated stances/domains
        - ``total_votes_matched``: total matched roll-call votes
        - ``status_counts``: per-status counts dict
        - ``by_domain``: dict mapping ``PolicyDomain.value`` -> ``ConsistencyCheckResult``
        - ``results``: ordered list of ``ConsistencyCheckResult``
        - ``discrepancy_citations``: deduplicated list of structured citation dicts for all
          contradicting votes
        - ``summary_fr`` & ``summary_en``: bilingual overall summaries
    """
    if not candidate_id.strip():
        raise ValueError("candidate_id must be non-empty")

    stances = _coerce_stated_stances(stated_stances)
    candidate_votes = [v for v in vote_records if v.candidate_id == candidate_id]

    results: list[ConsistencyCheckResult] = []
    by_domain: dict[str, ConsistencyCheckResult] = {}
    all_discrepancy_citations: list[dict[str, Any]] = []
    seen_discrepancy_ids: set[str] = set()

    for stance in stances:
        if stance.vote_ids:
            wanted = set(stance.vote_ids)
            matched = [v for v in candidate_votes if v.vote_id in wanted]
        else:
            domain_votes = [v for v in candidate_votes if v.domain == stance.domain]
            if stance.topic_tags:
                tag_set = set(stance.topic_tags)
                matched = [v for v in domain_votes if tag_set.intersection(v.topic_tags)]
            else:
                matched = domain_votes

        stance_sign = _direction_to_sign(stance.expected_direction)
        supporting: list[VoteRecord] = []
        discrepancies: list[VoteRecord] = []
        abstains: list[VoteRecord] = []
        neutral_decisive: list[VoteRecord] = []

        for vote in matched:
            if vote.position in ("abstain", "absent", "non_voting"):
                abstains.append(vote)
                continue

            vote_sign = 1.0 if vote.position == "for" else -1.0
            effective_sign = vote_sign * vote.bill_polarity

            if stance_sign == 0.0:
                # Neutral stated stance: keep decisive votes distinct from true abstentions.
                neutral_decisive.append(vote)
            elif effective_sign * stance_sign > 0:
                supporting.append(vote)
            else:
                discrepancies.append(vote)

        decisive_count = len(supporting) + len(discrepancies)
        alignment_ratio = (
            round(len(supporting) / decisive_count, 4) if decisive_count > 0 else None
        )

        if not matched:
            status: ConsistencyStatus = "no_vote_record"
        elif decisive_count == 0:
            status = "nuanced"
        elif len(discrepancies) == 0:
            status = "aligned" if len(supporting) > len(abstains) else "nuanced"
        elif len(supporting) == 0:
            status = "contradicted"
        else:
            status = "nuanced"

        discrepancy_citations = tuple(v.to_citation_dict() for v in discrepancies)
        for cit in discrepancy_citations:
            if cit["vote_id"] not in seen_discrepancy_ids:
                seen_discrepancy_ids.add(cit["vote_id"])
                all_discrepancy_citations.append(cit)

        summary_fr, summary_en = _build_domain_summaries(
            status=status,
            aligned_count=len(supporting),
            contradicted_count=len(discrepancies),
            abstain_count=len(abstains),
            neutral_decisive_count=len(neutral_decisive),
        )

        domain_result = ConsistencyCheckResult(
            candidate_id=candidate_id,
            domain=stance.domain,
            status=status,
            stated_stance_summary=stance.summary,
            matched_vote_count=len(matched),
            aligned_vote_count=len(supporting),
            contradicted_vote_count=len(discrepancies),
            abstain_or_absent_count=len(abstains),
            alignment_ratio=alignment_ratio,
            supporting_votes=tuple(supporting),
            discrepancy_votes=tuple(discrepancies),
            abstain_or_absent_votes=tuple(abstains),
            neutral_context_votes=tuple(neutral_decisive),
            discrepancy_citations=discrepancy_citations,
            summary_fr=summary_fr,
            summary_en=summary_en,
        )
        results.append(domain_result)
        by_domain[stance.domain.value] = domain_result

    status_counts: dict[ConsistencyStatus, int] = {
        "aligned": sum(1 for r in results if r.status == "aligned"),
        "contradicted": sum(1 for r in results if r.status == "contradicted"),
        "nuanced": sum(1 for r in results if r.status == "nuanced"),
        "no_vote_record": sum(1 for r in results if r.status == "no_vote_record"),
    }

    non_empty_statuses = {r.status for r in results if r.status != "no_vote_record"}
    if not non_empty_statuses:
        overall_status: ConsistencyStatus = "no_vote_record"
    elif non_empty_statuses == {"aligned"}:
        overall_status = "aligned"
    elif non_empty_statuses == {"contradicted"}:
        overall_status = "contradicted"
    else:
        overall_status = "nuanced"

    total_votes_matched = sum(r.matched_vote_count for r in results)
    overall_fr = format_french_typography(
        f"Synthèse votes vs programme ({len(results)} domaine(s)) : "
        f"{status_counts['aligned']} aligné(s), {status_counts['contradicted']} contredit(s), "
        f"{status_counts['nuanced']} nuancé(s), {status_counts['no_vote_record']} sans scrutin."
    )
    overall_en = (
        f"Program vs. voting summary ({len(results)} domain(s)): "
        f"{status_counts['aligned']} aligned, {status_counts['contradicted']} contradicted, "
        f"{status_counts['nuanced']} nuanced, {status_counts['no_vote_record']} with no record."
    )

    return {
        "candidate_id": candidate_id,
        "overall_status": overall_status,
        "total_domains_checked": len(results),
        "total_votes_matched": total_votes_matched,
        "status_counts": status_counts,
        "by_domain": by_domain,
        "results": results,
        "discrepancy_citations": all_discrepancy_citations,
        "summary_fr": overall_fr,
        "summary_en": overall_en,
    }


__all__ = [
    "ASSEMBLEE_SCRUTINS_ZIP_URL",
    "Chamber",
    "ConsistencyCheckResult",
    "ConsistencyStatus",
    "DATAN_BASE_URL",
    "DEFAULT_HTTP_TIMEOUT_SEC",
    "EP_API_V2_BASE_URL",
    "HOWTHEYVOTE_BASE_URL",
    "NOSDEPUTES_BASE_URL",
    "NOSPARLEMENTAIRES_DATASET_URL",
    "ParliamentaryVoteClient",
    "SENAT_API_BASE_URL",
    "SENAT_BASE_URL",
    "SENAT_WEB_BASE_URL",
    "StatedStance",
    "VotePosition",
    "VoteRecord",
    "build_senat_scrutin_url",
    "coerce_policy_domain",
    "compare_program_vs_votes",
    "infer_policy_domain",
    "normalize_vote_position",
    "parse_assemblee_scrutin_json",
    "parse_assemblee_scrutins_payload",
    "parse_datan_votes",
    "parse_ep_api_v2_votes",
    "parse_ep_rcv_xml",
    "parse_howtheyvote_bulk_csv",
    "parse_howtheyvote_votes",
    "parse_nosdeputes_votes",
    "parse_senat_scrutin_html",
    "parse_senat_votes",
]
