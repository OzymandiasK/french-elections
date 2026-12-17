"""Compare item-agreement kernels for the quiz candidate match score.

The script reads the real candidate stance matrix. It scores the same simulated
respondents with each kernel. It prints Markdown tables. The seed is fixed, so each run
gives the same numbers. Decision record: `docs/decisions.md` (D48).

Usage (from `pipeline/`):

    uv run python scripts/simulate_match_kernels.py            # Core-15
    uv run python scripts/simulate_match_kernels.py --bank all # 40 items
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
SEEDS = REPO_ROOT / "data" / "seeds"
LEVELS = np.array([-1.0, -0.5, 0.0, 0.5, 1.0])
MIN_COVERAGE = 0.5
SEED = 20261217
N_RANDOM = 1000

# Core-15 answers that fit the percentages of two real testers (v0.2 formula, error of
# 1 point or less on each reported candidate). The fit is not unique: other answers can
# give the same percentages. The testers did not send their answers.
TESTER_FITS = {
    "Tester A (fit)": [0, 0.5, 1, -0.5, 0.5, -0.5, 0.5, -1, -0.5, 1, 1, 0.5, 0, -0.5, 0.5],
    "Tester B (fit)": [0, -0.5, -0.5, -0.5, 0, -0.5, 0.5, 1, -0.5, 0, -0.5, 0, 1, 1, 0.5],
}


def _table(fn) -> np.ndarray:
    return np.array([[fn(u, c) for c in LEVELS] for u in LEVELS])


def _tiered(same_side: float, one_neutral_half: float, one_neutral_full: float):
    def kernel(u: float, c: float) -> float:
        if u == c:
            return 1.0
        if u * c > 0:
            return same_side
        if u * c < 0:
            return 0.0
        return one_neutral_half if abs(u - c) == 0.5 else one_neutral_full

    return kernel


def _three_regime(u: float, c: float) -> float:
    """Second-model proposal: three linear regimes by the sign of `u * c`. `s(0, 0) = 0.5`."""
    d = abs(u - c)
    if u * c > 0:
        return 1 - 0.3 * d
    return 0.5 - 0.25 * d if u * c == 0 else 0.3 - 0.15 * d


# Each kernel is a 5x5 table: rows = respondent answer, columns = candidate stance.
KERNELS: dict[str, np.ndarray] = {
    "L1 (v0.2)": _table(lambda u, c: 1 - abs(u - c) / 2),
    "L2 quadratic": _table(lambda u, c: 1 - (abs(u - c) / 2) ** 2),
    "Convex L1 (1-d/2)^2": _table(lambda u, c: (1 - abs(u - c) / 2) ** 2),
    "Truncated L1 max(0,1-d)": _table(lambda u, c: max(0.0, 1 - abs(u - c))),
    "L1 + scalar product": _table(lambda u, c: 0.5 * (1 - abs(u - c) / 2) + 0.25 * (1 + u * c)),
    "Graded 1/.75/.5/.25/0": _table(_tiered(0.75, 0.5, 0.25)),
    "Three-regime, s(0,0)=.5": _table(_three_regime),
    "Directional 1/.75/.25/0": _table(_tiered(0.75, 0.25, 0.25)),
}


def load_bank(bank: str) -> tuple[list[str], list[str], np.ndarray, np.ndarray, np.ndarray]:
    """Return candidate ids, item ids, the stance matrix (NaN = uncoded) and axis weights."""
    seed = json.loads((SEEDS / "candidate_stances_seed.json").read_text(encoding="utf-8"))
    raw = json.loads((SEEDS / "quiz_items_seed.json").read_text(encoding="utf-8"))
    items = raw["quiz_items"]
    if bank == "core":
        items = [item for item in items if item["tier"] == "core_15"]
    cands = seed["metadata"]["active_candidate_ids"]
    matrix = np.full((len(cands), len(items)), np.nan)
    for j, item in enumerate(items):
        for pos in seed["stances_by_quiz_item"][item["id"]]:
            if pos["candidate_id"] in cands and pos["stance"] is not None:
                matrix[cands.index(pos["candidate_id"]), j] = pos["stance"]
    ax = np.array([item["axis_weights"]["x"] for item in items])
    ay = np.array([item["axis_weights"]["y"] for item in items])
    return cands, [item["id"] for item in items], matrix, ax, ay


def score(kernel: np.ndarray, users: np.ndarray, matrix: np.ndarray) -> np.ndarray:
    """Return match percentages, shape (respondents, candidates)."""
    u_idx = np.rint((users + 1) * 2).astype(int)
    coded = ~np.isnan(matrix)
    c_idx = np.rint((np.nan_to_num(matrix) + 1) * 2).astype(int)
    points = kernel[u_idx[:, None, :], c_idx[None, :, :]] * coded[None, :, :]
    return 100 * points.sum(axis=2) / coded.sum(axis=1)[None, :]


def mean_ranks(scores: np.ndarray) -> np.ndarray:
    """Return the mean rank of each candidate. Tied candidates share the average rank."""
    above = (scores[:, None, :] > scores[:, :, None] + 1e-9).sum(axis=2)
    equal = (np.abs(scores[:, None, :] - scores[:, :, None]) <= 1e-9).sum(axis=2)
    return (above + (equal + 1) / 2).mean(axis=0)


def archetypes(ax: np.ndarray, ay: np.ndarray) -> dict[str, np.ndarray]:
    """Build synthetic respondents from target (x, y) positions and the item weights."""
    targets = {
        "Far left": (-1.0, 1.0),
        "Centre left": (-0.5, 0.5),
        "Centre": (0.1, 0.1),
        "Centre right": (0.5, 0.0),
        "Right": (1.0, -0.5),
        "Far right": (0.0, -1.0),
        "Cross: left econ / auth cult": (-1.0, -1.0),
        "Cross: right econ / lib cult": (1.0, 1.0),
    }
    out = {}
    for name, (tx, ty) in targets.items():
        signal = (ax * tx + ay * ty) / (np.abs(ax) + np.abs(ay))
        out[name] = np.round(np.clip(signal, -1, 1) * 2) / 2
    return out


def md(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bank", choices=("core", "all"), default="core")
    args = parser.parse_args()
    cands, items, matrix, ax, ay = load_bank(args.bank)
    n_items = len(items)
    coverage = (~np.isnan(matrix)).sum(axis=1)
    ranked = coverage / n_items >= MIN_COVERAGE
    riner = cands.index("riner")
    gl, lp = cands.index("glucksmann"), cands.index("lepen")

    rng = np.random.default_rng(SEED)
    moderate = rng.choice([-0.5, 0.0, 0.5], size=(N_RANDOM, n_items))
    uniform = rng.choice(LEVELS, size=(N_RANDOM, n_items))
    neutral = np.zeros((1, n_items))
    arch = archetypes(ax, ay)

    # Simulated supporters start from the stances of one candidate.
    # Noisy: 30 % of the answers move by one step, in any direction.
    # Hedging: 60 % move one step toward 0, then 15 % become random.
    groups: dict[str, list[np.ndarray]] = {"noisy": [], "hedging": []}
    truth = np.repeat(np.flatnonzero(ranked), 200)
    for k in truth:
        base = np.nan_to_num(matrix[k])
        step = rng.choice([-0.5, 0.5], size=n_items) * (rng.random(n_items) < 0.3)
        groups["noisy"].append(np.clip(base + step, -1, 1))
        softer = np.sign(base) * np.maximum(np.abs(base) - 0.5, 0)
        hedged = np.where(rng.random(n_items) < 0.6, softer, base)
        lost = rng.random(n_items) < 0.15
        groups["hedging"].append(np.where(lost, rng.choice(LEVELS, size=n_items), hedged))

    def found(kernel: np.ndarray, users: np.ndarray) -> str:
        """Share of supporters whose own candidate is first. A tie counts as 1 / size."""
        s = score(kernel, users, matrix)
        s[:, ~ranked] = -1
        first = s >= s.max(axis=1, keepdims=True) - 1e-9
        own = first[np.arange(len(truth)), truth] / first.sum(axis=1)
        return f"{own.mean() * 100:.1f}%"

    print(f"Bank: {args.bank} ({n_items} items), {len(cands)} candidates, seed {SEED}\n")
    counts = (f"{c} {n}/{n_items}" for c, n in zip(cands, coverage, strict=True))
    print("Coverage: " + ", ".join(counts) + "\n")

    rows = []
    for name, kernel in KERNELS.items():
        s_neu, s_mod, s_uni = (score(kernel, u, matrix) for u in (neutral, moderate, uniform))
        mod_ranked = s_mod[:, ranked]
        ties = (mod_ranked >= mod_ranked.max(axis=1, keepdims=True) - 1e-9).sum(axis=1) > 1
        # The part of the spread that comes from the answers, not from a fixed head start.
        net = mod_ranked - mod_ranked.mean(axis=0)
        rand_mean = s_uni.mean(axis=0)[ranked]
        rows.append(
            [
                name,
                f"{s_neu[0, ranked].min():.0f}-{s_neu[0, ranked].max():.0f}",
                f"{mod_ranked.min(axis=1).mean():.1f} / {mod_ranked.max(axis=1).mean():.1f}",
                f"{(mod_ranked.max(axis=1) - mod_ranked.min(axis=1)).mean():.1f}",
                f"{(net.max(axis=1) - net.min(axis=1)).mean():.1f}",
                f"{rand_mean.min():.1f}-{rand_mean.max():.1f}",
                f"{np.abs(s_mod[:, gl] - s_mod[:, lp]).mean():.1f}",
                f"{(np.minimum(s_mod[:, gl], s_mod[:, lp]) >= 55).mean() * 100:.0f}%",
                found(kernel, np.array(groups["noisy"])),
                found(kernel, np.array(groups["hedging"])),
                f"{ties.mean() * 100:.1f}%",
            ]
        )
    print("### Kernel comparison (ranked candidates only)\n")
    print(
        md(
            [
                "Kernel",
                "Neutral respondent, min-max",
                "Moderate: mean lowest / highest",
                "Moderate: spread",
                "Moderate: spread without head start",
                "Uniform: candidate means, min-max",
                "Moderate: mean gap Glucksmann / Le Pen",
                "Moderate: both >= 55 %",
                "Noisy supporter finds own candidate",
                "Hedging supporter finds own candidate",
                "Moderate: tie for first",
            ],
            rows,
        )
    )

    old, new = KERNELS["L1 (v0.2)"], KERNELS["Directional 1/.75/.25/0"]
    print("\n### Per candidate, before and after\n")
    cols = []
    for kernel in (old, new):
        s_mod, s_uni = score(kernel, moderate, matrix), score(kernel, uniform, matrix)
        if kernel is new:
            # Candidates without a rank do not take a place from the others.
            s_mod[:, ~ranked] = s_uni[:, ~ranked] = -1
        cols.append((score(kernel, neutral, matrix)[0], mean_ranks(s_mod), mean_ranks(s_uni)))
    print(
        md(
            [
                "Candidate",
                "Coded",
                "Mean abs stance",
                "Neutral % old",
                "Neutral % new",
                "Mean rank, moderate old",
                "Mean rank, moderate new",
                "Mean rank, uniform old",
                "Mean rank, uniform new",
            ],
            [
                [
                    c,
                    f"{coverage[k]}/{n_items}",
                    f"{np.nanmean(np.abs(matrix[k])):.2f}",
                    f"{cols[0][0][k]:.1f}",
                    f"{cols[1][0][k]:.1f}" + ("" if ranked[k] else " (not ranked)"),
                    f"{cols[0][1][k]:.1f}",
                    f"{cols[1][1][k]:.1f}" if ranked[k] else "none",
                    f"{cols[0][2][k]:.1f}",
                    f"{cols[1][2][k]:.1f}" if ranked[k] else "none",
                ]
                for k, c in enumerate(cands)
            ],
        )
    )

    print("\n### Archetypes: top three, Glucksmann, Le Pen\n")
    rows = []
    if args.bank == "core":
        # Soft voters: the side of one candidate on each item, always with intensity 0.5.
        for voter in ("melenchon", "glucksmann", "philippe", "retailleau", "lepen"):
            stances = np.nan_to_num(matrix[cands.index(voter)])
            arch[f"Soft {voter} voter"] = 0.5 * np.sign(stances)
        arch |= {name: np.array(v, dtype=float) for name, v in TESTER_FITS.items()}
    for name, answers in arch.items():
        row = [name]
        for kernel in (old, new):
            s = score(kernel, answers[None, :], matrix)[0]
            pool = np.arange(len(cands)) if kernel is old else np.flatnonzero(ranked)
            best = sorted(pool, key=lambda k: -s[k])[:3]
            row += [
                ", ".join(f"{cands[k]} {s[k]:.0f}" for k in best),
                f"{s[gl]:.0f} / {s[lp]:.0f}",
                f"{s[pool].max() - s[pool].min():.0f}",
            ]
        rows.append(row)
    print(
        md(
            [
                "Respondent",
                "Old top 3",
                "Old Gl. / Le P.",
                "Old spread",
                "New top 3",
                "New Gl. / Le P.",
                "New spread",
            ],
            rows,
        )
    )

    print("\n### Riner is first (no coverage rule)\n")
    rows = []
    for name, kernel in KERNELS.items():
        shares = []
        for users in (moderate, uniform):
            s = score(kernel, users, matrix)
            shares.append(f"{(s.argmax(axis=1) == riner).mean() * 100:.1f}%")
        rows.append([name, *shares])
    print(md(["Kernel", "Moderate respondents", "Uniform respondents"], rows))


if __name__ == "__main__":
    main()
