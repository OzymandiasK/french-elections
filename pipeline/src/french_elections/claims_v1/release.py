"""Part B release steps: archives, video tasks and the merge into ``processed/claims.json``.

The steps run after ``fe-pipeline blind relink``. They do not change a score:

1. ``archive_rows`` gives each relinked claim gate G6 (a Wayback address; a failure stores
   ``null`` and the reason, as in protocol section 10) and gate G5 (the page answers today,
   or a working archive address).
2. ``video_task_rows`` writes one G11 task for each claim with a YouTube source. G11 is the
   check that ``gemini-3.8-flash`` on Vertex AI hears the candidate say the quoted words.
3. ``merge_claims`` adds the relinked claims to ``processed/claims.json``. It refuses a claim
   that fails G5, a YouTube claim without a verified G11 row, and a duplicate id or blind id.
   It gives each French text field the project typography (``gates.public_text``: narrow
   no-break spaces and guillemets), as part A does for its quotes. No word changes.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from french_elections.retrieval import core, gates, video
from french_elections.retrieval.freeze import TranscriptSegment
from french_elections.schemas import Claim

Row = dict[str, Any]

ARCHIVES = "archives_004.jsonl"
PART_A_G6 = "part A G6"
NEW_G6 = "G6 lookup"


def relinked_records(paths: Sequence[Path]) -> list[tuple[str, Row]]:
    """Return ``(batch_id, record)`` pairs from relinked files named ``claims_<batch>.json``."""
    pairs: list[tuple[str, Row]] = []
    for path in paths:
        batch = path.stem.removeprefix("claims_")
        for record in core.load_json(path)["records"]:
            pairs.append((batch, record))
    return pairs


def _page(url: str) -> str:
    return url.split("#", 1)[0]


def part_a_archives(run_dir: Path) -> dict[str, Row]:
    """Map each page address to the passing G6 result of part A (address and check day)."""
    docs = {r["doc_id"]: r for r in core.read_jsonl(run_dir / "documents.jsonl")}
    passages = {
        r["passage_id"]: r["doc_id"] for r in core.read_jsonl(run_dir / "passages_union.jsonl")
    }
    known: dict[str, Row] = {}
    for row in core.read_jsonl(run_dir / "gates.jsonl"):
        if row["gate"] != "G6" or not row["pass"]:
            continue
        doc = docs.get(passages.get(row["statement_id"].split("|", 1)[0], ""))
        if doc:
            known[_page(doc["url"])] = {"archive": row["detail"], "day": row["checked_on"]}
    return known


def archive_rows(
    run_dir: Path, relinked: Sequence[Path], fetch: gates.Fetch, today: str
) -> list[Row]:
    """Write ``relink/archives_004.jsonl`` (locked): G6 and G5 for each relinked claim.

    A page that part A already archived keeps that address. The other pages get a new G6
    lookup. G5 then checks that the page answers today, or that the archive works.
    """
    known = part_a_archives(run_dir)
    rows = []
    for batch, record in relinked_records(relinked):
        page = _page(record["source_url"])
        if page in known:
            ok, detail = True, known[page]["archive"]
            source = f"{PART_A_G6} ({known[page]['day']})"
        else:
            ok, detail = gates.g6_archive(page, fetch)
            source = f"{NEW_G6} ({today})"
        live, live_detail = gates.g5_live(page, fetch, detail if ok else None)
        rows.append(
            {
                "batch": batch,
                "id": record["id"],
                "source_url": record["source_url"],
                "g6_pass": ok,
                "archive": detail if ok else None,
                "g6_detail": detail,
                "g6_source": source,
                "g5_pass": live,
                "g5_detail": live_detail,
            }
        )
    out = run_dir / "relink"
    out.mkdir(exist_ok=True)
    core.write_jsonl(out / ARCHIVES, rows)
    core.lock(out, ARCHIVES)
    return rows


def video_task_rows(run_dir: Path, relinked: Sequence[Path], out_dir: Path) -> list[Row]:
    """Write ``<out_dir>/video_tasks.jsonl`` (locked) for the claims with a YouTube source.

    ``out_dir`` gets a byte copy of ``run.json``, so ``fe-pipeline retrieval --run-dir
    <out_dir> video-ask`` and ``video-check`` run there without a change to the main run.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    if not (out_dir / "run.json").exists():
        shutil.copyfile(run_dir / "run.json", out_dir / "run.json")
    docs = list(core.read_jsonl(run_dir / "documents.jsonl"))
    rows = []
    for _, record in relinked_records(relinked):
        vid = record.get("youtube_video_id")
        if not vid:
            continue
        matches = [d for d in docs if d.get("stream") == "V" and vid in d["url"]]
        if len(matches) != 1:
            raise ValueError(f"{record['id']}: {len(matches)} frozen videos for {vid}")
        raw = core.load_json(run_dir / "text" / f"{matches[0]['doc_id']}.json")
        segments = [TranscriptSegment(float(a), float(b), str(t)) for a, b, t in raw]
        times = gates.caption_times(record["verbatim_quote_fr"], segments)
        if times is None:
            raise ValueError(f"{record['id']}: the quote is not in the captions")
        t0, t1 = times
        start, end = max(0, int(t0) - video.LEAD), int(t1) + video.TAIL
        rows.append(
            {
                "statement_id": f"claim:{record['id']}",
                "passage_id": None,
                "candidate_id": record["candidate_id"],
                "item_id": None,
                "video_id": vid,
                "t0": t0,
                "t1": t1,
                "clip": f"{vid}-{start}-{end}",
                "display": gates.public_text(record["verbatim_quote_fr"]),
            }
        )
    rows.sort(key=lambda r: r["statement_id"])
    core.write_jsonl(out_dir / "video_tasks.jsonl", rows)
    core.lock(out_dir, "video_tasks.jsonl")
    return rows


