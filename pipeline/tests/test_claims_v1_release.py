"""Tests for the part B release steps (archives, merge into processed/claims.json)."""

from __future__ import annotations

import copy
import json
import uuid
from pathlib import Path
from typing import Any

import pytest

from french_elections.claims_v1 import release
from french_elections.retrieval import core, gates
from french_elections.typography import check_french_typography

REPO = Path(__file__).resolve().parents[2]
PROCESSED = REPO / "data" / "processed" / "claims.json"


def _base_record() -> dict[str, Any]:
    """Return one valid claim record of the first relinked batches, without YouTube fields."""
    records = json.loads(PROCESSED.read_text(encoding="utf-8"))["records"]
    record = next(r for r in records if not r.get("youtube_video_id"))
    return copy.deepcopy(record)


def _relinked(tmp_path: Path, batch: str, records: list[dict[str, Any]]) -> Path:
    path = tmp_path / f"claims_{batch}.json"
    path.write_text(json.dumps({"records": records}, ensure_ascii=False), encoding="utf-8")
    return path


def _new(record: dict[str, Any], cid: str) -> dict[str, Any]:
    out = copy.deepcopy(record)
    out["id"], out["blind_id"] = cid, str(uuid.uuid4())
    out["archive_url"] = None
    return out


def _archive(cid: str, *, g5: bool = True, archive: str | None = None) -> dict[str, Any]:
    return {
        "id": cid,
        "g5_pass": g5,
        "g5_detail": "x",
        "archive": archive,
        "g6_pass": bool(archive),
    }


def _processed() -> dict[str, Any]:
    return {
        "schema_version": "0.2.0",
        "exported_at": "old",
        "record_count": 0,
        "filters_applied": {"batches_merged": ["batch-old"], "require_complete": True},
        "records": [],
    }


def test_merge_adds_claims_with_archive_and_batch(tmp_path: Path) -> None:
    rec = _new(_base_record(), "batch_t-c-1")
    rec["verbatim_quote_fr"] = "Une hausse de 20% : est-ce possible ?"
    path = _relinked(tmp_path, "batch_t", [rec])
    arch = "https://web.archive.org/web/2026/https://example.org/"
    out = release.merge_claims(
        _processed(), [path], [_archive("batch_t-c-1", archive=arch)], set(), "2026-12-20T00:00:00Z"
    )
    assert out["record_count"] == 1
    assert out["filters_applied"]["batches_merged"] == ["batch-old", "batch_t"]
    assert out["filters_applied"]["require_complete"] is True
    merged = out["records"][0]
    assert merged["archive_url"] == arch
    assert merged["verbatim_quote_fr"] == gates.public_text(rec["verbatim_quote_fr"])
    assert merged["verbatim_quote_fr"] != rec["verbatim_quote_fr"]
    assert check_french_typography(merged["verbatim_quote_fr"]) == []
    assert out["exported_at"] == "2026-12-20T00:00:00Z"


def test_merge_keeps_null_archive_when_g6_failed(tmp_path: Path) -> None:
    path = _relinked(tmp_path, "batch_t", [_new(_base_record(), "batch_t-c-1")])
    out = release.merge_claims(_processed(), [path], [_archive("batch_t-c-1")], set(), "t")
    assert out["records"][0]["archive_url"] is None


def test_merge_refuses_g5_failure(tmp_path: Path) -> None:
    path = _relinked(tmp_path, "batch_t", [_new(_base_record(), "batch_t-c-1")])
    with pytest.raises(ValueError, match="G5 failed"):
        release.merge_claims(_processed(), [path], [_archive("batch_t-c-1", g5=False)], set(), "t")


def test_merge_refuses_missing_archive_row(tmp_path: Path) -> None:
    path = _relinked(tmp_path, "batch_t", [_new(_base_record(), "batch_t-c-1")])
    with pytest.raises(ValueError, match="no archive row"):
        release.merge_claims(_processed(), [path], [], set(), "t")


def test_merge_refuses_youtube_claim_without_g11(tmp_path: Path) -> None:
    rec = _new(_base_record(), "batch_t-c-1")
    rec["youtube_video_id"], rec["youtube_timestamp_seconds"] = "2bnV6qfESY0", 1015
    path = _relinked(tmp_path, "batch_t", [rec])
    with pytest.raises(ValueError, match="G11"):
        release.merge_claims(_processed(), [path], [_archive("batch_t-c-1")], set(), "t")
    out = release.merge_claims(
        _processed(), [path], [_archive("batch_t-c-1")], {"batch_t-c-1"}, "t"
    )
    assert out["records"][0]["youtube_video_id"] == "2bnV6qfESY0"


