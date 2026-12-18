"""Open-data dataset and bibliographic citation exporters for `french-elections`.

Implements versioned, deterministic exports powering the Methodology & Open Data tab
(`docs/architecture.md` §2.1 & §3, `docs/decisions.md` D18 & D25):

- Deterministic versioned JSON envelopes (`export_json`, `build_export_envelope`).
- Flat, strongly typed Polars tabular projections for `Candidate`, `Poll`, `Claim`,
  `TopicBrief`, and `QuizItem`, exporting cleanly to UTF-8 CSV (`export_csv`) and
  Snappy-compressed Parquet (`export_parquet`).
- Multi-dimensional claim filtering (`filter_claims_for_export`) across candidates,
  domains, source types, claim types, evidence tiers, and consensus strengths.
- Academic BibTeX (`export_citations_bibtex`) and APA 7th (`export_citations_apa`)
  citation exporters with DOI/URL deduplication, ASCII key sanitization, BibTeX
  brace-escaping of French accents/special characters, and Tier 4 orientation
  disclosure notes.
- Complete release bundle generator (`export_open_data_bundle`) writing all datasets,
  bibliographies, optional self-audit report, and a SHA-256 `manifest.json`.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections.abc import Collection, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlsplit, urlunsplit

import polars as pl
import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, Field

from french_elections.config import PROJECT_NAME, PROJECT_SLUG, SCHEMA_VERSION
from french_elections.schemas import (
    AuditReport,
    Candidate,
    Citation,
    Claim,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    EvidenceTier,
    PolicyDomain,
    Poll,
    QuizItem,
    QuizTier,
    StrictModel,
    TopicBrief,
)

EntityTypeName = Literal["candidate", "poll", "claim", "topic_brief", "quiz_item"]
ExportFileFormat = Literal["json", "csv", "parquet", "bibtex", "text"]

# ---------------------------------------------------------------------------
# Explicit Polars schemas for flat tabular projections (CSV + Parquet safe)
# ---------------------------------------------------------------------------

CANDIDATE_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "id": pl.String(),
    "name": pl.String(),
    "party": pl.String(),
    "party_short": pl.String(),
    "status": pl.String(),
    "portrait_asset": pl.String(),
    "official_parrainages_qualified": pl.Boolean(),
    "polling_weighted_pct": pl.Float64(),
    "polling_as_of_date": pl.Date(),
    "polling_wave_count_90d": pl.Int64(),
    "polling_institute_count_90d": pl.Int64(),
    "polling_qualifying_waves_90d": pl.Int64(),
    "polling_qualifying_institutes_90d": pl.Int64(),
    "polling_alt_hypothesis_min_pct": pl.Float64(),
    "polling_alt_hypothesis_max_pct": pl.Float64(),
    "polling_scenario_notes_fr": pl.String(),
    "polling_scenario_notes_en": pl.String(),
    "polling_historical_wave_count": pl.Int64(),
    "coord_x": pl.Float64(),
    "coord_y": pl.Float64(),
    "ches_reference_x": pl.Float64(),
    "ches_reference_y": pl.Float64(),
    "ches_delta": pl.Float64(),
    "marpor_reference_x": pl.Float64(),
    "marpor_reference_y": pl.Float64(),
    "marpor_delta": pl.Float64(),
    "veracity_weighted_score": pl.Float64(),
    "veracity_support_tier": pl.String(),
    "veracity_scored_claim_count": pl.Int64(),
    "veracity_insufficient_data_count": pl.Int64(),
    "veracity_normative_claim_count": pl.Int64(),
    "voting_record_summary_fr": pl.String(),
    "voting_record_summary_en": pl.String(),
    "fiscal_summary_fr": pl.String(),
    "fiscal_summary_en": pl.String(),
    "bio_short_fr": pl.String(),
    "bio_short_en": pl.String(),
    "manifesto_url": pl.String(),
    "updated_at": pl.String(),
}

POLL_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "poll_id": pl.String(),
    "pollster": pl.String(),
    "commissioner": pl.String(),
    "fieldwork_start": pl.Date(),
    "fieldwork_end": pl.Date(),
    "publication_date": pl.Date(),
    "sample_size": pl.Int64(),
    "sampling_method": pl.String(),
    "margin_of_error": pl.Float64(),
    "hypothesis_label": pl.String(),
    "is_primary_hypothesis": pl.Boolean(),
    "commission_des_sondages_certified": pl.Boolean(),
    "source_url": pl.String(),
    "archive_url": pl.String(),
    "candidate_id": pl.String(),
    "candidate_name": pl.String(),
    "voting_intention_pct": pl.Float64(),
    "candidate_margin_of_error_pct": pl.Float64(),
    "tested_hypothesis": pl.String(),
}

CLAIM_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "id": pl.String(),
    "blind_id": pl.String(),
    "candidate_id": pl.String(),
    "domain": pl.String(),
    "source_type": pl.String(),
    "claim_type": pl.String(),
    "statement_date": pl.Date(),
    "verbatim_quote_fr": pl.String(),
    "verbatim_quote_en": pl.String(),
    "neutral_proposition_fr": pl.String(),
    "neutral_proposition_en": pl.String(),
    "source_url": pl.String(),
    "archive_url": pl.String(),
    "youtube_video_id": pl.String(),
    "youtube_timestamp_seconds": pl.Int64(),
    "empirical_support_score": pl.Float64(),
    "support_tier": pl.String(),
    "consensus_strength": pl.String(),
    "consensus_weight": pl.Float64(),
    "synthesis_fr": pl.String(),
    "synthesis_en": pl.String(),
    "steelman_fr": pl.String(),
    "steelman_en": pl.String(),
    "counter_evidence_fr": pl.String(),
    "counter_evidence_en": pl.String(),
    "schools_of_thought_count": pl.Int64(),
    "gemini_score": pl.Float64(),
    "claude_score": pl.Float64(),
    "cross_model_score_delta": pl.Float64(),
    "reconciliation_triggered": pl.Boolean(),
    "evaluated_at": pl.String(),
    "citation_count": pl.Int64(),
    "best_evidence_tier": pl.Int64(),
    "citation_ids": pl.String(),
    "citation_dois": pl.String(),
    "revision_count": pl.Int64(),
    "editorial_annotation_count": pl.Int64(),
}

TOPIC_BRIEF_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "id": pl.String(),
    "slug": pl.String(),
    "domain": pl.String(),
    "title_fr": pl.String(),
    "title_en": pl.String(),
    "scientific_question_fr": pl.String(),
    "scientific_question_en": pl.String(),
    "scale_type": pl.String(),
    "unit_fr": pl.String(),
    "unit_en": pl.String(),
    "min_value": pl.Float64(),
    "max_value": pl.Float64(),
    "consensus_low": pl.Float64(),
    "consensus_high": pl.Float64(),
    "ordinal_labels_fr": pl.String(),
    "ordinal_labels_en": pl.String(),
    "literature_summary_fr": pl.String(),
    "literature_summary_en": pl.String(),
    "linked_claim_count": pl.Int64(),
    "linked_claim_ids": pl.String(),
    "citation_count": pl.Int64(),
    "best_evidence_tier": pl.Int64(),
    "citation_ids": pl.String(),
    "updated_at": pl.String(),
}

QUIZ_ITEM_TABLE_SCHEMA: dict[str, pl.DataType] = {
    "id": pl.String(),
    "tier": pl.String(),
    "domain": pl.String(),
    "statement_fr": pl.String(),
    "statement_en": pl.String(),
    "axis_weight_x": pl.Float64(),
    "axis_weight_y": pl.Float64(),
    "polarity": pl.Int64(),
    "information_gain": pl.Float64(),
    "candidate_position_count": pl.Int64(),
    "coded_candidate_count": pl.Int64(),
    "candidate_stances_json": pl.String(),
    "scientific_context_fr": pl.String(),
    "scientific_context_en": pl.String(),
    "linked_topic_brief_ids": pl.String(),
    "linked_claim_ids": pl.String(),
}

# ---------------------------------------------------------------------------
# Export envelope & release manifest schemas
# ---------------------------------------------------------------------------


class ExportEnvelope(StrictModel):
    """Deterministic versioned JSON export envelope for open-data releases."""

    schema_version: str = SCHEMA_VERSION
    exported_at: datetime
    record_count: int = Field(ge=0)
    filters_applied: dict[str, Any] = Field(default_factory=dict)
    records: list[dict[str, Any]] = Field(default_factory=list)


class ManifestFileEntry(StrictModel):
    """Checksum and metadata record for a single exported artifact in a bundle."""

    filename: str
    format: ExportFileFormat
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(ge=0)
    record_count: int | None = Field(default=None, ge=0)


class ExportManifest(StrictModel):
    """Versioned open-data release bundle manifest with per-file SHA-256 checksums."""

    project_name: str = PROJECT_NAME
    project_slug: str = PROJECT_SLUG
    schema_version: str = SCHEMA_VERSION
    exported_at: datetime
    record_counts: dict[str, int] = Field(default_factory=dict)
    files: list[ManifestFileEntry] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Evidence tier descriptions & bibliographic lookup tables
# ---------------------------------------------------------------------------

_EVIDENCE_TIER_DESCRIPTIONS: dict[EvidenceTier, dict[str, str]] = {
    EvidenceTier.TIER_1: {
        "en": "Evidence Tier 1 (Peer-reviewed meta-analysis / systematic review)",
        "fr": "Niveau de preuve 1 (Méta-analyse / revue systématique à comité de lecture)",
    },
    EvidenceTier.TIER_2: {
        "en": "Evidence Tier 2 (Peer-reviewed study / independent public body)",
        "fr": "Niveau de preuve 2 (Étude à comité de lecture / organisme public indépendant)",
    },
    EvidenceTier.TIER_3: {
        "en": "Evidence Tier 3 (Academic working paper / institutional macro model)",
        "fr": "Niveau de preuve 3 (Document de travail académique / modèle institutionnel)",
    },
    EvidenceTier.TIER_4: {
        "en": "Evidence Tier 4 (Think tank / expert commentary)",
        "fr": "Niveau de preuve 4 (Think tank / commentaire d'expert)",
    },
}

_BIBTEX_CHAR_MAP: dict[str, str] = {
    "\\": r"{\textbackslash}",
    "{": r"\{",
    "}": r"\}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "~": r"{\textasciitilde}",
    "^": r"{\textasciicircum}",
    # French & Western European accented characters
    "à": r"{\`a}",
    "À": r"{\`A}",
    "á": r"{\'a}",
    "Á": r"{\'A}",
    "â": r"{\^a}",
    "Â": r"{\^A}",
    "ä": r"{\"a}",
    "Ä": r"{\"A}",
    "ã": r"{\~a}",
    "Ã": r"{\~A}",
    "å": r"{\aa}",
    "Å": r"{\AA}",
    "æ": r"{\ae}",
    "Æ": r"{\AE}",
    "ç": r"{\c{c}}",
    "Ç": r"{\c{C}}",
    "è": r"{\`e}",
    "È": r"{\`E}",
    "é": r"{\'e}",
    "É": r"{\'E}",
    "ê": r"{\^e}",
    "Ê": r"{\^E}",
    "ë": r"{\"e}",
    "Ë": r"{\"E}",
    "ì": r"{\`i}",
    "Ì": r"{\`I}",
    "í": r"{\'i}",
    "Í": r"{\'I}",
    "î": r"{\^i}",
    "Î": r"{\^I}",
    "ï": r"{\"i}",
    "Ï": r"{\"I}",
    "ñ": r"{\~n}",
    "Ñ": r"{\~N}",
    "ò": r"{\`o}",
    "Ò": r"{\`O}",
    "ó": r"{\'o}",
    "Ó": r"{\'O}",
    "ô": r"{\^o}",
    "Ô": r"{\^O}",
    "ö": r"{\"o}",
    "Ö": r"{\"O}",
    "õ": r"{\~o}",
    "Õ": r"{\~O}",
    "ø": r"{\o}",
    "Ø": r"{\O}",
    "œ": r"{\oe}",
    "Œ": r"{\OE}",
    "ù": r"{\`u}",
    "Ù": r"{\`U}",
    "ú": r"{\'u}",
    "Ú": r"{\'U}",
    "û": r"{\^u}",
    "Û": r"{\^U}",
    "ü": r"{\"u}",
    "Ü": r"{\"U}",
    "ý": r"{\'y}",
    "Ý": r"{\'Y}",
    "ÿ": r"{\"y}",
    "Ÿ": r"{\"Y}",
    "ß": r"{\ss}",
    # French & editorial punctuation
    "«": r"{\guillemotleft}",
    "»": r"{\guillemotright}",
    "\u202f": r"\,",
    "\u00a0": "~",
    "—": "---",
    "–": "--",
    "’": "'",
    "‘": "`",
    "“": "``",
    "”": "''",
    "…": r"{\dots}",
    "€": r"{\texteuro}",
    "°": r"{\textdegree}",
    "±": r"{\textpm}",
    "§": r"{\S}",
    "×": r"{\texttimes}",
    "−": "-",
}

_STOP_WORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "au",
        "aux",
        "avec",
        "by",
        "d",
        "dans",
        "de",
        "des",
        "du",
        "en",
        "et",
        "for",
        "from",
        "in",
        "l",
        "la",
        "le",
        "les",
        "of",
        "on",
        "or",
        "ou",
        "par",
        "pour",
        "sur",
        "the",
        "to",
        "un",
        "une",
        "with",
    }
)

_INSTITUTION_PREFIXES: frozenset[str] = frozenset(
    {
        "ademe",
        "agence",
        "assemblee",
        "banque",
        "centre",
        "cepii",
        "cepr",
        "commission",
        "conseil",
        "cour",
        "direction",
        "ecb",
        "european",
        "eurostat",
        "fondation",
        "france",
        "groupe",
        "haut",
        "ifrap",
        "imf",
        "insee",
        "institut",
        "intergovernmental",
        "international",
        "ipbes",
        "ipcc",
        "ipp",
        "ministere",
        "national",
        "nber",
        "observatoire",
        "oecd",
        "ofce",
        "organisation",
        "organization",
        "rte",
        "senat",
        "terra",
        "united",
        "world",
    }
)

_DOI_PREFIX_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_ACRONYM_RE = re.compile(r"\b([A-Z]{2,}(?:[0-9]+|-[A-Z0-9]+)*)\b")
_SURNAME_PARTICLES: frozenset[str] = frozenset(
    {"da", "de", "del", "des", "di", "du", "la", "le", "van", "von"}
)
_NNBSP = "\u202f"


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _utc_now(exported_at: datetime | None = None) -> datetime:
    """Return a timezone-aware UTC datetime, defaulting to current UTC time."""
    if exported_at is None:
        return datetime.now(UTC)
    if exported_at.tzinfo is None:
        return exported_at.replace(tzinfo=UTC)
    return exported_at.astimezone(UTC)


def _format_iso_utc(dt: datetime | None) -> str | None:
    """Format an optional datetime as a canonical ISO-8601 UTC string."""
    if dt is None:
        return None
    normalized = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return normalized.isoformat().replace("+00:00", "Z")


def _normalize_filter_value(value: Any) -> Any:
    """Recursively normalize filter metadata into JSON-safe deterministic structures."""
    if isinstance(value, (PolicyDomain, ClaimSourceType, ClaimType, ConsensusStrength)):
        return value.value
    if isinstance(value, EvidenceTier):
        return int(value)
    if isinstance(value, datetime):
        return _format_iso_utc(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_filter_value(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (set, frozenset)):
        normalized_items = [_normalize_filter_value(item) for item in value]
        return sorted(normalized_items, key=lambda x: str(x))
    if isinstance(value, (list, tuple)):
        return [_normalize_filter_value(item) for item in value]
    return value


def _record_sort_key(record: Any) -> tuple[Any, ...]:
    """Return a deterministic sort key for known schema entities or generic mappings."""
    if isinstance(record, Candidate):
        return (record.id,)
    if isinstance(record, Poll):
        return (record.fieldwork_end.isoformat(), record.id)
    if isinstance(record, Claim):
        return (record.statement_date.isoformat(), record.candidate_id, record.id)
    if isinstance(record, TopicBrief):
        return (record.domain.value, record.slug, record.id)
    if isinstance(record, QuizItem):
        tier_rank = 0 if record.tier == QuizTier.CORE_15 else 1
        return (tier_rank, record.domain.value, record.id)
    if isinstance(record, Citation):
        return _citation_sort_key(record)
    if isinstance(record, BaseModel):
        dumped = record.model_dump(mode="json")
        return (str(dumped.get("id", "")), json.dumps(dumped, sort_keys=True, ensure_ascii=False))
    if isinstance(record, Mapping):
        return (
            str(record.get("id", "")),
            json.dumps(dict(record), sort_keys=True, ensure_ascii=False),
        )
    return (str(record),)


def _ascii_transliterate(text: str) -> str:
    """Transliterate French/European Unicode text into lowercase ASCII tokens."""
    expanded = (
        text.replace("œ", "oe")
        .replace("Œ", "OE")
        .replace("æ", "ae")
        .replace("Æ", "AE")
        .replace("ß", "ss")
        .replace("ø", "o")
        .replace("Ø", "O")
    )
    decomposed = unicodedata.normalize("NFKD", expanded)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def _normalize_doi(doi: str | None) -> str | None:
    """Normalize a DOI string to canonical lowercase without resolver prefixes."""
    if doi is None:
        return None
    cleaned = _DOI_PREFIX_RE.sub("", unquote(doi.strip())).strip().rstrip("/").lower()
    return cleaned or None


def _extract_doi_key(citation: Citation) -> str | None:
    """Return canonical DOI key from ``citation.doi`` or a ``doi.org`` URL."""
    if citation.doi is not None:
        return _normalize_doi(citation.doi)
    parts = urlsplit(str(citation.url).strip())
    if (parts.hostname or "").lower() in {"doi.org", "dx.doi.org"}:
        candidate = unquote(parts.path).strip("/")
        if candidate.lower().startswith("10."):
            return _normalize_doi(candidate)
    return None


def _normalize_url(url: Any) -> str:
    """Normalize an HTTP(S) URL for citation deduplication."""
    raw = str(url).strip()
    parts = urlsplit(raw)
    scheme = parts.scheme.lower()
    hostname = (parts.hostname or "").lower()
    port = parts.port
    if port is not None and not (
        (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    ):
        netloc = f"{hostname}:{port}"
    else:
        netloc = hostname
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((scheme, netloc, path, parts.query, ""))


def _is_institutional_author(author: str, venue_or_institution: str) -> bool:
    """Heuristically distinguish corporate/institutional authors from personal names."""
    stripped = author.strip()
    if not stripped:
        return True
    if "," in stripped:
        return False
    if stripped.casefold() == venue_or_institution.strip().casefold():
        return True
    tokens = stripped.split()
    if len(tokens) == 1:
        return True
    first_ascii = re.sub(r"[^a-z0-9]", "", _ascii_transliterate(tokens[0]).lower())
    return first_ascii in _INSTITUTION_PREFIXES


def _split_personal_name(author: str) -> tuple[str, list[str]]:
    """Split a personal author name into ``(surname, given_tokens)``, preserving particles."""
    stripped = author.strip()
    if "," in stripped:
        surname, given = [part.strip() for part in stripped.split(",", 1)]
        return (surname, given.split())

    tokens = stripped.split()
    if len(tokens) <= 1:
        return (stripped, [])

    surname_start = len(tokens) - 1
    while surname_start > 1 and tokens[surname_start - 1].lower() in _SURNAME_PARTICLES:
        surname_start -= 1
    return (" ".join(tokens[surname_start:]), tokens[:surname_start])


def _citation_sort_key(citation: Citation) -> tuple[str, int, str, str]:
    """Deterministic bibliographic sort key (author, year, title, id)."""
    raw_author = citation.authors[0] if citation.authors else citation.venue_or_institution
    if _is_institutional_author(raw_author, citation.venue_or_institution):
        author_key = raw_author
    else:
        author_key, _ = _split_personal_name(raw_author)
    author_norm = _ascii_transliterate(author_key).lower().strip()
    year_norm = citation.year if citation.year is not None else 9999
    title_norm = _ascii_transliterate(citation.title).lower().strip()
    return (author_norm, year_norm, title_norm, citation.id)


def _citation_richness_key(citation: Citation) -> tuple[int, int, int, int, int, int, str]:
    """Rank duplicate citations so richer metadata is deterministically retained."""
    return (
        1 if citation.doi is not None else 0,
        -int(citation.tier),
        1 if citation.orientation_disclosure is not None else 0,
        1 if citation.archive_url is not None else 0,
        len(citation.authors),
        1 if citation.year is not None else 0,
        citation.id,
    )


def _ensure_parent_dir(path: Path) -> None:
    """Create parent directories for an output file if they do not exist."""
    path.parent.mkdir(parents=True, exist_ok=True)


def _infer_entity_type(records: Sequence[BaseModel]) -> EntityTypeName:
    """Infer the entity type of a non-empty homogeneous sequence of schema models."""
    type_map: list[tuple[type[BaseModel], EntityTypeName]] = [
        (Candidate, "candidate"),
        (Poll, "poll"),
        (Claim, "claim"),
        (TopicBrief, "topic_brief"),
        (QuizItem, "quiz_item"),
    ]
    first = records[0]
    matched_cls: type[BaseModel] | None = None
    matched_name: EntityTypeName | None = None
    for cls, name in type_map:
        if isinstance(first, cls):
            matched_cls = cls
            matched_name = name
            break
    if matched_cls is None or matched_name is None:
        raise TypeError(
            f"Unsupported entity type for tabular export: {type(first).__name__}. "
            "Expected Candidate, Poll, Claim, TopicBrief, or QuizItem."
        )
    for item in records[1:]:
        if not isinstance(item, matched_cls):
            raise TypeError(
                f"Mixed record types in tabular export: expected {matched_cls.__name__}, "
                f"got {type(item).__name__}."
            )
    return matched_name


# ---------------------------------------------------------------------------
# Public checksum helper
# ---------------------------------------------------------------------------


def compute_sha256(path: Path | str) -> str:
    """Compute the lowercase hexadecimal SHA-256 checksum of a file on disk.

    Args:
        path: Path to the file to hash.

    Returns:
        64-character lowercase hexadecimal SHA-256 digest.
    """
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Versioned JSON envelope exports
# ---------------------------------------------------------------------------


def build_export_envelope(
    records: Sequence[BaseModel | Mapping[str, Any]],
    *,
    filters_applied: Mapping[str, Any] | None = None,
    exported_at: datetime | None = None,
    schema_version: str = SCHEMA_VERSION,
    sort_records: bool = True,
) -> ExportEnvelope:
    """Build a deterministic versioned JSON export envelope for any record sequence.

    Args:
        records: Sequence of Pydantic models or JSON-serializable mappings.
        filters_applied: Optional dictionary describing active export filters.
        exported_at: Optional explicit UTC timestamp for reproducible builds.
        schema_version: Schema version string recorded in the envelope header.
        sort_records: Whether to sort records deterministically before serialization.

    Returns:
        Validated ``ExportEnvelope`` containing metadata and serialized records.
    """
    ordered_records = sorted(records, key=_record_sort_key) if sort_records else list(records)
    serialized: list[dict[str, Any]] = []
    for item in ordered_records:
        if isinstance(item, BaseModel):
            serialized.append(item.model_dump(mode="json"))
        elif isinstance(item, Mapping):
            serialized.append(dict(item))
        else:
            raise TypeError(
                f"Expected BaseModel or Mapping for JSON export, got {type(item).__name__}"
            )

    normalized_filters: dict[str, Any] = {}
    if filters_applied:
        normalized_filters = _normalize_filter_value(dict(filters_applied))

    return ExportEnvelope(
        schema_version=schema_version,
        exported_at=_utc_now(exported_at),
        record_count=len(serialized),
        filters_applied=normalized_filters,
        records=serialized,
    )


def export_json(
    records: Sequence[BaseModel | Mapping[str, Any]],
    output_path: Path | str,
    *,
    filters_applied: Mapping[str, Any] | None = None,
    exported_at: datetime | None = None,
    schema_version: str = SCHEMA_VERSION,
    sort_records: bool = True,
    indent: int = 2,
) -> Path:
    """Write a deterministic, UTF-8 versioned JSON export envelope to disk.

    Preserves native French UTF-8 characters (including ``\\u202F`` narrow no-break
    spaces and ``« »`` guillemets) with ``ensure_ascii=False`` and sorted JSON keys.

    Args:
        records: Sequence of Pydantic models or mappings to export.
        output_path: Destination ``.json`` file path.
        filters_applied: Optional dictionary of applied filters recorded in the envelope.
        exported_at: Optional explicit UTC timestamp for deterministic output.
        schema_version: Schema version string (defaults to ``SCHEMA_VERSION``).
        sort_records: Whether to sort records deterministically before writing.
        indent: JSON indentation level (default ``2``).

    Returns:
        Resolved ``Path`` of the written JSON file.
    """
    envelope = build_export_envelope(
        records,
        filters_applied=filters_applied,
        exported_at=exported_at,
        schema_version=schema_version,
        sort_records=sort_records,
    )
    payload = envelope.model_dump(mode="json")
    payload["exported_at"] = _format_iso_utc(envelope.exported_at)

    destination = Path(output_path)
    _ensure_parent_dir(destination)
    content = json.dumps(payload, ensure_ascii=False, indent=indent, sort_keys=True) + "\n"
    destination.write_text(content, encoding="utf-8")
    return destination


# ---------------------------------------------------------------------------
# Flat tabular Polars projections (Candidate, Poll, Claim, TopicBrief, QuizItem)
# ---------------------------------------------------------------------------


def candidates_to_dataframe(candidates: Sequence[Candidate]) -> pl.DataFrame:
    """Project `Candidate` models into a flat, deterministically sorted Polars DataFrame.

    Args:
        candidates: Sequence of validated ``Candidate`` models.

    Returns:
        Flat ``pl.DataFrame`` with explicit scalar dtypes sorted by ``id``.
    """
    ordered = sorted(candidates, key=lambda c: c.id)
    rows: list[dict[str, Any]] = []
    for cand in ordered:
        polling = cand.polling
        coords = cand.coordinates
        veracity = cand.veracity_summary
        rows.append(
            {
                "id": cand.id,
                "name": cand.name,
                "party": cand.party,
                "party_short": cand.party_short,
                "status": cand.status.value,
                "portrait_asset": cand.portrait_asset,
                "official_parrainages_qualified": cand.official_parrainages_qualified,
                "polling_weighted_pct": polling.weighted_pct,
                "polling_as_of_date": polling.as_of_date,
                "polling_wave_count_90d": polling.wave_count_90d,
                "polling_institute_count_90d": polling.institute_count_90d,
                "polling_qualifying_waves_90d": polling.qualifying_waves_90d,
                "polling_qualifying_institutes_90d": polling.qualifying_institutes_90d,
                "polling_alt_hypothesis_min_pct": polling.alt_hypothesis_min_pct,
                "polling_alt_hypothesis_max_pct": polling.alt_hypothesis_max_pct,
                "polling_scenario_notes_fr": (
                    polling.scenario_notes.fr if polling.scenario_notes else None
                ),
                "polling_scenario_notes_en": (
                    polling.scenario_notes.en if polling.scenario_notes else None
                ),
                "polling_historical_wave_count": len(polling.historical_waves),
                "coord_x": coords.x,
                "coord_y": coords.y,
                "ches_reference_x": coords.ches_reference_x,
                "ches_reference_y": coords.ches_reference_y,
                "ches_delta": coords.ches_delta,
                "marpor_reference_x": coords.marpor_reference_x,
                "marpor_reference_y": coords.marpor_reference_y,
                "marpor_delta": coords.marpor_delta,
                "veracity_weighted_score": veracity.weighted_score,
                "veracity_support_tier": (
                    veracity.support_tier.value if veracity.support_tier else None
                ),
                "veracity_scored_claim_count": veracity.scored_claim_count,
                "veracity_insufficient_data_count": veracity.insufficient_data_count,
                "veracity_normative_claim_count": veracity.normative_claim_count,
                "voting_record_summary_fr": (
                    cand.voting_record_summary.fr if cand.voting_record_summary else None
                ),
                "voting_record_summary_en": (
                    cand.voting_record_summary.en if cand.voting_record_summary else None
                ),
                "fiscal_summary_fr": cand.fiscal_summary.fr if cand.fiscal_summary else None,
                "fiscal_summary_en": cand.fiscal_summary.en if cand.fiscal_summary else None,
                "bio_short_fr": cand.bio_short.fr if cand.bio_short else None,
                "bio_short_en": cand.bio_short.en if cand.bio_short else None,
                "manifesto_url": str(cand.manifesto_url) if cand.manifesto_url else None,
                "updated_at": _format_iso_utc(cand.updated_at),
            }
        )
    return pl.DataFrame(rows, schema=CANDIDATE_TABLE_SCHEMA)


def polls_to_dataframe(polls: Sequence[Poll]) -> pl.DataFrame:
    """Project `Poll` models into a flat tidy Polars DataFrame (one row per candidate result).

    Preserves all Loi du 19 juillet 1977 legal metadata columns on every row and sorts
    deterministically by ``(fieldwork_end, poll_id, candidate_id)``.

    Args:
        polls: Sequence of validated ``Poll`` models.

    Returns:
        Flat ``pl.DataFrame`` with explicit scalar dtypes.
    """
    ordered_polls = sorted(polls, key=lambda p: (p.fieldwork_end, p.id))
    rows: list[dict[str, Any]] = []
    for poll in ordered_polls:
        ordered_results = sorted(poll.results, key=lambda r: r.candidate_id)
        for res in ordered_results:
            rows.append(
                {
                    "poll_id": poll.id,
                    "pollster": poll.pollster,
                    "commissioner": poll.commissioner,
                    "fieldwork_start": poll.fieldwork_start,
                    "fieldwork_end": poll.fieldwork_end,
                    "publication_date": poll.publication_date,
                    "sample_size": poll.sample_size,
                    "sampling_method": poll.sampling_method,
                    "margin_of_error": poll.margin_of_error,
                    "hypothesis_label": poll.hypothesis_label,
                    "is_primary_hypothesis": poll.is_primary_hypothesis,
                    "commission_des_sondages_certified": poll.commission_des_sondages_certified,
                    "source_url": str(poll.source_url),
                    "archive_url": str(poll.archive_url) if poll.archive_url else None,
                    "candidate_id": res.candidate_id,
                    "candidate_name": res.candidate_name,
                    "voting_intention_pct": res.voting_intention_pct,
                    "candidate_margin_of_error_pct": res.margin_of_error_pct,
                    "tested_hypothesis": res.tested_hypothesis,
                }
            )
    return pl.DataFrame(rows, schema=POLL_TABLE_SCHEMA)


def claims_to_dataframe(claims: Sequence[Claim]) -> pl.DataFrame:
    """Project `Claim` models into a flat, deterministically sorted Polars DataFrame.

    Args:
        claims: Sequence of validated ``Claim`` models.

    Returns:
        Flat ``pl.DataFrame`` sorted by ``(statement_date, candidate_id, id)``.
    """
    ordered = sorted(claims, key=lambda c: (c.statement_date, c.candidate_id, c.id))
    rows: list[dict[str, Any]] = []
    for claim in ordered:
        ev = claim.evaluation
        cm = ev.cross_model_scores if ev is not None else None
        citation_ids = sorted(c.id for c in claim.citations)
        citation_dois = sorted({c.doi for c in claim.citations if c.doi is not None})
        best_tier = min((int(c.tier) for c in claim.citations), default=None)
        rows.append(
            {
                "id": claim.id,
                "blind_id": str(claim.blind_id),
                "candidate_id": claim.candidate_id,
                "domain": claim.domain.value,
                "source_type": claim.source_type.value,
                "claim_type": claim.claim_type.value,
                "statement_date": claim.statement_date,
                "verbatim_quote_fr": claim.verbatim_quote_fr,
                "verbatim_quote_en": claim.verbatim_quote_en,
                "neutral_proposition_fr": claim.neutral_proposition.fr,
                "neutral_proposition_en": claim.neutral_proposition.en,
                "source_url": str(claim.source_url),
                "archive_url": str(claim.archive_url) if claim.archive_url else None,
                "youtube_video_id": claim.youtube_video_id,
                "youtube_timestamp_seconds": claim.youtube_timestamp_seconds,
                "empirical_support_score": ev.empirical_support_score if ev else None,
                "support_tier": ev.support_tier.value if ev and ev.support_tier else None,
                "consensus_strength": ev.consensus_strength.value if ev else None,
                "consensus_weight": ev.consensus_strength.weight if ev else None,
                "synthesis_fr": ev.synthesis.fr if ev else None,
                "synthesis_en": ev.synthesis.en if ev else None,
                "steelman_fr": ev.steelman.fr if ev else None,
                "steelman_en": ev.steelman.en if ev else None,
                "counter_evidence_fr": ev.counter_evidence.fr if ev else None,
                "counter_evidence_en": ev.counter_evidence.en if ev else None,
                "schools_of_thought_count": len(ev.schools_of_thought) if ev else 0,
                "gemini_score": cm.gemini_score if cm else None,
                "claude_score": cm.claude_score if cm else None,
                "cross_model_score_delta": cm.score_delta if cm else None,
                "reconciliation_triggered": cm.reconciliation_triggered if cm else None,
                "evaluated_at": _format_iso_utc(ev.evaluated_at) if ev else None,
                "citation_count": len(claim.citations),
                "best_evidence_tier": best_tier,
                "citation_ids": "|".join(citation_ids),
                "citation_dois": "|".join(citation_dois),
                "revision_count": len(claim.revisions),
                "editorial_annotation_count": len(claim.editorial_annotations),
            }
        )
    return pl.DataFrame(rows, schema=CLAIM_TABLE_SCHEMA)


def topic_briefs_to_dataframe(topic_briefs: Sequence[TopicBrief]) -> pl.DataFrame:
    """Project `TopicBrief` models into a flat, deterministically sorted Polars DataFrame.

    Args:
        topic_briefs: Sequence of validated ``TopicBrief`` models.

    Returns:
        Flat ``pl.DataFrame`` sorted by ``(domain, slug, id)``.
    """
    ordered = sorted(topic_briefs, key=lambda tb: (tb.domain.value, tb.slug, tb.id))
    rows: list[dict[str, Any]] = []
    for brief in ordered:
        rng = brief.empirical_consensus_range
        citation_ids = sorted(c.id for c in brief.citations)
        best_tier = min((int(c.tier) for c in brief.citations), default=None)
        rows.append(
            {
                "id": brief.id,
                "slug": brief.slug,
                "domain": brief.domain.value,
                "title_fr": brief.title.fr,
                "title_en": brief.title.en,
                "scientific_question_fr": brief.scientific_question.fr,
                "scientific_question_en": brief.scientific_question.en,
                "scale_type": rng.scale_type,
                "unit_fr": rng.unit.fr if rng.unit else None,
                "unit_en": rng.unit.en if rng.unit else None,
                "min_value": rng.min_value,
                "max_value": rng.max_value,
                "consensus_low": rng.consensus_low,
                "consensus_high": rng.consensus_high,
                "ordinal_labels_fr": (
                    "|".join(lbl.fr for lbl in rng.ordinal_labels) if rng.ordinal_labels else None
                ),
                "ordinal_labels_en": (
                    "|".join(lbl.en for lbl in rng.ordinal_labels) if rng.ordinal_labels else None
                ),
                "literature_summary_fr": rng.literature_summary.fr,
                "literature_summary_en": rng.literature_summary.en,
                "linked_claim_count": len(brief.linked_claim_ids),
                "linked_claim_ids": "|".join(sorted(brief.linked_claim_ids)),
                "citation_count": len(brief.citations),
                "best_evidence_tier": best_tier,
                "citation_ids": "|".join(citation_ids),
                "updated_at": _format_iso_utc(brief.updated_at),
            }
        )
    return pl.DataFrame(rows, schema=TOPIC_BRIEF_TABLE_SCHEMA)


def quiz_items_to_dataframe(quiz_items: Sequence[QuizItem]) -> pl.DataFrame:
    """Project `QuizItem` models into a flat, deterministically sorted Polars DataFrame.

    Args:
        quiz_items: Sequence of validated ``QuizItem`` models.

    Returns:
        Flat ``pl.DataFrame`` sorted by ``(tier, domain, id)`` with ``core_15`` first.
    """
    ordered = sorted(
        quiz_items,
        key=lambda q: (0 if q.tier == QuizTier.CORE_15 else 1, q.domain.value, q.id),
    )
    rows: list[dict[str, Any]] = []
    for item in ordered:
        stance_map = {
            pos.candidate_id: pos.stance
            for pos in sorted(item.candidate_positions, key=lambda p: p.candidate_id)
        }
        coded_count = sum(1 for pos in item.candidate_positions if pos.stance is not None)
        rows.append(
            {
                "id": item.id,
                "tier": item.tier.value,
                "domain": item.domain.value,
                "statement_fr": item.statement.fr,
                "statement_en": item.statement.en,
                "axis_weight_x": item.axis_weights.x,
                "axis_weight_y": item.axis_weights.y,
                "polarity": item.polarity,
                "information_gain": item.information_gain,
                "candidate_position_count": len(item.candidate_positions),
                "coded_candidate_count": coded_count,
                "candidate_stances_json": json.dumps(
                    stance_map, ensure_ascii=False, sort_keys=True
                ),
                "scientific_context_fr": (
                    item.scientific_context.fr if item.scientific_context else None
                ),
                "scientific_context_en": (
                    item.scientific_context.en if item.scientific_context else None
                ),
                "linked_topic_brief_ids": "|".join(sorted(item.linked_topic_brief_ids)),
                "linked_claim_ids": "|".join(sorted(item.linked_claim_ids)),
            }
        )
    return pl.DataFrame(rows, schema=QUIZ_ITEM_TABLE_SCHEMA)


def to_dataframe(
    records: pl.DataFrame | Sequence[BaseModel],
    *,
    entity_type: EntityTypeName | None = None,
) -> pl.DataFrame:
    """Convert a homogeneous sequence of core schema entities into a flat Polars DataFrame.

    Args:
        records: Either an existing ``pl.DataFrame`` or a sequence of ``Candidate``,
            ``Poll``, ``Claim``, ``TopicBrief``, or ``QuizItem`` models.
        entity_type: Explicit entity type name, required when ``records`` is empty so
            the output DataFrame preserves exact typed columns.

    Returns:
        Flat, deterministically sorted ``pl.DataFrame``.

    Raises:
        ValueError: If ``records`` is empty and ``entity_type`` is not provided, or if
            ``entity_type`` is unrecognized.
        TypeError: If ``records`` contains unsupported or mixed model types.
    """
    if isinstance(records, pl.DataFrame):
        return records

    resolved_type = entity_type
    if len(records) > 0:
        inferred = _infer_entity_type(records)
        if resolved_type is not None and resolved_type != inferred:
            raise TypeError(
                f"entity_type={resolved_type!r} does not match record type {inferred!r}"
            )
        resolved_type = inferred
    elif resolved_type is None:
        raise ValueError(
            "entity_type must be specified when projecting an empty record sequence"
        )

    if resolved_type == "candidate":
        return candidates_to_dataframe(records)  # type: ignore[arg-type]
    if resolved_type == "poll":
        return polls_to_dataframe(records)  # type: ignore[arg-type]
    if resolved_type == "claim":
        return claims_to_dataframe(records)  # type: ignore[arg-type]
    if resolved_type == "topic_brief":
        return topic_briefs_to_dataframe(records)  # type: ignore[arg-type]
    if resolved_type == "quiz_item":
        return quiz_items_to_dataframe(records)  # type: ignore[arg-type]
    raise ValueError(f"Unsupported entity_type: {resolved_type!r}")


# ---------------------------------------------------------------------------
# CSV & Parquet exporters
# ---------------------------------------------------------------------------


def export_csv(
    records: pl.DataFrame | Sequence[BaseModel],
    output_path: Path | str,
    *,
    entity_type: EntityTypeName | None = None,
) -> Path:
    """Export core schema records or a Polars DataFrame to a UTF-8 CSV file.

    Args:
        records: Homogeneous sequence of core schema entities or a flat ``pl.DataFrame``.
        output_path: Destination ``.csv`` file path.
        entity_type: Optional explicit entity type (required for empty sequences).

    Returns:
        ``Path`` of the written UTF-8 CSV file.
    """
    df = to_dataframe(records, entity_type=entity_type)
    destination = Path(output_path)
    _ensure_parent_dir(destination)
    df.write_csv(destination, include_header=True)
    return destination


def export_parquet(
    records: pl.DataFrame | Sequence[BaseModel],
    output_path: Path | str,
    *,
    entity_type: EntityTypeName | None = None,
    compression: Literal["snappy", "zstd", "gzip", "uncompressed"] = "snappy",
    schema_version: str = SCHEMA_VERSION,
) -> Path:
    """Export core schema records or a Polars DataFrame to a Snappy Parquet file.

    Writes via PyArrow with embedded ``project_slug`` and ``schema_version`` Parquet
    schema metadata so both Polars and PyArrow readers preserve exact types and lineage.

    Args:
        records: Homogeneous sequence of core schema entities or a flat ``pl.DataFrame``.
        output_path: Destination ``.parquet`` file path.
        entity_type: Optional explicit entity type (required for empty sequences).
        compression: Parquet compression codec (defaults to ``"snappy"``).
        schema_version: Schema version embedded in Parquet schema metadata.

    Returns:
        ``Path`` of the written Parquet file.
    """
    df = to_dataframe(records, entity_type=entity_type)
    destination = Path(output_path)
    _ensure_parent_dir(destination)
    arrow_table: pa.Table = df.to_arrow()
    existing_meta = dict(arrow_table.schema.metadata or {})
    existing_meta[b"french_elections.project_slug"] = PROJECT_SLUG.encode("utf-8")
    existing_meta[b"french_elections.schema_version"] = schema_version.encode("utf-8")
    arrow_table = arrow_table.replace_schema_metadata(existing_meta)
    pq.write_table(arrow_table, destination, compression=compression)
    return destination


# ---------------------------------------------------------------------------
# Filtered claim exporter (Methodology & Open Data tab, D18 & D25)
# ---------------------------------------------------------------------------


def filter_claims_for_export(
    claims: Sequence[Claim],
    *,
    candidate_ids: Collection[str] | None = None,
    domains: Collection[PolicyDomain | str] | None = None,
    source_types: Collection[ClaimSourceType | str] | None = None,
    claim_types: Collection[ClaimType | str] | None = None,
    min_evidence_tier: EvidenceTier | int | None = None,
    consensus_strengths: Collection[ConsensusStrength | str] | None = None,
) -> list[Claim]:
    """Filter claims across Methodology & Open Data dimensions in deterministic order.

    All non-``None`` filters are combined with logical AND; multiple values within a
    single filter are combined with logical OR.

    Note on ``min_evidence_tier``:
        Per the 4-tier evidence pyramid (`docs/methodology.md` §3, D09), ``TIER_1`` (1)
        is the highest evidentiary quality and ``TIER_4`` (4) is the lowest. Passing
        ``min_evidence_tier=EvidenceTier.TIER_2`` therefore retains only claims supported
        by at least one Tier 1 or Tier 2 citation (``min(c.tier) <= 2``), excluding
        Tier-3/Tier-4-only and uncited claims.

    Args:
        claims: Input sequence of validated ``Claim`` models.
        candidate_ids: Optional allowed candidate IDs (slugs).
        domains: Optional allowed ``PolicyDomain`` values (enum or string).
        source_types: Optional allowed ``ClaimSourceType`` values (enum or string).
        claim_types: Optional allowed ``ClaimType`` values (enum or string).
        min_evidence_tier: Optional minimum evidentiary quality threshold (``1..4``).
        consensus_strengths: Optional allowed ``ConsensusStrength`` values (excludes
            unevaluated / normative claims where ``evaluation is None``).

    Returns:
        Deterministically sorted list of matching ``Claim`` models.

    Raises:
        ValueError: If any enum filter value or evidence tier integer is invalid.
    """
    allowed_candidates = set(candidate_ids) if candidate_ids is not None else None
    allowed_domains = {PolicyDomain(d) for d in domains} if domains is not None else None
    allowed_sources = (
        {ClaimSourceType(s) for s in source_types} if source_types is not None else None
    )
    allowed_types = {ClaimType(t) for t in claim_types} if claim_types is not None else None
    required_tier = EvidenceTier(min_evidence_tier) if min_evidence_tier is not None else None
    allowed_consensus = (
        {ConsensusStrength(cs) for cs in consensus_strengths}
        if consensus_strengths is not None
        else None
    )

    matched: list[Claim] = []
    for claim in claims:
        if allowed_candidates is not None and claim.candidate_id not in allowed_candidates:
            continue
        if allowed_domains is not None and claim.domain not in allowed_domains:
            continue
        if allowed_sources is not None and claim.source_type not in allowed_sources:
            continue
        if allowed_types is not None and claim.claim_type not in allowed_types:
            continue
        if required_tier is not None:
            if not claim.citations:
                continue
            best_tier = min(c.tier for c in claim.citations)
            if best_tier > required_tier:
                continue
        if allowed_consensus is not None and (
            claim.evaluation is None
            or claim.evaluation.consensus_strength not in allowed_consensus
        ):
            continue
        matched.append(claim)

    return sorted(matched, key=lambda c: (c.statement_date, c.candidate_id, c.id))


def build_claim_filter_metadata(
    *,
    candidate_ids: Collection[str] | None = None,
    domains: Collection[PolicyDomain | str] | None = None,
    source_types: Collection[ClaimSourceType | str] | None = None,
    claim_types: Collection[ClaimType | str] | None = None,
    min_evidence_tier: EvidenceTier | int | None = None,
    consensus_strengths: Collection[ConsensusStrength | str] | None = None,
) -> dict[str, Any]:
    """Build a normalized ``filters_applied`` dictionary for claim export envelopes.

    Args:
        candidate_ids: Optional candidate ID filter values.
        domains: Optional policy domain filter values.
        source_types: Optional source type filter values.
        claim_types: Optional claim type filter values.
        min_evidence_tier: Optional minimum evidence tier filter.
        consensus_strengths: Optional consensus strength filter values.

    Returns:
        Deterministically sorted JSON-safe filter metadata dictionary containing only
        active (non-``None``) filter criteria.
    """
    active: dict[str, Any] = {}
    if candidate_ids is not None:
        active["candidate_ids"] = sorted(set(candidate_ids))
    if domains is not None:
        active["domains"] = sorted({PolicyDomain(d).value for d in domains})
    if source_types is not None:
        active["source_types"] = sorted({ClaimSourceType(s).value for s in source_types})
    if claim_types is not None:
        active["claim_types"] = sorted({ClaimType(t).value for t in claim_types})
    if min_evidence_tier is not None:
        active["min_evidence_tier"] = int(EvidenceTier(min_evidence_tier))
    if consensus_strengths is not None:
        active["consensus_strengths"] = sorted(
            {ConsensusStrength(cs).value for cs in consensus_strengths}
        )
    return active


# ---------------------------------------------------------------------------
# Citation deduplication, BibTeX & APA 7th exporters
# ---------------------------------------------------------------------------


def deduplicate_citations(citations: Sequence[Citation]) -> list[Citation]:
    """Deduplicate citations by normalized DOI and normalized URL in deterministic order.

    DOIs are matched case-insensitively (ISO 26324); URLs are matched after scheme/host
    lowercasing, default-port removal, fragment stripping, and trailing-slash normalization.
    When duplicates collide, the record with the richest verified metadata (DOI presence,
    highest evidence tier, orientation disclosure, archive URL, author count) is retained.

    Args:
        citations: Sequence of validated ``Citation`` models.

    Returns:
        Deduplicated list of ``Citation`` models in canonical bibliographic sort order.
    """
    slots: list[Citation | None] = []
    doi_to_idx: dict[str, int] = {}
    url_to_idx: dict[str, int] = {}

    for cit in sorted(citations, key=lambda c: c.id):
        doi_key = _extract_doi_key(cit)
        url_key = _normalize_url(cit.url)

        doi_idx = doi_to_idx.get(doi_key) if doi_key is not None else None
        url_idx = url_to_idx.get(url_key)

        if doi_idx is None and url_idx is None:
            idx = len(slots)
            slots.append(cit)
            if doi_key is not None:
                doi_to_idx[doi_key] = idx
            url_to_idx[url_key] = idx
            continue

        if doi_idx is not None and url_idx is not None and doi_idx != url_idx:
            # Merge two previously separate equivalence clusters bridged by this citation
            keep_idx, drop_idx = min(doi_idx, url_idx), max(doi_idx, url_idx)
            kept = slots[keep_idx]
            dropped = slots[drop_idx]
            candidates_for_slot = [c for c in (kept, dropped, cit) if c is not None]
            slots[keep_idx] = max(candidates_for_slot, key=_citation_richness_key)
            slots[drop_idx] = None
            for k, v in list(doi_to_idx.items()):
                if v == drop_idx:
                    doi_to_idx[k] = keep_idx
            for k, v in list(url_to_idx.items()):
                if v == drop_idx:
                    url_to_idx[k] = keep_idx
            target_idx = keep_idx
        else:
            target_idx = doi_idx if doi_idx is not None else url_idx
            assert target_idx is not None
            incumbent = slots[target_idx]
            if incumbent is None or _citation_richness_key(cit) > _citation_richness_key(incumbent):
                slots[target_idx] = cit

        if doi_key is not None:
            doi_to_idx[doi_key] = target_idx
        url_to_idx[url_key] = target_idx

    deduped = [item for item in slots if item is not None]
    return sorted(deduped, key=_citation_sort_key)


def collect_citations(
    *,
    claims: Sequence[Claim] = (),
    topic_briefs: Sequence[TopicBrief] = (),
    extra_citations: Sequence[Citation] = (),
) -> list[Citation]:
    """Collect and deduplicate all citations referenced across claims and topic briefs.

    Args:
        claims: Sequence of ``Claim`` models.
        topic_briefs: Sequence of ``TopicBrief`` models.
        extra_citations: Optional standalone ``Citation`` models to include.

    Returns:
        Deduplicated, sorted list of ``Citation`` models.
    """
    gathered: list[Citation] = list(extra_citations)
    for claim in claims:
        gathered.extend(claim.citations)
    for brief in topic_briefs:
        gathered.extend(brief.citations)
    return deduplicate_citations(gathered)


def escape_bibtex(text: str, *, protect_acronyms: bool = False) -> str:
    """Escape French accents, ligatures, typography, and LaTeX specials for BibTeX.

    Produces pure-ASCII brace-escaped LaTeX/BibTeX text safe for both classic BibTeX
    and modern BibLaTeX/Biber processors.

    Args:
        text: Input Unicode text.
        protect_acronyms: When ``True`` (recommended for titles), wrap uppercase
            acronyms such as ``INSEE`` or ``PIB`` in protective braces ``{INSEE}``.

    Returns:
        BibTeX-safe escaped ASCII string.
    """
    if protect_acronyms:
        parts: list[str] = []
        last_end = 0
        for match in _ACRONYM_RE.finditer(text):
            parts.append(escape_bibtex(text[last_end : match.start()], protect_acronyms=False))
            parts.append("{" + escape_bibtex(match.group(1), protect_acronyms=False) + "}")
            last_end = match.end()
        parts.append(escape_bibtex(text[last_end:], protect_acronyms=False))
        return "".join(parts)

    out: list[str] = []
    for ch in text:
        mapped = _BIBTEX_CHAR_MAP.get(ch)
        if mapped is not None:
            out.append(mapped)
        elif ord(ch) < 128:
            out.append(ch)
        else:
            # Fallback for uncommon non-ASCII characters: transliterate to ASCII safely
            fallback = _ascii_transliterate(ch)
            out.append("".join(_BIBTEX_CHAR_MAP.get(fc, fc) for fc in fallback if ord(fc) < 128))
    return "".join(out)


def make_bibtex_key(citation: Citation, *, used_keys: set[str] | None = None) -> str:
    """Generate a sanitized, collision-free ASCII BibTeX key from author, year, and title.

    Args:
        citation: Validated ``Citation`` model.
        used_keys: Optional mutable set of already-assigned keys; if provided, the
            generated unique key is added to the set in place.

    Returns:
        Pure lowercase ASCII BibTeX key matching ``^[a-z][a-z0-9]*$``.
    """
    raw_author = citation.authors[0] if citation.authors else citation.venue_or_institution
    if _is_institutional_author(raw_author, citation.venue_or_institution):
        author_raw_token = "".join(raw_author.split()[:3])
    else:
        author_raw_token, _ = _split_personal_name(raw_author)

    author_part = re.sub(r"[^a-z0-9]", "", _ascii_transliterate(author_raw_token).lower())[:18]
    if not author_part:
        author_part = "anon"
    if not author_part[0].isalpha():
        author_part = f"ref{author_part}"

    year_part = str(citation.year) if citation.year is not None else "nd"

    title_ascii = _ascii_transliterate(citation.title).lower()
    words = re.findall(r"[a-z0-9]+", title_ascii)
    significant = [w for w in words if w not in _STOP_WORDS and len(w) > 1]
    if significant:
        slug_part = significant[0][:20]
    elif words:
        slug_part = words[0][:20]
    else:
        slug_part = "work"

    base_key = f"{author_part}{year_part}{slug_part}"
    if used_keys is None:
        return base_key

    candidate = base_key
    suffix = 2
    while candidate in used_keys:
        candidate = f"{base_key}{suffix}"
        suffix += 1
    used_keys.add(candidate)
    return candidate


def _format_bibtex_authors(citation: Citation) -> str:
    """Format BibTeX ``author`` field, wrapping institutional names in protective braces."""
    authors = citation.authors if citation.authors else [citation.venue_or_institution]
    formatted: list[str] = []
    for author in authors:
        escaped = escape_bibtex(author.strip())
        if _is_institutional_author(author, citation.venue_or_institution):
            formatted.append("{" + escaped + "}")
        else:
            formatted.append(escaped)
    return " and ".join(formatted)


def _bibtex_entry_type(citation: Citation) -> tuple[str, str]:
    """Select the BibTeX entry type and venue field name for a citation."""
    if citation.doi is not None and citation.tier in (EvidenceTier.TIER_1, EvidenceTier.TIER_2):
        return ("article", "journal")
    if citation.tier in (EvidenceTier.TIER_1, EvidenceTier.TIER_2, EvidenceTier.TIER_3):
        return ("techreport", "institution")
    return ("misc", "howpublished")


def format_citation_bibtex(citation: Citation, *, key: str | None = None) -> str:
    """Format a single `Citation` as a BibTeX entry.

    Args:
        citation: Validated ``Citation`` model.
        key: Optional pre-computed BibTeX citation key.

    Returns:
        Formatted BibTeX entry string.
    """
    cite_key = key if key is not None else make_bibtex_key(citation)
    entry_type, venue_field = _bibtex_entry_type(citation)

    note_parts = [_EVIDENCE_TIER_DESCRIPTIONS[citation.tier]["en"] + "."]
    if citation.orientation_disclosure is not None:
        fr_disc = citation.orientation_disclosure.fr.rstrip(".")
        en_disc = citation.orientation_disclosure.en.rstrip(".")
        note_parts.append(
            f"Orientation disclosure (FR): {fr_disc} | (EN): {en_disc}."
        )
    if citation.archive_url is not None:
        note_parts.append(f"Archive URL: {citation.archive_url}.")
    note_parts.append(f"Verified: {citation.verified_at.date().isoformat()}.")
    note_text = escape_bibtex(" ".join(note_parts))

    fields: list[tuple[str, str]] = [
        ("author", _format_bibtex_authors(citation)),
        ("title", escape_bibtex(citation.title, protect_acronyms=True)),
        (venue_field, escape_bibtex(citation.venue_or_institution, protect_acronyms=True)),
    ]
    if citation.year is not None:
        fields.append(("year", str(citation.year)))
    if citation.doi is not None:
        fields.append(("doi", citation.doi))
    fields.append(("url", str(citation.url)))
    fields.append(("urldate", citation.verified_at.date().isoformat()))
    fields.append(("note", note_text))

    lines = [f"@{entry_type}{{{cite_key},"]
    for idx, (field_name, field_value) in enumerate(fields):
        trailing = "," if idx < len(fields) - 1 else ""
        lines.append(f"  {field_name} = {{{field_value}}}{trailing}")
    lines.append("}")
    return "\n".join(lines)


def export_citations_bibtex(
    citations: Sequence[Citation],
    output_path: Path | str | None = None,
    *,
    deduplicate: bool = True,
    schema_version: str = SCHEMA_VERSION,
) -> str:
    """Export citations as a BibTeX bibliography string and optionally write to disk.

    Deduplicates citations by normalized DOI/URL by default, generates sanitized
    ASCII keys, brace-escapes French accents and special characters, and embeds
    Evidence Tier + Tier 4 orientation disclosure notes.

    Args:
        citations: Sequence of validated ``Citation`` models.
        output_path: Optional destination ``.bib`` path to write UTF-8/ASCII output.
        deduplicate: Whether to deduplicate by DOI/URL (default ``True``).
        schema_version: Schema version recorded in the BibTeX header comment.

    Returns:
        Complete BibTeX file content as a string.
    """
    prepared = (
        deduplicate_citations(citations)
        if deduplicate
        else sorted(citations, key=_citation_sort_key)
    )
    used_keys: set[str] = set()
    entries = [
        format_citation_bibtex(cit, key=make_bibtex_key(cit, used_keys=used_keys))
        for cit in prepared
    ]

    header = (
        f"% Exported by {escape_bibtex(PROJECT_NAME)} ({PROJECT_SLUG})\n"
        f"% Schema version: {schema_version} | Entries: {len(entries)}\n"
    )
    content = header + ("\n" + "\n\n".join(entries) + "\n" if entries else "")

    if output_path is not None:
        destination = Path(output_path)
        _ensure_parent_dir(destination)
        destination.write_text(content, encoding="utf-8")
    return content


def _format_apa_single_author(author: str, venue_or_institution: str) -> str:
    """Format one author name in APA 7th style (inverting personal names only)."""
    stripped = author.strip()
    if _is_institutional_author(stripped, venue_or_institution):
        return stripped

    surname, given_tokens = _split_personal_name(stripped)

    initials: list[str] = []
    for token in given_tokens:
        if "-" in token:
            sub_initials = [f"{sub[0]}." for sub in token.split("-") if sub]
            if sub_initials:
                initials.append("-".join(sub_initials))
        elif token:
            initials.append(f"{token[0]}.")

    if initials:
        return f"{surname}, {' '.join(initials)}"
    return surname


def _format_apa_authors(citation: Citation) -> tuple[str, bool]:
    """Format APA 7th author list and indicate whether it equals the institution."""
    if not citation.authors:
        return (citation.venue_or_institution.strip(), True)

    formatted = [
        _format_apa_single_author(author, citation.venue_or_institution)
        for author in citation.authors
    ]
    same_as_venue = (
        len(citation.authors) == 1
        and citation.authors[0].strip().casefold()
        == citation.venue_or_institution.strip().casefold()
    )

    if len(formatted) == 1:
        return (formatted[0], same_as_venue)
    if len(formatted) == 2:
        separator = ", & " if "," in formatted[0] else " & "
        return (f"{formatted[0]}{separator}{formatted[1]}", same_as_venue)
    if len(formatted) <= 20:
        return (", ".join(formatted[:-1]) + f", & {formatted[-1]}", same_as_venue)
    # APA 7th §9.8: 21+ authors -> first 19, ellipsis, final author
    return (", ".join(formatted[:19]) + f", ... {formatted[-1]}", same_as_venue)


def format_citation_apa(
    citation: Citation,
    *,
    locale: Literal["en", "fr"] = "en",
) -> str:
    """Format a single `Citation` in APA 7th edition style with epistemic notes.

    Args:
        citation: Validated ``Citation`` model.
        locale: Language for date fallback, tier label, and disclosure prefix
            (``"en"`` or ``"fr"``).

    Returns:
        Single-paragraph APA 7th reference string preserving native UTF-8 characters.
    """
    authors_str, same_as_venue = _format_apa_authors(citation)
    if citation.year is not None:
        year_str = str(citation.year)
    else:
        year_str = "s.d." if locale == "fr" else "n.d."

    title = citation.title.strip()
    title_with_period = title if title.endswith((".", "?", "!")) else f"{title}."

    authors_with_period = authors_str if authors_str.endswith(".") else f"{authors_str}."
    parts = [f"{authors_with_period} ({year_str}).", title_with_period]
    if not same_as_venue:
        venue = citation.venue_or_institution.strip()
        venue_with_period = venue if venue.endswith(".") else f"{venue}."
        parts.append(venue_with_period)

    if citation.doi is not None:
        parts.append(f"https://doi.org/{citation.doi}")
    else:
        parts.append(str(citation.url))

    meta_notes = [_EVIDENCE_TIER_DESCRIPTIONS[citation.tier][locale]]
    if citation.orientation_disclosure is not None:
        disclosure_prefix = (
            f"Note d'orientation{_NNBSP}: " if locale == "fr" else "Orientation disclosure: "
        )
        disclosure_text = (
            citation.orientation_disclosure.fr
            if locale == "fr"
            else citation.orientation_disclosure.en
        ).rstrip(".")
        meta_notes.append(f"{disclosure_prefix}{disclosure_text}")
    if citation.archive_url is not None:
        archive_prefix = f"Archive{_NNBSP}: " if locale == "fr" else "Archive: "
        meta_notes.append(f"{archive_prefix}{citation.archive_url}")

    note_sep = f"{_NNBSP}; " if locale == "fr" else "; "
    parts.append("[" + note_sep.join(meta_notes) + "]")
    return " ".join(parts)


def export_citations_apa(
    citations: Sequence[Citation],
    output_path: Path | str | None = None,
    *,
    deduplicate: bool = True,
    locale: Literal["en", "fr"] = "en",
) -> str:
    """Export citations formatted in APA 7th edition style and optionally write to disk.

    Args:
        citations: Sequence of validated ``Citation`` models.
        output_path: Optional destination ``.txt`` file path.
        deduplicate: Whether to deduplicate by normalized DOI/URL (default ``True``).
        locale: Output locale for tier labels and disclosure notes (``"en"`` or ``"fr"``).

    Returns:
        APA 7th reference list separated by blank lines (empty string if no citations).
    """
    prepared = (
        deduplicate_citations(citations)
        if deduplicate
        else sorted(citations, key=_citation_sort_key)
    )
    entries = [format_citation_apa(cit, locale=locale) for cit in prepared]
    content = "\n\n".join(entries) + "\n" if entries else ""

    if output_path is not None:
        destination = Path(output_path)
        _ensure_parent_dir(destination)
        destination.write_text(content, encoding="utf-8")
    return content


# ---------------------------------------------------------------------------
# Complete versioned open-data bundle exporter & manifest verifier
# ---------------------------------------------------------------------------


def export_open_data_bundle(
    output_dir: Path | str,
    *,
    candidates: Sequence[Candidate],
    polls: Sequence[Poll],
    claims: Sequence[Claim],
    topic_briefs: Sequence[TopicBrief],
    quiz_items: Sequence[QuizItem],
    audit_report: AuditReport | None = None,
    exported_at: datetime | None = None,
    schema_version: str = SCHEMA_VERSION,
) -> dict[str, Path]:
    """Write a complete versioned open-data release bundle with SHA-256 manifest.

    Exports:
    - ``candidates.{json,csv,parquet}``
    - ``polls.{json,csv,parquet}``
    - ``claims.{json,csv,parquet}``
    - ``topic_briefs.json``
    - ``quiz_items.json``
    - ``citations.bib`` (deduplicated across claims and topic briefs)
    - ``citations_apa.txt`` (deduplicated APA 7th references)
    - ``audit_report.json`` (written when ``audit_report`` is supplied)
    - ``manifest.json`` (SHA-256 checksums, byte sizes, and counts for every file)

    Args:
        output_dir: Target directory for the release bundle (created if absent).
        candidates: Sequence of validated ``Candidate`` models.
        polls: Sequence of validated ``Poll`` models.
        claims: Sequence of validated ``Claim`` models.
        topic_briefs: Sequence of validated ``TopicBrief`` models.
        quiz_items: Sequence of validated ``QuizItem`` models.
        audit_report: Optional published ``AuditReport`` for this release.
        exported_at: Optional explicit UTC timestamp for deterministic bundle generation.
        schema_version: Schema version stamped into JSON envelopes and manifest.

    Returns:
        Mapping of relative filenames (e.g. ``"claims.parquet"``, ``"manifest.json"``)
        to their written ``Path`` objects.
    """
    bundle_dir = Path(output_dir)
    bundle_dir.mkdir(parents=True, exist_ok=True)
    timestamp = _utc_now(exported_at)

    written: dict[str, Path] = {}
    manifest_entries: list[ManifestFileEntry] = []

    def _register(
        filename: str,
        file_path: Path,
        file_format: ExportFileFormat,
        record_count: int | None,
    ) -> None:
        written[filename] = file_path
        manifest_entries.append(
            ManifestFileEntry(
                filename=filename,
                format=file_format,
                sha256=compute_sha256(file_path),
                size_bytes=file_path.stat().st_size,
                record_count=record_count,
            )
        )

    # 1. Candidates (JSON, CSV, Parquet)
    cand_df = candidates_to_dataframe(candidates)
    _register(
        "candidates.json",
        export_json(
            candidates,
            bundle_dir / "candidates.json",
            exported_at=timestamp,
            schema_version=schema_version,
        ),
        "json",
        len(candidates),
    )
    _register(
        "candidates.csv",
        export_csv(cand_df, bundle_dir / "candidates.csv"),
        "csv",
        cand_df.height,
    )
    _register(
        "candidates.parquet",
        export_parquet(cand_df, bundle_dir / "candidates.parquet", schema_version=schema_version),
        "parquet",
        cand_df.height,
    )

    # 2. Polls (JSON, flat tidy CSV, Parquet)
    poll_df = polls_to_dataframe(polls)
    _register(
        "polls.json",
        export_json(
            polls,
            bundle_dir / "polls.json",
            exported_at=timestamp,
            schema_version=schema_version,
        ),
        "json",
        len(polls),
    )
    _register(
        "polls.csv",
        export_csv(poll_df, bundle_dir / "polls.csv"),
        "csv",
        poll_df.height,
    )
    _register(
        "polls.parquet",
        export_parquet(poll_df, bundle_dir / "polls.parquet", schema_version=schema_version),
        "parquet",
        poll_df.height,
    )

    # 3. Claims (JSON, CSV, Parquet)
    claim_df = claims_to_dataframe(claims)
    _register(
        "claims.json",
        export_json(
            claims,
            bundle_dir / "claims.json",
            exported_at=timestamp,
            schema_version=schema_version,
        ),
        "json",
        len(claims),
    )
    _register(
        "claims.csv",
        export_csv(claim_df, bundle_dir / "claims.csv"),
        "csv",
        claim_df.height,
    )
    _register(
        "claims.parquet",
        export_parquet(claim_df, bundle_dir / "claims.parquet", schema_version=schema_version),
        "parquet",
        claim_df.height,
    )

    # 4. Topic Briefs & Quiz Items (versioned JSON envelopes)
    _register(
        "topic_briefs.json",
        export_json(
            topic_briefs,
            bundle_dir / "topic_briefs.json",
            exported_at=timestamp,
            schema_version=schema_version,
        ),
        "json",
        len(topic_briefs),
    )
    _register(
        "quiz_items.json",
        export_json(
            quiz_items,
            bundle_dir / "quiz_items.json",
            exported_at=timestamp,
            schema_version=schema_version,
        ),
        "json",
        len(quiz_items),
    )

    # 5. Deduplicated Citations (BibTeX & APA 7th)
    deduped_citations = collect_citations(claims=claims, topic_briefs=topic_briefs)
    bib_path = bundle_dir / "citations.bib"
    export_citations_bibtex(
        deduped_citations,
        bib_path,
        deduplicate=False,
        schema_version=schema_version,
    )
    _register("citations.bib", bib_path, "bibtex", len(deduped_citations))

    apa_path = bundle_dir / "citations_apa.txt"
    export_citations_apa(deduped_citations, apa_path, deduplicate=False)
    _register("citations_apa.txt", apa_path, "text", len(deduped_citations))

    # 6. Optional Self-Audit Report
    if audit_report is not None:
        audit_path = bundle_dir / "audit_report.json"
        audit_json = (
            json.dumps(
                audit_report.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        )
        audit_path.write_text(audit_json, encoding="utf-8")
        _register("audit_report.json", audit_path, "json", 1)

    # 7. SHA-256 Release Manifest
    manifest = ExportManifest(
        project_name=PROJECT_NAME,
        project_slug=PROJECT_SLUG,
        schema_version=schema_version,
        exported_at=timestamp,
        record_counts={
            "candidates": len(candidates),
            "polls": len(polls),
            "poll_rows": poll_df.height,
            "claims": len(claims),
            "topic_briefs": len(topic_briefs),
            "quiz_items": len(quiz_items),
            "citations": len(deduped_citations),
        },
        files=sorted(manifest_entries, key=lambda entry: entry.filename),
    )
    manifest_payload = manifest.model_dump(mode="json")
    manifest_payload["exported_at"] = _format_iso_utc(manifest.exported_at)
    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest_payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    written["manifest.json"] = manifest_path
    return written


def verify_bundle_manifest(bundle_dir: Path | str) -> list[str]:
    """Verify every file listed in ``manifest.json`` against its SHA-256 checksum and size.

    Args:
        bundle_dir: Path to an open-data release bundle directory containing ``manifest.json``.

    Returns:
        List of integrity error descriptions (empty list when all checks pass).
    """
    root = Path(bundle_dir)
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return [f"Missing manifest.json in {root}"]

    manifest = ExportManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    for entry in manifest.files:
        target = root / entry.filename
        if not target.is_file():
            errors.append(f"Missing bundle file: {entry.filename}")
            continue
        actual_size = target.stat().st_size
        if actual_size != entry.size_bytes:
            errors.append(
                f"Size mismatch for {entry.filename}: "
                f"expected {entry.size_bytes}, got {actual_size}"
            )
        actual_sha = compute_sha256(target)
        if actual_sha != entry.sha256:
            errors.append(
                f"SHA-256 mismatch for {entry.filename}: "
                f"expected {entry.sha256}, got {actual_sha}"
            )
    return errors


__all__ = [
    "CANDIDATE_TABLE_SCHEMA",
    "CLAIM_TABLE_SCHEMA",
    "POLL_TABLE_SCHEMA",
    "QUIZ_ITEM_TABLE_SCHEMA",
    "TOPIC_BRIEF_TABLE_SCHEMA",
    "EntityTypeName",
    "ExportEnvelope",
    "ExportFileFormat",
    "ExportManifest",
    "ManifestFileEntry",
    "build_claim_filter_metadata",
    "build_export_envelope",
    "candidates_to_dataframe",
    "claims_to_dataframe",
    "collect_citations",
    "compute_sha256",
    "deduplicate_citations",
    "escape_bibtex",
    "export_citations_apa",
    "export_citations_bibtex",
    "export_csv",
    "export_json",
    "export_open_data_bundle",
    "export_parquet",
    "filter_claims_for_export",
    "format_citation_apa",
    "format_citation_bibtex",
    "make_bibtex_key",
    "polls_to_dataframe",
    "quiz_items_to_dataframe",
    "to_dataframe",
    "topic_briefs_to_dataframe",
    "verify_bundle_manifest",
]
