"""Masked claim rewriting and meaning checks for Batch 004 (protocol section 11.1).

Each model step writes candidate-free folders and checks the answer lines. Scripts check
locks, mask extracts, detect identity leaks, and lock sorted JSON lines outputs.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final

from french_elections.blinding import find_identity_leaks
from french_elections.claims_v1 import propcheck
from french_elections.retrieval import batch, core, mask
from french_elections.schemas import ClaimType

REWRITE_BATCH_SIZE: Final[int] = 25
MEANING_BATCH_SIZE: Final[int] = 25
ALLOWED_CLAIM_TYPES: Final[tuple[str, ...]] = tuple(
    ct.value for ct in ClaimType if ct != ClaimType.NORMATIVE_VALUE
)
SAME_MEANING_VALUES: Final[tuple[str, ...]] = ("yes", "no")

REWRITE_INSTRUCTION: Final[str] = (
    """\
# Task: rewrite masked extracts as neutral testable propositions

Use only the files in this folder. Do not use the web, other files, or other agents.

## Input
The file `tasks.jsonl` holds one JSON object on each line with `claim_key`, `domain`,
and `extract_masked`. Candidate names, parties, offices, and links are masked.

## Rules
1. Write a neutral, testable proposition in French (`proposition_fr`) and in English
   (`proposition_en`). Both languages must state the exact same claim.
2. Keep the exact truth-conditional claim, polarity, numbers, units, dates, and scope.
   Do not invert, weaken, or hedge the claim.
3. Write a faithful English translation of `extract_masked` in `quote_en`.
4. Set `claim_type` to one of: `empirical_fact`, `causal_policy`, or
   `fiscal_legal_feasibility`. Never write `normative_value` or `normative`.
5. Write no candidate name, no politician name, no party name or acronym, no office,
   no city, no book title, and no campaign slogan.
6. Remove mask placeholders such as `[CANDIDAT]` or `[PARTI]` from `proposition_fr` and
   `proposition_en` by phrasing the claim impersonally. Remove loaded adjectives and
   partisan framing.

## Output format
Write one JSON object on each line inside one fenced `jsonl` code block:

```jsonl
"""
    '{"claim_key": "c-...", "proposition_fr": "...", "proposition_en": "...", '
    '"quote_en": "...", "claim_type": "empirical_fact"}\n'
    "```\n"
)

MEANING_INSTRUCTION: Final[str] = (
    """\
# Task: check that each rewritten proposition preserves exact meaning

Use only the files in this folder. Do not use the web, other files, or other agents.

## Input
The file `tasks.jsonl` holds one JSON object on each line with `claim_key`, `domain`,
`extract_masked`, `proposition_fr`, and `proposition_en`.

## Rules
1. Compare `proposition_fr` and `proposition_en` against `extract_masked`.
2. Check that the propositions keep the exact meaning, polarity, numbers, units, dates,
   and scope without distortion, omission, or added bias.
3. Check that `proposition_fr` and `proposition_en` match each other.
4. Set `same_meaning` to `"yes"` if both propositions preserve the exact meaning and stay
   neutral without identity words. Otherwise set `same_meaning` to `"no"`.
5. When `same_meaning` is `"yes"`, repeat `proposition_fr` and `proposition_en`.
6. When `same_meaning` is `"no"`, write corrected neutral `proposition_fr` and
   `proposition_en` that match `extract_masked` exactly.
7. Write no candidate name, no politician name, no party name or acronym, no office,
   no city, no book title, no campaign slogan, and no loaded words.
8. Give a short factual explanation in `reason`.

## Output format
Write one JSON object on each line inside one fenced `jsonl` code block:

```jsonl
"""
    '{"claim_key": "c-...", "same_meaning": "yes", "proposition_fr": "...", '
    '"proposition_en": "...", "reason": "..."}\n'
    "```\n"
)


def _chunks(rows: Sequence[Any], size: int) -> list[Sequence[Any]]:
    return [rows[i : i + size] for i in range(0, len(rows), size)]


def _load_identity(identity: mask.Identity | None, identity_path: Path) -> mask.Identity:
    if identity is not None:
        return identity
    return core.load_json(identity_path)  # type: ignore[no-any-return]


def _mask_extract(text: str, candidate_id: str, identity: mask.Identity) -> str:
    """Mask an extract and verify zero identity leaks."""
    masked = mask.mask_text(text, candidate_id, identity)
    leaks = mask.masked_leaks(masked, identity)
    extra = find_identity_leaks(masked, extra_tokens=[candidate_id])
    if leaks or extra:
        found = sorted(set(leaks + extra))
        raise ValueError(f"Identity leak in masked extract for {candidate_id}: {found}")
    return masked


