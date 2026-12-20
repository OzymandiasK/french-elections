"""End-to-end offline tests for the `fe-pipeline` CLI (`french_elections.cli`).

Exercises every subcommand group (`polls`, `citations`, `blind`, `youtube`, `audit`, `export`,
`portraits`, and `validate-all`) via `typer.testing.CliRunner` with zero live network access,
including smoke tests against the real verified seed datasets in `data/`.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from PIL import Image
from typer.testing import CliRunner

from french_elections import cli
from french_elections.citations import CitationVerificationResult
from french_elections.config import DATA_DIR, DATA_RAW_DIR, SCHEMA_VERSION
from french_elections.exports import verify_bundle_manifest
from french_elections.ingestion.youtube import CaptionNotFoundError, TranscriptSegment
from french_elections.schemas import (
    AuditReport,
    BilingualText,
    Candidate,
    CandidateCoordinates,
    CandidatePolling,
    CandidateStatus,
    CandidateVeracitySummary,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    CrossModelScores,
    EvidenceTier,
    PolicyDomain,
)
from french_elections.typography import check_french_typography

runner = CliRunner()


# ---------------------------------------------------------------------------
# Reusable offline fixture builders
# ---------------------------------------------------------------------------


def _sample_citation_dict(
    cit_id: str = "cit-insee-2026",
    *,
    tier: int = 2,
    url: str = "https://www.insee.fr/fr/statistiques/8000001",
    venue: str = "INSEE",
    doi: str | None = None,
    disclosure: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build a valid Citation dictionary for offline CLI tests."""
    return {
        "id": cit_id,
        "title": "Évolution de la dette publique française",
        "authors": ["INSEE"],
        "year": 2026,
        "venue_or_institution": venue,
        "tier": tier,
        "doi": doi,
        "url": url,
        "archive_url": None,
        "verified_at": "2026-12-15T12:00:00Z",
        "verification_source": "http",
        "excerpt": None,
        "stance": "supporting",
        "orientation_disclosure": disclosure,
    }


def _sample_raw_claim_dict(
    claim_id: str = "claim-001",
    *,
    candidate_id: str = "lepen",
    domain: str = "budget_debt",
    claim_type: str = "empirical_fact",
    neutral_fr: str = "La dette publique française dépasse 110\u202f% du PIB en 2025.",
    neutral_en: str = "French public debt exceeds 110% of GDP in 2025.",
) -> dict[str, Any]:
    """Build a raw claim dictionary suitable for `fe-pipeline blind prepare`."""
    return {
        "claim_id": claim_id,
        "candidate_id": candidate_id,
        "domain": domain,
        "source_type": "official_program",
        "claim_type": claim_type,
        "verbatim_quote_fr": "Notre dette publique dépasse 110\u202f% du PIB.",
        "verbatim_quote_en": "Our public debt exceeds 110% of GDP.",
        "source_url": "https://example.org/program-2027",
        "archive_url": "https://web.archive.org/web/20261215/https://example.org/program-2027",
        "statement_date": "2026-11-15",
        "neutral_proposition": {
            "fr": neutral_fr,
            "en": neutral_en,
        },
        "grounded_citations": [_sample_citation_dict()],
    }


def _sample_evaluation_dict(
    *,
    score: float = 88.0,
    gemini_score: float = 90.0,
    claude_score: float = 86.0,
) -> dict[str, Any]:
    """Build a valid locked `ClaimEvaluation` dictionary with compliant FR typography."""
    return {
        "empirical_support_score": score,
        "consensus_strength": "high",
        "synthesis": {
            "fr": (
                "Les comptes nationaux de l'INSEE confirment ce constat\u202f: "
                "la dette dépasse 110\u202f% du PIB."
            ),
            "en": "INSEE national accounts confirm this finding: public debt exceeds 110% of GDP.",
        },
        "steelman": {
            "fr": (
                "L'ordre de grandeur reflète directement les séries trimestrielles "
                "publiées par l'INSEE."
            ),
            "en": "The magnitude directly reflects quarterly national accounts published by INSEE.",
        },
        "counter_evidence": {
            "fr": (
                "La dette nette des actifs financiers publics demeure sensiblement "
                "inférieure au ratio brut."
            ),
            "en": (
                "Net public debt accounting for financial assets remains notably lower "
                "than gross debt."
            ),
        },
        "schools_of_thought": [],
        "cross_model_scores": {
            "gemini_score": gemini_score,
            "claude_score": claude_score,
            "gemini_consensus": "high",
            "claude_consensus": "high",
            "reconciliation_triggered": False,
            "gemini_model_id": "gemini-2.5-pro",
            "claude_model_id": "claude-opus-4-1",
        },
        "evaluated_at": "2026-12-15T14:00:00Z",
    }


def _build_symmetric_claims() -> list[Claim]:
    """Create a perfectly symmetric 2-candidate x 8-domain verified Claim corpus."""
    claims: list[Claim] = []
    cit = Citation.model_validate(_sample_citation_dict())
    score_pairs = [
        (88.0, 90.0, 86.0),
        (72.0, 70.0, 74.0),
        (55.0, 52.0, 58.0),
        (32.0, 30.0, 34.0),
        (16.0, 15.0, 17.0),
        (82.0, 80.0, 84.0),
        (64.0, 62.0, 66.0),
        (45.0, 44.0, 46.0),
    ]
    for cand in ("lepen", "melenchon"):
        for idx, domain in enumerate(PolicyDomain):
            s_final, s_gem, s_cla = score_pairs[idx]
            claims.append(
                Claim(
                    id=f"claim-{cand}-{domain.value}",
                    blind_id=uuid4(),
                    candidate_id=cand,
                    domain=domain,
                    source_type=ClaimSourceType.OFFICIAL_PROGRAM,
                    claim_type=ClaimType.EMPIRICAL_FACT,
                    verbatim_quote_fr="Les données publiques montrent une tendance nette.",
                    verbatim_quote_en="Public data shows a clear trend.",
                    source_url="https://example.org/source",
                    statement_date="2026-11-20",
                    neutral_proposition=BilingualText(
                        fr="Les séries statistiques publiques confirment cette tendance.",
                        en="Public statistical series confirm this trend.",
                    ),
                    evaluation=ClaimEvaluation(
                        empirical_support_score=s_final,
                        consensus_strength=ConsensusStrength.HIGH,
                        synthesis=BilingualText(
                            fr="Synthèse appuyée par les séries publiques de référence.",
                            en="Synthesis supported by reference public statistics.",
                        ),
                        steelman=BilingualText(
                            fr="Interprétation charitable cohérente avec les séries INSEE.",
                            en="Charitable interpretation consistent with INSEE series.",
                        ),
                        counter_evidence=BilingualText(
                            fr="Des effets de périmètre nuancent toutefois la comparaison.",
                            en="Scope effects nonetheless nuance the comparison.",
                        ),
                        cross_model_scores=CrossModelScores(
                            gemini_score=s_gem,
                            claude_score=s_cla,
                            gemini_consensus=ConsensusStrength.HIGH,
                            claude_consensus=ConsensusStrength.HIGH,
                            reconciliation_triggered=False,
                        ),
                        evaluated_at=datetime(2026, 12, 15, 14, 0, tzinfo=UTC),
                    ),
                    citations=[cit],
                )
            )
    return claims