def verified_clips(video_dir: Path) -> set[str]:
    path = video_dir / "video_checks.jsonl"
    if not path.exists():
        return set()
    core.check_lock(video_dir, "video_checks.jsonl")
    return {
        r["statement_id"].removeprefix("claim:")
        for r in core.read_jsonl(path)
        if r["verdict"] == "verified"
    }


def https_archive(address: str | None) -> str | None:
    """Return a Wayback address with ``https``, the form of the existing claims.

    The Wayback availability API answers with ``http://web.archive.org/...``. The capture is
    the same; only the scheme changes.
    """
    prefix = "http://web.archive.org/"
    if address and address.startswith(prefix):
        return "https://web.archive.org/" + address[len(prefix) :]
    return address


SKIP_CONTAINERS = frozenset({"youtube_verification_audit"})
SKIP_KEYS = frozenset({"matched_text_fr"})


def format_french_fields(value: Any) -> Any:
    """Return ``value`` with ``gates.public_text`` applied to each ``fr`` or ``*_fr`` string.

    The walk skips the caption audit fields that store raw caption text, as the
    typography check of ``validate-all`` does.
    """
    if isinstance(value, Mapping):
        out: Row = {}
        for key, child in value.items():
            if key in SKIP_CONTAINERS:
                out[key] = child
            elif isinstance(child, str) and (key == "fr" or key.endswith("_fr")):
                out[key] = child if key in SKIP_KEYS else gates.public_text(child)
            else:
                out[key] = format_french_fields(child)
        return out
    if isinstance(value, list):
        return [format_french_fields(child) for child in value]
    return value


def merge_claims(
    processed: Mapping[str, Any],
    relinked: Sequence[Path],
    archives: Iterable[Mapping[str, Any]],
    verified_videos: set[str],
    exported_at: str,
) -> Row:
    """Return ``processed`` with the relinked claims added at the end, in file order.

    Each new record gets ``archive_url`` from its G6 row (``null`` when G6 failed). The
    function refuses a record without an archive row, a record that fails G5, a YouTube
    record that is not in ``verified_videos``, and a duplicate ``id`` or ``blind_id``.
    Every record is checked with the ``Claim`` model.
    """
    by_id = {r["id"]: r for r in archives}
    old = list(processed["records"])
    ids = {r["id"] for r in old}
    blind_ids = {str(r["blind_id"]) for r in old}
    batches = list(processed.get("filters_applied", {}).get("batches_merged", []))
    new: list[Row] = []
    for batch, record in relinked_records(relinked):
        cid = record["id"]
        row = by_id.get(cid)
        if row is None:
            raise ValueError(f"{cid}: no archive row")
        if not row["g5_pass"]:
            raise ValueError(f"{cid}: G5 failed ({row['g5_detail']})")
        if record.get("youtube_video_id") and cid not in verified_videos:
            raise ValueError(f"{cid}: YouTube claim without a verified G11 check")
        if cid in ids or str(record["blind_id"]) in blind_ids:
            raise ValueError(f"{cid}: duplicate id or blind_id")
        ids.add(cid)
        blind_ids.add(str(record["blind_id"]))
        merged = format_french_fields({**record, "archive_url": https_archive(row["archive"])})
        Claim.model_validate(merged)
        new.append(merged)
        if batch not in batches:
            batches.append(batch)
    records = old + new
    filters = {**processed.get("filters_applied", {}), "batches_merged": batches}
    return {
        **processed,
        "exported_at": exported_at,
        "record_count": len(records),
        "filters_applied": filters,
        "records": records,
    }


