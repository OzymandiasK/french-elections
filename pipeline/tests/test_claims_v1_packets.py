"""Tests for P2-9 (frozen and masked evidence packets) and P1-6 (null pairs in reconcile)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from french_elections.claims_v1 import packets
from french_elections.claims_v1 import score as pkg3_score
from french_elections.retrieval import core
from french_elections.schemas import BlindBatchEnvelope, CrossModelScores
from tests.test_claims_v1_score import (
    _citation_dict,
    _make_envelope,
    _score_obj,
    _write_answers_jsonl,
    _write_run_json,
)


def _audit(path: Path, source: str, results: list[dict[str, Any]]) -> Path:
    core.write_json(
        path,
        {
            "source_file": source,
            "mode": "live",
            "checked_at": "2026-12-21T01:00:00Z",
            "results": results,
        },
    )
    return path


def _ok(bid: str, cid: str, tier: int = 2) -> dict[str, Any]:
    return {"context_id": bid, "citation_id": cid, "classified_tier": tier, "verified": True}


def _frozen_run(tmp_path: Path) -> tuple[Path, Path, list[str]]:
    """Run build-packets, check-retrieval and freeze-packets on a 2-claim envelope."""
    run_dir = tmp_path / "run"
    _write_run_json(run_dir)
    envelope_path, _, envelope = _make_envelope(tmp_path, count=2)
    bids = sorted(str(p["blind_id"]) for p in envelope["propositions"])

    manifest = packets.build_packets(envelope_path, tmp_path / "retrieve", run_dir=run_dir)
    assert [m["batch"] for m in manifest] == ["retrieve-001"]
    folder = tmp_path / "retrieve" / "retrieve-001"
    assert sorted(p.name for p in folder.iterdir()) == ["INSTRUCTION.md", "propositions.json"]
    assert "You do not score." in (folder / "INSTRUCTION.md").read_text("utf-8")

    b0, b1 = bids
    answers = tmp_path / "retrieval_answers.jsonl"
    _write_answers_jsonl(
        answers,
        "retrieve-001",
        [
            {
                "blind_id": b0,
                "proposed_citations": [
                    _citation_dict("insee-a", url="https://www.insee.fr/fr/statistiques/1"),
                    # The same work as insee-a: same URL after normalisation.
                    _citation_dict("insee-a-bis", url="http://insee.fr/fr/statistiques/1/"),
                    # A title that names a party: the title is masked.
                    {
                        **_citation_dict("ofce-b", url="https://www.ofce.sciences-po.fr/b"),
                        "title": "Le programme du Rassemblement national chiffré",
                    },
                    # A URL with a candidate name cannot be masked: it is removed.
                    _citation_dict("blog-c", url="https://example.org/marine-le-pen-budget"),
                    _citation_dict("unverified-d", url="https://example.org/d"),
                ],
            },
            {"blind_id": b1, "proposed_citations": [_citation_dict("dares-e")]},
            # The retriever gives no score: this line is rejected.
            {"blind_id": b1, "empirical_support_score": 50.0, "proposed_citations": []},
        ],
    )
    summary = packets.check_retrieval(
        run_dir, answers, "retriever-model", envelope_path=envelope_path
    )
    assert summary["kept"] == 2
    assert summary["citations"] == 6
    rejected = list(core.read_jsonl(run_dir / packets.RETRIEVAL_REJECTED))
    assert [r["reason"] for r in rejected] == ["duplicate_blind_id"]

    audit = _audit(
        tmp_path / "retrieval_audit.json",
        packets.RETRIEVAL_CANDIDATES,
        [
            _ok(b0, "insee-a"),
            _ok(b0, "insee-a-bis"),
            _ok(b0, "ofce-b", tier=3),
            _ok(b0, "blog-c", tier=3),
            {"context_id": b0, "citation_id": "unverified-d", "verified": False},
            _ok(b1, "dares-e"),
        ],
    )
    packet_envelope = tmp_path / "packet_envelope.json"
    result = packets.freeze_packets(
        run_dir, audit, envelope_path=envelope_path, out_envelope_path=packet_envelope
    )
    assert result["packets"] == 2
    assert result["citations"] == 3
    reasons = sorted(r["reason"] for r in core.read_jsonl(run_dir / packets.PACKET_REJECTED))
    assert reasons == ["duplicate_work", "identity_in_link", "not_verified"]
    assert result["masked_tokens"][b0]
    return run_dir, packet_envelope, bids


def test_freeze_packets_dedupes_masks_and_locks(tmp_path: Path) -> None:
    run_dir, packet_envelope, (b0, b1) = _frozen_run(tmp_path)
    frozen = packets.load_packets(run_dir)
    assert sorted(c["id"] for c in frozen[b0]["citations"]) == ["insee-a", "ofce-b"]
    assert [c["id"] for c in frozen[b1]["citations"]] == ["dares-e"]
    ofce = next(c for c in frozen[b0]["citations"] if c["id"] == "ofce-b")
    assert "Rassemblement" not in ofce["title"]
    assert pkg3_score.STAGE4_MASK in ofce["title"]
    unmasked = core.load_json(run_dir / packets.PACKETS_UNMASKED)
    assert "Rassemblement" in next(c for c in unmasked[b0] if c["id"] == "ofce-b")["title"]

    envelope = BlindBatchEnvelope.model_validate(core.load_json(packet_envelope))
    packets.check_envelope_matches_packets(envelope, frozen)
    assert pkg3_score._find_leaks(json.dumps(frozen, ensure_ascii=False)) == []
    # A change in a packet citation breaks the hash check.
    tampered = {b0: {**frozen[b0], "sha256": "0" * 64}, b1: frozen[b1]}
    with pytest.raises(ValueError, match="do not match the frozen packet"):
        packets.check_envelope_matches_packets(envelope, tampered)


def test_dedupe_citations_by_doi_url_and_title_year() -> None:
    cits = [
        {"id": "a", "doi": "10.1000/xyz", "url": "https://a.org/1", "title": "T", "year": 2020},
        {"id": "b", "doi": "10.1000/XYZ", "url": "https://b.org/2", "title": "U", "year": 2021},
        {"id": "c", "url": "https://www.a.org/1/?utm_source=x", "title": "V", "year": 2022},
        {"id": "d", "url": "https://d.org/4", "title": "Dolton 2011: Pay!", "year": 2011},
        {"id": "e", "url": "https://e.org/5", "title": "dolton 2011 pay", "year": 2011},
        {"id": "f", "url": "https://f.org/6", "title": "Dolton 2011: Pay!", "year": 2012},
    ]
    kept, removed = packets.dedupe_citations(cits)
    assert [c["id"] for c in kept] == ["a", "d", "f"]
    assert removed == [
        {"id": "b", "duplicate_of": "a"},
        {"id": "c", "duplicate_of": "a"},
        {"id": "e", "duplicate_of": "d"},
    ]


def test_frozen_scoring_round_uses_one_packet_and_rejects_outside_ids(tmp_path: Path) -> None:
    run_dir, packet_envelope, (b0, b1) = _frozen_run(tmp_path)
    folders = {}
    for scorer in ("gemini", "claude"):
        manifest = pkg3_score.score_folders(
            packet_envelope, tmp_path / scorer, scorer, run_dir=run_dir, frozen_packets=True
        )
        folders[scorer] = tmp_path / scorer / manifest[0]["batch"]
    texts = {s: (f / "INSTRUCTION.md").read_text("utf-8") for s, f in folders.items()}
    assert texts["gemini"] == texts["claude"]
    assert "Do NOT search the web" in texts["gemini"]
    assert '"proposed_citations"' not in texts["gemini"].split("## Required Output")[1]
    packet_rows = core.load_json(folders["gemini"] / packets.PACKET_FILE)
    assert packet_rows == core.load_json(folders["claude"] / packets.PACKET_FILE)
    assert {r["blind_id"] for r in packet_rows} == {b0, b1}

    def line(bid: str, cited: list[str], **extra: Any) -> dict[str, Any]:
        obj = _score_obj(bid, score=70.0, consensus="moderate", citations_list=[], cited_ids=cited)
        obj.pop("proposed_citations", None)
        return {**obj, **extra}

    answers = tmp_path / "gemini_answers.jsonl"
    _write_answers_jsonl(
        answers,
        "score-gemini-001",
        [
            line(b0, ["insee-a"]),
            line(b1, ["not-in-packet"]),
            line(b1, ["dares-e"], proposed_citations=[_citation_dict("new-x")]),
        ],
    )
    result = pkg3_score.check_scores(
        run_dir, answers, "gemini", "g-model", envelope_path=packet_envelope, frozen_packets=True
    )
    assert result["kept"] == 1
    reasons = [r["reason"] for r in core.read_jsonl(run_dir / "scores_gemini.rejected.jsonl")]
    assert reasons == ["cited_id_not_in_packet", "proposed_citations_forbidden", "missing"]

    claude_answers = tmp_path / "claude_answers.jsonl"
    _write_answers_jsonl(
        claude_answers, "score-claude-001", [line(b0, ["insee-a", "ofce-b"]), line(b1, ["dares-e"])]
    )
    pkg3_score.check_scores(
        run_dir,
        claude_answers,
        "claude",
        "c-model",
        envelope_path=packet_envelope,
        frozen_packets=True,
    )
    # Gemini kept one line only, so the two score files do not cover the same claims.
    with pytest.raises(ValueError, match="same blind_ids"):
        pkg3_score.reconcile(run_dir, None, None, frozen_packets=True)


def test_frozen_reconcile_uses_unmasked_packet_citations(tmp_path: Path) -> None:
    run_dir, packet_envelope, (b0, b1) = _frozen_run(tmp_path)
    for scorer, model in (("gemini", "g-model"), ("claude", "c-model")):
        lines = []
        for bid, cited in ((b0, ["insee-a", "ofce-b"]), (b1, ["dares-e"])):
            obj = _score_obj(
                bid, score=72.0, consensus="moderate", citations_list=[], cited_ids=cited
            )
            obj.pop("proposed_citations", None)
            lines.append(obj)
        answers = tmp_path / f"{scorer}.jsonl"
        _write_answers_jsonl(answers, f"score-{scorer}-001", lines)
        pkg3_score.check_scores(
            run_dir, answers, scorer, model, envelope_path=packet_envelope, frozen_packets=True
        )
    summary = pkg3_score.reconcile(run_dir, None, None, frozen_packets=True)
    assert summary == {**summary, "agreed": 2, "escalated": 0}
    reconciled = core.load_json(run_dir / "reconciled.json")
    by_id = {e["blind_id"]: e for e in reconciled["agreed"]}
    ofce = next(c for c in by_id[b0]["verified_citations"] if c["id"] == "ofce-b")
    assert "Rassemblement" in ofce["title"]  # the release keeps the real title
    with pytest.raises(ValueError, match="both live citation audits"):
        pkg3_score.reconcile(run_dir, None, None)


# --- P1-6: null pairs ------------------------------------------------------------------------


def _scores_file(run_dir: Path, scorer: str, evaluations: list[dict[str, Any]]) -> None:
    core.write_json(
        run_dir / f"scores_{scorer}.json",
        {"scorer": scorer, "model_id": f"{scorer}-model", "evaluations": evaluations},
    )
    core.lock(run_dir, f"scores_{scorer}.json")


def _evaluation(bid: str, score: float | None, consensus: str, cited: list[str]) -> dict[str, Any]:
    return {
        "blind_id": bid,
        "empirical_support_score": score,
        "support_tier": None,
        "consensus_strength": consensus,
        "synthesis": {"fr": "Synthèse.", "en": "Synthesis."},
        "steelman": {"fr": "Lecture.", "en": "Reading."},
        "counter_evidence": {"fr": "Limites.", "en": "Limits."},
        "schools_of_thought": [],
        "cited_ids": cited,
        "proposed_citations": [_citation_dict(cid) for cid in cited],
    }


def test_reconcile_keeps_null_pairs_and_escalates_one_null(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    both_null = "00000000-0000-4000-8000-000000000001"
    one_null = "00000000-0000-4000-8000-000000000002"
    _scores_file(
        run_dir,
        "gemini",
        [
            _evaluation(both_null, None, "insufficient_data", []),
            _evaluation(one_null, None, "insufficient_data", []),
        ],
    )
    _scores_file(
        run_dir,
        "claude",
        [
            _evaluation(both_null, None, "insufficient_data", []),
            _evaluation(one_null, 70.0, "moderate", ["cit-1"]),
        ],
    )
    gem = _audit(tmp_path / "gem.json", "citations_gemini.json", [])
    cla = _audit(tmp_path / "cla.json", "citations_claude.json", [_ok(one_null, "cit-1")])
    summary = pkg3_score.reconcile(run_dir, gem, cla)
    assert (summary["agreed"], summary["escalated"]) == (1, 1)

    reconciled = core.load_json(run_dir / "reconciled.json")
    agreed = reconciled["agreed"][0]["cross_model_scores"]
    assert agreed["gemini_score"] is None and agreed["claude_score"] is None
    assert agreed["score_delta"] is None
    assert agreed["reconciliation_triggered"] is False
    CrossModelScores.model_validate(agreed)

    escalated = reconciled["escalated"][0]["cross_model_scores"]
    assert escalated["gemini_score"] is None and escalated["claude_score"] == 70.0
    assert escalated["reconciliation_triggered"] is True
    assert escalated["gemini_model_id"] == "gemini-model"
    CrossModelScores.model_validate(escalated)

    # Stage 4 keeps the null pair in the final evaluation.
    answers = tmp_path / "s4.jsonl"
    _write_answers_jsonl(
        answers,
        "stage4-001",
        [
            {
                "blind_id": one_null,
                "reconciled_score": 65.0,
                "reconciled_consensus": "moderate",
                "reconciliation_notes": {"fr": "Note.", "en": "Note."},
                "synthesis": {"fr": "S.", "en": "S."},
                "steelman": {"fr": "St.", "en": "St."},
                "counter_evidence": {"fr": "C.", "en": "C."},
                "schools_of_thought": [],
            }
        ],
    )
    pkg3_score.check_stage4(run_dir, answers)
    evaluations = core.load_json(run_dir / "evaluations_batch_004.json")
    assert evaluations[one_null]["cross_model_scores"]["claude_score"] == 70.0
    assert evaluations[both_null]["cross_model_scores"]["gemini_score"] is None


def test_cli_packet_commands_and_reconcile_audit_options(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from french_elections.claims_v1 import cli as claims_cli

    run_dir = tmp_path / "run"
    _write_run_json(run_dir)
    envelope_path, _, _ = _make_envelope(tmp_path, count=2)
    runner = CliRunner()
    result = runner.invoke(
        claims_cli.app,
        [
            "--run-dir",
            str(run_dir),
            "build-packets",
            "--envelope",
            str(envelope_path),
            "--out-dir",
            str(tmp_path / "retrieve"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "1 batches, 2 propositions" in result.output

    result = runner.invoke(claims_cli.app, ["--run-dir", str(run_dir), "reconcile"])
    assert result.exit_code != 0
