"""Proposed value rule v2 (deviation 51). A TEST rule: no release code uses it.

Rule v1 (``value.stance_value``) stays the rule of the site until the owner accepts v2.
Rule v2 has four parts. Each part can only move a value nearer to 0 or remove it. No part
changes the side of a value or makes it stronger.

1. ``refusal``: a refused condition costs half a step at each level, not only at full support.
2. ``silence``: partial words on one demand and silence on another demand give no value.
3. ``cap``: full strength needs one reading of full strength (``cap_strength``).
4. ``order``: two opposite statements with an unknown order give ``balance``
   (``order_is_unknown``).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Any, Final

from french_elections.retrieval.coding import DIRECTION, combine
from french_elections.retrieval.selection import days_before
from french_elections.retrieval.value import stance_value

PARTS: Final[frozenset[str]] = frozenset({"refusal", "silence", "cap", "order"})
FULL: Final[dict[float, str]] = {1.0: "agree", -1.0: "disagree"}


def condition_refused(
    clauses: Sequence[Mapping[str, Any]], codes: Mapping[str, str | None], side: str
) -> bool:
    """Say if a clause that is not core goes against ``side`` (same triggers as rule v1).

    For both sides: another independent clause is balanced or goes the other way. For
    support only: the means or the concession is balanced or opposed.
    """
    opposite = "oppose" if side == "support" else "support"
    for c in clauses:
        code = codes[str(c["id"])]
        if code is None or (c["kind"] == "independent" and c["core"]):
            continue
        if c["kind"] != "independent" and side == "oppose":
            continue
        if code == "balance" or code.startswith(opposite):
            return True
    return False


def stance_value_v2(
    clauses: list[dict[str, Any]],
    codes: dict[str, str | None],
    parts: Collection[str] = PARTS,
) -> tuple[float | None, str]:
    """Compute the value of one cell with the parts ``refusal`` and ``silence``."""
    value, reason = stance_value(clauses, codes)
    if not value:
        return value, reason
    side = "support" if value > 0 else "oppose"
    core = [codes[str(c["id"])] for c in clauses if c["kind"] == "independent" and c["core"]]
    complete = all(code == side for code in core)
    if "refusal" in parts and not complete and condition_refused(clauses, codes, side):
        return 0.0, f"{side}_part_condition_refused"
    if "silence" in parts and side not in core and None in core:
        return None, "partial_and_silent"
    return value, reason


def cap_strength(value: float | None, readings: Iterable[Collection[str]]) -> float | None:
    """Return half strength if a full value has no reading of full strength.

    ``readings`` has one entry for each passage that speaks about all core clauses: the
    stances that the readers gave to it. Without such a passage, no single reading can
    test the strength, and the value stays.
    """
    if value not in FULL:
        return value
    tested = list(readings)
    if not tested or any(FULL[value] in r for r in tested):
        return value
    return value / 2


def order_is_unknown(entries: Iterable[Mapping[str, Any]]) -> bool:
    """Say if one coder's statements on a clause conflict and their order is not known.

    ``entries`` has the fields of ``coding.combine`` and ``estimated``. The result is true
    if a statement of the 30 days before the newest one has another direction, and one of
    these conflicting statements or the newest one has an estimated date.
    """
    coded = [e for e in entries if e["code"] is not None]
    result = combine(coded)
    if "contradiction" not in result["flags"]:
        return False
    newest = next(e for e in coded if e["n"] == result["newest"])
    others = [
        e
        for e in coded
        if DIRECTION[e["code"]] != DIRECTION[newest["code"]]
        and e["date"] >= days_before(newest["date"], 30)
    ]
    return any(e["estimated"] for e in [newest, *others])
