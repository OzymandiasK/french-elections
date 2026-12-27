"""Tests of the proposed value rule v2 (deviation 51)."""

from __future__ import annotations

import itertools

import pytest

from french_elections.retrieval import core
from french_elections.retrieval.value import stance_value
from french_elections.retrieval.value_v2 import cap_strength, order_is_unknown, stance_value_v2

ALL_CODES = ["support", "support_partial", "oppose", "oppose_partial", "balance", None]
ITEM = [
    {"id": "A", "kind": "independent", "core": True},
    {"id": "B", "kind": "independent", "core": True},
    {"id": "C", "kind": "independent", "core": False},
    {"id": "M", "kind": "means_of_A"},
    {"id": "X", "kind": "concession"},
]


@pytest.mark.parametrize(
    ("codes", "expected"),
    [
        (("support", "support", None, None, None), 1.0),
        (("support", "support", None, None, "oppose"), 0.5),
        (("support", None, None, None, None), 0.5),
        (("support", None, None, None, "oppose"), 0.0),
        (("support_partial", "support", None, "balance", None), 0.0),
        (("support_partial", None, None, None, None), None),
        (("support_partial", None, None, None, "oppose"), 0.0),
        (("support_partial", "support_partial", None, None, None), 0.5),
        (("oppose_partial", None, None, None, None), None),
        (("oppose", None, None, None, "support"), -0.5),
        (("oppose", None, "support", None, None), 0.0),
        (("oppose", "oppose", None, "support", "support"), -1.0),
        (("balance", None, None, None, None), 0.0),
    ],
)
def test_rows_of_the_table(codes, expected):
    assert stance_value_v2(ITEM, dict(zip("ABCMX", codes, strict=True)))[0] == expected


def test_v2_never_changes_the_side_or_adds_strength():
    for item in core.load_json(core.CODEBOOK_PATH)["items"]:
        ids = [c["id"] for c in item["clauses"]]
        for combo in itertools.product(ALL_CODES, repeat=len(ids)):
            codes = dict(zip(ids, combo, strict=True))
            old, new = stance_value(item["clauses"], codes), stance_value_v2(item["clauses"], codes)
            assert stance_value_v2(item["clauses"], codes, parts=()) == old
            if not old[0]:
                assert new == old
            elif new[0] is not None:
                assert abs(new[0]) <= abs(old[0]) and new[0] * old[0] >= 0


def test_cap_needs_a_full_reading_only_if_one_passage_covers_all_demands():
    assert cap_strength(1.0, [{"partly_agree"}]) == 0.5
    assert cap_strength(1.0, [{"partly_agree"}, {"partly_agree", "agree"}]) == 1.0
    assert cap_strength(-1.0, [{"partly_disagree", "agree"}]) == -0.5
    assert cap_strength(1.0, []) == 1.0
    assert cap_strength(0.5, [{"mixed"}]) == 0.5
    assert cap_strength(None, []) is None


def _e(n, day, code, estimated=False):
    return {"n": n, "date": day, "level": "S1", "code": code, "estimated": estimated}


def test_order_is_unknown_only_for_a_near_conflict_with_an_estimated_date():
    near = [_e(1, "2026-12-19", "support", True), _e(2, "2026-11-27", "oppose")]
    assert order_is_unknown(near)
    assert not order_is_unknown([{**e, "estimated": False} for e in near])
    assert not order_is_unknown([near[0], _e(2, "2026-10-01", "oppose")])
    assert not order_is_unknown([near[0], _e(2, "2026-11-27", "support_partial")])
    assert not order_is_unknown([_e(1, "2026-12-19", None), _e(2, "2026-11-27", None)])
