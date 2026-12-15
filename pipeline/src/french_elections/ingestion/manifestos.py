"""Manifesto & raw claim ingestion, pre-manifesto tagging, and longitudinal versioning (D15, D16).

Implements:
- Pre-manifesto context tagging (`classify_manifesto_source_type`, `tag_pre_manifesto_context`)
  cleanly separating 2022–2026 ``party_platform`` sources from official 2027
  ``official_program`` manifestos per D15.
- Raw claim ingestion & normalization (`ingest_raw_claim`, `normalize_and_lint_french_quote`)
  enforcing verbatim French quote, statement date, source URL, optional Wayback archive URL,
  and *Imprimerie nationale* French micro-typography via ``typography.check_french_typography``.
- Immutable longitudinal claim versioning (`append_claim_revision`) preserving the complete
  historical ``revisions[]`` chain without mutating prior verdicts or primary quotes (D16).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any, Final, Literal
from urllib.parse import urlparse
from uuid import UUID, uuid4

from french_elections.schemas import (
    BilingualText,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimRevision,
    ClaimSourceType,
    ClaimType,
    PolicyDomain,
)
from french_elections.typography import (
    TypographyIssue,
    check_french_typography,
    format_french_typography,
)

PRE_MANIFESTO_START_YEAR: Final[int] = 2022
PRE_MANIFESTO_END_YEAR: Final[int] = 2026
OFFICIAL_2027_ELECTION_YEAR: Final[int] = 2027
WAYBACK_PREFIX: Final[str] = "https://web.archive.org/web/*/"

ARCHIVE_SNAPSHOT_HOSTS: Final[frozenset[str]] = frozenset(
    {
        "web.archive.org",
        "archive.is",
        "archive.ph",
        "archive.today",
        "archive.md",
        "perma.cc",
        "ghostarchive.org",
    }
)

ContextPeriod = Literal["pre_manifesto_2022_2026", "official_program_2027", "other_source"]


@dataclass(frozen=True, slots=True)
class PreManifestoContextTag:
    """Explicit contextual tag separating 2022–2026 party platforms from 2027 manifestos (D15).

    Attributes:
        source_type: Canonical ``ClaimSourceType`` assigned to the source.
        is_pre_manifesto: ``True`` when the source represents 2022–2026 pre-manifesto
            party-platform context rather than an official 2027 presidential manifesto.
        context_period: Machine-readable period bucket.
        statement_year: Calendar year of the source document/statement.
        badge: Short bilingual UI badge label (FR & EN).
        disclosure_note: Bilingual contextual note displayed to readers.
        document_title: Optional document title.
    """

    source_type: ClaimSourceType
    is_pre_manifesto: bool
    context_period: ContextPeriod
    statement_year: int
    badge: BilingualText
    disclosure_note: BilingualText
    document_title: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize the context tag to a JSON-ready dictionary."""
        return {
            "source_type": self.source_type.value,
            "is_pre_manifesto": self.is_pre_manifesto,
            "context_period": self.context_period,
            "statement_year": self.statement_year,
            "badge": self.badge.model_dump(),
            "disclosure_note": self.disclosure_note.model_dump(),
            "document_title": self.document_title,
        }


@dataclass(frozen=True, slots=True)
class RawClaimInput:
    """Unnormalized primary claim payload entering Stage 1 ingestion.

    Attributes:
        candidate_id: Candidate slug matching ``schemas.Candidate.id``.
        domain: Policy domain enum or string slug.
        claim_type: Epistemic claim type enum or string slug.
        verbatim_quote_fr: Exact French verbatim quote from the primary source.
        verbatim_quote_en: Faithful English translation of the verbatim quote.
        statement_date: Date the statement/document was published or spoken.
        source_url: Primary HTTP(S) source URL.
        neutral_proposition_fr: Candidate-masked neutral empirical proposition (FR).
        neutral_proposition_en: Candidate-masked neutral empirical proposition (EN).
        source_type: Optional explicit ``ClaimSourceType``; auto-classified if omitted.
        is_official_2027_manifesto: Explicit flag confirming an official 2027 presidential
            manifesto (allows official 2027 programs released in late 2026).
        archive_url: Optional archived snapshot URL (e.g. Wayback Machine).
        claim_id: Optional stable claim identifier (auto-generated if omitted).
        blind_id: Optional opaque UUID (fresh ``uuid4()`` generated if omitted).
        youtube_video_id: Optional 11-character YouTube video ID.
        youtube_timestamp_seconds: Optional verified YouTube start timestamp in seconds.
        document_title: Optional title of the source manifesto/platform document.
    """

    candidate_id: str
    domain: PolicyDomain | str
    claim_type: ClaimType | str
    verbatim_quote_fr: str
    verbatim_quote_en: str
    statement_date: date | str
    source_url: str
    neutral_proposition_fr: str
    neutral_proposition_en: str
    source_type: ClaimSourceType | str | None = None
    is_official_2027_manifesto: bool = False
    archive_url: str | None = None
    claim_id: str | None = None
    blind_id: UUID | str | None = None
    youtube_video_id: str | None = None
    youtube_timestamp_seconds: int | None = None
    document_title: str | None = None


