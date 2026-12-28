"""Veracity summary file for the web (`data/processed/veracity_summary.json`).

The file follows the interface `interface-veracity-summary.md` (schema version 0.3.3).
It holds, for each candidate:
- P1-5 (interval for each score): the weighted score and its seeded 95 % bootstrap interval.
- The few-claims flag (below 8 scored claims, the web threshold).
- P2-12 (band-edge rule): the near-band-edge flag and the tiers that the interval touches.
- P2-10 (balanced view): the score in which each domain x claim-type cell has equal weight.
- The scores by domain and by claim type.

It also holds the separability of the pairs of candidates and P2-12 (weight sensitivity).
With `--as-of`, P3-16 (timeline filter) applies, and the file counts the claims that cite
later evidence.

The output is byte-stable: the same inputs give the same bytes (fixed key order, sorted
maps, 2-decimal rounding, LF and a trailing newline).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

import typer
from pydantic import BaseModel, ConfigDict, Field

from french_elections.config import CONSENSUS_WEIGHTS, DATA_DIR
from french_elections.schemas import (
    Claim,
    ClaimType,
    ConsensusStrength,
    SupportTier,
    support_tier_from_score,
)
from french_elections.veracity import (
    BALANCED_RULE,
    BAND_EDGES,
    BOOTSTRAP_RESAMPLES,
    BOOTSTRAP_SEED,
    CI_LEVEL,
    FEW_CLAIMS_THRESHOLD,
    NEAR_BAND_EDGE_MARGIN,
    WEIGHT_SCHEMES,
    balanced_score,
    bootstrap_draws,
    ci_tiers,
    compute_weighted_score,
    count_claims_with_later_evidence,
    filter_claims,
    near_band_edge,
    percentile_interval,
    separability,
    weight_sensitivity,
)

SUMMARY_SCHEMA_VERSION = "0.3.3"

RESAMPLE_UNIT = "scored claims of one candidate, with replacement"

SEPARABILITY_RULE = (
    "A pair of candidates is separable when the 95 % bootstrap interval of the difference "
    "of their scores, paired by resample index with the same seed, excludes 0."
)

SCHEME_LABELS: dict[str, dict[str, str]] = {
    "base": {"fr": "Base (1 / 0,60 / 0,25)", "en": "Base (1 / 0.60 / 0.25)"},
    "equal": {"fr": "Égale (1 / 1 / 1)", "en": "Equal (1 / 1 / 1)"},
    "strict": {"fr": "Stricte (1 / 0,50 / 0)", "en": "Strict (1 / 0.50 / 0)"},
    "steep": {"fr": "Raide (1 / 0,50 / 0,10)", "en": "Steep (1 / 0.50 / 0.10)"},
    "mild": {"fr": "Douce (1 / 0,75 / 0,50)", "en": "Mild (1 / 0.75 / 0.50)"},
    "high_only": {"fr": "Consensus fort seul (1 / 0 / 0)", "en": "High only (1 / 0 / 0)"},
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SliceScore(_Model):
    """Weighted score of one domain or one claim type of a candidate."""

    score: float = Field(ge=0.0, le=100.0)
    n: int = Field(ge=1)
    weight_sum: float = Field(gt=0.0)


class CandidateIntervalSummary(_Model):
    """Veracity summary of one candidate (interface `candidates[]`)."""

    candidate_id: str
    weighted_score: float | None = Field(ge=0.0, le=100.0)
    ci_low: float | None = Field(ge=0.0, le=100.0)
    ci_high: float | None = Field(ge=0.0, le=100.0)
    scored_claim_count: int = Field(ge=0)
    weight_sum: float = Field(ge=0.0)
    insufficient_data_count: int = Field(ge=0)
    normative_claim_count: int = Field(ge=0)
    support_tier: SupportTier | None
    near_band_edge: bool
    ci_tiers: list[SupportTier]
    few_claims: bool
    balanced_score: float | None = Field(ge=0.0, le=100.0)
    balanced_cell_count: int = Field(ge=0)
    by_domain: dict[str, SliceScore]
    by_claim_type: dict[str, SliceScore]


class SummaryMethod(_Model):
    """Parameters and rules of the summary (interface `method`)."""

    ci_level: float
    bootstrap_resamples: int
    seed: int
    resample_unit: str
    weights: dict[str, float]
    few_claims_threshold: int
    band_edges: list[int]
    near_band_edge_margin: float
    balanced_rule: str


class Separability(_Model):
    """Count of the separable pairs of candidates (interface `separability`)."""

    pairs_total: int = Field(ge=0)
    pairs_separable: int = Field(ge=0)
    rule: str


class SensitivityScheme(_Model):
    """Scores and ranks under one weight scheme (interface `sensitivity.schemes[]`)."""

    id: str
    label: dict[str, str]
    weights: dict[str, float]
    scores: dict[str, float | None]
    ranks: dict[str, int | None]
    spearman_vs_base: float | None


class Sensitivity(_Model):
    """P2-12 (weight sensitivity) table."""

    schemes: list[SensitivityScheme]


class VeracitySummaryFile(_Model):
    """The file `data/processed/veracity_summary.json` (schema version 0.3.3)."""

    schema_version: str
    generated_at: str
    claims_sha256: str
    as_of: date | None = None
    claims_with_later_evidence: int | None = Field(default=None, ge=0)
    method: SummaryMethod
    candidates: list[CandidateIntervalSummary]
    separability: Separability
    sensitivity: Sensitivity


def _r2(value: float | None) -> float | None:
    """Round to 2 decimals. Change -0.0 to 0.0, so the bytes are stable."""
    if value is None:
        return None
    return round(value, 2) + 0.0


def _r4(value: float | None) -> float | None:
    """Round to 4 decimals (Spearman's rho). Change -0.0 to 0.0."""
    if value is None:
        return None
    return round(value, 4) + 0.0


def _weights_json(weights: dict[str, float]) -> dict[str, float]:
    return {k.value: float(weights[k.value]) for k in ConsensusStrength}


def _slices(claims: Sequence[Claim], key: str) -> dict[str, SliceScore]:
    groups: dict[str, list[Claim]] = {}
    for claim in claims:
        groups.setdefault(getattr(claim, key).value, []).append(claim)
    out: dict[str, SliceScore] = {}
    for name in sorted(groups):
        score, n, weight_sum = compute_weighted_score(groups[name])
        if score is not None:
            out[name] = SliceScore(score=_r2(score), n=n, weight_sum=_r2(weight_sum))
    return out


def _candidate(
    candidate_id: str, claims: Sequence[Claim], draws: Sequence[float]
) -> CandidateIntervalSummary:
    score, n, weight_sum = compute_weighted_score(claims)
    interval = percentile_interval(draws, CI_LEVEL)
    low, high = interval if interval is not None else (None, None)
    balanced, cells = balanced_score(claims)
    insufficient = sum(
        1
        for c in claims
        if c.claim_type != ClaimType.NORMATIVE_VALUE
        and c.evaluation is not None
        and c.evaluation.consensus_strength == ConsensusStrength.INSUFFICIENT_DATA
    )
    return CandidateIntervalSummary(
        candidate_id=candidate_id,
        weighted_score=_r2(score),
        ci_low=_r2(low),
        ci_high=_r2(high),
        scored_claim_count=n,
        weight_sum=_r2(weight_sum) or 0.0,
        insufficient_data_count=insufficient,
        normative_claim_count=sum(1 for c in claims if c.claim_type == ClaimType.NORMATIVE_VALUE),
        support_tier=support_tier_from_score(score) if score is not None else None,
        near_band_edge=near_band_edge(score),
        ci_tiers=ci_tiers(low, high),
        few_claims=n < FEW_CLAIMS_THRESHOLD,
        balanced_score=_r2(balanced),
        balanced_cell_count=cells,
        by_domain=_slices(claims, "domain"),
        by_claim_type=_slices(claims, "claim_type"),
    )


def build_summary(
    claims: Sequence[Claim],
    *,
    claims_sha256: str,
    generated_at: str,
    as_of: date | None = None,
    resamples: int = BOOTSTRAP_RESAMPLES,
    seed: int = BOOTSTRAP_SEED,
) -> VeracitySummaryFile:
    """Build the veracity summary of a corpus.

    The candidates are all candidates of `claims`, in alphabetical order. A candidate with
    no scored claim (for example before `as_of`) has null scores. The claims must be in
    corpus order: the bootstrap replay of the review depends on it.
    """
    candidate_ids = sorted({c.candidate_id for c in claims})
    scoped = filter_claims(claims, as_of=as_of)
    by_candidate: dict[str, list[Claim]] = {cid: [] for cid in candidate_ids}
    for claim in scoped:
        by_candidate[claim.candidate_id].append(claim)

    draws = bootstrap_draws(by_candidate, resamples=resamples, seed=seed)
    pairs_total, pairs_separable = separability(draws, CI_LEVEL)
    table = weight_sensitivity(by_candidate)

    schemes = []
    for sid, row in table.items():
        scores: dict[str, float | None] = row["scores"]  # type: ignore[assignment]
        schemes.append(
            SensitivityScheme(
                id=sid,
                label=SCHEME_LABELS[sid],
                weights=_weights_json(WEIGHT_SCHEMES[sid]),
                scores={cid: _r2(scores[cid]) for cid in candidate_ids},
                ranks=row["ranks"],  # type: ignore[arg-type]
                spearman_vs_base=_r4(row["spearman_vs_base"]),  # type: ignore[arg-type]
            )
        )

    return VeracitySummaryFile(
        schema_version=SUMMARY_SCHEMA_VERSION,
        generated_at=generated_at,
        claims_sha256=claims_sha256,
        as_of=as_of,
        claims_with_later_evidence=(
            count_claims_with_later_evidence(claims, as_of) if as_of is not None else None
        ),
        method=SummaryMethod(
            ci_level=CI_LEVEL,
            bootstrap_resamples=resamples,
            seed=seed,
            resample_unit=RESAMPLE_UNIT,
            weights=_weights_json(CONSENSUS_WEIGHTS),
            few_claims_threshold=FEW_CLAIMS_THRESHOLD,
            band_edges=[int(e) for e in BAND_EDGES],
            near_band_edge_margin=NEAR_BAND_EDGE_MARGIN,
            balanced_rule=BALANCED_RULE,
        ),
        candidates=[_candidate(cid, by_candidate[cid], draws[cid]) for cid in candidate_ids],
        separability=Separability(
            pairs_total=pairs_total, pairs_separable=pairs_separable, rule=SEPARABILITY_RULE
        ),
        sensitivity=Sensitivity(schemes=schemes),
    )


def summary_bytes(summary: VeracitySummaryFile) -> bytes:
    """Serialize the summary to stable bytes (UTF-8, LF, 2-space indent, trailing newline).

    The keys keep the model order. The top-level fields `as_of` and
    `claims_with_later_evidence` appear only when `as_of` is set.
    """
    data: dict[str, Any] = summary.model_dump(mode="json")
    if summary.as_of is None:
        data.pop("as_of")
        data.pop("claims_with_later_evidence")
    text = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False)
    return (text + "\n").encode("utf-8")


