"""Select and lock the candidate claims pool for Batch 004 (protocol section 11.1).

This module filters accepted S1 and S2 extracts marked ``fact=yes`` and ``testable=yes``,
removes exact and near-duplicate quotes, checks Part A verification gates, and selects
at most one claim per candidate and policy domain (up to 96 total).
"""

from __future__ import annotations

import difflib
import json
import math
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final
from urllib.parse import parse_qs, urlparse

from french_elections.claims_v1 import marks, propcheck, sampler
from french_elections.ingestion.youtube import TranscriptSegment, extract_youtube_video_id
from french_elections.retrieval import core, freeze, gates, mask, selection

MAX_CLAIMS_TOTAL: Final[int] = 96
NEAR_DUPLICATE_THRESHOLD: Final[float] = 0.80
ELIGIBLE_LEVELS: Final[tuple[str, str]] = ("S1", "S2")
DEFAULT_EXISTING_CLAIMS_PATH: Final[Path] = core.DATA_DIR / "processed" / "claims.json"
POOL_CHECKS_FILE: Final[str] = "claims_pool.checks.jsonl"

_TIME_RE: Final[re.Pattern[str]] = re.compile(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$")


def _default_fetch() -> gates.Fetch:
    """Return a lazy polite HTTP fetcher compatible with ``gates.Fetch``."""
    polite: freeze.PoliteFetcher | None = None

    def fetch(url: str) -> tuple[int, bytes]:
        nonlocal polite
        if polite is None:
            polite = freeze.PoliteFetcher()
        got = polite(url)
        return got.status, got.body

    return fetch


def _load_existing_claims(existing_path: Path | None) -> list[Mapping[str, Any]]:
    """Read the claim records of an existing claims JSON file (three layouts)."""
    if existing_path is None:
        return []
    if existing_path == DEFAULT_EXISTING_CLAIMS_PATH and not existing_path.exists():
        return []
    data = core.load_json(existing_path)
    if isinstance(data, list):
        claims = data
    elif isinstance(data, dict) and isinstance(data.get("claims"), list):
        claims = data["claims"]
    elif isinstance(data, dict) and isinstance(data.get("records"), list):
        # The export layout of ``data/processed/claims.json`` keeps the claims in ``records``.
        claims = data["records"]
    else:
        raise ValueError(f"unsupported claims JSON format in {existing_path}")
    return [c for c in claims if isinstance(c, Mapping)]


def _load_existing_quotes(existing_path: Path | None) -> list[str]:
    """Read and normalise existing ``verbatim_quote_fr`` texts for near-duplicate checks."""
    claims = _load_existing_claims(existing_path)
    quotes = []
    for claim in claims:
        quote = claim.get("verbatim_quote_fr") if isinstance(claim, Mapping) else None
        if isinstance(quote, str) and quote.strip():
            norm = core.normalise(quote)
            if norm:
                quotes.append(norm)
    return quotes


def _is_near_duplicate(norm_extract: str, existing_quotes: Iterable[str]) -> bool:
    """Return True if ``norm_extract`` matches any existing quote at >= 0.80 ratio."""
    for quote in existing_quotes:
        if difflib.SequenceMatcher(None, norm_extract, quote).ratio() >= NEAR_DUPLICATE_THRESHOLD:
            return True
    return False


def _existing_meaning_texts(claims: Iterable[Mapping[str, Any]]) -> list[tuple[str, str]]:
    """Return ``(claim id, French text)`` pairs for the duplicate-by-meaning check.

    Each claim gives its ``verbatim_quote_fr`` and its French neutral proposition.
    """
    texts: list[tuple[str, str]] = []
    for index, claim in enumerate(claims):
        claim_id = str(claim.get("id") or f"existing[{index}]")
        quote = claim.get("verbatim_quote_fr")
        if isinstance(quote, str) and quote.strip():
            texts.append((claim_id, quote))
        prop = claim.get("neutral_proposition")
        if isinstance(prop, Mapping) and isinstance(prop.get("fr"), str) and prop["fr"].strip():
            texts.append((claim_id, prop["fr"]))
    return texts


def _meaning_duplicate_of(
    extract: str, existing: Sequence[tuple[str, str]]
) -> dict[str, Any] | None:
    """Return the best duplicate-by-meaning match of ``extract`` (P1-1), else ``None``."""
    matches = propcheck.duplicates_against(extract, [text for _, text in existing], "fr")
    if not matches:
        return None
    index, match = max(matches, key=lambda m: (m[1].jaccard, -m[0]))
    return {
        "existing_id": existing[index][0],
        "jaccard": match.jaccard,
        "same_numbers": match.same_numbers,
    }


def _parse_url_time_seconds(url: str) -> int | None:
    """Parse ``t`` or ``start`` timestamp parameter in seconds from a video URL."""
    query = parse_qs(urlparse(url).query)
    raw = (query.get("t") or query.get("start") or [None])[0]
    if not raw:
        return None
    match = _TIME_RE.match(raw.strip().lower())
    if not match or not any(match.groups()):
        return None
    hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    return hours * 3600 + minutes * 60 + seconds


def _video_metadata(
    doc: Mapping[str, Any],
    extract: str,
    url: str,
    text_dir: Path,
) -> tuple[str | None, int | None]:
    """Return ``(video_id, video_time_seconds)`` for a video document, else ``(None, None)``."""
    video_id = doc.get("video_id")
    is_video = bool(video_id) or doc.get("stream") == "V" or doc.get("type") == "video"
    if not is_video:
        return None, None
    if not video_id:
        try:
            video_id = extract_youtube_video_id(url)
        except ValueError:
            video_id = None

    captions_path = text_dir / f"{doc['doc_id']}.json"
    if captions_path.exists():
        raw = json.loads(captions_path.read_text(encoding="utf-8"))
        segments = [TranscriptSegment(float(a), float(b), str(t)) for a, b, t in raw]
        window = gates.caption_window(extract, segments)
        if window is not None:
            return video_id, max(0, int(math.floor(window[0])))

    return video_id, _parse_url_time_seconds(url)


def _check_pool_locks(run_dir: Path) -> None:
    """Verify locks on all required Part A files and the final marks file."""
    required = (
        "run.json",
        marks.final_marks(run_dir),
        core.final_screening(run_dir),
        "passages.jsonl",
        "speakers.jsonl",
        "documents.jsonl",
    )
    for name in required:
        core.check_lock(run_dir, name)
    if (run_dir / "gates.jsonl").exists():
        core.check_lock(run_dir, "gates.jsonl")
    if (run_dir / "documents_live.jsonl").exists():
        core.check_lock(run_dir, "documents_live.jsonl")


def _load_marked_candidates(
    run_dir: Path, seed: str, domain_of: Mapping[str, str]
) -> list[dict[str, Any]]:
    """Join locked run files and keep S1/S2 extracts marked ``fact=yes`` and ``testable=yes``."""
    raw_docs = (
        selection.load_documents(run_dir)
        if (run_dir / "documents_live.jsonl").exists()
        else list(core.read_jsonl(run_dir / "documents.jsonl"))
    )
    docs = {d["doc_id"]: d for d in raw_docs}
    passages = {p["passage_id"]: p for p in core.read_jsonl(run_dir / "passages.jsonl")}
    by_passage_mask = {mask.mask_key(seed, pid): p for pid, p in passages.items()}
    speakers = {s["passage_id"]: s for s in core.read_jsonl(run_dir / "speakers.jsonl")}
    mark_rows = {r["mask_key"]: r for r in core.read_jsonl(run_dir / marks.final_marks(run_dir))}
    screening = core.final_screening(run_dir)

    candidates: list[dict[str, Any]] = []
    for row in core.read_jsonl(run_dir / screening):
        if row.get("code") != "OK":
            continue
        passage = by_passage_mask.get(row["mask_key"])
        if passage is None:
            raise ValueError(f"unknown passage mask_key in {screening}: {row['mask_key']}")
        pid = passage["passage_id"]
        speaker = speakers.get(pid, {})
        if speaker.get("code", "OK") != "OK" or speaker.get("level") not in ELIGIBLE_LEVELS:
            continue
        statement_id = f"{pid}|{row['item_id']}"
        mark = mark_rows.get(mask.mask_key(seed, statement_id))
        if not mark or mark.get("fact") != "yes" or mark.get("testable") != "yes":
            continue
        doc = docs[passage["doc_id"]]
        candidates.append(
            {
                "statement_id": statement_id,
                "passage_id": pid,
                "item_id": row["item_id"],
                "candidate_id": passage["candidate_id"],
                "domain": domain_of[row["item_id"]],
                "doc_id": doc["doc_id"],
                "url": doc["url"],
                "date": doc.get("date"),
                "date_basis": doc.get("date_basis"),
                "level": speaker["level"],
                "proof": speaker.get("proof"),
                "extract": row["extract"],
                "stream": doc["stream"],
                "video_id": doc.get("video_id"),
                "doc": doc,
            }
        )
    return candidates


def build_pool(
    run_dir: Path,
    *,
    existing_path: Path | None = DEFAULT_EXISTING_CLAIMS_PATH,
    codebook_path: Path = core.CODEBOOK_PATH,
    identity_path: Path = mask.IDENTITY_PATH,
    fetch: gates.Fetch | None = None,
    today: str | None = None,
    sampler_name: str = "batch004",
    meaning_dedup: bool = True,
) -> list[dict[str, Any]]:
    """Select up to 96 verified claims, write ``claims_pool.jsonl``, and lock it.

    Selection steps:
    1. Keep S1/S2 extracts marked ``fact == "yes"`` and ``testable == "yes"``.
    2. Remove exact normalised duplicates (keep first in seeded passage order).
    3. Remove near-duplicates (``SequenceMatcher >= 0.80``) against existing claims.
       With ``meaning_dedup``, also remove duplicates by meaning (P1-1) against the
       quotes and French propositions of the existing claims.
    4. Group by ``(candidate_id, domain)``. With ``sampler_name="batch004"`` (the batch
       004 rule), order groups by ``order_key(seed, key)``. With ``"stratified"`` (P2-10),
       order them round by round across candidates (``sampler.breadth_order``).
    5. In each group, order by ``order_key(seed, passage_id)`` (tie-break ``item_id``) and
       take the first extract that passes all verification gates.
    6. Keep at most 1 claim per group and 96 total, sorted by ``claim_key``.

    The step also writes and locks ``claims_pool.checks.jsonl``. It lists each removed
    duplicate by meaning, and each pool extract with normative wording (P1-2, the
    should/ought gate; a mark only, the rewrite step rejects).
    """
    if sampler_name not in sampler.SAMPLERS:
        raise ValueError(f"sampler must be one of {sampler.SAMPLERS}, got {sampler_name!r}")
    _check_pool_locks(run_dir)
    run = core.load_json(run_dir / "run.json")
    seed = str(run["seed"])
    t0 = datetime.fromisoformat(run["t0"])
    domain_of = {i["id"]: i["domain"] for i in core.load_json(codebook_path)["items"]}

    candidates = _load_marked_candidates(run_dir, seed, domain_of)
    candidates.sort(key=lambda r: (core.order_key(seed, r["passage_id"]), r["item_id"]))

    seen_texts: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in candidates:
        norm = core.normalise(row["extract"])
        if norm and norm not in seen_texts:
            seen_texts.add(norm)
            unique.append(row)

    existing_quotes = _load_existing_quotes(existing_path)
    filtered = [
        row
        for row in unique
        if not _is_near_duplicate(core.normalise(row["extract"]), existing_quotes)
    ]

    checks: list[dict[str, Any]] = []
    if meaning_dedup:
        existing_texts = _existing_meaning_texts(_load_existing_claims(existing_path))
        kept_rows = []
        for row in filtered:
            dup = _meaning_duplicate_of(row["extract"], existing_texts)
            if dup is None:
                kept_rows.append(row)
            else:
                checks.append(
                    {
                        "statement_id": row["statement_id"],
                        "check": "meaning_duplicate",
                        **dup,
                    }
                )
        filtered = kept_rows

    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in filtered:
        groups[(row["candidate_id"], row["domain"])].append(row)

    gates_path = run_dir / "gates.jsonl"
    existing_gate_rows = list(core.read_jsonl(gates_path)) if gates_path.exists() else []
    checked_in_file = {r["statement_id"] for r in existing_gate_rows}
    failed_in_file = selection.failed_gates(existing_gate_rows)
    g2_urls = {
        r["statement_id"]: r["detail"]
        for r in existing_gate_rows
        if r["gate"] == "G2" and r["pass"]
    }

    identity: mask.Identity | None = None
    active_fetch = fetch or _default_fetch()
    effective_today = today or t0.astimezone(core.PARIS).date().isoformat()
    text_dir = run_dir / "text"

    def evaluate(statement: dict[str, Any]) -> tuple[bool, dict[str, Any], str | None]:
        nonlocal identity
        sid = statement["statement_id"]
        if sid in checked_in_file:
            if sid in failed_in_file:
                return False, statement, None
            updated = selection.apply_overrides([statement], existing_gate_rows)[0]
            return True, updated, g2_urls.get(sid)
        if identity is None:
            identity = core.load_json(identity_path)
        new_rows = gates.check_statement(
            statement,
            text_dir=text_dir,
            t0=t0,
            mask=lambda text, cand: mask.mask_text(text, cand, identity),
            leaks=lambda text: mask.masked_leaks(text, identity),
            fetch=active_fetch,
            today=effective_today,
        )
        if selection.failed_gates(new_rows):
            return False, statement, None
        updated = selection.apply_overrides([statement], new_rows)[0]
        g2_detail = next((r["detail"] for r in new_rows if r["gate"] == "G2" and r["pass"]), None)
        return True, updated, g2_detail

    if sampler_name == "stratified":
        ordered_groups = [(key, groups[key]) for key in sampler.breadth_order(groups, seed)]
    else:
        ordered_groups = sorted(
            groups.items(),
            key=lambda kv: core.order_key(seed, f"{kv[0][0]}|{kv[0][1]}"),
        )

    pool_rows: list[dict[str, Any]] = []
    for (_, _), group in ordered_groups:
        if len(pool_rows) >= MAX_CLAIMS_TOTAL:
            break
        group.sort(key=lambda r: (core.order_key(seed, r["passage_id"]), r["item_id"]))
        # P1-2 (should/ought gate): an extract with normative wording cannot give a
        # testable claim, so take the first passing extract without it. A normative
        # extract stays only when the group has no other one (it is flagged below).
        chosen: tuple[dict[str, Any], str | None] | None = None
        fallback: tuple[dict[str, Any], str | None] | None = None
        for row in group:
            passed, resolved, g2_url = evaluate(row)
            if not passed:
                continue
            if propcheck.normative_hits(resolved["extract"], ""):
                fallback = fallback or (resolved, g2_url)
                continue
            chosen = (resolved, g2_url)
            break
        for resolved, g2_url in [chosen or fallback] if (chosen or fallback) else []:
            final_url = g2_url or resolved["url"]
            video_id, video_time_seconds = _video_metadata(
                resolved["doc"], resolved["extract"], final_url, text_dir
            )
            pool_rows.append(
                {
                    "claim_key": f"c-{core.order_key(seed, resolved['statement_id'])[:12]}",
                    "candidate_id": resolved["candidate_id"],
                    "domain": resolved["domain"],
                    "item_id": resolved["item_id"],
                    "passage_id": resolved["passage_id"],
                    "doc_id": resolved["doc_id"],
                    "url": final_url,
                    "date": resolved["date"],
                    "level": resolved["level"],
                    "extract": resolved["extract"],
                    "stream": resolved["stream"],
                    "video_id": video_id,
                    "video_time_seconds": video_time_seconds,
                }
            )

    pool_rows.sort(key=lambda r: r["claim_key"])
    core.write_jsonl(run_dir / "claims_pool.jsonl", pool_rows)
    core.lock(run_dir, "claims_pool.jsonl")

    for row in pool_rows:
        hits = propcheck.normative_hits(row["extract"], "")
        if hits:
            checks.append(
                {"claim_key": row["claim_key"], "check": "normative_wording", "hits": hits}
            )
    checks.sort(key=lambda r: (r["check"], r.get("claim_key") or r.get("statement_id")))
    core.write_jsonl(run_dir / POOL_CHECKS_FILE, checks)
    core.lock(run_dir, POOL_CHECKS_FILE)
    return pool_rows


__all__ = [
    "DEFAULT_EXISTING_CLAIMS_PATH",
    "POOL_CHECKS_FILE",
    "MAX_CLAIMS_TOTAL",
    "NEAR_DUPLICATE_THRESHOLD",
    "build_pool",
]
