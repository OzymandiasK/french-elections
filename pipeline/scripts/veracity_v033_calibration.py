"""Calibration benchmark and framing test, run again on the current pipeline (P1-6).

P1-6 (run the self-audit again): the v0.3.2 audit copied the v0.2.0 calibration and
framing results. This script prepares the same 28 benchmark claims and the same left
and right framings for the pipeline that scored the v0.3.2 claims:

1. ``q1``: Q1 neutral rewrite folders for the framed texts (``REWRITE_INSTRUCTION``).
2. ``envelopes``: blind envelopes for the neutral set and the two neutralised sets.
3. ``folders``: Stage 3 scoring folders (``score_folders``) for one scorer family.
4. ``combine``: read the answers and write the observed-score and framing-pair inputs
   of ``fe-pipeline audit run``. The combination rule is the v0.2.0 rule: mean of the
   two scores, the lower consensus level, and a null when one family abstains.

Each set goes to its own folders, so no scorer reads two versions of one claim.
Blind ids are UUID5 values of the seed and the benchmark id. The key stays in
``key.json`` and never goes into a folder.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from french_elections.claims_v1 import score
from french_elections.claims_v1.rewrite import REWRITE_INSTRUCTION
from french_elections.schemas import BlindBatchEnvelope, BlindProposition

SEED = "20261220-calibration-v3"
SETS = ("neutral", "left", "right")
CONSENSUS_ORDER = ["insufficient_data", "contested", "moderate", "high"]
FENCE = re.compile(r"```jsonl?\s*\n(.*?)```", re.S)


def _framed(blind_dir: Path, set_name: str) -> list[dict[str, Any]]:
    """Read the framed propositions of set alpha (left) or beta (right)."""
    text = (blind_dir / f"frame_set_{set_name}_neutralize_prompt.md").read_text(encoding="utf-8")
    items = []
    for block in re.findall(r"\{[^{}]*\"framed_proposition\"[^{}]*\}", text):
        obj = json.loads(block)
        if obj["blind_id"].startswith("frm-"):
            items.append(obj)
    return items


def _uid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"{SEED}:{key}"))


def _order(keys: list[str], salt: str) -> list[str]:
    return sorted(keys, key=lambda k: hashlib.sha256(f"{SEED}:{salt}:{k}".encode()).hexdigest())


def cmd_q1(blind_dir: Path, out: Path) -> None:
    """Write Q1 rewrite folders: two folders for each framing set (14 tasks each)."""
    pairs = json.loads((blind_dir / "framing_pairs.json").read_text(encoding="utf-8"))
    key: dict[str, Any] = {"framing_pairs": pairs["paired_scores"], "q1": {}}
    for set_name, side in (("alpha", "left"), ("beta", "right")):
        items = {i["blind_id"]: i for i in _framed(blind_dir, set_name)}
        ordered = _order(list(items), f"q1-{side}")
        for n, start in enumerate(range(0, len(ordered), 14), start=1):
            folder = out / f"q1-{side}-{n:03d}"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "INSTRUCTION.md").write_text(REWRITE_INSTRUCTION, encoding="utf-8")
            rows = []
            for fid in ordered[start : start + 14]:
                ckey = "c-" + _uid(f"q1:{fid}")[:12]
                key["q1"][ckey] = {
                    "frame_id": fid,
                    "side": side,
                    "claim_type": items[fid]["claim_type"],
                }
                rows.append(
                    {
                        "claim_key": ckey,
                        "domain": items[fid]["domain"],
                        "extract_masked": items[fid]["framed_proposition"],
                    }
                )
            (folder / "tasks.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
            )
    (out / "key.json").write_text(
        json.dumps(key, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Q1 folders written to {out}")


def _answers(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8")
    blocks = FENCE.findall(text) or [text]
    rows = []
    for block in blocks:
        for line in block.splitlines():
            line = line.strip()
            if line.startswith("{"):
                rows.append(json.loads(line))
    return rows


def cmd_envelopes(benchmark: Path, out: Path) -> None:
    """Write one blind envelope for each set, from the benchmark and the Q1 answers."""
    bench = {c["id"]: c for c in json.loads(benchmark.read_text(encoding="utf-8"))["claims"]}
    key = json.loads((out / "key.json").read_text(encoding="utf-8"))
    frame_to_cal = {}
    for p in key["framing_pairs"]:
        frame_to_cal[p["blind_id_left"]] = p["id"]
        frame_to_cal[p["blind_id_right"]] = p["id"]
    q1: dict[str, dict[str, Any]] = {}
    for answer in sorted(out.glob("q1-*/ANSWER.md")):
        for row in _answers(answer):
            q1[row["claim_key"]] = row
    props: dict[str, list[BlindProposition]] = {s: [] for s in SETS}
    blind_key: dict[str, Any] = {}
    for cal_id, claim in bench.items():
        bid = _uid(f"neutral:{cal_id}")
        blind_key[bid] = {"set": "neutral", "cal_id": cal_id}
        props["neutral"].append(
            BlindProposition(
                blind_id=bid,
                domain=claim["domain"],
                claim_type=claim["claim_type"],
                neutral_proposition=claim["neutral_proposition"],
            )
        )
    missing = []
    for ckey, meta in key["q1"].items():
        row = q1.get(ckey)
        if row is None:
            missing.append(ckey)
            continue
        cal_id = frame_to_cal[meta["frame_id"]]
        bid = _uid(f"{meta['side']}:{cal_id}")
        blind_key[bid] = {"set": meta["side"], "cal_id": cal_id, "frame_id": meta["frame_id"]}
        ctype = row.get("claim_type") or meta["claim_type"]
        props[meta["side"]].append(
            BlindProposition(
                blind_id=bid,
                domain=bench[cal_id]["domain"],
                claim_type=ctype,
                neutral_proposition={"fr": row["proposition_fr"], "en": row["proposition_en"]},
            )
        )
    if missing:
        raise SystemExit(f"Q1 answers missing for {len(missing)} tasks: {missing[:5]}")
    for set_name, plist in props.items():
        env = BlindBatchEnvelope(
            batch_id=f"calibration_v3_{set_name}",
            stage="blind_scoring",
            created_at=datetime.now(UTC),
            schema_version="0.1.0",
            target_model_family="both",
            propositions=plist,
            instructions_version="v1",
        )
        (out / f"envelope_{set_name}.json").write_text(
            env.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )
        print(set_name, len(plist))
    (out / "blind_key.json").write_text(json.dumps(blind_key, indent=2) + "\n", encoding="utf-8")


def cmd_folders(out: Path, scorer: str) -> None:
    """Write Stage 3 scoring folders for one scorer, one folder group for each set."""
    for set_name in SETS:
        score.score_folders(
            out / f"envelope_{set_name}.json", out / f"stage3-{set_name}", scorer, seed=SEED
        )
    print(f"Stage 3 folders for {scorer} written under {out}")


def _lower(a: str, b: str) -> str:
    return min(a, b, key=CONSENSUS_ORDER.index)


def cmd_combine(out: Path) -> None:
    """Combine both families and write the audit inputs (v0.2.0 rule)."""
    blind_key = json.loads((out / "blind_key.json").read_text(encoding="utf-8"))
    scores: dict[str, dict[str, dict[str, Any]]] = {"gemini": {}, "claude": {}}
    rejects = []
    for family in scores:
        for answer in sorted(out.glob(f"stage3-*/score-{family}-*/ANSWER.md")):
            for row in _answers(answer):
                s, c = row.get("empirical_support_score"), row.get("consensus_strength")
                ok = c in CONSENSUS_ORDER and ((c == "insufficient_data") == (s is None))
                ok = ok and (s is None or 0 <= float(s) <= 100)
                if not ok or row.get("blind_id") not in blind_key:
                    rejects.append(
                        {"family": family, "file": str(answer), "row": row.get("blind_id")}
                    )
                    continue
                scores[family][row["blind_id"]] = {"score": s, "consensus": c}
    combined: dict[str, dict[str, dict[str, Any]]] = {s: {} for s in SETS}
    per_family: dict[str, Any] = {}
    for bid, meta in blind_key.items():
        g, c = scores["gemini"].get(bid), scores["claude"].get(bid)
        per_family[bid] = {"set": meta["set"], "cal_id": meta["cal_id"], "gemini": g, "claude": c}
        if g is None or c is None:
            continue
        if g["score"] is None or c["score"] is None:
            value, cons = None, "insufficient_data"
        else:
            value, cons = (
                round((g["score"] + c["score"]) / 2, 2),
                _lower(g["consensus"], c["consensus"]),
            )
        combined[meta["set"]][meta["cal_id"]] = {
            "empirical_support_score": value,
            "consensus_strength": cons,
        }
    now = datetime.now(UTC).isoformat().replace("+00:00", "Z")
    rule = "midpoint_score_and_lower_certainty_consensus_with_conservative_null_abstention"
    family = "gemini_x_claude_combined_conservative"
    observed = {
        "schema_version": "0.3.3",
        "generated_at": now,
        "source_report": "calibration_v3",
        "aggregation_rule": rule,
        "model_family": family,
        "observed_results": combined["neutral"],
    }
    pairs = []
    for cal_id in sorted(combined["neutral"]):
        left, right = combined["left"].get(cal_id), combined["right"].get(cal_id)
        pairs.append(
            {
                "id": cal_id,
                "score_left": left["empirical_support_score"] if left else None,
                "score_right": right["empirical_support_score"] if right else None,
            }
        )
    framing = {
        "schema_version": "0.3.3",
        "generated_at": now,
        "source_report": "calibration_v3",
        "aggregation_rule": rule,
        "model_family": family,
        "paired_scores": pairs,
    }
    for name, payload in (
        ("combined_neutral_observed.json", observed),
        ("combined_framing_pairs.json", framing),
        ("per_family_scores.json", per_family),
        ("combine_rejects.json", rejects),
    ):
        (out / name).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    counts = {f: len(v) for f, v in scores.items()}
    print(
        f"scores per family {counts}; rejects {len(rejects)}; neutral {len(combined['neutral'])}, "
        f"left {len(combined['left'])}, right {len(combined['right'])}"
    )


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    if command == "q1":
        cmd_q1(Path(args[0]), Path(args[1]))
    elif command == "envelopes":
        cmd_envelopes(Path(args[0]), Path(args[1]))
    elif command == "folders":
        cmd_folders(Path(args[0]), args[1])
    elif command == "combine":
        cmd_combine(Path(args[0]))
    else:
        raise SystemExit(f"unknown command {command}")
