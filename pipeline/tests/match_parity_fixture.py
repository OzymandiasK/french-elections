"""Write the shared Python / TypeScript parity fixture for the quiz match score.

Both test suites read `pipeline/tests/fixtures/match_parity.json` and demand exact equality.
Run this module only after an intentional change of the formula or of the stance data.

Usage (from `pipeline/`): uv run python -m tests.match_parity_fixture
"""

from __future__ import annotations

import json
import random
from pathlib import Path

from french_elections.compass_math import compute_item_agreement, rank_candidate_matches
from french_elections.config import DATA_DIR, VALID_LIKERT_VALUES
from french_elections.schemas import CandidateStance, QuizItem, QuizTier

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "match_parity.json"
SEED = 20261217
CASES = 120


def load_hydrated_bank() -> tuple[list[str], list[QuizItem]]:
    """Return the active candidate ids and the 40 items with their coded stances."""
    stances = json.loads((DATA_DIR / "seeds" / "candidate_stances_seed.json").read_text("utf-8"))
    raw = json.loads((DATA_DIR / "seeds" / "quiz_items_seed.json").read_text("utf-8"))
    items = []
    for entry in raw["quiz_items"]:
        payload = {k: v for k, v in entry.items() if k in QuizItem.model_fields}
        item = QuizItem.model_validate(payload)
        positions = [
            CandidateStance.model_validate(pos)
            for pos in stances["stances_by_quiz_item"].get(item.id, [])
        ]
        items.append(item.model_copy(update={"candidate_positions": positions}))
    return stances["metadata"]["active_candidate_ids"], items


def summarize(
    responses: dict[str, float], priorities: dict[str, int], ids: list[str], items: list[QuizItem]
) -> list[list[object]]:
    """Return one compact row per candidate, in ranking order."""
    return [
        [
            row["candidate_id"],
            row["rank"],
            row["match_pct"],
            row["weighted_points"],
            row["weighted_l1_distance"],
            row["compared_item_count"],
            row["answered_item_count"],
            row["identical_count"],
            row["agree_count"],
            row["partial_count"],
            row["disagree_count"],
        ]
        for row in rank_candidate_matches(responses, ids, items, priorities)
    ]


def build() -> dict[str, object]:
    ids, items = load_hydrated_bank()
    rng = random.Random(SEED)
    cases = []
    for n in range(CASES):
        pool = [i.id for i in items if n % 2 == 0 or i.tier is QuizTier.CORE_15]
        skip = rng.choice([0.0, 0.1, 0.5, 0.9])
        levels = rng.choice([VALID_LIKERT_VALUES, (-0.5, 0.0, 0.5), (-1.0, 1.0), (0.0,)])
        responses = {qid: rng.choice(levels) for qid in pool if rng.random() >= skip}
        priorities = {qid: 2 for qid in responses if rng.random() < 0.2}
        cases.append(
            {
                "responses": responses,
                "priorities": priorities,
                "expected": summarize(responses, priorities, ids, items),
            }
        )
    return {
        "candidate_ids": ids,
        "points": [
            [u, c, compute_item_agreement(u, c)]
            for u in VALID_LIKERT_VALUES
            for c in VALID_LIKERT_VALUES
        ],
        "cases": cases,
    }


if __name__ == "__main__":
    FIXTURE.parent.mkdir(parents=True, exist_ok=True)
    FIXTURE.write_text(json.dumps(build(), separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"Wrote {FIXTURE}")
