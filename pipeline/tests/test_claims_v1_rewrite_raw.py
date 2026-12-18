"""Offline tests for Package 2 (masked rewriting, meaning check, and raw claims)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from french_elections.blinding import create_blind_batch, relink_locked_evaluations
from french_elections.claims_v1 import raw, rewrite
from french_elections.retrieval import core
from french_elections.schemas import (
    BilingualText,
    Citation,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    EvidenceTier,
    PolicyDomain,
)


def _identity() -> dict[str, object]:
    return {
        "candidates": {
            "attal": {
                "candidate": ["Gabriel Attal", "Gabriel"],
                "party": ["Renaissance", "EPR"],
                "allies": [],
                "offices": ["ancien Premier ministre"],
                "cities": [],
                "books": [],
                "slogans": ["Prenons un temps d'avance"],
            },
            "melenchon": {
                "candidate": ["Jean-Luc Mélenchon", "Mélenchon"],
                "party": ["La France insoumise", "LFI"],
                "allies": [],
                "offices": [],
                "cities": [],
                "books": [],
                "slogans": ["L'Avenir en commun"],
            },
        }
    }


def _seed_pool(run_dir: Path) -> list[dict[str, object]]:
    run_info = {
        "run_id": "test-run",
        "seed": "fe-retrieval-v1-2026-12-18",
        "t0": "2026-12-18T00:00:00+01:00",
    }
    core.write_json(run_dir / "run.json", run_info)
    core.lock(run_dir, "run.json")

    rows = [
        {
            "claim_key": "c-000000000001",
            "candidate_id": "attal",
            "domain": PolicyDomain.BUDGET_DEBT.value,
            "item_id": "q-core-03",
            "passage_id": "p-0000000000000001",
            "doc_id": "d-0000000000000001",
            "url": "https://attalpresident.fr/budget",
            "date": "2026-11-10",
            "level": "S2",
            "extract": (
                "Gabriel Attal et Renaissance affirment sur https://attalpresident.fr/budget "
                "que la dépense publique a atteint 57 % du PIB en 2024."
            ),
            "stream": "O",
            "video_id": None,
            "video_time_seconds": None,
        },
        {
            "claim_key": "c-000000000002",
            "candidate_id": "melenchon",
            "domain": PolicyDomain.ENERGY_CLIMATE.value,
            "item_id": "q-core-05",
            "passage_id": "p-0000000000000002",
            "doc_id": "d-0000000000000002",
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=125",
            "date": "2026-10-05",
            "level": "S1",
            "extract": (
                "Jean-Luc Mélenchon déclare que sortir du nucléaire permet de financer "
                "100 % d'énergies renouvelables d'ici 2050."
            ),
            "stream": "V",
            "video_id": "dQw4w9WgXcQ",
            "video_time_seconds": 125,
        },
        {
            "claim_key": "c-000000000003",
            "candidate_id": "attal",
            "domain": PolicyDomain.ECONOMY_TAX.value,
            "item_id": "q-core-02",
            "passage_id": "p-0000000000000003",
            "doc_id": "d-0000000000000003",
            "url": "https://www.assemblee-nationale.fr/speech/1",
            "date": "2026-09-01",
            "level": "S1",
            "extract": "La baisse des impôts de production augmente l'investissement industriel.",
            "stream": "P",
            "video_id": None,
            "video_time_seconds": None,
        },
    ]
    core.write_jsonl(run_dir / "claims_pool.jsonl", rows)
    core.lock(run_dir, "claims_pool.jsonl")
    return rows


def _write_answers(path: Path, entries: list[tuple[str, str, list[dict[str, object]]]]) -> None:
    rows = []
    for custom_id, status, payload_lines in entries:
        body = "\n".join(json.dumps(item, ensure_ascii=False) for item in payload_lines)
        rows.append(
            {
                "custom_id": custom_id,
                "type": status,
                "text": f"```jsonl\n{body}\n```",
            }
        )
    core.write_jsonl(path, rows)


def test_rewrite_batches_masking_determinism_and_locks(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    identity = _identity()

    out_a = tmp_path / "batches_a"
    out_b = tmp_path / "batches_b"
    manifest_a = rewrite.build_rewrite_batches(run_dir, out_a, identity, batch_size=2)
    manifest_b = rewrite.build_rewrite_batches(run_dir, out_b, identity, batch_size=2)

    assert manifest_a == manifest_b
    assert manifest_a == [
        {"batch": "rewrite-001", "claims": 2},
        {"batch": "rewrite-002", "claims": 1},
    ]

    for rel in (
        "rewrite-001/INSTRUCTION.md",
        "rewrite-001/tasks.jsonl",
        "rewrite-002/INSTRUCTION.md",
        "rewrite-002/tasks.jsonl",
    ):
        assert (out_a / rel).read_bytes() == (out_b / rel).read_bytes()

    instruction = (out_a / "rewrite-001/INSTRUCTION.md").read_text(encoding="utf-8")
    assert "empirical_fact" in instruction
    assert "causal_policy" in instruction
    assert "fiscal_legal_feasibility" in instruction
    assert "normative_value" in instruction
    assert "normative" in instruction

    all_tasks = list(core.read_jsonl(out_a / "rewrite-001/tasks.jsonl")) + list(
        core.read_jsonl(out_a / "rewrite-002/tasks.jsonl")
    )
    assert len(all_tasks) == 3
    by_key = {row["claim_key"]: row for row in all_tasks}
    assert set(by_key["c-000000000001"]) == {"claim_key", "domain", "extract_masked"}
    masked_1 = by_key["c-000000000001"]["extract_masked"]
    assert "[CANDIDAT]" in masked_1
    assert "[PARTI]" in masked_1
    assert "[LIEN]" in masked_1
    assert "Attal" not in masked_1
    assert "Renaissance" not in masked_1
    assert "https://" not in masked_1

    # Tamper lock check
    (run_dir / "claims_pool.jsonl").write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="changed after the lock"):
        rewrite.build_rewrite_batches(run_dir, tmp_path / "batches_c", identity)


def test_check_rewrite_validation_and_rejects(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    answers_path = tmp_path / "rewrite_answers.jsonl"

    _write_answers(
        answers_path,
        [
            (
                "rewrite-002",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000003",
                        "proposition_fr": (
                            "La baisse des impôts de production augmente "
                            "l'investissement industriel."
                        ),
                        "proposition_en": (
                            "Lowering production taxes increases industrial investment."
                        ),
                        "quote_en": ("Lowering production taxes increases industrial investment."),
                        "claim_type": "causal_policy",
                    },
                    # Duplicate
                    {
                        "claim_key": "c-000000000003",
                        "proposition_fr": "Doublon.",
                        "proposition_en": "Duplicate.",
                        "quote_en": "Duplicate.",
                        "claim_type": "causal_policy",
                    },
                    # Unknown key
                    {
                        "claim_key": "c-unknown",
                        "proposition_fr": "Proposition valide.",
                        "proposition_en": "Valid proposition.",
                        "quote_en": "Valid quote.",
                        "claim_type": "empirical_fact",
                    },
                ],
            ),
            (
                "rewrite-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "proposition_fr": "La dépense publique a atteint 57 % du PIB en 2024.",
                        "proposition_en": "Public spending reached 57% of GDP in 2024.",
                        "quote_en": (
                            "[CANDIDAT] and [PARTI] state that public spending "
                            "reached 57% of GDP in 2024."
                        ),
                        "claim_type": "empirical_fact",
                    },
                    # Identity leak in English proposition -> rejected
                    {
                        "claim_key": "c-000000000002",
                        "proposition_fr": (
                            "Sortir du nucléaire finance 100 % de renouvelables d'ici 2050."
                        ),
                        "proposition_en": (
                            "Jean-Luc Mélenchon claims phasing out nuclear "
                            "funds 100% renewables by 2050."
                        ),
                        "quote_en": "Phasing out nuclear funds 100% renewables by 2050.",
                        "claim_type": "fiscal_legal_feasibility",
                    },
                ],
            ),
        ],
    )

    summary = rewrite.check_rewrite(run_dir, answers_path)
    assert summary["kept"] == 2
    assert summary["rejected"] == 3
    core.check_lock(run_dir, "rewrites.jsonl")

    rewrites = list(core.read_jsonl(run_dir / "rewrites.jsonl"))
    assert [r["claim_key"] for r in rewrites] == ["c-000000000001", "c-000000000003"]

    rejects = list(core.read_jsonl(run_dir / "rewrites.rejected.jsonl"))
    reasons = [r["reason"] for r in rejects]
    assert "identity_leak" in reasons
    assert "duplicate" in reasons
    assert "unknown_claim_key" in reasons


def test_check_rewrite_rejects_normative_bad_type_empty_and_missing(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    answers_path = tmp_path / "answers.jsonl"

    _write_answers(
        answers_path,
        [
            (
                "rewrite-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "proposition_fr": "Il faut aimer la France.",
                        "proposition_en": "One should love France.",
                        "quote_en": "One should love France.",
                        "claim_type": "normative_value",
                    },
                    {
                        "claim_key": "c-000000000002",
                        "proposition_fr": "",
                        "proposition_en": "Non-empty",
                        "quote_en": "Non-empty",
                        "claim_type": "empirical_fact",
                    },
                ],
            ),
            (
                "rewrite-002",
                "errored",
                [
                    {
                        "claim_key": "c-000000000003",
                        "proposition_fr": "Ignored because batch errored.",
                        "proposition_en": "Ignored.",
                        "quote_en": "Ignored.",
                        "claim_type": "empirical_fact",
                    }
                ],
            ),
        ],
    )

    summary = rewrite.check_rewrite(run_dir, answers_path)
    assert summary["kept"] == 0
    assert summary["rejected"] == 3
    rejects = list(core.read_jsonl(run_dir / "rewrites.rejected.jsonl"))
    assert [r["reason"] for r in rejects] == ["normative_forbidden", "empty_field", "missing"]


def test_meaning_batches_and_check_meaning(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    identity = _identity()

    rewrite_answers = tmp_path / "rewrite_answers.jsonl"
    _write_answers(
        rewrite_answers,
        [
            (
                "rewrite-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "proposition_fr": "La dépense publique a atteint 57 % du PIB en 2024.",
                        "proposition_en": "Public spending reached 57% of GDP in 2024.",
                        "quote_en": "Public spending reached 57% of GDP in 2024.",
                        "claim_type": "empirical_fact",
                    },
                    {
                        "claim_key": "c-000000000002",
                        "proposition_fr": "Sortir du nucléaire finance les renouvelables.",
                        "proposition_en": "Phasing out nuclear funds renewables.",
                        "quote_en": "Phasing out nuclear allows financing 100% renewables by 2050.",
                        "claim_type": "fiscal_legal_feasibility",
                    },
                    {
                        "claim_key": "c-000000000003",
                        "proposition_fr": (
                            "La baisse des impôts de production augmente l'investissement."
                        ),
                        "proposition_en": "Lowering production taxes increases investment.",
                        "quote_en": ("Lowering production taxes increases industrial investment."),
                        "claim_type": "causal_policy",
                    },
                ],
            )
        ],
    )
    rewrite.check_rewrite(run_dir, rewrite_answers)

    meaning_dir = tmp_path / "meaning"
    manifest = rewrite.build_meaning_batches(run_dir, meaning_dir, identity, batch_size=2)
    assert manifest == [
        {"batch": "meaning-001", "claims": 2},
        {"batch": "meaning-002", "claims": 1},
    ]
    tasks = list(core.read_jsonl(meaning_dir / "meaning-001/tasks.jsonl")) + list(
        core.read_jsonl(meaning_dir / "meaning-002/tasks.jsonl")
    )
    assert all(
        set(t) == {"claim_key", "domain", "extract_masked", "proposition_fr", "proposition_en"}
        for t in tasks
    )

    meaning_answers = tmp_path / "meaning_answers.jsonl"
    _write_answers(
        meaning_answers,
        [
            (
                "meaning-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "same_meaning": "yes",
                        "proposition_fr": "La dépense publique a atteint 57 % du PIB en 2024.",
                        "proposition_en": "Public spending reached 57% of GDP in 2024.",
                        "reason": "Exact match in scope and number.",
                    },
                    {
                        "claim_key": "c-000000000002",
                        "same_meaning": "no",
                        "proposition_fr": (
                            "La sortie du nucléaire permet de financer 100 % d'énergies "
                            "renouvelables d'ici 2050."
                        ),
                        "proposition_en": (
                            "Phasing out nuclear power allows financing 100% renewable energy "
                            "by 2050."
                        ),
                        "reason": "Restored 100% figure and 2050 target.",
                    },
                ],
            ),
            (
                "meaning-002",
                "succeeded",
                [
                    # Rejected because corrected proposition leaks RN
                    {
                        "claim_key": "c-000000000003",
                        "same_meaning": "no",
                        "proposition_fr": "Le RN soutient la baisse des impôts.",
                        "proposition_en": "RN supports tax cuts.",
                        "reason": "Added party name.",
                    },
                ],
            ),
        ],
    )

    summary = rewrite.check_meaning(run_dir, meaning_answers)
    assert summary["kept"] == 2
    assert summary["rejected"] == 1
    core.check_lock(run_dir, "propositions.jsonl")

    props = list(core.read_jsonl(run_dir / "propositions.jsonl"))
    assert [p["claim_key"] for p in props] == ["c-000000000001", "c-000000000002"]
    assert props[0]["same_meaning"] == "yes"
    assert props[0]["claim_type"] == "empirical_fact"
    assert props[1]["same_meaning"] == "no"
    assert "100 %" in props[1]["proposition_fr"]
    assert "2050" in props[1]["proposition_en"]

    rejects = list(core.read_jsonl(run_dir / "propositions.rejected.jsonl"))
    assert [r["reason"] for r in rejects] == ["identity_leak"]


def test_raw_claims_and_blind_batch_roundtrip(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    identity = _identity()

    rewrite_answers = tmp_path / "rewrite_answers.jsonl"
    _write_answers(
        rewrite_answers,
        [
            (
                "rewrite-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "proposition_fr": "La dépense publique a atteint 57 % du PIB en 2024.",
                        "proposition_en": "Public spending reached 57% of GDP in 2024.",
                        "quote_en": "Public spending reached 57% of GDP in 2024.",
                        "claim_type": "empirical_fact",
                    },
                    {
                        "claim_key": "c-000000000002",
                        "proposition_fr": (
                            "La sortie du nucléaire permet de financer 100 % d'énergies "
                            "renouvelables d'ici 2050."
                        ),
                        "proposition_en": (
                            "Phasing out nuclear power allows financing 100% renewable energy "
                            "by 2050."
                        ),
                        "quote_en": (
                            "Phasing out nuclear allows financing 100% renewable energy by 2050."
                        ),
                        "claim_type": "fiscal_legal_feasibility",
                    },
                    {
                        "claim_key": "c-000000000003",
                        "proposition_fr": (
                            "La baisse des impôts de production augmente "
                            "l'investissement industriel."
                        ),
                        "proposition_en": (
                            "Lowering production taxes increases industrial investment."
                        ),
                        "quote_en": ("Lowering production taxes increases industrial investment."),
                        "claim_type": "causal_policy",
                    },
                ],
            )
        ],
    )
    rewrite.check_rewrite(run_dir, rewrite_answers)
    rewrite.build_meaning_batches(run_dir, tmp_path / "meaning", identity)

    meaning_answers = tmp_path / "meaning_answers.jsonl"
    _write_answers(
        meaning_answers,
        [
            (
                "meaning-001",
                "succeeded",
                [
                    {
                        "claim_key": f"c-00000000000{idx}",
                        "same_meaning": "yes",
                        "proposition_fr": "ok",
                        "proposition_en": "ok",
                        "reason": "Exact meaning preserved.",
                    }
                    for idx in (1, 2, 3)
                ],
            )
        ],
    )
    rewrite.check_meaning(run_dir, meaning_answers)

    raw_out = tmp_path / "raw_claims.json"
    built = raw.build_raw_claims(run_dir, raw_out, batch_id="batch-004")
    assert [c["id"] for c in built] == [
        "batch-004-c-000000000001",
        "batch-004-c-000000000002",
        "batch-004-c-000000000003",
    ]
    assert built[0]["source_type"] == ClaimSourceType.OFFICIAL_PROGRAM.value
    assert built[1]["source_type"] == ClaimSourceType.PUBLIC_STATEMENT.value
    assert built[2]["source_type"] == ClaimSourceType.PARLIAMENTARY_RECORD.value
    assert "Gabriel Attal" in built[0]["verbatim_quote_fr"]
    assert built[1]["youtube_video_id"] == "dQw4w9WgXcQ"
    assert built[1]["youtube_timestamp_seconds"] == 125
    assert built[0]["youtube_video_id"] is None
    assert built[0]["youtube_timestamp_seconds"] is None

    # Determinism check
    raw_out_2 = tmp_path / "raw_claims_2.json"
    raw.build_raw_claims(run_dir, raw_out_2, batch_id="batch-004")
    assert raw_out.read_bytes() == raw_out_2.read_bytes()

    # Integration with blinding.create_blind_batch and relink_locked_evaluations inside tmp_path
    loaded_raw = core.load_json(raw_out)
    vault_path = tmp_path / "private" / "test_vault.json"
    envelope, resolved_vault = create_blind_batch(
        loaded_raw,
        batch_id="batch-004",
        vault_path=vault_path,
        created_at=datetime(2026, 12, 18, 0, 0, tzinfo=UTC),
    )
    assert len(envelope.propositions) == 3

    cit = Citation(
        id="cit-insee-1",
        title="Comptes publics",
        authors=["INSEE"],
        year=2025,
        venue_or_institution="INSEE",
        tier=EvidenceTier.TIER_2,
        url="https://www.insee.fr/fr/statistiques/1",
        verified_at=datetime(2026, 12, 18, 0, 0, tzinfo=UTC),
        stance="supporting",
    )
    evals = {
        str(prop.blind_id): ClaimEvaluation(
            empirical_support_score=75.0,
            consensus_strength=ConsensusStrength.HIGH,
            synthesis=BilingualText(fr="Synthèse.", en="Synthesis."),
            steelman=BilingualText(fr="Meilleure lecture.", en="Best reading."),
            counter_evidence=BilingualText(fr="Limites.", en="Caveats."),
            evaluated_at=datetime(2026, 12, 18, 0, 0, tzinfo=UTC),
        )
        for prop in envelope.propositions
    }
    cits = {str(prop.blind_id): [cit] for prop in envelope.propositions}
    claims = relink_locked_evaluations(evals, cits, resolved_vault)
    assert len(claims) == 3
    by_cid = {c.id: c for c in claims}
    assert by_cid["batch-004-c-000000000002"].youtube_video_id == "dQw4w9WgXcQ"
    assert by_cid["batch-004-c-000000000002"].youtube_timestamp_seconds == 125


def test_check_meaning_rejects_invalid_lines_and_missing(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _seed_pool(run_dir)
    rewrite_answers = tmp_path / "rewrite_answers.jsonl"
    _write_answers(
        rewrite_answers,
        [
            (
                "rewrite-001",
                "succeeded",
                [
                    {
                        "claim_key": f"c-00000000000{idx}",
                        "proposition_fr": "La dépense publique est élevée.",
                        "proposition_en": "Public spending is high.",
                        "quote_en": "Public spending is high.",
                        "claim_type": "empirical_fact",
                    }
                    for idx in (1, 2, 3)
                ],
            )
        ],
    )
    rewrite.check_rewrite(run_dir, rewrite_answers)

    meaning_answers = tmp_path / "meaning_answers.jsonl"
    _write_answers(
        meaning_answers,
        [
            (
                "meaning-001",
                "succeeded",
                [
                    {
                        "claim_key": "c-000000000001",
                        "same_meaning": "maybe",
                        "proposition_fr": "A",
                        "proposition_en": "B",
                        "reason": "Invalid flag.",
                    },
                    {
                        "claim_key": "c-000000000002",
                        "same_meaning": "no",
                        "proposition_fr": "   ",
                        "proposition_en": "Valid English.",
                        "reason": "Empty French fix.",
                    },
                    {
                        "claim_key": "c-unknown",
                        "same_meaning": "yes",
                        "proposition_fr": "A",
                        "proposition_en": "B",
                        "reason": "Unknown.",
                    },
                ],
            )
        ],
    )
    summary = rewrite.check_meaning(run_dir, meaning_answers)
    assert summary["kept"] == 0
    assert summary["rejected"] == 4
    rejects = list(core.read_jsonl(run_dir / "propositions.rejected.jsonl"))
    assert [r["reason"] for r in rejects] == [
        "bad_same_meaning",
        "empty_proposition",
        "unknown_claim_key",
        "missing",
    ]


def test_source_type_for_and_raw_errors(tmp_path: Path) -> None:
    assert raw.source_type_for("O", "S2") == ClaimSourceType.OFFICIAL_PROGRAM.value
    assert raw.source_type_for("O", "S3") == ClaimSourceType.PARTY_PLATFORM.value
    assert raw.source_type_for("P", "S1") == ClaimSourceType.PARLIAMENTARY_RECORD.value
    assert raw.source_type_for("V", "S1") == ClaimSourceType.PUBLIC_STATEMENT.value
    assert raw.source_type_for("W", "S1") == ClaimSourceType.PUBLIC_STATEMENT.value
    assert raw.source_type_for("L", "S1") == ClaimSourceType.PUBLIC_STATEMENT.value
    with pytest.raises(ValueError, match="Unknown stream"):
        raw.source_type_for("X")

    run_dir_2 = tmp_path / "run2"
    rows = _seed_pool(tmp_path / "seed_src")
    rows[0]["date"] = None
    core.write_jsonl(run_dir_2 / "claims_pool.jsonl", rows)
    core.lock(run_dir_2, "claims_pool.jsonl")
    core.write_jsonl(
        run_dir_2 / "propositions.jsonl",
        [
            {
                "claim_key": "c-000000000001",
                "proposition_fr": "La dépense publique est élevée.",
                "proposition_en": "Public spending is high.",
                "quote_en": "Public spending is high.",
                "claim_type": ClaimType.EMPIRICAL_FACT.value,
                "same_meaning": "yes",
                "reason": "OK",
            }
        ],
    )
    core.lock(run_dir_2, "propositions.jsonl")
    with pytest.raises(ValueError, match="Missing or empty 'date'"):
        raw.build_raw_claims(run_dir_2, tmp_path / "bad.json")
