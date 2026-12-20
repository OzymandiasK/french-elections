"""Command line for Part B new claims (Batch 004): ``fe-pipeline claims <step>``.

Each command parses options, calls one module function, and prints a short result.
Options before the step name set the run folder and protocol files.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from french_elections.claims_v1 import (
    marks,
    packets,
    pool,
    propcheck,
    raw,
    release,
    rewrite,
    sampler,
    score,
)
from french_elections.retrieval import core, freeze, gates, mask

app = typer.Typer(
    help="Part B tools for new claims (Batch 004).",
    no_args_is_help=True,
)

OutDir = Annotated[Path, typer.Option("--out-dir", help="Folder for agent batch folders.")]
Answers = Annotated[Path, typer.Option("--answers", help="Batch answers JSONL file.")]
ScorerOpt = Annotated[str, typer.Option("--scorer", help="Scorer name: gemini or claude.")]
FrozenOpt = typer.Option(
    "--frozen-packets",
    help="Use the locked frozen evidence packets (P2-9, future batches only).",
)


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


Names = Annotated[
    list[str], typer.Option("--have", help="Locked marks file of this marker (repeat).")
]
FirstNames = Annotated[
    list[str], typer.Option("--first", help="Locked marks file of the first marker (repeat).")
]
SecondNames = Annotated[
    list[str], typer.Option("--second", help="Locked marks file of the second marker (repeat).")
]
OutName = Annotated[str, typer.Option("--out", help="Marks file name to write and lock.")]
Marker = Annotated[str, typer.Option("--marker", help="Marker model label.")]


@app.command("mark-gap-batches")
def mark_gap_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    prefix: Annotated[str, typer.Option("--prefix", help="Folder name prefix.")],
    have: Names = [],  # noqa: B006
) -> None:
    """Write mark folders for the eligible extracts that the --have files do not mark."""
    cfg = _cfg(ctx)
    identity = core.load_json(cfg["identity"])
    rows = marks.gap_extracts(cfg["run_dir"], have, identity)
    tasks = marks.write_mark_folders(rows, out_dir, prefix, identity)
    typer.echo(f"{len({t['batch'] for t in tasks})} batches, {len(tasks)} extracts")


@app.command("check-gap-marks")
def check_gap_marks(
    ctx: typer.Context,
    answers: Answers,
    out: OutName,
    marker: Marker,
    have: Names = [],  # noqa: B006
) -> None:
    """Validate marks for the gap of the --have files, then write and lock --out."""
    cfg = _cfg(ctx)
    identity = core.load_json(cfg["identity"])
    expected = {r["mask_key"] for r in marks.gap_extracts(cfg["run_dir"], have, identity)}
    rejects = marks.check_mark_lines(
        cfg["run_dir"], marks.read_answers(answers), expected, out, marker
    )
    typer.echo(f"{out}: {len(expected)} expected, {len(rejects)} rejected lines")


def _tiebreak_rows(cfg: dict[str, Path], first: list[str], second: list[str]) -> list[dict]:
    run_dir = cfg["run_dir"]
    keys = set(
        marks.tiebreak_keys(marks.marker_rows(run_dir, first), marks.marker_rows(run_dir, second))
    )
    _seed, rows = marks.eligible_extracts(run_dir, core.load_json(cfg["identity"]))
    return [r for r in rows if r["mask_key"] in keys]


@app.command("mark-tiebreak-batches")
def mark_tiebreak_batches(
    ctx: typer.Context, out_dir: OutDir, first: FirstNames, second: SecondNames
) -> None:
    """Write blind mark folders for the extracts where the first and second marker differ."""
    cfg = _cfg(ctx)
    rows = _tiebreak_rows(cfg, first, second)
    tasks = marks.write_mark_folders(rows, out_dir, "tie", core.load_json(cfg["identity"]))
    typer.echo(f"{len({t['batch'] for t in tasks})} batches, {len(tasks)} extracts")


@app.command("check-tiebreak-marks")
def check_tiebreak_marks(
    ctx: typer.Context,
    answers: Answers,
    first: FirstNames,
    second: SecondNames,
    out: OutName,
    marker: Marker,
) -> None:
    """Validate the third marker's lines for the tie-break extracts, write and lock --out."""
    cfg = _cfg(ctx)
    expected = {r["mask_key"] for r in _tiebreak_rows(cfg, first, second)}
    rejects = marks.check_mark_lines(
        cfg["run_dir"], marks.read_answers(answers), expected, out, marker
    )
    typer.echo(f"{out}: {len(expected)} expected, {len(rejects)} rejected lines")


