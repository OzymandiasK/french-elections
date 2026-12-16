"""Polling ingestion, certification validation, recency weighting, and D04/D05 eligibility.

Implements Methodology §1 and Design Decisions D02, D04, and D05 for
France 2027 — Bas les masques (`french-elections`):

- Certified *Commission des sondages* pollster validation & canonicalization
  (case/diacritic/separator-insensitive matching across known French institute
  mergers and co-branding variants such as ``IFOP-Fiducial``, ``Ipsos-Sopra Steria``,
  ``Toluna Harris Interactive``, and ``BVA Xsight``).
- Loi du 19 juillet 1977 polling metadata enforcement.
- Rolling 90-day window filtering on ``fieldwork_end``.
- Exponential recency decay weighting (21-day half-life).
- Distinct-wave deduplication across multi-hypothesis surveys so multiple
  scenarios from the same survey wave never inflate eligibility wave counts.
- Candidate lifecycle state evaluation (``active``, ``below_threshold``,
  ``withdrawn``, ``non_qualified``) before and after the official 500-*parrainages*
  list, enforcing D05's primary-hypothesis qualification requirement by default so
  undeclared alternative-hypothesis-only figures remain ``non_qualified`` while
  preserving their alternative-hypothesis range and disclosure notes.
- Primary vs. alternative hypothesis separation with bilingual French/English
  disclosure notes compliant with *Imprimerie nationale* micro-typography.
- Tolerant raw seed JSON normalizer (``load_polls_seed``) converting seed files
  into strict Pydantic v2 ``Poll`` instances with actionable error reporting.
"""

from __future__ import annotations

import json
import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

from pydantic import ValidationError

from french_elections.config import (
    CERTIFIED_POLLSTERS,
    POLL_HALF_LIFE_DAYS,
    POLL_MIN_INSTITUTES,
    POLL_MIN_WAVES,
    POLL_THRESHOLD_PCT,
    POLL_WINDOW_DAYS,
)
from french_elections.schemas import (
    BilingualText,
    CandidatePolling,
    CandidateStatus,
    Poll,
    PollResult,
    PollWaveEntry,
)
from french_elections.typography import (
    NNBSP,
    format_french_percent,
    format_french_typography,
)

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


class PollValidationError(ValueError):
    """Raised when one or more polling records violate certification or Loi 1977 rules.

    Attributes:
        errors: Tuple of human-readable validation error strings.
    """

    def __init__(self, message: str, errors: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.errors: tuple[str, ...] = tuple(errors) if errors else (message,)


class PollSeedError(PollValidationError):
    """Raised when a raw polls seed JSON file cannot be parsed or normalized cleanly."""


# ---------------------------------------------------------------------------
# Pollster normalization & certification matching
# ---------------------------------------------------------------------------

_NON_ALNUM_RE: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9]+")
_SLUG_INVALID_RE: Final[re.Pattern[str]] = re.compile(r"[^a-z0-9]+")
_PM_NUMBER_RE: Final[re.Pattern[str]] = re.compile(r"(?:±|\+/-|\+-)\s*(\d+(?:[.,]\d+)?)")
_CI_NOISE_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:"
    r"(?:intervalle\s+de\s+confiance|confidence\s+interval|ic|ci)\s*(?:a|à|de|of)?\s*\d{2,3}\s*%?"
    r"|\b9[059]\s*%"
    r"|\b\d{1,2}\s+(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|"
    r"ao[ûu]t|septembre|octobre|novembre|d[ée]cembre)\s+\d{4}\b"
    r"|\b1977\b"
    r"|\bn\s*=\s*\d[\d\s\u00a0\u202f.,]*"
    r"|\b\d{1,3}(?:[\s\u00a0\u202f]\d{3})+\b"
    r")",
    re.IGNORECASE,
)
_PLAIN_NUMBER_RE: Final[re.Pattern[str]] = re.compile(r"\d+(?:[.,]\d+)?")


def _strip_accents_lower(text: str) -> str:
    """Fold Unicode diacritics and lowercase a string deterministically."""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.lower()


def _normalize_pollster_text(text: str) -> str:
    """Normalize pollster name to lowercase ASCII tokens separated by single spaces."""
    folded = _strip_accents_lower(text)
    return _NON_ALNUM_RE.sub(" ", folded).strip()


def _slugify(text: str) -> str:
    """Convert arbitrary candidate name or loose ID into a canonical lowercase slug."""
    folded = _strip_accents_lower(text)
    return _SLUG_INVALID_RE.sub("-", folded).strip("-")


