"""Agreement of the two coders before the adjudication (retrieval protocol v1, section 6.6).

kappa compares "value" against ``null`` on the cells with a non-empty packet. alpha
compares the values on the cells that both coders valued. Always show both. The raw
agreement and Gwet's AC1 are for the report only. The gate uses kappa and alpha.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from french_elections.audits import krippendorff_alpha

GO = 0.80
WARNING = 0.67
DIGITS = 6


def null_kappa(values_a: Sequence[float | None], values_b: Sequence[float | None]) -> float | None:
    """Cohen's kappa with two categories: "value" and ``null``.

    If the expected agreement is 1, both coders put all cells in one category. Then the
    observed agreement is also 1, and the function gives 1.0. No cells give ``None``.
    """
    n = len(values_a)
    if n != len(values_b):
        raise ValueError("both coders need the same cells")
    if n == 0:
        return None
    observed = sum((a is None) == (b is None) for a, b in zip(values_a, values_b, strict=True)) / n
    null_a = sum(a is None for a in values_a) / n
    null_b = sum(b is None for b in values_b) / n
    expected = null_a * null_b + (1 - null_a) * (1 - null_b)
    if expected == 1:
        return 1.0
    return (observed - expected) / (1 - expected)


def null_raw_and_ac1(
    values_a: Sequence[float | None], values_b: Sequence[float | None]
) -> tuple[float | None, float | None]:
    """Return the raw agreement on "value" against ``null`` and Gwet's AC1 (report only).

    AC1 uses the chance agreement ``2 q (1 - q)``. ``q`` is the mean share of ``null`` of
    the two coders.
    """
    n = len(values_a)
    if n == 0:
        return None, None
    observed = sum((a is None) == (b is None) for a, b in zip(values_a, values_b, strict=True)) / n
    q = (sum(a is None for a in values_a) + sum(b is None for b in values_b)) / (2 * n)
    chance = 2 * q * (1 - q)
    return observed, (observed - chance) / (1 - chance)


def gate(kappa: float | None, alpha: float | None) -> str:
    """Gate of section 6.6: ``go`` at 0.80 or more, ``warning`` from 0.67, else ``stop``."""
    if kappa is None or alpha is None:
        return "stop"
    low = min(kappa, alpha)
    return "go" if low >= GO else "warning" if low >= WARNING else "stop"


def _round(x: float | None) -> float | None:
    return None if x is None else round(x, DIGITS) + 0.0


def summary(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Return kappa, alpha, opposite signs, counts, mean difference A − B and the gate."""
    a = [r["value_a"] for r in rows]
    b = [r["value_b"] for r in rows]
    both = [(x, y) for x, y in zip(a, b, strict=True) if x is not None and y is not None]
    alpha = (
        krippendorff_alpha([x for x, _ in both], [y for _, y in both], level="ordinal")
        if both
        else None
    )
    kappa = null_kappa(a, b)
    raw, ac1 = null_raw_and_ac1(a, b)
    mean_diff = sum(x - y for x, y in both) / len(both) if both else None
    return {
        "n_cells": len(rows),
        "n_both_valued": len(both),
        "kappa": _round(kappa),
        "raw_agreement": _round(raw),
        "ac1": _round(ac1),
        "alpha": _round(alpha),
        "opposite_signs": sum(x * y < 0 for x, y in both),
        "mean_diff_a_minus_b": _round(mean_diff),
        "gate": gate(kappa, alpha),
    }


def agreement_report(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Return the content of agreement.json.

    ``rows`` holds ``candidate_id``, ``domain``, ``value_a`` and ``value_b`` for each cell
    with a non-empty packet.
    """
    rows = sorted(rows, key=lambda r: (r["candidate_id"], r["domain"], r.get("cell", "")))
    report = summary(rows)
    for key, field in (("by_domain", "domain"), ("by_candidate", "candidate_id")):
        names = sorted({r[field] for r in rows})
        report[key] = {name: summary([r for r in rows if r[field] == name]) for name in names}
    return report
