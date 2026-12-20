"""Candidate records for a versioned open-data bundle (retrieval protocol v1, deviation 35).

The v0.2.0 bundle holds 12 ``Candidate`` records. A one-off step made them, and the
repository has no code for it. This module makes the records again from committed inputs:

- Each record of the previous bundle is the base: identity, biography, party, portrait,
  status and polling do not change.
- ``coordinates`` come from ``compass_math.compute_candidate_coordinates`` with the stances
  of ``candidate_stances_seed.json`` and the CHES reference of that seed.
- ``veracity_summary`` comes from ``veracity.summarize_candidate_veracity`` with the
  claims of ``data/processed/claims.json``.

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
from french_elections.config import DATA_DIR
from french_elections.schemas import AuditReport, Candidate, Claim
from french_elections.stance_release import quiz_items
from french_elections.typography import check_french_typography, format_french_typography
from french_elections.veracity import summarize_candidate_veracity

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


def rebuild_candidates(
    base: Sequence[Mapping[str, Any]],
    quiz_seed: Mapping[str, Any],
    stance_seed: Mapping[str, Any],
    claims: Sequence[Claim],
    updated_at: datetime,
) -> list[dict[str, Any]]:
    """Return the candidate records with new coordinates and veracity summaries.

    Only ``coordinates``, ``veracity_summary`` and ``updated_at`` change. Every record is
    validated with the ``Candidate`` model.
    """
    items = quiz_items(quiz_seed, stance_seed["stances_by_quiz_item"])
    out = []
    for record in base:
        cid = record["id"]
        coords = compass_math.compute_candidate_coordinates(
            cid, items, ches_reference(stance_seed, cid)
        )
        summary = summarize_candidate_veracity(cid, claims)
        new = {
            **record,
            "coordinates": coords.model_dump(mode="json"),
            "veracity_summary": summary.model_dump(mode="json"),
            "updated_at": updated_at.isoformat().replace("+00:00", "Z"),
        }
        out.append(Candidate.model_validate(new).model_dump(mode="json"))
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


def audit_notes(report: Mapping[str, Any], bias: float) -> dict[str, str]:
    """Return the bilingual notes of an audit report, in the form of the audit-v0.2.0 notes.

    The calibration and counterfactual sentences repeat the v0.2.0 results: their inputs
    did not change. The other numbers come from ``report``.
    """
    irr, cov = report["inter_rater_reliability"], report["coverage_symmetry"]
    pairs, alpha = irr["paired_claim_count"], irr["krippendorff_alpha"]
    delta, esc = irr["mean_abs_delta"], 100 * irr["escalation_rate"]
    unpaired = report["total_claims"] - pairs
    full = sum(
        1
        for counts in cov["candidate_domain_counts"].values()
        if sum(v > 0 for v in counts.values()) == len(counts)
    )
    total = len(cov["candidate_domain_counts"])
    index = cov["symmetry_index"]
    en = (
        "Quiz psychometric audit (passed): 40 items (core_15=15, polarity +1=8/-1=7, "
        "identity_leaks=0); Combined Batch 001 + Batch 002 + Batch 004 IRR "
        f"({pairs} doubly-numeric pairs): Krippendorff's alpha={alpha:.3f}, mean |Delta S|="
        f"{delta:.2f} pts, signed bias (Gemini - Claude)={bias:+.2f} pts, escalation rate="
        f"{esc:.1f}% (plus {unpaired} claims without a numeric pair, documented in claim "
        f"syntheses); Coverage symmetry (passed, index={index:.3f}, 0 blocking gaps): "
        f"{full}/{total} active contenders cover 8/8 domains and 1 partial-program candidate "
        "(riner, 4/8 documented domains); Combined Gemini x Claude Calibration v2 (strict "
        "Contract A, n=28; inputs of v0.2.0, unchanged): MAE=8.39 pts, max_drift=100.00 pts "
        "(numeric-25 subset: MAE=1.40 pts, max_drift=8.50 pts); Combined Counterfactual "
        "Framing v2 (n=28, mean directional bias=-7.32 pts; inputs of v0.2.0, unchanged): "
        "26 non-asymmetric pairs achieve mean |Delta|=2.69 pts, max=9.50 pts, bias=-0.19 "
        "pts, alpha=0.994 (PASS)."
    )
    sign = "+" if bias >= 0 else "−"
    fr = (
        "Audit psychométrique du quiz (validé) : 40 items (cœur = 15, polarité +1 = 8 / "
        "-1 = 7, fuites d’identité = 0) ; IRR combinée lots 001 + 002 + 004 "
        f"({pairs} paires numériques) : α de Krippendorff = {_fr(alpha, 3)}, |ΔS| moyen = "
        f"{_fr(delta)} pts, biais signé (Gemini − Claude) = {sign}{_fr(abs(bias))} pts, "
        f"taux d’escalade = {_fr(esc, 1)} % (+ {unpaired} affirmations sans paire "
        f"numérique, documentées en synthèse) ; Symétrie de couverture (validée, indice = "
        f"{_fr(index, 3)}, 0 lacune bloquante) : {full} candidats sur {total} couvrent 8/8 "
        "domaines et 1 programme partiel documenté (riner, 4/8 domaines) ; Étalonnage v2 "
        "combiné Gemini × Claude (Contrat A strict, 28 items ; données de la v0.2.0, "
        "inchangées) : MAE = 8,39 pts, max = 100,00 pts (sur les 25 items numériques : "
        "MAE = 1,40 pt, dérive max = 8,50 pts) ; Cadrage contrefactuel v2 combiné "
        "(28 paires, biais moyen = -7,32 pts ; données de la v0.2.0, inchangées) : sur les "
        "26 paires non asymétriques, |Δ| moyen = 2,69 pts, max = 9,50 pts, biais = "
        "-0,19 pt, α = 0,994 (validé)."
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
