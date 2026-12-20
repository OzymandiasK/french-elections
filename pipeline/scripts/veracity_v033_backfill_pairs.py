"""Extract the per-model scores of the claims that lost their cross-model pair.

P1-6 (keep null pairs in the agreement statistics). The 13 claims below have no
`cross_model_scores` in claims.json v0.3.2, because the old schema refused a null
score. Their per-model scores are in Git-ignored run files. This script reads those
files and writes a small committed extract with the SHA-256 of each source file.

Use: python pipeline/scripts/veracity_v033_backfill_pairs.py BLIND_DIR RUNS_DIR OUT
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

# The pair that entered reconciliation (after the live citation gate), not the raw answers.
SOURCES = {
    "batch_001": ("blind", "batch_001_reconciliation_report.json"),
    "batch_002": ("blind", "batch_002/batch_002_reconciliation_report.json"),
    "batch_004a": ("runs", "reconciled.json"),
    "batch_004b": ("runs", "batch_004b/reconciled.json"),
}
GEMINI_MODEL, CLAUDE_MODEL = "gemini-4-neon-xhigh", "claude-opus-5-5"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pairs_in(obj: object, out: dict[str, dict]) -> None:
    """Collect one (gemini, claude) pair for each blind id in a report."""
    if isinstance(obj, dict):
        bid = obj.get("blind_id")
        if isinstance(bid, str) and "gemini_consensus" in obj:
            out[bid] = {
                "gemini_score": obj.get("gemini_score"),
                "gemini_consensus": obj["gemini_consensus"],
                "claude_score": obj.get("claude_score"),
                "claude_consensus": obj["claude_consensus"],
            }
        elif isinstance(bid, str) and isinstance(obj.get("gemini_result"), dict):
            g, c = obj["gemini_result"], obj["claude_result"]
            out[bid] = {
                "gemini_score": g.get("empirical_support_score"),
                "gemini_consensus": g["consensus_strength"],
                "claude_score": c.get("empirical_support_score"),
                "claude_consensus": c["consensus_strength"],
            }
        elif (
            isinstance(bid, str)
            and "cross_model_scores" in obj
            and obj.get("consensus_strength") == "insufficient_data"
            and obj.get("empirical_support_score") is None
        ):
            # An "agreed" item: both families abstained (null against null).
            out.setdefault(
                bid,
                {
                    "gemini_score": None,
                    "gemini_consensus": "insufficient_data",
                    "claude_score": None,
                    "claude_consensus": "insufficient_data",
                },
            )
        for value in obj.values():
            _pairs_in(value, out)
    elif isinstance(obj, list):
        for value in obj:
            _pairs_in(value, out)


def main(blind_dir: Path, runs_dir: Path, out: Path, claims: Path) -> None:
    records = json.loads(claims.read_text(encoding="utf-8"))["records"]
    missing = [
        r
        for r in records
        if r.get("evaluation") and r["evaluation"].get("cross_model_scores") is None
    ]
    sources, index = {}, {}
    for batch, (where, rel) in SOURCES.items():
        path = (blind_dir if where == "blind" else runs_dir) / rel
        found: dict[str, dict] = {}
        _pairs_in(json.loads(path.read_text(encoding="utf-8")), found)
        sources[batch] = {"path": rel, "sha256": _sha(path)}
        for bid, pair in found.items():
            index[bid] = (batch, pair)
    pairs = []
    for rec in missing:
        bid = str(rec["blind_id"])
        batch, pair = index[bid]
        pairs.append(
            {
                "claim_id": rec["id"],
                "blind_id": bid,
                "source_batch": batch,
                **pair,
                "gemini_model_id": GEMINI_MODEL,
                "claude_model_id": CLAUDE_MODEL,
            }
        )
    payload = {"purpose": "P1-6 backfill of cross-model pairs", "sources": sources, "pairs": pairs}
    out.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"{len(pairs)} pairs written to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