def _build_sample_candidate(candidate_id: str, name: str, party: str) -> Candidate:
    """Build a valid `Candidate` schema instance for bundle export tests."""
    return Candidate(
        id=candidate_id,
        name=name,
        party=party,
        status=CandidateStatus.ACTIVE,
        portrait_asset=f"/portraits/{candidate_id}.webp",
        polling=CandidatePolling(
            weighted_pct=25.0,
            as_of_date="2026-12-15",
            wave_count_90d=5,
            institute_count_90d=3,
            qualifying_waves_90d=5,
            qualifying_institutes_90d=3,
        ),
        coordinates=CandidateCoordinates(x=0.2, y=-0.1),
        veracity_summary=CandidateVeracitySummary(
            weighted_score=74.5,
            scored_claim_count=8,
        ),
    )


# ---------------------------------------------------------------------------
# 1. Help & subcommand registration
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        ["--help"],
        ["polls", "--help"],
        ["citations", "--help"],
        ["blind", "--help"],
        ["youtube", "--help"],
        ["audit", "--help"],
        ["export", "--help"],
        ["portraits", "--help"],
        ["validate-all", "--help"],
    ],
)
def test_cli_help_commands_succeed(args: list[str]) -> None:
    """Every root and subcommand group exposes valid `--help` output."""
    result = runner.invoke(cli.app, args)
    assert result.exit_code == 0, result.output
    assert "Usage:" in result.output


# ---------------------------------------------------------------------------
# 2. `fe-pipeline polls aggregate`
# ---------------------------------------------------------------------------


