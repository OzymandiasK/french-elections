"""Offline unit tests for Package 3 (blinded scoring, reconciliation, Stage 4)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from french_elections import blinding, cli
from french_elections.claims_v1 import score as pkg3_score
from french_elections.retrieval import core
from french_elections.schemas import ClaimType, ConsensusStrength


def _bilingual(fr: str, en: str) -> dict[str, str]:
    """Return a bilingual dict."""
    return {"fr": fr, "en": en}


def _raw_claims(count: int = 3) -> list[dict[str, Any]]:
    """Build synthetic candidate claims without reading repo data files."""
    candidates = [
        ("marine-le-pen", "Marine Le Pen", "Rassemblement national", "budget_debt"),
        ("jean-luc-melenchon", "Jean-Luc Mélenchon", "La France insoumise", "economy_tax"),
        ("edouard-philippe", "Édouard Philippe", "Horizons", "energy_climate"),
        ("gabriel-attal", "Gabriel Attal", "Renaissance", "education"),
    ]
    rows: list[dict[str, Any]] = []
    for idx in range(count):
        cid, cname, party, domain = candidates[idx % len(candidates)]
        rows.append(
            {
                "claim_id": f"claim-b004-{idx + 1:03d}",
                "candidate_id": cid,
                "candidate_name": cname,
                "party": party,
                "domain": domain,
                "source_type": "public_statement",
                "claim_type": "empirical_fact",
                "verbatim_quote_fr": f"Déclaration publique de {cname} ({party}) numéro {idx + 1}.",
                "verbatim_quote_en": f"Public statement by {cname} ({party}) number {idx + 1}.",
                "source_url": f"https://example.fr/source/{idx + 1}",
                "archive_url": (
                    f"https://web.archive.org/web/20261201/https://example.fr/source/{idx + 1}"
                ),
                "statement_date": "2026-11-15",
                "neutral_proposition": {
                    "fr": f"La dépense publique mesurée au poste {idx + 1} dépasse 55 % du PIB.",
                    "en": f"Measured public spending on item {idx + 1} exceeds 55% of GDP.",
                },
                "grounded_citations": [],
            }
        )
    return rows


def _make_envelope(
    tmp_path: Path,
    count: int = 3,
    *,
    vault_name: str = "synthetic_vault.json",
) -> tuple[Path, Path, dict[str, Any]]:
    """Create a blind envelope and a synthetic vault inside ``tmp_path``."""
    vault_path = tmp_path / vault_name
    envelope_path = tmp_path / "blind_envelope.json"
    envelope, resolved_vault = blinding.create_blind_batch(
        _raw_claims(count),
        batch_id="batch-004-test",
        vault_path=vault_path,
        envelope_output_path=envelope_path,
        created_at=datetime(2026, 12, 18, 0, 0, tzinfo=UTC),
        shuffle_seed=7,
    )
    return envelope_path, resolved_vault, envelope.model_dump(mode="json")


def _write_run_json(run_dir: Path, seed: str = "fe-retrieval-v1-2026-12-18") -> None:
    """Write and lock a minimal ``run.json`` file in ``run_dir``."""
    core.write_json(
        run_dir / "run.json",
        {
            "protocol": "retrieval-v1",
            "seed": seed,
            "t0": "2026-12-18T00:00:00+01:00",
        },
    )
    core.lock(run_dir, "run.json")


def _citation_dict(
    cit_id: str,
    *,
    tier: int = 2,
    venue: str = "INSEE",
    url: str = "https://www.insee.fr/fr/statistiques/8000001",
    doi: str | None = None,
    stance: str = "supporting",
    orientation_disclosure: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build one proposed citation dict."""
    cit: dict[str, Any] = {
        "id": cit_id,
        "title": f"Empirical study {cit_id}",
        "authors": ["INSEE"],
        "year": 2025,
        "venue_or_institution": venue,
        "tier": tier,
        "doi": doi,
        "url": url,
        "excerpt": "Measured spending reached 56.8 percent of GDP in national accounts.",
        "stance": stance,
    }
    if orientation_disclosure is not None:
        cit["orientation_disclosure"] = orientation_disclosure
    return cit


