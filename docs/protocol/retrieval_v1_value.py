"""Reference implementation of the value rule of the retrieval protocol v1 (section 6.4).

Input: the clauses of one quiz item and one code for each clause. Output: the 5-point
value or ``None``, and the reason. The script uses no candidate, party or source data.

Run ``python3 docs/protocol/retrieval_v1_value.py`` to check the test cases.
"""

from __future__ import annotations

CODES = {"support", "support_partial", "oppose", "oppose_partial", "balance", None}


def stance_value(
    clauses: list[dict[str, object]], codes: dict[str, str | None]
) -> tuple[float | None, str]:
    """Compute the value of one cell from the final clause codes."""
    unknown = {code for code in codes.values() if code not in CODES}
    if unknown:
        raise ValueError(f"Unknown clause codes: {sorted(map(str, unknown))}")
    if set(codes) != {str(c["id"]) for c in clauses}:
        raise ValueError("Each clause needs exactly one code")

    independent = [str(c["id"]) for c in clauses if c["kind"] == "independent"]
    core = [str(c["id"]) for c in clauses if c["kind"] == "independent" and c["core"]]
    other = [k for k in independent if k not in core]
    if not core:
        raise ValueError("Each item needs a core clause")
    coded = {k: str(codes[k]) for k in core if codes[k] is not None}
    if not coded:
        secondary = any(codes[k] is not None for k in codes)
        return None, "secondary_clause_only" if secondary else "no_clause"

    # Only core clauses set the side. Other clauses can never change the sign.
    support = [k for k, v in coded.items() if v.startswith("support")]
    oppose = [k for k, v in coded.items() if v.startswith("oppose")]
    if len(support) == len(oppose):
        return 0.0, "mixed_equal" if support else "balance_only"
    side, opposite = ("support", "oppose") if len(support) > len(oppose) else ("oppose", "support")
    sign = 1.0 if side == "support" else -1.0

    if not all(codes[k] == side for k in core):
        return 0.5 * sign, f"{side}_part"
    if any(str(codes[k]).startswith(opposite) or codes[k] == "balance" for k in other):
        return 0.5 * sign, f"{side}_other_clause_differs"
    # Means and concessions describe how to do the demand. They matter only with support.
    details = [str(c["id"]) for c in clauses if c["kind"] in ("means_of_A", "concession")]
    if side == "support" and any(
        str(codes[k]).startswith("oppose") or codes[k] == "balance" for k in details
    ):
        return 0.5, "support_without_means_or_concession"
    return sign, f"{side}_all"


def _self_test() -> None:
    item = [
        {"id": "A", "kind": "independent", "core": True},
        {"id": "B", "kind": "independent", "core": True},
        {"id": "C", "kind": "independent", "core": False},
        {"id": "M", "kind": "means_of_A"},
        {"id": "X", "kind": "concession"},
    ]
    cases = [
        (("support", "support", None, None, None), 1.0),
        (("support", "support", "oppose", None, None), 0.5),
        (("support", "support", None, "oppose", None), 0.5),
        (("support", "support", None, None, "balance"), 0.5),
        (("support", None, "support", None, None), 0.5),
        (("support_partial", "support", None, None, None), 0.5),
        (("support", "balance", None, None, None), 0.5),
        (("oppose", "oppose", None, "support", "support"), -1.0),
        (("oppose", "oppose", "support", None, None), -0.5),
        (("oppose", None, "support", None, None), -0.5),
        (("support", "oppose", "support", None, None), 0.0),
        (("balance", None, "support", None, None), 0.0),
        ((None, None, "support", None, None), None),
        ((None, None, None, "support", "support"), None),
        ((None, None, None, None, None), None),
    ]
    for codes, expected in cases:
        value, reason = stance_value(item, dict(zip("ABCMX", codes, strict=True)))
        assert value == expected, (codes, value, reason)
    print(f"{len(cases)} test cases passed")


if __name__ == "__main__":
    _self_test()