@dataclass(frozen=True, slots=True)
class ClaimIngestionResult:
    """Validated ``Claim`` record paired with typography & provenance ingestion metadata.

    Attributes:
        claim: Validated Pydantic v2 ``Claim`` model ready for Stage 2/3 blinding.
        typography_issues_before: *Imprimerie nationale* lint issues detected prior to
            normalization across French quote and neutral proposition.
        typography_issues_after: Remaining French typography lint issues after normalization
            (e.g. Anglo decimals requiring human review).
        pre_manifesto_tag: Pre-manifesto vs. official-2027 context tag (for program/platform
            sources), or ``None`` for non-manifesto streams.
        archive_url_verified_host: ``True`` if ``claim.archive_url`` uses a recognized web
            archiving service (Wayback Machine, Perma.cc, Archive.today, etc.).
        wayback_lookup_url: Reference Wayback Machine calendar lookup URL for archiving
            workflows (never stored as a fabricated snapshot).
    """

    claim: Claim
    typography_issues_before: tuple[TypographyIssue, ...]
    typography_issues_after: tuple[TypographyIssue, ...]
    pre_manifesto_tag: PreManifestoContextTag | None
    archive_url_verified_host: bool
    wayback_lookup_url: str


# ---------------------------------------------------------------------------
# Archive URL & French typography helpers
# ---------------------------------------------------------------------------


def _parse_statement_date(raw_date: date | str) -> date:
    """Parse and validate a statement date from ``datetime.date`` or ISO ``YYYY-MM-DD``."""
    if isinstance(raw_date, datetime):
        return raw_date.date()
    if isinstance(raw_date, date):
        return raw_date
    cleaned = raw_date.strip()
    if not cleaned:
        raise ValueError("statement_date must be a valid ISO date (YYYY-MM-DD)")
    return date.fromisoformat(cleaned)


