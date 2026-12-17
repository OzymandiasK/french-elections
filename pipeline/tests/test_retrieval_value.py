"""Tests of the value rule (protocol section 6.4) and the two test rules of section 9."""

from __future__ import annotations

import importlib.util
import itertools

import pytest

from french_elections.config import DOCS_DIR
from french_elections.retrieval import core
from french_elections.retrieval.value import CODES, first_core_value, mean_value, stance_value

ALL_CODES = ["support", "support_partial", "oppose", "oppose_partial", "balance", None]
ITEM = [
    {"id": "A", "kind": "independent", "core": True},
    {"id": "B", "kind": "independent", "core": True},
    {"id": "C", "kind": "independent", "core": False},
    {"id": "M", "kind": "means_of_A"},
    {"id": "X", "kind": "concession"},
]


def _reference():
    path = DOCS_DIR / "protocol" / "retrieval_v1_value.py"
    spec = importlib.util.spec_from_file_location("retrieval_v1_value_reference", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_same_result_as_reference_for_every_item_and_every_code_combination():
    reference = _reference()
    assert reference.CODES == CODES
    items = core.load_json(core.CODEBOOK_PATH)["items"]
    checked = 0
    for item in items:
        ids = [c["id"] for c in item["clauses"]]
        for combo in itertools.product(ALL_CODES, repeat=len(ids)):
            codes = dict(zip(ids, combo, strict=True))
            assert stance_value(item["clauses"], codes) == reference.stance_value(
                item["clauses"], codes
            )
            checked += 1
    assert len(items) == 40
    assert checked > 40 * 6


@pytest.mark.parametrize(
    ("codes", "expected", "reason"),
    [
        (("support", "support", None, None, None), 1.0, "support_all"),
        (("support", "balance", None, None, None), 0.5, "support_part"),
        (("support_partial", "support", None, None, None), 0.5, "support_part"),
        (("support", None, "support", None, None), 0.5, "support_part"),
        (("oppose", "support", "support", None, None), 0.0, "mixed_equal"),
        (("support", "support", "oppose", None, None), 0.5, "support_other_clause_differs"),
        (("support", "support", "balance", None, None), 0.5, "support_other_clause_differs"),
        (("support", "support", None, "oppose", None), 0.5, "support_without_means_or_concession"),
        (("support", "support", None, None, "balance"), 0.5, "support_without_means_or_concession"),
        (("oppose", "oppose", None, "support", "support"), -1.0, "oppose_all"),
        (("oppose", "oppose", "support", None, None), -0.5, "oppose_other_clause_differs"),
        (("oppose_partial", "oppose", None, None, None), -0.5, "oppose_part"),
        (("balance", "balance", None, None, None), 0.0, "balance_only"),
        (("balance", None, "support", None, None), 0.0, "balance_only"),
        ((None, None, "support", None, None), None, "secondary_clause_only"),
        ((None, None, None, None, None), None, "no_clause"),
    ],
)
def test_each_row_of_the_value_table(codes, expected, reason):
    assert stance_value(ITEM, dict(zip("ABCMX", codes, strict=True))) == (expected, reason)


def test_unknown_code_and_missing_clause_raise():
    with pytest.raises(ValueError):
        stance_value(ITEM, dict(zip("ABCMX", ["yes", None, None, None, None], strict=True)))
    with pytest.raises(ValueError):
        stance_value(ITEM, {"A": "support"})


def test_first_core_rule_uses_only_the_first_core_clause():
    codes = dict(zip("ABCMX", ["oppose_partial", "support", None, None, None], strict=True))
    assert first_core_value(ITEM, codes) == -0.5
    assert first_core_value(ITEM, {**codes, "A": None}) is None


def test_mean_rule_rounds_to_the_scale_and_a_tie_goes_to_zero():
    base = dict.fromkeys("ABCMX")
    assert mean_value(ITEM, {**base, "A": "support", "B": "support_partial"}) == 0.5
    assert mean_value(ITEM, {**base, "A": "oppose", "B": "oppose_partial"}) == -0.5
    assert mean_value(ITEM, {**base, "A": "support", "B": "oppose_partial"}) == 0.0
    assert mean_value(ITEM, {**base, "A": "support"}) == 1.0
    assert mean_value(ITEM, {**base, "C": "support"}) is None
    assert str(mean_value(ITEM, {**base, "A": "oppose_partial", "B": "balance"})) == "0.0"
