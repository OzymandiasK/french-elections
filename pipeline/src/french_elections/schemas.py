"""Strict Pydantic v2 schemas for France 2027 — Bas les masques (`french-elections`).

Implements every logical entity, enum, and epistemic invariant defined across:
- `docs/architecture.md` (§3 Core Data Entities)
- `docs/methodology.md` (§1–§5 Polls, 2D Veracity Rubric, 4-Tier Evidence Pyramid,
  Blinded Adversarial Pipeline, Self-Audit Suite, Compass & Quiz Math)
- `docs/decisions.md` (D01–D39)
"""

from __future__ import annotations

import math
import re
from datetime import date, datetime
from enum import IntEnum, StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

from french_elections.config import (
    AXIS_MAX,
    AXIS_MIN,
    CONSENSUS_WEIGHTS,
    DISAGREEMENT_THRESHOLD,
    SCHEMA_VERSION,
    VALID_LIKERT_VALUES,
)

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SlugStr = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    ),
]

_DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


class StrictModel(BaseModel):
    """Base Pydantic v2 model forbidding unexpected fields and validating assignments."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )


class BilingualText(StrictModel):
    """Mandatory French + English text pair (D01: bilingual parity from day one)."""

    fr: NonEmptyStr
    en: NonEmptyStr


# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------


class CandidateStatus(StrEnum):
    """Lifecycle states of a presidential candidate (Methodology §1.2, D04)."""

    ACTIVE = "active"
    BELOW_THRESHOLD = "below_threshold"
    WITHDRAWN = "withdrawn"
    NON_QUALIFIED = "non_qualified"


class PolicyDomain(StrEnum):
    """The 8 core policy domains audited symmetrically across candidates (D11)."""

    ECONOMY_TAX = "economy_tax"
    BUDGET_DEBT = "budget_debt"
    ENERGY_CLIMATE = "energy_climate"
    IMMIGRATION = "immigration"
    SECURITY_JUSTICE = "security_justice"
    EDUCATION = "education"
    HEALTH = "health"
    EUROPE_FOREIGN = "europe_foreign"


class ClaimSourceType(StrEnum):
    """Primary source stream for an extracted candidate statement (Architecture §3, D15)."""

    OFFICIAL_PROGRAM = "official_program"
    PUBLIC_STATEMENT = "public_statement"
    PARTY_PLATFORM = "party_platform"
    PARLIAMENTARY_RECORD = "parliamentary_record"


class ClaimType(StrEnum):
    """Four-type epistemic claim classification (Methodology §2.1, D06)."""

    EMPIRICAL_FACT = "empirical_fact"
    CAUSAL_POLICY = "causal_policy"
    FISCAL_LEGAL_FEASIBILITY = "fiscal_legal_feasibility"
    NORMATIVE_VALUE = "normative_value"


class SupportTier(StrEnum):
    """Five-tier empirical support bands mapped from [0, 100] (Methodology §2.2, D07)."""

    CONTRADICTED = "contradicted"
    MOSTLY_CONTRADICTED = "mostly_contradicted"
    MIXED_NUANCED = "mixed_nuanced"
    MOSTLY_SUPPORTED = "mostly_supported"
    SUPPORTED = "supported"


class ConsensusStrength(StrEnum):
    """Dimension B: evidence & scientific consensus strength (Methodology §2.2, D07-D08)."""

    HIGH = "high"
    MODERATE = "moderate"
    CONTESTED = "contested"
    INSUFFICIENT_DATA = "insufficient_data"

    @property
    def weight(self) -> float:
        """Headline veracity aggregation weight w_c from Methodology §2.2."""
        return CONSENSUS_WEIGHTS[self.value]


class EvidenceTier(IntEnum):
    """Four-tier evidence pyramid (Methodology §3, D09). 1 is highest, 4 is lowest."""

    TIER_1 = 1  # Peer-reviewed meta-analyses, systematic reviews, Cochrane/IPCC
    TIER_2 = 2  # Individual peer-reviewed studies & independent public bodies (INSEE, etc.)
    TIER_3 = 3  # Academic working papers (NBER, CEPR, HAL) & macro models (OECD, IMF, OFCE)
    TIER_4 = 4  # Think tanks & expert commentary (mandatory orientation_disclosure)


class QuizTier(StrEnum):
    """Adaptive quiz tiering (Architecture §3.5, Methodology §5.1, D27)."""

    CORE_15 = "core_15"
    DEEPEN_POOL = "deepen_pool"


StancesSeedTier = Literal["core_15", "deepen_pool", "all_40"]
VALID_STANCES_SEED_TIERS: tuple[str, ...] = ("core_15", "deepen_pool", "all_40")


# ---------------------------------------------------------------------------
# Rubric helpers & canonical bilingual labels
# ---------------------------------------------------------------------------

SUPPORT_TIER_LABELS: dict[SupportTier, BilingualText] = {
    SupportTier.CONTRADICTED: BilingualText(
        fr="Contredit par les données",
        en="Contradicted",
    ),
    SupportTier.MOSTLY_CONTRADICTED: BilingualText(
        fr="Plutôt contredit",
        en="Mostly Contradicted",
    ),
    SupportTier.MIXED_NUANCED: BilingualText(
        fr="Mitigé / Nuancé",
        en="Mixed / Nuanced",
    ),
    SupportTier.MOSTLY_SUPPORTED: BilingualText(
        fr="Plutôt étayé",
        en="Mostly Supported",
    ),
    SupportTier.SUPPORTED: BilingualText(
        fr="Étayé par la recherche",
        en="Supported",
    ),
}


def support_tier_from_score(score: float) -> SupportTier:
    """Map an empirical support score S in [0, 100] to its canonical SupportTier.

    Bands (Methodology §2.2):
    - [0, 20)   -> CONTRADICTED
    - [20, 40)  -> MOSTLY_CONTRADICTED
    - [40, 60)  -> MIXED_NUANCED
    - [60, 80)  -> MOSTLY_SUPPORTED
    - [80, 100] -> SUPPORTED
    """
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        raise TypeError(f"Empirical support score must be numeric, got {type(score).__name__}")
    if math.isnan(score) or math.isinf(score) or score < 0.0 or score > 100.0:
        raise ValueError(f"Empirical support score must be within [0, 100], got {score!r}")

    if score < 20.0:
        return SupportTier.CONTRADICTED
    if score < 40.0:
        return SupportTier.MOSTLY_CONTRADICTED
    if score < 60.0:
        return SupportTier.MIXED_NUANCED
    if score < 80.0:
        return SupportTier.MOSTLY_SUPPORTED
    return SupportTier.SUPPORTED


# ---------------------------------------------------------------------------
# Portraits
# ---------------------------------------------------------------------------


class PortraitCredit(StrictModel):
    """Provenance and style metadata for stylized editorial candidate portraits (D19)."""

    candidate_id: SlugStr
    asset_path: NonEmptyStr
    style_spec: NonEmptyStr
    generated_at: datetime
    generator_or_artist: NonEmptyStr
    alt_text: BilingualText
    reference_source_url: HttpUrl | None = None
    reference_author: NonEmptyStr | None = None
    reference_license: NonEmptyStr | None = None
    sha256: str | None = None

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str | None) -> str | None:
        if value is not None and not _SHA256_RE.match(value):
            raise ValueError("sha256 must be a 64-character hexadecimal digest")
        return value.lower() if value is not None else None


# ---------------------------------------------------------------------------
# Polling entities (Loi du 19 juillet 1977)
# ---------------------------------------------------------------------------


class PollResult(StrictModel):
    """Single candidate voting intention result within a poll hypothesis."""

    candidate_id: SlugStr
    candidate_name: NonEmptyStr
    voting_intention_pct: float = Field(ge=0.0, le=100.0)
    margin_of_error_pct: float | None = Field(default=None, ge=0.0, le=20.0)
    tested_hypothesis: NonEmptyStr | None = None


class Poll(StrictModel):
    """First-round polling wave with mandatory Loi du 19 juillet 1977 legal metadata."""

    id: NonEmptyStr
    pollster: NonEmptyStr
    commissioner: NonEmptyStr
    fieldwork_start: date
    fieldwork_end: date
    publication_date: date | None = None
    sample_size: int = Field(gt=0)
    sampling_method: NonEmptyStr
    margin_of_error: float = Field(gt=0.0, le=20.0)
    hypothesis_label: NonEmptyStr
    is_primary_hypothesis: bool = True
    commission_des_sondages_certified: bool = True
    source_url: HttpUrl
    archive_url: HttpUrl | None = None
    results: list[PollResult] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_poll_invariants(self) -> Poll:
        if self.fieldwork_end < self.fieldwork_start:
            raise ValueError("fieldwork_end must be on or after fieldwork_start")
        if self.publication_date is not None and self.publication_date < self.fieldwork_end:
            raise ValueError("publication_date cannot precede fieldwork_end")

        seen_candidates: set[str] = set()
        total_pct = 0.0
        for item in self.results:
            if item.candidate_id in seen_candidates:
                raise ValueError(
                    f"Duplicate candidate_id '{item.candidate_id}' within poll '{self.id}'"
                )
            seen_candidates.add(item.candidate_id)
            total_pct += item.voting_intention_pct

        if total_pct > 105.0:
            raise ValueError(
                f"Sum of voting intentions ({total_pct:.2f}%) exceeds plausible 105% tolerance"
            )
        return self


# ---------------------------------------------------------------------------
# Candidate entities
# ---------------------------------------------------------------------------


class PollWaveEntry(StrictModel):
    """Compact historical polling wave point stored on a candidate profile."""

    poll_id: NonEmptyStr
    pollster: NonEmptyStr
    fieldwork_end: date
    voting_intention_pct: float = Field(ge=0.0, le=100.0)
    is_primary_hypothesis: bool = True
    hypothesis_label: NonEmptyStr | None = None


class CandidatePolling(StrictModel):
    """Aggregated recency-weighted polling snapshot and multi-hypothesis bounds."""

    weighted_pct: float = Field(ge=0.0, le=100.0)
    as_of_date: date
    wave_count_90d: int = Field(default=0, ge=0)
    institute_count_90d: int = Field(default=0, ge=0)
    qualifying_waves_90d: int = Field(default=0, ge=0)
    qualifying_institutes_90d: int = Field(default=0, ge=0)
    alt_hypothesis_min_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    alt_hypothesis_max_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    scenario_notes: BilingualText | None = None
    historical_waves: list[PollWaveEntry] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_polling_bounds(self) -> CandidatePolling:
        if (
            self.alt_hypothesis_min_pct is not None
            and self.alt_hypothesis_max_pct is not None
            and self.alt_hypothesis_min_pct > self.alt_hypothesis_max_pct
        ):
            raise ValueError("alt_hypothesis_min_pct cannot exceed alt_hypothesis_max_pct")
        if self.qualifying_waves_90d > self.wave_count_90d:
            raise ValueError("qualifying_waves_90d cannot exceed wave_count_90d")
        if self.qualifying_institutes_90d > self.institute_count_90d:
            raise ValueError("qualifying_institutes_90d cannot exceed institute_count_90d")
        return self


class DomainCoordinate(StrictModel):
    """Domain-specific political compass projection in [-1, 1] x [-1, 1]."""

    x: float = Field(ge=AXIS_MIN, le=AXIS_MAX)
    y: float = Field(ge=AXIS_MIN, le=AXIS_MAX)
    item_count: int = Field(default=0, ge=0)


class CandidateCoordinates(StrictModel):
    """Candidate 2D political compass coordinates and CHES/MARPOR academic calibration."""

    x: float = Field(ge=AXIS_MIN, le=AXIS_MAX)
    y: float = Field(ge=AXIS_MIN, le=AXIS_MAX)
    domain_breakdowns: dict[PolicyDomain, DomainCoordinate] = Field(default_factory=dict)
    ches_reference_x: float | None = Field(default=None, ge=AXIS_MIN, le=AXIS_MAX)
    ches_reference_y: float | None = Field(default=None, ge=AXIS_MIN, le=AXIS_MAX)
    ches_delta: float | None = Field(default=None, ge=0.0, le=4.0)
    marpor_reference_x: float | None = Field(default=None, ge=AXIS_MIN, le=AXIS_MAX)
    marpor_reference_y: float | None = Field(default=None, ge=AXIS_MIN, le=AXIS_MAX)
    marpor_delta: float | None = Field(default=None, ge=0.0, le=4.0)
    calibration_notes: BilingualText | None = None


class CandidateVeracitySummary(StrictModel):
    """Consensus-weighted headline veracity summary and breakdowns (Methodology §2.3)."""

    weighted_score: float | None = Field(default=None, ge=0.0, le=100.0)
    # P1-5 (show the interval): seeded bootstrap 95 % interval, from schema 0.3.3.
    ci_low: float | None = Field(default=None, ge=0.0, le=100.0)
    ci_high: float | None = Field(default=None, ge=0.0, le=100.0)
    support_tier: SupportTier | None = None
    scored_claim_count: int = Field(default=0, ge=0)
    insufficient_data_count: int = Field(default=0, ge=0)
    normative_claim_count: int = Field(default=0, ge=0)
    by_claim_type: dict[ClaimType, float] = Field(default_factory=dict)
    by_consensus_strength: dict[ConsensusStrength, int] = Field(default_factory=dict)
    by_domain: dict[PolicyDomain, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_veracity_summary(self) -> CandidateVeracitySummary:
        if self.weighted_score is not None:
            expected_tier = support_tier_from_score(self.weighted_score)
            if self.support_tier is None:
                object.__setattr__(self, "support_tier", expected_tier)
            elif self.support_tier != expected_tier:
                raise ValueError(
                    f"support_tier {self.support_tier!r} does not match weighted_score "
                    f"{self.weighted_score} (expected {expected_tier!r})"
                )
        elif self.support_tier is not None:
            raise ValueError("support_tier must be None when weighted_score is None")

        if ClaimType.NORMATIVE_VALUE in self.by_claim_type:
            raise ValueError("normative_value claims are excluded from veracity scoring")

        for claim_type, score in self.by_claim_type.items():
            if not (0.0 <= score <= 100.0):
                raise ValueError(
                    f"by_claim_type[{claim_type.value}] score must be in [0, 100], got {score}"
                )

        for domain, score in self.by_domain.items():
            if not (0.0 <= score <= 100.0):
                raise ValueError(
                    f"by_domain[{domain.value}] score must be in [0, 100], got {score}"
                )

        for consensus, count in self.by_consensus_strength.items():
            if count < 0:
                raise ValueError(
                    f"by_consensus_strength[{consensus.value}] count must be >= 0, got {count}"
                )
        return self


class Candidate(StrictModel):
    """Top-level presidential candidate dossier entity (Architecture §3.1)."""

    id: SlugStr
    name: NonEmptyStr
    party: NonEmptyStr
    party_short: NonEmptyStr | None = None
    status: CandidateStatus
    portrait_asset: NonEmptyStr
    portrait_credit: PortraitCredit | None = None
    official_parrainages_qualified: bool | None = None
    polling: CandidatePolling
    coordinates: CandidateCoordinates
    veracity_summary: CandidateVeracitySummary
    voting_record_summary: BilingualText | None = None
    fiscal_summary: BilingualText | None = None
    bio_short: BilingualText | None = None
    manifesto_url: HttpUrl | None = None
    updated_at: datetime | None = None

    @model_validator(mode="after")
    def _validate_portrait_match(self) -> Candidate:
        if self.portrait_credit is not None and self.portrait_credit.candidate_id != self.id:
            raise ValueError(
                f"portrait_credit.candidate_id ({self.portrait_credit.candidate_id!r}) "
                f"does not match candidate.id ({self.id!r})"
            )
        return self


# ---------------------------------------------------------------------------
# Citations, Claims, Evaluations & Editorial Annotations
# ---------------------------------------------------------------------------


class Citation(StrictModel):
    """Programmatically verified evidence citation tagged on the 4-tier pyramid (D09, D14)."""

    id: NonEmptyStr
    title: NonEmptyStr
    authors: list[NonEmptyStr] = Field(default_factory=list)
    year: int | None = Field(default=None, ge=1900, le=2100)
    venue_or_institution: NonEmptyStr
    tier: EvidenceTier
    doi: str | None = None
    url: HttpUrl
    archive_url: HttpUrl | None = None
    # P1-8 (archive each cited page): SHA-256 of the bytes of the direct fetch at archive
    # time (not of the `archive_url` snapshot, which can be older), and a
    # repository-relative path to a local copy when the Wayback Machine refuses the page.
    archive_sha256: str | None = None
    archive_local_path: NonEmptyStr | None = None
    verified_at: datetime
    verification_source: NonEmptyStr | None = None
    # `excerpt` is the coder's summary of the passage (it can be a paraphrase).
    # P1-7 (verbatim passages): `verbatim_quote` holds exact text of the source only.
    excerpt: NonEmptyStr | None = None
    verbatim_quote: NonEmptyStr | None = None
    # P3-16 (timeline filter on citations): exact publication date when known.
    published_on: date | None = None
    stance: Literal["supporting", "contradicting", "contextual"] = "contextual"
    orientation_disclosure: BilingualText | None = None

    @field_validator("archive_sha256")
    @classmethod
    def _validate_archive_sha256(cls, value: str | None) -> str | None:
        if value is not None and not _SHA256_RE.match(value):
            raise ValueError(f"archive_sha256 must be 64 hex characters: {value!r}")
        return value

    @field_validator("doi")
    @classmethod
    def _validate_doi(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not _DOI_RE.match(stripped):
            raise ValueError(f"Invalid DOI format (expected '10.xxxx/...'): {value!r}")
        return stripped

    @model_validator(mode="after")
    def _validate_tier_4_disclosure(self) -> Citation:
        if self.tier == EvidenceTier.TIER_4 and self.orientation_disclosure is None:
            raise ValueError(
                "Tier 4 citations (think tanks / expert commentary) must include "
                "an explicit bilingual orientation_disclosure"
            )
        return self


class SchoolOfThought(StrictModel):
    """Structured empirical camp for contested claims (D10, Methodology §2.2)."""

    label: BilingualText
    core_assumptions: BilingualText
    empirical_estimate_summary: BilingualText
    estimate_low: float | None = None
    estimate_high: float | None = None
    citation_ids: list[NonEmptyStr] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_estimate_bounds(self) -> SchoolOfThought:
        if (
            self.estimate_low is not None
            and self.estimate_high is not None
            and self.estimate_low > self.estimate_high
        ):
            raise ValueError("estimate_low cannot exceed estimate_high")
        return self


class CrossModelScores(StrictModel):
    """Independent blinded Gemini x Claude scores and escalation audit (Methodology §4)."""

    # P1-6 (keep null pairs in the agreement statistics): a scorer can abstain with a
    # null score (`insufficient_data`). The pair stays in the record.
    gemini_score: float | None = Field(default=None, ge=0.0, le=100.0)
    claude_score: float | None = Field(default=None, ge=0.0, le=100.0)
    gemini_consensus: ConsensusStrength
    claude_consensus: ConsensusStrength
    score_delta: float | None = Field(default=None, ge=0.0, le=100.0)
    reconciliation_triggered: bool = False
    reconciliation_notes: BilingualText | None = None
    gemini_model_id: NonEmptyStr | None = None
    claude_model_id: NonEmptyStr | None = None

    @model_validator(mode="after")
    def _validate_delta_and_reconciliation(self) -> CrossModelScores:
        if self.gemini_score is None or self.claude_score is None:
            # A null pair has no numeric delta. One null and one number is a disagreement.
            if self.score_delta is not None:
                raise ValueError("score_delta must be None when a score is null")
            requires_reconciliation = (
                (self.gemini_score is None) != (self.claude_score is None)
                or self.gemini_consensus != self.claude_consensus
            )
        else:
            actual_delta = round(abs(self.gemini_score - self.claude_score), 4)
            if self.score_delta is None:
                object.__setattr__(self, "score_delta", actual_delta)
            elif abs(self.score_delta - actual_delta) > 1e-3:
                raise ValueError(
                    f"score_delta ({self.score_delta}) does not match "
                    f"|gemini_score - claude_score| ({actual_delta})"
                )
            requires_reconciliation = (
                actual_delta > DISAGREEMENT_THRESHOLD
                or self.gemini_consensus != self.claude_consensus
            )
        if requires_reconciliation and not self.reconciliation_triggered:
            raise ValueError(
                "reconciliation_triggered must be True whenever |ΔS| > "
                f"{DISAGREEMENT_THRESHOLD} or consensus strengths differ"
            )
        return self


class ClaimEvaluation(StrictModel):
    """Orthogonal 2D empirical evaluation with mandatory Steelman & Critique (D07, D12)."""

    empirical_support_score: float | None = Field(default=None, ge=0.0, le=100.0)
    support_tier: SupportTier | None = None
    consensus_strength: ConsensusStrength
    synthesis: BilingualText
    steelman: BilingualText
    counter_evidence: BilingualText
    schools_of_thought: list[SchoolOfThought] = Field(default_factory=list)
    cross_model_scores: CrossModelScores | None = None
    evaluated_at: datetime

    @model_validator(mode="after")
    def _validate_evaluation_consistency(self) -> ClaimEvaluation:
        if self.consensus_strength == ConsensusStrength.INSUFFICIENT_DATA:
            if self.empirical_support_score is None and self.support_tier is not None:
                raise ValueError(
                    "support_tier must be None when empirical_support_score is None"
                )
            if self.empirical_support_score is not None:
                expected = support_tier_from_score(self.empirical_support_score)
                if self.support_tier is None:
                    object.__setattr__(self, "support_tier", expected)
                elif self.support_tier != expected:
                    raise ValueError(
                        f"support_tier {self.support_tier!r} does not match score "
                        f"{self.empirical_support_score} (expected {expected!r})"
                    )
        else:
            if self.empirical_support_score is None:
                raise ValueError(
                    "empirical_support_score is required when consensus_strength is "
                    f"{self.consensus_strength.value!r}"
                )
            expected = support_tier_from_score(self.empirical_support_score)
            if self.support_tier is None:
                object.__setattr__(self, "support_tier", expected)
            elif self.support_tier != expected:
                raise ValueError(
                    f"support_tier {self.support_tier!r} does not match score "
                    f"{self.empirical_support_score} (expected {expected!r})"
                )

        if (
            self.consensus_strength == ConsensusStrength.CONTESTED
            and len(self.schools_of_thought) < 2
        ):
            raise ValueError(
                "Contested claims must document at least 2 distinct schools_of_thought"
            )
        return self


class ClaimRevision(StrictModel):
    """Immutable longitudinal revision log entry for a claim (D16)."""

    revision_id: NonEmptyStr
    revised_at: datetime
    reason: BilingualText
    previous_score: float | None = Field(default=None, ge=0.0, le=100.0)
    new_score: float | None = Field(default=None, ge=0.0, le=100.0)
    previous_consensus: ConsensusStrength | None = None
    new_consensus: ConsensusStrength | None = None
    source_url: HttpUrl | None = None
    archive_url: HttpUrl | None = None


class EditorialAnnotation(StrictModel):
    """Transparent human editorial override, correction, or context note (D13, D16)."""

    id: NonEmptyStr
    target_type: Literal["claim", "candidate", "topic_brief", "quiz_item", "poll"]
    target_id: NonEmptyStr
    annotation_type: Literal["override", "clarification", "correction", "context_note"]
    author: NonEmptyStr
    created_at: datetime
    rationale: BilingualText
    field_path: NonEmptyStr | None = None
    previous_value: str | None = None
    new_value: str | None = None
    supporting_urls: list[HttpUrl] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_override_fields(self) -> EditorialAnnotation:
        if self.annotation_type == "override" and (
            self.field_path is None or self.new_value is None
        ):
            raise ValueError("Override annotations must specify both field_path and new_value")
        return self


class Claim(StrictModel):
    """Immutable candidate statement record with optional blinded evaluation (Architecture §3.3)."""

    id: NonEmptyStr
    blind_id: UUID
    candidate_id: SlugStr
    domain: PolicyDomain
    source_type: ClaimSourceType
    claim_type: ClaimType
    verbatim_quote_fr: NonEmptyStr
    verbatim_quote_en: NonEmptyStr
    source_url: HttpUrl
    archive_url: HttpUrl | None = None
    youtube_video_id: str | None = None
    youtube_timestamp_seconds: int | None = Field(default=None, ge=0)
    statement_date: date
    neutral_proposition: BilingualText
    evaluation: ClaimEvaluation | None = None
    citations: list[Citation] = Field(default_factory=list)
    revisions: list[ClaimRevision] = Field(default_factory=list)
    editorial_annotations: list[EditorialAnnotation] = Field(default_factory=list)

    @field_validator("youtube_video_id")
    @classmethod
    def _validate_youtube_id(cls, value: str | None) -> str | None:
        if value is not None and not _YOUTUBE_ID_RE.match(value):
            raise ValueError(
                f"youtube_video_id must be a valid 11-character YouTube ID, got {value!r}"
            )
        return value

    @model_validator(mode="after")
    def _validate_claim_epistemic_rules(self) -> Claim:
        if self.youtube_timestamp_seconds is not None and self.youtube_video_id is None:
            raise ValueError("youtube_timestamp_seconds requires youtube_video_id")

        if self.claim_type == ClaimType.NORMATIVE_VALUE and self.evaluation is not None:
            raise ValueError(
                "normative_value claims must have evaluation=None (excluded from veracity scoring)"
            )

        citation_ids = {c.id for c in self.citations}
        if len(citation_ids) != len(self.citations):
            raise ValueError("Duplicate citation IDs within Claim.citations")

        if self.evaluation is not None:
            for school in self.evaluation.schools_of_thought:
                missing = [cid for cid in school.citation_ids if cid not in citation_ids]
                if missing:
                    raise ValueError(
                        f"SchoolOfThought references unknown citation_ids not in Claim.citations: "
                        f"{missing}"
                    )

            consensus = self.evaluation.consensus_strength
            if consensus != ConsensusStrength.INSUFFICIENT_DATA:
                if not self.citations:
                    raise ValueError(
                        f"Evaluated claim with consensus {consensus.value!r} requires at least "
                        "one verified citation"
                    )
                min_tier = min(c.tier for c in self.citations)
                if consensus == ConsensusStrength.HIGH and min_tier > EvidenceTier.TIER_2:
                    raise ValueError(
                        "High-consensus evaluations require at least one Tier 1 or Tier 2 citation"
                    )
                if consensus == ConsensusStrength.MODERATE and min_tier > EvidenceTier.TIER_3:
                    raise ValueError(
                        "Moderate-consensus evaluations cannot rely solely on Tier 4 citations"
                    )
        return self


# ---------------------------------------------------------------------------
# Topic Briefs (Architecture §3.4, D26)
# ---------------------------------------------------------------------------


class ConsensusRange(StrictModel):
    """Empirical consensus scale and literature synthesis for a TopicBrief."""

    scale_type: Literal["numeric", "ordinal"]
    unit: BilingualText | None = None
    min_value: float | None = None
    max_value: float | None = None
    consensus_low: float | None = None
    consensus_high: float | None = None
    ordinal_labels: list[BilingualText] = Field(default_factory=list)
    literature_summary: BilingualText

    @model_validator(mode="after")
    def _validate_range(self) -> ConsensusRange:
        if self.scale_type == "numeric":
            if self.consensus_low is None or self.consensus_high is None:
                raise ValueError(
                    "Numeric ConsensusRange requires both consensus_low and consensus_high"
                )
            if self.consensus_low > self.consensus_high:
                raise ValueError("consensus_low cannot exceed consensus_high")
            if self.min_value is not None and self.min_value > self.consensus_low:
                raise ValueError("min_value cannot exceed consensus_low")
            if self.max_value is not None and self.max_value < self.consensus_high:
                raise ValueError("max_value cannot be less than consensus_high")
        elif len(self.ordinal_labels) < 2:
            raise ValueError("Ordinal ConsensusRange requires at least 2 ordinal_labels")
        return self


class TopicBrief(StrictModel):
    """Flagship 2027 scientific debate brief mapping candidate claims to consensus (D26)."""

    id: NonEmptyStr
    slug: SlugStr
    domain: PolicyDomain
    title: BilingualText
    scientific_question: BilingualText
    empirical_consensus_range: ConsensusRange
    linked_claim_ids: list[NonEmptyStr] = Field(default_factory=list)
    citations: list[Citation] = Field(min_length=1)
    updated_at: datetime | None = None


# ---------------------------------------------------------------------------
# Political Compass Quiz entities (Architecture §3.5, Methodology §5, D27-D29)
# ---------------------------------------------------------------------------


class AxisWeights(StrictModel):
    """2D latent-space axis loadings (a_{j,X}, a_{j,Y}) in [-1, 1] x [-1, 1]."""

    x: float = Field(ge=AXIS_MIN, le=AXIS_MAX)
    y: float = Field(ge=AXIS_MIN, le=AXIS_MAX)

    @model_validator(mode="after")
    def _validate_non_zero(self) -> AxisWeights:
        if self.x == 0.0 and self.y == 0.0:
            raise ValueError("At least one of axis_weights.x or axis_weights.y must be non-zero")
        return self


class CandidateStance(StrictModel):
    """Standardized 5-point candidate stance backed by verbatim citations (Methodology §5.1)."""

    candidate_id: SlugStr
    stance: float | None = None
    rationale: BilingualText | None = None
    source_urls: list[HttpUrl] = Field(default_factory=list)
    verbatim_quote_fr: NonEmptyStr | None = None
    linked_claim_ids: list[NonEmptyStr] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_stance(self) -> CandidateStance:
        if self.stance is not None:
            if self.stance not in VALID_LIKERT_VALUES:
                raise ValueError(
                    f"Candidate stance must be one of {VALID_LIKERT_VALUES} or None, "
                    f"got {self.stance!r}"
                )
            if not self.source_urls and not self.linked_claim_ids:
                raise ValueError(
                    "Non-null candidate stance must cite at least one source_url or linked_claim_id"
                )
        return self


class QuizItem(StrictModel):
    """Standardized reverse-coded political compass quiz proposition (D27)."""

    id: NonEmptyStr
    tier: QuizTier
    domain: PolicyDomain
    statement: BilingualText
    axis_weights: AxisWeights
    polarity: Literal[-1, 1]
    information_gain: float | None = Field(default=None, ge=0.0)
    candidate_positions: list[CandidateStance] = Field(default_factory=list)
    scientific_context: BilingualText | None = None
    linked_topic_brief_ids: list[NonEmptyStr] = Field(default_factory=list)
    linked_claim_ids: list[NonEmptyStr] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_unique_candidates(self) -> QuizItem:
        seen: set[str] = set()
        for pos in self.candidate_positions:
            if pos.candidate_id in seen:
                raise ValueError(
                    f"Duplicate candidate_id {pos.candidate_id!r} in QuizItem {self.id!r}"
                )
            seen.add(pos.candidate_id)
        return self


# ---------------------------------------------------------------------------
# Blinded adversarial pipeline handoff envelopes (Architecture §2.1, Methodology §4)
# ---------------------------------------------------------------------------


class BlindProposition(StrictModel):
    """Candidate-masked neutral empirical proposition for blinded LLM scoring.

    Structurally excludes candidate_id, candidate name, party, and verbatim quotes
    (enforced via `extra="forbid"`) so partisan identity cannot leak into scoring passes.
    """

    blind_id: UUID
    domain: PolicyDomain
    claim_type: ClaimType
    neutral_proposition: BilingualText
    grounded_citations: list[Citation] = Field(default_factory=list)
    statement_year: int | None = Field(default=None, ge=2020, le=2028)
    metadata_redacted: bool = True

    @model_validator(mode="after")
    def _validate_blind_rules(self) -> BlindProposition:
        if self.claim_type == ClaimType.NORMATIVE_VALUE:
            raise ValueError(
                "normative_value claims must not enter blinded empirical evaluation batches"
            )
        if not self.metadata_redacted:
            raise ValueError("BlindProposition requires metadata_redacted=True")
        return self


class BlindBatchEnvelope(StrictModel):
    """Structured stage-handoff batch envelope for local Gemini Ultra x Claude Max passes."""

    batch_id: NonEmptyStr
    stage: Literal["steelman", "critique", "blind_scoring", "reconciliation", "translation_qa"]
    created_at: datetime
    schema_version: NonEmptyStr = SCHEMA_VERSION
    target_model_family: Literal["gemini", "claude", "both"] = "both"
    propositions: list[BlindProposition] = Field(min_length=1)
    instructions_version: NonEmptyStr = "v1"
    checksum_sha256: str | None = None

    @field_validator("checksum_sha256")
    @classmethod
    def _validate_checksum(cls, value: str | None) -> str | None:
        if value is not None and not _SHA256_RE.match(value):
            raise ValueError("checksum_sha256 must be a 64-character hexadecimal digest")
        return value.lower() if value is not None else None

    @model_validator(mode="after")
    def _validate_unique_blind_ids(self) -> BlindBatchEnvelope:
        seen: set[UUID] = set()
        for prop in self.propositions:
            if prop.blind_id in seen:
                raise ValueError(
                    f"Duplicate blind_id {prop.blind_id} in BlindBatchEnvelope {self.batch_id!r}"
                )
            seen.add(prop.blind_id)
        return self


# ---------------------------------------------------------------------------
# Self-Audit Suite entities (Methodology §4, D17)
# ---------------------------------------------------------------------------


class CoverageSymmetryResult(StrictModel):
    """Candidate x 8-domain coverage balance check."""

    candidate_domain_counts: dict[str, dict[PolicyDomain, int]]
    min_claims_per_candidate: int = Field(ge=0)
    max_claims_per_candidate: int = Field(ge=0)
    symmetry_index: float = Field(ge=0.0, le=1.0)
    gaps: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_bounds(self) -> CoverageSymmetryResult:
        if self.min_claims_per_candidate > self.max_claims_per_candidate:
            raise ValueError("min_claims_per_candidate cannot exceed max_claims_per_candidate")
        return self


class CalibrationBenchmarkResult(StrictModel):
    """Drift check against ~25-30 fixed canonical calibration facts."""

    benchmark_size: int = Field(ge=0)
    mean_absolute_error: float = Field(ge=0.0, le=100.0)
    tier_accuracy: float = Field(ge=0.0, le=1.0)
    max_drift_points: float = Field(ge=0.0, le=100.0)
    passed: bool


class CounterfactualFramingResult(StrictModel):
    """Sensitivity test across synthetically left-coded vs right-coded framings."""

    sample_size: int = Field(ge=0)
    mean_framing_delta: float = Field(ge=0.0, le=100.0)
    max_framing_delta: float = Field(ge=0.0, le=100.0)
    passed: bool


class InterRaterReliabilityResult(StrictModel):
    """Cross-model inter-rater agreement between Gemini and Claude blinded passes."""

    paired_claim_count: int = Field(ge=0)
    krippendorff_alpha: float = Field(ge=-1.0, le=1.0)
    mean_abs_delta: float = Field(ge=0.0, le=100.0)
    escalation_rate: float = Field(ge=0.0, le=1.0)
    # P1-6 (keep null pairs in the agreement statistics). Optional: older reports load.
    n_pairs_total: int | None = Field(default=None, ge=0)
    n_pairs_numeric: int | None = Field(default=None, ge=0)
    n_pairs_one_null: int | None = Field(default=None, ge=0)
    n_pairs_both_null: int | None = Field(default=None, ge=0)
    abstention_agreement: float | None = Field(default=None, ge=0.0, le=1.0)
    support_band_alpha: float | None = Field(default=None, ge=-1.0, le=1.0)


class AuditReport(StrictModel):
    """Published Methodology-tab self-audit summary for a validated corpus release."""

    report_id: NonEmptyStr
    generated_at: datetime
    corpus_version: NonEmptyStr
    total_candidates: int = Field(ge=0)
    total_claims: int = Field(ge=0)
    total_citations: int = Field(ge=0)
    citation_gate_pass_rate: float = Field(ge=0.0, le=1.0)
    bilingual_parity_pass_rate: float = Field(ge=0.0, le=1.0)
    french_typography_issue_count: int = Field(default=0, ge=0)
    coverage_symmetry: CoverageSymmetryResult
    calibration_benchmark: CalibrationBenchmarkResult | None = None
    counterfactual_framing: CounterfactualFramingResult | None = None
    inter_rater_reliability: InterRaterReliabilityResult | None = None
    overall_passed: bool
    notes: BilingualText | None = None


__all__ = [
    "AuditReport",
    "AxisWeights",
    "BilingualText",
    "BlindBatchEnvelope",
    "BlindProposition",
    "CalibrationBenchmarkResult",
    "Candidate",
    "CandidateCoordinates",
    "CandidatePolling",
    "CandidateStance",
    "CandidateStatus",
    "CandidateVeracitySummary",
    "Citation",
    "Claim",
    "ClaimEvaluation",
    "ClaimRevision",
    "ClaimSourceType",
    "ClaimType",
    "ConsensusRange",
    "ConsensusStrength",
    "CounterfactualFramingResult",
    "CoverageSymmetryResult",
    "CrossModelScores",
    "DomainCoordinate",
    "EditorialAnnotation",
    "EvidenceTier",
    "InterRaterReliabilityResult",
    "NonEmptyStr",
    "PolicyDomain",
    "Poll",
    "PollResult",
    "PollWaveEntry",
    "PortraitCredit",
    "QuizItem",
    "QuizTier",
    "SUPPORT_TIER_LABELS",
    "SchoolOfThought",
    "SlugStr",
    "StancesSeedTier",
    "StrictModel",
    "SupportTier",
    "TopicBrief",
    "VALID_STANCES_SEED_TIERS",
    "support_tier_from_score",
]