# Outlet labels for the raw seed (the web site shows them under each claim).
PRESS_NAMES = {
    "bfmtv.com": "BFMTV",
    "publicsenat.fr": "Public Sénat",
    "valeursactuelles.com": "Valeurs actuelles",
    "lcp.fr": "LCP",
}
CHAMBER_LABELS = {
    "assemblee-nationale.fr": "Assemblée nationale, compte rendu des débats",
    "senat.fr": "Sénat, compte rendu des débats",
}
SEED_FIELDS = (
    "id",
    "candidate_id",
    "candidate_name",
    "party",
    "party_short",
    "domain",
    "source_type",
    "claim_type",
    "verbatim_quote_fr",
    "verbatim_quote_en",
    "source_url",
    "source_outlet",
    "archive_url",
    "youtube_video_id",
    "youtube_timestamp_seconds",
    "statement_date",
    "neutral_proposition",
)


def source_document(record: Mapping[str, Any], docs: Sequence[Mapping[str, Any]]) -> Row:
    """Return the frozen document of a claim: same page address, or the same video."""
    vid = record.get("youtube_video_id")
    if vid:
        found = [d for d in docs if d.get("stream") == "V" and vid in d["url"]]
    else:
        page = _page(record["source_url"])
        found = [d for d in docs if _page(d["url"]) == page]
    if not found:
        raise ValueError(f"{record['id']}: no frozen document for {record['source_url']}")
    return dict(found[0])


def outlet_label(doc: Mapping[str, Any]) -> str:
    """Return the outlet label of a frozen document, by stream (fixed rules, no model)."""
    stream, outlet = doc["stream"], str(doc["outlet"])
    if stream == "V":
        return f"{outlet} (YouTube)"
    if stream == "P":
        return f"{CHAMBER_LABELS.get(outlet, outlet)} ({outlet})"
    if stream == "W":
        return f"{PRESS_NAMES.get(outlet, outlet)} ({outlet})"
    return f"Site de campagne ({outlet})"


def seed_payload(
    records: Sequence[Mapping[str, Any]],
    docs: Sequence[Mapping[str, Any]],
    people: Mapping[str, Mapping[str, str]],
    as_of: str,
) -> Row:
    """Return the raw seed of Batch 004: the Batch 002 seed format, with outlet labels.

    ``people`` maps a candidate id to ``candidate_name``, ``party`` and ``party_short`` (from
    the seeds of Batches 001 and 002).
    """
    claims = []
    for record in records:
        person = people[record["candidate_id"]]
        row = {**record, **person, "source_outlet": outlet_label(source_document(record, docs))}
        claims.append({key: row.get(key) for key in SEED_FIELDS})
    by = lambda key: dict(sorted(Counter(c[key] for c in claims).items()))  # noqa: E731
    metadata = {
        "schema_version": "0.2.0",
        "dataset": "Retrieval protocol v1, part B claims seed (Batch 004)",
        "as_of_date": as_of,
        "methodology_refs": ["D06", "D09", "D12", "D13", "D34", "D37"],
        "total_claims": len(claims),
        "claims_by_candidate": by("candidate_id"),
        "claims_by_domain": by("domain"),
        "claims_by_type": by("claim_type"),
        "claims_by_source_type": by("source_type"),
        "outlet_rule": (
            "Fixed rules from the frozen document: V channel (YouTube); P chamber report;"
            " W press name; O campaign site (host)."
        ),
    }
    return {"metadata": metadata, "claims": claims}


def write_merged(path: Path, payload: Mapping[str, Any]) -> None:
    """Write the merged claims file with the same layout as the existing file."""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
