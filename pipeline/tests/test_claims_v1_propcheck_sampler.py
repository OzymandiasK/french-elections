"""Tests for P1-2 (the should/ought gate), P1-1 (duplicates by meaning) and P2-10 (sampling)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from french_elections.claims_v1 import cli as claims_cli
from french_elections.claims_v1 import pool, propcheck, raw, rewrite, sampler
from french_elections.retrieval import core, mask
from tests.test_claims_v1_marks_pool import SEED, _doc, _screen, _setup_run, _write_codebook

# The two duplicate pairs of the review of 2026-12-20 (section E), copied from claims.json.
ZEMMOUR_NEW = {
    "fr": "La construction de 100 000 places de prison en 24 mois est budgétairement et "
    "matériellement réalisable.",
    "en": "The construction of 100,000 prison places in 24 months is budgetarily and "
    "materially feasible.",
}
ZEMMOUR_OLD = {
    "fr": "La construction de 100 000 places de prison supplémentaires en France dans un délai "
    "de 24 mois, combinée à la suppression de l’excuse de minorité et des aménagements de "
    "peine, est réalisable sur les plans logistique, budgétaire et constitutionnel.",
    "en": "Constructing 100,000 additional prison places in France within 24 months, combined "
    "with abolishing the juvenile mitigation defense and sentence adjustments, is "
    "logistically, fiscally, and constitutionally feasible.",
}
ATTAL_NEW = {
    "fr": "La part des énergies fossiles est actuellement proche de 60 % et peut être ramenée "
    "à 30 % en 2035.",
    "en": "The share of fossil fuels is currently close to 60% and can be brought down to 30% "
    "in 2035.",
}
ATTAL_OLD = {
    "fr": "Les énergies fossiles représentent encore près de 60 % de la consommation finale "
    "d’énergie en France, et une stratégie d’électrification et de production décarbonée "
    "permettrait de ramener cette part sous 30 % à l’horizon 2035.",
    "en": "Fossil fuels still represent nearly 60% of final energy consumption in France, and "
    "an electrification and decarbonized-generation strategy could reduce that share below "
    "30% by 2035.",
}


# --- P1-2: normative wording -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("fr", "en", "expected"),
    [
        (
            "Un plan sur 5 ans devrait prévoir la hausse de la rémunération des enseignants.",
            "A 5-year plan should provide for an increase in teachers' pay.",
            ["devrait", "should"],
        ),
        ("Il faut supprimer l'AME.", "", ["il faut"]),
        ("Il faudrait baisser la TVA.", "", ["il faut"]),
        ("Faut-il sortir du marché ?", "", ["faut-il"]),
        ("Les retraites doivent être indexées.", "", ["doit"]),
        ("Il convient de réduire la dette.", "", ["il convient de"]),
        ("", "The State ought to cut spending.", ["ought"]),
        ("", "Spending must fall by 2%.", ["must"]),
        ("", "France needs to build reactors.", ["need to"]),
        ("", "The law has to be repealed.", ["has to be"]),
        ("Les effectifs devraient baisser.", "", ["devrait"]),
    ],
)
def test_normative_hits_find_should_wording(fr: str, en: str, expected: list[str]) -> None:
    assert propcheck.normative_hits(fr, en) == expected


def test_normative_hits_keep_forecasts_and_facts() -> None:
    # "devrait" as a forecast: the English text has no normative word (clm-2026-attal-03).
    assert (
        propcheck.normative_hits(
            "Les effectifs scolaires devraient baisser de 1,7 million d'élèves.",
            "School enrollment is projected to fall by 1.7 million students.",
        )
        == []
    )
    assert propcheck.normative_hits("La dette atteint 3 200 milliards.", "Debt is 3.2tn.") == []
    assert propcheck.normative_hits("", "Shoulder injuries rose.") == []
    assert propcheck.is_normative_proposition("empirical_fact", "Il faut agir.", "")
    assert not propcheck.is_normative_proposition("normative_value", "Il faut agir.", "")


def _rewrite_pool(run_dir: Path) -> None:
    core.write_json(run_dir / "run.json", {"seed": "s", "t0": "2026-12-20T00:00:00+01:00"})
    core.lock(run_dir, "run.json")
    rows = [
        {"claim_key": f"c-{i}", "candidate_id": "alpha", "domain": "budget_debt", "extract": "x"}
        for i in (1, 2, 3)
    ]
    core.write_jsonl(run_dir / "claims_pool.jsonl", rows)
    core.lock(run_dir, "claims_pool.jsonl")


def _answers(path: Path, custom_id: str, lines: list[dict[str, object]]) -> Path:
    body = "\n".join(json.dumps(line, ensure_ascii=False) for line in lines)
    core.write_jsonl(
        path, [{"custom_id": custom_id, "type": "succeeded", "text": f"```jsonl\n{body}\n```"}]
    )
    return path


def test_check_rewrite_and_meaning_reject_normative_wording(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    _rewrite_pool(run_dir)
    answers = _answers(
        tmp_path / "rw.jsonl",
        "rewrite-001",
        [
            {
                "claim_key": "c-1",
                "proposition_fr": "Le SMIC devrait être porté à 1 700 euros nets.",
                "proposition_en": "The minimum wage should be raised to 1,700 euros net.",
                "quote_en": "Raise the minimum wage.",
                "claim_type": "fiscal_legal_feasibility",
            },
            {
                "claim_key": "c-2",
                "proposition_fr": "La dette publique dépasse 110 % du PIB.",
                "proposition_en": "Public debt exceeds 110% of GDP.",
                "quote_en": "Debt exceeds 110% of GDP.",
                "claim_type": "empirical_fact",
            },
            {
                "claim_key": "c-3",
                "proposition_fr": "Porter le SMIC à 1 700 euros nets est réalisable.",
                "proposition_en": "Raising the minimum wage to 1,700 euros net is fiscally "
                "feasible.",
                "quote_en": "Raise the minimum wage.",
                "claim_type": "fiscal_legal_feasibility",
            },
        ],
    )
    summary = rewrite.check_rewrite(run_dir, answers)
    assert (summary["kept"], summary["rejected"]) == (2, 1)
    rejects = list(core.read_jsonl(run_dir / "rewrites.rejected.jsonl"))
    assert rejects[0]["reason"] == "normative wording"
    assert rejects[0]["hits"] == ["devrait", "should"]

    meaning = _answers(
        tmp_path / "mn.jsonl",
        "meaning-001",
        [
            {"claim_key": "c-2", "same_meaning": "yes", "reason": "Same."},
            {
                "claim_key": "c-3",
                "same_meaning": "no",
                "proposition_fr": "Il faut porter le SMIC à 1 700 euros nets.",
                "proposition_en": "The minimum wage must be raised to 1,700 euros net.",
                "reason": "Bad correction.",
            },
        ],
    )
    result = rewrite.check_meaning(run_dir, meaning)
    assert (result["kept"], result["rejected"]) == (1, 1)
    rejected = list(core.read_jsonl(run_dir / "propositions.rejected.jsonl"))
    assert rejected[0]["reason"] == "normative wording"


# --- P1-1: duplicates by meaning -------------------------------------------------------------


def test_number_set_folds_grouping_scale_and_units() -> None:
    assert propcheck.number_set("100 000 places en 24 mois") == propcheck.number_set(
        "100,000 places within 24 months"
    )
    assert propcheck.number_set("3 200 milliards d'euros") == propcheck.number_set(
        "3.2 trillion euros"
    )
    assert propcheck.number_set("60 % puis 30 % en 2035") == {"60 %", "30 %", "2035"}
    assert propcheck.number_set("3,5 % du PIB") == {"3.5 %"}
    assert propcheck.number_set("peines de plus de six mois") == {"6 month"}
    assert propcheck.number_set("over a five-year term") == {"5 year"}
    assert propcheck.number_set("une baisse nette") == frozenset()


def test_both_review_pairs_are_flagged_and_different_claims_are_not() -> None:
    zemmour = propcheck.meaning_duplicate(ZEMMOUR_NEW, ZEMMOUR_OLD)
    attal = propcheck.meaning_duplicate(ATTAL_NEW, ATTAL_OLD)
    assert zemmour is not None and zemmour.same_numbers
    assert attal is not None and attal.same_numbers
    assert propcheck.meaning_duplicate(ZEMMOUR_NEW, ATTAL_OLD) is None
    # Same words but different numbers: not flagged below the high threshold.
    other = {
        "fr": "La construction de 50 000 places de prison en 12 mois est réalisable.",
        "en": "The construction of 50,000 prison places in 12 months is feasible.",
    }
    assert propcheck.compare_texts(ZEMMOUR_NEW["fr"], other["fr"]).same_numbers is False


def test_dedup_report_splits_same_and_cross_candidate() -> None:
    claims = {
        "records": [
            {"id": "b", "candidate_id": "zemmour", "neutral_proposition": ZEMMOUR_NEW},
            {"id": "a", "candidate_id": "zemmour", "neutral_proposition": ZEMMOUR_OLD},
            {"id": "c", "candidate_id": "attal", "neutral_proposition": ATTAL_NEW},
            {"id": "d", "candidate_id": "lepen", "neutral_proposition": ATTAL_OLD},
        ]
    }
    report = propcheck.dedup_report(claims)
    assert [(r["id_a"], r["id_b"]) for r in report["same_candidate"]] == [("a", "b")]
    assert [(r["id_a"], r["id_b"]) for r in report["cross_candidate"]] == [("c", "d")]
    assert report["claims"] == 4


def test_cli_dedup_check_writes_report(tmp_path: Path) -> None:
    claims_path = tmp_path / "claims.json"
    core.write_json(
        claims_path,
        {
            "records": [
                {"id": "a", "candidate_id": "z", "neutral_proposition": ZEMMOUR_OLD},
                {"id": "b", "candidate_id": "z", "neutral_proposition": ZEMMOUR_NEW},
                {
                    "id": "c",
                    "candidate_id": "y",
                    "claim_type": "fiscal_legal_feasibility",
                    "neutral_proposition": {"fr": "Il faut agir.", "en": "We must act."},
                },
            ]
        },
    )
    report_path = tmp_path / "report.json"
    result = CliRunner().invoke(
        claims_cli.app,
        ["dedup-check", "--claims", str(claims_path), "--report", str(report_path)],
    )
    assert result.exit_code == 0, result.output
    assert "1 same-candidate pairs, 0 cross-candidate pairs, 1 with normative wording" in (
        result.output
    )
    report = core.load_json(report_path)
    assert report["same_candidate"][0]["id_a"] == "a"
    assert report["normative_wording"][0]["id"] == "c"


def _pool_run(tmp_path: Path, extracts: dict[str, tuple[str, str, str]]) -> Path:
    """Write a run with one passage per extract: ``pid -> (candidate, item_id, extract)``."""
    docs = [_doc(f"d-{pid}", cand) for pid, (cand, _, _) in extracts.items()]
    passages = [
        {"passage_id": pid, "doc_id": f"d-{pid}", "candidate_id": cand, "items": [item]}
        for pid, (cand, item, _) in extracts.items()
    ]
    speakers = [{"passage_id": pid, "level": "S1", "code": "OK"} for pid in extracts]
    screening = [_screen(pid, item, text) for pid, (_, item, text) in extracts.items()]
    gates_rows = [
        {
            "statement_id": f"{pid}|{item}",
            "gate": "G1",
            "pass": True,
            "detail": "",
            "checked_on": "2026-12-20",
        }
        for pid, (_, item, _) in extracts.items()
    ]
    run_dir = _setup_run(
        tmp_path,
        docs=docs,
        passages=passages,
        speakers=speakers,
        screening=screening,
        gates_rows=gates_rows,
    )
    marks_rows = [
        {"mask_key": mask.mask_key(SEED, f"{pid}|{item}"), "fact": "yes", "testable": "yes"}
        for pid, (_, item, _) in extracts.items()
    ]
    core.write_jsonl(run_dir / "claim_marks.jsonl", sorted(marks_rows, key=lambda r: r["mask_key"]))
    core.lock(run_dir, "claim_marks.jsonl")
    return run_dir


def test_pool_removes_meaning_duplicates_and_marks_normative_extracts(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    run_dir = _pool_run(
        tmp_path,
        {
            "p1": ("alpha", "t-01", "construction de 100 000 places de prison en 24 mois"),
            "p2": ("beta", "t-01", "Il faut baisser l'impôt sur le revenu de 10 %."),
        },
    )
    existing = tmp_path / "existing.json"
    core.write_json(existing, {"records": [{"id": "clm-old", **_record(ZEMMOUR_OLD)}]})

    rows = pool.build_pool(run_dir, existing_path=existing, codebook_path=codebook)
    assert [r["candidate_id"] for r in rows] == ["beta"]
    core.check_lock(run_dir, pool.POOL_CHECKS_FILE)
    checks = list(core.read_jsonl(run_dir / pool.POOL_CHECKS_FILE))
    assert [c["check"] for c in checks] == ["meaning_duplicate", "normative_wording"]
    assert checks[0]["existing_id"] == "clm-old"
    assert checks[0]["statement_id"] == "p1|t-01"
    assert checks[1]["hits"] == ["il faut"]

    # Without the meaning check the duplicate stays (the batch 004 replay setting).
    run_dir.joinpath("locks.json").write_text(
        json.dumps({k: v for k, v in core.load_json(run_dir / "locks.json").items()
                    if k not in ("claims_pool.jsonl", pool.POOL_CHECKS_FILE)}),
        encoding="utf-8",
    )  # fmt: skip
    rows = pool.build_pool(
        run_dir, existing_path=existing, codebook_path=codebook, meaning_dedup=False
    )
    assert sorted(r["candidate_id"] for r in rows) == ["alpha", "beta"]


def test_pool_prefers_a_testable_extract_over_a_normative_one(tmp_path: Path) -> None:
    codebook = _write_codebook(tmp_path / "codebook.json")
    # Normative extracts and one testable extract in one (candidate, domain) group. The
    # ids n24, n29 and n84 sort before t1 in the seeded order, so the old loop took one of
    # them; the testable extract must take the slot (v0.3.3 review).
    extracts = {
        pid: ("beta", "t-01", f"Il faut baisser l'impôt de {pid[1:]} %.")
        for pid in ("n24", "n29", "n84")
    }
    extracts["t1"] = ("beta", "t-01", "Le taux de chômage était de 7,4 % en 2024.")
    run_dir = _pool_run(tmp_path, extracts)
    rows = pool.build_pool(run_dir, codebook_path=codebook)
    assert len(rows) == 1
    assert rows[0]["passage_id"] == "t1"
    checks = list(core.read_jsonl(run_dir / pool.POOL_CHECKS_FILE))
    assert [c["check"] for c in checks] == []


def _record(prop: dict[str, str]) -> dict[str, object]:
    return {"verbatim_quote_fr": "Une autre citation.", "neutral_proposition": prop}


def test_pool_refuses_unknown_sampler(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="sampler must be one of"):
        pool.build_pool(tmp_path, existing_path=None, sampler_name="random")


# --- P2-10: stratified sampling --------------------------------------------------------------


def test_breadth_order_gives_each_candidate_one_domain_per_round() -> None:
    keys = [("a", "d1"), ("a", "d2"), ("a", "d3"), ("b", "d1"), ("c", "d4"), ("c", "d5")]
    order = sampler.breadth_order(keys, "seed")
    assert sorted(order) == sorted(keys)
    first_round = {cand for cand, _ in order[:3]}
    assert first_round == {"a", "b", "c"}
    assert {cand for cand, _ in order[3:5]} == {"a", "c"}
    assert order == sampler.breadth_order(list(reversed(keys)), "seed")


def _rows(n_fiscal: int, n_fact: int) -> list[dict[str, str]]:
    rows = []
    for i in range(n_fiscal):
        rows.append(
            {
                "claim_key": f"f-{i:02d}",
                "candidate_id": f"cand{i % 4}",
                "domain": f"dom{i // 4}",
                "claim_type": "fiscal_legal_feasibility",
            }
        )
    for i in range(n_fact):
        rows.append(
            {
                "claim_key": f"e-{i:02d}",
                "candidate_id": f"cand{i % 4}",
                "domain": f"dom{i // 4 + 10}",
                "claim_type": "empirical_fact",
            }
        )
    return rows


def test_stratified_sample_caps_claim_type_share_and_is_deterministic() -> None:
    rows = _rows(n_fiscal=14, n_fact=6)
    result = sampler.stratified_sample(rows, "seed", 10, max_type_share=0.5)
    report = result["report"]
    assert report["n_selected"] == 10
    assert report["by_claim_type"] == {"empirical_fact": 5, "fiscal_legal_feasibility": 5}
    assert set(report["domains_by_candidate"]) == {"cand0", "cand1", "cand2", "cand3"}
    assert result == sampler.stratified_sample(list(reversed(rows)), "seed", 10)

    short = sampler.stratified_sample(_rows(n_fiscal=8, n_fact=1), "seed", 6)
    assert short["report"]["by_claim_type"] == {"empirical_fact": 1, "fiscal_legal_feasibility": 3}
    assert short["report"]["shortfall"] == 2

    with pytest.raises(ValueError):
        sampler.stratified_sample(rows, "seed", 0)
    with pytest.raises(ValueError):
        sampler.type_cap(10, 1.5)


def test_sample_run_locks_sample_and_raw_part_sample_keeps_it(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    core.write_json(run_dir / "run.json", {"seed": "s", "t0": "2026-12-20T00:00:00+01:00"})
    core.lock(run_dir, "run.json")
    pool_rows, props = [], []
    for i, (cand, dom, ctype) in enumerate(
        [
            ("alpha", "budget_debt", "fiscal_legal_feasibility"),
            ("alpha", "economy_tax", "fiscal_legal_feasibility"),
            ("beta", "budget_debt", "empirical_fact"),
            ("beta", "health", "fiscal_legal_feasibility"),
        ]
    ):
        key = f"c-{i:012d}"
        pool_rows.append(
            {
                "claim_key": key,
                "candidate_id": cand,
                "domain": dom,
                "extract": "La dette atteint 110 % du PIB.",
                "url": "https://example.org/a",
                "date": "2026-11-01",
                "stream": "O",
                "level": "S1",
                "video_id": None,
                "video_time_seconds": None,
            }
        )
        props.append(
            {
                "claim_key": key,
                "proposition_fr": "La dette publique dépasse 110 % du PIB.",
                "proposition_en": "Public debt exceeds 110% of GDP.",
                "quote_en": "Debt reaches 110% of GDP.",
                "claim_type": ctype,
            }
        )
    core.write_jsonl(run_dir / "claims_pool.jsonl", pool_rows)
    core.lock(run_dir, "claims_pool.jsonl")
    core.write_jsonl(run_dir / "propositions.jsonl", props)
    core.lock(run_dir, "propositions.jsonl")

    report = sampler.sample_run(run_dir, 2, max_type_share=0.5)
    assert report["n_selected"] == 2
    assert report["by_claim_type"] == {"empirical_fact": 1, "fiscal_legal_feasibility": 1}
    core.check_lock(run_dir, sampler.SAMPLE_FILE)
    sampled = {r["claim_key"] for r in core.read_jsonl(run_dir / sampler.SAMPLE_FILE)}

    built = raw.build_raw_claims(run_dir, tmp_path / "raw.json", part="sample")
    assert {r["claim_key"] for r in built} == sampled