def test_polls_aggregate_real_seed_smoke_and_output(tmp_path: Path) -> None:
    """`polls aggregate` validates all 74 real seed polls and writes processed outputs."""
    out_dir = tmp_path / "processed"
    result = runner.invoke(
        cli.app,
        [
            "polls",
            "aggregate",
            "--polls-path",
            str(DATA_RAW_DIR / "polls_2027_seed.json"),
            "--as-of",
            "2026-12-15",
            "--withdrawn",
            "tondelier",
            "--output-dir",
            str(out_dir),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "lepen" in result.output
    assert "melenchon" in result.output
    assert "lisnard" in result.output
    assert "74" in result.output

    polls_out = out_dir / "polls.json"
    cands_out = out_dir / "candidates_polling.json"
    assert polls_out.is_file()
    assert cands_out.is_file()

    polls_payload = json.loads(polls_out.read_text(encoding="utf-8"))
    assert polls_payload["record_count"] == 74
    assert polls_payload["schema_version"] == SCHEMA_VERSION

    cands_payload = json.loads(cands_out.read_text(encoding="utf-8"))
    assert cands_payload["total_polls"] == 74
    by_id = {c["candidate_id"]: c for c in cands_payload["candidates"]}
    assert by_id["lepen"]["status"] == "active"
    assert by_id["tondelier"]["status"] == "withdrawn"
    assert by_id["lepen"]["polling"]["weighted_pct"] > 25.0


def test_polls_aggregate_rejects_bad_date_and_uncertified_pollster(tmp_path: Path) -> None:
    """`polls aggregate` exits non-zero on invalid dates or uncertified institutes."""
    bad_date = runner.invoke(cli.app, ["polls", "aggregate", "--as-of", "not-a-date"])
    assert bad_date.exit_code == 1

    bad_polls = tmp_path / "bad_polls.json"
    bad_polls.write_text(
        json.dumps(
            {
                "polls": [
                    {
                        "id": "rogue-1",
                        "pollster": "Twitter Poll Inc",
                        "commissioner": "Nobody",
                        "fieldwork_start": "2026-12-01",
                        "fieldwork_end": "2026-12-02",
                        "sample_size": 1000,
                        "sampling_method": "Online",
                        "margin_of_error": 3.1,
                        "hypothesis_label": "H1",
                        "source_url": "https://example.org/poll",
                        "results": [
                            {
                                "candidate_id": "lepen",
                                "candidate_name": "Marine Le Pen",
                                "voting_intention_pct": 30.0,
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    res = runner.invoke(cli.app, ["polls", "aggregate", "--polls-path", str(bad_polls)])
    assert res.exit_code == 1


# ---------------------------------------------------------------------------
# 3. `fe-pipeline citations verify`
# ---------------------------------------------------------------------------


def test_citations_verify_dry_run_real_calibration_and_briefs(tmp_path: Path) -> None:
    """`citations verify --dry-run` passes on real calibration and topic-brief seed datasets."""
    report_out = tmp_path / "cit_report.json"
    res_cal = runner.invoke(
        cli.app,
        [
            "citations",
            "verify",
            str(DATA_DIR / "calibration" / "benchmark_claims.json"),
            "--dry-run",
            "--out",
            str(report_out),
        ],
    )
    assert res_cal.exit_code == 0, res_cal.output
    report = json.loads(report_out.read_text(encoding="utf-8"))
    assert report["total"] == 84
    assert report["failed"] == 0

    res_briefs = runner.invoke(
        cli.app,
        [
            "citations",
            "verify",
            str(DATA_DIR / "seeds" / "topic_briefs_seed.json"),
            "--dry-run",
        ],
    )
    assert res_briefs.exit_code == 0, res_briefs.output


def test_citations_verify_dry_run_catches_tier4_and_bad_doi(tmp_path: Path) -> None:
    """`citations verify --dry-run` rejects missing Tier 4 disclosures, promotions, and bad DOIs."""
    bad_file = tmp_path / "bad_cits.json"
    bad_file.write_text(
        json.dumps(
            {
                "citations": [
                    _sample_citation_dict(
                        "cit-bad-doi",
                        doi="not-a-valid-doi",
                    ),
                    _sample_citation_dict(
                        "cit-unlabeled-t4",
                        tier=4,
                        url="https://www.institutmontaigne.org/expressions/note",
                        venue="Institut Montaigne",
                        disclosure=None,
                    ),
                    _sample_citation_dict(
                        "cit-promoted-thinktank",
                        tier=2,
                        url="https://tnova.fr/notes/test",
                        venue="Terra Nova",
                        disclosure={"fr": "Think tank.", "en": "Think tank."},
                    ),
                ]
            }
        ),
        encoding="utf-8",
    )
    res = runner.invoke(cli.app, ["citations", "verify", str(bad_file), "--dry-run"])
    assert res.exit_code == 1
    assert "3 failed" in res.output


def test_citations_verify_live_mode_mocked_offline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`citations verify --live --check-archive` delegates cleanly to `CitationGate`."""
    cits_file = tmp_path / "live_cits.json"
    cits_file.write_text(
        json.dumps({"citations": [_sample_citation_dict("cit-live-1")]}),
        encoding="utf-8",
    )

    seen_check_archive: list[bool] = []

    async def _fake_verify(
        self: Any,
        citation: Citation,
        *,
        check_archive: bool = False,
        claim_type: str | None = None,
    ) -> CitationVerificationResult:
        seen_check_archive.append(check_archive)
        return CitationVerificationResult(
            citation_id=citation.id,
            verified=True,
            normalized_doi=citation.doi,
            resolved_url=str(citation.url),
            archive_url="https://web.archive.org/web/20261215/https://www.insee.fr/fr/statistiques/8000001",
            verification_source="http",
            http_status=200,
            classified_tier=EvidenceTier.TIER_2,
            verified_citation=citation,
        )

    monkeypatch.setattr(cli.CitationGate, "verify_citation", _fake_verify)
    res = runner.invoke(
        cli.app,
        ["citations", "verify", str(cits_file), "--live", "--check-archive"],
    )
    assert res.exit_code == 0, res.output
    assert seen_check_archive == [True]
    assert "LIVE (CitationGate)" in res.output
    assert "1 passed" in res.output


def test_citations_verify_live_cellar_fallback_cli_flag_and_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`citations verify --live --cellar-fallback/--no-cellar-fallback` threads flag cleanly."""
    eurlex_url = "https://eur-lex.europa.eu/legal-content/FR/TXT/?uri=CELEX:32024R1263"
    cits_file = tmp_path / "eu_cits.json"
    cits_file.write_text(
        json.dumps(
            {
                "citations": [
                    _sample_citation_dict(
                        "cit-eu-1",
                        tier=2,
                        url=eurlex_url,
                        venue="EUR-Lex",
                    )
                ]
            }
        ),
        encoding="utf-8",
    )

    seen_flags: list[bool] = []

    async def _fake_verify(
        self: Any,
        citation: Citation,
        *,
        check_archive: bool = False,
        claim_type: str | None = None,
    ) -> CitationVerificationResult:
        seen_flags.append(self.enable_cellar_fallback)
        if not self.enable_cellar_fallback:
            return CitationVerificationResult(
                citation_id=citation.id,
                verified=False,
                resolved_url=str(citation.url),
                http_status=202,
                classified_tier=EvidenceTier.TIER_2,
                rejection_reasons=["URL resolution failed (HTTP 202 WAF challenge)"],
            )
        return CitationVerificationResult(
            citation_id=citation.id,
            verified=True,
            resolved_url=str(citation.url),
            verification_source="eurlex_cellar",
            http_status=200,
            classified_tier=EvidenceTier.TIER_2,
            cellar_fallback_used=True,
            cellar_celex_id="32024R1263",
            cellar_url="https://publications.europa.eu/resource/celex/32024R1263",
            cellar_http_status=200,
            notes=[
                "Verified via EU Publications Office CELLAR API fallback "
                "(celex_id=32024R1263, "
                "fallback_url=https://publications.europa.eu/resource/celex/32024R1263, "
                "cellar_http_status=200, direct_http_status=202)"
            ],
            verified_citation=citation,
        )

    monkeypatch.setattr(cli.CitationGate, "verify_citation", _fake_verify)
    report_out = tmp_path / "eu_report.json"

    res_on = runner.invoke(
        cli.app,
        ["citations", "verify", str(cits_file), "--live", "--out", str(report_out)],
    )
    assert res_on.exit_code == 0, res_on.output
    assert "PASS" in res_on.output
    assert "CELLAR" in res_on.output
    report = json.loads(report_out.read_text(encoding="utf-8"))
    assert report["cellar_fallback"] is True
    assert report["results"][0]["status"] == "PASS"
    assert report["results"][0]["cellar_fallback_used"] is True
    assert report["results"][0]["cellar_celex_id"] == "32024R1263"

    res_off = runner.invoke(
        cli.app,
        ["citations", "verify", str(cits_file), "--live", "--no-cellar-fallback"],
    )
    assert res_off.exit_code == 1
    assert seen_flags == [True, False]


# ---------------------------------------------------------------------------
# 4. `fe-pipeline blind prepare` & `fe-pipeline blind relink`
# ---------------------------------------------------------------------------


def test_blind_prepare_and_relink_roundtrip(tmp_path: Path) -> None:
    """Full blind prepare -> relink workflow preserves vault isolation and validates Claims."""
    raw_claims_path = tmp_path / "raw_claims.json"
    raw_claims_path.write_text(
        json.dumps({"claims": [_sample_raw_claim_dict("claim-debt-1")]}),
        encoding="utf-8",
    )
    envelope_path = tmp_path / "envelope.json"
    vault_path = tmp_path / "relink_vault.json"
    prompts_dir = tmp_path / "prompts"

    prep = runner.invoke(
        cli.app,
        [
            "blind",
            "prepare",
            str(raw_claims_path),
            "--batch-id",
            "batch-2026-12-test",
            "--out-envelope",
            str(envelope_path),
            "--vault",
            str(vault_path),
            "--prompts-dir",
            str(prompts_dir),
        ],
    )
    assert prep.exit_code == 0, prep.output
    assert envelope_path.is_file()
    assert vault_path.is_file()
    assert (os.stat(vault_path).st_mode & 0o777) == 0o600
    assert (prompts_dir / "batch-2026-12-test_steelman_prompt.md").is_file()
    assert (prompts_dir / "batch-2026-12-test_critique_prompt.md").is_file()

    envelope_data = json.loads(envelope_path.read_text(encoding="utf-8"))
    assert len(envelope_data["propositions"]) == 1
    blind_id = envelope_data["propositions"][0]["blind_id"]
    assert "candidate_id" not in envelope_data["propositions"][0]

    evals_path = tmp_path / "evals.json"
    evals_path.write_text(
        json.dumps({blind_id: _sample_evaluation_dict()}),
        encoding="utf-8",
    )
    cits_path = tmp_path / "cits.json"
    cits_path.write_text(
        json.dumps({blind_id: [_sample_citation_dict()]}),
        encoding="utf-8",
    )
    relinked_out = tmp_path / "relinked_claims.json"

    relink = runner.invoke(
        cli.app,
        [
            "blind",
            "relink",
            str(evals_path),
            str(cits_path),
            "--vault",
            str(vault_path),
            "--out",
            str(relinked_out),
        ],
    )
    assert relink.exit_code == 0, relink.output
    assert relinked_out.is_file()
    out_data = json.loads(relinked_out.read_text(encoding="utf-8"))
    assert out_data["record_count"] == 1
    assert out_data["records"][0]["id"] == "claim-debt-1"
    assert out_data["records"][0]["candidate_id"] == "lepen"
    assert out_data["records"][0]["evaluation"]["empirical_support_score"] == 88.0


def test_blind_prepare_blocks_identity_leak_and_normative(tmp_path: Path) -> None:
    """`blind prepare` rejects candidate identity leaks and normative claims by default."""
    leaked_path = tmp_path / "leaked.json"
    leaked_path.write_text(
        json.dumps(
            [
                _sample_raw_claim_dict(
                    "claim-leak",
                    neutral_fr=(
                        "Marine Le Pen affirme que la dette publique dépasse 110\u202f% du PIB."
                    ),
                )
            ]
        ),
        encoding="utf-8",
    )
    res_leak = runner.invoke(
        cli.app,
        [
            "blind",
            "prepare",
            str(leaked_path),
            "--batch-id",
            "b-leak",
            "--out-envelope",
            str(tmp_path / "env_leak.json"),
            "--vault",
            str(tmp_path / "vault_leak.json"),
        ],
    )
    assert res_leak.exit_code == 1
    assert not (tmp_path / "vault_leak.json").exists()

    norm_path = tmp_path / "normative.json"
    norm_path.write_text(
        json.dumps(
            [
                _sample_raw_claim_dict("claim-ok"),
                _sample_raw_claim_dict("claim-norm", claim_type="normative_value"),
            ]
        ),
        encoding="utf-8",
    )
    res_fail = runner.invoke(
        cli.app,
        [
            "blind",
            "prepare",
            str(norm_path),
            "--batch-id",
            "b-norm-fail",
            "--out-envelope",
            str(tmp_path / "env_nf.json"),
            "--vault",
            str(tmp_path / "vault_nf.json"),
        ],
    )
    assert res_fail.exit_code == 1

    res_skip = runner.invoke(
        cli.app,
        [
            "blind",
            "prepare",
            str(norm_path),
            "--batch-id",
            "b-norm-skip",
            "--out-envelope",
            str(tmp_path / "env_ns.json"),
            "--vault",
            str(tmp_path / "vault_ns.json"),
            "--skip-normative",
        ],
    )
    assert res_skip.exit_code == 0, res_skip.output


def test_blind_relink_rejects_incomplete_vault_and_unknown_blind_id(tmp_path: Path) -> None:
    """`blind relink` fails on missing vault evaluations or unknown blind_id keys."""
    raw_claims_path = tmp_path / "two_claims.json"
    raw_claims_path.write_text(
        json.dumps(
            [
                _sample_raw_claim_dict("claim-1", candidate_id="lepen"),
                _sample_raw_claim_dict("claim-2", candidate_id="melenchon"),
            ]
        ),
        encoding="utf-8",
    )
    envelope_path = tmp_path / "env.json"
    vault_path = tmp_path / "vault.json"
    prep = runner.invoke(
        cli.app,
        [
            "blind",
            "prepare",
            str(raw_claims_path),
            "--batch-id",
            "b-incomplete",
            "--out-envelope",
            str(envelope_path),
            "--vault",
            str(vault_path),
        ],
    )
    assert prep.exit_code == 0, prep.output
    props = json.loads(envelope_path.read_text(encoding="utf-8"))["propositions"]
    bid0 = props[0]["blind_id"]

    partial_evals = tmp_path / "partial_evals.json"
    partial_evals.write_text(json.dumps({bid0: _sample_evaluation_dict()}), encoding="utf-8")
    partial_cits = tmp_path / "partial_cits.json"
    partial_cits.write_text(json.dumps({bid0: [_sample_citation_dict()]}), encoding="utf-8")

    # Default --require-complete rejects partial relink
    res_fail = runner.invoke(
        cli.app,
        [
            "blind",
            "relink",
            str(partial_evals),
            str(partial_cits),
            "--vault",
            str(vault_path),
            "--out",
            str(tmp_path / "out_fail.json"),
        ],
    )
    assert res_fail.exit_code == 1

    # Explicit --allow-partial succeeds cleanly
    res_partial = runner.invoke(
        cli.app,
        [
            "blind",
            "relink",
            str(partial_evals),
            str(partial_cits),
            "--vault",
            str(vault_path),
            "--out",
            str(tmp_path / "out_partial.json"),
            "--allow-partial",
        ],
    )
    assert res_partial.exit_code == 0, res_partial.output

    # Unknown blind_id always fails
    unknown_evals = tmp_path / "unknown_evals.json"
    unknown_evals.write_text(
        json.dumps({str(uuid4()): _sample_evaluation_dict()}),
        encoding="utf-8",
    )
    res_unknown = runner.invoke(
        cli.app,
        [
            "blind",
            "relink",
            str(unknown_evals),
            str(partial_cits),
            "--vault",
            str(vault_path),
            "--out",
            str(tmp_path / "out_unknown.json"),
            "--allow-partial",
        ],
    )
    assert res_unknown.exit_code == 1


# ---------------------------------------------------------------------------
# 5. `fe-pipeline youtube verify-quote`
# ---------------------------------------------------------------------------


def test_youtube_verify_quote_vtt_and_json3_fixtures(tmp_path: Path) -> None:
    """`youtube verify-quote` verifies French quotes offline from VTT and JSON3 fixtures."""
    vtt_path = tmp_path / "interview.vtt"
    vtt_path.write_text(
        "WEBVTT\n\n"
        "00:01:58.000 --> 00:02:02.500\n"
        "Bonjour à tous, parlons maintenant du budget de l'État.\n\n"
        "00:02:02.500 --> 00:02:07.000\n"
        "La dette publique française atteint aujourd'hui plus de 110 pour cent du PIB.\n",
        encoding="utf-8",
    )
    json_out = tmp_path / "yt_result.json"
    res = runner.invoke(
        cli.app,
        [
            "youtube",
            "verify-quote",
            "https://www.youtube.com/watch?v=ZdgBdbhKZrU",
            "--quote-fr",
            "La dette publique française atteint aujourd'hui plus de 110 % du PIB",
            "--claimed-sec",
            "124.0",
            "--vtt-file",
            str(vtt_path),
            "--json-out",
            str(json_out),
        ],
    )
    assert res.exit_code == 0, res.output
    assert "VERIFIED" in res.output
    assert "https://www.youtube.com/watch?v=ZdgBdbhKZrU&t=122s" in res.output
    assert "https://www.youtube-nocookie.com/embed/ZdgBdbhKZrU?start=122" in res.output

    saved = json.loads(json_out.read_text(encoding="utf-8"))
    assert saved["verified"] is True
    assert saved["video_id"] == "ZdgBdbhKZrU"

    # Excess drift fails cleanly with exit code 1
    drift_res = runner.invoke(
        cli.app,
        [
            "youtube",
            "verify-quote",
            "https://youtu.be/ZdgBdbhKZrU",
            "--quote-fr",
            "La dette publique française atteint aujourd'hui plus de 110 % du PIB",
            "--claimed-sec",
            "300.0",
            "--vtt-file",
            str(vtt_path),
        ],
    )
    assert drift_res.exit_code == 1
    assert "timestamp_drift_exceeded" in drift_res.output

    # JSON3 fixture path
    json3_path = tmp_path / "interview.json3"
    json3_path.write_text(
        json.dumps(
            {
                "events": [
                    {
                        "tStartMs": 60000,
                        "dDurationMs": 4000,
                        "segs": [
                            {
                                "utf8": (
                                    "Le nucléaire représente environ 65 pour cent "
                                    "de l'électricité."
                                )
                            }
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    json3_res = runner.invoke(
        cli.app,
        [
            "youtube",
            "verify-quote",
            "https://www.youtube.com/watch?v=QiNez2-bmLc",
            "--quote-fr",
            "Le nucléaire représente environ 65 % de l'électricité",
            "--claimed-sec",
            "61.0",
            "--vtt-file",
            str(json3_path),
        ],
    )
    assert json3_res.exit_code == 0, json3_res.output
    assert "https://www.youtube-nocookie.com/embed/QiNez2-bmLc?start=60" in json3_res.output


def test_youtube_verify_quote_mocked_ytdlp_and_missing_captions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """`youtube verify-quote` delegates to `fetch_ytdlp_captions` when `--vtt-file` is omitted."""
    monkeypatch.setattr(
        cli,
        "fetch_ytdlp_captions",
        lambda url, lang="fr": [
            TranscriptSegment(
                start_sec=45.0,
                end_sec=49.5,
                text="Nous devons réduire le déficit public sous les trois pour cent.",
            )
        ],
    )
    ok_res = runner.invoke(
        cli.app,
        [
            "youtube",
            "verify-quote",
            "https://www.youtube.com/watch?v=FzzQgJntbqQ",
            "--quote-fr",
            "Nous devons réduire le déficit public sous les trois pour cent",
            "--claimed-sec",
            "46.0",
        ],
    )
    assert ok_res.exit_code == 0, ok_res.output
    assert "https://www.youtube.com/watch?v=FzzQgJntbqQ&t=45s" in ok_res.output

    def _raise_no_captions(url: str, lang: str = "fr") -> list[TranscriptSegment]:
        raise CaptionNotFoundError("No 'fr' captions")

    monkeypatch.setattr(cli, "fetch_ytdlp_captions", _raise_no_captions)
    err_res = runner.invoke(
        cli.app,
        [
            "youtube",
            "verify-quote",
            "https://www.youtube.com/watch?v=FzzQgJntbqQ",
            "--quote-fr",
            "Une citation quelconque",
            "--claimed-sec",
            "10.0",
        ],
    )
    assert err_res.exit_code == 1


# ---------------------------------------------------------------------------
# 6. `fe-pipeline audit run`
# ---------------------------------------------------------------------------


def test_audit_run_full_suite_passes_and_writes_report(tmp_path: Path) -> None:
    """`audit run` checks symmetry, calibration, framing, alpha, quiz, and typography."""
    claims = _build_symmetric_claims()
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(
        json.dumps([c.model_dump(mode="json") for c in claims], ensure_ascii=False),
        encoding="utf-8",
    )

    bench_path = DATA_DIR / "calibration" / "benchmark_claims.json"
    bench_data = json.loads(bench_path.read_text(encoding="utf-8"))
    observed: dict[str, dict[str, Any]] = {}
    for item in bench_data["claims"]:
        low = item.get("expected_support_min")
        high = item.get("expected_support_max")
        score = None if low is None or high is None else round((low + high) / 2.0, 2)
        observed[item["id"]] = {
            "empirical_support_score": score,
            "consensus_strength": item["expected_consensus_strength"],
        }
    obs_path = tmp_path / "observed.json"
    obs_path.write_text(json.dumps(observed), encoding="utf-8")

    framing_path = tmp_path / "framing.json"
    framing_path.write_text(
        json.dumps(
            {
                "pairs": [
                    {"id": "f1", "score_left": 70.0, "score_right": 71.0},
                    {"id": "f2", "score_left": 45.0, "score_right": 44.0},
                    {"id": "f3", "score_left": 82.0, "score_right": 80.0},
                ]
            }
        ),
        encoding="utf-8",
    )

    audit_out = tmp_path / "audit_report.json"
    res = runner.invoke(
        cli.app,
        [
            "audit",
            "run",
            "--claims",
            str(claims_path),
            "--benchmark",
            str(bench_path),
            "--benchmark-observed",
            str(obs_path),
            "--framing",
            str(framing_path),
            "--quiz",
            str(DATA_DIR / "seeds" / "quiz_items_seed.json"),
            "--report-id",
            "audit-test-01",
            "--out",
            str(audit_out),
        ],
    )
    assert res.exit_code == 0, res.output
    parsed_report = AuditReport.model_validate_json(audit_out.read_text(encoding="utf-8"))
    assert parsed_report.overall_passed is True
    assert parsed_report.coverage_symmetry.symmetry_index == pytest.approx(1.0)
    assert parsed_report.calibration_benchmark is not None
    assert parsed_report.calibration_benchmark.passed is True
    assert parsed_report.counterfactual_framing is not None
    assert parsed_report.counterfactual_framing.passed is True
    assert parsed_report.inter_rater_reliability is not None
    assert parsed_report.inter_rater_reliability.krippendorff_alpha > 0.95
    assert parsed_report.french_typography_issue_count == 0
    assert parsed_report.notes is not None
    assert "Quiz psychometric audit (passed)" in parsed_report.notes.en
    assert "directional bias" in parsed_report.notes.en
    assert check_french_typography(parsed_report.notes.fr) == []

    # Roundtrip contract: `audit run --out` feeds directly into `export bundle --audit-report`
    bundle_dir = tmp_path / "audit_export_bundle"
    exp_res = runner.invoke(
        cli.app,
        [
            "export",
            "bundle",
            "--out-dir",
            str(bundle_dir),
            "--claims",
            str(claims_path),
            "--audit-report",
            str(audit_out),
        ],
    )
    assert exp_res.exit_code == 0, exp_res.output
    assert (bundle_dir / "audit_report.json").is_file()
    assert verify_bundle_manifest(bundle_dir) == []


def test_audit_run_fails_on_framing_bias(tmp_path: Path) -> None:
    """`audit run` exits 1 when counterfactual framing delta breaches D17 limits."""
    bad_framing = tmp_path / "bad_framing.json"
    bad_framing.write_text(
        json.dumps([["f1", 85.0, 40.0], ["f2", 80.0, 35.0]]),
        encoding="utf-8",
    )
    res = runner.invoke(cli.app, ["audit", "run", "--framing", str(bad_framing)])
    assert res.exit_code == 1


def test_audit_run_framing_allows_contract_a_nullable_pairs(tmp_path: Path) -> None:
    """`_load_framing_pairs` preserves Contract A null scores while requiring key presence."""
    # 1. Doubly-null pairs pass with zero framing shift alongside tight numeric pairs
    clean_framing = tmp_path / "clean_nullable_framing.json"
    clean_framing.write_text(
        json.dumps(
            {
                "paired_scores": [
                    {"id": "cal-01", "score_left": 84.0, "score_right": 86.0},
                    {"id": "cal-25", "score_left": None, "score_right": None},
                    ["cal-12", None, None],
                    ["cal-05", 96.0, 95.0],
                ]
            }
        ),
        encoding="utf-8",
    )
    clean_out = tmp_path / "audit_clean_nullable.json"
    res_clean = runner.invoke(
        cli.app,
        [
            "audit",
            "run",
            "--framing",
            str(clean_framing),
            "--report-id",
            "audit-nullable-clean",
            "--out",
            str(clean_out),
        ],
    )
    assert res_clean.exit_code == 0, res_clean.output
    parsed_clean = AuditReport.model_validate_json(clean_out.read_text(encoding="utf-8"))
    assert parsed_clean.counterfactual_framing is not None
    assert parsed_clean.counterfactual_framing.sample_size == 4
    assert parsed_clean.counterfactual_framing.mean_framing_delta == pytest.approx(0.75)
    assert parsed_clean.counterfactual_framing.max_framing_delta == pytest.approx(2.0)
    assert parsed_clean.counterfactual_framing.passed is True

    # 2. Asymmetric (numeric, null) pair triggers 100-pt Contract A penalty, writes report, exits 1
    asym_framing = tmp_path / "asym_nullable_framing.json"
    asym_framing.write_text(
        json.dumps(
            {
                "paired_scores": [
                    {"id": "cal-01", "score_left": 84.0, "score_right": 84.0},
                    {"id": "cal-18", "score_left": None, "score_right": 80.5},
                ]
            }
        ),
        encoding="utf-8",
    )
    asym_out = tmp_path / "audit_asym_nullable.json"
    res_asym = runner.invoke(
        cli.app,
        [
            "audit",
            "run",
            "--framing",
            str(asym_framing),
            "--report-id",
            "audit-nullable-asym",
            "--out",
            str(asym_out),
        ],
    )
    assert res_asym.exit_code == 1
    parsed_asym = AuditReport.model_validate_json(asym_out.read_text(encoding="utf-8"))
    assert parsed_asym.counterfactual_framing is not None
    assert parsed_asym.counterfactual_framing.max_framing_delta == pytest.approx(100.0)
    assert parsed_asym.counterfactual_framing.mean_framing_delta == pytest.approx(50.0)
    assert parsed_asym.counterfactual_framing.passed is False
    assert parsed_asym.overall_passed is False

    # 3. Missing key (as opposed to explicit null) still fails fast
    missing_key = tmp_path / "missing_key_framing.json"
    missing_key.write_text(
        json.dumps({"pairs": [{"id": "cal-01", "score_left": 80.0}]}),
        encoding="utf-8",
    )
    res_missing = runner.invoke(cli.app, ["audit", "run", "--framing", str(missing_key)])
    assert res_missing.exit_code == 1
    assert "score_left" in res_missing.output

    # 4. Boolean score value rejected cleanly
    bool_score = tmp_path / "bool_framing.json"
    bool_score.write_text(
        json.dumps({"pairs": [{"id": "cal-01", "score_left": True, "score_right": 80.0}]}),
        encoding="utf-8",
    )
    res_bool = runner.invoke(cli.app, ["audit", "run", "--framing", str(bool_score)])
    assert res_bool.exit_code == 1


def test_audit_run_documented_domains_partial_program_symmetry(tmp_path: Path) -> None:
    """`audit run --documented-domains` excludes non-blocking `partial_program:` notes from fail."""
    claims = _build_symmetric_claims()
    partial_domains = ["budget_debt", "economy_tax", "education", "europe_foreign"]
    cit = Citation.model_validate(_sample_citation_dict())
    for dom in partial_domains:
        claims.append(
            Claim(
                id=f"claim-riner-{dom}",
                blind_id=uuid4(),
                candidate_id="riner",
                domain=PolicyDomain(dom),
                source_type=ClaimSourceType.PUBLIC_STATEMENT,
                claim_type=ClaimType.EMPIRICAL_FACT,
                verbatim_quote_fr="Une proposition documentée à 100\u202f%.",
                verbatim_quote_en="A documented proposition at 100%.",
                source_url="https://example.org/riner",
                statement_date=date(2026, 11, 20),
                neutral_proposition=BilingualText(
                    fr="Proposition documentée neutre sur ce domaine.",
                    en="Neutral documented proposition on this domain.",
                ),
                evaluation=ClaimEvaluation.model_validate(_sample_evaluation_dict()),
                citations=[cit],
            )
        )

    claims_path = tmp_path / "claims_with_partial.json"
    claims_path.write_text(
        json.dumps([c.model_dump(mode="json") for c in claims], ensure_ascii=False),
        encoding="utf-8",
    )

    # Without --documented-domains: riner's 4 undocumented domains trigger blocking gaps
    res_no_doc = runner.invoke(cli.app, ["audit", "run", "--claims", str(claims_path)])
    assert res_no_doc.exit_code == 1

    # With --documented-domains: passes with symmetry_index == 1.0 and 1 non-blocking partial note
    doc_domains_path = tmp_path / "documented_domains.json"
    doc_domains_path.write_text(
        json.dumps({"riner": partial_domains}),
        encoding="utf-8",
    )
    audit_out = tmp_path / "audit_partial_ok.json"
    res_ok = runner.invoke(
        cli.app,
        [
            "audit",
            "run",
            "--claims",
            str(claims_path),
            "--documented-domains",
            str(doc_domains_path),
            "--report-id",
            "audit-v0.2.0-partial-test",
            "--corpus-version",
            "0.2.0",
            "--out",
            str(audit_out),
        ],
    )
    assert res_ok.exit_code == 0, res_ok.output
    assert "partial_program=1" in res_ok.output
    parsed = AuditReport.model_validate_json(audit_out.read_text(encoding="utf-8"))
    assert parsed.overall_passed is True
    assert parsed.corpus_version == "0.2.0"
    assert parsed.coverage_symmetry.symmetry_index == pytest.approx(1.0)
    assert parsed.coverage_symmetry.min_claims_per_candidate == 4
    assert parsed.coverage_symmetry.max_claims_per_candidate == 8
    assert parsed.coverage_symmetry.gaps == [
        "partial_program:riner:4/8_domains:"
        "undocumented=energy_climate,health,immigration,security_justice"
    ]

    # Invalid domain name in --documented-domains fails cleanly
    bad_domains_path = tmp_path / "bad_documented_domains.json"
    bad_domains_path.write_text(
        json.dumps({"riner": ["not_a_real_domain"]}),
        encoding="utf-8",
    )
    res_bad = runner.invoke(
        cli.app,
        [
            "audit",
            "run",
            "--claims",
            str(claims_path),
            "--documented-domains",
            str(bad_domains_path),
        ],
    )
    assert res_bad.exit_code == 1
    assert "Unknown PolicyDomain" in res_bad.output


# ---------------------------------------------------------------------------
# 7. `fe-pipeline export bundle`
# ---------------------------------------------------------------------------


def test_export_bundle_full_release_with_manifest_verification(tmp_path: Path) -> None:
    """`export bundle` creates JSON/CSV/Parquet/BibTeX/APA files + verified SHA-256 manifest."""
    claims = _build_symmetric_claims()[:2]
    candidates = [
        _build_sample_candidate("lepen", "Marine Le Pen", "Rassemblement national"),
        _build_sample_candidate("melenchon", "Jean-Luc Mélenchon", "La France insoumise"),
    ]
    cands_path = tmp_path / "candidates.json"
    cands_path.write_text(
        json.dumps([c.model_dump(mode="json") for c in candidates], ensure_ascii=False),
        encoding="utf-8",
    )
    claims_path = tmp_path / "claims.json"
    claims_path.write_text(
        json.dumps([c.model_dump(mode="json") for c in claims], ensure_ascii=False),
        encoding="utf-8",
    )

    bundle_dir = tmp_path / "release_bundle"
    res = runner.invoke(
        cli.app,
        [
            "export",
            "bundle",
            "--out-dir",
            str(bundle_dir),
            "--polls",
            str(DATA_RAW_DIR / "polls_2027_seed.json"),
            "--candidates",
            str(cands_path),
            "--claims",
            str(claims_path),
            "--topic-briefs",
            str(DATA_DIR / "seeds" / "topic_briefs_seed.json"),
            "--quiz-items",
            str(DATA_DIR / "seeds" / "quiz_items_seed.json"),
        ],
    )
    assert res.exit_code == 0, res.output
    assert verify_bundle_manifest(bundle_dir) == []
    for expected in (
        "candidates.json",
        "candidates.csv",
        "candidates.parquet",
        "polls.json",
        "polls.csv",
        "polls.parquet",
        "claims.json",
        "claims.csv",
        "claims.parquet",
        "topic_briefs.json",
        "quiz_items.json",
        "citations.bib",
        "citations_apa.txt",
        "manifest.json",
    ):
        assert (bundle_dir / expected).is_file(), f"Missing {expected}"


# ---------------------------------------------------------------------------
# 8. `fe-pipeline portraits seals` & `fe-pipeline portraits render`
# ---------------------------------------------------------------------------


def test_portraits_seals_and_render(tmp_path: Path) -> None:
    """`portraits seals` generates A–L guilloché SVGs and `portraits render` creates plates."""
    seals_dir = tmp_path / "seals"
    res_seals = runner.invoke(
        cli.app,
        ["portraits", "seals", "--preset", "revue", "--out-dir", str(seals_dir)],
    )
    assert res_seals.exit_code == 0, res_seals.output
    for letter in "abcdefghijkl":
        svg_path = seals_dir / f"seal_{letter}.svg"
        assert svg_path.is_file()
        svg_text = svg_path.read_text(encoding="utf-8")
        assert "<svg" in svg_text
        assert "#EFEAE0" in svg_text  # La Revue vellum masked ground
        assert "#9B2226" in svg_text  # La Revue carmine accent

    bad_preset = runner.invoke(
        cli.app,
        ["portraits", "seals", "--preset", "nonexistent", "--out-dir", str(seals_dir)],
    )
    assert bad_preset.exit_code == 1

    # Synthetic RGB source image for parameterized portrait rendering
    src_img = tmp_path / "source.png"
    Image.new("RGB", (300, 400), color=(140, 120, 105)).save(src_img)
    out_plate = tmp_path / "plate.webp"

    res_render = runner.invoke(
        cli.app,
        [
            "portraits",
            "render",
            "--input",
            str(src_img),
            "--output",
            str(out_plate),
            "--preset",
            "instrument",
            "--engraving-mode",
            "stipple",
            "--size",
            "128",
            "--format",
            "WEBP",
        ],
    )
    assert res_render.exit_code == 0, res_render.output
    assert out_plate.is_file()
    with Image.open(out_plate) as rendered:
        assert rendered.size == (128, 128)


# ---------------------------------------------------------------------------
# 9. `fe-pipeline validate-all`
# ---------------------------------------------------------------------------


def test_validate_all_real_data_tree_passes() -> None:
    """`validate-all` passes all 11 integrity checks cleanly on the real repository `data/` tree."""
    res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(DATA_DIR)])
    assert res.exit_code == 0, res.output
    normalized = " ".join(res.output.split())
    assert "0 failed" in normalized
    # v0.3.1: one deepen item is below the variance rule D20 with an owner exception
    # (retrieval-v1 deviation 22), so the stance seed check is WARN, not PASS.
    assert "10 passed, 1 warnings" in normalized
    assert "Contract A nullable" in normalized
    assert "quiz_tier=all_40" in normalized
    assert "24 deepen var>=0.15" in normalized
    assert "owner exception (retrieval-v1 deviation 22" in normalized
    assert "claims=151" in normalized  # v0.3.3: 3 duplicates removed (deviation 37)
    assert "141 archived" in normalized
    assert "parliamentary=8" in normalized


def test_validate_all_catches_errors_and_handles_optional_quiz(tmp_path: Path) -> None:
    """`validate-all` detects broken JSON, typography errors, `@CNEWS`, and skips absent quiz."""
    raw = tmp_path / "raw"
    cal = tmp_path / "calibration"
    seeds = tmp_path / "seeds"
    raw.mkdir()
    cal.mkdir()
    seeds.mkdir()

    # Clean minimal tree without quiz_items_seed.json -> passes with SKIP on quiz
    (raw / "candidates_2027_seed.json").write_text(
        json.dumps(
            {
                "candidates": [
                    {
                        "id": "lepen",
                        "name": "Marine Le Pen",
                        "current_role_fr": "Députée\u202f; candidate déclarée.",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ok_res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert ok_res.exit_code == 0, ok_res.output
    assert "SKIP" in ok_res.output

    # Inject disallowed `@CNEWS` handle trap and French typography defect -> exits 1
    (raw / "youtube_channel_roster.json").write_text(
        json.dumps({"channels": [{"handle": "@CNEWS"}], "smoke_test_videos": []}),
        encoding="utf-8",
    )
    (seeds / "bad_typo.json").write_text(
        json.dumps({"note": {"fr": "Un chiffre : 10% sans espace fine !"}}),
        encoding="utf-8",
    )
    fail_res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert fail_res.exit_code == 1
    assert "FAIL" in fail_res.output


def test_validate_all_catches_slug_mismatch_and_broken_json(tmp_path: Path) -> None:
    """`validate-all` flags broken JSON, invalid portrait credit fields, and imbalanced quiz."""
    raw = tmp_path / "raw"
    seeds = tmp_path / "seeds"
    raw.mkdir()
    seeds.mkdir()

    (raw / "broken.json").write_text("{not valid json", encoding="utf-8")
    (raw / "portrait_sources.json").write_text(
        json.dumps(
            {
                "portraits": [
                    {
                        "candidate_id": "BAD SLUG!",
                        "name": "Test",
                        "author": "",
                        "license": "CC BY 4.0",
                        "source_url": "not-a-url",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (seeds / "quiz_items_seed.json").write_text(
        json.dumps(
            {
                "quiz_items": [
                    {
                        "id": "q-1",
                        "tier": "core_15",
                        "domain": "economy_tax",
                        "statement": {"fr": "Proposition un.", "en": "Statement one."},
                        "axis_weights": {"x": 1.0, "y": 0.0},
                        "polarity": 1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert res.exit_code == 1
    assert "JSON Syntax" in res.output
    assert "Portrait Credit Schema" in res.output
    assert "Core-15 Quiz & Polarity" in res.output


def test_validate_all_catches_missing_polled_slug_in_parl_or_portraits_and_tier4_brief(
    tmp_path: Path,
) -> None:
    """`validate-all` enforces polled slugs across parl/portraits and Tier 1-3 on TopicBriefs."""
    raw = tmp_path / "raw"
    seeds = tmp_path / "seeds"
    raw.mkdir()
    seeds.mkdir()

    # Copy real polls & candidates seeds, but drop `riner` from portrait_sources and parl IDs
    (raw / "polls_2027_seed.json").write_text(
        (DATA_RAW_DIR / "polls_2027_seed.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (raw / "candidates_2027_seed.json").write_text(
        (DATA_RAW_DIR / "candidates_2027_seed.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    portraits_data = json.loads(
        (DATA_RAW_DIR / "portrait_sources.json").read_text(encoding="utf-8")
    )
    portraits_data["portraits"] = [
        p for p in portraits_data["portraits"] if p["candidate_id"] != "riner"
    ]
    (raw / "portrait_sources.json").write_text(
        json.dumps(portraits_data, ensure_ascii=False),
        encoding="utf-8",
    )

    parl_data = json.loads((DATA_RAW_DIR / "parliamentary_ids.json").read_text(encoding="utf-8"))
    parl_data["candidates"] = [
        c for c in parl_data["candidates"] if c["candidate_id"] != "riner"
    ]
    (raw / "parliamentary_ids.json").write_text(
        json.dumps(parl_data, ensure_ascii=False),
        encoding="utf-8",
    )

    # Inject a Tier 4 citation into a TopicBrief (violates strictly Tier 1-3 rule)
    (seeds / "topic_briefs_seed.json").write_text(
        json.dumps(
            {
                "topic_briefs": [
                    {
                        "id": "brief-t4-test",
                        "slug": "brief-t4-test",
                        "domain": "budget_debt",
                        "title": {"fr": "Dette publique", "en": "Public debt"},
                        "scientific_question": {
                            "fr": "Quelle trajectoire budgétaire\u202f?",
                            "en": "What fiscal trajectory?",
                        },
                        "consensus_summary": {
                            "fr": "Synthèse scientifique de référence.",
                            "en": "Reference scientific synthesis.",
                        },
                        "empirical_range": {
                            "unit": "% du PIB / % of GDP",
                            "low": 1.0,
                            "high": 2.0,
                        },
                        "schools_of_thought": [],
                        "citations": [
                            _sample_citation_dict(
                                "cit-t4-brief",
                                tier=4,
                                url="https://www.institutmontaigne.org/expressions/note",
                                venue="Institut Montaigne",
                                disclosure={
                                    "fr": "Think tank libéral.",
                                    "en": "Market-liberal think tank.",
                                },
                            )
                        ],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert res.exit_code == 1
    assert "parliamentary_ids.json" in res.output
    assert "portrait_sources.json" in res.output
    assert "riner" in res.output
    assert "Tier 1–3" in res.output


def test_validate_all_excludes_raw_youtube_asr_matched_text_but_lints_editorial_fr(
    tmp_path: Path,
) -> None:
    """Raw YouTube ASR `matched_text_fr` audit telemetry is excluded; editorial FR is strict."""
    raw = tmp_path / "raw"
    raw.mkdir()

    # Raw ASR caption text has normal ASCII spaces before '%' and '?' (not editorial prose),
    # while editorial fields (`verbatim_quote_fr`, `neutral_proposition.fr`) obey Imprimerie nat.
    (raw / "claims_batch_sample.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "youtube_verification_audit": [
                        {
                            "claim_id": "clm-yt-1",
                            "matched_text_fr": "C'est 5 % seulement ? Oui, 11 % de profs !",
                        }
                    ]
                },
                "claims": [
                    {
                        "id": "clm-yt-1",
                        "verbatim_quote_fr": "C'est 5\u202f% seulement\u202f?",
                        "neutral_proposition": {
                            "fr": "La part évoquée est de 5\u202f%\u202f: évaluation empirique.",
                            "en": "The cited share is 5%: empirical assessment.",
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    ok_res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert ok_res.exit_code == 0, ok_res.output
    assert "0 issues" in ok_res.output

    # Editorial `verbatim_quote_fr` with missing narrow no-break space MUST still fail!
    (raw / "claims_batch_sample.json").write_text(
        json.dumps(
            {
                "metadata": {
                    "youtube_verification_audit": [
                        {
                            "claim_id": "clm-yt-1",
                            "matched_text_fr": "C'est 5 % seulement ?",
                        }
                    ]
                },
                "claims": [
                    {
                        "id": "clm-yt-1",
                        "verbatim_quote_fr": "C'est 5 % seulement ?",
                        "neutral_proposition": {
                            "fr": "Proposition neutre : 5 % sans espace fine.",
                            "en": "Neutral proposition.",
                        },
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    fail_res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert fail_res.exit_code == 1
    assert "French Micro-Typography" in fail_res.output


def test_validate_all_enforces_contract_a_stances_variance_and_claim_revisions(
    tmp_path: Path,
) -> None:
    """`validate-all` catches Contract A violations, low deepen variance, and bad revisions."""
    raw = tmp_path / "raw"
    cal = tmp_path / "calibration"
    seeds = tmp_path / "seeds"
    processed = tmp_path / "processed"
    for folder in (raw, cal, seeds, processed):
        folder.mkdir()

    # 1. Contract A violation: insufficient_data with legacy numeric bounds
    (cal / "benchmark_claims.json").write_text(
        json.dumps(
            {
                "claims": [
                    {
                        "id": "cal-bad-contract-a",
                        "domain": "energy_climate",
                        "expected_support_min": 42,
                        "expected_support_max": 58,
                        "expected_support_tier": "mixed_nuanced",
                        "expected_consensus_strength": "insufficient_data",
                        "citations": [_sample_citation_dict()],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    # 2. Quiz + Candidate stances seed with zero-variance deepen item (< 0.15)
    (seeds / "quiz_items_seed.json").write_text(
        json.dumps(
            {
                "quiz_items": [
                    {
                        "id": "q-deep-flat",
                        "tier": "deepen_pool",
                        "domain": "economy_tax",
                        "statement": {"fr": "Proposition uniforme.", "en": "Uniform statement."},
                        "axis_weights": {"x": 1.0, "y": 0.0},
                        "polarity": 1,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (seeds / "candidate_stances_seed.json").write_text(
        json.dumps(
            {
                "schema_version": "0.2.0",
                "as_of_date": "2026-12-16",
                "quiz_tier": "deepen_pool",
                "metadata": {"active_candidate_ids": ["lepen", "melenchon"]},
                "stances_by_quiz_item": {
                    "q-deep-flat": [
                        {
                            "candidate_id": "lepen",
                            "stance": 0.5,
                            "source_urls": ["https://example.org/lepen"],
                        },
                        {
                            "candidate_id": "melenchon",
                            "stance": 0.5,
                            "source_urls": ["https://example.org/melenchon"],
                        },
                    ]
                },
            }
        ),
        encoding="utf-8",
    )

    # 3. Processed claims.json with malformed revision entry (missing required bilingual reason)
    bad_claim = _build_symmetric_claims()[0].model_dump(mode="json")
    bad_claim["revisions"] = [{"revision_id": "rev-bad", "revised_at": "2026-12-16T00:00:00Z"}]
    (processed / "claims.json").write_text(
        json.dumps({"records": [bad_claim]}, ensure_ascii=False),
        encoding="utf-8",
    )

    res = runner.invoke(cli.app, ["validate-all", "--data-dir", str(tmp_path)])
    assert res.exit_code == 1
    normalized = " ".join(res.output.split())
    assert "Contract A" in normalized
    assert "Candidate Stances Seed" in normalized
    assert "deepen stance variance" in normalized
    assert "Processed Corpus & Provenance" in normalized


def test_citations_verify_uses_the_claim_type_for_legal_tiers(tmp_path: Path) -> None:
    """P3-13 (question-specific tiers): the gate needs the claim type (v0.3.3 review)."""
    from french_elections import cli as cli_mod

    legal = {
        "id": "cit-lf",
        "url": "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006308291",
        "title": "Code général des impôts, article 197",
        "tier": 1,
        "venue_or_institution": "Légifrance",
    }
    claims = {"records": [{"id": "clm-x", "claim_type": "fiscal_legal_feasibility",
                           "citations": [legal]}]}  # fmt: skip
    entries = cli_mod._extract_citations_from_payload(claims)
    types = cli_mod._claim_types_by_context(claims)
    assert types == {"clm-x": "fiscal_legal_feasibility"}
    ctx, raw = entries[0]
    assert cli_mod._verify_citation_dry_run(ctx, raw, types.get(ctx))["classified_tier"] == 1
    assert cli_mod._verify_citation_dry_run(ctx, raw)["classified_tier"] == 2

    blind = {"items": [{"blind_id": "b-1", "citations": [legal]}]}
    envelope = tmp_path / "envelope.json"
    envelope.write_text(
        json.dumps(
            {"propositions": [{"blind_id": "b-1", "claim_type": "fiscal_legal_feasibility"}]}
        ),
        encoding="utf-8",
    )
    assert cli_mod._claim_types_by_context(blind, envelope) == {"b-1": "fiscal_legal_feasibility"}
