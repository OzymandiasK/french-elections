"""Candidate records for a versioned open-data bundle (retrieval protocol v1, deviation 35).

The v0.2.0 bundle holds 12 ``Candidate`` records. A one-off step made them, and the
repository has no code for it. This module makes the records again from committed inputs:

- Each record of the previous bundle is the base: identity, biography, party, portrait,
  status and polling do not change.
- ``coordinates`` come from ``compass_math.compute_candidate_coordinates`` with the stances
  of ``candidate_stances_seed.json`` and the CHES reference of that seed.
- ``veracity_summary`` comes from ``veracity.summarize_candidate_veracity`` with the
  claims of ``data/processed/claims.json``.
- For schema versions 0.3.3 and later, ``veracity_summary`` also holds ``ci_low`` and
  ``ci_high``: P1-5 (the seeded 95 % bootstrap interval of each score). Older versions do
  not change, so the v0.3.2 replay stays exact.

A replay with the v0.2.0 inputs gives the v0.2.0 records again (test and run record).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from french_elections import compass_math
from french_elections.audits import DEFAULT_MIN_SYMMETRY_INDEX
from french_elections.config import DATA_DIR
from french_elections.schemas import AuditReport, Candidate, CandidateVeracitySummary, Claim
from french_elections.stance_release import quiz_items
from french_elections.typography import check_french_typography, format_french_typography
from french_elections.veracity import (
    bootstrap_draws,
    percentile_interval,
    summarize_candidate_veracity,
)

# The first bundle schema version whose candidate records carry the bootstrap interval.
INTERVAL_SCHEMA_VERSION = "0.3.3"

app = typer.Typer(no_args_is_help=True, help="Candidate records for an open-data bundle.")


def _records(payload: Any, keys: Sequence[str]) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return payload
    for key in keys:
        if isinstance(payload.get(key), list):
            return payload[key]
    raise ValueError(f"no record list under {list(keys)}")


def ches_reference(seed: Mapping[str, Any], candidate_id: str) -> tuple[float, float] | None:
    """Return the normalised CHES point of a candidate, or None when CHES has none."""
    ref = seed["ches_reference_coords"].get(candidate_id) or {}
    if not ref.get("ches_available"):
        return None
    return (float(ref["normalized_x"]), float(ref["normalized_y"]))


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def carries_interval(schema_version: str) -> bool:
    """Return True when the candidate records of this schema version carry the interval."""
    return _version(schema_version) >= _version(INTERVAL_SCHEMA_VERSION)


def candidate_intervals(claims: Sequence[Claim]) -> dict[str, tuple[float | None, float | None]]:
    """Return the 95 % bootstrap interval `(ci_low, ci_high)` of each candidate, 2 decimals.

    P1-5 (interval for each score). The numbers are the numbers of the veracity summary
    file (same seed, same resamples, same claim order).
    """
    by_candidate: dict[str, list[Claim]] = {}
    for claim in claims:
        by_candidate.setdefault(claim.candidate_id, []).append(claim)
    out: dict[str, tuple[float | None, float | None]] = {}
    for cid, draws in bootstrap_draws(by_candidate).items():
        interval = percentile_interval(draws)
        out[cid] = (
            (round(interval[0], 2) + 0.0, round(interval[1], 2) + 0.0)
            if interval is not None
            else (None, None)
        )
    return out


def rebuild_candidates(
    base: Sequence[Mapping[str, Any]],
    quiz_seed: Mapping[str, Any],
    stance_seed: Mapping[str, Any],
    claims: Sequence[Claim],
    updated_at: datetime,
    schema_version: str = "0.3.2",
) -> list[dict[str, Any]]:
    """Return the candidate records with new coordinates and veracity summaries.

    Only ``coordinates``, ``veracity_summary`` and ``updated_at`` change. Every record is
    validated with the ``Candidate`` model. For ``schema_version`` 0.3.3 and later, the
    veracity summary also holds ``ci_low`` and ``ci_high``.

    Raises:
        ValueError: If the schema version needs the interval and the
            ``CandidateVeracitySummary`` model has no ``ci_low`` and ``ci_high`` fields.
    """
    intervals: dict[str, tuple[float | None, float | None]] = {}
    if carries_interval(schema_version):
        missing = {"ci_low", "ci_high"} - set(CandidateVeracitySummary.model_fields)
        if missing:
            raise ValueError(
                f"schema {schema_version} needs CandidateVeracitySummary fields {sorted(missing)}"
            )
        intervals = candidate_intervals(claims)
    items = quiz_items(quiz_seed, stance_seed["stances_by_quiz_item"])
    out = []
    for record in base:
        cid = record["id"]
        coords = compass_math.compute_candidate_coordinates(
            cid, items, ches_reference(stance_seed, cid)
        )
        summary = summarize_candidate_veracity(cid, claims).model_dump(mode="json")
        if intervals:
            summary["ci_low"], summary["ci_high"] = intervals.get(cid, (None, None))
        new = {
            **record,
            "coordinates": coords.model_dump(mode="json"),
            "veracity_summary": summary,
            "updated_at": updated_at.isoformat().replace("+00:00", "Z"),
        }
        dumped = Candidate.model_validate(new).model_dump(mode="json")
        if not intervals:
            # Before schema 0.3.3 the record has no interval keys: keep the old bytes.
            for key in ("ci_low", "ci_high"):
                dumped["veracity_summary"].pop(key, None)
        out.append(dumped)
    return out


@app.command("candidates")
def cmd_candidates(
    base: Annotated[Path, typer.Option(help="candidates.json of the previous bundle.")],
    out: Annotated[Path, typer.Option(help="Candidate records to write (JSON list).")],
    updated_at: Annotated[str, typer.Option(help="ISO time stamped on each record.")],
    quiz: Annotated[Path, typer.Option(help="Quiz items seed.")] = DATA_DIR
    / "seeds"
    / "quiz_items_seed.json",
    stances: Annotated[Path, typer.Option(help="Candidate stances seed.")] = DATA_DIR
    / "seeds"
    / "candidate_stances_seed.json",
    claims: Annotated[Path, typer.Option(help="Processed claims.")] = DATA_DIR
    / "processed"
    / "claims.json",
    schema_version: Annotated[
        str, typer.Option(help="Bundle schema version. 0.3.3 and later add the interval.")
    ] = "0.3.2",
) -> None:
    """Write the candidate records for a bundle from the previous bundle and the seeds."""
    load = lambda p: json.loads(p.read_text(encoding="utf-8"))  # noqa: E731
    claim_models = [Claim.model_validate(c) for c in _records(load(claims), ("records", "claims"))]
    stamp = datetime.fromisoformat(updated_at.replace("Z", "+00:00")).astimezone(UTC)
    records = rebuild_candidates(
        _records(load(base), ("records", "candidates")),
        load(quiz),
        load(stances),
        claim_models,
        stamp,
        schema_version,
    )
    out.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"{len(records)} candidate records written to {out}")


def signed_bias(claims: Sequence[Mapping[str, Any]]) -> float:
    """Return the mean (Gemini score − Claude score) over claims with two numeric scores."""
    deltas = []
    for claim in claims:
        scores = (claim.get("evaluation") or {}).get("cross_model_scores") or {}
        g, c = scores.get("gemini_score"), scores.get("claude_score")
        if g is not None and c is not None:
            deltas.append(float(g) - float(c))
    if not deltas:
        raise ValueError("no claim has two numeric scores")
    return sum(deltas) / len(deltas)


def _fr(value: float, digits: int = 2) -> str:
    return f"{value:.{digits}f}".replace(".", ",")


def _pts_fr(value: float, digits: int = 2) -> str:
    """Return a French point value with its unit: "pt" below 2 in absolute value, else "pts"."""
    return f"{_fr(value, digits)} {'pt' if abs(value) < 2 else 'pts'}"


# Calibration v2 and counterfactual framing v2 numbers that the `AuditReport` model does not
# hold (subset results). They come from the v0.2.0 runs; their inputs did not change.
# The report gives the other calibration and framing numbers (n, MAE, max drift).
CALIBRATION_V2_DETAIL: dict[str, float] = {
    "numeric_subset_n": 25,
    "numeric_subset_mae": 1.40,
    "numeric_subset_max_drift": 8.50,
    "framing_directional_bias": -7.32,
    "framing_symmetric_n": 26,
    "framing_symmetric_mean_delta": 2.69,
    "framing_symmetric_max_delta": 9.50,
    "framing_symmetric_bias": -0.19,
    "framing_symmetric_alpha": 0.994,
}


def partial_programs(gaps: Sequence[str]) -> list[tuple[str, str]]:
    """Return `(candidate_id, "k/n")` for each `partial_program:` gap of the coverage audit."""
    out = []
    for gap in gaps:
        parts = gap.split(":")
        if len(parts) >= 3 and parts[0] == "partial_program":
            out.append((parts[1], parts[2].removesuffix("_domains")))
    return out


def audit_notes(
    report: Mapping[str, Any],
    bias: float,
    detail: Mapping[str, float] = CALIBRATION_V2_DETAIL,
) -> dict[str, str]:
    """Return the bilingual notes of an audit report, in the form of the audit-v0.2.0 notes.

    The numbers come from ``report``: IRR, coverage (index, blocking gaps, partial
    programs), calibration (n, MAE, max drift) and framing (n). The subset numbers of
    calibration and framing are not in the report model; they come from ``detail``.
    """
    irr, cov = report["inter_rater_reliability"], report["coverage_symmetry"]
    cal, frm = report["calibration_benchmark"], report["counterfactual_framing"]
    pairs, alpha = irr["paired_claim_count"], irr["krippendorff_alpha"]
    delta, esc = irr["mean_abs_delta"], 100 * irr["escalation_rate"]
    unpaired = report["total_claims"] - pairs
    full = sum(
        1
        for counts in cov["candidate_domain_counts"].values()
        if sum(v > 0 for v in counts.values()) == len(counts)
    )
    total = len(cov["candidate_domain_counts"])
    n_domains = max((len(c) for c in cov["candidate_domain_counts"].values()), default=0)
    index = cov["symmetry_index"]
    partial = partial_programs(cov["gaps"])
    blocking = sum(1 for gap in cov["gaps"] if not gap.startswith("partial_program:"))
    cov_ok = blocking == 0 and index >= DEFAULT_MIN_SYMMETRY_INDEX
    cal_n, mae, drift = cal["benchmark_size"], cal["mean_absolute_error"], cal["max_drift_points"]
    frm_n = frm["sample_size"]
    d = detail

    partial_en = ""
    partial_fr = ""
    if partial:
        noun_en = "candidate" if len(partial) == 1 else "candidates"
        noun_fr = "programme partiel documenté" if len(partial) == 1 else "programmes partiels"
        partial_en = (
            f" and {len(partial)} partial-program {noun_en} ("
            + "; ".join(f"{cid}, {share} documented domains" for cid, share in partial)
            + ")"
        )
        partial_fr = (
            f" et {len(partial)} {noun_fr} ("
            + " ; ".join(f"{cid}, {share} domaines" for cid, share in partial)
            + ")"
        )

    en = (
        "Quiz psychometric audit (passed): 40 items (core_15=15, polarity +1=8/-1=7, "
        "identity_leaks=0); Combined Batch 001 + Batch 002 + Batch 004 IRR "
        f"({pairs} doubly-numeric pairs): Krippendorff's alpha={alpha:.3f}, mean |Delta S|="
        f"{delta:.2f} pts, signed bias (Gemini - Claude)={bias:+.2f} pts, escalation rate="
        f"{esc:.1f}% (plus {unpaired} claims without a numeric pair, documented in claim "
        f"syntheses); Coverage symmetry ({'passed' if cov_ok else 'failed'}, "
        f"index={index:.3f}, {blocking} blocking gaps): {full}/{total} active contenders "
        f"cover {n_domains}/{n_domains} domains{partial_en}; Combined Gemini x Claude "
        f"Calibration v2 (strict Contract A, n={cal_n}; inputs of v0.2.0, unchanged): "
        f"MAE={mae:.2f} pts, max_drift={drift:.2f} pts (numeric-{d['numeric_subset_n']:.0f} "
        f"subset: MAE={d['numeric_subset_mae']:.2f} pts, max_drift="
        f"{d['numeric_subset_max_drift']:.2f} pts); Combined Counterfactual Framing v2 "
        f"(n={frm_n}, mean directional bias={d['framing_directional_bias']:.2f} pts; inputs "
        f"of v0.2.0, unchanged): {d['framing_symmetric_n']:.0f} non-asymmetric pairs achieve "
        f"mean |Delta|={d['framing_symmetric_mean_delta']:.2f} pts, max="
        f"{d['framing_symmetric_max_delta']:.2f} pts, bias={d['framing_symmetric_bias']:.2f} "
        f"pts, alpha={d['framing_symmetric_alpha']:.3f} (PASS)."
    )
    sign = "+" if bias >= 0 else "−"
    blocking_fr = "lacune bloquante" if blocking <= 1 else "lacunes bloquantes"
    fr = (
        "Audit psychométrique du quiz (validé) : 40 items (cœur = 15, polarité +1 = 8 / "
        "-1 = 7, fuites d’identité = 0) ; IRR combinée lots 001 + 002 + 004 "
        f"({pairs} paires numériques) : α de Krippendorff = {_fr(alpha, 3)}, |ΔS| moyen = "
        f"{_fr(delta)} pts, biais signé (Gemini − Claude) = {sign}{_fr(abs(bias))} pts, "
        f"taux d’escalade = {_fr(esc, 1)} % (+ {unpaired} affirmations sans paire "
        f"numérique, documentées en synthèse) ; Symétrie de couverture "
        f"({'validée' if cov_ok else 'non validée'}, indice = {_fr(index, 3)}, {blocking} "
        f"{blocking_fr}) : {full} candidats sur {total} couvrent {n_domains}/{n_domains} "
        f"domaines{partial_fr} ; Étalonnage v2 combiné Gemini × Claude (Contrat A strict, "
        f"{cal_n} items ; données de la v0.2.0, inchangées) : MAE = {_pts_fr(mae)}, max = "
        f"{_pts_fr(drift)} (sur les {d['numeric_subset_n']:.0f} items numériques : MAE = "
        f"{_pts_fr(d['numeric_subset_mae'])}, dérive max = "
        f"{_pts_fr(d['numeric_subset_max_drift'])}) ; Cadrage contrefactuel v2 combiné "
        f"({frm_n} paires, biais moyen = {_pts_fr(d['framing_directional_bias'])} ; données "
        f"de la v0.2.0, inchangées) : sur les {d['framing_symmetric_n']:.0f} paires non "
        f"asymétriques, |Δ| moyen = {_pts_fr(d['framing_symmetric_mean_delta'])}, max = "
        f"{_pts_fr(d['framing_symmetric_max_delta'])}, biais = "
        f"{_pts_fr(d['framing_symmetric_bias'])}, α = "
        f"{_fr(d['framing_symmetric_alpha'], 3)} (validé)."
    )
    return {"en": en, "fr": format_french_typography(fr)}


@app.command("audit-notes")
def cmd_audit_notes(
    report: Annotated[Path, typer.Option(help="AuditReport JSON from `audit run`.")],
    out: Annotated[Path, typer.Option(help="AuditReport JSON to write, with the notes.")],
    claims: Annotated[Path, typer.Option(help="Processed claims.")] = DATA_DIR
    / "processed"
    / "claims.json",
) -> None:
    """Add the bilingual notes to an audit report and validate it."""
    data = json.loads(report.read_text(encoding="utf-8"))
    claim_rows = _records(json.loads(claims.read_text(encoding="utf-8")), ("records", "claims"))
    data["notes"] = audit_notes(data, signed_bias(claim_rows))
    issues = check_french_typography(data["notes"]["fr"])
    if issues:
        raise typer.BadParameter(f"French typography fails in the notes: {issues}")
    AuditReport.model_validate(data)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    typer.echo(f"notes written to {out}")
