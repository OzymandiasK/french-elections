"""Seeded stratified sampling of claims for future batches (P2-10, balance the sample).

The review of 2026-12-20 found that 70 % of the new claims of batch 004 are
``fiscal_legal_feasibility``. This module gives two deterministic tools:

- ``breadth_order`` orders the (candidate, domain) groups of the pool step round by round.
  Each round gives each candidate one more domain, so a total cap cuts all candidates
  evenly. The pool step uses it only with ``sampler="stratified"``.
- ``stratified_sample`` selects claims after the rewrite step, when the claim type is known.
  Quotas: at most one claim for each (candidate, domain) cell, and no claim type above a
  cap share of the sample (default 50 %).

Batch 004 keeps its own rule (at most one claim per candidate and domain, seeded group
order). Its replay does not use this module.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from french_elections.retrieval import core

SAMPLERS: Final[tuple[str, str]] = ("batch004", "stratified")
DEFAULT_MAX_TYPE_SHARE: Final[float] = 0.5
SAMPLE_FILE: Final[str] = "sample.jsonl"
SAMPLE_REPORT_FILE: Final[str] = "sample_report.json"


def breadth_order(keys: Iterable[tuple[str, str]], seed: str) -> list[tuple[str, str]]:
    """Order ``(candidate_id, domain)`` keys round by round across candidates.

    Candidates follow ``order_key(seed, "candidate|<id>")``. The domains of one candidate
    follow ``order_key(seed, "<id>|<domain>")``. Round ``r`` takes the ``r``-th domain of
    each candidate that still has one.
    """
    by_candidate: dict[str, list[str]] = defaultdict(list)
    for candidate, domain in set(keys):
        by_candidate[candidate].append(domain)
    candidates = sorted(by_candidate, key=lambda c: core.order_key(seed, f"candidate|{c}"))
    for candidate in candidates:
        by_candidate[candidate].sort(key=lambda d: core.order_key(seed, f"{candidate}|{d}"))
    ordered: list[tuple[str, str]] = []
    depth = max((len(v) for v in by_candidate.values()), default=0)
    for rank in range(depth):
        for candidate in candidates:
            domains = by_candidate[candidate]
            if rank < len(domains):
                ordered.append((candidate, domains[rank]))
    return ordered


def type_cap(n: int, max_type_share: float) -> int:
    """Return the most claims of one type in a sample of ``n`` (at least 1)."""
    if not 0.0 < max_type_share <= 1.0:
        raise ValueError(f"max_type_share must be in (0, 1], got {max_type_share}")
    return max(1, math.floor(n * max_type_share))


def stratified_sample(
    rows: Sequence[Mapping[str, Any]],
    seed: str,
    n: int,
    *,
    max_type_share: float = DEFAULT_MAX_TYPE_SHARE,
) -> dict[str, Any]:
    """Select at most ``n`` claims with quotas per candidate, domain and claim type.

    Each row needs ``claim_key``, ``candidate_id``, ``domain`` and ``claim_type``.

    Steps:
    1. Order the cells ``(candidate, domain)`` with ``breadth_order``.
    2. In each cell, order the rows by ``order_key(seed, claim_key)``.
    3. Walk the cells round by round. In each cell, take the first row whose claim type is
       below the type cap. Take at most one row for each cell.
    4. Stop at ``n`` rows. A shortfall stays in the report; the sampler adds no row
       above a quota.

    Returns ``{"claim_keys", "report"}``. ``claim_keys`` is sorted.
    """
    if n < 1:
        raise ValueError("n must be at least 1")
    cap = type_cap(n, max_type_share)
    cells: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        for field in ("claim_key", "candidate_id", "domain", "claim_type"):
            if not isinstance(row.get(field), str) or not str(row[field]).strip():
                raise ValueError(f"row without {field}: {row!r}")
        cells[(str(row["candidate_id"]), str(row["domain"]))].append(row)
    for cell_rows in cells.values():
        cell_rows.sort(key=lambda r: core.order_key(seed, str(r["claim_key"])))

    types: Counter[str] = Counter()
    chosen: list[Mapping[str, Any]] = []
    capped_out: list[str] = []
    for cell in breadth_order(cells, seed):
        if len(chosen) >= n:
            break
        pick = next((r for r in cells[cell] if types[str(r["claim_type"])] < cap), None)
        if pick is None:
            capped_out.append(f"{cell[0]}|{cell[1]}")
            continue
        types[str(pick["claim_type"])] += 1
        chosen.append(pick)

    by_candidate: dict[str, set[str]] = defaultdict(set)
    for row in chosen:
        by_candidate[str(row["candidate_id"])].add(str(row["domain"]))
    report = {
        "seed_rule": "breadth_order(candidate, domain), then order_key(seed, claim_key)",
        "n_target": n,
        "n_selected": len(chosen),
        "shortfall": n - len(chosen),
        "max_type_share": max_type_share,
        "type_cap": cap,
        "by_claim_type": dict(sorted(types.items())),
        "domains_by_candidate": {c: len(d) for c, d in sorted(by_candidate.items())},
        "cells_available": len(cells),
        "cells_skipped_by_type_cap": sorted(capped_out),
    }
    return {"claim_keys": sorted(str(r["claim_key"]) for r in chosen), "report": report}


def sample_run(
    run_dir: Path,
    n: int,
    *,
    max_type_share: float = DEFAULT_MAX_TYPE_SHARE,
) -> dict[str, Any]:
    """Sample locked propositions of a run, then write and lock ``sample.jsonl``.

    Reads locked ``run.json`` (seed), ``claims_pool.jsonl`` (candidate and domain) and
    ``propositions.jsonl`` (claim type). Writes ``sample_report.json`` beside it.
    ``raw-claims --part sample`` then keeps only the sampled claims.
    """
    for name in ("run.json", "claims_pool.jsonl", "propositions.jsonl"):
        core.check_lock(run_dir, name)
    seed = str(core.load_json(run_dir / "run.json")["seed"])
    pool = {r["claim_key"]: r for r in core.read_jsonl(run_dir / "claims_pool.jsonl")}
    rows = []
    for prop in core.read_jsonl(run_dir / "propositions.jsonl"):
        key = str(prop["claim_key"])
        if key not in pool:
            raise ValueError(f"Unknown claim_key in propositions.jsonl: {key}")
        rows.append(
            {
                "claim_key": key,
                "candidate_id": pool[key]["candidate_id"],
                "domain": pool[key]["domain"],
                "claim_type": prop["claim_type"],
            }
        )
    result = stratified_sample(rows, seed, n, max_type_share=max_type_share)
    core.write_jsonl(run_dir / SAMPLE_FILE, [{"claim_key": k} for k in result["claim_keys"]])
    digest = core.lock(run_dir, SAMPLE_FILE)
    core.write_json(run_dir / SAMPLE_REPORT_FILE, result["report"])
    core.lock(run_dir, SAMPLE_REPORT_FILE)
    return {**result["report"], "sample_sha256": digest}


__all__ = [
    "DEFAULT_MAX_TYPE_SHARE",
    "SAMPLERS",
    "SAMPLE_FILE",
    "breadth_order",
    "sample_run",
    "stratified_sample",
    "type_cap",
]
