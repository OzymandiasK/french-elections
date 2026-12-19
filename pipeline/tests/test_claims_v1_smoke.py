"""End-to-end deterministic smoke test for the ``fe-pipeline claims`` workflow.

Runs the full Part B chain from ``mark-batches`` through ``evaluations_batch_004.json``
on a tiny synthetic fixture (2 candidates, 2 domains) with fake model answers. Executes
the complete chain twice and asserts byte-for-byte identical outputs.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from typer.testing import CliRunner

from french_elections import blinding
from french_elections.claims_v1 import cli as claims_cli
from french_elections.cli import app
from french_elections.retrieval import core, mask

SEED = "fe-retrieval-v1-2026-12-18"
T0 = "2026-12-18T00:00:00+01:00"
FIXED_CREATED_AT = datetime(2026, 12, 18, 0, 0, 0, tzinfo=UTC)


def _write_answers(path: Path, custom_id: str, rows: list[dict[str, Any]]) -> None:
    """Write a batch answers JSONL file with one fenced ``jsonl`` block."""
    body = "\n".join(core.canonical_json(row) for row in rows)
    text = f"```jsonl\n{body}\n```"
    core.write_jsonl(path, [{"custom_id": custom_id, "type": "succeeded", "text": text}])


def _build_fixture(root: Path) -> tuple[Path, Path, Path, Path]:
    """Create a minimal locked Part A run folder with 2 candidates and 2 domains."""
    run_dir = root / "run"
    text_dir = run_dir / "text"
    text_dir.mkdir(parents=True, exist_ok=True)

    codebook_path = root / "codebook.json"
    core.write_json(
        codebook_path,
        {
            "items": [
                {"id": "q-econ-01", "domain": "economy_tax"},
                {"id": "q-ener-01", "domain": "energy_climate"},
            ]
        },
    )

    identity_path = root / "identity.json"
    core.write_json(
        identity_path,
        {
            "candidates": {
                "alice-dupont": {
                    "candidate": ["Alice Dupont", "Dupont"],
                    "party": ["Parti Alpha"],
                    "offices": [],
                    "cities": [],
                    "books": [],
                    "allies": [],
                    "slogans": [],
                },
                "bruno-martin": {
                    "candidate": ["Bruno Martin", "Martin"],
                    "party": ["Union Beta"],
                    "offices": [],
                    "cities": [],
                    "books": [],
                    "allies": [],
                    "slogans": [],
                },
            },
        },
    )

    existing_path = root / "existing_claims.json"
    core.write_json(
        existing_path,
        {
            "claims": [
                {
                    "id": "old-001",
                    "verbatim_quote_fr": (
                        "La dette publique francaise a depasse 110 pour cent du PIB en 2024."
                    ),
                }
            ]
        },
    )

    core.write_json(
        run_dir / "run.json",
        {
            "run_id": "smoke-v1",
            "t0": T0,
            "seed": SEED,
            "lock_time_utc": "2026-12-17T23:00:00Z",
        },
    )
    core.lock(run_dir, "run.json")

    docs = [
        {
            "doc_id": "d-a-econ",
            "candidate_id": "alice-dupont",
            "stream": "O",
            "url": "https://alpha.example.fr/programme",
            "date": "2026-05-10",
            "date_basis": "published",
            "type": "page",
            "taken": True,
        },
        {
            "doc_id": "d-a-ener",
            "candidate_id": "alice-dupont",
            "stream": "V",
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "date": "2026-06-12",
            "date_basis": "upload",
            "type": "video",
            "video_id": "dQw4w9WgXcQ",
            "taken": True,
        },
        {
            "doc_id": "d-b-econ",
            "candidate_id": "bruno-martin",
            "stream": "P",
            "url": "https://www.assemblee-nationale.example.fr/discours-1",
            "date": "2026-04-20",
            "date_basis": "sitting",
            "type": "speech",
            "taken": True,
        },
        {
            "doc_id": "d-b-ener",
            "candidate_id": "bruno-martin",
            "stream": "W",
            "url": "https://presse.example.fr/entretien-energie",
            "date": "2026-07-01",
            "date_basis": "published",
            "type": "page",
            "taken": True,
        },
    ]
    core.write_jsonl(run_dir / "documents.jsonl", docs)
    core.lock(run_dir, "documents.jsonl")

    extracts = {
        "p-a-econ": (
            "Alice Dupont affirme que la TVA rapporte plus de 200 milliards d'euros par an "
            "au budget public."
        ),
        "p-a-econ-dup": "La dette publique francaise a depasse 110 pour cent du PIB en 2024.",
        "p-a-ener": (
            "Le parc nucleaire produit environ 65 pour cent de l'electricite consommee en France."
        ),
        "p-b-econ": (
            "Bruno Martin indique que le deficit commercial depasse 80 milliards d'euros "
            "sur l'annee ecoulee."
        ),
        "p-b-ener": (
            "Les energies renouvelables representent plus de 22 pour cent de la consommation "
            "energetique finale."
        ),
        "p-b-s3": (
            "Union Beta declare que la taxe carbone augmente les prix du carburant de 12 pour cent."
        ),
    }

    (text_dir / "d-a-econ.txt").write_text(
        f"{extracts['p-a-econ']} {extracts['p-a-econ-dup']}",
        encoding="utf-8",
    )
    (text_dir / "d-a-ener.txt").write_text(extracts["p-a-ener"], encoding="utf-8")
    (text_dir / "d-a-ener.json").write_text(
        json.dumps([[120.0, 128.5, extracts["p-a-ener"]]]),
        encoding="utf-8",
    )
    (text_dir / "d-b-econ.txt").write_text(extracts["p-b-econ"], encoding="utf-8")
    (text_dir / "d-b-ener.txt").write_text(
        f"{extracts['p-b-ener']} {extracts['p-b-s3']}",
        encoding="utf-8",
    )

    passages = [
        {
            "passage_id": "p-a-econ",
            "doc_id": "d-a-econ",
            "candidate_id": "alice-dupont",
            "items": ["q-econ-01"],
        },
        {
            "passage_id": "p-a-econ-dup",
            "doc_id": "d-a-econ",
            "candidate_id": "alice-dupont",
            "items": ["q-econ-01"],
        },
        {
            "passage_id": "p-a-ener",
            "doc_id": "d-a-ener",
            "candidate_id": "alice-dupont",
            "items": ["q-ener-01"],
        },
        {
            "passage_id": "p-b-econ",
            "doc_id": "d-b-econ",
            "candidate_id": "bruno-martin",
            "items": ["q-econ-01"],
        },
        {
            "passage_id": "p-b-ener",
            "doc_id": "d-b-ener",
            "candidate_id": "bruno-martin",
            "items": ["q-ener-01"],
        },
        {
            "passage_id": "p-b-s3",
            "doc_id": "d-b-ener",
            "candidate_id": "bruno-martin",
            "items": ["q-ener-01"],
        },
    ]
    core.write_jsonl(run_dir / "passages.jsonl", passages)
    core.lock(run_dir, "passages.jsonl")

    speakers = [
        {"passage_id": "p-a-econ", "level": "S2", "code": "OK", "proof": "programme"},
        {"passage_id": "p-a-econ-dup", "level": "S2", "code": "OK", "proof": "programme"},
        {"passage_id": "p-a-ener", "level": "S1", "code": "OK", "proof": "interview"},
        {"passage_id": "p-b-econ", "level": "S1", "code": "OK", "proof": "speech"},
        {"passage_id": "p-b-ener", "level": "S1", "code": "OK", "proof": "press"},
        {"passage_id": "p-b-s3", "level": "S3", "code": "OK", "proof": "party"},
    ]
    core.write_jsonl(run_dir / "speakers.jsonl", speakers)
    core.lock(run_dir, "speakers.jsonl")

    screening = [
        {
            "mask_key": mask.mask_key(SEED, pid),
            "item_id": "q-econ-01" if "econ" in pid else "q-ener-01",
            "extract": text,
            "code": "OK",
        }
        for pid, text in extracts.items()
    ]
    core.write_jsonl(run_dir / "screening.jsonl", screening)
    core.lock(run_dir, "screening.jsonl")

    # Provide precomputed passing gates for 3 statements; omit p-b-ener so pool runs live fetch.
    gate_rows = []
    for sid in ("p-a-econ|q-econ-01", "p-a-ener|q-ener-01", "p-b-econ|q-econ-01"):
        for gate_name in ("G1", "G4", "G5", "G7", "G8", "G9"):
            gate_rows.append(
                {
                    "statement_id": sid,
                    "gate": gate_name,
                    "pass": True,
                    "detail": "ok",
                    "checked_on": "2026-12-18",
                }
            )
    gate_rows.append(
        {
            "statement_id": "p-a-ener|q-ener-01",
            "gate": "G2",
            "pass": True,
            "detail": "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=120s",
            "checked_on": "2026-12-18",
        }
    )
    core.write_jsonl(run_dir / "gates.jsonl", gate_rows)
    core.lock(run_dir, "gates.jsonl")

    return run_dir, codebook_path, identity_path, existing_path


def _run_full_chain(root: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[Path]]:
    """Run every ``fe-pipeline claims`` step end-to-end and return deterministic files."""
    run_dir, codebook_path, identity_path, existing_path = _build_fixture(root)
    runner = CliRunner()

    def fake_fetch(_url: str) -> tuple[int, bytes]:
        return 200, b"<html>ok</html>"

    monkeypatch.setattr(claims_cli, "_fetch", lambda: fake_fetch)

    base_args = [
        "claims",
        "--run-dir",
        str(run_dir),
        "--codebook",
        str(codebook_path),
        "--identity",
        str(identity_path),
    ]

    def invoke(extra_args: list[str]) -> str:
        res = runner.invoke(app, [*base_args, *extra_args])
        assert res.exit_code == 0, f"CLI failed ({extra_args}): {res.output}"
        return res.output

    # 1. Mark batches (first + second marker)
    mark_dir = root / "batches" / "mark"
    mark2_dir = root / "batches" / "mark2"
    invoke(["mark-batches", "--out-dir", str(mark_dir)])
    invoke(["mark-batches", "--out-dir", str(mark2_dir), "--second"])

    mark_extracts = list(core.read_jsonl(mark_dir / "mark-001" / "extracts.jsonl"))
    mark2_extracts = list(core.read_jsonl(mark2_dir / "mark2-001" / "extracts.jsonl"))
    assert len(mark_extracts) == 5  # S3 excluded

    mark_answers = root / "answers" / "mark.jsonl"
    mark2_answers = root / "answers" / "mark2.jsonl"
    _write_answers(
        mark_answers,
        "mark-001",
        [{"mask_key": r["mask_key"], "fact": "yes", "testable": "yes"} for r in mark_extracts],
    )
    _write_answers(
        mark2_answers,
        "mark2-001",
        [{"mask_key": r["mask_key"], "fact": "yes", "testable": "yes"} for r in mark2_extracts],
    )

    invoke(["check-marks", "--answers", str(mark_answers)])
    invoke(["check-marks", "--answers", str(mark2_answers), "--second"])
    invoke(["marks-disagreement"])

    # 2. Pool selection
    invoke(["pool", "--existing", str(existing_path)])
    pool_rows = list(core.read_jsonl(run_dir / "claims_pool.jsonl"))
    assert len(pool_rows) == 4  # 2 candidates x 2 domains, near-duplicate dropped
    video_rows = [r for r in pool_rows if r["stream"] == "V"]
    assert len(video_rows) == 1
    assert video_rows[0]["video_id"] == "dQw4w9WgXcQ"
    assert video_rows[0]["video_time_seconds"] == 120

    # 3. Rewrite and meaning batches
    rewrite_dir = root / "batches" / "rewrite"
    invoke(["rewrite-batches", "--out-dir", str(rewrite_dir)])
    rewrite_tasks = list(core.read_jsonl(rewrite_dir / "rewrite-001" / "tasks.jsonl"))
    assert len(rewrite_tasks) == 4

    prop_map = {
        "economy_tax": (
            "Les recettes fiscales annuelles depassent le seuil indique dans le budget public.",
            "Annual public fiscal revenue exceeds the stated threshold in the public budget.",
            "Public fiscal revenue exceeds the stated annual threshold.",
        ),
        "energy_climate": (
            "La part energetique citee depasse le seuil mesure dans le mix francais.",
            "The cited energy share exceeds the measured threshold in the French energy mix.",
            "The cited energy share exceeds the measured threshold in France.",
        ),
    }

    rewrite_answers = root / "answers" / "rewrite.jsonl"
    _write_answers(
        rewrite_answers,
        "rewrite-001",
        [
            {
                "claim_key": task["claim_key"],
                "proposition_fr": prop_map[task["domain"]][0],
                "proposition_en": prop_map[task["domain"]][1],
                "quote_en": prop_map[task["domain"]][2],
                "claim_type": "empirical_fact",
            }
            for task in rewrite_tasks
        ],
    )
    invoke(["check-rewrite", "--answers", str(rewrite_answers)])

    meaning_dir = root / "batches" / "meaning"
    invoke(["meaning-batches", "--out-dir", str(meaning_dir)])
    meaning_tasks = list(core.read_jsonl(meaning_dir / "meaning-001" / "tasks.jsonl"))

    meaning_rows: list[dict[str, Any]] = []
    for idx, task in enumerate(meaning_tasks):
        if idx == 0:
            meaning_rows.append(
                {
                    "claim_key": task["claim_key"],
                    "same_meaning": "no",
                    "proposition_fr": (
                        "Les recettes publiques ou la part citee depassent le niveau mesure."
                    ),
                    "proposition_en": (
                        "The cited public revenue or share exceeds the measured level."
                    ),
                    "reason": "Tightened wording to match the exact masked extract.",
                }
            )
        else:
            meaning_rows.append(
                {
                    "claim_key": task["claim_key"],
                    "same_meaning": "yes",
                    "proposition_fr": task["proposition_fr"],
                    "proposition_en": task["proposition_en"],
                    "reason": "Exact meaning preserved.",
                }
            )
    meaning_answers = root / "answers" / "meaning.jsonl"
    _write_answers(meaning_answers, "meaning-001", meaning_rows)
    invoke(["check-meaning", "--answers", str(meaning_answers)])

    # 4. Raw claims + deterministic blind prepare
    raw_claims_path = root / "raw_claims_batch_004.json"
    invoke(["raw-claims", "--batch-id", "batch_004", "--out", str(raw_claims_path)])

    raw_claims_data = core.load_json(raw_claims_path)
    assert len(raw_claims_data) == 4

    fixed_uuids = iter(
        [
            UUID("00000000-0000-4000-8000-000000000001"),
            UUID("00000000-0000-4000-8000-000000000002"),
            UUID("00000000-0000-4000-8000-000000000003"),
            UUID("00000000-0000-4000-8000-000000000004"),
        ]
    )
    monkeypatch.setattr(blinding, "uuid4", lambda: next(fixed_uuids))

    envelope_path = root / "blind_envelope_batch_004.json"
    vault_path = root / "private" / "smoke_vault.json"
    envelope, resolved_vault = blinding.create_blind_batch(
        raw_claims_data,
        batch_id="batch_004",
        vault_path=vault_path,
        envelope_output_path=envelope_path,
        created_at=FIXED_CREATED_AT,
        shuffle_seed=42,
    )
    assert len(envelope.propositions) == 4

    # 5. Scoring folders and score checks (Gemini + Claude)
    gem_dir = root / "batches" / "score_gemini"
    cla_dir = root / "batches" / "score_claude"
    invoke(
        [
            "score-folders",
            "--envelope",
            str(envelope_path),
            "--out-dir",
            str(gem_dir),
            "--scorer",
            "gemini",
        ]
    )
    invoke(
        [
            "score-folders",
            "--envelope",
            str(envelope_path),
            "--out-dir",
            str(cla_dir),
            "--scorer",
            "claude",
        ]
    )

    blind_ids = sorted(str(p.blind_id) for p in envelope.propositions)

    def make_score_row(bid: str, score_val: float, suffix: str) -> dict[str, Any]:
        cid = f"cit-{bid[-4:]}-{suffix}"
        return {
            "blind_id": bid,
            "empirical_support_score": score_val,
            "consensus_strength": "high",
            "synthesis": {
                "fr": "Les donnees publiques confirment l'ordre de grandeur avance.",
                "en": "Public statistical series confirm the stated order of magnitude.",
            },
            "steelman": {
                "fr": "Les series annuelles publiees appuient cet ordre de grandeur.",
                "en": "Published annual series support this order of magnitude.",
            },
            "counter_evidence": {
                "fr": "La valeur exacte varie selon le perimetre statistique retenu.",
                "en": "The exact figure varies with the statistical scope used.",
            },
            "schools_of_thought": [],
            "cited_ids": [cid],
            "proposed_citations": [
                {
                    "id": cid,
                    "title": "Statistiques publiques nationales 2025",
                    "authors": ["INSEE"],
                    "year": 2025,
                    "venue_or_institution": "INSEE",
                    "tier": 2,
                    "url": "https://www.insee.fr/fr/statistiques/8000001",
                    "excerpt": "Les comptes annuels confirment la tendance mesuree.",
                    "stance": "supporting",
                }
            ],
        }

    # First item diverges by 30 points -> escalated to Stage 4; other 3 agree.
    gem_rows = [
        make_score_row(bid, 82.0 if idx == 0 else 76.0, "g") for idx, bid in enumerate(blind_ids)
    ]
    cla_rows = [
        make_score_row(bid, 48.0 if idx == 0 else 74.0, "c") for idx, bid in enumerate(blind_ids)
    ]

    gem_answers = root / "answers" / "score_gemini.jsonl"
    cla_answers = root / "answers" / "score_claude.jsonl"
    _write_answers(gem_answers, "score-gemini-001", gem_rows)
    _write_answers(cla_answers, "score-claude-001", cla_rows)

    invoke(
        [
            "check-scores",
            "--answers",
            str(gem_answers),
            "--scorer",
            "gemini",
            "--model-id",
            "gemini-test-model",
            "--envelope",
            str(envelope_path),
        ]
    )
    invoke(
        [
            "check-scores",
            "--answers",
            str(cla_answers),
            "--scorer",
            "claude",
            "--model-id",
            "claude-test-model",
            "--envelope",
            str(envelope_path),
        ]
    )

    # Confirm fe-pipeline citations verify --dry-run accepts both generated citation files.
    for scorer_name in ("gemini", "claude"):
        cit_path = run_dir / f"citations_{scorer_name}.json"
        dry_res = runner.invoke(
            app,
            ["citations", "verify", str(cit_path), "--dry-run"],
        )
        assert dry_res.exit_code == 0, dry_res.output

    # 6. Synthetic live citation audits and reconciliation
    def write_live_audit(audit_path: Path, suffix: str) -> None:
        results = [
            {
                "context_id": bid,
                "citation_id": f"cit-{bid[-4:]}-{suffix}",
                "verified": True,
                "classified_tier": 2,
                "verification_source": "http_head_200",
            }
            for bid in blind_ids
        ]
        scorer = "gemini" if suffix == "g" else "claude"
        core.write_json(
            audit_path,
            {"mode": "live", "source_file": f"citations_{scorer}.json", "results": results},
        )

    gem_audit = root / "audits" / "gemini_live.json"
    cla_audit = root / "audits" / "claude_live.json"
    write_live_audit(gem_audit, "g")
    write_live_audit(cla_audit, "c")

    invoke(
        [
            "reconcile",
            "--gemini-audit",
            str(gem_audit),
            "--claude-audit",
            str(cla_audit),
            "--envelope",
            str(envelope_path),
        ]
    )
    reconciled = core.load_json(run_dir / "reconciled.json")
    assert len(reconciled["agreed"]) == 3
    assert len(reconciled["escalated"]) == 1

    # 7. Stage 4 folders and final evaluations
    stage4_dir = root / "batches" / "stage4"
    invoke(["stage4-folders", "--out-dir", str(stage4_dir), "--envelope", str(envelope_path)])
    assert (stage4_dir / "stage4-001" / "INSTRUCTION.md").is_file()

    escalated_id = reconciled["escalated"][0]["blind_id"]
    stage4_answers = root / "answers" / "stage4.jsonl"
    _write_answers(
        stage4_answers,
        "stage4-001",
        [
            {
                "blind_id": escalated_id,
                "reconciled_score": 65.0,
                "reconciled_consensus": "moderate",
                "reconciliation_notes": {
                    "fr": "Les deux modeles divergent sur le perimetre retenu.",
                    "en": "Both models diverge on the statistical scope.",
                },
                "synthesis": {
                    "fr": "L'ordre de grandeur est globalement etaye avec des nuances.",
                    "en": "The order of magnitude is broadly supported with caveats.",
                },
                "steelman": {
                    "fr": "Les series annuelles confirment la tendance principale.",
                    "en": "Annual series confirm the main trend.",
                },
                "counter_evidence": {
                    "fr": "Les definitions comptables font varier le total publie.",
                    "en": "Accounting definitions shift the published total.",
                },
                "schools_of_thought": [],
            }
        ],
    )
    invoke(["check-stage4", "--answers", str(stage4_answers)])

    # Verify evaluations_batch_004.json relinks cleanly via blinding.relink_locked_evaluations.
    final_evals = core.load_json(run_dir / "evaluations_batch_004.json")
    final_cits = core.load_json(run_dir / "citations_batch_004.json")
    relinked = blinding.relink_locked_evaluations(
        final_evals,
        final_cits,
        resolved_vault,
    )
    assert len(relinked) == 4

    tracked_files = [
        run_dir / "claim_marks.jsonl",
        run_dir / "claim_marks_2.jsonl",
        run_dir / "claim_marks_disagreement.json",
        run_dir / "claims_pool.jsonl",
        run_dir / "rewrites.jsonl",
        run_dir / "propositions.jsonl",
        raw_claims_path,
        run_dir / "scores_gemini.json",
        run_dir / "citations_gemini.json",
        run_dir / "scores_claude.json",
        run_dir / "citations_claude.json",
        run_dir / "reconciled.json",
        run_dir / "evaluations_batch_004.json",
        run_dir / "citations_batch_004.json",
        run_dir / "locks.json",
        *sorted(p for p in (root / "batches").rglob("*") if p.is_file()),
    ]
    return root, tracked_files


def test_claims_v1_full_chain_is_byte_deterministic(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running the full claims_v1 chain twice produces identical bytes for every output."""
    root_a, files_a = _run_full_chain(tmp_path / "run_a", monkeypatch)
    root_b, files_b = _run_full_chain(tmp_path / "run_b", monkeypatch)

    rel_a = [p.relative_to(root_a) for p in files_a]
    rel_b = [p.relative_to(root_b) for p in files_b]
    assert rel_a == rel_b

    for path_a, path_b in zip(files_a, files_b, strict=True):
        assert path_a.read_bytes() == path_b.read_bytes(), f"Mismatch in {path_a.name}"