def _coerce_date_arg(value: date, name: str = "date") -> date:
    """Validate and coerce ``date`` (or ``datetime``) into a plain ``datetime.date``."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    raise TypeError(f"{name} must be a datetime.date, got {type(value).__name__}")


# Canonical institute identity map for known Commission des sondages pollsters and
# their official French co-branding, merger, and spacing variants.
# Note: Toluna and Harris Interactive merged into a single institute ("Toluna Harris
# Interactive"); mapping all variants to one canonical name prevents double-counting
# a single institute toward D05's `>= 2 distinct institutes` requirement.
_POLLSTER_CANONICAL_ALIASES: Final[dict[str, str]] = {
    # IFOP
    "ifop": "IFOP",
    "institut ifop": "IFOP",
    "ifop fiducial": "IFOP",
    "ifop france": "IFOP",
    "ifop opinion": "IFOP",
    "ifop public": "IFOP",
    "ifop sondages": "IFOP",
    # Ipsos
    "ipsos": "Ipsos",
    "institut ipsos": "Ipsos",
    "ipsos sopra steria": "Ipsos",
    "ipsos bva": "Ipsos",
    "ipsos bva cesi": "Ipsos",
    "ipsos cesi": "Ipsos",
    "ipsos digital": "Ipsos",
    "ipsos france": "Ipsos",
    "ipsos public affairs": "Ipsos",
    # Elabe
    "elabe": "Elabe",
    "institut elabe": "Elabe",
    "elabe etudes": "Elabe",
    "elabe france": "Elabe",
    # OpinionWay
    "opinionway": "OpinionWay",
    "opinion way": "OpinionWay",
    "institut opinionway": "OpinionWay",
    "institut opinion way": "OpinionWay",
    "opinionway vae solis": "OpinionWay",
    "opinion way vae solis": "OpinionWay",
    # Toluna Harris Interactive (single merged institute per Methodology §1.1)
    "harris interactive": "Toluna Harris Interactive",
    "harris interactive france": "Toluna Harris Interactive",
    "institut harris interactive": "Toluna Harris Interactive",
    "toluna": "Toluna Harris Interactive",
    "toluna france": "Toluna Harris Interactive",
    "toluna harris interactive": "Toluna Harris Interactive",
    "toluna harris interactive france": "Toluna Harris Interactive",
    "harris interactive toluna": "Toluna Harris Interactive",
    "toluna harris": "Toluna Harris Interactive",
    "harris toluna": "Toluna Harris Interactive",
    # Odoxa
    "odoxa": "Odoxa",
    "institut odoxa": "Odoxa",
    "odoxa backbone": "Odoxa",
    "odoxa backbone consulting": "Odoxa",
    "odoxa mascaret": "Odoxa",
    "odoxa france": "Odoxa",
    # Cluster17
    "cluster17": "Cluster17",
    "cluster 17": "Cluster17",
    "institut cluster17": "Cluster17",
    "institut cluster 17": "Cluster17",
    # BVA Xsight
    "bva": "BVA Xsight",
    "bva xsight": "BVA Xsight",
    "bvaxsight": "BVA Xsight",
    "institut bva": "BVA Xsight",
    "bva opinion": "BVA Xsight",
    "bva france": "BVA Xsight",
    "bva group": "BVA Xsight",
    # CSA
    "csa": "CSA",
    "institut csa": "CSA",
    "csa research": "CSA",
    "csa france": "CSA",
    "csa sondages": "CSA",
    # Verian (formerly Kantar Public France)
    "verian": "Verian",
    "institut verian": "Verian",
    "verian epoka": "Verian",
    "verian france": "Verian",
    "verian public": "Verian",
    "verian kantar": "Verian",
    "verian kantar public": "Verian",
    "verian ex kantar": "Verian",
    "verian ex kantar public": "Verian",
}

# Build dynamic fallback lookup directly from frozen config.CERTIFIED_POLLSTERS
# so any certified pollster listed in config is always recognized.
_CONFIG_POLLSTER_LOOKUP: Final[dict[str, str]] = {
    _normalize_pollster_text(name): _POLLSTER_CANONICAL_ALIASES.get(
        _normalize_pollster_text(name),
        name,
    )
    for name in CERTIFIED_POLLSTERS
}


def canonicalize_pollster(pollster: str) -> str | None:
    """Resolve a raw pollster string to its canonical certified institute name.

    Performs case-, diacritic-, and separator-insensitive matching against
    ``CERTIFIED_POLLSTERS`` and known official French polling-house variants
    (e.g., ``IFOP-Fiducial`` -> ``"IFOP"``, ``Ipsos-Sopra Steria`` -> ``"Ipsos"``,
    ``Toluna Harris Interactive`` / ``Harris Interactive`` / ``Toluna`` ->
    ``"Toluna Harris Interactive"``, ``BVA Xsight`` -> ``"BVA Xsight"``).

    Args:
        pollster: Raw pollster label from a poll record or seed file.

    Returns:
        Canonical institute name if certified, or ``None`` if unrecognized/uncertified.
    """
    if not isinstance(pollster, str):
        return None
    normalized = _normalize_pollster_text(pollster)
    if not normalized:
        return None

    if normalized in _POLLSTER_CANONICAL_ALIASES:
        return _POLLSTER_CANONICAL_ALIASES[normalized]
    if normalized in _CONFIG_POLLSTER_LOOKUP:
        return _CONFIG_POLLSTER_LOOKUP[normalized]

    compact = normalized.replace(" ", "")
    if compact in _POLLSTER_CANONICAL_ALIASES:
        return _POLLSTER_CANONICAL_ALIASES[compact]
    if compact in _CONFIG_POLLSTER_LOOKUP:
        return _CONFIG_POLLSTER_LOOKUP[compact]

    # Accept optional leading "institut " before any config-listed certified pollster.
    if normalized.startswith("institut "):
        remainder = normalized.removeprefix("institut ").strip()
        if remainder in _POLLSTER_CANONICAL_ALIASES:
            return _POLLSTER_CANONICAL_ALIASES[remainder]
        if remainder in _CONFIG_POLLSTER_LOOKUP:
            return _CONFIG_POLLSTER_LOOKUP[remainder]

    return None


def validate_certified_pollster(pollster: str) -> bool:
    """Return True if ``pollster`` matches a certified *Commission des sondages* institute.

    Matching is case-, diacritic-, and punctuation-insensitive against
    ``CERTIFIED_POLLSTERS``, including official French variants such as
    ``Toluna Harris Interactive``, ``BVA Xsight``, ``IFOP-Fiducial``, and
    ``Ipsos-Sopra Steria``.

    Args:
        pollster: Polling institute name to validate.

    Returns:
        ``True`` if the pollster is recognized as certified, ``False`` otherwise.
    """
    return canonicalize_pollster(pollster) is not None


def is_certified_poll(poll: Poll) -> bool:
    """Return True iff a ``Poll`` is both flagged certified and from a certified institute.

    Args:
        poll: Validated ``Poll`` instance.

    Returns:
        ``True`` if ``poll.commission_des_sondages_certified`` is ``True`` and
        ``validate_certified_pollster(poll.pollster)`` succeeds.
    """
    return bool(poll.commission_des_sondages_certified) and validate_certified_pollster(
        poll.pollster
    )


def check_loi_1977_metadata(poll: Poll) -> list[str]:
    """Audit a ``Poll`` instance for Loi du 19 juillet 1977 compliance and certification.

    Args:
        poll: ``Poll`` instance to inspect.

    Returns:
        List of compliance violation messages (empty when fully compliant).
    """
    issues: list[str] = []
    if not poll.pollster.strip():
        issues.append("Missing required Loi 1977 field: pollster")
    elif not validate_certified_pollster(poll.pollster):
        issues.append(
            f"Uncertified pollster {poll.pollster!r} (must match Commission des sondages roster)"
        )
    if not poll.commission_des_sondages_certified:
        issues.append(
            f"Poll '{poll.id}' is explicitly marked commission_des_sondages_certified=False"
        )
    if not poll.commissioner.strip():
        issues.append("Missing required Loi 1977 field: commissioner")
    if poll.fieldwork_end < poll.fieldwork_start:
        issues.append("Loi 1977 fieldwork dates invalid: fieldwork_end precedes fieldwork_start")
    if poll.publication_date is not None and poll.publication_date < poll.fieldwork_end:
        issues.append("publication_date cannot precede fieldwork_end")
    if poll.sample_size <= 0:
        issues.append("Loi 1977 sample_size must be a positive integer")
    if not poll.sampling_method.strip():
        issues.append("Missing required Loi 1977 field: sampling_method")
    if not (0.0 < poll.margin_of_error <= 20.0):
        issues.append("Loi 1977 margin_of_error must be within (0.0, 20.0]")
    return issues


def validate_loi_1977_metadata(poll: Poll) -> None:
    """Raise ``PollValidationError`` if ``poll`` violates Loi 1977 or certification rules.

    Args:
        poll: ``Poll`` instance to validate.

    Raises:
        PollValidationError: If any legal metadata or pollster certification check fails.
    """
    issues = check_loi_1977_metadata(poll)
    if issues:
        raise PollValidationError(
            f"Poll '{poll.id}' failed Loi 1977 / certification validation: " + "; ".join(issues),
            errors=issues,
        )


def compute_theoretical_margin_of_error(sample_size: int, p: float = 0.5) -> float:
    """Compute theoretical 95% confidence binomial margin of error in percentage points.

    Utility helper (``1.96 * sqrt(p * (1 - p) / n) * 100``) for audit reference;
    never silently substitutes for missing Loi 1977 metadata during strict validation.

    Args:
        sample_size: Positive survey sample size ``n``.
        p: Assumed proportion in ``(0, 1)`` (default ``0.5`` for conservative upper bound).

    Returns:
        Margin of error in percentage points, rounded to 2 decimal places.

    Raises:
        ValueError: If ``sample_size <= 0`` or ``p`` is outside ``(0, 1)``.
    """
    if isinstance(sample_size, bool) or sample_size <= 0:
        raise ValueError(f"sample_size must be a positive integer, got {sample_size!r}")
    if isinstance(p, bool) or not (0.0 < p < 1.0):
        raise ValueError(f"p must be strictly between 0 and 1, got {p!r}")
    return round(1.96 * math.sqrt((p * (1.0 - p)) / sample_size) * 100.0, 2)


# ---------------------------------------------------------------------------
# Rolling window & exponential recency decay
# ---------------------------------------------------------------------------


def filter_rolling_window(
    polls: Sequence[Poll],
    as_of: date,
    window_days: int = POLL_WINDOW_DAYS,
) -> list[Poll]:
    """Filter polls whose ``fieldwork_end`` falls within ``[as_of - window_days, as_of]``.

    Args:
        polls: Sequence of ``Poll`` records.
        as_of: Reference snapshot date (inclusive upper bound).
        window_days: Rolling window length in days (default ``POLL_WINDOW_DAYS = 90``).

    Returns:
        New list of polls inside the closed interval ``[as_of - window_days, as_of]``,
        preserving input order.

    Raises:
        ValueError: If ``window_days`` is negative or boolean.
    """
    ref_date = _coerce_date_arg(as_of, "as_of")
    if isinstance(window_days, bool) or window_days < 0:
        raise ValueError(f"window_days must be a non-negative integer, got {window_days!r}")

    cutoff = ref_date - timedelta(days=window_days)
    return [poll for poll in polls if cutoff <= poll.fieldwork_end <= ref_date]


def compute_exponential_weight(
    fieldwork_end: date,
    as_of: date,
    half_life_days: float = POLL_HALF_LIFE_DAYS,
) -> float:
    """Compute exponential recency decay weight ``0.5 ** (age_days / half_life_days)``.

    Args:
        fieldwork_end: End date of the poll wave's fieldwork.
        as_of: Reference snapshot date (must be on or after ``fieldwork_end``).
        half_life_days: Decay half-life in days (default ``POLL_HALF_LIFE_DAYS = 21.0``).

    Returns:
        Recency weight in ``(0.0, 1.0]`` (``1.0`` at age 0, ``0.5`` at age 21,
        ``0.25`` at age 42 for the default 21-day half-life).

    Raises:
        ValueError: If ``fieldwork_end > as_of`` or ``half_life_days`` is not positive/finite.
    """
    end_date = _coerce_date_arg(fieldwork_end, "fieldwork_end")
    ref_date = _coerce_date_arg(as_of, "as_of")
    if (
        isinstance(half_life_days, bool)
        or not isinstance(half_life_days, (int, float))
        or math.isnan(half_life_days)
        or math.isinf(half_life_days)
        or half_life_days <= 0.0
    ):
        raise ValueError(f"half_life_days must be a positive finite number, got {half_life_days!r}")

    age_days = (ref_date - end_date).days
    if age_days < 0:
        raise ValueError(
            f"fieldwork_end ({end_date.isoformat()}) cannot be after as_of ({ref_date.isoformat()})"
        )
    return float(0.5 ** (age_days / float(half_life_days)))


# ---------------------------------------------------------------------------
# Internal wave deduplication & extraction helpers
# ---------------------------------------------------------------------------

_WaveKey = tuple[str, date, date, str, int, int]


def _deduplicate_polls_by_id(polls: Sequence[Poll]) -> list[Poll]:
    """Deduplicate poll records by exact ``poll.id`` while preserving first occurrence."""
    seen: set[str] = set()
    unique: list[Poll] = []
    for poll in polls:
        if poll.id not in seen:
            seen.add(poll.id)
            unique.append(poll)
    return unique


def _assign_wave_keys(polls: Sequence[Poll]) -> dict[str, _WaveKey]:
    """Assign each certified poll to a distinct survey wave key.

    Multiple hypotheses tested within the same survey wave (identical canonical
    pollster, fieldwork dates, commissioner, and sample size, with distinct
    ``(is_primary_hypothesis, hypothesis_label)`` pairs) share the same wave key so
    they count as a single wave under D05. Distinct polls with identical metadata
    and identical hypothesis signatures (e.g., separate poll IDs in synthetic
    fixtures) receive distinct slot indices.
    """
    slot_counts: dict[tuple[str, date, date, str, int, bool, str], int] = defaultdict(int)
    wave_keys: dict[str, _WaveKey] = {}

    for poll in polls:
        canonical = canonicalize_pollster(poll.pollster)
        if canonical is None:
            continue
        commissioner_norm = _normalize_pollster_text(poll.commissioner)
        label_norm = _normalize_pollster_text(poll.hypothesis_label)
        hyp_sig = (
            canonical,
            poll.fieldwork_start,
            poll.fieldwork_end,
            commissioner_norm,
            poll.sample_size,
            poll.is_primary_hypothesis,
            label_norm,
        )
        slot = slot_counts[hyp_sig]
        slot_counts[hyp_sig] = slot + 1
        wave_keys[poll.id] = (
            canonical,
            poll.fieldwork_start,
            poll.fieldwork_end,
            commissioner_norm,
            poll.sample_size,
            slot,
        )
    return wave_keys


def _candidate_result(poll: Poll, candidate_id: str) -> PollResult | None:
    """Return the ``PollResult`` for ``candidate_id`` within ``poll``, or ``None``."""
    for result in poll.results:
        if result.candidate_id == candidate_id:
            return result
    return None


def get_latest_fieldwork_date(
    candidate_id: str,
    polls: Sequence[Poll],
    as_of: date | None = None,
) -> date | None:
    """Return the latest certified ``fieldwork_end`` date for ``candidate_id``.

    Args:
        candidate_id: Candidate slug identifier.
        polls: Sequence of ``Poll`` records.
        as_of: Optional upper date bound; polls ending after ``as_of`` are ignored.

    Returns:
        Latest certified ``fieldwork_end`` date, or ``None`` if the candidate has
        no certified polls up to ``as_of``.
    """
    ref_date = _coerce_date_arg(as_of, "as_of") if as_of is not None else None
    latest: date | None = None
    for poll in _deduplicate_polls_by_id(polls):
        if not is_certified_poll(poll):
            continue
        if ref_date is not None and poll.fieldwork_end > ref_date:
            continue
        if _candidate_result(poll, candidate_id) is None:
            continue
        if latest is None or poll.fieldwork_end > latest:
            latest = poll.fieldwork_end
    return latest


def _summarize_window_waves(
    candidate_id: str,
    window_certified_polls: Sequence[Poll],
    threshold_pct: float,
) -> dict[str, Any]:
    """Compute overall and primary-only distinct wave/institute counts in a window."""
    wave_keys = _assign_wave_keys(window_certified_polls)
    waves_tested: set[_WaveKey] = set()
    institutes_tested: set[str] = set()
    waves_qualifying: set[_WaveKey] = set()
    institutes_qualifying: set[str] = set()
    qualifying_poll_ids: list[str] = []

    primary_waves_tested: set[_WaveKey] = set()
    primary_institutes_tested: set[str] = set()
    primary_waves_qualifying: set[_WaveKey] = set()
    primary_institutes_qualifying: set[str] = set()
    primary_qualifying_poll_ids: list[str] = []

    for poll in window_certified_polls:
        result = _candidate_result(poll, candidate_id)
        if result is None:
            continue
        canonical = canonicalize_pollster(poll.pollster)
        if canonical is None:
            continue
        wave_key = wave_keys[poll.id]
        waves_tested.add(wave_key)
        institutes_tested.add(canonical)
        if poll.is_primary_hypothesis:
            primary_waves_tested.add(wave_key)
            primary_institutes_tested.add(canonical)
        if result.voting_intention_pct >= threshold_pct:
            waves_qualifying.add(wave_key)
            institutes_qualifying.add(canonical)
            qualifying_poll_ids.append(poll.id)
            if poll.is_primary_hypothesis:
                primary_waves_qualifying.add(wave_key)
                primary_institutes_qualifying.add(canonical)
                primary_qualifying_poll_ids.append(poll.id)

    return {
        "wave_count_90d": len(waves_tested),
        "institute_count_90d": len(institutes_tested),
        "qualifying_waves_90d": len(waves_qualifying),
        "qualifying_institutes_90d": len(institutes_qualifying),
        "all_institutes_90d": sorted(institutes_tested),
        "qualifying_institutes": sorted(institutes_qualifying),
        "qualifying_poll_ids": sorted(qualifying_poll_ids),
        "primary_wave_count_90d": len(primary_waves_tested),
        "primary_institute_count_90d": len(primary_institutes_tested),
        "primary_qualifying_waves_90d": len(primary_waves_qualifying),
        "primary_qualifying_institutes_90d": len(primary_institutes_qualifying),
        "primary_qualifying_institutes": sorted(primary_institutes_qualifying),
        "primary_qualifying_poll_ids": sorted(primary_qualifying_poll_ids),
    }


# ---------------------------------------------------------------------------
# D04 & D05 candidate eligibility evaluation
# ---------------------------------------------------------------------------


def evaluate_candidate_eligibility(
    candidate_id: str,
    polls: Sequence[Poll],
    as_of: date,
    *,
    previous_qualified: bool = False,
    official_parrainages_ids: set[str] | None = None,
    withdrawn_ids: set[str] | None = None,
    threshold_pct: float = POLL_THRESHOLD_PCT,
    min_waves: int = POLL_MIN_WAVES,
    min_institutes: int = POLL_MIN_INSTITUTES,
    window_days: int = POLL_WINDOW_DAYS,
    require_primary_hypothesis: bool = True,
) -> tuple[CandidateStatus, dict[str, Any]]:
    """Evaluate a candidate's lifecycle status and D04/D05 qualification diagnostics.

    Lifecycle precedence (Methodology §1.1–§1.2, D04–D05):
    1. If ``candidate_id`` is in ``withdrawn_ids`` -> ``CandidateStatus.WITHDRAWN``.
    2. If ``official_parrainages_ids`` is provided (post-March 2027 Conseil
       constitutionnel 500-*parrainages* list):
       - in list -> ``CandidateStatus.ACTIVE``
       - not in list -> ``CandidateStatus.NON_QUALIFIED``
    3. Otherwise (rolling 90-day polling qualification under D05):
       - Achieves ``>= threshold_pct`` (default ``2.0%``) in ``>= min_waves``
         (default ``3``) distinct certified poll waves across ``>= min_institutes``
         (default ``2``) distinct certified institutes within
         ``[as_of - window_days, as_of]``, **and** (when
         ``require_primary_hypothesis=True``, the default) achieves at least
         ``1`` qualifying wave in a primary hypothesis
         (``is_primary_hypothesis=True``) within that same rolling window ->
         ``CandidateStatus.ACTIVE``.
       - Alternative-hypothesis-only figures (e.g., undeclared political figures
         tested solely in counterfactual scenarios) therefore remain
         ``CandidateStatus.NON_QUALIFIED`` under ``require_primary_hypothesis=True``
         while retaining their full polling history and scenario disclosures.
       - Below threshold with ``previous_qualified=True`` ->
         ``CandidateStatus.BELOW_THRESHOLD``
       - Below threshold with ``previous_qualified=False`` ->
         ``CandidateStatus.NON_QUALIFIED``

    Args:
        candidate_id: Candidate slug identifier.
        polls: Sequence of ``Poll`` records (uncertified and out-of-window polls are
            filtered out automatically and counted in diagnostics).
        as_of: Reference evaluation date.
        previous_qualified: Whether the candidate previously qualified and should
            transition to ``below_threshold`` rather than ``non_qualified`` if they
            dip below the rolling 90-day polling rule.
        official_parrainages_ids: Optional set of candidate IDs on the official
            Conseil constitutionnel 500-*parrainages* list.
        withdrawn_ids: Optional set of candidate IDs who officially withdrew.
        threshold_pct: Minimum voting-intention percentage per qualifying wave.
        min_waves: Minimum distinct qualifying waves required.
        min_institutes: Minimum distinct certified institutes required.
        window_days: Rolling window length in days.
        require_primary_hypothesis: If ``True`` (default per D05), require at least
            one qualifying wave (``>= threshold_pct``) in a primary hypothesis
            within the rolling window in addition to ``min_waves`` and
            ``min_institutes``. Set ``False`` for legacy all-hypothesis sensitivity
            analysis.

    Returns:
        Tuple ``(status, diagnostics)`` containing the resolved ``CandidateStatus``
        and a structured diagnostics dictionary explaining the decision.
    """
    ref_date = _coerce_date_arg(as_of, "as_of")
    unique_polls = _deduplicate_polls_by_id(polls)

    certified_polls = [poll for poll in unique_polls if is_certified_poll(poll)]
    excluded_uncertified_count = len(unique_polls) - len(certified_polls)

    window_certified_polls = filter_rolling_window(
        certified_polls,
        ref_date,
        window_days=window_days,
    )
    excluded_outside_window_count = len(certified_polls) - len(window_certified_polls)

    counts = _summarize_window_waves(
        candidate_id,
        window_certified_polls,
        threshold_pct=threshold_pct,
    )
    has_primary_qualification = counts["primary_qualifying_waves_90d"] >= 1
    meets_wave_and_institute_threshold = (
        counts["qualifying_waves_90d"] >= min_waves
        and counts["qualifying_institutes_90d"] >= min_institutes
    )
    meets_polling_threshold = meets_wave_and_institute_threshold and (
        not require_primary_hypothesis or has_primary_qualification
    )
    latest_fw = get_latest_fieldwork_date(candidate_id, certified_polls, as_of=ref_date)

    is_withdrawn = withdrawn_ids is not None and candidate_id in withdrawn_ids
    parrainages_qualified: bool | None = (
        None if official_parrainages_ids is None else (candidate_id in official_parrainages_ids)
    )

    if is_withdrawn:
        status = CandidateStatus.WITHDRAWN
        reason = "withdrawn"
    elif parrainages_qualified is not None:
        if parrainages_qualified:
            status = CandidateStatus.ACTIVE
            reason = "official_parrainages_qualified"
        else:
            status = CandidateStatus.NON_QUALIFIED
            reason = "official_parrainages_non_qualified"
    elif meets_polling_threshold:
        status = CandidateStatus.ACTIVE
        reason = "meets_polling_threshold"
    elif previous_qualified:
        status = CandidateStatus.BELOW_THRESHOLD
        reason = "below_threshold_previously_qualified"
    else:
        status = CandidateStatus.NON_QUALIFIED
        if (
            counts["qualifying_waves_90d"] < min_waves
            and counts["qualifying_institutes_90d"] < min_institutes
        ):
            reason = "insufficient_waves_and_institutes"
        elif counts["qualifying_waves_90d"] < min_waves:
            reason = "insufficient_waves"
        elif counts["qualifying_institutes_90d"] < min_institutes:
            reason = "insufficient_institutes"
        else:
            reason = "no_primary_hypothesis_qualification"

    diagnostics: dict[str, Any] = {
        "candidate_id": candidate_id,
        "as_of_date": ref_date,
        "status": status.value,
        "eligible": status is CandidateStatus.ACTIVE,
        "meets_polling_threshold": meets_polling_threshold,
        "reason": reason,
        "window_days": window_days,
        "threshold_pct": threshold_pct,
        "min_waves": min_waves,
        "min_institutes": min_institutes,
        "require_primary_hypothesis": require_primary_hypothesis,
        "has_primary_qualification": has_primary_qualification,
        "wave_count_90d": counts["wave_count_90d"],
        "institute_count_90d": counts["institute_count_90d"],
        "qualifying_waves_90d": counts["qualifying_waves_90d"],
        "qualifying_institutes_90d": counts["qualifying_institutes_90d"],
        "primary_wave_count_90d": counts["primary_wave_count_90d"],
        "primary_institute_count_90d": counts["primary_institute_count_90d"],
        "primary_qualifying_waves_90d": counts["primary_qualifying_waves_90d"],
        "primary_qualifying_institutes_90d": counts["primary_qualifying_institutes_90d"],
        "all_institutes_90d": counts["all_institutes_90d"],
        "qualifying_institutes": counts["qualifying_institutes"],
        "qualifying_poll_ids": counts["qualifying_poll_ids"],
        "primary_qualifying_institutes": counts["primary_qualifying_institutes"],
        "primary_qualifying_poll_ids": counts["primary_qualifying_poll_ids"],
        "excluded_uncertified_count": excluded_uncertified_count,
        "excluded_outside_window_count": excluded_outside_window_count,
        "latest_fieldwork_date": latest_fw,
        "previous_qualified": previous_qualified,
        "official_parrainages_qualified": parrainages_qualified,
        "withdrawn": is_withdrawn,
    }
    return status, diagnostics


# ---------------------------------------------------------------------------
# Recency-weighted polling aggregation & bilingual multi-hypothesis notes
# ---------------------------------------------------------------------------


def _build_scenario_notes(
    *,
    primary_count: int,
    alt_entries: Sequence[tuple[Poll, PollResult]],
    alt_min_pct: float,
    alt_max_pct: float,
    window_days: int,
    require_primary_hypothesis: bool = True,
) -> BilingualText:
    """Build bilingual FR/EN multi-hypothesis disclosure notes.

    French copy strictly follows *Imprimerie nationale* micro-typography
    (narrow no-break space ``\\u202F`` before ``%`` / ``;`` / ``:``, typographic
    apostrophe ``’``, French decimal comma via ``format_french_percent``).
    """
    unique_labels: list[str] = []
    seen_labels: set[str] = set()
    for poll, result in alt_entries:
        label = (result.tested_hypothesis or poll.hypothesis_label).strip()
        key = label.lower()
        if label and key not in seen_labels:
            seen_labels.add(key)
            unique_labels.append(label)

    displayed_labels = unique_labels[:3]
    extra_count = len(unique_labels) - len(displayed_labels)
    labels_fr = f"{NNBSP}; ".join(displayed_labels)
    labels_en = "; ".join(displayed_labels)
    if extra_count > 0:
        labels_fr += f" (+{extra_count} autre{'s' if extra_count > 1 else ''})"
        labels_en += f" (+{extra_count} more)"

    n_alt = len(alt_entries)
    alt_word_fr = "hypothèse alternative" if n_alt == 1 else "hypothèses alternatives"
    alt_word_en = "alternative hypothesis" if n_alt == 1 else "alternative hypotheses"

    min_fr = format_french_percent(alt_min_pct, decimals=1)
    max_fr = format_french_percent(alt_max_pct, decimals=1)
    if math.isclose(alt_min_pct, alt_max_pct, abs_tol=1e-9):
        range_fr = f"s’établissent à {min_fr}"
        range_en = f"stands at {alt_min_pct:.1f}%"
    else:
        range_fr = f"varient de {min_fr} à {max_fr}"
        range_en = f"ranges from {alt_min_pct:.1f}% to {alt_max_pct:.1f}%"

    if primary_count > 0:
        prim_word_fr = "hypothèse de référence" if primary_count == 1 else "hypothèses de référence"
        prim_word_en = (
            "primary-hypothesis wave" if primary_count == 1 else "primary-hypothesis waves"
        )
        fr_raw = (
            f"Moyenne principale calculée sur {primary_count} {prim_word_fr}. "
            f"Dans {n_alt} {alt_word_fr} ({labels_fr}), "
            f"les intentions de vote {range_fr}."
        )
        en_raw = (
            f"Headline average computed over {primary_count} {prim_word_en}. "
            f"Across {n_alt} {alt_word_en} ({labels_en}), "
            f"voting intention {range_en}."
        )
    elif require_primary_hypothesis:
        fr_raw = (
            f"Aucune hypothèse principale n’a testé cette candidature sur les "
            f"{window_days} derniers jours{NNBSP}; les tests en hypothèse alternative seule "
            f"ne confèrent pas le statut actif au titre de la règle D05. La moyenne "
            f"indicative affichée repose exclusivement sur {n_alt} {alt_word_fr} "
            f"({labels_fr}), où les intentions de vote {range_fr}."
        )
        en_raw = (
            f"No primary hypothesis tested this candidate within the trailing "
            f"{window_days} days; alternative-hypothesis testing alone does not confer "
            f"active D05 eligibility. The indicative average displayed is derived solely "
            f"from {n_alt} {alt_word_en} ({labels_en}), where voting intention {range_en}."
        )
    else:
        fr_raw = (
            f"Aucune hypothèse principale n’a testé cette candidature sur les "
            f"{window_days} derniers jours. La moyenne affichée repose exclusivement sur "
            f"{n_alt} {alt_word_fr} ({labels_fr}), où les intentions de vote {range_fr}."
        )
        en_raw = (
            f"No primary hypothesis tested this candidate within the trailing "
            f"{window_days} days. The displayed average is derived solely from "
            f"{n_alt} {alt_word_en} ({labels_en}), where voting intention {range_en}."
        )

    return BilingualText(
        fr=format_french_typography(fr_raw),
        en=en_raw,
    )


def aggregate_candidate_polling(
    candidate_id: str,
    polls: Sequence[Poll],
    as_of: date,
    *,
    window_days: int = POLL_WINDOW_DAYS,
    half_life_days: float = POLL_HALF_LIFE_DAYS,
    threshold_pct: float = POLL_THRESHOLD_PCT,
    require_primary_hypothesis: bool = True,
) -> CandidatePolling:
    """Compute a candidate's recency-weighted polling snapshot and wave history.

    Methodology (§1.3, D05):
    - Only certified *Commission des sondages* polls are included.
    - ``weighted_pct`` uses exponential decay (21-day half-life) across
      **primary-hypothesis** waves in ``[as_of - window_days, as_of]``.
      Alternative hypotheses never distort the primary headline average.
    - If a candidate is tested exclusively in alternative hypotheses within the
      rolling window (e.g., undeclared or substitute bloc figures),
      ``weighted_pct`` falls back to an indicative wave-averaged recency-weighted
      mean over those alternative hypotheses, with an explicit bilingual
      disclosure in ``scenario_notes`` (noting D05 non-eligibility when
      ``require_primary_hypothesis=True``).
    - ``alt_hypothesis_min_pct`` and ``alt_hypothesis_max_pct`` capture the full
      spread of alternative-hypothesis results in the rolling window, accompanied
      by bilingual ``scenario_notes``.
    - ``historical_waves`` preserves all certified waves for ``candidate_id`` up to
      ``as_of`` (never leaking future polls past ``as_of``), ordered chronologically
      ascending so ``historical_waves[-1].fieldwork_end`` is the latest fieldwork date.

    Args:
        candidate_id: Candidate slug identifier.
        polls: Sequence of ``Poll`` records.
        as_of: Snapshot reference date.
        window_days: Rolling eligibility/aggregation window length in days.
        half_life_days: Exponential decay half-life in days.
        threshold_pct: Qualification threshold used for ``qualifying_*_90d`` counts.
        require_primary_hypothesis: Whether D05 active eligibility requires a
            primary-hypothesis qualification (propagated to ``scenario_notes``
            disclosure wording for alternative-hypothesis-only figures).

    Returns:
        Validated ``CandidatePolling`` Pydantic model.
    """
    ref_date = _coerce_date_arg(as_of, "as_of")
    unique_polls = _deduplicate_polls_by_id(polls)
    certified_upto_as_of = [
        poll for poll in unique_polls if is_certified_poll(poll) and poll.fieldwork_end <= ref_date
    ]
    window_certified_polls = filter_rolling_window(
        certified_upto_as_of,
        ref_date,
        window_days=window_days,
    )

    counts = _summarize_window_waves(
        candidate_id,
        window_certified_polls,
        threshold_pct=threshold_pct,
    )

    primary_entries: list[tuple[Poll, PollResult]] = []
    alt_entries: list[tuple[Poll, PollResult]] = []
    for poll in window_certified_polls:
        result = _candidate_result(poll, candidate_id)
        if result is None:
            continue
        if poll.is_primary_hypothesis:
            primary_entries.append((poll, result))
        else:
            alt_entries.append((poll, result))

    weighted_pct = 0.0
    if primary_entries:
        weighted_sum = 0.0
        total_weight = 0.0
        for poll, result in primary_entries:
            weight = compute_exponential_weight(
                poll.fieldwork_end,
                ref_date,
                half_life_days=half_life_days,
            )
            weighted_sum += weight * result.voting_intention_pct
            total_weight += weight
        if total_weight > 0.0:
            weighted_pct = min(100.0, max(0.0, weighted_sum / total_weight))
    elif alt_entries:
        # Group alternative hypotheses by survey wave before recency weighting so a
        # single multi-scenario survey does not outweigh a single-scenario survey.
        wave_keys = _assign_wave_keys([poll for poll, _ in alt_entries])
        wave_scores: dict[_WaveKey, list[float]] = defaultdict(list)
        wave_dates: dict[_WaveKey, date] = {}
        for poll, result in alt_entries:
            key = wave_keys[poll.id]
            wave_scores[key].append(result.voting_intention_pct)
            wave_dates[key] = poll.fieldwork_end

        weighted_sum = 0.0
        total_weight = 0.0
        for key, scores in wave_scores.items():
            mean_wave_pct = sum(scores) / len(scores)
            weight = compute_exponential_weight(
                wave_dates[key],
                ref_date,
                half_life_days=half_life_days,
            )
            weighted_sum += weight * mean_wave_pct
            total_weight += weight
        if total_weight > 0.0:
            weighted_pct = min(100.0, max(0.0, weighted_sum / total_weight))

    alt_min_pct: float | None = None
    alt_max_pct: float | None = None
    scenario_notes: BilingualText | None = None
    if alt_entries:
        alt_values = [result.voting_intention_pct for _, result in alt_entries]
        alt_min_pct = min(alt_values)
        alt_max_pct = max(alt_values)
        scenario_notes = _build_scenario_notes(
            primary_count=len(primary_entries),
            alt_entries=alt_entries,
            alt_min_pct=alt_min_pct,
            alt_max_pct=alt_max_pct,
            window_days=window_days,
            require_primary_hypothesis=require_primary_hypothesis,
        )

    historical_entries: list[PollWaveEntry] = []
    for poll in certified_upto_as_of:
        result = _candidate_result(poll, candidate_id)
        if result is None:
            continue
        historical_entries.append(
            PollWaveEntry(
                poll_id=poll.id,
                pollster=poll.pollster,
                fieldwork_end=poll.fieldwork_end,
                voting_intention_pct=result.voting_intention_pct,
                is_primary_hypothesis=poll.is_primary_hypothesis,
                hypothesis_label=result.tested_hypothesis or poll.hypothesis_label,
            )
        )
    historical_entries.sort(
        key=lambda entry: (
            entry.fieldwork_end,
            not entry.is_primary_hypothesis,
            entry.poll_id,
        )
    )

    return CandidatePolling(
        weighted_pct=weighted_pct,
        as_of_date=ref_date,
        wave_count_90d=counts["wave_count_90d"],
        institute_count_90d=counts["institute_count_90d"],
        qualifying_waves_90d=counts["qualifying_waves_90d"],
        qualifying_institutes_90d=counts["qualifying_institutes_90d"],
        alt_hypothesis_min_pct=alt_min_pct,
        alt_hypothesis_max_pct=alt_max_pct,
        scenario_notes=scenario_notes,
        historical_waves=historical_entries,
    )


def aggregate_all_candidates(
    polls: Sequence[Poll],
    as_of: date,
    *,
    candidate_ids: Iterable[str] | None = None,
    previously_qualified_ids: set[str] | None = None,
    official_parrainages_ids: set[str] | None = None,
    withdrawn_ids: set[str] | None = None,
    threshold_pct: float = POLL_THRESHOLD_PCT,
    min_waves: int = POLL_MIN_WAVES,
    min_institutes: int = POLL_MIN_INSTITUTES,
    window_days: int = POLL_WINDOW_DAYS,
    half_life_days: float = POLL_HALF_LIFE_DAYS,
    require_primary_hypothesis: bool = True,
) -> dict[str, tuple[CandidateStatus, CandidatePolling]]:
    """Evaluate eligibility and aggregate polling for all candidates in a corpus.

    When ``candidate_ids`` is omitted, discovers all candidate IDs present in
    certified polls ending on or before ``as_of`` united with
    ``previously_qualified_ids``, ``official_parrainages_ids``, and ``withdrawn_ids``.

    Args:
        polls: Sequence of ``Poll`` records.
        as_of: Reference snapshot date.
        candidate_ids: Optional explicit iterable of candidate IDs to evaluate.
        previously_qualified_ids: Set of candidates who qualified previously
            (enables ``below_threshold`` transitions).
        official_parrainages_ids: Optional official 500-*parrainages* candidate ID set.
        withdrawn_ids: Optional set of withdrawn candidate IDs.
        threshold_pct: Minimum voting-intention percentage per qualifying wave.
        min_waves: Minimum distinct qualifying waves required.
        min_institutes: Minimum distinct certified institutes required.
        window_days: Rolling window length in days.
        half_life_days: Exponential decay half-life in days.
        require_primary_hypothesis: If ``True`` (default per D05), require at least
            one qualifying primary-hypothesis wave within the rolling window for
            ``active`` status and reflect that rule in alternative-only disclosure
            notes.

    Returns:
        Dictionary mapping sorted ``candidate_id`` -> ``(CandidateStatus, CandidatePolling)``.
    """
    ref_date = _coerce_date_arg(as_of, "as_of")
    unique_polls = _deduplicate_polls_by_id(polls)
    prev_set = previously_qualified_ids or set()

    if candidate_ids is not None:
        target_ids = sorted(set(candidate_ids))
    else:
        discovered: set[str] = set()
        for poll in unique_polls:
            if not is_certified_poll(poll) or poll.fieldwork_end > ref_date:
                continue
            for result in poll.results:
                discovered.add(result.candidate_id)
        discovered.update(prev_set)
        if official_parrainages_ids is not None:
            discovered.update(official_parrainages_ids)
        if withdrawn_ids is not None:
            discovered.update(withdrawn_ids)
        target_ids = sorted(discovered)

    aggregated: dict[str, tuple[CandidateStatus, CandidatePolling]] = {}
    for cid in target_ids:
        status, _ = evaluate_candidate_eligibility(
            cid,
            unique_polls,
            ref_date,
            previous_qualified=cid in prev_set,
            official_parrainages_ids=official_parrainages_ids,
            withdrawn_ids=withdrawn_ids,
            threshold_pct=threshold_pct,
            min_waves=min_waves,
            min_institutes=min_institutes,
            window_days=window_days,
            require_primary_hypothesis=require_primary_hypothesis,
        )
        polling = aggregate_candidate_polling(
            cid,
            unique_polls,
            ref_date,
            window_days=window_days,
            half_life_days=half_life_days,
            threshold_pct=threshold_pct,
            require_primary_hypothesis=require_primary_hypothesis,
        )
        aggregated[cid] = (status, polling)

    return aggregated


# ---------------------------------------------------------------------------
# Tolerant raw seed JSON loader -> strict Pydantic Poll models
# ---------------------------------------------------------------------------


def _parse_optional_date_str(value: Any) -> Any:
    """Normalize ISO date/datetime strings and empty placeholders for Pydantic parsing."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if not cleaned:
            return None
        if "T" in cleaned:
            cleaned = cleaned.split("T", 1)[0]
        return cleaned
    return value


