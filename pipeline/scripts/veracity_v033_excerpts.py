"""Fill the empty and title-only citation excerpts of v0.3.3 (P2-11) with exact source text.

Two steps, so a reader chooses and the code checks:

1. ``candidates``: for each citation whose ``excerpt`` is empty or equal to its title, read the
   cached page text (``fe-pipeline archive run``) and write the 5 passages that share the most
   words with the claim (neutral proposition, quote) and the citation title.
2. ``apply``: read the reader's choices (a passage number or null for each citation). Write the
   chosen passage to ``excerpt`` and ``verbatim_quote`` only if it occurs word for word in the
   page text. A citation without page text or without a chosen passage keeps its value.

The passages are exact page text, so they are also valid verbatim quotes (P1-7).

Usage:
    python veracity_v033_excerpts.py candidates CLAIMS LEDGER TEXT_DIR OUT.json
    python veracity_v033_excerpts.py apply CLAIMS CHOICES.json LEDGER TEXT_DIR OUT_CLAIMS
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from french_elections import citation_archive as ca
from french_elections.schemas import Claim

CHANGES = Path(__file__).resolve().parents[2] / "data" / "processed" / "claims_changes_v0.3.3.json"
MAX_PASSAGE_CHARS = 420
MIN_PASSAGE_CHARS = 60
TOP_K = 5
STOP = frozenset(
    [
        "the",
        "of",
        "and",
        "to",
        "in",
        "a",
        "is",
        "for",
        "that",
        "on",
        "with",
        "as",
        "by",
        "are",
        "be",
        "or",
        "it",
        "this",
        "from",
        "at",
        "an",
        "was",
        "which",
        "le",
        "la",
        "les",
        "de",
        "des",
        "du",
        "et",
        "en",
        "un",
        "une",
        "est",
        "pour",
        "que",
        "qui",
        "dans",
        "sur",
        "par",
        "au",
        "aux",
        "ce",
        "cette",
        "il",
        "elle",
        "se",
        "sa",
        "son",
        "ses",
        "ne",
        "pas",
        "plus",
        "ou",
        "a",
    ]
)
SENTENCE_END = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÀ-ÖØ-Þ0-9«\"(])")


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _words(text: str) -> set[str]:
    return {t for t in ca.tokenise(text)[0] if len(t) > 2 and t not in STOP}


def _needs_fill(citation: dict[str, Any]) -> bool:
    excerpt = str(citation.get("excerpt") or "").strip()
    if not excerpt:
        return True
    return ca.fold_join(excerpt) == ca.fold_join(str(citation.get("title") or ""))


def _passages(text: str) -> list[str]:
    """Return windows of 1 to 3 sentences, each at most MAX_PASSAGE_CHARS long."""
    sentences = [_norm(s) for s in SENTENCE_END.split(text) if _norm(s)]
    out: list[str] = []
    for i in range(len(sentences)):
        window = ""
        for j in range(i, min(i + 3, len(sentences))):
            window = f"{window} {sentences[j]}".strip()
            if len(window) > MAX_PASSAGE_CHARS:
                break
            if len(window) >= MIN_PASSAGE_CHARS:
                out.append(window)
    return out


def _best(text: str, target: set[str]) -> list[str]:
    scored: list[tuple[float, str]] = []
    for passage in _passages(text):
        words = _words(passage)
        if not words:
            continue
        shared = len(words & target)
        if shared >= 2:
            scored.append((shared / (len(words) ** 0.5), passage))
    scored.sort(key=lambda item: -item[0])
    chosen: list[str] = []
    for _, passage in scored:
        if any(passage in other or other in passage for other in chosen):
            continue
        chosen.append(passage)
        if len(chosen) == TOP_K:
            break
    return chosen


def candidates(claims: Path, ledger: Path, text_dir: Path, out: Path) -> None:
    rows = ca.read_ledger(ledger)
    items: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for record in _load(claims)["records"]:
        proposition = record["neutral_proposition"]
        for citation in record["citations"]:
            if not _needs_fill(citation):
                continue
            url = ca.normalise_url(str(citation.get("url") or ""))
            text = ca._page_text(rows.get(url), text_dir, url)  # noqa: SLF001
            item: dict[str, Any] = {
                "claim_id": record["id"],
                "citation_id": citation["id"],
                "url": url,
                "title": citation.get("title"),
                "proposition_fr": proposition["fr"],
                "proposition_en": proposition["en"],
            }
            if not text:
                item["passages"] = []
                item["status"] = "no_text"
            else:
                target = (
                    _words(proposition["fr"])
                    | _words(proposition["en"])
                    | _words(str(citation.get("title") or ""))
                )
                item["passages"] = _best(text, target)
                item["status"] = "ok" if item["passages"] else "no_passage"
            counts[item["status"]] += 1
            items.append(item)
    out.write_text(
        json.dumps({"counts": dict(counts), "items": items}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(dict(counts), sort_keys=True))


def apply(claims: Path, choices: Path, ledger: Path, text_dir: Path, out: Path) -> None:
    payload = _load(claims)
    by_key = {(r["id"], c["id"]): c for r in payload["records"] for c in r["citations"]}
    rows = ca.read_ledger(ledger)
    done: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    for choice in _load(choices)["choices"]:
        key = (choice["claim_id"], choice["citation_id"])
        citation = by_key.get(key)
        passage = choice.get("passage")
        if citation is None or not passage or not _needs_fill(citation):
            counts["skipped"] += 1
            continue
        url = ca.normalise_url(str(citation.get("url") or ""))
        text = ca._page_text(rows.get(url), text_dir, url)  # noqa: SLF001
        if not text or _norm(passage) not in _norm(text):
            counts["not_in_page"] += 1
            continue
        old = citation.get("excerpt")
        citation["excerpt"] = _norm(passage)
        if not citation.get("verbatim_quote"):
            citation["verbatim_quote"] = _norm(passage)
        counts["filled"] += 1
        done.append({"claim_id": key[0], "citation_id": key[1], "old": old, "new": _norm(passage)})
    for record in payload["records"]:
        Claim.model_validate(record)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    changes = _load(CHANGES) if CHANGES.exists() else {"version": "0.3.3", "steps": {}}
    changes["steps"]["excerpts"] = {"counts": dict(counts), "filled": done}
    CHANGES.write_text(
        json.dumps(changes, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(dict(counts), sort_keys=True))


def main() -> None:
    command, *args = sys.argv[1:]
    if command == "candidates":
        candidates(*(Path(a) for a in args))
    elif command == "apply":
        apply(*(Path(a) for a in args))
    else:
        raise SystemExit(f"unknown command {command}")


if __name__ == "__main__":
    main()
