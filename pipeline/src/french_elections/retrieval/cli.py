"""Command line of the retrieval protocol v1: ``fe-pipeline retrieval <step>``.

One command runs one step of the scripts. A command parses its options, calls one module
function and prints a short result. The options before the step name set the run folder
and the protocol files:

    fe-pipeline retrieval --run-dir data/runs/retrieval-v1 replay

A step that reads a model answer takes ``--answers``: the file that ``batch-collect`` wrote.
A step that makes agent folders takes ``--out-dir``: a folder outside the repository.
No command prints a credential.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any

import typer

from french_elections.ingestion.youtube import TranscriptSegment
from french_elections.retrieval import (
    batch,
    batches,
    coding,
    core,
    evidence,
    find,
    freeze,
    gates,
    mask,
    run,
    selection,
    video,
)

app = typer.Typer(help="Retrieval protocol v1: the steps of the run.", no_args_is_help=True)

Candidates = Annotated[list[str] | None, typer.Option("--candidate", help="Candidate id.")]
Domains = Annotated[list[str] | None, typer.Option("--domain", help="Policy domain.")]
Answers = Annotated[Path, typer.Option(help="Answers file of batch-collect.")]
AnswersOpt = Annotated[Path | None, typer.Option(help="Answers file; none means no model line.")]
OutDir = Annotated[Path, typer.Option(help="Folder for the agent folders (outside the repo).")]
Requests = Annotated[Path, typer.Option(help="The requests file (JSON lines).")]
Tasks = Annotated[Path, typer.Option(help="The tasks file of the batch builder.")]
Only = Annotated[Path | None, typer.Option(help="JSON list of doc ids (from guest-queue).")]
WORK_GUESTS = "state/guests-work.jsonl"  # the decisions between rounds (not locked)


@dataclass
class Setup:
    """The run folder and the protocol files of one command."""

    run_dir: Path
    codebook: Path
    frame: Path
    leaders: Path
    identity: Path
    law: Path

    @property
    def paths(self) -> dict[str, Path]:
        """The keyword arguments of the functions of ``evidence``."""
        return {
            "codebook_path": self.codebook,
            "frame_path": self.frame,
            "leaders_path": self.leaders,
        }

    @property
    def seed(self) -> str:
        return str(self.info["seed"])

    @property
    def t0(self) -> datetime:
        return datetime.fromisoformat(self.info["t0"])

    @property
    def info(self) -> dict[str, Any]:
        core.check_lock(self.run_dir, "run.json")
        return core.load_json(self.run_dir / "run.json")  # type: ignore[no-any-return]

    @property
    def items(self) -> list[dict[str, Any]]:
        return core.load_json(self.codebook)["items"]  # type: ignore[no-any-return]

    @property
    def text_of(self) -> find.TextOf:
        return find.text_reader(self.run_dir / "text")

    def docs(self) -> list[dict[str, Any]]:
        """Return the documents of both files that a script took."""
        return [d for d in selection.load_documents(self.run_dir, before_live=True) if d["taken"]]

    def people(self, ids: list[str] | None) -> list[dict[str, Any]]:
        """Return the candidates of the frame. ``ids`` keeps some of them."""
        rows = [c for c in core.load_json(self.frame)["candidates"] if not ids or c["id"] in ids]
        if ids and len(rows) != len(set(ids)):
            raise typer.BadParameter("a candidate id is not in the frame")
        return sorted(rows, key=lambda c: c["id"])

    def write(self, name: str, rows: Iterable[dict[str, Any]]) -> str:
        """Write a run file as JSON lines and lock it."""
        core.write_jsonl(self.run_dir / name, rows)
        return core.lock(self.run_dir, name)[:12]


def _setup(ctx: typer.Context) -> Setup:
    return ctx.obj  # type: ignore[no-any-return]


@app.callback()
def main(
    ctx: typer.Context,
    run_dir: Annotated[Path, typer.Option(help="The run folder.")] = core.RUN_DIR,
    codebook: Annotated[Path, typer.Option(help="Codebook file.")] = core.CODEBOOK_PATH,
    frame: Annotated[Path, typer.Option(help="Frame file.")] = core.FRAME_PATH,
    leaders: Annotated[Path, typer.Option(help="Leaders file.")] = evidence.LEADERS_PATH,
    identity: Annotated[Path, typer.Option(help="Identity table.")] = mask.IDENTITY_PATH,
    law: Annotated[Path, typer.Option(help="Law table.")] = core.PROTOCOL_DIR
    / "retrieval-v1-law.json",
) -> None:
    """Set the run folder and the protocol files."""
    ctx.obj = Setup(run_dir, codebook, frame, leaders, identity, law)


def _fetch() -> freeze.Fetch:
    """Return the real fetch function. A test replaces this function."""
    return freeze.PoliteFetcher()


def _captions() -> Callable[[str], list[TranscriptSegment]]:
    """Return the real caption download function (with pacing). A test replaces this function."""
    return freeze.fetch_polite_captions


def _lines(answers: Path) -> list[Any]:
    """Return the JSON lines of all succeeded answers, in the order of ``custom_id``."""
    rows = sorted(core.read_jsonl(answers), key=lambda a: a["custom_id"])
    return [line for a in rows if a["type"] == "succeeded" for line in batch.answer_lines(a)]


def _rejects(s: Setup, name: str, rejects: list[dict[str, Any]]) -> None:
    """Write the rejected lines of a check and print their number."""
    core.write_jsonl(s.run_dir / f"{name}.rejected.jsonl", rejects)
    typer.echo(f"{name}: {len(rejects)} rejected lines")


def _names(s: Setup) -> dict[str, str]:
    """Return the full name of each candidate."""
    return {c["id"]: c["name"] for c in core.load_json(s.frame)["candidates"]}


# --- run -------------------------------------------------------------------------------------


@app.command()
def init(
    ctx: typer.Context,
    lock_time: Annotated[str, typer.Option(help="Time of the lock, ISO with offset.")],
    first_domain: Annotated[str | None, typer.Option(help="Else the seeded order.")] = None,
) -> None:
    """Write and lock run.json (T0, seed, hashes, model settings)."""
    s = _setup(ctx)
    used = [p for p in (s.codebook, s.frame, s.leaders, s.identity, s.law) if p.exists()]
    info = run.init_run(
        s.run_dir,
        datetime.fromisoformat(lock_time),
        first_domain,
        files=[*run.protocol_files(), *used],
        codebook_path=s.codebook,
    )
    typer.echo(f"run {info['run_id']}: T0 {info['t0']}, first domain {info['first_domain']}")


# --- freeze ----------------------------------------------------------------------------------


@app.command("freeze-official")
def freeze_official(ctx: typer.Context, candidate: Candidates = None) -> None:
    """Freeze stream O (official sites)."""
    s, fetch = _setup(ctx), _fetch()
    frame = core.load_json(s.frame)
    for c in s.people(candidate):
        rows = freeze.freeze_official(frame, c, s.seed, s.run_dir, fetch)
        typer.echo(f"{c['id']}: {len(rows)} rows")


@app.command("freeze-press")
def freeze_press(ctx: typer.Context, candidate: Candidates = None) -> None:
    """Freeze stream W (press)."""
    s, fetch = _setup(ctx), _fetch()
    frame = core.load_json(s.frame)
    for c in s.people(candidate):
        rows = freeze.freeze_press(frame, c, s.seed, s.run_dir, fetch)
        typer.echo(f"{c['id']}: {len(rows)} rows")


@app.command("list-videos")
def list_videos(ctx: typer.Context, candidate: Candidates = None) -> None:
    """List the videos of stream V (yt-dlp) and write the guest check input."""
    s = _setup(ctx)
    frame = core.load_json(s.frame)
    for c in s.people(candidate):
        rows = freeze.list_videos(frame, c, s.seed, s.run_dir)
        typer.echo(f"{c['id']}: {len(rows)} videos")


@app.command("guest-candidates")
def guest_candidates(ctx: typer.Context) -> None:
    """Write guest_candidates.jsonl from the video lists."""
    typer.echo(freeze.write_guest_candidates(_setup(ctx).run_dir)[:12])


@app.command("guest-captions")
def guest_captions(ctx: typer.Context, candidate: Candidates = None, only: Only = None) -> None:
    """Download the captions of the guest candidates (before guest-batches)."""
    s = _setup(ctx)
    counts = freeze.fetch_guest_captions(
        s.run_dir,
        [c["id"] for c in s.people(candidate)] if candidate else [],
        _captions(),
        doc_ids=set(core.load_json(only)) if only else (),
    )
    typer.echo(core.canonical_json(counts))
    if counts["walled"]:
        raise typer.Exit(1)  # a wall stopped the download: run the command again later


@app.command("take-videos")
def take_videos(ctx: typer.Context, candidate: Candidates = None) -> None:
    """Take the guest videos. The stored captions are used; missing ones are downloaded."""
    s = _setup(ctx)
    frame = core.load_json(s.frame)
    for c in s.people(candidate):
        rows = freeze.take_videos(frame, c, s.seed, s.run_dir, _captions())
        typer.echo(f"{c['id']}: {sum(bool(r['taken']) for r in rows)} taken")


@app.command("freeze-speeches")
def freeze_speeches(
    ctx: typer.Context,
    mandates: Annotated[Path, typer.Option(help="JSON list of [id, chamber, person, from, to].")],
    candidate: Candidates = None,
) -> None:
    """Freeze stream P (parliament speeches)."""
    s, fetch = _setup(ctx), _fetch()
    frame = core.load_json(s.frame)
    rows_in = [tuple(m) for m in core.load_json(mandates)]
    for c in s.people(candidate):
        rows = freeze.freeze_speeches(frame, c, s.seed, s.run_dir, fetch, rows_in)  # type: ignore[arg-type]
        typer.echo(f"{c['id']}: {len(rows)} rows")


@app.command("freeze-live")
def freeze_live(
    ctx: typer.Context,
    urls: Annotated[Path, typer.Option(help="JSON: cell -> {L1, L2, L3} -> result URLs.")],
) -> None:
    """Freeze the live results (stream L) and lock documents_live.jsonl."""
    s = _setup(ctx)
    frame = core.load_json(s.frame)
    rows = freeze.fetch_live_documents(frame, core.load_json(urls), s.seed, s.run_dir, _fetch())
    if not (s.run_dir / "documents_live.jsonl").exists():
        raise typer.Exit(1)  # a wall stopped the run: nothing is written
    digest = core.lock(s.run_dir, "documents_live.jsonl")[:12]
    typer.echo(f"live: {len(rows)} rows, lock {digest}")


@app.command("live-branch")
def live_branch(ctx: typer.Context) -> None:
    """Write the folder ``live`` for the documents of stream L (deviation 13).

    The folder gets a copy of run.json, the taken rows of documents_live.jsonl as its
    documents.jsonl, and their texts. All steps from find-patterns to resolve-screening then
    run with ``--run-dir <run>/live``. The selection and the evidence read its final files.
    """
    s = _setup(ctx)
    core.check_lock(s.run_dir, "documents_live.jsonl")
    live = s.run_dir / core.LIVE_DIR
    if (live / "documents.jsonl").exists():
        raise typer.BadParameter(f"{live} exists already")
    (live / "text").mkdir(parents=True)
    shutil.copyfile(s.run_dir / "run.json", live / "run.json")
    core.lock(live, "run.json")
    rows = [d for d in core.read_jsonl(s.run_dir / "documents_live.jsonl") if d["taken"]]
    for row in rows:
        name = f"{row['doc_id']}.txt"
        shutil.copyfile(s.run_dir / "text" / name, live / "text" / name)
    core.write_jsonl(live / "documents.jsonl", rows)
    typer.echo(f"live: {len(rows)} documents, lock {core.lock(live, 'documents.jsonl')[:12]}")


@app.command("import-owner-files")
def import_owner_files(
    ctx: typer.Context,
    folder: Annotated[Path, typer.Option(help="Folder with the saved files and sources.json.")],
    candidate: Annotated[str, typer.Option(help="Candidate id.")],
) -> None:
    """Import HTML or PDF files that the owner saved by hand. Run it before finish-documents."""
    s = _setup(ctx)
    (person,) = s.people([candidate])
    try:
        rows = freeze.import_owner_files(person, s.seed, s.run_dir, _fetch(), folder)
    except (ValueError, OSError, KeyError) as error:
        typer.echo(f"FAILED: {error}")
        raise typer.Exit(1) from error
    typer.echo(f"{candidate}: {len(rows)} rows, {sum(r['taken'] for r in rows)} taken")


@app.command("finish-documents")
def finish_documents(ctx: typer.Context) -> None:
    """Clean the texts, write documents.jsonl, queries.jsonl and programmes.json, and lock them."""
    s = _setup(ctx)
    ids = [c["id"] for c in s.people(None)]
    freeze.finish_documents(s.run_dir, ids)
    for name in ("documents.jsonl", "queries.jsonl", "programmes.json"):
        typer.echo(f"{name}: lock {core.lock(s.run_dir, name)[:12]}")
    for entry in core.load_json(s.run_dir / "programmes.json")["candidates"]:
        typer.echo(f"programme {entry['candidate_id']}: {entry['found_2027']}")


# --- find and mask ---------------------------------------------------------------------------


@app.command("find-patterns")
def find_patterns(ctx: typer.Context) -> None:
    """Channel 1: find the passages with the pattern of each item (passages_pattern.jsonl)."""
    s = _setup(ctx)
    rows = find.find_pattern_passages(s.docs(), s.text_of, s.items)
    core.write_jsonl(s.run_dir / "passages_pattern.jsonl", rows)
    typer.echo(f"passages_pattern.jsonl: {len(rows)} passages")


@app.command("read-batches")
def read_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    prefix: str = "read",
    domain: Domains = None,
    only: Annotated[Path | None, typer.Option(help="JSON list of doc ids (recall test).")] = None,
) -> None:
    """Mask the documents and write the folders of channel 2 (or of the recall test)."""
    s = _setup(ctx)
    identity = core.load_json(s.identity)
    keep = set(core.load_json(only)) if only else None
    docs = [d for d in s.docs() if keep is None or d["doc_id"] in keep]
    manifest = batches.build_reading_batches(
        out_dir, docs, s.text_of, identity, s.items, s.seed, prefix, domains=domain
    )
    typer.echo(f"{len(manifest)} batches, {sum(m['docs'] for m in manifest)} documents")


@app.command("check-reading")
def check_reading(
    ctx: typer.Context,
    answers: Answers,
    out: Annotated[str, typer.Option(help="Extracts file; the recall test uses another.")] = (
        "extracts.jsonl"
    ),
    rejected: Annotated[str, typer.Option(help="Rejected lines file.")] = "reading_rejected.jsonl",
) -> None:
    """Check the extracts of the readers and write extracts.jsonl."""
    s = _setup(ctx)
    rows = find.check_reading(
        _lines(answers),
        s.docs(),
        s.text_of,
        core.load_json(s.identity),
        s.seed,
        [i["id"] for i in s.items],
        s.run_dir / rejected,
    )
    core.write_jsonl(s.run_dir / out, rows)
    typer.echo(f"{out}: {len(rows)} extracts")


@app.command("union")
def union(ctx: typer.Context) -> None:
    """Join the passages of both channels (passages_union.jsonl)."""
    s = _setup(ctx)
    rows = list(core.read_jsonl(s.run_dir / "passages_pattern.jsonl"))
    extracts = s.run_dir / "extracts.jsonl"
    if extracts.exists():
        rows += find.reading_passages(core.read_jsonl(extracts), s.text_of)
    merged = find.union(rows, s.text_of)
    core.write_jsonl(s.run_dir / "passages_union.jsonl", merged)
    typer.echo(f"passages_union.jsonl: {len(merged)} passages")


@app.command("recall-documents")
def recall_documents(
    ctx: typer.Context,
    out: Annotated[Path, typer.Option(help="Output file: JSON list of doc ids.")],
    exclude: Annotated[list[Path] | None, typer.Option(help="List of an earlier test.")] = None,
) -> None:
    """Choose the documents of the recall test (section 3.4). Then use read-batches --only."""
    s = _setup(ctx)
    skip = [d for path in exclude or [] for d in core.load_json(path)]
    chosen = batches.recall_documents(s.docs(), s.seed, skip)
    core.write_json(out, chosen)
    typer.echo(f"{len(chosen)} documents")


@app.command("recall")
def run_recall(
    ctx: typer.Context,
    extracts: Annotated[str, typer.Option(help="Extracts of the recall reader.")] = (
        "extracts_recall.jsonl"
    ),
    out: Annotated[str, typer.Option(help="Output file in the run folder.")] = "recall.json",
) -> None:
    """Compute the recall of the union on the extracts of the recall reader."""
    s = _setup(ctx)
    report = find.recall(
        core.read_jsonl(s.run_dir / extracts), core.read_jsonl(s.run_dir / "passages_union.jsonl")
    )
    core.write_json(s.run_dir / out, report)
    typer.echo(core.canonical_json({"total": report["total"], "pass": report["pass"]}))


@app.command("guest-queue")
def guest_queue(
    ctx: typer.Context, out: Annotated[Path, typer.Option(help="JSON list of doc ids.")]
) -> None:
    """Write the videos that need a guest decision now (reads state/guests-work.jsonl)."""
    s = _setup(ctx)
    work = s.run_dir / WORK_GUESTS
    decisions = {r["doc_id"]: r["decision"] for r in core.read_jsonl(work)} if work.exists() else {}
    ids = [c["id"] for c in s.people(None)]
    queue = freeze.guest_queue(core.load_json(s.frame), ids, s.seed, s.run_dir, decisions)
    core.write_json(out, queue)
    typer.echo(f"{len(queue)} videos need a guest decision ({len(decisions)} decided)")


@app.command("guest-batches")
def guest_batches(ctx: typer.Context, out_dir: OutDir, only: Only = None) -> None:
    """Write the folders of the guest check. Run guest-captions first."""
    s = _setup(ctx)
    tasks = _guest_tasks(s, only)
    typer.echo(f"{len(batches.build_guest_batches(out_dir, tasks))} batches, {len(tasks)} videos")


def _guest_tasks(s: Setup, only: Path | None = None) -> list[dict[str, Any]]:
    rows = list(core.read_jsonl(s.run_dir / "guest_candidates.jsonl"))
    if only:
        keep = set(core.load_json(only))
        rows = [r for r in rows if r["doc_id"] in keep]
    descriptions = {r["doc_id"]: r["description"] for r in rows}

    def captions(doc_id: str) -> str:
        path = s.run_dir / "text" / f"{doc_id}.txt"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    docs = [{**r, "type": "video"} for r in rows]
    return batches.guest_tasks(docs, _names(s), descriptions, captions)


@app.command("close-captions")
def close_captions(
    ctx: typer.Context,
    reason: Annotated[str, typer.Option(help="Why the caption source is closed.")],
) -> None:
    """Stop all caption downloads: a video without stored captions gets A_wall (lock)."""
    s = _setup(ctx)
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    typer.echo(f"captions_closed.json: lock {freeze.close_captions(s.run_dir, now, reason)[:12]}")


@app.command("check-guests")
def check_guests(
    ctx: typer.Context,
    answers: Answers,
    checker: str = "claude-sonnet-5-5",
    only: Only = None,
    work: Annotated[bool, typer.Option(help="Write state/guests-work.jsonl, no lock.")] = False,
) -> None:
    """Check the guest decisions, write guests.jsonl and lock it."""
    s = _setup(ctx)
    out = s.run_dir / (WORK_GUESTS if work else "guests.jsonl")
    rejects = batches.check_guests(_lines(answers), _guest_tasks(s, only), checker, out)
    if not work:
        core.lock(s.run_dir, "guests.jsonl")
    _rejects(s, "guests-work" if work else "guests", rejects)


def _speaker_inputs(s: Setup) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    passages = list(core.read_jsonl(s.run_dir / "passages_union.jsonl"))
    return passages, {d["doc_id"]: d for d in selection.load_documents(s.run_dir, before_live=True)}


@app.command("speaker-batches")
def speaker_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    domain: Domains = None,
    only: Annotated[Path | None, typer.Option(help="JSON list of passage ids (a repeat).")] = None,
    prefix: str = "speaker",
) -> None:
    """Write the folders of the speaker check (streams V and W)."""
    s = _setup(ctx)
    passages, docs = _speaker_inputs(s)
    tasks = batches.speaker_tasks(passages, docs, _names(s), s.text_of, s.seed, s.items, domain)
    if only:
        keep = set(core.load_json(only))
        tasks = [t for t in tasks if t["passage_id"] in keep]
    names = batches.build_speaker_batches(out_dir, tasks, prefix)
    typer.echo(f"{len(names)} batches, {len(tasks)} tasks")


@app.command("check-speakers")
def check_speakers(
    ctx: typer.Context,
    answers: AnswersOpt = None,
    checker: str = "claude-sonnet-5-5",
    domain: Domains = None,
) -> None:
    """Check the speaker lines, add the lines of the script, write speakers.jsonl and lock it."""
    s = _setup(ctx)
    passages, docs = _speaker_inputs(s)
    tasks = batches.speaker_tasks(passages, docs, _names(s), s.text_of, s.seed, s.items, domain)
    script_rows = batches.script_speaker_rows(
        passages, docs, core.load_json(s.frame), core.load_json(s.leaders)
    )
    lines = _lines(answers) if answers else []
    rejects = batches.check_speakers(
        lines, tasks, checker, script_rows, s.run_dir / "speakers.jsonl"
    )
    core.lock(s.run_dir, "speakers.jsonl")
    _rejects(s, "speakers", rejects)


@app.command()
def dedupe(ctx: typer.Context) -> None:
    """Mark the copies among the passages and write passages.jsonl (locked)."""
    s = _setup(ctx)
    passages, docs = _speaker_inputs(s)
    levels = {r["passage_id"]: r["level"] for r in core.read_jsonl(s.run_dir / "speakers.jsonl")}
    rows = find.remove_duplicates(passages, docs.values(), s.text_of, levels)
    typer.echo(f"passages.jsonl: {len(rows)} passages, lock {s.write('passages.jsonl', rows)}")


@app.command("screen-pairs")
def screen_pairs(
    ctx: typer.Context,
    pairs: Annotated[Path, typer.Option(help="Output file of the pairs.")],
    wave: int = 1,
    second: Annotated[bool, typer.Option(help="Pairs of the second screening.")] = False,
    cells: Annotated[
        Path | None, typer.Option(help="live_queries.json: keep only these cells (live branch).")
    ] = None,
) -> None:
    """Choose the pairs (passage, item) to screen in a wave, or for the second screening.

    A wave after the first reads the locked wave files before it. The second screening reads
    ``screening.jsonl``, so run merge-screening first.
    """
    s = _setup(ctx)
    passages = list(core.read_jsonl(s.run_dir / "passages.jsonl"))
    if second:
        first = core.read_jsonl(s.run_dir / "screening.jsonl")
        chosen = batches.second_screening_pairs(first, passages, s.seed)
    else:
        docs = {d["doc_id"]: d for d in selection.load_documents(s.run_dir, before_live=True)}
        orders = {}
        for p in passages:
            for item in p["items"]:
                cell = core.cell_id(p["candidate_id"], item)
                if cell not in orders:
                    orders[cell] = find.cell_order(passages, docs, p["candidate_id"], item)
        done = []
        by_cell: dict[str, list[dict[str, Any]]] = {}
        if wave > 1:
            earlier = batches.wave_files(s.run_dir, wave - 1)
            for name in earlier:
                core.check_lock(s.run_dir, name)
            starts = selection.candidacy_starts(core.load_json(s.leaders))
            for st in selection.load_statements(
                s.run_dir, s.seed, starts, s.codebook, earlier, before_live=True
            ):
                by_cell.setdefault(st["cell"], []).append(st)
            by_mask = {mask.mask_key(s.seed, p["passage_id"]): p["passage_id"] for p in passages}
            done = [
                (by_mask[r["mask_key"]], r["item_id"])
                for name in earlier
                for r in core.read_jsonl(s.run_dir / name)
            ]
        chosen = find.wave_pairs(
            wave, orders, s.items, by_cell, s.t0.astimezone(core.PARIS).date(), done
        )
        if cells:
            chosen = batches.keep_cells(chosen, passages, core.load_json(cells))
    core.write_json(pairs, [list(p) for p in chosen])
    typer.echo(f"{len(chosen)} pairs")


@app.command("screen-batches")
def screen_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    pairs: Annotated[Path, typer.Option(help="The pairs file of screen-pairs.")],
    tasks: Tasks,
    prefix: str = "screen",
    domain: Domains = None,
) -> None:
    """Mask the passages and write the folders of the screening, and the tasks file."""
    s = _setup(ctx)
    pair_list = [(a, b) for a, b in core.load_json(pairs)]
    law = batches.law_lines(core.load_json(s.law))
    rows = batches.build_screening_batches(
        out_dir,
        pair_list,
        core.read_jsonl(s.run_dir / "passages.jsonl"),
        s.text_of,
        core.load_json(s.identity),
        s.items,
        law,
        s.seed,
        prefix,
        domains=domain,
    )
    core.write_json(tasks, rows)
    typer.echo(f"{len({r['batch'] for r in rows})} batches, {len(rows)} tasks")


@app.command("check-screening")
def check_screening(
    ctx: typer.Context,
    answers: Answers,
    tasks: Tasks,
    wave: int = 1,
    second: Annotated[bool, typer.Option(help="Write screening_2.jsonl.")] = False,
    screener: str = "claude-sonnet-5-5",
    name: Annotated[str, typer.Option(help="Other output file (deviation 12).")] = "",
) -> None:
    """Check the screening lines, write the file of the wave (or screening_2.jsonl), lock it."""
    s = _setup(ctx)
    name = name or ("screening_2.jsonl" if second else batches.wave_file(wave))
    rejects = batches.check_screening(
        _lines(answers), core.load_json(tasks), s.items, screener, s.run_dir / name
    )
    core.lock(s.run_dir, name)
    _rejects(s, name, rejects)


@app.command("merge-screening")
def merge_screening(ctx: typer.Context) -> None:
    """Join the locked wave files into screening.jsonl and lock it."""
    s = _setup(ctx)
    rows = batches.merge_screening(s.run_dir)
    typer.echo(
        f"screening.jsonl: {len(rows)} lines, lock {core.lock(s.run_dir, 'screening.jsonl')[:12]}"
    )


@app.command("screening-disagreement")
def screening_disagreement(ctx: typer.Context) -> None:
    """Compare screening.jsonl with screening_2.jsonl and write screening_disagreement.json."""
    s = _setup(ctx)
    for name in ("screening.jsonl", "screening_2.jsonl"):
        core.check_lock(s.run_dir, name)
    report = batches.disagreement(
        core.read_jsonl(s.run_dir / "screening.jsonl"),
        core.read_jsonl(s.run_dir / "screening_2.jsonl"),
        core.read_jsonl(s.run_dir / "passages.jsonl"),
        s.items,
        s.seed,
    )
    core.write_json(s.run_dir / "screening_disagreement.json", report)
    typer.echo(
        core.canonical_json({"total": report["groups"].get("total"), "flagged": report["flagged"]})
    )


# --- full second screening and tie-break (deviation 12) ------------------------------------


@app.command("full-second-pairs")
def full_second_pairs(
    ctx: typer.Context,
    pairs: Annotated[Path, typer.Option(help="Output file of the pairs.")],
    stream: Annotated[list[str], typer.Option(help="Stream to screen a second time.")],
) -> None:
    """Choose the pairs of these streams that have no second line yet."""
    s = _setup(ctx)
    for name in ("screening.jsonl", "screening_2.jsonl"):
        core.check_lock(s.run_dir, name)
    stream_of = {d["doc_id"]: d["stream"] for d in selection.load_documents(s.run_dir, True)}
    chosen = batches.full_second_pairs(
        core.read_jsonl(s.run_dir / "screening.jsonl"),
        core.read_jsonl(s.run_dir / "screening_2.jsonl"),
        list(core.read_jsonl(s.run_dir / "passages.jsonl")),
        stream_of,
        stream,
        s.seed,
    )
    core.write_json(pairs, [list(p) for p in chosen])
    typer.echo(f"{len(chosen)} pairs")


def _second_rows(s: Setup) -> list[dict[str, Any]]:
    """Return the lines of the second screening and of the full second screening."""
    names = ["screening_2.jsonl", "screening_2_full.jsonl"]
    for name in names:
        core.check_lock(s.run_dir, name)
    return [r for name in names for r in core.read_jsonl(s.run_dir / name)]


@app.command("tiebreak-pairs")
def tiebreak_pairs(
    ctx: typer.Context,
    pairs: Annotated[Path, typer.Option(help="Output file of the pairs.")],
) -> None:
    """Choose the pairs where the first and the second screener disagree."""
    s = _setup(ctx)
    core.check_lock(s.run_dir, "screening.jsonl")
    chosen = batches.tiebreak_pairs(
        core.read_jsonl(s.run_dir / "screening.jsonl"),
        _second_rows(s),
        list(core.read_jsonl(s.run_dir / "passages.jsonl")),
        s.seed,
    )
    core.write_json(pairs, [list(p) for p in chosen])
    typer.echo(f"{len(chosen)} pairs")


@app.command("resolve-screening")
def resolve_screening(ctx: typer.Context) -> None:
    """Write screening_resolved.jsonl (locked): the majority of three screeners decides."""
    s = _setup(ctx)
    for name in ("screening.jsonl", "screening_3.jsonl"):
        core.check_lock(s.run_dir, name)
    rows, report = batches.resolve_screening(
        core.read_jsonl(s.run_dir / "screening.jsonl"),
        _second_rows(s),
        core.read_jsonl(s.run_dir / "screening_3.jsonl"),
    )
    core.write_jsonl(s.run_dir / core.SCREENING_RESOLVED, rows)
    core.write_json(s.run_dir / "screening_resolution.json", report)
    digest = core.lock(s.run_dir, core.SCREENING_RESOLVED)[:12]
    typer.echo(f"{core.SCREENING_RESOLVED}: lock {digest} {core.canonical_json(report)}")


# --- live queries (section 3.3) --------------------------------------------------------------


@app.command("live-queries")
def live_queries(ctx: typer.Context) -> None:
    """Find the weak cells and write live_queries.json (the exact queries), locked."""
    s = _setup(ctx)
    core.check_lock(s.run_dir, core.final_screening(s.run_dir))
    by_cell: dict[str, list[dict[str, Any]]] = {}
    for st in _statements(s, before_live=True):
        by_cell.setdefault(st["cell"], []).append(st)
    ids = [c["id"] for c in s.people(None)]
    weak = find.weak_cells(s.items, ids, by_cell, s.t0.astimezone(core.PARIS).date())
    rows = batches.live_queries(weak, core.load_json(s.frame), s.items)
    core.write_json(s.run_dir / "live_queries.json", rows)
    core.lock(s.run_dir, "live_queries.json")
    typer.echo(f"{len(weak)} weak cells, {len(rows)} queries")


@app.command("check-live-queries")
def check_live_queries(
    ctx: typer.Context,
    lines: Annotated[Path, typer.Option(help="The queries lines of the live searcher.")],
) -> None:
    """Check the queries of the live searcher and write queries_search.jsonl (locked)."""
    s = _setup(ctx)
    core.check_lock(s.run_dir, "live_queries.json")
    rejects = batches.check_live_queries(
        list(core.read_jsonl(lines)),
        core.load_json(s.run_dir / "live_queries.json"),
        s.run_dir / "queries_search.jsonl",
    )
    core.lock(s.run_dir, "queries_search.jsonl")
    _rejects(s, "queries_search", rejects)


# --- selection, gates and packets ------------------------------------------------------------


def _statements(s: Setup, before_live: bool = False) -> list[dict[str, Any]]:
    starts = selection.candidacy_starts(core.load_json(s.leaders))
    return selection.load_statements(s.run_dir, s.seed, starts, s.codebook, before_live=before_live)


@app.command("select")
def select(ctx: typer.Context, domain: Domains = None) -> None:
    """Show the selection before the gates. It writes no file: use ``gates`` for the files."""
    s = _setup(ctx)
    rows = selection.select(_statements(s), s.seed, {}, domain)
    typer.echo(f"{sum(r['selected'] for r in rows)} selected of {len(rows)} statements")


@app.command("gates")
def run_gates(
    ctx: typer.Context,
    today: Annotated[str, typer.Option(help="Day of the checks.")] = "",
    domain: Domains = None,
) -> None:
    """Check the selected statements (G1 to G9), select again, write and lock both files."""
    s = _setup(ctx)
    identity, t0, polite = core.load_json(s.identity), s.t0, _fetch()

    def fetch(url: str) -> tuple[int, bytes]:
        got = polite(url)
        return got.status, got.body

    def check(st: dict[str, Any]) -> list[dict[str, Any]]:
        return gates.check_statement(
            st,
            text_dir=s.run_dir / "text",
            t0=t0,
            mask=lambda text, cand: mask.mask_text(text, cand, identity),
            leaks=lambda text: mask.masked_leaks(text, identity),
            fetch=fetch,
            today=today or date.today().isoformat(),
        )

    rows, checks, _ = selection.select_with_gates(_statements(s), s.seed, check, domain)
    typer.echo(f"selection.jsonl: {len(rows)} rows, lock {s.write('selection.jsonl', rows)}")
    typer.echo(f"gates.jsonl: {len(checks)} rows, lock {s.write('gates.jsonl', checks)}")


@app.command("video-tasks")
def video_tasks(ctx: typer.Context) -> None:
    """Write video_tasks.jsonl (locked): the video quotes that passed the gates."""
    s = _setup(ctx)
    rows = video.video_tasks(s.run_dir, _statements(s))
    typer.echo(f"video_tasks.jsonl: {len(rows)} tasks, {len({r['clip'] for r in rows})} clips")


def _vertex() -> dict[str, Any]:
    """Return the real network functions of ``video.ask_vertex``. A test replaces them."""
    return {}


@app.command("video-ask")
def video_ask(
    ctx: typer.Context,
    limit_usd: Annotated[float, typer.Option(help="Stop at this cost count (20 or less).")],
    max_clips: Annotated[int | None, typer.Option("--max", help="Most clips to send.")] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Accept the cost of Vertex AI.")] = False,
) -> None:
    """Send the clips to gemini-3.8-flash on Vertex AI. This costs money: give --yes."""
    if not yes:
        raise typer.BadParameter("this step costs money: give --yes")
    if limit_usd > video.MAX_LIMIT_USD:
        raise typer.BadParameter(f"--limit-usd must be {video.MAX_LIMIT_USD:g} or less")
    s = _setup(ctx)
    result = video.ask_vertex(s.run_dir, limit_usd, max_clips, log=typer.echo, **_vertex())
    typer.echo(core.canonical_json(result))


@app.command("video-check")
def video_check(ctx: typer.Context) -> None:
    """Judge the stored answers and write video_checks.jsonl (locked)."""
    s = _setup(ctx)
    rows = video.check_videos(s.run_dir, s.frame, s.identity)
    kinds = sorted({r["reason"] for r in rows})
    counts = {k: sum(r["reason"] == k for r in rows) for k in kinds}
    typer.echo(f"video_checks.jsonl: {len(rows)} rows {core.canonical_json(counts)}")


def _packets(s: Setup, run_data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    identity = core.load_json(s.identity)
    return coding.build_packets(
        run_data["packets"],
        run_data["items"],
        s.seed,
        s.t0,
        lambda text, cand: mask.mask_text(text, cand, identity),
    )


@app.command()
def packets(ctx: typer.Context, domain: Domains = None) -> None:
    """Write packet_index.jsonl (locked) and the masked packets/ of the locked selection."""
    s = _setup(ctx)
    for name in ("selection.jsonl", "gates.jsonl", "video_checks.jsonl"):
        core.check_lock(s.run_dir, name)
    items = {i["id"]: i for i in s.items if not domain or i["domain"] in domain}
    gate_rows = list(core.read_jsonl(s.run_dir / "gates.jsonl"))
    statements = [
        st for st in selection.apply_overrides(_statements(s), gate_rows) if st["item_id"] in items
    ]
    statements = video.verified_only(statements, core.read_jsonl(s.run_dir / "video_checks.jsonl"))
    cells = coding.packet_statements(
        statements, core.read_jsonl(s.run_dir / "selection.jsonl"), s.seed
    )
    coding.write_packet_index(s.run_dir, cells, s.seed)
    built = _packets(s, {"packets": cells, "items": items})
    coding.write_packets(s.run_dir, built)
    typer.echo(f"{len(built)} packets")


def _load(s: Setup, names: Iterable[str], domain: list[str] | None) -> dict[str, Any]:
    return evidence.load_run(s.run_dir, names, domain, **s.paths)


PRE_CODING = tuple(n for n in evidence.CODING_INPUTS if not n.startswith("coding_"))


@app.command("coder-batches")
def coder_batches(
    ctx: typer.Context,
    out_dir: OutDir,
    coder: Annotated[str, typer.Option(help="A or B.")],
    domain: Domains = None,
) -> None:
    """Write the folders of one coder."""
    s = _setup(ctx)
    built = _packets(s, _load(s, PRE_CODING, domain))
    folders = coding.build_coder_batches(built, s.seed, coder.upper(), out_dir)
    typer.echo(f"{len(folders)} batches, {len(built)} packets")


@app.command("check-coding")
def check_coding(
    ctx: typer.Context,
    answers: Answers,
    coder: Annotated[str, typer.Option(help="a or b.")],
    name: Annotated[str, typer.Option(help="Name of the coder in the file.")] = "",
    domain: Domains = None,
) -> None:
    """Check the answers of one coder, write coding_a.jsonl or coding_b.jsonl and lock it."""
    s = _setup(ctx)
    built = _packets(s, _load(s, PRE_CODING, domain))
    label = name or f"coder-{coder.lower()}"
    core_hash = coding.check_coding(
        s.run_dir, f"coding_{coder.lower()}.jsonl", _lines(answers), built, label
    )
    typer.echo(f"coding_{coder.lower()}.jsonl: lock {core_hash[:12]}")


def _cases(s: Setup, domain: list[str] | None) -> tuple[Any, ...]:
    run_data = _load(s, evidence.CODING_INPUTS, domain)
    built = _packets(s, run_data)
    results = {"A": {}, "B": {}}
    for cell, c in evidence.coder_cells(run_data).items():
        results["A"][cell], results["B"][cell] = c["a"], c["b"]
    cases = coding.adjudication_cases(built, results["A"], results["B"])
    return run_data, built, results, cases


@app.command("adjudication-batch")
def adjudication_batch(ctx: typer.Context, out_dir: OutDir, domain: Domains = None) -> None:
    """Write the folder of the adjudicator for the differences between the coders."""
    s = _setup(ctx)
    run_data, built, results, cases = _cases(s, domain)
    if cases:
        rows = {"A": run_data["coding_a"], "B": run_data["coding_b"]}
        coding.build_adjudication(cases, built, results, rows, s.seed, out_dir)
    typer.echo(f"{len(cases)} cases")


@app.command("check-adjudication")
def check_adjudication(
    ctx: typer.Context,
    answers: AnswersOpt = None,
    adjudicator: str = "claude-opus-5-5",
    domain: Domains = None,
) -> None:
    """Check the decisions, write adjudication.jsonl (locked, also without a case)."""
    s = _setup(ctx)
    cases = _cases(s, domain)[3]
    lines = _lines(answers) if answers else []
    digest = coding.check_adjudication(s.run_dir, lines, cases, adjudicator)
    typer.echo(f"adjudication.jsonl: {len(cases)} cases, lock {digest[:12]}")


# --- values, agreement and evidence ----------------------------------------------------------


@app.command()
def values(ctx: typer.Context, domain: Domains = None) -> None:
    """Compute the value of each cell from the locked files and print the counts."""
    s = _setup(ctx)
    cells = evidence.evidence_cells(_load(s, evidence.REPLAY_INPUTS, domain))
    kinds: dict[str, int] = {}
    for c in cells:
        key = "value" if c["value"] is not None else str(c["null_type"])
        kinds[key] = kinds.get(key, 0) + 1
    typer.echo(core.canonical_json({"cells": len(cells), **dict(sorted(kinds.items()))}))


@app.command("agreement")
def run_agreement(ctx: typer.Context, domain: Domains = None) -> None:
    """Compute the agreement of the two coders and write agreement.json."""
    s = _setup(ctx)
    report = evidence.write_agreement(s.run_dir, domain, **s.paths)
    typer.echo(core.canonical_json({k: report[k] for k in ("n_cells", "kappa", "alpha", "gate")}))


@app.command("evidence")
def run_evidence(ctx: typer.Context, domain: Domains = None) -> None:
    """Write evidence.json and lock it, or check it against the lock."""
    s = _setup(ctx)
    typer.echo(f"evidence.json: sha256 {evidence.write_evidence(s.run_dir, domain, **s.paths)}")


@app.command("reports")
def reports(
    ctx: typer.Context,
    old: Annotated[Path, typer.Option(help="JSON: cell -> old value or null.")],
    domain: Domains = None,
) -> None:
    """Write comparison.jsonl, owner_list.json and bias.json after the lock of evidence.json."""
    s = _setup(ctx)
    hashes = evidence.write_reports(s.run_dir, core.load_json(old), domain, **s.paths)
    for name, digest in sorted(hashes.items()):
        typer.echo(f"{name}: sha256 {digest[:12]}")


@app.command()
def replay(ctx: typer.Context, domain: Domains = None) -> None:
    """Compute evidence.json twice from the locked files. Exit 1 if the bytes differ."""
    s = _setup(ctx)
    try:
        first = evidence.replay(s.run_dir, domain, **s.paths)
        second = evidence.replay(s.run_dir, domain, **s.paths)
        locked = s.run_dir / "evidence.json"
        if locked.exists():
            core.check_lock(s.run_dir, "evidence.json")
            if locked.read_bytes() != first:
                raise ValueError("the replay differs from the locked evidence.json")
    except (ValueError, OSError, KeyError) as error:
        typer.echo(f"replay FAILED: {error}")
        raise typer.Exit(1) from error
    typer.echo(f"evidence.json: sha256 {core.sha256_text(first.decode())}")
    if first != second:
        typer.echo("replay FAILED: two runs give other bytes")
        raise typer.Exit(1)


# --- batches of the Anthropic API ------------------------------------------------------------


@contextmanager
def _api_errors() -> Iterator[None]:
    """Print the type and the message of an API error. Never print a traceback with locals."""
    try:
        yield
    except Exception as error:  # noqa: BLE001 - the SDK raises many types
        typer.echo(f"{type(error).__name__}: {error}")
        raise typer.Exit(1) from None


@app.command("batch-requests")
def batch_requests(
    folders: Annotated[Path, typer.Option(help="Folder with the agent folders.")],
    requests: Requests,
    model: str = "claude-sonnet-5-5",
) -> None:
    """Write the requests of all agent folders in a folder (no API call)."""
    names = sorted(p for p in folders.iterdir() if (p / "INSTRUCTION.md").is_file())
    typer.echo(f"{len(names)} requests, sha256 {batch.write_requests(names, model, requests)}")


@app.command("batch-count")
def batch_count(requests: Requests) -> None:
    """Count the input tokens with the free endpoint and print the price of the input."""
    model = next(core.read_jsonl(requests))["params"]["model"]
    with _api_errors():
        total = sum(batch.count_tokens(requests).values())
    typer.echo(f"input tokens {total}, input price {batch.estimate_usd(model, total, 0):.4f} USD")


@app.command("batch-submit")
def batch_submit(
    requests: Requests,
    yes: Annotated[bool, typer.Option("--yes", help="Confirm: the batch costs money.")] = False,
) -> None:
    """Send the requests as one batch. This costs money, so it needs --yes."""
    if not yes:
        typer.echo("The batch costs money. Run batch-count first, then add --yes.")
        raise typer.Exit(2)
    with _api_errors():
        typer.echo(f"batch {batch.submit(requests)}")


@app.command("batch-collect")
def batch_collect(requests: Requests, answers: Answers) -> None:
    """Wait for the batch and write the answers. Print the numbers and the price."""
    with _api_errors():
        typer.echo(core.canonical_json(batch.collect(requests, answers)))