def _parse_int_field(value: Any, field_name: str) -> int:
    """Normalize integer or space/comma-grouped numeric strings (e.g. ``'1 500'``)."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be an integer, got bool")
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        compact = re.sub(r"[\s\u00a0\u202f,_]+", "", value.strip())
        if compact.isdigit():
            return int(compact)
    raise ValueError(f"{field_name} must be a positive integer, got {value!r}")


def _parse_pct_field(value: Any, field_name: str) -> float:
    """Normalize percentage values from floats, ints, or French/English strings."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{field_name} must be numeric, got {value!r}")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.strip().replace("\u202f", "").replace("\u00a0", "")
        cleaned = cleaned.removesuffix("%").strip().replace(",", ".")
        try:
            return float(cleaned)
        except ValueError as exc:
            raise ValueError(f"Could not parse numeric {field_name} from {value!r}") from exc
    raise ValueError(f"{field_name} must be numeric, got {type(value).__name__}")


def _parse_margin_of_error(raw_poll: Mapping[str, Any]) -> float:
    """Extract conservative 95% margin of error (percentage points) from a raw poll dict.

    Supports numeric ``margin_of_error`` / ``margin_of_error_pct`` as well as
    human-readable French or English ``margin_of_error_note`` strings (e.g.,
    ``"±1,4 à ±3,1 points (IC 95 %)"`` -> ``3.1``). Rejects missing or
    unparseable values so Loi 1977 metadata enforcement is preserved.
    """
    for numeric_key in ("margin_of_error", "margin_of_error_pct"):
        if numeric_key in raw_poll and raw_poll[numeric_key] is not None:
            raw_val = raw_poll[numeric_key]
            if isinstance(raw_val, bool):
                raise ValueError(f"{numeric_key} must be numeric, got bool")
            if isinstance(raw_val, (int, float)):
                return float(raw_val)
            if isinstance(raw_val, str) and raw_val.strip():
                parsed = _extract_moe_from_text(raw_val)
                if parsed is not None:
                    return parsed
                raise ValueError(
                    f"Could not extract numeric margin_of_error from {numeric_key}={raw_val!r}"
                )

    note = raw_poll.get("margin_of_error_note")
    if isinstance(note, str) and note.strip():
        parsed = _extract_moe_from_text(note)
        if parsed is not None:
            return parsed
        raise ValueError(
            f"Could not extract numeric margin_of_error from margin_of_error_note={note!r}"
        )

    raise ValueError(
        "Missing required Loi 1977 margin_of_error (provide numeric margin_of_error "
        "or a parseable margin_of_error_note)"
    )