def _assert_clean_folder(
    out_dir: Path,
    identity: mask.Identity,
    candidate_ids: Iterable[str],
) -> None:
    """Raise an error if any generated file holds an identity word or a link."""
    extra = tuple(sorted(set(candidate_ids)))
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        leaks = mask.masked_leaks(text, identity, table_only=True)
        extra_leaks = find_identity_leaks(text, extra_tokens=extra)
        if leaks or extra_leaks or "http://" in text or "https://" in text or "www." in text:
            combined = sorted(set(leaks + extra_leaks))
            raise ValueError(f"{path} holds an identity word or a link: {combined}")


def _write_batch_folder(folder: Path, instruction: str, rows: Sequence[Mapping[str, Any]]) -> None:
    """Write ``INSTRUCTION.md`` and ``tasks.jsonl`` into one agent folder."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "INSTRUCTION.md").write_text(instruction, encoding="utf-8")
    core.write_jsonl(folder / "tasks.jsonl", rows)


def _read_answer_lines(answers_path: Path) -> list[dict[str, Any]]:
    """Read succeeded answer lines from ``answers_path`` in ``custom_id`` order."""
    answers = sorted(core.read_jsonl(answers_path), key=lambda row: str(row.get("custom_id", "")))
    return [
        line
        for answer in answers
        if answer.get("type") == "succeeded"
        for line in batch.answer_lines(answer)
    ]


def _check_proposition_leaks(
    prop_fr: str,
    prop_en: str,
    candidate_id: str,
    extra_identity_tokens: Iterable[str],
) -> list[str]:
    """Return sorted identity leaks found in French or English proposition text."""
    tokens = (candidate_id, *extra_identity_tokens)
    fr_leaks = find_identity_leaks(prop_fr, tokens)
    en_leaks = find_identity_leaks(prop_en, tokens)
    return sorted(set(fr_leaks + en_leaks))


def build_rewrite_batches(
    run_dir: Path,
    out_dir: Path,
    identity: mask.Identity | None = None,
    *,
    identity_path: Path = mask.IDENTITY_PATH,
    batch_size: int = REWRITE_BATCH_SIZE,
) -> list[dict[str, Any]]:
    """Write candidate-blind Q1 rewrite folders from locked ``claims_pool.jsonl``.

    Masks each pool extract, verifies zero identity leaks, orders claims by ``seed``,
    and splits them into deterministic batch folders under ``out_dir``.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    core.check_lock(run_dir, "run.json")
    core.check_lock(run_dir, "claims_pool.jsonl")
    seed = str(core.load_json(run_dir / "run.json")["seed"])
    loaded_identity = _load_identity(identity, identity_path)
    pool = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "claims_pool.jsonl")}

    tasks = []
    candidate_ids: set[str] = set()
    for claim_key in core.seeded_order(seed, pool):
        row = pool[claim_key]
        candidate_ids.add(str(row["candidate_id"]))
        masked = _mask_extract(row["extract"], row["candidate_id"], loaded_identity)
        tasks.append(
            {
                "claim_key": claim_key,
                "domain": row["domain"],
                "extract_masked": masked,
            }
        )

    manifest: list[dict[str, Any]] = []
    for number, chunk in enumerate(_chunks(tasks, batch_size), start=1):
        name = f"rewrite-{number:03d}"
        _write_batch_folder(out_dir / name, REWRITE_INSTRUCTION, chunk)
        manifest.append({"batch": name, "claims": len(chunk)})

    _assert_clean_folder(out_dir, loaded_identity, candidate_ids)
    return manifest


