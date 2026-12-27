"""Check the stored display text of the claims against its own rules."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_claim_display.py"
_spec = importlib.util.spec_from_file_location("build_claim_display", SCRIPT)
assert _spec is not None
assert _spec.loader is not None
display = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(display)

STORED = json.loads(display.OUT.read_text(encoding="utf-8"))
CLAIMS = {c["id"]: c for c in json.loads(display.CLAIMS.read_bytes())["records"]}


def test_the_file_belongs_to_the_current_claims() -> None:
    digest = hashlib.sha256(display.CLAIMS.read_bytes()).hexdigest()
    assert STORED["claims_sha256"] == digest
    assert {row["id"] for row in STORED["records"]} == set(CLAIMS)


def test_each_record_obeys_the_rules() -> None:
    seed = json.loads(display.SEED.read_text(encoding="utf-8"))["candidates"]
    banned = display.names(seed)
    found = {r["id"]: display.problems(CLAIMS[r["id"]], r, banned) for r in STORED["records"]}
    assert {i: p for i, p in found.items() if p} == {}


def test_written_campaign_text_is_never_a_direct_quote() -> None:
    claim = CLAIMS["clm-2026-lisnard-b2-02"]
    row = next(r for r in STORED["records"] if r["id"] == claim["id"])
    assert row["quote_kind"] == "programme"
    wrong = display.problems(claim, {**row, "quote_kind": "direct"}, [])
    assert "written campaign text cannot be `direct`" in wrong


def test_each_exception_is_necessary() -> None:
    for claim_id in display.SPOKEN_OR_SIGNED:
        assert display.needs_proof_of_speech(CLAIMS[claim_id]), claim_id