def _extract_moe_from_text(text: str) -> float | None:
    """Parse a margin of error bound in ``(0, 20]`` from a free-text note."""
    pm_matches = _PM_NUMBER_RE.findall(text)
    if pm_matches:
        candidates = [
            float(tok.replace(",", "."))
            for tok in pm_matches
            if 0.0 < float(tok.replace(",", ".")) <= 20.0
        ]
        if candidates:
            return max(candidates)

    cleaned = _CI_NOISE_RE.sub(" ", text)
    plain_matches = _PLAIN_NUMBER_RE.findall(cleaned)
    candidates = [
        float(tok.replace(",", "."))
        for tok in plain_matches
        if 0.0 < float(tok.replace(",", ".")) <= 20.0
    ]
    if candidates:
        return max(candidates)
    return None


def _normalize_raw_result(raw_result: Mapping[str, Any], idx: int) -> dict[str, Any]:
    """Convert a loose raw result dict into strict ``PollResult`` input fields."""
    if not isinstance(raw_result, Mapping):
        raise ValueError(f"results[{idx}] must be an object, got {type(raw_result).__name__}")

    candidate_name = raw_result.get("candidate_name") or raw_result.get("name")
    raw_cid = raw_result.get("candidate_id") or raw_result.get("id")
    if isinstance(raw_cid, str) and raw_cid.strip():
        candidate_id = _slugify(raw_cid)
    elif isinstance(candidate_name, str) and candidate_name.strip():
        candidate_id = _slugify(candidate_name)
    else:
        raise ValueError(f"results[{idx}] missing candidate_id and candidate_name")

    if not isinstance(candidate_name, str) or not candidate_name.strip():
        candidate_name = candidate_id.replace("-", " ").title()

    raw_pct = raw_result.get("voting_intention_pct")
    if raw_pct is None and "pct" in raw_result:
        raw_pct = raw_result["pct"]
    voting_intention_pct = _parse_pct_field(raw_pct, f"results[{idx}].voting_intention_pct")

    moe_pct: float | None = None
    if raw_result.get("margin_of_error_pct") is not None:
        moe_pct = _parse_pct_field(
            raw_result["margin_of_error_pct"],
            f"results[{idx}].margin_of_error_pct",
        )

    tested_hypothesis = raw_result.get("tested_hypothesis")
    if isinstance(tested_hypothesis, str) and not tested_hypothesis.strip():
        tested_hypothesis = None

    return {
        "candidate_id": candidate_id,
        "candidate_name": candidate_name.strip(),
        "voting_intention_pct": voting_intention_pct,
        "margin_of_error_pct": moe_pct,
        "tested_hypothesis": tested_hypothesis,
    }


