"""Build raw claims JSON for ``blinding.create_blind_batch`` (protocol section 11.1).

Reads locked ``claims_pool.jsonl`` and locked ``propositions.jsonl``. Joins unmasked
quotes and source provenance with neutral bilingual propositions, sorted by ``claim_key``.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any, Final

from french_elections.blinding import find_identity_leaks
from french_elections.retrieval import core
from french_elections.schemas import ClaimSourceType, ClaimType, PolicyDomain

DEFAULT_BATCH_ID: Final[str] = "batch-004"
COST_TEST_SIZE: Final[int] = 12
PARTS: Final[tuple[str, ...]] = ("all", "a", "b", "sample")
SAMPLE_FILE: Final[str] = "sample.jsonl"


def cost_test_keys(claim_keys: list[str], seed: str, size: int = COST_TEST_SIZE) -> list[str]:
    """Return the claim keys of the cost test (deviation 25): the first ``size`` keys in the
    seeded order with the label ``cost-test``. Both blind scorers score the same keys."""
    labels = {f"cost-test:{key}": key for key in claim_keys}
    return sorted(labels[x] for x in core.seeded_order(seed, labels)[:size])


def source_type_for(stream: str, level: str = "S1") -> str:
    """Map a retrieval stream and speaker level to a ``ClaimSourceType`` value."""
    if stream == "P":
        return ClaimSourceType.PARLIAMENTARY_RECORD.value
    if stream == "O":
        if level == "S3":
            return ClaimSourceType.PARTY_PLATFORM.value
        return ClaimSourceType.OFFICIAL_PROGRAM.value
    if stream in ("V", "W", "L"):
        return ClaimSourceType.PUBLIC_STATEMENT.value
    raise ValueError(f"Unknown stream: {stream!r}")


def _require_text(row: Mapping[str, Any], field: str, claim_key: str) -> str:
    value = row.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing or empty {field!r} for {claim_key}")
    return value.strip()


def _video_fields(row: Mapping[str, Any], claim_key: str) -> tuple[str | None, int | None]:
    stream = row.get("stream")
    raw_video_id = row.get("video_id")
    raw_ts = row.get("video_time_seconds")
    if stream != "V" and raw_video_id is None:
        return None, None

    if raw_video_id is None:
        return None, None
    if not isinstance(raw_video_id, str) or not raw_video_id.strip():
        raise ValueError(f"Invalid video_id for {claim_key}: {raw_video_id!r}")
    video_id = raw_video_id.strip()

    if raw_ts is None:
        return video_id, None
    if isinstance(raw_ts, bool) or not isinstance(raw_ts, int) or raw_ts < 0:
        raise ValueError(f"Invalid video_time_seconds for {claim_key}: {raw_ts!r}")
    return video_id, raw_ts


def build_raw_claims(
    run_dir: Path,
    out_path: Path,
    *,
    batch_id: str = DEFAULT_BATCH_ID,
    part: str = "all",
) -> list[dict[str, Any]]:
    """Build sorted raw claims from locked pool and propositions, and write ``out_path``.

    ``part`` is ``all``, ``a`` (the 12 claims of the cost test, deviation 25), ``b``
    (the other claims) or ``sample`` (the claims of the locked ``sample.jsonl`` that
    ``claims sample`` writes, P2-10: the stratified sample for future batches).

    Checks locks on ``claims_pool.jsonl`` and ``propositions.jsonl``. Produces records
    matching the input contract of ``blinding.create_blind_batch``.
    """
    clean_batch_id = batch_id.strip()
    if not clean_batch_id:
        raise ValueError("batch_id must be non-empty")

    core.check_lock(run_dir, "claims_pool.jsonl")
    core.check_lock(run_dir, "propositions.jsonl")

    pool = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "claims_pool.jsonl")}
    propositions = sorted(
        core.read_jsonl(run_dir / "propositions.jsonl"),
        key=lambda row: str(row["claim_key"]),
    )

    if part not in PARTS:
        raise ValueError(f"part must be one of {PARTS}, got {part!r}")
    if part == "sample":
        core.check_lock(run_dir, SAMPLE_FILE)
        sampled = {str(r["claim_key"]) for r in core.read_jsonl(run_dir / SAMPLE_FILE)}
        propositions = [p for p in propositions if p["claim_key"] in sampled]
    elif part != "all":
        core.check_lock(run_dir, "run.json")
        seed = str(core.load_json(run_dir / "run.json")["seed"])
        test = set(cost_test_keys([str(p["claim_key"]) for p in propositions], seed))
        propositions = [p for p in propositions if (p["claim_key"] in test) == (part == "a")]

    raw_claims: list[dict[str, Any]] = []
    for prop in propositions:
        claim_key = _require_text(prop, "claim_key", "<unknown>")
        if claim_key not in pool:
            raise ValueError(f"Unknown claim_key in propositions.jsonl: {claim_key}")
        row = pool[claim_key]

        candidate_id = _require_text(row, "candidate_id", claim_key)
        domain = PolicyDomain(_require_text(row, "domain", claim_key))
        stream = _require_text(row, "stream", claim_key)
        level = str(row.get("level") or "S1").strip()
        source_type = source_type_for(stream, level)

        claim_type = ClaimType(_require_text(prop, "claim_type", claim_key))
        if claim_type == ClaimType.NORMATIVE_VALUE:
            raise ValueError(f"Normative claim {claim_key} cannot enter raw batch")

        prop_fr = _require_text(prop, "proposition_fr", claim_key)
        prop_en = _require_text(prop, "proposition_en", claim_key)
        leaks = find_identity_leaks(prop_fr, [candidate_id]) + find_identity_leaks(
            prop_en, [candidate_id]
        )
        if leaks:
            raise ValueError(f"Identity leak in proposition for {claim_key}: {sorted(set(leaks))}")

        verbatim_fr = _require_text(row, "extract", claim_key)
        verbatim_en = _require_text(prop, "quote_en", claim_key)
        source_url = _require_text(row, "url", claim_key)
        raw_date = _require_text(row, "date", claim_key)
        statement_date = date.fromisoformat(raw_date).isoformat()

        archive_raw = row.get("archive_url")
        archive_url = (
            str(archive_raw).strip()
            if isinstance(archive_raw, str) and archive_raw.strip()
            else None
        )
        video_id, video_ts = _video_fields(row, claim_key)

        raw_claims.append(
            {
                "id": f"{clean_batch_id}-{claim_key}",
                "claim_key": claim_key,
                "candidate_id": candidate_id,
                "domain": domain.value,
                "source_type": source_type,
                "claim_type": claim_type.value,
                "verbatim_quote_fr": verbatim_fr,
                "verbatim_quote_en": verbatim_en,
                "source_url": source_url,
                "archive_url": archive_url,
                "statement_date": statement_date,
                "neutral_proposition": {
                    "fr": prop_fr,
                    "en": prop_en,
                },
                "youtube_video_id": video_id,
                "youtube_timestamp_seconds": video_ts,
            }
        )

    core.write_json(out_path, raw_claims)
    return raw_claims