def is_archive_snapshot_url(url: str) -> bool:
    """Return ``True`` if ``url`` points to a recognized web-archiving snapshot host."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in ARCHIVE_SNAPSHOT_HOSTS


def build_wayback_lookup_url(source_url: str) -> str:
    """Build a Wayback Machine calendar lookup URL for a primary source URL."""
    cleaned = source_url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid HTTP(S) source_url: {source_url!r}")
    return f"{WAYBACK_PREFIX}{cleaned}"


def normalize_and_lint_french_quote(
    text: str,
    *,
    auto_format: bool = True,
) -> tuple[str, tuple[TypographyIssue, ...], tuple[TypographyIssue, ...]]:
    """Lint and optionally normalize French micro-typography using ``typography`` utilities.

    Args:
        text: Raw French quote or proposition text.
        auto_format: When ``True`` (default), applies ``format_french_typography`` to
            normalize ``\\u202F`` before high punctuation and French guillemets while
            preserving every word verbatim.

    Returns:
        Tuple ``(normalized_text, issues_before, issues_after)``.

    Raises:
        ValueError: If ``text`` is empty or whitespace-only.
    """
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        raise ValueError("French text cannot be empty")

    issues_before = tuple(check_french_typography(cleaned))
    normalized = format_french_typography(cleaned) if auto_format else cleaned
    issues_after = tuple(check_french_typography(normalized))
    return normalized, issues_before, issues_after


# ---------------------------------------------------------------------------
# Pre-manifesto vs. Official 2027 Program tagging (D15)
# ---------------------------------------------------------------------------


def classify_manifesto_source_type(
    statement_date: date | str,
    *,
    is_official_2027_manifesto: bool = False,
    source_type_hint: ClaimSourceType | str | None = None,
) -> ClaimSourceType:
    """Classify a document into ``party_platform`` (2022–2026) vs. ``official_program`` (2027).

    Enforces D15 provenance discipline:
    - Non-manifesto hints (``public_statement``, ``parliamentary_record``) are preserved.
    - Documents published prior to 2026 cannot be marked ``official_program`` for the 2027
      presidential election.
    - 2022–2026 party documents default to ``ClaimSourceType.PARTY_PLATFORM`` (clearly
      labeled pre-manifesto context) unless explicitly flagged ``is_official_2027_manifesto=True``
      for a late-2026 official 2027 manifesto launch.
    - 2027+ program documents default to ``ClaimSourceType.OFFICIAL_PROGRAM`` unless
      explicitly tagged ``party_platform``.

    Args:
        statement_date: Publication or release date of the source document.
        is_official_2027_manifesto: Explicit attestation that a late-2026 or 2027 document
            is the candidate's official 2027 presidential manifesto.
        source_type_hint: Optional explicit ``ClaimSourceType`` or string value.

    Returns:
        Resolved ``ClaimSourceType``.

    Raises:
        ValueError: If a pre-2026 source is erroneously tagged as an official 2027 program
            or if ``source_type_hint`` is unknown.
    """
    parsed_date = _parse_statement_date(statement_date)
    hint: ClaimSourceType | None = None
    if source_type_hint is not None:
        hint = (
            source_type_hint
            if isinstance(source_type_hint, ClaimSourceType)
            else ClaimSourceType(source_type_hint.strip().lower())
        )

    if hint in (ClaimSourceType.PUBLIC_STATEMENT, ClaimSourceType.PARLIAMENTARY_RECORD):
        return hint

    requests_official = is_official_2027_manifesto or hint == ClaimSourceType.OFFICIAL_PROGRAM
    if requests_official:
        if parsed_date.year < PRE_MANIFESTO_END_YEAR:
            raise ValueError(
                f"Source dated {parsed_date.isoformat()} predates 2026 and must be classified "
                "as 'party_platform' (pre-manifesto context), not 'official_program' (D15)"
            )
        return ClaimSourceType.OFFICIAL_PROGRAM

    if hint == ClaimSourceType.PARTY_PLATFORM:
        return ClaimSourceType.PARTY_PLATFORM

    if PRE_MANIFESTO_START_YEAR <= parsed_date.year <= PRE_MANIFESTO_END_YEAR:
        return ClaimSourceType.PARTY_PLATFORM
    if parsed_date.year >= OFFICIAL_2027_ELECTION_YEAR:
        return ClaimSourceType.OFFICIAL_PROGRAM
    return ClaimSourceType.PARTY_PLATFORM


def tag_pre_manifesto_context(
    statement_date: date | str,
    *,
    source_type: ClaimSourceType | str | None = None,
    is_official_2027_manifesto: bool = False,
    document_title: str | None = None,
) -> PreManifestoContextTag:
    """Create a bilingual pre-manifesto context tag distinguishing 2022–2026 vs. 2027 sources.

    Args:
        statement_date: Source date (``datetime.date`` or ISO ``YYYY-MM-DD``).
        source_type: Optional explicit ``ClaimSourceType`` hint.
        is_official_2027_manifesto: Whether the document is an official 2027 presidential
            manifesto.
        document_title: Optional document title for editorial provenance.

    Returns:
        Structured ``PreManifestoContextTag`` with clean *Imprimerie nationale* French copy.
    """
    parsed_date = _parse_statement_date(statement_date)
    resolved_type = classify_manifesto_source_type(
        parsed_date,
        is_official_2027_manifesto=is_official_2027_manifesto,
        source_type_hint=source_type,
    )
    cleaned_title = document_title.strip() if document_title and document_title.strip() else None

    if resolved_type == ClaimSourceType.PARTY_PLATFORM:
        badge = BilingualText(
            fr=format_french_typography(
                f"Contexte pré-programme ({parsed_date.year}) : plateforme de parti"
            ),
            en=f"Pre-manifesto context ({parsed_date.year}): party platform",
        )
        note = BilingualText(
            fr=format_french_typography(
                "Source issue d'une plateforme de parti (2022–2026), présentée à titre de "
                "contexte pré-programme en attendant le programme officiel présidentiel 2027."
            ),
            en=(
                "Sourced from a 2022–2026 party platform, clearly labeled as pre-manifesto "
                "context until the candidate's official 2027 presidential program is released."
            ),
        )
        return PreManifestoContextTag(
            source_type=resolved_type,
            is_pre_manifesto=True,
            context_period="pre_manifesto_2022_2026",
            statement_year=parsed_date.year,
            badge=badge,
            disclosure_note=note,
            document_title=cleaned_title,
        )

    if resolved_type == ClaimSourceType.OFFICIAL_PROGRAM:
        badge = BilingualText(
            fr="Programme officiel présidentiel 2027",
            en="Official 2027 presidential program",
        )
        note = BilingualText(
            fr=format_french_typography(
                f"Source issue du programme officiel pour l'élection présidentielle 2027 "
                f"(publié en {parsed_date.year})."
            ),
            en=(
                f"Sourced from the candidate's official 2027 presidential election manifesto "
                f"(published in {parsed_date.year})."
            ),
        )
        return PreManifestoContextTag(
            source_type=resolved_type,
            is_pre_manifesto=False,
            context_period="official_program_2027",
            statement_year=parsed_date.year,
            badge=badge,
            disclosure_note=note,
            document_title=cleaned_title,
        )

    badge = BilingualText(
        fr=format_french_typography(f"Autre source primaire ({parsed_date.year})"),
        en=f"Other primary source ({parsed_date.year})",
    )
    note = BilingualText(
        fr=format_french_typography(
            f"Déclaration issue du flux « {resolved_type.value} » ({parsed_date.isoformat()})."
        ),
        en=(
            f"Statement ingested from the '{resolved_type.value}' stream "
            f"({parsed_date.isoformat()})."
        ),
    )
    return PreManifestoContextTag(
        source_type=resolved_type,
        is_pre_manifesto=False,
        context_period="other_source",
        statement_year=parsed_date.year,
        badge=badge,
        disclosure_note=note,
        document_title=cleaned_title,
    )


# ---------------------------------------------------------------------------
# Raw claim ingestion & normalization (D15, D16)
# ---------------------------------------------------------------------------


def _coerce_raw_claim_input(raw: RawClaimInput | Mapping[str, Any]) -> RawClaimInput:
    """Coerce a mapping or ``RawClaimInput`` into a typed ``RawClaimInput``."""
    if isinstance(raw, RawClaimInput):
        return raw
    if not isinstance(raw, Mapping):
        raise TypeError(f"Expected RawClaimInput or Mapping, got {type(raw).__name__}")

    required_fields = (
        "candidate_id",
        "domain",
        "claim_type",
        "verbatim_quote_fr",
        "verbatim_quote_en",
        "statement_date",
        "source_url",
        "neutral_proposition_fr",
        "neutral_proposition_en",
    )
    missing = [field for field in required_fields if field not in raw or raw[field] is None]
    if missing:
        raise ValueError(f"Missing required raw claim fields: {', '.join(missing)}")

    return RawClaimInput(
        candidate_id=str(raw["candidate_id"]),
        domain=raw["domain"],
        claim_type=raw["claim_type"],
        verbatim_quote_fr=str(raw["verbatim_quote_fr"]),
        verbatim_quote_en=str(raw["verbatim_quote_en"]),
        statement_date=raw["statement_date"],
        source_url=str(raw["source_url"]),
        neutral_proposition_fr=str(raw["neutral_proposition_fr"]),
        neutral_proposition_en=str(raw["neutral_proposition_en"]),
        source_type=raw.get("source_type"),
        is_official_2027_manifesto=bool(raw.get("is_official_2027_manifesto", False)),
        archive_url=str(raw["archive_url"]).strip() if raw.get("archive_url") else None,
        claim_id=str(raw["claim_id"]).strip() if raw.get("claim_id") else None,
        blind_id=raw.get("blind_id"),
        youtube_video_id=(
            str(raw["youtube_video_id"]).strip() if raw.get("youtube_video_id") else None
        ),
        youtube_timestamp_seconds=raw.get("youtube_timestamp_seconds"),
        document_title=str(raw["document_title"]).strip() if raw.get("document_title") else None,
    )


def _generate_deterministic_claim_id(
    candidate_id: str,
    domain: PolicyDomain,
    statement_date: date,
    verbatim_quote_fr: str,
) -> str:
    """Create a readable, collision-resistant claim ID from immutable source attributes."""
    digest = hashlib.sha256(
        f"{candidate_id}|{domain.value}|{statement_date.isoformat()}|{verbatim_quote_fr}".encode()
    ).hexdigest()[:8]
    return f"clm-{candidate_id}-{statement_date.year}-{digest}"


def ingest_raw_claim(
    raw: RawClaimInput | Mapping[str, Any],
    *,
    auto_format_typography: bool = True,
    strict_typography: bool = False,
) -> ClaimIngestionResult:
    """Ingest, normalize, lint, tag, and validate a primary candidate claim (D15, D16).

    Enforces:
    - Non-empty verbatim French quote and English translation.
    - Valid ``statement_date`` and HTTP(S) ``source_url`` (plus optional Wayback/archive URL).
    - *Imprimerie nationale* French micro-typography check via ``check_french_typography``.
    - Explicit pre-manifesto context tagging for 2022–2026 ``party_platform`` vs.
      official 2027 ``official_program`` streams.
    - Full Pydantic v2 ``Claim`` schema validation.

    Args:
        raw: ``RawClaimInput`` instance or raw dictionary.
        auto_format_typography: Whether to normalize French spacing & guillemets using
            ``format_french_typography`` before constructing ``Claim``.
        strict_typography: When ``True``, raises ``ValueError`` if any French typography
            lint issues remain after normalization (e.g. Anglo decimals like ``3.5``).

    Returns:
        ``ClaimIngestionResult`` holding the validated ``Claim`` and audit metadata.

    Raises:
        ValueError: On missing/invalid provenance fields, pre-2026 official_program misuse,
            or unresolved typography issues when ``strict_typography=True``.
    """
    item = _coerce_raw_claim_input(raw)

    parsed_date = _parse_statement_date(item.statement_date)
    domain = (
        item.domain
        if isinstance(item.domain, PolicyDomain)
        else PolicyDomain(item.domain.strip().lower())
    )
    claim_type = (
        item.claim_type
        if isinstance(item.claim_type, ClaimType)
        else ClaimType(item.claim_type.strip().lower())
    )

    quote_fr, quote_issues_before, quote_issues_after = normalize_and_lint_french_quote(
        item.verbatim_quote_fr,
        auto_format=auto_format_typography,
    )
    prop_fr, prop_issues_before, prop_issues_after = normalize_and_lint_french_quote(
        item.neutral_proposition_fr,
        auto_format=auto_format_typography,
    )

    issues_before = quote_issues_before + prop_issues_before
    issues_after = quote_issues_after + prop_issues_after

    if strict_typography and issues_after:
        rendered = "; ".join(str(issue) for issue in issues_after)
        raise ValueError(f"French typography violations remain after normalization: {rendered}")

    source_url = item.source_url.strip()
    wayback_lookup = build_wayback_lookup_url(source_url)
    archive_url = item.archive_url.strip() if item.archive_url else None
    archive_verified = is_archive_snapshot_url(archive_url) if archive_url else False

    resolved_source_type = classify_manifesto_source_type(
        parsed_date,
        is_official_2027_manifesto=item.is_official_2027_manifesto,
        source_type_hint=item.source_type,
    )
    pre_manifesto_tag: PreManifestoContextTag | None = None
    if resolved_source_type in (ClaimSourceType.PARTY_PLATFORM, ClaimSourceType.OFFICIAL_PROGRAM):
        pre_manifesto_tag = tag_pre_manifesto_context(
            parsed_date,
            source_type=resolved_source_type,
            is_official_2027_manifesto=item.is_official_2027_manifesto,
            document_title=item.document_title,
        )

    claim_id = (
        item.claim_id.strip()
        if item.claim_id and item.claim_id.strip()
        else _generate_deterministic_claim_id(
            candidate_id=item.candidate_id.strip(),
            domain=domain,
            statement_date=parsed_date,
            verbatim_quote_fr=quote_fr,
        )
    )
    if item.blind_id is None:
        blind_uuid = uuid4()
    elif isinstance(item.blind_id, UUID):
        blind_uuid = item.blind_id
    else:
        blind_uuid = UUID(str(item.blind_id))

    claim = Claim(
        id=claim_id,
        blind_id=blind_uuid,
        candidate_id=item.candidate_id.strip(),
        domain=domain,
        source_type=resolved_source_type,
        claim_type=claim_type,
        verbatim_quote_fr=quote_fr,
        verbatim_quote_en=" ".join(item.verbatim_quote_en.strip().split()),
        source_url=source_url,  # type: ignore[arg-type]
        archive_url=archive_url,  # type: ignore[arg-type]
        youtube_video_id=item.youtube_video_id,
        youtube_timestamp_seconds=item.youtube_timestamp_seconds,
        statement_date=parsed_date,
        neutral_proposition=BilingualText(
            fr=prop_fr,
            en=" ".join(item.neutral_proposition_en.strip().split()),
        ),
    )

    return ClaimIngestionResult(
        claim=claim,
        typography_issues_before=issues_before,
        typography_issues_after=issues_after,
        pre_manifesto_tag=pre_manifesto_tag,
        archive_url_verified_host=archive_verified,
        wayback_lookup_url=wayback_lookup,
    )


# ---------------------------------------------------------------------------
# Immutable longitudinal claim versioning (D16)
# ---------------------------------------------------------------------------


def append_claim_revision(
    existing_claim: Claim,
    updated_evaluation: ClaimEvaluation | None,
    reason_fr: str,
    reason_en: str,
    new_source_url: str | None = None,
    *,
    new_archive_url: str | None = None,
    new_citations: Sequence[Citation] | None = None,
    revised_at: datetime | None = None,
    revision_id: str | None = None,
    auto_format_typography: bool = True,
) -> Claim:
    """Immutably append a longitudinal revision entry to a ``Claim`` (D16).

    Guarantees full historical auditability without ever mutating ``existing_claim`` or
    overwriting prior revision entries:
    - Preserves ``existing_claim.source_url``, ``verbatim_quote_fr/en``, ``statement_date``,
      ``blind_id``, and every prior entry in ``revisions[]`` untouched.
    - Records ``previous_score``, ``new_score``, ``previous_consensus``, and
      ``new_consensus`` on the appended ``ClaimRevision`` so the entire verdict timeline
      remains reconstructable.
    - Appends any newly verified citations while retaining all historical citations.
    - Re-validates every epistemic invariant on the newly returned ``Claim``.

    Args:
        existing_claim: Original ``Claim`` instance (never modified in place).
        updated_evaluation: New ``ClaimEvaluation`` (or ``None`` for normative claims).
        reason_fr: French explanation of why the claim or verdict was revised.
        reason_en: English explanation of why the claim or verdict was revised.
        new_source_url: Optional URL of the newly published study or program update.
        new_archive_url: Optional Wayback/archive snapshot URL for ``new_source_url``.
        new_citations: Optional additional verified ``Citation`` objects supporting
            ``updated_evaluation``.
        revised_at: Optional explicit UTC timestamp (defaults to ``datetime.now(UTC)``).
        revision_id: Optional explicit revision ID (defaults to
            ``"<claim_id>-rev-<NNN>"``).
        auto_format_typography: Whether to normalize ``reason_fr`` using
            ``format_french_typography``.

    Returns:
        A brand-new validated ``Claim`` instance with the appended ``ClaimRevision``.

    Raises:
        ValueError: If ``reason_fr``/``reason_en`` is blank, ``revision_id`` duplicates an
            existing revision, or ``updated_evaluation`` violates ``Claim`` epistemic rules.
    """
    formatted_reason_fr, _, _ = normalize_and_lint_french_quote(
        reason_fr,
        auto_format=auto_format_typography,
    )
    cleaned_reason_en = " ".join(reason_en.strip().split())
    if not cleaned_reason_en:
        raise ValueError("reason_en must be non-empty")

    existing_revisions = [rev.model_copy(deep=True) for rev in existing_claim.revisions]
    existing_rev_ids = {rev.revision_id for rev in existing_revisions}

    if revision_id is not None:
        resolved_rev_id = revision_id.strip()
        if not resolved_rev_id:
            raise ValueError("revision_id cannot be blank")
        if resolved_rev_id in existing_rev_ids:
            raise ValueError(
                f"Duplicate revision_id {resolved_rev_id!r} already exists on claim "
                f"{existing_claim.id!r}"
            )
    else:
        next_num = len(existing_revisions) + 1
        resolved_rev_id = f"{existing_claim.id}-rev-{next_num:03d}"
        while resolved_rev_id in existing_rev_ids:
            next_num += 1
            resolved_rev_id = f"{existing_claim.id}-rev-{next_num:03d}"

    timestamp = revised_at if revised_at is not None else datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)

    prev_eval = existing_claim.evaluation
    previous_score = prev_eval.empirical_support_score if prev_eval is not None else None
    previous_consensus = prev_eval.consensus_strength if prev_eval is not None else None
    new_score = (
        updated_evaluation.empirical_support_score if updated_evaluation is not None else None
    )
    new_consensus = (
        updated_evaluation.consensus_strength if updated_evaluation is not None else None
    )

    revision_entry = ClaimRevision(
        revision_id=resolved_rev_id,
        revised_at=timestamp,
        reason=BilingualText(fr=formatted_reason_fr, en=cleaned_reason_en),
        previous_score=previous_score,
        new_score=new_score,
        previous_consensus=previous_consensus,
        new_consensus=new_consensus,
        source_url=new_source_url.strip() if new_source_url else None,  # type: ignore[arg-type]
        archive_url=new_archive_url.strip() if new_archive_url else None,  # type: ignore[arg-type]
    )

    merged_citations = [cit.model_copy(deep=True) for cit in existing_claim.citations]
    seen_citation_ids = {cit.id for cit in merged_citations}
    if new_citations:
        for cit in new_citations:
            if cit.id not in seen_citation_ids:
                merged_citations.append(cit.model_copy(deep=True))
                seen_citation_ids.add(cit.id)

    payload = existing_claim.model_dump(mode="python")
    payload["evaluation"] = (
        updated_evaluation.model_copy(deep=True) if updated_evaluation is not None else None
    )
    payload["citations"] = merged_citations
    payload["revisions"] = [*existing_revisions, revision_entry]
    payload["editorial_annotations"] = [
        ann.model_copy(deep=True) for ann in existing_claim.editorial_annotations
    ]

    return Claim.model_validate(payload)


def get_verdict_timeline(claim: Claim) -> list[dict[str, Any]]:
    """Reconstruct the chronological verdict progression from a ``Claim``'s revision chain.

    Returns a list starting with the initial recorded verdict (when present) followed by
    each entry in ``claim.revisions``.
    """
    timeline: list[dict[str, Any]] = []
    if claim.revisions:
        first = claim.revisions[0]
        if first.previous_score is not None or first.previous_consensus is not None:
            timeline.append(
                {
                    "stage": "initial",
                    "score": first.previous_score,
                    "consensus": (
                        first.previous_consensus.value
                        if first.previous_consensus is not None
                        else None
                    ),
                }
            )
        for rev in claim.revisions:
            timeline.append(
                {
                    "stage": rev.revision_id,
                    "revised_at": rev.revised_at.isoformat(),
                    "score": rev.new_score,
                    "consensus": (
                        rev.new_consensus.value if rev.new_consensus is not None else None
                    ),
                    "reason_fr": rev.reason.fr,
                    "reason_en": rev.reason.en,
                    "source_url": str(rev.source_url) if rev.source_url else None,
                }
            )
    elif claim.evaluation is not None:
        timeline.append(
            {
                "stage": "initial",
                "evaluated_at": claim.evaluation.evaluated_at.isoformat(),
                "score": claim.evaluation.empirical_support_score,
                "consensus": claim.evaluation.consensus_strength.value,
            }
        )
    return timeline


__all__ = [
    "ARCHIVE_SNAPSHOT_HOSTS",
    "ClaimIngestionResult",
    "ContextPeriod",
    "OFFICIAL_2027_ELECTION_YEAR",
    "PRE_MANIFESTO_END_YEAR",
    "PRE_MANIFESTO_START_YEAR",
    "PreManifestoContextTag",
    "RawClaimInput",
    "WAYBACK_PREFIX",
    "append_claim_revision",
    "build_wayback_lookup_url",
    "classify_manifesto_source_type",
    "get_verdict_timeline",
    "ingest_raw_claim",
    "is_archive_snapshot_url",
    "normalize_and_lint_french_quote",
    "tag_pre_manifesto_context",
]
