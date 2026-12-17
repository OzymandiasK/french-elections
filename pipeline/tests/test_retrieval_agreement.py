"""Tests of the agreement numbers and the gate (protocol section 6.6)."""

from __future__ import annotations

import pytest

from french_elections.audits import krippendorff_alpha
from french_elections.retrieval.agreement import (
    agreement_report,
    gate,
    null_kappa,
    null_raw_and_ac1,
    summary,
)

A = [1, None, 0.5, None, -1, 0.5, None, 1, 1, 0]
B = [1, None, None, None, -1, 0.5, 0.5, 0.5, 1, -0.5]


def test_kappa_against_a_hand_computed_example():
    # Observed 8/10. Null share A 0.3, B 0.3. Expected 0.3*0.3 + 0.7*0.7 = 0.58.
    assert null_kappa(A, B) == pytest.approx((0.8 - 0.58) / (1 - 0.58))
    assert null_kappa(A, B) == pytest.approx(0.523810, abs=1e-6)


def test_kappa_when_the_expected_agreement_is_1():
    assert null_kappa([1, 0.5, -1], [0.5, 0.5, 1]) == 1.0
    assert null_kappa([None, None], [None, None]) == 1.0
    assert null_kappa([], []) is None


def test_raw_agreement_and_ac1():
    raw, ac1 = null_raw_and_ac1(A, B)
    q = (3 + 3) / 20
    assert raw == pytest.approx(0.8)
    assert ac1 == pytest.approx((0.8 - 2 * q * (1 - q)) / (1 - 2 * q * (1 - q)))


def test_alpha_uses_only_the_cells_that_both_coders_valued():
    rows = [{"value_a": a, "value_b": b} for a, b in zip(A, B, strict=True)]
    both = [(a, b) for a, b in zip(A, B, strict=True) if a is not None and b is not None]
    expected = krippendorff_alpha([a for a, _ in both], [b for _, b in both], level="ordinal")
    result = summary(rows)
    assert result["alpha"] == round(expected, 6)
    assert result["n_both_valued"] == 6
    assert result["opposite_signs"] == 0
    more_nulls = rows + [{"value_a": None, "value_b": 1}, {"value_a": -1, "value_b": None}]
    assert summary(more_nulls)["alpha"] == result["alpha"]
    assert summary(more_nulls)["kappa"] != result["kappa"]


def test_opposite_signs_mean_difference_and_no_valued_cell():
    rows = [{"value_a": 1, "value_b": -0.5}, {"value_a": 0.5, "value_b": 0.5}]
    result = summary(rows)
    assert result["opposite_signs"] == 1
    assert result["mean_diff_a_minus_b"] == 0.75
    empty = summary([{"value_a": None, "value_b": 1}])
    assert empty["alpha"] is None and empty["gate"] == "stop"


@pytest.mark.parametrize(
    ("kappa", "alpha", "expected"),
    [
        (0.9, 0.8, "go"),
        (0.81, 0.79, "warning"),
        (0.67, 0.95, "warning"),
        (0.66, 0.9, "stop"),
        (None, 0.9, "stop"),
    ],
)
def test_gate(kappa, alpha, expected):
    assert gate(kappa, alpha) == expected


def test_report_by_domain_and_candidate():
    rows = [
        {"cell": "x|1", "candidate_id": "x", "domain": "health", "value_a": 1, "value_b": 1},
        {"cell": "x|2", "candidate_id": "x", "domain": "education", "value_a": 1, "value_b": 0.5},
        {"cell": "y|1", "candidate_id": "y", "domain": "health", "value_a": None, "value_b": -1},
    ]
    report = agreement_report(rows)
    assert report["n_cells"] == 3
    assert sorted(report["by_domain"]) == ["education", "health"]
    assert report["by_candidate"]["x"]["mean_diff_a_minus_b"] == 0.25
    assert report["by_candidate"]["y"]["n_both_valued"] == 0
