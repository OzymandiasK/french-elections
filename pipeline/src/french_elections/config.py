"""Configuration constants and canonical paths for the french-elections pipeline.

All numeric thresholds mirror `docs/methodology.md` and `docs/decisions.md` (D01-D39).
Importing this module has zero filesystem side effects (directories are never created
implicitly).
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

# ---------------------------------------------------------------------------
# Project identity & versioning
# ---------------------------------------------------------------------------
PROJECT_NAME: Final[str] = "France 2027 — Bas les masques"
PROJECT_SLUG: Final[str] = "french-elections"
# Corpus schema version of the current release (P3-14: keep in step with docs/changelog.md).
SCHEMA_VERSION: Final[str] = "0.3.3"
SUPPORTED_LOCALES: Final[tuple[str, ...]] = ("fr", "en")

# ---------------------------------------------------------------------------
# Repository & data paths (resolved relative to this package)
# ---------------------------------------------------------------------------
PIPELINE_DIR: Final[Path] = Path(__file__).resolve().parents[2]
REPO_ROOT: Final[Path] = PIPELINE_DIR.parent
DOCS_DIR: Final[Path] = REPO_ROOT / "docs"
DATA_DIR: Final[Path] = REPO_ROOT / "data"
DATA_CACHE_DIR: Final[Path] = DATA_DIR / "cache"
DATA_RAW_DIR: Final[Path] = DATA_DIR / "raw"
DATA_BLIND_DIR: Final[Path] = DATA_DIR / "blind"
DATA_PUBLISHED_DIR: Final[Path] = DATA_DIR / "published"
DATA_EXPORTS_DIR: Final[Path] = DATA_DIR / "exports"
PORTRAITS_DIR: Final[Path] = DATA_DIR / "portraits"
AUDITS_DIR: Final[Path] = DATA_DIR / "audits"

# ---------------------------------------------------------------------------
# Polling eligibility & aggregation constants (Methodology §1, D04-D05)
# ---------------------------------------------------------------------------
POLL_THRESHOLD_PCT: Final[float] = 2.0
POLL_MIN_WAVES: Final[int] = 3
POLL_MIN_INSTITUTES: Final[int] = 2
POLL_WINDOW_DAYS: Final[int] = 90
POLL_HALF_LIFE_DAYS: Final[float] = 21.0

# Certified Commission des sondages pollsters referenced in Methodology §1.1
CERTIFIED_POLLSTERS: Final[tuple[str, ...]] = (
    "IFOP",
    "Ipsos",
    "Elabe",
    "OpinionWay",
    "Harris Interactive",
    "Toluna",
    "Odoxa",
    "Cluster17",
    "BVA Xsight",
    "CSA",
    "Verian",
)

# ---------------------------------------------------------------------------
# Veracity rubric & cross-model verification constants (Methodology §2 & §4)
# ---------------------------------------------------------------------------
CONSENSUS_WEIGHTS: Final[dict[str, float]] = {
    "high": 1.00,
    "moderate": 0.60,
    "contested": 0.25,
    "insufficient_data": 0.00,
}

# Cross-model score delta threshold triggering escalated reconciliation (|ΔS| > 15)
DISAGREEMENT_THRESHOLD: Final[float] = 15.0

# 8 core policy domains for symmetric baseline auditing (D11)
CORE_DOMAINS: Final[tuple[str, ...]] = (
    "economy_tax",
    "budget_debt",
    "energy_climate",
    "immigration",
    "security_justice",
    "education",
    "health",
    "europe_foreign",
)

# Calibration benchmark target size (Methodology §4, D17)
CALIBRATION_BENCHMARK_MIN_SIZE: Final[int] = 25
CALIBRATION_BENCHMARK_MAX_SIZE: Final[int] = 30

# ---------------------------------------------------------------------------
# Quiz psychometrics & privacy thresholds (Methodology §5, Architecture §2.3)
# ---------------------------------------------------------------------------
CORE_QUIZ_COUNT: Final[int] = 15
DEEPEN_QUIZ_COUNT: Final[int] = 25
MIN_DEEPEN_STANCE_VARIANCE: Final[float] = 0.15
MIN_ANON_RESPONDENTS: Final[int] = 25
DENSITY_GRID_BINS: Final[int] = 20
VALID_LIKERT_VALUES: Final[tuple[float, ...]] = (-1.0, -0.5, 0.0, 0.5, 1.0)
VALID_PRIORITY_WEIGHTS: Final[tuple[int, ...]] = (1, 2)
AXIS_MIN: Final[float] = -1.0
AXIS_MAX: Final[float] = 1.0

# Quiz candidate match score (D48, Methodology §5.3). Keep equal to `web/src/lib/math.ts`.
MATCH_POINTS_IDENTICAL: Final[float] = 1.0
MATCH_POINTS_SAME_SIDE: Final[float] = 0.75
MATCH_POINTS_ONE_NEUTRAL: Final[float] = 0.25
MATCH_POINTS_OPPOSED: Final[float] = 0.0
MIN_MATCH_COVERAGE: Final[float] = 0.5

# Legacy YouTube roster of the v0.2 pipeline (D37, the curated balanced channel list).
# `ingestion/youtube.py` and `data/raw/youtube_channel_roster.json` use these 9 channels.
# The retrieval-v1 run (v0.3.x claims and stances) does not use this list. It uses the
# 21 channels in 5 groups of `docs/protocol/retrieval-v1-frame.json` (protocol section 1.1).
YOUTUBE_CURATED_CHANNELS: Final[tuple[str, ...]] = (
    "France 2",
    "TF1",
    "France Inter",
    "BFMTV",
    "LCI",
    "Public Sénat",
    "LCP",
    "HugoDécrypte",
    "Thinkerview",
)

__all__ = [
    "AUDITS_DIR",
    "AXIS_MAX",
    "AXIS_MIN",
    "CALIBRATION_BENCHMARK_MAX_SIZE",
    "CALIBRATION_BENCHMARK_MIN_SIZE",
    "CERTIFIED_POLLSTERS",
    "CONSENSUS_WEIGHTS",
    "CORE_DOMAINS",
    "CORE_QUIZ_COUNT",
    "DATA_BLIND_DIR",
    "DATA_CACHE_DIR",
    "DATA_DIR",
    "DATA_EXPORTS_DIR",
    "DATA_PUBLISHED_DIR",
    "DATA_RAW_DIR",
    "DEEPEN_QUIZ_COUNT",
    "DENSITY_GRID_BINS",
    "DISAGREEMENT_THRESHOLD",
    "DOCS_DIR",
    "MATCH_POINTS_IDENTICAL",
    "MATCH_POINTS_ONE_NEUTRAL",
    "MATCH_POINTS_OPPOSED",
    "MATCH_POINTS_SAME_SIDE",
    "MIN_ANON_RESPONDENTS",
    "MIN_DEEPEN_STANCE_VARIANCE",
    "MIN_MATCH_COVERAGE",
    "PIPELINE_DIR",
    "POLL_HALF_LIFE_DAYS",
    "POLL_MIN_INSTITUTES",
    "POLL_MIN_WAVES",
    "POLL_THRESHOLD_PCT",
    "POLL_WINDOW_DAYS",
    "PORTRAITS_DIR",
    "PROJECT_NAME",
    "PROJECT_SLUG",
    "REPO_ROOT",
    "SCHEMA_VERSION",
    "SUPPORTED_LOCALES",
    "VALID_LIKERT_VALUES",
    "VALID_PRIORITY_WEIGHTS",
    "YOUTUBE_CURATED_CHANNELS",
]