def check_rewrite(
    run_dir: Path,
    answers_path: Path,
    *,
    extra_identity_tokens: Iterable[str] = (),
) -> dict[str, Any]:
    """Validate Q1 rewrite answers, write and lock ``rewrites.jsonl``, and log rejects.

    Rejects unknown keys, duplicates, empty fields, ``normative_value`` or invalid
    ``claim_type``, normative wording in a testable claim (P1-2, the should/ought gate,
    reason ``"normative wording"``), and identity leaks in ``proposition_fr`` or
    ``proposition_en``.
    """
    core.check_lock(run_dir, "claims_pool.jsonl")
    pool = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "claims_pool.jsonl")}
    required = ("claim_key", "proposition_fr", "proposition_en", "quote_en", "claim_type")

    kept: dict[str, dict[str, Any]] = {}
    seen_keys: set[str] = set()
    rejects: list[dict[str, Any]] = []

    for line in _read_answer_lines(answers_path):
        if not isinstance(line, dict) or not all(
            isinstance(line.get(field), str) for field in required
        ):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        claim_key = line["claim_key"]
        if claim_key not in pool:
            rejects.append({"reason": "unknown_claim_key", "line": line})
            continue
        if claim_key in seen_keys:
            rejects.append({"reason": "duplicate", "line": line})
            continue
        seen_keys.add(claim_key)

        prop_fr = line["proposition_fr"].strip()
        prop_en = line["proposition_en"].strip()
        quote_en = line["quote_en"].strip()
        claim_type_raw = line["claim_type"].strip()

        if not prop_fr or not prop_en or not quote_en:
            rejects.append({"reason": "empty_field", "line": line})
            continue
        if claim_type_raw in (ClaimType.NORMATIVE_VALUE.value, "normative"):
            rejects.append({"reason": "normative_forbidden", "line": line})
            continue
        try:
            claim_type = ClaimType(claim_type_raw)
        except ValueError:
            rejects.append({"reason": "bad_claim_type", "line": line})
            continue
        # P1-2 (the should/ought gate): a testable claim must not say what should happen.
        hits = propcheck.normative_hits(prop_fr, prop_en)
        if claim_type.value in propcheck.TESTABLE_TYPES and hits:
            rejects.append({"reason": propcheck.NORMATIVE_REASON, "hits": hits, "line": line})
            continue

        leaks = _check_proposition_leaks(
            prop_fr,
            prop_en,
            str(pool[claim_key]["candidate_id"]),
            extra_identity_tokens,
        )
        if leaks:
            rejects.append({"reason": "identity_leak", "leaks": leaks, "line": line})
            continue

        kept[claim_key] = {
            "claim_key": claim_key,
            "proposition_fr": prop_fr,
            "proposition_en": prop_en,
            "quote_en": quote_en,
            "claim_type": claim_type.value,
        }

    for missing_key in sorted(pool.keys() - seen_keys):
        rejects.append({"reason": "missing", "line": {"claim_key": missing_key}})

    rows = [kept[k] for k in sorted(kept)]
    core.write_jsonl(run_dir / "rewrites.jsonl", rows)
    digest = core.lock(run_dir, "rewrites.jsonl")
    core.write_jsonl(run_dir / "rewrites.rejected.jsonl", rejects)
    return {"kept": len(rows), "rejected": len(rejects), "lock": digest}


def build_meaning_batches(
    run_dir: Path,
    out_dir: Path,
    identity: mask.Identity | None = None,
    *,
    identity_path: Path = mask.IDENTITY_PATH,
    batch_size: int = MEANING_BATCH_SIZE,
) -> list[dict[str, Any]]:
    """Write candidate-blind Q2 meaning-check folders from locked rewrites.

    Reads locked ``run.json``, ``claims_pool.jsonl``, and ``rewrites.jsonl``. Writes
    masked extracts with proposed bilingual propositions in seeded order.
    """
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    core.check_lock(run_dir, "run.json")
    core.check_lock(run_dir, "claims_pool.jsonl")
    core.check_lock(run_dir, "rewrites.jsonl")
    seed = str(core.load_json(run_dir / "run.json")["seed"])
    loaded_identity = _load_identity(identity, identity_path)
    pool = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "claims_pool.jsonl")}
    rewrites = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "rewrites.jsonl")}

    tasks = []
    candidate_ids: set[str] = set()
    for claim_key in core.seeded_order(seed, rewrites):
        if claim_key not in pool:
            raise ValueError(f"Rewrite claim_key not in claims_pool.jsonl: {claim_key}")
        row = pool[claim_key]
        rw = rewrites[claim_key]
        candidate_ids.add(str(row["candidate_id"]))
        masked = _mask_extract(row["extract"], row["candidate_id"], loaded_identity)
        leaks = _check_proposition_leaks(
            rw["proposition_fr"],
            rw["proposition_en"],
            str(row["candidate_id"]),
            (),
        )
        if leaks:
            raise ValueError(f"Identity leak in rewrite for {claim_key}: {leaks}")
        tasks.append(
            {
                "claim_key": claim_key,
                "domain": row["domain"],
                "extract_masked": masked,
                "proposition_fr": rw["proposition_fr"],
                "proposition_en": rw["proposition_en"],
            }
        )

    manifest: list[dict[str, Any]] = []
    for number, chunk in enumerate(_chunks(tasks, batch_size), start=1):
        name = f"meaning-{number:03d}"
        _write_batch_folder(out_dir / name, MEANING_INSTRUCTION, chunk)
        manifest.append({"batch": name, "claims": len(chunk)})

    _assert_clean_folder(out_dir, loaded_identity, candidate_ids)
    return manifest


