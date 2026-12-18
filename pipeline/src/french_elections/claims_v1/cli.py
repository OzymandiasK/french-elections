"""Command line for Part B new claims (Batch 004): ``fe-pipeline claims <step>``.

Each command parses options, calls one module function, and prints a short result.
Options before the step name set the run folder and protocol files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from french_elections.claims_v1 import marks, pool, raw, rewrite, score
from french_elections.retrieval import core, freeze, gates, mask

app = typer.Typer(
    help="Part B tools for new claims (Batch 004).",
    no_args_is_help=True,
)

OutDir = Annotated[Path, typer.Option("--out-dir", help="Folder for agent batch folders.")]
Answers = Annotated[Path, typer.Option("--answers", help="Batch answers JSONL file.")]
ScorerOpt = Annotated[str, typer.Option("--scorer", help="Scorer name: gemini or claude.")]


def _cfg(ctx: typer.Context) -> dict[str, Path]:
    """Return the shared path configuration stored in the Typer context."""
    return ctx.obj  # type: ignore[no-any-return]


def _fetch() -> gates.Fetch:
    """Return a polite HTTP fetch function. Tests replace this function."""
    polite = freeze.PoliteFetcher()

    def fetch(url: str) -> tuple[int, bytes]:
        got = polite(url)
        return got.status, got.body

    return fetch


@app.callback()
def main(
    ctx: typer.Context,
    run_dir: Annotated[Path, typer.Option("--run-dir", help="Run folder.")] = core.RUN_DIR,
    codebook: Annotated[Path, typer.Option("--codebook", help="Codebook JSON file.")] = (
        core.CODEBOOK_PATH
    ),
    identity: Annotated[Path, typer.Option("--identity", help="Identity table JSON file.")] = (
        mask.IDENTITY_PATH
    ),
) -> None:
    """Set the run folder and protocol file paths."""
    ctx.obj = {"run_dir": run_dir, "codebook": codebook, "identity": identity}


# --- Package 1: marks and pool ---------------------------------------------------------------


@app.command("mark-batches")
def mark_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    second: Annotated[
        bool, typer.Option("--second", help="Write the 10% second-marker sample.")
    ] = (False),
) -> None:
    """Write masked agent folders for claim marking."""
    cfg = _cfg(ctx)
    tasks = marks.build_mark_batches(
        cfg["run_dir"],
        out_dir,
        second=second,
        identity_path=cfg["identity"],
    )
    batches = len({row["batch"] for row in tasks})
    typer.echo(f"{batches} batches, {len(tasks)} extracts")


@app.command("check-marks")
def check_marks(
    ctx: typer.Context,
    answers: Answers,
    second: Annotated[bool, typer.Option("--second", help="Write claim_marks_2.jsonl.")] = False,
    marker: Annotated[str, typer.Option("--marker", help="Marker model label.")] = (
        "claude-sonnet-5-5"
    ),
) -> None:
    """Validate claim marks, lock the output file, and write rejected lines."""
    cfg = _cfg(ctx)
    rejects = marks.check_marks(cfg["run_dir"], answers, second=second, marker=marker)
    out_name = "claim_marks_2.jsonl" if second else "claim_marks.jsonl"
    typer.echo(f"{out_name}: {len(rejects)} rejected lines")


@app.command("marks-disagreement")
def marks_disagreement(ctx: typer.Context) -> None:
    """Compare claim_marks.jsonl with claim_marks_2.jsonl and write the disagreement report."""
    cfg = _cfg(ctx)
    report = marks.marks_disagreement(cfg["run_dir"])
    typer.echo(
        core.canonical_json(
            {
                "cases": report["cases"],
                "differences": report["differences"],
                "rate": report["rate"],
                "flagged": report["flagged"],
            }
        )
    )


@app.command("pool")
def build_pool(
    ctx: typer.Context,
    existing: Annotated[
        Path,
        typer.Option("--existing", help="Existing claims JSON file for near-duplicate removal."),
    ] = pool.DEFAULT_EXISTING_CLAIMS_PATH,
    today: Annotated[
        str | None,
        typer.Option("--today", help="ISO date YYYY-MM-DD for live gate checks."),
    ] = None,
) -> None:
    """Select verified claims, write claims_pool.jsonl, and lock it."""
    cfg = _cfg(ctx)
    rows = pool.build_pool(
        cfg["run_dir"],
        existing_path=existing,
        codebook_path=cfg["codebook"],
        identity_path=cfg["identity"],
        fetch=_fetch(),
        today=today,
    )
    typer.echo(f"claims_pool.jsonl: {len(rows)} claims")


# --- Package 2: rewrite and raw claims -------------------------------------------------------


@app.command("rewrite-batches")
def rewrite_batches(ctx: typer.Context, out_dir: OutDir) -> None:
    """Write masked agent folders for Q1 neutral claim rewriting."""
    cfg = _cfg(ctx)
    manifest = rewrite.build_rewrite_batches(
        cfg["run_dir"],
        out_dir,
        identity_path=cfg["identity"],
    )
    total = sum(entry["claims"] for entry in manifest)
    typer.echo(f"{len(manifest)} batches, {total} claims")


@app.command("check-rewrite")
def check_rewrite(ctx: typer.Context, answers: Answers) -> None:
    """Validate Q1 rewrites, check identity leaks, and lock rewrites.jsonl."""
    cfg = _cfg(ctx)
    result = rewrite.check_rewrite(cfg["run_dir"], answers)
    typer.echo(
        f"rewrites.jsonl: {result['kept']} kept, {result['rejected']} rejected, "
        f"lock {result['lock'][:12]}"
    )


@app.command("meaning-batches")
def meaning_batches(ctx: typer.Context, out_dir: OutDir) -> None:
    """Write masked agent folders for Q2 meaning checks."""
    cfg = _cfg(ctx)
    manifest = rewrite.build_meaning_batches(
        cfg["run_dir"],
        out_dir,
        identity_path=cfg["identity"],
    )
    total = sum(entry["claims"] for entry in manifest)
    typer.echo(f"{len(manifest)} batches, {total} claims")


@app.command("check-meaning")
def check_meaning(ctx: typer.Context, answers: Answers) -> None:
    """Validate Q2 meaning checks and lock propositions.jsonl."""
    cfg = _cfg(ctx)
    result = rewrite.check_meaning(cfg["run_dir"], answers)
    typer.echo(
        f"propositions.jsonl: {result['kept']} kept, {result['rejected']} rejected, "
        f"lock {result['lock'][:12]}"
    )


@app.command("raw-claims")
def raw_claims(
    ctx: typer.Context,
    out: Annotated[Path, typer.Option("--out", help="Output raw claims JSON file.")],
    batch_id: Annotated[str, typer.Option("--batch-id", help="Batch identifier.")] = "batch_004",
) -> None:
    """Build raw claims JSON for fe-pipeline blind prepare."""
    cfg = _cfg(ctx)
    rows = raw.build_raw_claims(cfg["run_dir"], out, batch_id=batch_id)
    typer.echo(f"{out}: {len(rows)} raw claims")


# --- Package 3: scoring, reconciliation, and Stage 4 -----------------------------------------


@app.command("score-folders")
def score_folders(
    ctx: typer.Context,
    envelope: Annotated[Path, typer.Option("--envelope", help="Blind batch envelope JSON file.")],
    out_dir: OutDir,
    scorer: ScorerOpt,
    seed: Annotated[str | None, typer.Option("--seed", help="Optional seed override.")] = None,
) -> None:
    """Write masked blind scoring folders of at most 12 propositions."""
    cfg = _cfg(ctx)
    manifest = score.score_folders(
        envelope,
        out_dir,
        scorer,
        seed=seed,
        run_dir=cfg["run_dir"],
    )
    total = sum(entry["count"] for entry in manifest)
    typer.echo(f"{len(manifest)} batches, {total} propositions")


@app.command("check-scores")
def check_scores(
    ctx: typer.Context,
    answers: Answers,
    scorer: ScorerOpt,
    model_id: Annotated[str, typer.Option("--model-id", help="Exact model identifier.")],
    envelope: Annotated[
        Path | None,
        typer.Option("--envelope", help="Optional blind envelope for blind_id checks."),
    ] = None,
) -> None:
    """Validate blind scores and lock scores_<scorer>.json and citations_<scorer>.json."""
    cfg = _cfg(ctx)
    result = score.check_scores(
        cfg["run_dir"],
        answers,
        scorer,
        model_id,
        envelope_path=envelope,
    )
    typer.echo(
        f"scores_{result['scorer']}.json: {result['kept']} kept, {result['rejected']} rejected, "
        f"lock {result['scores_sha256'][:12]}"
    )


@app.command("reconcile")
def reconcile(
    ctx: typer.Context,
    gemini_audit: Annotated[
        Path,
        typer.Option("--gemini-audit", help="Live citation audit JSON for Gemini."),
    ],
    claude_audit: Annotated[
        Path,
        typer.Option("--claude-audit", help="Live citation audit JSON for Claude."),
    ],
    envelope: Annotated[
        Path | None,
        typer.Option("--envelope", help="Optional blind envelope for Stage 4 context."),
    ] = None,
    threshold: Annotated[
        float | None,
        typer.Option("--threshold", help="Optional cross-model score divergence threshold."),
    ] = None,
) -> None:
    """Apply live citation audits, reconcile scores, and lock reconciled.json."""
    cfg = _cfg(ctx)
    result = score.reconcile(
        cfg["run_dir"],
        gemini_audit,
        claude_audit,
        envelope_path=envelope,
        threshold=threshold,
    )
    typer.echo(
        f"reconciled.json: {result['agreed']} agreed, {result['escalated']} escalated, "
        f"lock {result['reconciled_sha256'][:12]}"
    )


@app.command("stage4-folders")
def stage4_folders(
    ctx: typer.Context,
    out_dir: OutDir,
    envelope: Annotated[
        Path | None,
        typer.Option("--envelope", help="Optional blind envelope for neutral propositions."),
    ] = None,
) -> None:
    """Write one masked Stage 4 folder for escalated items."""
    cfg = _cfg(ctx)
    result = score.stage4_folders(cfg["run_dir"], out_dir, envelope_path=envelope)
    typer.echo(f"{len(result['batches'])} batches, {result['escalated_count']} escalated")


@app.command("check-stage4")
def check_stage4(
    ctx: typer.Context,
    answers: Annotated[
        Path | None,
        typer.Option("--answers", help="Stage 4 answers JSONL file."),
    ] = None,
    evaluated_at: Annotated[
        str | None,
        typer.Option("--evaluated-at", help="Optional deterministic ISO timestamp."),
    ] = None,
) -> None:
    """Validate Stage 4 answers and lock evaluations_batch_004.json."""
    cfg = _cfg(ctx)
    result = score.check_stage4(cfg["run_dir"], answers, evaluated_at=evaluated_at)
    typer.echo(
        f"evaluations_batch_004.json: {result['total']} total "
        f"({result['agreed']} agreed, {result['adjudicated']} adjudicated), "
        f"{result['rejected']} rejected, lock {result['evaluations_sha256'][:12]}"
    )