def _normalize_raw_poll(
    raw_poll: Mapping[str, Any],
    *,
    require_certified: bool,
) -> Poll:
    """Normalize a single raw seed poll dictionary into a strict Pydantic ``Poll``."""
    if not isinstance(raw_poll, Mapping):
        raise ValueError(f"Poll record must be a JSON object, got {type(raw_poll).__name__}")

    poll_id = raw_poll.get("id") or raw_poll.get("poll_id")
    if not isinstance(poll_id, str) or not poll_id.strip():
        raise ValueError("Missing required poll 'id'")

    pollster = raw_poll.get("pollster") or raw_poll.get("institute")
    if not isinstance(pollster, str) or not pollster.strip():
        raise ValueError("Missing required Loi 1977 field 'pollster'")
    pollster_clean = pollster.strip()

    explicit_cert = raw_poll.get("commission_des_sondages_certified")
    if explicit_cert is not None and not isinstance(explicit_cert, bool):
        raise ValueError("commission_des_sondages_certified must be a boolean")

    pollster_is_certified = validate_certified_pollster(pollster_clean)
    certified_flag = pollster_is_certified if explicit_cert is None else explicit_cert
    if require_certified and (not pollster_is_certified or not certified_flag):
        raise ValueError(
            f"Uncertified pollster {pollster_clean!r} "
            f"(commission_des_sondages_certified={certified_flag})"
        )

    commissioner = raw_poll.get("commissioner") or raw_poll.get("client")
    if not isinstance(commissioner, str) or not commissioner.strip():
        raise ValueError("Missing required Loi 1977 field 'commissioner'")

    fieldwork_start = _parse_optional_date_str(raw_poll.get("fieldwork_start"))
    fieldwork_end = _parse_optional_date_str(raw_poll.get("fieldwork_end"))
    if fieldwork_start is None or fieldwork_end is None:
        raise ValueError(
            "Missing required Loi 1977 fields 'fieldwork_start' and/or 'fieldwork_end'"
        )

    raw_pub = (
        raw_poll.get("publication_date")
        if "publication_date" in raw_poll
        else raw_poll.get("published_date", raw_poll.get("published_at"))
    )
    publication_date = _parse_optional_date_str(raw_pub)

    if "sample_size" not in raw_poll or raw_poll["sample_size"] is None:
        raise ValueError("Missing required Loi 1977 field 'sample_size'")
    sample_size = _parse_int_field(raw_poll["sample_size"], "sample_size")

    sampling_method = raw_poll.get("sampling_method")
    if not isinstance(sampling_method, str) or not sampling_method.strip():
        raise ValueError("Missing required Loi 1977 field 'sampling_method'")

    margin_of_error = _parse_margin_of_error(raw_poll)

    is_primary = raw_poll.get("is_primary_hypothesis", True)
    if not isinstance(is_primary, bool):
        raise ValueError(f"is_primary_hypothesis must be a boolean, got {is_primary!r}")

    raw_hyp_label = (
        raw_poll.get("hypothesis_label")
        or raw_poll.get("hypothesis")
        or raw_poll.get("scenario_label")
    )
    if isinstance(raw_hyp_label, str) and raw_hyp_label.strip():
        hypothesis_label = raw_hyp_label.strip()
    else:
        hypothesis_label = "Hypothèse principale" if is_primary else "Hypothèse alternative"

    source_url = raw_poll.get("source_url") or raw_poll.get("url")
    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("Missing required field 'source_url'")

    archive_url = raw_poll.get("archive_url")
    if isinstance(archive_url, str) and not archive_url.strip():
        archive_url = None

    raw_results = raw_poll.get("results")
    if not isinstance(raw_results, list) or not raw_results:
        raise ValueError("Poll must contain a non-empty 'results' list")

    normalized_results = [_normalize_raw_result(item, idx) for idx, item in enumerate(raw_results)]

    payload: dict[str, Any] = {
        "id": poll_id.strip(),
        "pollster": pollster_clean,
        "commissioner": commissioner.strip(),
        "fieldwork_start": fieldwork_start,
        "fieldwork_end": fieldwork_end,
        "publication_date": publication_date,
        "sample_size": sample_size,
        "sampling_method": sampling_method.strip(),
        "margin_of_error": margin_of_error,
        "hypothesis_label": hypothesis_label,
        "is_primary_hypothesis": is_primary,
        "commission_des_sondages_certified": bool(certified_flag and pollster_is_certified),
        "source_url": source_url.strip(),
        "archive_url": archive_url.strip() if isinstance(archive_url, str) else archive_url,
        "results": normalized_results,
    }
    return Poll.model_validate(payload)