@app.command("resolve-marks")
def resolve_marks(
    ctx: typer.Context,
    first: FirstNames,
    second: SecondNames,
    third: Annotated[list[str], typer.Option("--third", help="Locked third-marker file.")],
) -> None:
    """Write claim_marks_resolved.jsonl (locked): the majority of three markers decides."""
    run_dir = _cfg(ctx)["run_dir"]
    rows, report = marks.resolve_marks(
        marks.marker_rows(run_dir, first),
        marks.marker_rows(run_dir, second),
        marks.marker_rows(run_dir, third),
    )
    report["inputs"] = {"first": first, "second": second, "third": third}
    core.write_jsonl(run_dir / marks.MARKS_RESOLVED, rows)
    core.lock(run_dir, marks.MARKS_RESOLVED)
    core.write_json(run_dir / "claim_marks_resolved_report.json", report)
    core.lock(run_dir, "claim_marks_resolved_report.json")
    typer.echo(core.canonical_json(report))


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
    sampler_name: Annotated[
        str,
        typer.Option(
            "--sampler",
            help="batch004 (seeded group order, the batch 004 rule) or stratified (P2-10).",
        ),
    ] = "batch004",
    meaning_dedup: Annotated[
        bool,
        typer.Option(
            "--meaning-dedup/--no-meaning-dedup",
            help="Remove duplicates by meaning of existing claims (P1-1).",
        ),
    ] = True,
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
        sampler_name=sampler_name,
        meaning_dedup=meaning_dedup,
    )
    typer.echo(f"claims_pool.jsonl: {len(rows)} claims")


@app.command("dedup-check")
def dedup_check(
    claims: Annotated[Path, typer.Option("--claims", help="Claims JSON file to check.")],
    report: Annotated[
        Path | None, typer.Option("--report", help="Optional JSON report file to write.")
    ] = None,
) -> None:
    """List pairs of claims with the same meaning (P1-1) and normative wording (P1-2)."""
    data = core.load_json(claims)
    result = propcheck.dedup_report(data)
    result["normative_wording"] = propcheck.normative_report(data)
    if report is not None:
        core.write_json(report, result)
    typer.echo(
        f"{result['claims']} claims: {len(result['same_candidate'])} same-candidate pairs, "
        f"{len(result['cross_candidate'])} cross-candidate pairs, "
        f"{len(result['normative_wording'])} with normative wording"
    )
    for side in ("same_candidate", "cross_candidate"):
        for row in result[side]:
            typer.echo(
                f"{side} {row['id_a']} {row['id_b']} {row['language']} "
                f"jaccard={row['jaccard']} same_numbers={row['same_numbers']}"
            )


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
    part: Annotated[
        str,
        typer.Option(
            "--part",
            help="all, a (the 12-claim cost test), b (the rest) or sample (sample.jsonl).",
        ),
    ] = "all",
) -> None:
    """Build raw claims JSON for fe-pipeline blind prepare."""
    cfg = _cfg(ctx)
    rows = raw.build_raw_claims(cfg["run_dir"], out, batch_id=batch_id, part=part)
    typer.echo(f"{out}: {len(rows)} raw claims")


@app.command("sample")
def sample(
    ctx: typer.Context,
    n: Annotated[int, typer.Option("--n", help="Number of claims to sample.")],
    max_type_share: Annotated[
        float, typer.Option("--max-type-share", help="Cap share of one claim type.")
    ] = sampler.DEFAULT_MAX_TYPE_SHARE,
) -> None:
    """Write and lock a stratified sample of the locked propositions (P2-10)."""
    cfg = _cfg(ctx)
    report = sampler.sample_run(cfg["run_dir"], n, max_type_share=max_type_share)
    typer.echo(core.canonical_json(report))


# --- Stage 2: frozen evidence packets (P2-9, future batches only) ----------------------------


