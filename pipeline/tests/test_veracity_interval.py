"""Tests for the veracity review fixes in `veracity.py` and `veracity_summary.py`.

- P1-5 (interval for each score): replay of the review's bootstrap numbers.
- P2-10 (balanced view), P2-12 (weight sensitivity and band-edge rule).
- P3-16 (timeline filter on the publication date of the citations).
- The summary file of the interface (schema version 0.3.3), byte-stable.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import date
from functools import cache
from pathlib import Path

import pytest
from typer.testing import CliRunner

from french_elections import veracity as v
from french_elections import veracity_summary as vs
from french_elections.config import DATA_DIR
from french_elections.schemas import (
    Claim,
    ClaimType,
    ConsensusStrength,
    PolicyDomain,
    SupportTier,
)
from tests.test_blinding import _make_citation, _make_claim

# Replay input: the frozen v0.3.2 claims of the open-data bundle (the review scored them).
# The live `data/processed/claims.json` is v0.3.3 and changes the scores on purpose.
CLAIMS_PATH = DATA_DIR / "exports" / "v0.3.2" / "claims.json"
V032_ORDER_PATH = Path(__file__).parent / "fixtures" / "claims_v032_order.json"
LIVE_CLAIMS_PATH = DATA_DIR / "processed" / "claims.json"

# The review's numbers (statistics.md section 8, v0.3.2): score, ci_low, ci_high, n.
REVIEW_V032 = {
    "glucksmann": (60.03, 48.91, 70.25, 13),
    "villepin": (59.88, 40.97, 75.82, 10),
    "attal": (58.87, 46.29, 70.06, 15),
    "riner": (47.62, 44.40, 51.61, 4),
    "philippe": (44.64, 28.11, 63.40, 8),
    "lisnard": (44.30, 29.26, 60.99, 9),
    "retailleau": (43.78, 30.90, 57.22, 15),
    "melenchon": (38.89, 29.79, 49.24, 16),
    "roussel": (37.43, 24.72, 53.32, 14),
    "lepen": (36.24, 23.18, 51.76, 13),
    "dupont-aignan": (33.96, 21.72, 48.79, 17),
    "zemmour": (25.49, 14.15, 40.48, 11),
}

# The review's Spearman's rho against the base weights (statistics.md section 9).
REVIEW_RHO = {
    "base": 1.0,
    "equal": 0.9860,
    "strict": 0.9930,
    "steep": 0.9860,
    "mild": 0.9930,
    "high_only": 0.9091,
}


@cache
def _committed() -> tuple[bytes, tuple[Claim, ...]]:
    raw = CLAIMS_PATH.read_bytes()
    claims, _ = vs.load_claims(raw)
    # The bundle sorts records by id; the bootstrap needs the corpus order of v0.3.2.
    order = {cid: i for i, cid in enumerate(json.loads(V032_ORDER_PATH.read_text())["ids"])}
    return raw, tuple(sorted(claims, key=lambda c: order[c.id]))


@cache
def _committed_summary() -> vs.VeracitySummaryFile:
    raw, claims = _committed()
    return vs.build_summary(
        claims,
        claims_sha256=hashlib.sha256(raw).hexdigest(),
        generated_at="2026-12-20T00:00:00Z",
    )


# ---------------------------------------------------------------------------
# P1-5 (interval for each score): replay of the review
# ---------------------------------------------------------------------------


def test_bootstrap_replays_the_review_numbers() -> None:
    summary = _committed_summary()
    got = {
        c.candidate_id: (c.weighted_score, c.ci_low, c.ci_high, c.scored_claim_count)
        for c in summary.candidates
    }
    assert got == REVIEW_V032


def test_separability_replays_the_review_count() -> None:
    # statistics.md section 10: 14/66 resolvable pairs in v0.3.2.
    sep = _committed_summary().separability
    assert (sep.pairs_total, sep.pairs_separable) == (66, 14)


def test_sensitivity_replays_the_review_rho_and_scores() -> None:
    schemes = {s.id: s for s in _committed_summary().sensitivity.schemes}
    assert list(schemes) == ["base", "equal", "strict", "steep", "mild", "high_only"]
    assert {k: s.spearman_vs_base for k, s in schemes.items()} == REVIEW_RHO
    # statistics.md section 9: two cells of the table.
    assert schemes["high_only"].scores["villepin"] == 89.00
    assert schemes["high_only"].scores["riner"] is None
    assert schemes["high_only"].ranks["riner"] is None
    assert schemes["equal"].scores["zemmour"] == 30.64
    assert schemes["base"].ranks["glucksmann"] == 1
    assert schemes["steep"].ranks["villepin"] == 1


def test_bootstrap_is_seeded_and_uses_sorted_candidates() -> None:
    claims = [
        _make_claim(claim_id="a1", candidate_id="b-cand", score=10.0),
        _make_claim(claim_id="a2", candidate_id="b-cand", score=90.0),
        _make_claim(claim_id="a3", candidate_id="a-cand", score=40.0),
        _make_claim(claim_id="a4", candidate_id="a-cand", score=60.0),
    ]
    by = defaultdict(list)
    for c in claims:
        by[c.candidate_id].append(c)
    first = v.bootstrap_draws(by, resamples=200, seed=7)
    second = v.bootstrap_draws(dict(reversed(list(by.items()))), resamples=200, seed=7)
    assert first == second
    assert len(first["a-cand"]) == 200
    assert v.bootstrap_draws(by, resamples=200, seed=8) != first


def test_candidate_without_scored_claims_has_no_draws_and_null_interval() -> None:
    claims = [
        _make_claim(claim_id="n1", candidate_id="x", claim_type=ClaimType.NORMATIVE_VALUE),
        _make_claim(
            claim_id="n2",
            candidate_id="x",
            score=None,
            consensus=ConsensusStrength.INSUFFICIENT_DATA,
        ),
        _make_claim(claim_id="n3", candidate_id="y", score=70.0),
    ]
    summary = vs.build_summary(claims, claims_sha256="0" * 64, generated_at="t", resamples=50)
    x = summary.candidates[0]
    assert x.candidate_id == "x"
    assert (x.weighted_score, x.ci_low, x.ci_high, x.balanced_score) == (None,) * 4
    assert x.ci_tiers == [] and x.support_tier is None and x.few_claims
    assert x.insufficient_data_count == 1 and x.normative_claim_count == 1
    assert summary.separability.pairs_total == 0


def test_quantile_linear_matches_numpy_linear() -> None:
    assert v.quantile_linear([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5
    assert v.quantile_linear([5.0], 0.975) == 5.0
    assert v.percentile_interval([]) is None


def test_separability_needs_an_interval_that_excludes_zero() -> None:
    draws = {"a": [10.0, 11.0, 12.0, 13.0], "b": [1.0, 2.0, 3.0, 4.0], "c": [9.0, 12.0, 11, 14]}
    # a - b is always 9; a - c crosses 0.
    assert v.separability(draws) == (3, 2)


# ---------------------------------------------------------------------------
# Few claims, P2-12 (band-edge rule)
# ---------------------------------------------------------------------------


def test_few_claims_threshold_is_eight() -> None:
    by_id = {c.candidate_id: c for c in _committed_summary().candidates}
    assert by_id["riner"].few_claims is True  # 4 scored claims
    assert by_id["philippe"].few_claims is False  # 8 scored claims
    assert v.FEW_CLAIMS_THRESHOLD == 8


@pytest.mark.parametrize(
    ("score", "near"),
    [
        (19.5, True),
        (20.0, True),
        (20.99, True),
        (21.0, False),
        (39.5, True),
        (59.5, True),
        (60.03, True),
        (79.01, True),
        (50.0, False),
        (0.0, False),
        (100.0, False),
        (None, False),
    ],
)
def test_near_band_edge_rule(score: float | None, near: bool) -> None:
    assert v.near_band_edge(score) is near


def test_band_edge_scores_keep_the_half_open_tier() -> None:
    # 19.5 stays in [0, 20) and 59.5 in [40, 60); the flag shows that they are near an edge.
    assert v.ci_tiers(19.5, 19.5) == [SupportTier.CONTRADICTED]
    assert v.ci_tiers(59.5, 60.0) == [SupportTier.MIXED_NUANCED, SupportTier.MOSTLY_SUPPORTED]
    assert v.ci_tiers(14.15, 40.48) == [
        SupportTier.CONTRADICTED,
        SupportTier.MOSTLY_CONTRADICTED,
        SupportTier.MIXED_NUANCED,
    ]
    assert v.ci_tiers(None, 10.0) == []


def test_claim_near_band_edge_helper() -> None:
    assert v.claim_near_band_edge(_make_claim(claim_id="e1", score=39.5))
    assert not v.claim_near_band_edge(_make_claim(claim_id="e2", score=45.0))
    assert not v.claim_near_band_edge(
        _make_claim(claim_id="e3", claim_type=ClaimType.NORMATIVE_VALUE)
    )


# ---------------------------------------------------------------------------
# P2-10 (balanced view)
# ---------------------------------------------------------------------------


def test_balanced_score_gives_each_cell_the_same_weight() -> None:
    edu, budget = PolicyDomain.EDUCATION, PolicyDomain.BUDGET_DEBT
    fact, causal = ClaimType.EMPIRICAL_FACT, ClaimType.CAUSAL_POLICY
    claims = [
        # Cell (education, fact): 1.0 x 80 and 0.6 x 40 -> (80 + 24) / 1.6 = 65.
        _make_claim(claim_id="b1", domain=edu, claim_type=fact, score=80.0),
        _make_claim(
            claim_id="b2",
            domain=edu,
            claim_type=fact,
            score=40.0,
            consensus=ConsensusStrength.MODERATE,
        ),
        # Cell (budget, causal): 20.
        _make_claim(claim_id="b3", domain=budget, claim_type=causal, score=20.0),
        # Not scored: no cell.
        _make_claim(
            claim_id="b4",
            domain=budget,
            claim_type=fact,
            score=None,
            consensus=ConsensusStrength.INSUFFICIENT_DATA,
        ),
        _make_claim(claim_id="b5", domain=edu, claim_type=ClaimType.NORMATIVE_VALUE),
    ]
    score, cells = v.balanced_score(claims)
    assert cells == 2
    assert score == pytest.approx((65.0 + 20.0) / 2)
    # The headline score weights claims, not cells: (80 + 24 + 20) / 2.6.
    assert v.compute_veracity_score(claims)[0] == pytest.approx(124.0 / 2.6)
    assert v.balanced_score([]) == (None, 0)
    assert "same total weight" in v.BALANCED_RULE


# ---------------------------------------------------------------------------
# P2-12 (weight sensitivity)
# ---------------------------------------------------------------------------


def test_rank_scores_ties_share_the_lower_rank() -> None:
    ranks = v.rank_scores({"a": 70.0, "b": 50.0, "c": 50.0, "d": 40.0, "e": None})
    assert ranks == {"a": 1, "b": 2, "c": 2, "d": 4, "e": None}


def test_spearman_rho_uses_average_ranks() -> None:
    assert v.spearman_rho([1.0, 2.0, 3.0], [10.0, 20.0, 30.0]) == pytest.approx(1.0)
    assert v.spearman_rho([1.0, 2.0, 3.0], [3.0, 2.0, 1.0]) == pytest.approx(-1.0)
    assert v.spearman_rho([1.0], [1.0]) is None
    assert v.spearman_rho([1.0, 1.0], [1.0, 2.0]) is None


def test_compute_weighted_score_matches_the_headline_score() -> None:
    _, claims = _committed()
    by = defaultdict(list)
    for c in claims:
        by[c.candidate_id].append(c)
    for cid, rows in by.items():
        score, n, _ = v.compute_weighted_score(rows)
        assert (score, n) == v.compute_veracity_score(rows), cid


# ---------------------------------------------------------------------------
# P3-16 (timeline filter on evidence)
# ---------------------------------------------------------------------------


def _dated_claim() -> Claim:
    claim = _make_claim(claim_id="t1", statement_date=date(2026, 3, 1), score=60.0)
    early = _make_citation(cit_id="cit-early").model_copy(update={"year": 2025})
    same_year = _make_citation(cit_id="cit-same").model_copy(update={"year": 2026})
    late_day = _make_citation(cit_id="cit-late-day").model_copy(
        update={"year": 2026, "published_on": date(2026, 3, 2)}
    )
    on_day = _make_citation(cit_id="cit-on-day").model_copy(
        update={"year": 2027, "published_on": date(2026, 3, 1)}
    )
    late_year = _make_citation(cit_id="cit-late-year").model_copy(update={"year": 2027})
    no_date = _make_citation(cit_id="cit-no-date").model_copy(update={"year": None})
    return claim.model_copy(
        update={"citations": [early, same_year, late_day, on_day, late_year, no_date]}
    )


def test_filter_claims_drops_later_citations_in_a_copy() -> None:
    claim = _dated_claim()
    before = [c.id for c in claim.citations]
    (kept,) = v.filter_claims([claim], as_of=date(2026, 3, 1))
    assert [c.id for c in kept.citations] == ["cit-early", "cit-same", "cit-on-day", "cit-no-date"]
    assert kept is not claim
    assert [c.id for c in claim.citations] == before  # no mutation
    assert kept.evaluation == claim.evaluation  # the score S stays
    # Without as_of the claim is the same object.
    assert v.filter_claims([claim])[0] is claim


def test_filter_claims_keeps_the_object_when_no_citation_is_later() -> None:
    claim = _make_claim(claim_id="t2", statement_date=date(2026, 3, 1))
    assert v.filter_claims([claim], as_of=date(2026, 12, 31))[0] is claim


def test_count_claims_with_later_evidence() -> None:
    claim = _dated_claim()
    assert v.count_claims_with_later_evidence([claim], date(2026, 3, 1)) == 1
    assert v.count_claims_with_later_evidence([claim], date(2027, 12, 31)) == 0
    # A claim after as_of is out of the view, so it does not count.
    assert v.count_claims_with_later_evidence([claim], date(2026, 2, 1)) == 0


def test_summary_with_as_of_counts_later_evidence() -> None:
    claims = [_dated_claim(), _make_claim(claim_id="t3", statement_date=date(2026, 9, 1))]
    summary = vs.build_summary(
        claims, claims_sha256="0" * 64, generated_at="t", as_of=date(2026, 3, 1), resamples=50
    )
    assert summary.claims_with_later_evidence == 1
    assert summary.candidates[0].scored_claim_count == 1
    data = json.loads(vs.summary_bytes(summary))
    assert data["as_of"] == "2026-03-01"
    assert data["claims_with_later_evidence"] == 1


# ---------------------------------------------------------------------------
# Summary file: interface and byte stability
# ---------------------------------------------------------------------------


def test_summary_file_follows_the_interface() -> None:
    data = json.loads(vs.summary_bytes(_committed_summary()))
    assert list(data) == [
        "schema_version",
        "generated_at",
        "claims_sha256",
        "method",
        "candidates",
        "separability",
        "sensitivity",
    ]
    assert data["schema_version"] == "0.3.3"
    assert data["method"]["weights"] == {
        "high": 1.0,
        "moderate": 0.6,
        "contested": 0.25,
        "insufficient_data": 0.0,
    }
    assert data["method"]["band_edges"] == [20, 40, 60, 80]
    ids = [c["candidate_id"] for c in data["candidates"]]
    assert ids == sorted(ids)
    glucksmann = next(c for c in data["candidates"] if c["candidate_id"] == "glucksmann")
    assert list(glucksmann) == [
        "candidate_id",
        "weighted_score",
        "ci_low",
        "ci_high",
        "scored_claim_count",
        "weight_sum",
        "insufficient_data_count",
        "normative_claim_count",
        "support_tier",
        "near_band_edge",
        "ci_tiers",
        "few_claims",
        "balanced_score",
        "balanced_cell_count",
        "by_domain",
        "by_claim_type",
    ]
    assert glucksmann["weight_sum"] == 6.8
    assert glucksmann["near_band_edge"] is True  # 60.03 is less than 1.0 from 60
    assert glucksmann["ci_tiers"] == ["mixed_nuanced", "mostly_supported"]
    assert sum(d["n"] for d in glucksmann["by_domain"].values()) == 13
    assert sum(d["n"] for d in glucksmann["by_claim_type"].values()) == 13
    vs.VeracitySummaryFile.model_validate(data)


def test_cli_writes_byte_stable_output(tmp_path) -> None:  # noqa: ANN001
    runner = CliRunner()
    outs = []
    for name in ("a.json", "b.json"):
        out = tmp_path / name
        result = runner.invoke(
            vs.app, ["summary", "--claims", str(LIVE_CLAIMS_PATH), "--out", str(out)]
        )
        assert result.exit_code == 0, result.output
        outs.append(out.read_bytes())
    assert outs[0] == outs[1]
    assert outs[0].endswith(b"}\n") and b"\r" not in outs[0]
    data = json.loads(outs[0])
    assert data["claims_sha256"] == hashlib.sha256(LIVE_CLAIMS_PATH.read_bytes()).hexdigest()
    live_raw = LIVE_CLAIMS_PATH.read_bytes()
    live_claims, live_meta = vs.load_claims(live_raw)
    assert data["generated_at"] == vs.default_generated_at(live_meta)  # exported_at
    assert outs[0] == vs.summary_bytes(
        vs.build_summary(
            live_claims,
            claims_sha256=data["claims_sha256"],
            generated_at=data["generated_at"],
        )
    )


def test_committed_summary_file_comes_from_the_live_claims() -> None:
    raw = LIVE_CLAIMS_PATH.read_bytes()
    claims, meta = vs.load_claims(raw)
    expected = vs.summary_bytes(
        vs.build_summary(
            claims,
            claims_sha256=hashlib.sha256(raw).hexdigest(),
            generated_at=vs.default_generated_at(meta),
        )
    )
    assert (DATA_DIR / "processed" / "veracity_summary.json").read_bytes() == expected