def check_meaning(
    run_dir: Path,
    answers_path: Path,
    *,
    extra_identity_tokens: Iterable[str] = (),
) -> dict[str, Any]:
    """Validate Q2 meaning-check answers, write and lock ``propositions.jsonl``.

    Keeps the rewrite proposition when ``same_meaning`` is ``"yes"`` and applies the
    corrected proposition when ``same_meaning`` is ``"no"``. Rejects identity leaks and
    normative wording in a testable claim (P1-2, the should/ought gate).
    """
    core.check_lock(run_dir, "claims_pool.jsonl")
    core.check_lock(run_dir, "rewrites.jsonl")
    pool = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "claims_pool.jsonl")}
    rewrites = {row["claim_key"]: row for row in core.read_jsonl(run_dir / "rewrites.jsonl")}

    kept: dict[str, dict[str, Any]] = {}
    seen_keys: set[str] = set()
    rejects: list[dict[str, Any]] = []

    for line in _read_answer_lines(answers_path):
        if not isinstance(line, dict) or not all(
            isinstance(line.get(field), str) for field in ("claim_key", "same_meaning", "reason")
        ):
            rejects.append({"reason": "bad_line", "line": line})
            continue
        claim_key = line["claim_key"]
        if claim_key not in rewrites or claim_key not in pool:
            rejects.append({"reason": "unknown_claim_key", "line": line})
            continue
        if claim_key in seen_keys:
            rejects.append({"reason": "duplicate", "line": line})
            continue
        seen_keys.add(claim_key)

        same_meaning = line["same_meaning"].strip()
        reason = line["reason"].strip()
        if same_meaning not in SAME_MEANING_VALUES:
            rejects.append({"reason": "bad_same_meaning", "line": line})
            continue
        if not reason:
            rejects.append({"reason": "empty_reason", "line": line})
            continue

        rw = rewrites[claim_key]
        if same_meaning == "yes":
            prop_fr_raw = line.get("proposition_fr")
            prop_en_raw = line.get("proposition_en")
            if (prop_fr_raw is not None and not isinstance(prop_fr_raw, str)) or (
                prop_en_raw is not None and not isinstance(prop_en_raw, str)
            ):
                rejects.append({"reason": "bad_line", "line": line})
                continue
            final_fr = str(rw["proposition_fr"]).strip()
            final_en = str(rw["proposition_en"]).strip()
        else:
            prop_fr_raw = line.get("proposition_fr")
            prop_en_raw = line.get("proposition_en")
            if not isinstance(prop_fr_raw, str) or not isinstance(prop_en_raw, str):
                rejects.append({"reason": "bad_line", "line": line})
                continue
            final_fr = prop_fr_raw.strip()
            final_en = prop_en_raw.strip()

        if not final_fr or not final_en:
            rejects.append({"reason": "empty_proposition", "line": line})
            continue
        # P1-2 (the should/ought gate): a corrected proposition gets the same check.
        hits = propcheck.normative_hits(final_fr, final_en)
        if str(rw["claim_type"]) in propcheck.TESTABLE_TYPES and hits:
            rejects.append({"reason": propcheck.NORMATIVE_REASON, "hits": hits, "line": line})
            continue

        leaks = _check_proposition_leaks(
            final_fr,
            final_en,
            str(pool[claim_key]["candidate_id"]),
            extra_identity_tokens,
        )
        if leaks:
            rejects.append({"reason": "identity_leak", "leaks": leaks, "line": line})
            continue

        kept[claim_key] = {
            "claim_key": claim_key,
            "proposition_fr": final_fr,
            "proposition_en": final_en,
            "quote_en": rw["quote_en"],
            "claim_type": rw["claim_type"],
            "same_meaning": same_meaning,
            "reason": reason,
        }

    for missing_key in sorted(rewrites.keys() - seen_keys):
        rejects.append({"reason": "missing", "line": {"claim_key": missing_key}})

    rows = [kept[k] for k in sorted(kept)]
    core.write_jsonl(run_dir / "propositions.jsonl", rows)
    digest = core.lock(run_dir, "propositions.jsonl")
    core.write_jsonl(run_dir / "propositions.rejected.jsonl", rejects)
    return {"kept": len(rows), "rejected": len(rejects), "lock": digest}
