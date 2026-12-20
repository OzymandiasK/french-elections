"""Tests for scripts/gold_sample.py (synthetic data, no real claims needed)."""

import importlib.util
import json
import math
import pathlib
from collections import Counter

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "gold_sample.py"
spec = importlib.util.spec_from_file_location("gold_sample", SCRIPT)
gs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gs)

DOMAINS = ["economy", "health", "energy", "security", "education", "housing"]
TYPES = ["empirical_fact", "causal_policy", "fiscal_legal_feasibility"]
CANDS = [f"cand{i:02d}" for i in range(12)]


def make_claims(path, total=240):
    recs = []
    for i in range(total):
        # skew: domain "housing" is small
        dom = "housing" if i % 40 == 0 else DOMAINS[i % 5]
        recs.append(
            {
                "id": f"clm-{i:04d}",
                "candidate_id": CANDS[(i * 7) % 12 if i % 3 else 0],
                "domain": dom,
                "claim_type": TYPES[(i // 5) % 3],
                "neutral_proposition": {"fr": f"fr {i}", "en": f"en {i}"},
                "evaluation": {
                    "empirical_support_score": float(i % 100),
                    "consensus_strength": "high",
                    "support_tier": "x",
                },
                "citations": [{"title": f"t{i}", "url": f"https://e.org/{i}", "tier": 2}],
            }
        )
    # ineligible records
    recs.append({**recs[0], "id": "norm", "claim_type": "normative_value"})
    recs.append({**recs[1], "id": "noeval", "evaluation": None})
    recs.append({**recs[2], "id": "nullscore", "evaluation": {"empirical_support_score": None}})
    path.write_text(json.dumps({"records": recs}), encoding="utf-8")
    return recs


def test_deterministic(tmp_path):
    claims = tmp_path / "c.json"
    make_claims(claims)
    a, b = tmp_path / "a", tmp_path / "b"
    gs.run(str(claims), 40, 20261220, str(a))
    gs.run(str(claims), 40, 20261220, str(b))
    for name in ("sample_blind.json", "sample_key.json", "manifest.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    gs.run(str(claims), 40, 1, str(tmp_path / "c"))
    assert (tmp_path / "c" / "sample_key.json").read_bytes() != (a / "sample_key.json").read_bytes()


def test_blind_file_has_no_identity(tmp_path):
    claims = tmp_path / "c.json"
    make_claims(claims)
    gs.run(str(claims), 40, 20261220, str(tmp_path / "o"))
    text = (tmp_path / "o" / "sample_blind.json").read_text(encoding="utf-8")
    for bad in ("candidate", "cand0", "cand1", "score", "consensus", "clm-"):
        assert bad not in text
    items = json.loads(text)["items"]
    for it in items:
        assert set(it) == {"id", "domain", "claim_type", "neutral_proposition", "citations"}
        assert len(it["id"]) == 12


def test_key_and_manifest(tmp_path):
    claims = tmp_path / "c.json"
    make_claims(claims)
    out = tmp_path / "o"
    gs.run(str(claims), 40, 20261220, str(out))
    key = json.loads((out / "sample_key.json").read_text())["key"]
    blind = json.loads((out / "sample_blind.json").read_text())["items"]
    assert {b["id"] for b in blind} == set(key)
    cid, entry = next(iter(key.items()))
    assert cid == gs.opaque_id(20261220, entry["claim_id"])
    assert set(entry) == {"claim_id", "candidate_id", "model_score", "consensus"}
    man = json.loads((out / "manifest.json").read_text())["files"]
    for name, digest in man.items():
        assert gs.sha256_hex((out / name).read_bytes()) == digest


def test_strata_rules(tmp_path):
    claims = tmp_path / "c.json"
    recs = make_claims(claims)
    out = tmp_path / "o"
    gs.run(str(claims), 40, 20261220, str(out))
    key = json.loads((out / "sample_key.json").read_text())["key"]
    by_id = {r["id"]: r for r in recs}
    chosen = [by_id[v["claim_id"]] for v in key.values()]
    assert all(r["claim_type"] != "normative_value" for r in chosen)
    assert all(
        r["evaluation"] and r["evaluation"]["empirical_support_score"] is not None for r in chosen
    )
    assert {r["domain"] for r in chosen} == set(r["domain"] for r in recs)
    cap = math.ceil(40 / 12) + 1
    assert max(Counter(r["candidate_id"] for r in chosen).values()) <= cap


def test_n_respected(tmp_path):
    claims = tmp_path / "c.json"
    make_claims(claims)
    for n in (12, 30, 40, 50):
        out = tmp_path / f"o{n}"
        gs.run(str(claims), n, 20261220, str(out))
        key = json.loads((out / "sample_key.json").read_text())["key"]
        assert len(key) == n
    # n larger than the pool: use all eligible claims
    out = tmp_path / "big"
    gs.run(str(claims), 10000, 20261220, str(out))
    assert len(json.loads((out / "sample_key.json").read_text())["key"]) <= 240
