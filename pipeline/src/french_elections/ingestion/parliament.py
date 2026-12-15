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

import math
import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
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
HOWTHEYVOTE_BASE_URL: Final[str] = "https://howtheyvote.eu/api"
EP_API_V2_BASE_URL: Final[str] = "https://data.europarl.europa.eu/api/v2"
DEFAULT_HTTP_TIMEOUT_SEC: Final[float] = 15.0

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
            r"\bloi de finances\b",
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
        )
    ),
    PolicyDomain.EUROPE_FOREIGN: tuple(
        re.compile(pattern)
        for pattern in (
            r"\beurope\w*",
            r"\bunion europeenne\b",
            r"\bukraine\b",
            r"\bdefense\b",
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
) -> VoteRecord | None:
    """Parse an official Assemblée nationale 17e législature ``Scrutins.json.zip`` record.

    Extracts the roll-call vote of a specific deputy identified by their official
    ``acteurRef`` (e.g. ``"PA720614"``) across ``pours``, ``contres``, ``abstentions``,
    and ``nonVotants`` buckets.

    Args:
        payload: Deserialized JSON object from an official AN scrutin file
            (either wrapped under ``{"scrutin": {...}}`` or unwrapped).
        actor_pa_id: Official Assemblée nationale actor identifier (e.g. ``"PA720614"``).
        candidate_id: Canonical candidate slug.
        member_name: Human-readable deputy name for attribution.
        domain_override: Optional forced ``PolicyDomain``.

    Returns:
        Normalized ``VoteRecord`` if ``actor_pa_id`` appears in the scrutin, else ``None``.
    """
    scrutin = payload.get("scrutin", payload)
    if not isinstance(scrutin, Mapping):
        return None

    target_pa = actor_pa_id.strip()
    if not target_pa:
        raise ValueError("actor_pa_id must be non-empty")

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
        ("contres", "against"),
        ("abstentions", "abstain"),
        ("nonVotants", "non_voting"),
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
                    matched_group = str(groupe.get("organeRef") or "").strip() or None
                    break
            if matched_position is not None:
                break
        if matched_position is not None:
            break

    if matched_position is None:
        return None

    legislature = str(scrutin.get("legislature") or "17").strip()
    numero = str(scrutin.get("numero") or scrutin.get("uid") or "").strip()
    raw_date = scrutin.get("dateScrutin")
    title = str(scrutin.get("titre") or "").strip()
    if not numero or not raw_date or not title:
        return None

    vote_id = f"an-{legislature}-{numero}" if not numero.startswith("an-") else numero
    source_url = (
        f"https://www.assemblee-nationale.fr/dyn/{legislature}/scrutins/{numero}"
    )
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
        payload: Deserialized JSON payload from ``data.senat.fr``.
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
            or f"https://www.senat.fr/scrutin-public/{session}/scr{numero}.html"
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


def parse_howtheyvote_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    default_term: str = "EP10",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse European Parliament ``howtheyvote.eu`` JSON payloads into ``VoteRecord`` objects.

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
            group = (
                str(grp_obj.get("code") or grp_obj.get("label") or "").strip()
                if isinstance(grp_obj, Mapping)
                else str(grp_obj or "").strip()
            ) or None
        else:
            mep_name = str(raw.get("member_name") or member_name or candidate_id).strip()
            group = str(raw["group"]).strip() if raw.get("group") else None

        term = str(vote_meta.get("term") or raw.get("term") or default_term).strip()
        theme_hint = " ".join(
            str(x)
            for x in (
                title,
                vote_meta.get("description") or "",
                vote_meta.get("reference") or "",
                " ".join(vote_meta.get("geo_areas") or [])
                if isinstance(vote_meta.get("geo_areas"), list)
                else "",
            )
            if x
        )
        explicit_dom = domain_override or raw.get("domain") or vote_meta.get("domain")
        domain = infer_policy_domain(
            theme_hint,
            explicit_domain=explicit_dom,
            default=PolicyDomain.EUROPE_FOREIGN,
        )
        tags = _extract_tags(raw.get("topic_tags") or vote_meta.get("tags"))
        polarity = float(raw.get("bill_polarity", vote_meta.get("bill_polarity", 1.0)))

        records.append(
            VoteRecord(
                vote_id=vote_id,
                chamber="european_parliament",
                legislature_or_term=term,
                vote_date=_parse_iso_date(raw_ts),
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


def parse_ep_api_v2_votes(
    payload: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    *,
    candidate_id: str,
    member_name: str = "",
    default_term: str = "EP10",
    domain_override: PolicyDomain | str | None = None,
) -> list[VoteRecord]:
    """Parse European Parliament Open Data API v2 JSON-LD payloads into ``VoteRecord`` objects.

    Args:
        payload: Deserialized JSON-LD payload from ``data.europarl.europa.eu/api/v2``.
        candidate_id: Canonical candidate slug.
        member_name: Fallback MEP name.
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

    records: list[VoteRecord] = []
    for raw in items:
        raw_id = str(raw.get("identifier") or raw.get("id") or "").strip()
        raw_date = raw.get("activity_date") or raw.get("date")
        title = _extract_localized_str(
            raw.get("activity_label") or raw.get("label") or raw.get("title")
        )
        raw_pos = str(
            raw.get("vote_position") or raw.get("position") or raw.get("decision") or ""
        ).strip()
        if not raw_id or not raw_date or not title or not raw_pos:
            continue

        clean_id = raw_id.rsplit("/", 1)[-1]
        vote_id = clean_id if clean_id.startswith("ep-") else f"ep-v2-{clean_id}"
        position = normalize_vote_position(raw_pos)
        raw_id_url = (
            raw["id"] if isinstance(raw.get("id"), str) and raw["id"].startswith("http") else ""
        )
        source_url = str(
            raw.get("source_url") or raw_id_url or f"{EP_API_V2_BASE_URL}/meetings/{clean_id}"
        ).strip()
        term = str(raw.get("parliamentary_term") or default_term).strip()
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
                vote_date=_parse_iso_date(raw_date),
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
        """Fetch and parse Sénat open data JSON votes for a senator."""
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

    def fetch_howtheyvote_votes(
        self,
        mep_id: str | int,
        *,
        candidate_id: str,
        member_name: str = "",
        term: str = "EP10",
        page_size: int = 100,
        domain_override: PolicyDomain | str | None = None,
    ) -> list[VoteRecord]:
        """Fetch and parse European Parliament votes from ``howtheyvote.eu``.

        Note: For large batch syncs, prefer weekly ``HowTheyVote/data`` GitHub bulk
        releases or the live-verified ``/api/votes`` feed (`fetch_howtheyvote_votes_feed`).
        """
        url = f"{self.howtheyvote_base_url}/members/{mep_id}/votes"
        response = self._client.get(url, params={"page_size": page_size})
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
        """Fetch and parse the live-verified ``howtheyvote.eu/api/votes`` paginated feed."""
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
        """Fetch and parse European Parliament Open Data API v2 votes for an MEP."""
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
    "StatedStance",
    "VotePosition",
    "VoteRecord",
    "coerce_policy_domain",
    "compare_program_vs_votes",
    "infer_policy_domain",
    "normalize_vote_position",
    "parse_assemblee_scrutin_json",
    "parse_datan_votes",
    "parse_ep_api_v2_votes",
    "parse_howtheyvote_votes",
    "parse_nosdeputes_votes",
    "parse_senat_votes",
]
