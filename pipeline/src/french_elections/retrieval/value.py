"""Value rule of the retrieval protocol v1 (section 6.4) and the two test rules of section 9.

``stance_value`` is a copy of ``docs/protocol/retrieval_v1_value.py`` without change. A test
makes sure that both give the same result for each item of the codebook.
"""

from __future__ import annotations

import math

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


SCORE = {
    "support": 1.0,
    "support_partial": 0.5,
    "balance": 0.0,
    "oppose_partial": -0.5,
    "oppose": -1.0,
}


def _core(clauses: list[dict[str, object]]) -> list[str]:
    return [str(c["id"]) for c in clauses if c["kind"] == "independent" and c["core"]]


def first_core_value(
    clauses: list[dict[str, object]], codes: dict[str, str | None]
) -> float | None:
    """Test rule of section 9: use only the first core clause in the order of the codebook."""
    code = codes[_core(clauses)[0]]
    return None if code is None else SCORE[code]


def mean_value(clauses: list[dict[str, object]], codes: dict[str, str | None]) -> float | None:
    """Test rule of section 9: the mean score of the coded core clauses.

    The mean goes to the nearest step of 0.5. A mean between two steps goes to the step
    nearer to 0.
    """
    scores = [SCORE[str(codes[k])] for k in _core(clauses) if codes[k] is not None]
    if not scores:
        return None
    mean = sum(scores) / len(scores)
    return math.copysign(math.ceil(abs(mean) * 2 - 0.5) / 2, mean) + 0.0