def _score_obj(
    blind_id: str,
    *,
    score: float | None = 75.0,
    consensus: str = "high",
    citations_list: list[dict[str, Any]] | None = None,
    cited_ids: list[str] | None = None,
    schools: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build one valid blind scoring answer object."""
    cits = [_citation_dict(f"cit-{blind_id[:6]}-1")] if citations_list is None else citations_list
    cids = [c["id"] for c in cits] if cited_ids is None else cited_ids
    return {
        "blind_id": blind_id,
        "empirical_support_score": score,
        "consensus_strength": consensus,
        "synthesis": _bilingual("Synthèse factuelle.", "Factual synthesis."),
        "steelman": _bilingual("Lecture favorable.", "Charitable reading."),
        "counter_evidence": _bilingual("Limites méthodologiques.", "Methodological caveats."),
        "schools_of_thought": [] if schools is None else schools,
        "cited_ids": cids,
        "proposed_citations": cits,
    }


def _write_answers_jsonl(path: Path, custom_id: str, objects: list[dict[str, Any]]) -> None:
    """Write a batch answers JSONL file with a fenced JSONL block."""
    body = "```jsonl\n" + "\n".join(core.canonical_json(obj) for obj in objects) + "\n```"
    core.write_jsonl(path, [{"custom_id": custom_id, "type": "succeeded", "text": body}])


def _split_audit(audit: Path) -> tuple[Path, Path]:
    """Write one audit as a Gemini audit and a Claude audit with the right source file."""
    payload = core.load_json(audit)
    pair = []
    for scorer in ("gemini", "claude"):
        out = audit.with_name(f"{scorer}_{audit.name}")
        core.write_json(out, {**payload, "source_file": f"citations_{scorer}.json"})
        pair.append(out)
    return pair[0], pair[1]


def _write_audit_json(
    path: Path,
    results: list[dict[str, Any]],
) -> None:
    """Write a mock output matching ``fe-pipeline citations verify --out``."""
    passed = sum(1 for r in results if r["verified"])
    failed = len(results) - passed
    warned = sum(1 for r in results if r["status"] == "WARN")
    source = "citations_claude.json" if "cla" in path.name else "citations_gemini.json"
    core.write_json(
        path,
        {
            "source_file": source,
            "mode": "live",
            "check_archive": False,
            "cellar_fallback": True,
            "checked_at": "2026-12-18T01:00:00Z",
            "total": len(results),
            "passed": passed,
            "warnings": warned,
            "failed": failed,
            "results": results,
        },
    )


class TestScoreFolders:
    def test_chunks_to_12_and_orders_deterministically_by_scorer(self, tmp_path: Path) -> None:
        envelope_path, _, _ = _make_envelope(tmp_path, count=14)
        run_dir = tmp_path / "run"
        _write_run_json(run_dir)

        gemini_manifest = pkg3_score.score_folders(
            envelope_path,
            tmp_path / "out_gemini",
            "gemini",
            run_dir=run_dir,
        )
        claude_manifest = pkg3_score.score_folders(
            envelope_path,
            tmp_path / "out_claude",
            "claude",
            run_dir=run_dir,
        )

        assert [m["count"] for m in gemini_manifest] == [12, 2]
        assert [m["count"] for m in claude_manifest] == [12, 2]
        gem_ids = [bid for m in gemini_manifest for bid in m["blind_ids"]]
        cla_ids = [bid for m in claude_manifest for bid in m["blind_ids"]]
        assert set(gem_ids) == set(cla_ids)
        assert gem_ids != cla_ids

        # Each folder contains ONLY INSTRUCTION.md and propositions.json.
        folder_1 = tmp_path / "out_gemini" / "score-gemini-001"
        assert sorted(p.name for p in folder_1.iterdir()) == ["INSTRUCTION.md", "propositions.json"]
        instr = (folder_1 / "INSTRUCTION.md").read_text(encoding="utf-8")
        props_text = (folder_1 / "propositions.json").read_text(encoding="utf-8")

        assert "proposed_citations" in instr
        assert "cited_ids" in instr
        assert "NEVER invent a source" in instr
        assert "checked live" in instr
        assert blinding.find_identity_leaks(props_text) == []
        for forbidden in ("marine-le-pen", "Mélenchon", "example.fr/source", "relink_vault"):
            assert forbidden.casefold() not in props_text.casefold()
            assert forbidden.casefold() not in instr.casefold()

        # Determinism check: second call produces identical bytes.
        pkg3_score.score_folders(
            envelope_path,
            tmp_path / "out_gemini_2",
            "gemini",
            seed="fe-retrieval-v1-2026-12-18",
        )
        assert (
            tmp_path / "out_gemini_2" / "score-gemini-001" / "propositions.json"
        ).read_bytes() == (folder_1 / "propositions.json").read_bytes()

    def test_rejects_identity_leak_and_bad_args(self, tmp_path: Path) -> None:
        envelope_path, _, envelope = _make_envelope(tmp_path, count=1)
        envelope["propositions"][0]["neutral_proposition"]["fr"] = (
            "Marine Le Pen affirme que la dette augmente."
        )
        leaked_path = tmp_path / "leaked_envelope.json"
        core.write_json(leaked_path, envelope)

        with pytest.raises(blinding.IdentityLeakError):
            pkg3_score.score_folders(leaked_path, tmp_path / "out", "gemini", seed="s1")

        with pytest.raises(ValueError, match="Unsupported scorer"):
            pkg3_score.score_folders(envelope_path, tmp_path / "out", "gpt", seed="s1")


class TestCheckScores:
    def test_validates_rejects_and_locks_scores_and_citations(self, tmp_path: Path) -> None:
        envelope_path, _, envelope = _make_envelope(tmp_path, count=3)
        props = envelope["propositions"]
        bid1, bid2, bid3 = (p["blind_id"] for p in props)
        normative_bid = str(uuid4())
        unknown_bid = str(uuid4())

        # Add a synthetic normative proposition to raw envelope copy to test normative rejection.
        raw_env = core.load_json(envelope_path)
        raw_env["propositions"].append(
            {
                "blind_id": normative_bid,
                "domain": "education",
                "claim_type": ClaimType.NORMATIVE_VALUE.value,
                "neutral_proposition": _bilingual(
                    "Il faut aimer l'école.", "We must value school."
                ),
                "grounded_citations": [],
                "statement_year": 2026,
                "metadata_redacted": True,
            }
        )
        env_with_norm = tmp_path / "env_norm.json"
        core.write_json(env_with_norm, raw_env)

        valid_1 = _score_obj(bid1, score=82.0, consensus="high")
        valid_2 = _score_obj(
            bid2,
            score=None,
            consensus="insufficient_data",
            citations_list=[],
            cited_ids=[],
        )
        valid_3_contested = _score_obj(
            bid3,
            score=52.0,
            consensus="contested",
            citations_list=[
                _citation_dict("cit-a", tier=2, stance="supporting"),
                _citation_dict(
                    "cit-b",
                    tier=3,
                    venue="OFCE",
                    url="https://ofce.sciences-po.fr/1",
                    stance="contradicting",
                ),
            ],
            cited_ids=["cit-a", "cit-b"],
            schools=[
                {
                    "label": _bilingual("École A", "School A"),
                    "core_assumptions": _bilingual("Hypothèse A", "Assumption A"),
                    "empirical_estimate_summary": _bilingual("+1 %", "+1%"),
                    "citation_ids": ["cit-a"],
                },
                {
                    "label": _bilingual("École B", "School B"),
                    "core_assumptions": _bilingual("Hypothèse B", "Assumption B"),
                    "empirical_estimate_summary": _bilingual("-1 %", "-1%"),
                    "citation_ids": ["cit-b"],
                },
            ],
        )

        # Invalid cases: test field-level rejections without envelope filtering,
        # and test envelope checks (normative + unknown) with envelope_path.
        dup_1 = _score_obj(bid1, score=80.0, consensus="high")
        bad_normative = _score_obj(normative_bid, score=50.0, consensus="moderate")
        bad_unknown = _score_obj(unknown_bid, score=50.0, consensus="moderate")
        bad_score_range = _score_obj(str(uuid4()), score=105.0, consensus="high")
        bad_null_non_insuff = _score_obj(str(uuid4()), score=None, consensus="high")
        bad_non_null_insuff = _score_obj(str(uuid4()), score=40.0, consensus="insufficient_data")
        bad_contested_1_school = _score_obj(
            str(uuid4()),
            score=50.0,
            consensus="contested",
            schools=[
                {
                    "label": _bilingual("École A", "School A"),
                    "core_assumptions": _bilingual("Hypothèse A", "Assumption A"),
                    "empirical_estimate_summary": _bilingual("Effet", "Effect"),
                    "citation_ids": ["cit-1"],
                }
            ],
        )
        bad_bilingual = _score_obj(bid1)
        bad_bilingual["blind_id"] = str(uuid4())
        bad_bilingual["synthesis"] = {"fr": "Texte FR", "en": "  "}
        bad_cit = _score_obj(
            str(uuid4()),
            citations_list=[
                {
                    "id": "cit-bad",
                    "title": "Bad",
                    "authors": [],
                    "year": 2025,
                    "venue_or_institution": "INSEE",
                    "tier": 2,
                    "doi": "not-a-doi",
                    "url": "https://www.insee.fr/1",
                    "stance": "supporting",
                }
            ],
            cited_ids=["cit-bad"],
        )
        bad_cited_id = _score_obj(
            str(uuid4()),
            citations_list=[_citation_dict("cit-ok")],
            cited_ids=["cit-missing"],
        )

        # Test envelope checks (normative + unknown + duplicate + valid).
        answers_env = tmp_path / "answers_env.jsonl"
        _write_answers_jsonl(
            answers_env,
            "score-gemini-001",
            [valid_3_contested, valid_1, dup_1, bad_normative, bad_unknown, valid_2],
        )
        run_dir = tmp_path / "run"
        summary = pkg3_score.check_scores(
            run_dir,
            answers_env,
            "gemini",
            "gemini-3-pro",
            envelope_path=env_with_norm,
        )
        assert summary["kept"] == 3
        assert summary["rejected"] == 3
        env_reasons = {
            r["reason"] for r in core.read_jsonl(run_dir / "scores_gemini.rejected.jsonl")
        }
        assert env_reasons == {
            "duplicate_blind_id",
            "normative_scoring_forbidden",
            "unknown_blind_id",
        }

        # Test ClaimEvaluation and citation validation checks (with envelope_path=None).
        answers_fields = tmp_path / "answers_fields.jsonl"
        _write_answers_jsonl(
            answers_fields,
            "score-claude-001",
            [
                valid_1,
                bad_score_range,
                bad_null_non_insuff,
                bad_non_null_insuff,
                bad_contested_1_school,
                bad_bilingual,
                bad_cit,
                bad_cited_id,
            ],
        )
        field_summary = pkg3_score.check_scores(
            run_dir,
            answers_fields,
            "claude",
            "claude-sonnet-5-5",
        )
        assert field_summary["kept"] == 1
        assert field_summary["rejected"] == 7
        core.check_lock(run_dir, "scores_gemini.json")
        core.check_lock(run_dir, "citations_gemini.json")
        core.check_lock(run_dir, "scores_claude.json")
        core.check_lock(run_dir, "citations_claude.json")

        scores_data = core.load_json(run_dir / "scores_gemini.json")
        assert [ev["blind_id"] for ev in scores_data["evaluations"]] == sorted([bid1, bid2, bid3])
        assert scores_data["scorer"] == "gemini"
        assert scores_data["model_id"] == "gemini-3-pro"

        rejected_rows = list(core.read_jsonl(run_dir / "scores_claude.rejected.jsonl"))
        reasons = {row["reason"] for row in rejected_rows}
        assert reasons == {
            "score_out_of_range",
            "non_null_score_required",
            "insufficient_data_requires_null_score",
            "contested_requires_two_schools",
            "invalid_synthesis",
            "citation_invalid_doi",
            "unknown_cited_id",
        }

        # Verify citations_gemini.json matches cli._extract_citations_from_payload.
        cits_payload = core.load_json(run_dir / "citations_gemini.json")
        extracted = cli._extract_citations_from_payload(cits_payload)
        assert len(extracted) == 3
        for ctx_id, raw_cit in extracted:
            outcome = cli._verify_citation_dry_run(ctx_id, raw_cit)
            assert outcome["verified"] is True


class TestReconcileAndStage4RoundTrip:
    def test_reconcile_citation_gate_stage4_and_relink(self, tmp_path: Path) -> None:
        envelope_path, vault_path, envelope = _make_envelope(tmp_path, count=4)
        props = envelope["propositions"]
        # Sort blind_ids for deterministic assertions.
        bid_agreed, bid_escalated, bid_downgraded, bid_both_insuff = (p["blind_id"] for p in props)

        run_dir = tmp_path / "run"
        _write_run_json(run_dir)

        # Gemini answers:
        # 1. bid_agreed: 80 high, 1 verified Tier 2 citation
        # 2. bid_escalated: 85 high, 1 verified Tier 2 citation
        # 3. bid_downgraded: 75 high, 1 unverified citation -> downgraded to insufficient_data
        # 4. bid_both_insuff: null insufficient_data
        gem_answers = tmp_path / "gem_answers.jsonl"
        _write_answers_jsonl(
            gem_answers,
            "score-gemini-001",
            [
                _score_obj(
                    bid_agreed,
                    score=80.0,
                    consensus="high",
                    citations_list=[_citation_dict("g-cit-1", tier=2)],
                ),
                _score_obj(
                    bid_escalated,
                    score=85.0,
                    consensus="high",
                    citations_list=[_citation_dict("g-cit-2", tier=2)],
                ),
                _score_obj(
                    bid_downgraded,
                    score=75.0,
                    consensus="high",
                    citations_list=[_citation_dict("g-cit-bad", tier=2)],
                ),
                _score_obj(
                    bid_both_insuff,
                    score=None,
                    consensus="insufficient_data",
                    citations_list=[],
                    cited_ids=[],
                ),
            ],
        )

        # Claude answers:
        # 1. bid_agreed: 72 high (|ΔS|=8 <= 15, same consensus)
        # 2. bid_escalated: 55 moderate (|ΔS|=30 > 15 AND consensus mismatch)
        # 3. bid_downgraded: 70 high, Tier 3 citation verified -> downgraded to moderate
        #    (so Gemini=insufficient_data vs Claude=moderate -> escalated!)
        # 4. bid_both_insuff: null insufficient_data
        cla_answers = tmp_path / "cla_answers.jsonl"
        _write_answers_jsonl(
            cla_answers,
            "score-claude-001",
            [
                _score_obj(
                    bid_agreed,
                    score=72.0,
                    consensus="high",
                    citations_list=[_citation_dict("c-cit-1", tier=2)],
                ),
                _score_obj(
                    bid_escalated,
                    score=55.0,
                    consensus="moderate",
                    citations_list=[
                        _citation_dict(
                            "c-cit-2",
                            tier=3,
                            venue="OFCE",
                            url="https://ofce.sciences-po.fr/note-1",
                        )
                    ],
                ),
                _score_obj(
                    bid_downgraded,
                    score=70.0,
                    consensus="high",
                    citations_list=[
                        _citation_dict(
                            "c-cit-3",
                            tier=3,
                            venue="OECD",
                            url="https://www.oecd.org/fr/example",
                        )
                    ],
                ),
                _score_obj(
                    bid_both_insuff,
                    score=None,
                    consensus="insufficient_data",
                    citations_list=[],
                    cited_ids=[],
                ),
            ],
        )

        pkg3_score.check_scores(
            run_dir, gem_answers, "gemini", "gemini-3-pro", envelope_path=envelope_path
        )
        pkg3_score.check_scores(
            run_dir, cla_answers, "claude", "claude-sonnet-5-5", envelope_path=envelope_path
        )

        gem_audit = tmp_path / "gem_audit.json"
        cla_audit = tmp_path / "cla_audit.json"
        _write_audit_json(
            gem_audit,
            [
                {
                    "context_id": bid_agreed,
                    "citation_id": "g-cit-1",
                    "classified_tier": 2,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                },
                {
                    "context_id": bid_escalated,
                    "citation_id": "g-cit-2",
                    "classified_tier": 2,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                },
                {
                    "context_id": bid_downgraded,
                    "citation_id": "g-cit-bad",
                    "classified_tier": 2,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "FAIL",
                    "verified": False,
                },
            ],
        )
        _write_audit_json(
            cla_audit,
            [
                {
                    "context_id": bid_agreed,
                    "citation_id": "c-cit-1",
                    "classified_tier": 2,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                },
                {
                    "context_id": bid_escalated,
                    "citation_id": "c-cit-2",
                    "classified_tier": 3,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                },
                {
                    "context_id": bid_downgraded,
                    "citation_id": "c-cit-3",
                    "classified_tier": 3,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                },
            ],
        )

        rec_summary = pkg3_score.reconcile(
            run_dir,
            gem_audit,
            cla_audit,
            envelope_path=envelope_path,
        )
        assert rec_summary["agreed"] == 2
        assert rec_summary["escalated"] == 2
        core.check_lock(run_dir, "reconciled.json")

        reconciled = core.load_json(run_dir / "reconciled.json")
        agreed_by_id = {e["blind_id"]: e for e in reconciled["agreed"]}
        assert agreed_by_id[bid_agreed]["empirical_support_score"] == 76.0
        assert agreed_by_id[bid_agreed]["consensus_strength"] == "high"
        assert agreed_by_id[bid_both_insuff]["empirical_support_score"] is None
        assert agreed_by_id[bid_both_insuff]["consensus_strength"] == "insufficient_data"

        escalated_by_id = {e["blind_id"]: e for e in reconciled["escalated"]}
        assert escalated_by_id[bid_downgraded]["gemini_result"]["consensus_strength"] == (
            "insufficient_data"
        )
        assert escalated_by_id[bid_downgraded]["gemini_result"]["empirical_support_score"] is None
        assert escalated_by_id[bid_downgraded]["claude_result"]["consensus_strength"] == "moderate"

        # Stage 4 folder generation
        stage4_out = tmp_path / "stage4_folders"
        s4_manifest = pkg3_score.stage4_folders(run_dir, stage4_out, envelope_path=envelope_path)
        assert s4_manifest == {"batches": ["stage4-001"], "escalated_count": 2, "masked_tokens": {}}
        s4_folder = stage4_out / "stage4-001"
        assert sorted(p.name for p in s4_folder.iterdir()) == [
            "INSTRUCTION.md",
            "disputed_items.json",
        ]
        s4_instr = (s4_folder / "INSTRUCTION.md").read_text(encoding="utf-8")
        assert "ESCALATED BLINDED CROSS-MODEL RECONCILIATION" in s4_instr
        assert (
            blinding.find_identity_leaks((s4_folder / "disputed_items.json").read_text("utf-8"))
            == []
        )

        # Stage 4 answers (with one invalid line + two valid lines)
        s4_answers = tmp_path / "stage4_answers.jsonl"
        _write_answers_jsonl(
            s4_answers,
            "stage4-001",
            [
                {
                    "blind_id": bid_escalated,
                    "reconciled_score": 68.0,
                    "reconciled_consensus": "moderate",
                    "reconciliation_notes": _bilingual("Note FR.", "Note EN."),
                    "synthesis": _bilingual("Synthèse S4.", "Stage 4 synthesis."),
                    "steelman": _bilingual("Steelman S4.", "Stage 4 steelman."),
                    "counter_evidence": _bilingual("Critique S4.", "Stage 4 critique."),
                    "schools_of_thought": [],
                },
                {
                    "blind_id": bid_downgraded,
                    "reconciled_score": 70.0,
                    "reconciled_consensus": "moderate",
                    "reconciliation_notes": _bilingual("Note FR 2.", "Note EN 2."),
                    "synthesis": _bilingual("Synthèse 2.", "Synthesis 2."),
                    "steelman": _bilingual("Steelman 2.", "Steelman 2."),
                    "counter_evidence": _bilingual("Critique 2.", "Critique 2."),
                    "schools_of_thought": [],
                },
                {
                    "blind_id": bid_agreed,
                    "reconciled_score": 70.0,
                    "reconciled_consensus": "high",
                    "reconciliation_notes": _bilingual("Err.", "Err."),
                    "synthesis": _bilingual("S.", "S."),
                    "steelman": _bilingual("St.", "St."),
                    "counter_evidence": _bilingual("C.", "C."),
                    "schools_of_thought": [],
                },
            ],
        )

        s4_check = pkg3_score.check_stage4(run_dir, s4_answers)
        assert s4_check["agreed"] == 2
        assert s4_check["adjudicated"] == 2
        assert s4_check["total"] == 4
        assert s4_check["rejected"] == 1
        core.check_lock(run_dir, "evaluations_batch_004.json")
        core.check_lock(run_dir, "citations_batch_004.json")

        # Verify evaluations_batch_004.json passes blinding.relink_locked_evaluations cleanly.
        evals_map = core.load_json(run_dir / "evaluations_batch_004.json")
        cits_map = core.load_json(run_dir / "citations_batch_004.json")
        assert list(evals_map.keys()) == sorted(evals_map.keys())

        claims = blinding.relink_locked_evaluations(evals_map, cits_map, vault_path)
        assert len(claims) == 4
        claims_by_blind = {str(c.blind_id): c for c in claims}
        assert claims_by_blind[bid_agreed].evaluation is not None
        assert claims_by_blind[bid_agreed].evaluation.empirical_support_score == 76.0
        assert claims_by_blind[bid_escalated].evaluation is not None
        assert claims_by_blind[bid_escalated].evaluation.empirical_support_score == 68.0
        assert claims_by_blind[bid_downgraded].evaluation is not None
        assert claims_by_blind[bid_downgraded].evaluation.consensus_strength is (
            ConsensusStrength.MODERATE
        )
        assert claims_by_blind[bid_both_insuff].evaluation is not None
        assert claims_by_blind[bid_both_insuff].evaluation.empirical_support_score is None

        # Verify cli._coerce_blind_id_map compatibility for fe-pipeline blind relink.
        coerced_evals = cli._coerce_blind_id_map(
            evals_map,
            wrapper_keys=("evaluations", "items"),
            label="evaluations_batch_004.json",
        )
        coerced_cits = cli._coerce_blind_id_map(
            cits_map,
            wrapper_keys=("citations", "items"),
            label="citations_batch_004.json",
        )
        assert len(blinding.relink_locked_evaluations(coerced_evals, coerced_cits, vault_path)) == 4

    def test_zero_escalated_items_and_tampered_lock(self, tmp_path: Path) -> None:
        envelope_path, vault_path, envelope = _make_envelope(tmp_path, count=1)
        bid = envelope["propositions"][0]["blind_id"]
        run_dir = tmp_path / "run"
        _write_run_json(run_dir)

        answers = tmp_path / "answers.jsonl"
        _write_answers_jsonl(
            answers,
            "score-001",
            [
                _score_obj(
                    bid, score=85.0, consensus="high", citations_list=[_citation_dict("cit-1")]
                )
            ],
        )
        pkg3_score.check_scores(run_dir, answers, "gemini", "gem-1", envelope_path=envelope_path)
        pkg3_score.check_scores(run_dir, answers, "claude", "cla-1", envelope_path=envelope_path)

        audit = tmp_path / "audit.json"
        _write_audit_json(
            audit,
            [
                {
                    "context_id": bid,
                    "citation_id": "cit-1",
                    "classified_tier": 2,
                    "doi": None,
                    "verification_source": "http",
                    "archive_url": None,
                    "status": "PASS",
                    "verified": True,
                }
            ],
        )
        rec = pkg3_score.reconcile(run_dir, *_split_audit(audit), envelope_path=envelope_path)
        assert rec["agreed"] == 1
        assert rec["escalated"] == 0

        s4 = pkg3_score.stage4_folders(run_dir, tmp_path / "s4")
        assert s4 == {"batches": [], "escalated_count": 0}

        s4_check = pkg3_score.check_stage4(run_dir, None)
        assert s4_check["total"] == 1
        assert s4_check["adjudicated"] == 0

        claims = blinding.relink_locked_evaluations(
            core.load_json(run_dir / "evaluations_batch_004.json"),
            core.load_json(run_dir / "citations_batch_004.json"),
            vault_path,
        )
        assert len(claims) == 1

        # Tampering with a locked file must fail check_lock.
        (run_dir / "reconciled.json").write_text("{}\n", encoding="utf-8")
        with pytest.raises(ValueError, match="changed after the lock"):
            pkg3_score.stage4_folders(run_dir, tmp_path / "s4_bad")

    def test_deterministic_replay_produces_identical_bytes(self, tmp_path: Path) -> None:
        envelope_path, _, envelope = _make_envelope(tmp_path, count=2)
        b1, b2 = (p["blind_id"] for p in envelope["propositions"])

        outputs: list[dict[str, bytes]] = []
        for idx in (1, 2):
            run_dir = tmp_path / f"run_{idx}"
            _write_run_json(run_dir)
            gem_ans = tmp_path / f"gem_{idx}.jsonl"
            cla_ans = tmp_path / f"cla_{idx}.jsonl"
            _write_answers_jsonl(
                gem_ans,
                "score-gemini-001",
                [_score_obj(b1, score=80.0), _score_obj(b2, score=60.0, consensus="moderate")],
            )
            _write_answers_jsonl(
                cla_ans,
                "score-claude-001",
                [_score_obj(b1, score=82.0), _score_obj(b2, score=64.0, consensus="moderate")],
            )
            pkg3_score.check_scores(
                run_dir, gem_ans, "gemini", "gem-1", envelope_path=envelope_path
            )
            pkg3_score.check_scores(
                run_dir, cla_ans, "claude", "cla-1", envelope_path=envelope_path
            )
            audit = tmp_path / f"audit_{idx}.json"
            _write_audit_json(
                audit,
                [
                    {
                        "context_id": b1,
                        "citation_id": f"cit-{b1[:6]}-1",
                        "classified_tier": 2,
                        "doi": None,
                        "verification_source": "http",
                        "archive_url": None,
                        "status": "PASS",
                        "verified": True,
                    },
                    {
                        "context_id": b2,
                        "citation_id": f"cit-{b2[:6]}-1",
                        "classified_tier": 2,
                        "doi": None,
                        "verification_source": "http",
                        "archive_url": None,
                        "status": "PASS",
                        "verified": True,
                    },
                ],
            )
            pkg3_score.reconcile(run_dir, *_split_audit(audit), envelope_path=envelope_path)
            pkg3_score.check_stage4(run_dir, None)
            outputs.append(
                {
                    name: (run_dir / name).read_bytes()
                    for name in (
                        "scores_gemini.json",
                        "citations_gemini.json",
                        "scores_claude.json",
                        "citations_claude.json",
                        "reconciled.json",
                        "evaluations_batch_004.json",
                        "citations_batch_004.json",
                    )
                }
            )

        assert outputs[0] == outputs[1]