def load_polls_seed(
    path: Path | str,
    *,
    require_certified: bool = True,
) -> list[Poll]:
    """Load and normalize a raw polls seed JSON file into strict Pydantic ``Poll`` models.

    Tolerantly accepts:
    - Top-level JSON arrays ``[...]`` or envelope objects containing ``polls``,
      ``waves``, ``records``, or ``data``.
    - Common raw-seed aliases such as ``published_date`` -> ``publication_date`` and
      free-text ``margin_of_error_note`` -> numeric ``margin_of_error``.
    - Extra non-schema informational fields on polls or candidate results (such as
      ``party`` or editorial notes) without violating ``StrictModel`` ``extra="forbid"``.
    - French/English formatted numbers (e.g., ``"1 500"``, ``"24,5 %"``).

    Strictly enforces:
    - Complete Loi du 19 juillet 1977 metadata (``pollster``, ``commissioner``,
      ``fieldwork_start``, ``fieldwork_end``, ``sample_size``, ``sampling_method``,
      ``margin_of_error``, ``source_url``).
    - Certified *Commission des sondages* pollster roster (when ``require_certified=True``).
    - Unique poll IDs across the seed file.
    - All ``schemas.Poll`` invariants (date ordering, unique candidate IDs per poll,
      voting-intention sum tolerance).

    Args:
        path: Path to the raw JSON seed file.
        require_certified: If ``True`` (default), reject polls from uncertified
            institutes or with ``commission_des_sondages_certified=False``.

    Returns:
        List of validated ``Poll`` instances.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        PollSeedError: If the JSON is malformed or any poll fails normalization or
            strict Pydantic / Loi 1977 validation.
    """
    seed_path = Path(path)
    if not seed_path.exists():
        raise FileNotFoundError(f"Polls seed file not found: {seed_path}")

    try:
        raw_payload = json.loads(seed_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PollSeedError(f"Invalid JSON in polls seed file {seed_path}: {exc}") from exc

    raw_polls: Any
    if isinstance(raw_payload, list):
        raw_polls = raw_payload
    elif isinstance(raw_payload, Mapping):
        raw_polls = None
        for key in ("polls", "waves", "records", "data"):
            if key in raw_payload:
                raw_polls = raw_payload[key]
                break
        if not isinstance(raw_polls, list):
            raise PollSeedError(
                f"Polls seed object in {seed_path} must contain a list under one of "
                "'polls', 'waves', 'records', or 'data'"
            )
    else:
        raise PollSeedError(
            f"Polls seed root in {seed_path} must be a JSON list or envelope object, "
            f"got {type(raw_payload).__name__}"
        )

    validated_polls: list[Poll] = []
    seen_ids: set[str] = set()
    errors: list[str] = []

    for idx, raw_item in enumerate(raw_polls):
        label_id = (
            raw_item.get("id") or raw_item.get("poll_id") if isinstance(raw_item, Mapping) else None
        )
        prefix = f"Poll #{idx}" + (f" ({label_id!r})" if label_id else "")
        try:
            poll = _normalize_raw_poll(raw_item, require_certified=require_certified)
        except ValidationError as exc:
            detail = "; ".join(
                f"{'.'.join(str(part) for part in err['loc']) or 'poll'}: {err['msg']}"
                for err in exc.errors()
            )
            errors.append(f"{prefix}: {detail}")
            continue
        except ValueError as exc:
            errors.append(f"{prefix}: {exc}")
            continue

        if poll.id in seen_ids:
            errors.append(f"{prefix}: duplicate poll id {poll.id!r}")
            continue
        seen_ids.add(poll.id)
        validated_polls.append(poll)

    if errors:
        summary = "\n".join(f"  - {err}" for err in errors)
        raise PollSeedError(
            f"Failed to load polls seed {seed_path} ({len(errors)} error(s)):\n{summary}",
            errors=errors,
        )

    return validated_polls


__all__ = [
    "PollSeedError",
    "PollValidationError",
    "aggregate_all_candidates",
    "aggregate_candidate_polling",
    "canonicalize_pollster",
    "check_loi_1977_metadata",
    "compute_exponential_weight",
    "compute_theoretical_margin_of_error",
    "evaluate_candidate_eligibility",
    "filter_rolling_window",
    "get_latest_fieldwork_date",
    "is_certified_poll",
    "load_polls_seed",
    "validate_certified_pollster",
    "validate_loi_1977_metadata",
]