@app.command("build-packets")
def build_packets(
    ctx: typer.Context,
    envelope: Annotated[Path, typer.Option("--envelope", help="Blind batch envelope JSON file.")],
    out_dir: OutDir,
) -> None:
    """Write masked retrieval folders for the retriever role (sources only, no score)."""
    cfg = _cfg(ctx)
    manifest = packets.build_packets(envelope, out_dir, run_dir=cfg["run_dir"])
    total = sum(entry["count"] for entry in manifest)
    typer.echo(f"{len(manifest)} batches, {total} propositions")


@app.command("check-retrieval")
def check_retrieval(
    ctx: typer.Context,
    answers: Answers,
    model_id: Annotated[str, typer.Option("--model-id", help="Retriever model identifier.")],
    envelope: Annotated[Path, typer.Option("--envelope", help="Blind batch envelope JSON file.")],
) -> None:
    """Validate retriever answers and lock retrieval_candidates.json."""
    cfg = _cfg(ctx)
    result = packets.check_retrieval(cfg["run_dir"], answers, model_id, envelope_path=envelope)
    typer.echo(
        f"{packets.RETRIEVAL_CANDIDATES}: {result['kept']} propositions, "
        f"{result['citations']} citations, {result['rejected']} rejected, "
        f"lock {result['sha256'][:12]}"
    )


@app.command("freeze-packets")
def freeze_packets(
    ctx: typer.Context,
    audit: Annotated[
        Path, typer.Option("--audit", help="Live citation audit of retrieval_candidates.json.")
    ],
    envelope: Annotated[Path, typer.Option("--envelope", help="Blind batch envelope JSON file.")],
    out_envelope: Annotated[
        Path, typer.Option("--out-envelope", help="Envelope file with the frozen packets.")
    ],
) -> None:
    """Freeze one masked evidence packet for each claim and lock packets.json."""
    cfg = _cfg(ctx)
    result = packets.freeze_packets(
        cfg["run_dir"], audit, envelope_path=envelope, out_envelope_path=out_envelope
    )
    typer.echo(
        f"{packets.PACKETS}: {result['packets']} packets, {result['citations']} citations, "
        f"{result['rejected']} rejected, lock {result['packets_sha256'][:12]}"
    )


# --- Package 3: scoring, reconciliation, and Stage 4 -----------------------------------------


@app.command("score-folders")
def score_folders(
    ctx: typer.Context,
    envelope: Annotated[Path, typer.Option("--envelope", help="Blind batch envelope JSON file.")],
    out_dir: OutDir,
    scorer: ScorerOpt,
    seed: Annotated[str | None, typer.Option("--seed", help="Optional seed override.")] = None,
    frozen_packets: Annotated[bool, FrozenOpt] = False,
) -> None:
    """Write masked blind scoring folders of at most 12 propositions."""
    cfg = _cfg(ctx)
    manifest = score.score_folders(
        envelope,
        out_dir,
        scorer,
        seed=seed,
        run_dir=cfg["run_dir"],
        frozen_packets=frozen_packets,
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
        Path,
        typer.Option(
            "--envelope",
            help="Blind envelope: required for the missing, normative and cited-id checks.",
        ),
    ],
    frozen_packets: Annotated[bool, FrozenOpt] = False,
) -> None:
    """Validate blind scores and lock scores_<scorer>.json and citations_<scorer>.json."""
    cfg = _cfg(ctx)
    result = score.check_scores(
        cfg["run_dir"],
        answers,
        scorer,
        model_id,
        envelope_path=envelope,
        frozen_packets=frozen_packets,
    )
    typer.echo(
        f"scores_{result['scorer']}.json: {result['kept']} kept, {result['rejected']} rejected, "
        f"lock {result['scores_sha256'][:12]}"
    )