def load_claims(raw: bytes) -> tuple[list[Claim], dict[str, Any]]:
    """Return the validated claims (corpus order) and the payload of a claims file."""
    payload = json.loads(raw.decode("utf-8"))
    rows = payload if isinstance(payload, list) else payload.get("records", payload.get("claims"))
    if not isinstance(rows, list):
        raise ValueError("no claim list under 'records' or 'claims'")
    meta = payload if isinstance(payload, dict) else {}
    return [Claim.model_validate(r) for r in rows], meta


def default_generated_at(meta: dict[str, Any]) -> str:
    """Return the `exported_at` time of the claims file, so a replay gives the same bytes."""
    stamp = meta.get("exported_at")
    if not isinstance(stamp, str):
        raise ValueError("the claims file has no 'exported_at'; give --generated-at")
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(UTC)
    return parsed.isoformat().replace("+00:00", "Z")


app = typer.Typer(no_args_is_help=True, help="Veracity summary file for the web.")


@app.callback()
def _group() -> None:
    """Veracity summary commands. The callback keeps `summary` as a subcommand."""


@app.command("summary")
def cmd_summary(
    claims: Annotated[Path, typer.Option(help="Processed claims.")] = DATA_DIR
    / "processed"
    / "claims.json",
    out: Annotated[Path, typer.Option(help="Summary file to write.")] = DATA_DIR
    / "processed"
    / "veracity_summary.json",
    as_of: Annotated[
        str | None, typer.Option("--as-of", help="Timeline cutoff date (YYYY-MM-DD).")
    ] = None,
    generated_at: Annotated[
        str | None,
        typer.Option(help="ISO time for 'generated_at'. Default: 'exported_at' of the claims."),
    ] = None,
) -> None:
    """Write the veracity summary file (interval, balanced view, sensitivity)."""
    raw = claims.read_bytes()
    claim_models, meta = load_claims(raw)
    cutoff = date.fromisoformat(as_of) if as_of else None
    stamp = generated_at if generated_at else default_generated_at(meta)
    summary = build_summary(
        claim_models,
        claims_sha256=hashlib.sha256(raw).hexdigest(),
        generated_at=stamp,
        as_of=cutoff,
    )
    out.write_bytes(summary_bytes(summary))
    typer.echo(
        f"{len(summary.candidates)} candidates written to {out} "
        f"({summary.separability.pairs_separable}/{summary.separability.pairs_total} "
        "separable pairs)"
    )


__all__ = [
    "SEPARABILITY_RULE",
    "SUMMARY_SCHEMA_VERSION",
    "CandidateIntervalSummary",
    "VeracitySummaryFile",
    "app",
    "build_summary",
    "default_generated_at",
    "load_claims",
    "summary_bytes",
]
