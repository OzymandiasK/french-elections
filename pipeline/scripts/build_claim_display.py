"""Merge and check the display text of the claims, then write ``claim_display.json``.

The display text has three parts for each claim: who speaks in the stored quote, the exact
words that the check tests, and one sentence that says what the evidence shows. The
sentence comes only from the synthesis of the claim. This script changes no claim.

Use::

    uv run python scripts/build_claim_display.py part-0.json part-1.json --write
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

DATA: Final = Path(__file__).resolve().parents[2] / "data"
CLAIMS: Final = DATA / "processed" / "claims.json"
OUT: Final = DATA / "processed" / "claim_display.json"
SEED: Final = DATA / "raw" / "candidates_2027_seed.json"

KINDS: Final = {"direct", "programme", "reported"}
MAX_NOTE: Final = 170
MIN_FOCUS_WORDS: Final = 2
MAX_FOCUS_WORDS: Final = 28
NNBSP: Final = "\u202f"
PARTIES: Final = (
    "RN",
    "LFI",
    "LR",
    "PS",
    "PCF",
    "EELV",
    "Renaissance",
    "Horizons",
    "Reconquête",
    "Rassemblement national",
    "France insoumise",
    "Républicains",
    "Place publique",
    "Nouvelle Énergie",
    "Debout la France",
    "Parti communiste",
    "La France humaniste",
)
METHOD: Final = (
    "Written by Claude Opus 5.5 (medium) from the stored synthesis only. Checked by "
    "build_claim_display.py and by a second reader of another model family."
)


def french_spaces(text: str) -> str:
    """Put the narrow no-break space that French typography asks for."""
    text = re.sub(r"[ \u00a0]*([;!?%»])", rf"{NNBSP}\1", text)
    text = re.sub(r"[ \u00a0]+:", f"{NNBSP}:", text)
    text = re.sub(r"«[ \u00a0]*", f"«{NNBSP}", text)
    text = re.sub(r"(?<=\d)[ \u00a0](?=\d{3}(?!\d))", NNBSP, text)
    return text.replace("'", "’").replace(NNBSP * 2, NNBSP)


def numbers(text: str) -> set[str]:
    """Return the numbers of a text in one form: no thousands space, a point for decimals."""
    joined = re.sub(r"(?<=\d)[ \u00a0\u202f,](?=\d{3}(?!\d))", "", text)
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", joined)}


def names(seed: list[dict[str, Any]]) -> list[str]:
    """Return the last names of the candidates and the names of the parties."""
    last = [re.sub(r"^\S+\s+(?:de |d’)?", "", c["name"]) for c in seed]
    return [*last, *PARTIES]


def problems(claim: dict[str, Any], row: dict[str, Any], banned: list[str]) -> list[str]:
    """Return each rule that one display record breaks."""
    out: list[str] = []
    if row["quote_kind"] not in KINDS:
        out.append("quote_kind")
    for lang in ("fr", "en"):
        focus = row[f"focus_{lang}"]
        if focus is None:
            continue
        if focus not in claim[f"verbatim_quote_{lang}"]:
            out.append(f"focus_{lang} is not an exact part of the quote")
        if not MIN_FOCUS_WORDS <= len(focus.split()) <= MAX_FOCUS_WORDS:
            out.append(f"focus_{lang} has {len(focus.split())} words")
        if "\u2014" in focus:
            out.append(f"focus_{lang} has an em dash")
    evaluation = claim.get("evaluation")
    note = row["note"]
    if (note is None) != (evaluation is None):
        out.append("a note is necessary if, and only if, the claim has an evaluation")
    if note is None or evaluation is None:
        return out
    for lang in ("fr", "en"):
        text = note[lang]
        proposition = claim["neutral_proposition"][lang]
        allowed = numbers(evaluation["synthesis"][lang]) | numbers(proposition)
        if extra := numbers(text) - allowed:
            out.append(f"note_{lang}: numbers not in the synthesis: {sorted(extra)}")
        if len(text) > MAX_NOTE:
            out.append(f"note_{lang} has {len(text)} characters")
        if "\u2014" in text:
            out.append(f"note_{lang} has an em dash")
        if not text.endswith("."):
            out.append(f"note_{lang} does not end with a full stop")
        plain = unicodedata.normalize("NFC", text)
        found = [n for n in banned if re.search(rf"(?<!\w){re.escape(n)}(?!\w)", plain)]
        if found:
            out.append(f"note_{lang} names {found}")
    return out


def main() -> int:
    """Check the parts. With ``--write``, write the output file if no rule is broken."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parts", nargs="+", type=Path)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--partial", action="store_true", help="permit missing claims")
    args = parser.parse_args()

    raw = CLAIMS.read_bytes()
    claims = {c["id"]: c for c in json.loads(raw)["records"]}
    banned = names(json.loads(SEED.read_text(encoding="utf-8"))["candidates"])
    rows: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for part in args.parts:
        for row in json.loads(part.read_text(encoding="utf-8")):
            if row["id"] in rows or row["id"] not in claims:
                errors.append(f"{row['id']}: unknown or double id")
                continue
            if row["note"]:
                row["note"]["fr"] = french_spaces(row["note"]["fr"])
            rows[row["id"]] = row
            errors += [f"{row['id']}: {p}" for p in problems(claims[row["id"]], row, banned)]
    if not args.partial:
        errors += [f"{i}: missing" for i in claims if i not in rows]
    print("\n".join(errors) or f"{len(rows)} records, 0 problems")
    if errors:
        return 1
    if args.write:
        body = {
            "schema_version": "1.0.0",
            "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "claims_sha256": hashlib.sha256(raw).hexdigest(),
            "method": METHOD,
            "records": [
                {k: rows[i][k] for k in ("id", "quote_kind", "focus_fr", "focus_en", "note")}
                for i in claims
            ],
        }
        OUT.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