@app.command("reconcile")
def reconcile(
    ctx: typer.Context,
    gemini_audit: Annotated[
        Path | None,
        typer.Option("--gemini-audit", help="Live citation audit JSON for Gemini."),
    ] = None,
    claude_audit: Annotated[
        Path | None,
        typer.Option("--claude-audit", help="Live citation audit JSON for Claude."),
    ] = None,
    envelope: Annotated[
        Path | None,
        typer.Option("--envelope", help="Optional blind envelope for Stage 4 context."),
    ] = None,
    threshold: Annotated[
        float | None,
        typer.Option("--threshold", help="Optional cross-model score divergence threshold."),
    ] = None,
    frozen_packets: Annotated[bool, FrozenOpt] = False,
) -> None:
    """Apply live citation audits, reconcile scores, and lock reconciled.json."""
    cfg = _cfg(ctx)
    if not frozen_packets and (gemini_audit is None or claude_audit is None):
        raise typer.BadParameter("--gemini-audit and --claude-audit are required")
    result = score.reconcile(
        cfg["run_dir"],
        gemini_audit,
        claude_audit,
        envelope_path=envelope,
        threshold=threshold,
        frozen_packets=frozen_packets,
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
    for bid, tokens in sorted(result.get("masked_tokens", {}).items()):
        typer.echo(f"masked {bid}: {len(tokens)} ({', '.join(sorted(set(tokens)))})")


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


# --- Release: archives, video tasks, merge ---------------------------------------------------

Relinked = Annotated[
    list[Path],
    typer.Option("--relinked", help="Relinked claims file claims_<batch>.json; repeat it."),
]


@app.command("release-archives")
def release_archives(
    ctx: typer.Context,
    relinked: Relinked,
    today: Annotated[str, typer.Option("--today", help="Day of the new G6 lookups.")],
) -> None:
    """Write relink/archives_004.jsonl (locked): G6 and G5 for each relinked claim."""
    rows = release.archive_rows(_cfg(ctx)["run_dir"], relinked, _fetch(), today)
    found = sum(r["g6_pass"] for r in rows)
    live = sum(r["g5_pass"] for r in rows)
    typer.echo(f"{release.ARCHIVES}: {len(rows)} claims, {found} archived, {live} pass G5")


@app.command("release-video-tasks")
def release_video_tasks(
    ctx: typer.Context,
    relinked: Relinked,
    out_dir: Annotated[Path, typer.Option("--out-dir", help="Folder for the G11 run.")],
) -> None:
    """Write video_tasks.jsonl (locked) in --out-dir for the claims with a YouTube source."""
    rows = release.video_task_rows(_cfg(ctx)["run_dir"], relinked, out_dir)
    typer.echo(f"video_tasks.jsonl: {len(rows)} tasks in {out_dir}")


@app.command("release-merge")
def release_merge(
    ctx: typer.Context,
    relinked: Relinked,
    video_dir: Annotated[Path, typer.Option("--video-dir", help="Folder of the G11 run.")],
    processed: Annotated[
        Path, typer.Option("--processed", help="processed/claims.json to update.")
    ],
    exported_at: Annotated[str, typer.Option("--exported-at", help="ISO time of the merge.")],
) -> None:
    """Add the relinked claims to processed/claims.json (G5, G11 and duplicate checks)."""
    run_dir = _cfg(ctx)["run_dir"]
    core.check_lock(run_dir / "relink", release.ARCHIVES)
    archives = list(core.read_jsonl(run_dir / "relink" / release.ARCHIVES))
    payload = core.load_json(processed)
    before = payload["record_count"]
    merged = release.merge_claims(
        payload, relinked, archives, release.verified_clips(video_dir), exported_at
    )
    release.write_merged(processed, merged)
    typer.echo(f"{processed.name}: {before} -> {merged['record_count']} records")


@app.command("release-seed")
def release_seed(
    ctx: typer.Context,
    processed: Annotated[Path, typer.Option("--processed", help="Merged processed claims.")],
    seeds: Annotated[
        list[Path], typer.Option("--people-from", help="Older raw claims seed; repeat it.")
    ],
    out: Annotated[Path, typer.Option("--out", help="Raw seed file to write.")],
    as_of: Annotated[str, typer.Option("--as-of", help="Day of the seed (YYYY-MM-DD).")],
    prefix: Annotated[str, typer.Option("--prefix", help="Id prefix of the new claims.")] = (
        "batch_004"
    ),
) -> None:
    """Write the raw seed of the new claims (outlet labels for the web site)."""
    run_dir = _cfg(ctx)["run_dir"]
    docs = list(core.read_jsonl(run_dir / "documents.jsonl"))
    people: dict[str, dict[str, str]] = {}
    for path in seeds:
        for claim in core.load_json(path)["claims"]:
            people[claim["candidate_id"]] = {
                k: claim[k] for k in ("candidate_name", "party", "party_short")
            }
    records = [r for r in core.load_json(processed)["records"] if r["id"].startswith(prefix)]
    payload = release.seed_payload(records, docs, people, as_of)
    release.write_merged(out, payload)
    typer.echo(f"{out.name}: {payload['metadata']['total_claims']} claims")
