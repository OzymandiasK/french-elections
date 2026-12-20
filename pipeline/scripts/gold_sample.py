#!/usr/bin/env python3
"""Draw a seeded, stratified sample of scored claims for the human gold standard.

Standard library only. Same inputs give the same output bytes.

Outputs (in --out-dir):
  sample_blind.json  what the experts may see (no candidate, no score)
  sample_key.json    opaque id -> claim id, candidate, model score, consensus
                     (the owner keeps this file; never give it to experts)
  manifest.json      SHA-256 of both files

Sampling rules (see docs/gold-standard-protocol.md):
  * Eligible: evaluation present, empirical_support_score not null,
    claim_type not "normative_value".
  * Strata: domain x claim_type. Proportional allocation (largest remainder),
    at least 1 claim for each domain.
  * Candidate balance: no candidate gets more than ceil(n/12)+1 claims.
"""

import argparse
import hashlib
import json
import math
import random
import sys
from collections import defaultdict

DEFAULT_SEED = 20261220
DEFAULT_N = 40
N_CANDIDATES = 12


def opaque_id(seed, claim_id):
    return hashlib.sha256(f"{seed}{claim_id}".encode()).hexdigest()[:12]


def load_eligible(path):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    records = data["records"] if isinstance(data, dict) else data
    out = []
    for rec in records:
        ev = rec.get("evaluation")
        if not ev or ev.get("empirical_support_score") is None:
            continue
        if rec.get("claim_type") == "normative_value":
            continue
        out.append(rec)
    out.sort(key=lambda r: r["id"])
    return out


def allocate(strata, n):
    """Quota for each stratum. strata: {key: size}. Returns {key: quota}."""
    total = sum(strata.values())
    keys = sorted(strata)
    n = min(n, total)
    raw = {k: n * strata[k] / total for k in keys}
    quota = {k: min(int(math.floor(raw[k])), strata[k]) for k in keys}
    # largest remainder (ties: key order)
    order = sorted(keys, key=lambda k: (-(raw[k] - math.floor(raw[k])), k))
    while sum(quota.values()) < n:
        progressed = False
        for k in order:
            if sum(quota.values()) >= n:
                break
            if quota[k] < strata[k]:
                quota[k] += 1
                progressed = True
        if not progressed:
            break
    # at least 1 per domain
    domains = sorted({k[0] for k in keys})
    for dom in domains:
        dkeys = [k for k in keys if k[0] == dom]
        if sum(quota[k] for k in dkeys) >= 1:
            continue
        target = max(dkeys, key=lambda k: (strata[k], k))
        quota[target] = 1
        # take one back from the biggest stratum in a domain that keeps >= 1
        donors = [
            k for k in keys if quota[k] > 0 and (sum(quota[j] for j in keys if j[0] == k[0]) > 1)
        ]
        if donors:
            d = max(donors, key=lambda k: (quota[k], k))
            quota[d] -= 1
    return quota


def draw(eligible, n, seed):
    n = min(n, len(eligible))
    cap = math.ceil(n / N_CANDIDATES) + 1
    strata = defaultdict(list)
    for rec in eligible:
        strata[(rec["domain"], rec["claim_type"])].append(rec)
    quota = allocate({k: len(v) for k, v in strata.items()}, n)

    counts = defaultdict(int)
    chosen = []
    chosen_ids = set()

    def pick(pool, rng_pool):
        """Pick the item of the least used candidate that is under the cap."""
        best = None
        for idx, rec in enumerate(rng_pool):
            if rec["id"] in chosen_ids:
                continue
            c = counts[rec["candidate_id"]]
            if c >= cap:
                continue
            if best is None or c < best[0]:
                best = (c, idx, rec)
        return best[2] if best else None

    shuffled = {}
    for key in sorted(strata):
        rng = random.Random(f"{seed}|{key[0]}|{key[1]}")
        items = list(strata[key])
        rng.shuffle(items)
        shuffled[key] = items

    # Pass 1: fill strata quotas, domain minimum strata first.
    for key in sorted(strata):
        for _ in range(quota[key]):
            rec = pick(strata[key], shuffled[key])
            if rec is None:
                break
            chosen.append(rec)
            chosen_ids.add(rec["id"])
            counts[rec["candidate_id"]] += 1

    # Pass 2: fill any shortfall (cap blocked a stratum), keep the cap.
    if len(chosen) < n:
        rest = [r for key in sorted(strata) for r in shuffled[key]]
        rng = random.Random(f"{seed}|fill")
        rng.shuffle(rest)
        while len(chosen) < n:
            rec = pick(None, rest)
            if rec is None:
                break
            chosen.append(rec)
            chosen_ids.add(rec["id"])
            counts[rec["candidate_id"]] += 1

    # Pass 3: last resort, relax the cap (reported on stderr).
    if len(chosen) < n:
        print("warning: candidate cap relaxed to reach n", file=sys.stderr)
        for rec in eligible:
            if len(chosen) >= n:
                break
            if rec["id"] not in chosen_ids:
                chosen.append(rec)
                chosen_ids.add(rec["id"])
    return chosen


def build_outputs(chosen, seed):
    blind, key = [], {}
    for rec in chosen:
        oid = opaque_id(seed, rec["id"])
        blind.append(
            {
                "id": oid,
                "domain": rec["domain"],
                "claim_type": rec["claim_type"],
                "neutral_proposition": {
                    "fr": rec["neutral_proposition"]["fr"],
                    "en": rec["neutral_proposition"]["en"],
                },
                "citations": [
                    {"title": c.get("title"), "url": c.get("url")}
                    for c in rec.get("citations") or []
                ],
            }
        )
        ev = rec["evaluation"]
        key[oid] = {
            "claim_id": rec["id"],
            "candidate_id": rec["candidate_id"],
            "model_score": ev["empirical_support_score"],
            "consensus": ev.get("consensus_strength"),
        }
    blind.sort(key=lambda b: b["id"])
    return blind, dict(sorted(key.items()))


def dumps(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def run(claims_path, n, seed, out_dir):
    import os

    eligible = load_eligible(claims_path)
    chosen = draw(eligible, n, seed)
    blind, key = build_outputs(chosen, seed)
    blind_bytes = dumps({"seed": seed, "n": len(blind), "items": blind}).encode("utf-8")
    key_bytes = dumps({"seed": seed, "n": len(key), "key": key}).encode("utf-8")
    manifest = {
        "files": {
            "sample_blind.json": sha256_hex(blind_bytes),
            "sample_key.json": sha256_hex(key_bytes),
        },
        "algorithm": "sha256",
    }
    os.makedirs(out_dir, exist_ok=True)
    for name, data in (
        ("sample_blind.json", blind_bytes),
        ("sample_key.json", key_bytes),
        ("manifest.json", dumps(manifest).encode("utf-8")),
    ):
        with open(os.path.join(out_dir, name), "wb") as fh:
            fh.write(data)
    return blind_bytes, key_bytes, manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--claims", required=True)
    ap.add_argument("--n", type=int, default=DEFAULT_N)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args(argv)
    _, _, manifest = run(a.claims, a.n, a.seed, a.out_dir)
    for name, digest in manifest["files"].items():
        print(f"{digest}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