def test_merge_refuses_duplicate_blind_id(tmp_path: Path) -> None:
    first = _new(_base_record(), "batch_t-c-1")
    second = _new(_base_record(), "batch_t-c-2")
    second["blind_id"] = first["blind_id"]
    path = _relinked(tmp_path, "batch_t", [first, second])
    rows = [_archive("batch_t-c-1"), _archive("batch_t-c-2")]
    with pytest.raises(ValueError, match="duplicate"):
        release.merge_claims(_processed(), [path], rows, set(), "t")


def test_format_skips_caption_audit_fields() -> None:
    value = {
        "fr": "Oui : non",
        "youtube_verification_audit": {"matched_text_fr": "oui : non"},
        "list": [{"label_fr": "a ; b"}],
        "matched_text_fr": "c : d",
    }
    out = release.format_french_fields(value)
    assert out["fr"] == "Oui : non"
    assert out["youtube_verification_audit"] == {"matched_text_fr": "oui : non"}
    assert out["list"][0]["label_fr"] == "a ; b"
    assert out["matched_text_fr"] == "c : d"


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_archive_rows_reuse_part_a_and_look_up_the_rest(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    _write_jsonl(run / "documents.jsonl", [{"doc_id": "d1", "url": "https://a.fr/p"}])
    _write_jsonl(run / "passages_union.jsonl", [{"passage_id": "p1", "doc_id": "d1"}])
    _write_jsonl(
        run / "gates.jsonl",
        [
            {
                "gate": "G6",
                "pass": True,
                "statement_id": "p1|q-core-01",
                "detail": "http://web.archive.org/web/1/https://a.fr/p",
                "checked_on": "2026-12-18",
            }
        ],
    )
    one = _new(_base_record(), "batch_t-c-1")
    one["source_url"] = "https://a.fr/p#x"
    two = _new(_base_record(), "batch_t-c-2")
    two["source_url"] = "https://b.fr/q"
    path = _relinked(tmp_path, "batch_t", [one, two])
    asked: list[str] = []

    def fetch(url: str) -> tuple[int, bytes]:
        asked.append(url)
        if "archive.org/wayback/available" in url:
            return 200, json.dumps({"archived_snapshots": {}}).encode()
        return 200, b"ok"

    rows = release.archive_rows(run, [path], fetch, "2026-12-20")
    assert rows[0]["archive"] == "http://web.archive.org/web/1/https://a.fr/p"
    assert rows[0]["g6_source"] == "part A G6 (2026-12-18)"
    assert rows[1]["archive"] is None and rows[1]["g6_detail"] == "no archive copy"
    assert rows[1]["g6_source"] == "G6 lookup (2026-12-20)"
    assert all(r["g5_pass"] for r in rows)
    assert not any("a.fr" in u and "wayback" in u for u in asked)
    core.check_lock(run / "relink", release.ARCHIVES)


def test_archive_address_uses_https(tmp_path: Path) -> None:
    path = _relinked(tmp_path, "batch_t", [_new(_base_record(), "batch_t-c-1")])
    arch = "http://web.archive.org/web/2026/https://example.org/"
    out = release.merge_claims(
        _processed(), [path], [_archive("batch_t-c-1", archive=arch)], set(), "t"
    )
    assert out["records"][0]["archive_url"] == (
        "https://web.archive.org/web/2026/https://example.org/"
    )


def test_outlet_labels_follow_the_stream_rules() -> None:
    assert release.outlet_label({"stream": "V", "outlet": "BFMTV"}) == "BFMTV (YouTube)"
    assert release.outlet_label({"stream": "W", "outlet": "publicsenat.fr"}) == (
        "Public Sénat (publicsenat.fr)"
    )
    assert release.outlet_label({"stream": "P", "outlet": "assemblee-nationale.fr"}) == (
        "Assemblée nationale, compte rendu des débats (assemblee-nationale.fr)"
    )
    assert release.outlet_label({"stream": "O", "outlet": "glucks2027.fr"}) == (
        "Site de campagne (glucks2027.fr)"
    )


def test_seed_payload_uses_the_frozen_document_and_people() -> None:
    rec = _new(_base_record(), "batch_t-c-1")
    rec["source_url"] = "https://glucks2027.fr/p#x"
    docs = [{"stream": "O", "outlet": "glucks2027.fr", "url": "https://glucks2027.fr/p"}]
    people = {rec["candidate_id"]: {"candidate_name": "N", "party": "P", "party_short": "S"}}
    out = release.seed_payload([rec], docs, people, "2026-12-20")
    claim = out["claims"][0]
    assert list(claim) == list(release.SEED_FIELDS)
    assert claim["source_outlet"] == "Site de campagne (glucks2027.fr)"
    assert claim["candidate_name"] == "N"
    assert out["metadata"]["total_claims"] == 1
    with pytest.raises(ValueError, match="no frozen document"):
        release.seed_payload([rec], [], people, "2026-12-20")
