"""Apply the v0.3.3 data changes of the veracity review to claims.json.

Each step reads a claims file, writes a new claims file, and adds a section to the
change record ``data/processed/claims_changes_v0.3.3.json``. The record keeps every
removed claim and every removed evaluation, so each change can be undone.

Steps (run in this order):
- ``dedup-claims``: P1-1 (remove duplicate claims). Keep the older record.
- ``normative``: P1-2 (normative "should" claims get no score). Set the type to
  ``normative_value`` and move the evaluation into the change record.
- ``backfill-pairs``: P1-6 (keep null pairs). Put back the cross-model pair of the
  claims that lost it, from ``cross_model_backfill_v0.3.3.json``.
- ``corrections``: P1-3 (factual and citation errors). Apply a reviewed patch file.
- ``dedup-citations``: P2-11 (one citation for one source in a claim).
- ``cap``: after the re-tier, lower a consensus level that the evidence tiers no longer
  permit (high needs a Tier 1-2 citation; moderate needs a Tier 1-3 citation).

Use: python pipeline/scripts/veracity_v033_apply.py STEP IN OUT [EXTRA]
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from french_elections.citations import normalize_doi
from french_elections.claims_v1.release import format_french_fields
from french_elections.retrieval import gates
from french_elections.schemas import Claim

CHANGES = Path(__file__).resolve().parents[2] / "data" / "processed" / "claims_changes_v0.3.3.json"
REVISED_AT = "2026-12-20T18:00:00Z"
DISAGREEMENT = 15.0

# P1-1: (removed record, kept record, reason). The review confirmed both pairs.
DUPLICATES = [
    (
        "batch_004b-c-3d7455cde7ae",
        "clm-2026-zemmour-b2-05",
        "Same proposition (100,000 prison places in 24 months); both S 3.5, high.",
    ),
    (
        "batch_004b-c-7ee77f351cfd",
        "clm-2026-attal-b2-03",
        "Same proposition (fossil share 60 % to 30 % by 2035); S 62.0 and 63.5.",
    ),
    (
        "batch_004b-c-c63324714fac",
        "clm-2026-lepen-b2-02",
        "Same promise (no sentence adjustment above six months for offences against "
        "persons); found by the meaning check of package D; S 35.0 and 15.5.",
    ),
]

# P1-2: the 13 propositions with "should" wording (checked one by one on 2026-12-20).
NORMATIVE = [
    "batch_004b-c-2acb15e4acf5",
    "batch_004b-c-257bd59c6caf",
    "batch_004b-c-c5202f4ada58",
    "batch_004a-c-df9371c36874",
    "batch_004b-c-2a255663470c",
    "batch_004b-c-6b7fb524777b",
    "batch_004b-c-2580f46d90f8",
    "batch_004b-c-3796e45db8f6",
    "batch_004a-c-1beac1bbaee0",
    "batch_004b-c-035e81a8b9bc",
    "batch_004b-c-6607d78512d9",
    "batch_004a-c-646ec34af1c8",
    "batch_004b-c-6259742fb9ff",
]

ORDER = ["insufficient_data", "contested", "moderate", "high"]


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: dict[str, Any]) -> None:
    payload["record_count"] = len(payload["records"])
    for record in payload["records"]:
        Claim.model_validate(record)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _record_change(step: str, section: Any) -> None:
    changes = _load(CHANGES) if CHANGES.exists() else {"version": "0.3.3", "steps": {}}
    changes["steps"][step] = section
    CHANGES.write_text(
        json.dumps(changes, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _revision(
    rid: str,
    reason_fr: str,
    reason_en: str,
    evaluation: dict[str, Any] | None,
    new_score: float | None,
    new_consensus: str | None,
) -> dict[str, Any]:
    return format_french_fields(
        {
            "revision_id": rid,
            "revised_at": REVISED_AT,
            "reason": {"fr": reason_fr, "en": reason_en},
            "previous_score": (evaluation or {}).get("empirical_support_score"),
            "new_score": new_score,
            "previous_consensus": (evaluation or {}).get("consensus_strength"),
            "new_consensus": new_consensus,
            "source_url": None,
            "archive_url": None,
        }
    )


def dedup_claims(data: dict[str, Any]) -> dict[str, Any]:
    by_id = {r["id"]: r for r in data["records"]}
    removed = []
    for drop, keep, reason in DUPLICATES:
        assert drop in by_id and keep in by_id, (drop, keep)
        removed.append({"removed": drop, "kept": keep, "reason": reason, "record": by_id[drop]})
    drop_ids = {d for d, _, _ in DUPLICATES}
    data["records"] = [r for r in data["records"] if r["id"] not in drop_ids]
    _record_change("dedup_claims", removed)
    return data


def normative(data: dict[str, Any]) -> dict[str, Any]:
    moved = []
    for record in data["records"]:
        if record["id"] not in NORMATIVE:
            continue
        evaluation = record["evaluation"]
        moved.append(
            {
                "claim_id": record["id"],
                "previous_claim_type": record["claim_type"],
                "evaluation": evaluation,
            }
        )
        record["revisions"] = [
            *record.get("revisions", []),
            _revision(
                "v0.3.3-normative",
                "Proposition normative (« devrait ») : elle n'a pas de score de véracité "
                "(revue scientifique du 20 décembre 2026, P1-2).",
                'Normative proposition ("should"): it gets no veracity score '
                "(scientific review of 20 December 2026, P1-2).",
                evaluation,
                None,
                None,
            ),
        ]
        record["claim_type"] = "normative_value"
        record["evaluation"] = None
    assert len(moved) == len(NORMATIVE), len(moved)
    _record_change("normative", moved)
    return data


def backfill_pairs(data: dict[str, Any], backfill: Path) -> dict[str, Any]:
    pairs = {p["claim_id"]: p for p in _load(backfill)["pairs"]}
    applied, skipped = [], []
    for record in data["records"]:
        pair = pairs.get(record["id"])
        evaluation = record.get("evaluation")
        if pair is None or evaluation is None:
            if pair is not None:
                skipped.append({"claim_id": record["id"], "reason": "no evaluation (normative)"})
            continue
        g, c = pair["gemini_score"], pair["claude_score"]
        one_null = (g is None) != (c is None)
        delta = None if g is None or c is None else round(abs(g - c), 4)
        triggered = (
            one_null
            or (delta is not None and delta > DISAGREEMENT)
            or pair["gemini_consensus"] != pair["claude_consensus"]
        )
        evaluation["cross_model_scores"] = {
            "gemini_score": g,
            "claude_score": c,
            "gemini_consensus": pair["gemini_consensus"],
            "claude_consensus": pair["claude_consensus"],
            "score_delta": delta,
            "reconciliation_triggered": triggered,
            "reconciliation_notes": None,
            "gemini_model_id": pair["gemini_model_id"],
            "claude_model_id": pair["claude_model_id"],
        }
        applied.append(
            {
                "claim_id": record["id"],
                "gemini_score": g,
                "claude_score": c,
                "reconciliation_triggered": triggered,
            }
        )
    _record_change("backfill_pairs", {"applied": applied, "skipped": skipped})
    return data


def _set_path(obj: Any, path: list[str], value: Any) -> Any:
    *head, last = path
    for key in head:
        obj = obj[int(key)] if isinstance(obj, list) else obj[key]
    if isinstance(obj, list):
        old = obj[int(last)]
        obj[int(last)] = value
    else:
        old = obj.get(last)
        obj[last] = value
    return old


def corrections(data: dict[str, Any], patch: Path) -> dict[str, Any]:
    """Apply a reviewed patch: a list of {claim_id, path, old, new, reason, source_url}.

    A path is a list of keys from the claim, with a citation addressed by its id:
    ["citations", "<citation id>", "year"]. ``old`` must equal the current value.
    """
    by_id = {r["id"]: r for r in data["records"]}
    done = []
    for item in _load(patch)["patches"]:
        record = by_id[item["claim_id"]]
        path = list(item["path"])
        if path[0] == "citations":
            index = next(i for i, c in enumerate(record["citations"]) if c["id"] == path[1])
            path[1] = str(index)
        target = record
        *head, last = path
        for key in head:
            target = target[int(key)] if isinstance(target, list) else target[key]
        current = target[int(last)] if isinstance(target, list) else target.get(last)
        if current != item["old"]:
            raise SystemExit(f"{item['claim_id']} {item['path']}: old value does not match")
        new = item["new"]
        if isinstance(new, str) and (path[-1] == "fr" or path[-1].endswith("_fr")):
            new = gates.public_text(new)  # French typography of a bare text value
        _set_path(record, path, format_french_fields(new))
        done.append(
            {k: item[k] for k in ("claim_id", "path", "old", "new", "reason", "source_url")}
        )
    _record_change("corrections", done)
    return data


def _url_key(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    return urlunsplit(("", host, path, parts.query, ""))


def _work_key(cit: dict[str, Any]) -> str:
    title = re.sub(r"\W+", " ", (cit.get("title") or "").lower()).strip()
    first = (cit.get("authors") or [""])[0].lower()
    return f"{title}|{cit.get('year')}|{first}"


def dedup_citations(data: dict[str, Any]) -> dict[str, Any]:
    """Merge citations of one claim that point to the same source (URL, DOI or work)."""
    merged = []
    kept_apart: list[dict[str, Any]] = []
    for record in data["records"]:
        keep: list[dict[str, Any]] = []
        seen: dict[str, dict[str, Any]] = {}
        remap: dict[str, str] = {}
        for cit in record["citations"]:
            keys = [
                k
                for k in (
                    f"doi:{normalize_doi(cit.get('doi'))}" if cit.get("doi") else None,
                    f"url:{_url_key(cit.get('url'))}",
                    f"work:{_work_key(cit)}" if cit.get("title") and cit.get("year") else None,
                )
                if k
            ]
            first = next((seen[k] for k in keys if k in seen), None)
            if first is not None and first.get("stance") != cit.get("stance"):
                # Two passages of one work with different stances: merging would hide
                # one of them (final review of v0.3.3), so both stay.
                kept_apart.append(
                    {
                        "claim_id": record["id"],
                        "citations": [first["id"], cit["id"]],
                        "stances": [first.get("stance"), cit.get("stance")],
                        "keys": keys,
                    }
                )
                keep.append(cit)
                continue
            if first is None:
                keep.append(cit)
                for k in keys:
                    seen[k] = cit
                continue
            remap[cit["id"]] = first["id"]
            if not first.get("excerpt") and cit.get("excerpt"):
                first["excerpt"] = cit["excerpt"]
            merged.append(
                {
                    "claim_id": record["id"],
                    "kept": first["id"],
                    "removed": cit["id"],
                    "keys": keys,
                    "stance_kept": first.get("stance"),
                    "stance_removed": cit.get("stance"),
                    "record": cit,
                }
            )
            for k in keys:
                seen.setdefault(k, first)
        record["citations"] = keep
        evaluation = record.get("evaluation") or {}
        for school in evaluation.get("schools_of_thought") or []:
            ids = [remap.get(i, i) for i in school["citation_ids"]]
            school["citation_ids"] = list(dict.fromkeys(ids))
    _record_change("dedup_citations", merged)
    _record_change("dedup_citations_kept_apart", kept_apart)
    return data


def cap(data: dict[str, Any]) -> dict[str, Any]:
    """Lower a consensus level that the evidence tiers no longer permit (after re-tier)."""
    changed = []
    for record in data["records"]:
        evaluation = record.get("evaluation")
        if not evaluation:
            continue
        best = min((c["tier"] for c in record["citations"]), default=4)
        level = evaluation["consensus_strength"]
        new = level
        if level == "high" and best > 2:
            new = "moderate" if best <= 3 else "insufficient_data"
        elif level == "moderate" and best > 3:
            new = "insufficient_data"
        if new == level:
            continue
        before = copy.deepcopy(evaluation)
        evaluation["consensus_strength"] = new
        if new == "insufficient_data":
            evaluation["empirical_support_score"] = None
            evaluation["support_tier"] = None
        record["revisions"] = [
            *record.get("revisions", []),
            _revision(
                "v0.3.3-consensus-cap",
                f"Niveau de consensus abaissé de « {level} » à « {new} » : après la "
                "révision des paliers de preuve, les sources ne permettent plus ce "
                "niveau (règle de la méthodologie sur la force du consensus).",
                f'Consensus level lowered from "{level}" to "{new}": after the evidence '
                "tier revision, the sources no longer permit this level "
                "(methodology rule on consensus strength).",
                before,
                evaluation.get("empirical_support_score"),
                new,
            ),
        ]
        changed.append(
            {
                "claim_id": record["id"],
                "from": level,
                "to": new,
                "best_tier": best,
                "previous_score": before.get("empirical_support_score"),
            }
        )
    _record_change("cap", changed)
    return data


def main() -> None:
    step, src, dst, *extra = sys.argv[1:]
    data = _load(Path(src))
    if step == "dedup-claims":
        data = dedup_claims(data)
    elif step == "normative":
        data = normative(data)
    elif step == "backfill-pairs":
        data = backfill_pairs(data, Path(extra[0]))
    elif step == "corrections":
        data = corrections(data, Path(extra[0]))
    elif step == "dedup-citations":
        data = dedup_citations(data)
    elif step == "cap":
        data = cap(data)
    else:
        raise SystemExit(f"unknown step {step}")
    _write(Path(dst), data)
    print(f"{step}: {len(data['records'])} records -> {dst}")


if __name__ == "__main__":
    main()
