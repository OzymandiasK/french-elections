"""Blinded scoring folders, score checks, reconciliation, and Stage 4 handoff (Batch 004).

This module implements Package 3 of Part B in the retrieval protocol v1:
- ``score_folders``: write masked scoring folders of at most 12 propositions.
- ``check_scores``: validate model answers and write locked score and citation files.
- ``reconcile``: apply CitationGate audits and cross-model reconciliation rules.
- ``stage4_folders``: write one masked Stage 4 folder for escalated items.
- ``check_stage4``: validate Stage 4 answers and write locked Batch 004 evaluations.
"""

from __future__ import annotations

import functools
import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlparse
from uuid import UUID

from pydantic import ValidationError

from french_elections import blinding, citations
from french_elections.retrieval import batch, core
from french_elections.schemas import (
    BilingualText,
    BlindBatchEnvelope,
    BlindProposition,
    Citation,
    ClaimEvaluation,
    ClaimType,
    ConsensusStrength,
    CrossModelScores,
    EvidenceTier,
    SchoolOfThought,
    support_tier_from_score,
)

VALID_SCORERS: Final[tuple[str, ...]] = ("gemini", "claude")
VALID_STANCES: Final[tuple[str, ...]] = ("supporting", "contradicting", "contextual")
SCORE_BATCH_SIZE: Final[int] = 12
DEFAULT_EVALUATED_AT: Final[str] = "2026-12-18T00:00:00Z"


def _validate_scorer(scorer: str) -> str:
    """Return a valid scorer name or raise ``ValueError``."""
    clean = scorer.strip().lower()
    if clean not in VALID_SCORERS:
        raise ValueError(f"Unsupported scorer {scorer!r}; expected one of {VALID_SCORERS}")
    return clean


def _resolve_seed(seed: str | None, run_dir: Path | None) -> str:
    """Return the seed string from ``seed`` or from locked ``run.json``."""
    if seed is not None:
        if not seed.strip():
            raise ValueError("seed must be non-empty")
        return seed.strip()
    if run_dir is None:
        raise ValueError("Provide either seed or run_dir")
    core.check_lock(run_dir, "run.json")
    run_info = core.load_json(run_dir / "run.json")
    run_seed = str(run_info.get("seed") or "").strip()
    if not run_seed:
        raise ValueError("run.json has no seed")
    return run_seed


def _resolve_evaluated_at(run_dir: Path, evaluated_at: datetime | str | None) -> str:
    """Return a deterministic ISO datetime string from inputs or locked ``run.json``."""
    if evaluated_at is not None:
        if isinstance(evaluated_at, datetime):
            dt = (
                evaluated_at
                if evaluated_at.tzinfo is not None
                else evaluated_at.replace(tzinfo=UTC)
            )
            return dt.isoformat()
        parsed = datetime.fromisoformat(str(evaluated_at).strip().replace("Z", "+00:00"))
        dt = parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
        return dt.isoformat()
    run_path = run_dir / "run.json"
    if run_path.is_file():
        locks_path = run_dir / "locks.json"
        if locks_path.is_file() and "run.json" in core.load_json(locks_path):
            core.check_lock(run_dir, "run.json")
        run_info = core.load_json(run_path)
        for key in ("t0", "lock_time_utc"):
            val = run_info.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return DEFAULT_EVALUATED_AT


def _canonical_uuid(value: Any) -> str | None:
    """Return a canonical lowercase UUID string or ``None`` if invalid."""
    if not isinstance(value, (str, UUID)):
        return None
    try:
        return str(UUID(str(value).strip()))
    except ValueError:
        return None


def _is_http_url(value: Any) -> bool:
    """Return True when ``value`` is an HTTP or HTTPS URL with a host."""
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme.lower() in ("http", "https") and bool(parsed.netloc)


# The leak check strips accents, so the common word "marché" ("market", as in "en marché
# concurrentiel") matches the party name "En Marche". Only the accented word is ignored;
# "En Marche" without an accent is still a leak (deviation 26).
_MARKET_WORD: Final[re.Pattern[str]] = re.compile(r"(?i)marché(s?)(?![a-z0-9])")


@functools.cache
def _identity_tokens() -> tuple[str, ...]:
    """Return the full identity lexicon: the default list and the protocol identity table.

    The table adds every candidate, party, ally, office, city, book and slogan word of
    ``docs/protocol/retrieval-v1-identity.json``, and the full name and surname of each
    candidate of the frame (Q6 review finding 1, deviation 30).
    """
    from french_elections.retrieval import core as retrieval_core
    from french_elections.retrieval import mask as retrieval_mask

    table = retrieval_mask.identity_words(retrieval_mask.load_identity())
    names: list[str] = []
    for candidate in retrieval_core.load_json(retrieval_core.FRAME_PATH)["candidates"]:
        full = str(candidate["name"]).strip()
        names.append(full)
        if " " in full:
            names.append(full.split(" ", 1)[1])  # the surname: the name without the first word
    return tuple(blinding.DEFAULT_IDENTITY_TOKENS) + tuple(table) + tuple(names)


def _find_leaks(text: str) -> list[str]:
    """Return identity tokens in ``text``; the accented word "marché" is ignored."""
    return blinding.find_identity_leaks(
        _MARKET_WORD.sub("marketword", text), base_tokens=_identity_tokens()
    )


def _assert_clean_blind_text(text: str, context: str) -> None:
    """Raise ``IdentityLeakError`` if candidate or party tokens appear in ``text``."""
    leaks = _find_leaks(text)
    if leaks:
        raise blinding.IdentityLeakError({context: leaks})


STAGE4_MASK: Final[str] = "[masqué]"
STAGE4_MASKS: Final[str] = "stage4_masks.json"
_MASK_KEEP_KEYS: Final[frozenset[str]] = frozenset({"blind_id", "id", "citation_ids"})


def _mask_identity_in_text(text: str) -> tuple[str, list[str]]:
    """Replace each identity-token match in ``text`` with ``STAGE4_MASK``.

    The match uses the same lexicon and the same normalization as the leak check.
    Each original character is normalized alone, so a match maps back to the
    original characters. The accented word "marché" is not masked (deviation 26).
    """
    if not text:
        return text, []
    norm_chars: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        for out in blinding._normalize_text(char):
            norm_chars.append(out)
            origin.append(index)
    normalized = "".join(norm_chars)
    keep = {i for m in _MARKET_WORD.finditer(text) for i in range(m.start(), m.end())}
    spans: list[tuple[int, int, str]] = []
    patterns = blinding._compile_token_patterns(_identity_tokens())
    for display, regex in patterns:
        for match in regex.finditer(normalized):
            start, end = origin[match.start()], origin[match.end() - 1] + 1
            if any(i in keep for i in range(start, end)):
                continue
            spans.append((start, end, display))
    if not spans:
        return text, []
    spans.sort()
    merged: list[list[Any]] = []
    for start, end, display in spans:
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
            merged[-1][2].append(display)
        else:
            merged.append([start, end, [display]])
    out, last, hits = [], 0, []
    for start, end, displays in merged:
        out.append(text[last:start])
        out.append(STAGE4_MASK)
        last = end
        hits.extend(displays)
    out.append(text[last:])
    return "".join(out), hits


def mask_identity_tokens(value: Any, hits: list[str] | None = None) -> tuple[Any, list[str]]:
    """Mask identity tokens in every string of ``value`` (dicts, lists, strings).

    Dict keys and the values of ``blind_id``, ``id`` and ``citation_ids`` are not
    changed, so citation ids stay the same as in ``reconciled.json``; an id that holds
    an identity token makes the leak check fail loudly (Q6 finding 5). Returns the
    masked copy and the list of masked tokens, in order of appearance (deviation 29).
    """
    found: list[str] = [] if hits is None else hits
    if isinstance(value, str):
        masked, new = _mask_identity_in_text(value)
        found.extend(new)
        return masked, found
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            if key in _MASK_KEEP_KEYS:
                out[key] = item
            else:
                out[key], _ = mask_identity_tokens(item, found)
        return out, found
    if isinstance(value, list):
        return [mask_identity_tokens(item, found)[0] for item in value], found
    return value, found


def _assert_clean_proposition(prop: BlindProposition, serialized: Mapping[str, Any]) -> None:
    """Verify zero identity leaks and zero forbidden source fields on a proposition."""
    blinding.assert_no_identity_leak(prop)
    dumped = json.dumps(serialized, ensure_ascii=False, sort_keys=True)
    _assert_clean_blind_text(dumped, f"proposition:{prop.blind_id}")


def _build_scoring_instruction(
    batch_id: str, schema_version: str, instructions_version: str
) -> str:
    """Build the Batch 002 style blind scoring instruction from ``blinding.py`` rules."""
    return (
        "# STAGE 3 — INDEPENDENT BLINDED 2D EMPIRICAL SCORING\n"
        f"Batch ID: {batch_id} | Schema: {schema_version} | "
        f"Instructions: {instructions_version}\n\n"
        "## Strict Blind-Protocol & Epistemic Rules\n"
        "1. Candidate identity is strictly redacted. NEVER speculate about the speaker.\n"
        "2. Grounding gate and proposed citations:\n"
        "   - Read `propositions.json` in this folder.\n"
        "   - Propose your own academic and institutional citations in `proposed_citations`\n"
        "     and list all cited ids in `cited_ids`.\n"
        "   - You may also cite ids already present in `grounded_citations`.\n"
        "   - **NEVER invent a source, DOI, study, or URL.**\n"
        "   - Each citation is checked live against Crossref, OpenAlex, and HTTP endpoints.\n"
        "   - Any unresolvable citation is removed before reconciliation.\n"
        "3. Orthogonal 2D Rubric (`docs/methodology.md` §2.2):\n"
        "   - Dimension A — `empirical_support_score` in [0, 100] (or `null` ONLY when\n"
        "     `consensus_strength` is `insufficient_data`):\n"
        "     * 0–19: Contradicted (`contradicted`)\n"
        "     * 20–39: Mostly Contradicted (`mostly_contradicted`)\n"
        "     * 40–59: Mixed / Nuanced (`mixed_nuanced`)\n"
        "     * 60–79: Mostly Supported (`mostly_supported`)\n"
        "     * 80–100: Supported (`supported`)\n"
        "4. Tier 4 think tanks can NEVER alone override Tier 1–2 evidence.\n"
        "   Tier 4 citations MUST include a bilingual `orientation_disclosure` (`fr` and `en`).\n"
        "5. Provide non-empty bilingual `fr` and `en` texts for `synthesis`, `steelman`,\n"
        "   `counter_evidence`, and every entry in `schools_of_thought`.\n\n"
        f"{blinding.CONSENSUS_STRENGTH_DECISION_TREE}\n\n"
        "## Required Output Format (Fenced JSON Lines)\n"
        "Write one JSON object per line inside a fenced ```jsonl block (one line for each\n"
        "`blind_id` in `propositions.json`).\n"
        "When `consensus_strength` is `insufficient_data`, set "
        "`empirical_support_score` to `null`.\n"
        "When `consensus_strength` is `contested`, include at least 2 `schools_of_thought`.\n"
        "Each entry in `schools_of_thought` must include: `label`, `core_assumptions` and\n"
        "`empirical_estimate_summary` (each a bilingual object with `fr` and `en`),\n"
        "`citation_ids` (at least one cited id), and optional numbers `estimate_low` and\n"
        "`estimate_high`. Example: "
        '{"label": {"fr": "...", "en": "..."}, "core_assumptions": {"fr": "...", "en": "..."}, '
        '"empirical_estimate_summary": {"fr": "...", "en": "..."}, "estimate_low": null, '
        '"estimate_high": null, "citation_ids": ["<citation_id>"]}\n'
        "Each entry in `proposed_citations` must include: `id`, `title`, `authors`, `year`,\n"
        "`venue_or_institution`, `tier` (1..4), `doi` or `url`, `excerpt`, and `stance`\n"
        "(`supporting`, `contradicting`, or `contextual`).\n\n"
        "```jsonl\n"
        '{"blind_id": "<uuid>", "empirical_support_score": 0.0, '
        '"consensus_strength": "high|moderate|contested|insufficient_data", '
        '"synthesis": {"fr": "...", "en": "..."}, '
        '"steelman": {"fr": "...", "en": "..."}, '
        '"counter_evidence": {"fr": "...", "en": "..."}, '
        '"schools_of_thought": [], '
        '"cited_ids": ["<citation_id>"], '
        '"proposed_citations": [{"id": "<citation_id>", "title": "...", '
        '"authors": ["..."], "year": 2025, "venue_or_institution": "...", '
        '"tier": 2, "doi": "10.xxxx/...", "url": "https://...", '
        '"excerpt": "...", "stance": "supporting"}]}\n'
        "```\n"
    )


def _build_frozen_scoring_instruction(
    batch_id: str, schema_version: str, instructions_version: str
) -> str:
    """Build the scoring instruction of the frozen-packet round (P2-9, one fixed packet).

    The text is the same for both families. It forbids web search and new sources: the
    scorer cites only ids of the frozen packet.
    """
    base = _build_scoring_instruction(batch_id, schema_version, instructions_version)
    head, _, tail = base.partition("2. Grounding gate and proposed citations:\n")
    rule_3 = tail[tail.index("3. Orthogonal 2D Rubric") :]
    rule_2 = (
        "2. Frozen evidence packet (the same packet for both model families):\n"
        "   - Read `propositions.json` and `packet.json` in this folder.\n"
        "   - Use ONLY the citations of the packet (`grounded_citations`, `packet.json`).\n"
        "   - Do NOT search the web. Do NOT add a source. Do NOT write `proposed_citations`.\n"
        "   - List the packet ids that you use in `cited_ids`. An id that is not in the\n"
        "     packet makes the line invalid.\n"
        "   - When the packet does not let you decide, set `consensus_strength` to\n"
        "     `insufficient_data` and the score to `null`.\n"
    )
    body = head + rule_2 + rule_3
    fmt_start = body.index("Each entry in `proposed_citations` must include")
    fmt_end = body.index("```jsonl\n", fmt_start)
    body = body[:fmt_start] + "\n" + body[fmt_end:]
    return re.sub(r', "proposed_citations": \[.*\]\}\n', "}\n", body)


def score_folders(
    envelope_path: Path,
    out_dir: Path,
    scorer: str,
    *,
    seed: str | None = None,
    run_dir: Path | None = None,
    batch_size: int = SCORE_BATCH_SIZE,
    frozen_packets: bool = False,
) -> list[dict[str, Any]]:
    """Write blind scoring folders of at most 12 propositions for one scorer.

    With ``frozen_packets`` (P2-9, one fixed evidence packet, future batches only), the
    envelope must match the locked ``packets.json`` of ``run_dir``. Each folder then gets
    ``packet.json`` and the frozen-packet instruction (no web search, no new source).
    """
    clean_scorer = _validate_scorer(scorer)
    resolved_seed = _resolve_seed(seed, run_dir)
    if batch_size < 1 or batch_size > SCORE_BATCH_SIZE:
        raise ValueError(f"batch_size must be in 1..{SCORE_BATCH_SIZE}, got {batch_size}")

    envelope = BlindBatchEnvelope.model_validate(core.load_json(envelope_path))
    by_id = {str(prop.blind_id): prop for prop in envelope.propositions}
    ordered_ids = core.seeded_order(f"{resolved_seed}:{clean_scorer}", by_id.keys())

    frozen: dict[str, dict[str, Any]] | None = None
    if frozen_packets:
        from french_elections.claims_v1 import packets as packets_mod

        if run_dir is None:
            raise ValueError("frozen_packets needs run_dir (the folder of packets.json)")
        frozen = packets_mod.load_packets(run_dir)
        packets_mod.check_envelope_matches_packets(envelope, frozen)
        instruction = _build_frozen_scoring_instruction(
            envelope.batch_id, envelope.schema_version, envelope.instructions_version
        )
    else:
        instruction = _build_scoring_instruction(
            envelope.batch_id,
            envelope.schema_version,
            envelope.instructions_version,
        )
    _assert_clean_blind_text(instruction, "instruction")

    manifest: list[dict[str, Any]] = []
    for index, start in enumerate(range(0, len(ordered_ids), batch_size), start=1):
        chunk_ids = ordered_ids[start : start + batch_size]
        payload = []
        for bid in chunk_ids:
            prop = by_id[bid]
            item = blinding._serialize_proposition_for_prompt(prop)
            _assert_clean_proposition(prop, item)
            payload.append(item)

        folder_name = f"score-{clean_scorer}-{index:03d}"
        folder = out_dir / folder_name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "INSTRUCTION.md").write_text(instruction, encoding="utf-8")
        core.write_json(folder / "propositions.json", payload)
        if frozen is not None:
            from french_elections.claims_v1 import packets as packets_mod

            rows = packets_mod.packet_rows(frozen, chunk_ids)
            _assert_clean_blind_text(json.dumps(rows, ensure_ascii=False), folder_name)
            core.write_json(folder / packets_mod.PACKET_FILE, rows)
        manifest.append(
            {
                "batch": folder_name,
                "count": len(chunk_ids),
                "blind_ids": chunk_ids,
                "scorer": clean_scorer,
            }
        )
    return manifest


def _extract_answer_items(answers_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read raw answer items from a batch answers JSONL file via ``answer_lines``."""
    rows = sorted(core.read_jsonl(answers_path), key=lambda r: str(r.get("custom_id", "")))
    items: list[dict[str, Any]] = []
    rejects: list[dict[str, Any]] = []
    for row in rows:
        if row.get("type") != "succeeded":
            rejects.append({"reason": f"answer_type:{row.get('type')}", "line": row})
            continue
        for obj in batch.answer_lines(row):
            if "blind_id" not in obj and isinstance(obj.get("items"), list):
                for sub in obj["items"]:
                    if isinstance(sub, dict):
                        items.append(sub)
                    else:
                        rejects.append({"reason": "bad_line", "line": sub})
            else:
                items.append(obj)
    return items, rejects


def _load_envelope_index(
    envelope_path: Path | None,
) -> tuple[dict[str, dict[str, Any]] | None, dict[str, set[str]]]:
    """Load proposition metadata and grounded citation ids from an envelope JSON."""
    if envelope_path is None:
        return None, {}
    raw = core.load_json(envelope_path)
    props = raw.get("propositions")
    if not isinstance(props, list):
        raise ValueError(f"Envelope {envelope_path} has no 'propositions' list")
    meta: dict[str, dict[str, Any]] = {}
    grounded: dict[str, set[str]] = {}
    for entry in props:
        if not isinstance(entry, Mapping):
            raise ValueError("Envelope proposition must be a JSON object")
        bid = _canonical_uuid(entry.get("blind_id"))
        if bid is None:
            raise ValueError(f"Invalid blind_id in envelope: {entry.get('blind_id')!r}")
        if bid in meta:
            raise ValueError(f"Duplicate blind_id {bid} in envelope")
        meta[bid] = dict(entry)
        raw_cits = entry.get("grounded_citations") or []
        grounded[bid] = {
            str(c["id"]).strip()
            for c in raw_cits
            if isinstance(c, Mapping) and isinstance(c.get("id"), str) and c["id"].strip()
        }
    return meta, grounded


def _validate_bilingual(value: Any, field_name: str) -> dict[str, str] | str:
    """Validate a bilingual FR/EN object and return a clean dict or error string."""
    if not isinstance(value, Mapping):
        return f"invalid_{field_name}"
    try:
        bt = BilingualText.model_validate(value)
    except ValidationError:
        return f"invalid_{field_name}"
    return bt.model_dump(mode="json")


def _validate_schools(value: Any, consensus: str) -> tuple[list[dict[str, Any]] | None, str | None]:
    """Validate ``schools_of_thought`` list against Pydantic and consensus rules."""
    if value is None:
        schools_raw: list[Any] = []
    elif isinstance(value, list):
        schools_raw = value
    else:
        return None, "invalid_schools_of_thought"

    schools: list[dict[str, Any]] = []
    for entry in schools_raw:
        if not isinstance(entry, Mapping):
            return None, "invalid_school_of_thought"
        try:
            school = SchoolOfThought.model_validate(entry)
        except ValidationError:
            return None, "invalid_school_of_thought"
        schools.append(school.model_dump(mode="json"))

    if consensus == ConsensusStrength.CONTESTED.value and len(schools) < 2:
        return None, "contested_requires_two_schools"
    return schools, None


def _validate_score_and_consensus(
    raw_score: Any,
    raw_consensus: Any,
    raw_support_tier: Any = None,
) -> tuple[float | None, str | None, str, str | None]:
    """Validate score, consensus, and support tier consistency."""
    if not isinstance(raw_consensus, str):
        return None, None, "", "invalid_consensus"
    try:
        consensus = ConsensusStrength(raw_consensus.strip()).value
    except ValueError:
        return None, None, "", "invalid_consensus"

    if consensus == ConsensusStrength.INSUFFICIENT_DATA.value:
        if raw_score is not None:
            return None, None, "", "insufficient_data_requires_null_score"
        if raw_support_tier is not None:
            return None, None, "", "insufficient_data_requires_null_tier"
        return None, None, consensus, None

    if isinstance(raw_score, bool) or not isinstance(raw_score, (int, float)):
        return None, None, "", "non_null_score_required"
    score = float(raw_score)
    if math.isnan(score) or math.isinf(score) or score < 0.0 or score > 100.0:
        return None, None, "", "score_out_of_range"

    expected_tier = support_tier_from_score(score).value
    if raw_support_tier is not None and str(raw_support_tier) != expected_tier:
        return None, None, "", "support_tier_mismatch"
    return score, expected_tier, consensus, None


def _validate_proposed_citation(raw: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Validate one proposed citation dict from a blind scorer."""
    if not isinstance(raw, Mapping):
        return None, "invalid_proposed_citation"

    cit_id = raw.get("id")
    if not isinstance(cit_id, str) or not cit_id.strip():
        return None, "citation_missing_id"
    clean_id = cit_id.strip()

    title = raw.get("title")
    if not isinstance(title, str) or not title.strip():
        return None, "citation_missing_title"

    venue = raw.get("venue_or_institution")
    if not isinstance(venue, str) or not venue.strip():
        return None, "citation_missing_venue"

    raw_authors = raw.get("authors")
    if raw_authors is None:
        authors: list[str] = []
    elif isinstance(raw_authors, list) and all(
        isinstance(a, str) and a.strip() for a in raw_authors
    ):
        authors = [a.strip() for a in raw_authors]
    else:
        return None, "citation_invalid_authors"

    raw_year = raw.get("year")
    year: int | None = None
    if raw_year is not None:
        if (
            isinstance(raw_year, bool)
            or not isinstance(raw_year, int)
            or not (1900 <= raw_year <= 2100)
        ):
            return None, "citation_invalid_year"
        year = raw_year

    raw_tier = raw.get("tier")
    if isinstance(raw_tier, bool) or not isinstance(raw_tier, int) or raw_tier not in (1, 2, 3, 4):
        return None, "citation_invalid_tier"

    raw_doi = raw.get("doi")
    norm_doi: str | None = None
    if raw_doi is not None and str(raw_doi).strip():
        norm_doi = citations.normalize_doi(str(raw_doi))
        if norm_doi is None:
            return None, "citation_invalid_doi"

    raw_url = raw.get("url")
    if raw_url is not None and str(raw_url).strip():
        if not _is_http_url(raw_url):
            return None, "citation_invalid_url"
        url = str(raw_url).strip()
    elif norm_doi is not None:
        url = f"https://doi.org/{norm_doi}"
    else:
        return None, "citation_missing_doi_and_url"

    raw_excerpt = raw.get("excerpt")
    if raw_excerpt is not None:
        if not isinstance(raw_excerpt, str) or not raw_excerpt.strip():
            return None, "citation_invalid_excerpt"
        excerpt: str | None = raw_excerpt.strip()
    else:
        excerpt = None

    raw_stance = raw.get("stance", "contextual")
    if not isinstance(raw_stance, str) or raw_stance not in VALID_STANCES:
        return None, "citation_invalid_stance"

    disclosure = raw.get("orientation_disclosure")
    clean_disclosure: dict[str, str] | None = None
    if disclosure is not None:
        checked = _validate_bilingual(disclosure, "orientation_disclosure")
        if isinstance(checked, str):
            return None, checked
        clean_disclosure = checked

    result: dict[str, Any] = {
        "id": clean_id,
        "title": title.strip(),
        "authors": authors,
        "year": year,
        "venue_or_institution": venue.strip(),
        "tier": raw_tier,
        "doi": norm_doi,
        "url": url,
        "excerpt": excerpt,
        "stance": raw_stance,
    }
    if clean_disclosure is not None:
        result["orientation_disclosure"] = clean_disclosure
    return result, None


def _validate_citations_and_ids(
    raw: Mapping[str, Any],
    schools: Sequence[Mapping[str, Any]],
    grounded_ids: set[str],
    frozen: bool = False,
) -> tuple[list[dict[str, Any]] | None, list[str] | None, str | None]:
    """Validate ``proposed_citations`` and ``cited_ids`` for one proposition.

    With ``frozen`` (P2-9), ``proposed_citations`` must be absent or empty, and each cited
    id must be in the frozen packet (``grounded_ids``).
    """
    raw_proposed = raw.get("proposed_citations", [])
    if not isinstance(raw_proposed, list):
        return None, None, "invalid_proposed_citations"
    if frozen and raw_proposed:
        return None, None, "proposed_citations_forbidden"

    proposed: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for entry in raw_proposed:
        cit, err = _validate_proposed_citation(entry)
        if err is not None or cit is None:
            return None, None, err or "invalid_proposed_citation"
        if cit["id"] in seen_ids:
            return None, None, "duplicate_citation_id"
        seen_ids.add(cit["id"])
        proposed.append(cit)

    raw_cited = raw.get("cited_ids", [])
    if not isinstance(raw_cited, list) or not all(
        isinstance(cid, str) and cid.strip() for cid in raw_cited
    ):
        return None, None, "invalid_cited_ids"
    cited_ids = [cid.strip() for cid in raw_cited]

    known_ids = seen_ids | grounded_ids
    if any(cid not in known_ids for cid in cited_ids):
        return None, None, "cited_id_not_in_packet" if frozen else "unknown_cited_id"
    for school in schools:
        if any(cid not in known_ids for cid in school["citation_ids"]):
            return None, None, "school_unknown_citation_id"

    proposed.sort(key=lambda c: c["id"])
    return proposed, cited_ids, None


def _validate_score_line(
    raw: Any,
    envelope_meta: Mapping[str, Mapping[str, Any]] | None,
    grounded_map: Mapping[str, set[str]],
    frozen: bool = False,
) -> tuple[dict[str, Any] | None, str | None]:
    """Validate one scored proposition line against ``ClaimEvaluation`` rules."""
    if not isinstance(raw, Mapping):
        return None, "bad_line"

    bid = _canonical_uuid(raw.get("blind_id"))
    if bid is None:
        return None, "invalid_blind_id"

    raw_claim_type = raw.get("claim_type")
    if isinstance(raw_claim_type, str) and raw_claim_type.strip() in (
        "normative",
        ClaimType.NORMATIVE_VALUE.value,
    ):
        return None, "normative_scoring_forbidden"

    if envelope_meta is not None:
        meta = envelope_meta.get(bid)
        if meta is None:
            return None, "unknown_blind_id"
        if meta.get("claim_type") in ("normative", ClaimType.NORMATIVE_VALUE.value):
            return None, "normative_scoring_forbidden"

    raw_score = raw.get("empirical_support_score", raw.get("score"))
    raw_consensus = raw.get("consensus_strength", raw.get("consensus"))
    score, support_tier, consensus, err = _validate_score_and_consensus(
        raw_score,
        raw_consensus,
        raw.get("support_tier"),
    )
    if err is not None:
        return None, err

    bilingual_fields: dict[str, dict[str, str]] = {}
    for field_name in ("synthesis", "steelman", "counter_evidence"):
        checked = _validate_bilingual(raw.get(field_name), field_name)
        if isinstance(checked, str):
            return None, checked
        bilingual_fields[field_name] = checked

    schools, err = _validate_schools(raw.get("schools_of_thought"), consensus)
    if err is not None or schools is None:
        return None, err or "invalid_schools_of_thought"

    grounded_ids = set(grounded_map.get(bid, set()))
    proposed, cited_ids, err = _validate_citations_and_ids(raw, schools, grounded_ids, frozen)
    if err is not None or proposed is None or cited_ids is None:
        return None, err or "invalid_citations"

    return {
        "blind_id": bid,
        "empirical_support_score": score,
        "support_tier": support_tier,
        "consensus_strength": consensus,
        "synthesis": bilingual_fields["synthesis"],
        "steelman": bilingual_fields["steelman"],
        "counter_evidence": bilingual_fields["counter_evidence"],
        "schools_of_thought": schools,
        "cited_ids": cited_ids,
        "proposed_citations": proposed,
    }, None


def check_scores(
    run_dir: Path,
    answers_path: Path,
    scorer: str,
    model_id: str,
    *,
    envelope_path: Path | None = None,
    frozen_packets: bool = False,
) -> dict[str, Any]:
    """Validate scorer answers, write and lock score and citation JSON files.

    With ``frozen_packets`` (P2-9), the envelope must match the locked ``packets.json``.
    A line with ``proposed_citations`` or with a cited id outside the packet is rejected.
    """
    clean_scorer = _validate_scorer(scorer)
    clean_model_id = model_id.strip()
    if not clean_model_id:
        raise ValueError("model_id must be non-empty")

    envelope_meta, grounded_map = _load_envelope_index(envelope_path)
    if frozen_packets:
        from french_elections.claims_v1 import packets as packets_mod

        if envelope_path is None:
            raise ValueError("frozen_packets needs the packet envelope")
        frozen = packets_mod.load_packets(run_dir)
        packets_mod.check_envelope_matches_packets(
            BlindBatchEnvelope.model_validate(core.load_json(envelope_path)), frozen
        )
        grounded_map = {
            bid: {str(c["id"]) for c in packet["citations"]} for bid, packet in frozen.items()
        }
    raw_items, rejects = _extract_answer_items(answers_path)

    kept: dict[str, dict[str, Any]] = {}
    for item in raw_items:
        validated, err = _validate_score_line(item, envelope_meta, grounded_map, frozen_packets)
        if err is not None or validated is None:
            rejects.append({"reason": err or "bad_line", "line": item})
            continue
        bid = validated["blind_id"]
        if bid in kept:
            rejects.append({"reason": "duplicate_blind_id", "line": item})
            continue
        kept[bid] = validated

    if envelope_meta is not None:
        for bid, meta in sorted(envelope_meta.items()):
            if meta.get("claim_type") in ("normative", ClaimType.NORMATIVE_VALUE.value):
                continue
            if bid not in kept:
                rejects.append({"reason": "missing", "line": {"blind_id": bid}})

    ordered_evals = [kept[bid] for bid in sorted(kept)]
    scores_name = f"scores_{clean_scorer}.json"
    citations_name = f"citations_{clean_scorer}.json"
    rejected_name = f"scores_{clean_scorer}.rejected.jsonl"

    core.write_json(
        run_dir / scores_name,
        {
            "scorer": clean_scorer,
            "model_id": clean_model_id,
            "evaluations": ordered_evals,
        },
    )
    core.write_json(
        run_dir / citations_name,
        {
            "scorer": clean_scorer,
            "model_id": clean_model_id,
            "items": [
                {
                    "blind_id": ev["blind_id"],
                    "citations": ev["proposed_citations"],
                }
                for ev in ordered_evals
            ],
        },
    )
    core.write_jsonl(run_dir / rejected_name, rejects)

    scores_hash = core.lock(run_dir, scores_name)
    citations_hash = core.lock(run_dir, citations_name)
    return {
        "scorer": clean_scorer,
        "model_id": clean_model_id,
        "kept": len(ordered_evals),
        "rejected": len(rejects),
        "scores_sha256": scores_hash,
        "citations_sha256": citations_hash,
    }


def _index_audit_results(
    audit_path: Path, expected_source: str | None = None
) -> dict[tuple[str, str], dict[str, Any]]:
    """Index ``fe-pipeline citations verify`` results by ``(blind_id, citation_id)``."""
    payload = core.load_json(audit_path)
    if payload.get("mode") != "live":
        raise ValueError(f"Citation audit {audit_path} is not a live audit (Q6 finding 2)")
    if expected_source is not None:
        source = Path(str(payload.get("source_file", ""))).name
        if source != expected_source:
            raise ValueError(
                f"Citation audit {audit_path} checks {source!r}, not {expected_source!r}"
            )
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError(f"Citation audit {audit_path} has no 'results' list")
    indexed: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in results:
        if not isinstance(entry, Mapping):
            continue
        ctx = _canonical_uuid(entry.get("context_id")) or str(entry.get("context_id", "")).strip()
        cit_id = str(entry.get("citation_id", "")).strip()
        if ctx and cit_id:
            indexed[(ctx, cit_id)] = dict(entry)
    return indexed


def _apply_citation_audit(
    evaluation: Mapping[str, Any],
    audit_index: Mapping[tuple[str, str], Mapping[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[str]]:
    """Filter unverified citations and apply ``CitationGate`` consensus downgrades."""
    bid = str(evaluation["blind_id"])
    kept_citations: list[dict[str, Any]] = []
    removed_ids: list[str] = []
    gate_notes: list[str] = []

    for cit in evaluation.get("proposed_citations", []):
        cit_id = str(cit["id"])
        outcome = audit_index.get((bid, cit_id))
        if outcome is None or outcome.get("verified") is not True:
            removed_ids.append(cit_id)
            continue

        updated = dict(cit)
        classified_tier = outcome.get("classified_tier")
        if classified_tier in (1, 2, 3, 4):
            updated["tier"] = int(classified_tier)
        if outcome.get("doi"):
            updated["doi"] = str(outcome["doi"])
        if outcome.get("archive_url"):
            updated["archive_url"] = str(outcome["archive_url"])
        if outcome.get("verification_source"):
            updated["verification_source"] = str(outcome["verification_source"])

        if updated["tier"] == EvidenceTier.TIER_4.value and not updated.get(
            "orientation_disclosure"
        ):
            disclosure = citations.get_tier_4_orientation_disclosure(
                url=updated.get("url"),
                venue_or_institution=updated.get("venue_or_institution"),
            )
            if disclosure is None:
                removed_ids.append(cit_id)
                gate_notes.append(f"Removed Tier 4 citation {cit_id}: missing disclosure")
                continue
            updated["orientation_disclosure"] = disclosure.model_dump(mode="json")

        kept_citations.append(updated)

    if removed_ids:
        gate_notes.append(f"Removed unverified citations: {sorted(removed_ids)}")

    kept_citations.sort(key=lambda c: c["id"])
    kept_ids = {c["id"] for c in kept_citations}
    cited_ids = [cid for cid in evaluation.get("cited_ids", []) if cid in kept_ids]

    schools: list[dict[str, Any]] = []
    for school in evaluation.get("schools_of_thought", []):
        filtered_ids = [cid for cid in school.get("citation_ids", []) if cid in kept_ids]
        if filtered_ids:
            schools.append({**school, "citation_ids": filtered_ids})

    score = evaluation.get("empirical_support_score")
    consensus = str(evaluation["consensus_strength"])
    tier_1_2 = [c for c in kept_citations if c["tier"] <= EvidenceTier.TIER_2.value]
    tier_1_3 = [c for c in kept_citations if c["tier"] <= EvidenceTier.TIER_3.value]

    if consensus == ConsensusStrength.CONTESTED.value and len(schools) < 2:
        consensus = (
            ConsensusStrength.MODERATE.value
            if tier_1_3
            else ConsensusStrength.INSUFFICIENT_DATA.value
        )
        gate_notes.append(
            f"Downgraded contested consensus to {consensus}: fewer than 2 verified schools"
        )

    if not tier_1_3:
        if consensus != ConsensusStrength.INSUFFICIENT_DATA.value:
            gate_notes.append(
                "Downgraded consensus to insufficient_data: zero verified Tier 1-3 citations"
            )
        consensus = ConsensusStrength.INSUFFICIENT_DATA.value
        score = None
    elif consensus == ConsensusStrength.HIGH.value and not tier_1_2:
        consensus = ConsensusStrength.MODERATE.value
        gate_notes.append("Downgraded consensus from high to moderate: zero Tier 1-2 citations")
    elif consensus == ConsensusStrength.CONTESTED.value:
        directional_t12 = {
            c.get("stance", "contextual")
            for c in tier_1_2
            if c.get("stance") in ("supporting", "contradicting")
        }
        if len(directional_t12) == 1:
            dominant = next(iter(directional_t12))
            opposite = "contradicting" if dominant == "supporting" else "supporting"
            has_t13_opp = any(c.get("stance") == opposite for c in tier_1_3)
            has_t4_opp = any(
                c["tier"] == EvidenceTier.TIER_4.value and c.get("stance") == opposite
                for c in kept_citations
            )
            if has_t4_opp and not has_t13_opp:
                consensus = ConsensusStrength.MODERATE.value
                gate_notes.append(
                    "Downgraded contested to moderate: Tier 4 cannot override Tier 1-2"
                )

    support_tier = support_tier_from_score(score).value if score is not None else None
    gated = {
        "blind_id": bid,
        "empirical_support_score": score,
        "support_tier": support_tier,
        "consensus_strength": consensus,
        "synthesis": evaluation["synthesis"],
        "steelman": evaluation["steelman"],
        "counter_evidence": evaluation["counter_evidence"],
        "schools_of_thought": schools,
        "cited_ids": cited_ids,
    }
    return gated, kept_citations, gate_notes


def _merge_verified_citations(
    gemini_cits: Sequence[Mapping[str, Any]],
    claude_cits: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Combine verified citations from both scorers, sorted deterministically by id."""
    merged: dict[str, dict[str, Any]] = {}
    for cit in [*gemini_cits, *claude_cits]:
        cid = str(cit["id"])
        if cid not in merged:
            merged[cid] = dict(cit)
        elif not _same_source(merged[cid], cit):
            raise ValueError(
                f"Citation id {cid!r} names two different sources in the two scorers (Q6 finding 4)"
            )
    return [merged[cid] for cid in sorted(merged)]


def _same_source(first: Mapping[str, Any], second: Mapping[str, Any]) -> bool:
    """Return True when two citations with one id are the same work.

    Same DOI (case ignored), or same URL host: one publisher's report and its landing
    page or press page count as one source. All 6 shared ids of batch 004 pass.
    """
    doi_a = str(first.get("doi") or "").strip().lower()
    doi_b = str(second.get("doi") or "").strip().lower()
    if doi_a and doi_a == doi_b:
        return True

    def host(cit: Mapping[str, Any]) -> str:
        netloc = urlparse(str(cit.get("url") or "")).netloc.lower()
        return netloc.removeprefix("www.")

    return bool(host(first)) and host(first) == host(second)


def _pick_agreed_narrative(
    gemini_eval: Mapping[str, Any],
    claude_eval: Mapping[str, Any],
    gemini_cits: Sequence[Mapping[str, Any]],
    claude_cits: Sequence[Mapping[str, Any]],
) -> Mapping[str, Any]:
    """Select one agreed narrative deterministically without discarding school links."""
    if len(claude_cits) >= len(gemini_cits):
        return claude_eval
    return gemini_eval


def _null_pair_scores(
    g_score: float | None,
    c_score: float | None,
    g_cons: str,
    c_cons: str,
    gemini_model_id: str,
    claude_model_id: str,
) -> CrossModelScores:
    """Return the cross-model record of a pair with one or two null scores (P1-6).

    P1-6 (keep null pairs in the agreement statistics). Two null scores agree, and the
    pair is not escalated. One null score and one number is a disagreement: it triggers
    Stage 4, as a large score delta does.
    """
    one_null = (g_score is None) != (c_score is None)
    triggered = one_null or g_cons != c_cons
    notes: BilingualText | None = None
    if one_null:
        notes = BilingualText(
            fr="Un score nul et un score numérique\u202f: réconciliation de l’étape 4.",
            en="One null score and one numeric score: Stage 4 reconciliation.",
        )
    return CrossModelScores(
        gemini_score=g_score,
        claude_score=c_score,
        gemini_consensus=ConsensusStrength(g_cons),
        claude_consensus=ConsensusStrength(c_cons),
        score_delta=None,
        reconciliation_triggered=triggered,
        reconciliation_notes=notes,
        gemini_model_id=gemini_model_id,
        claude_model_id=claude_model_id,
    )


def _frozen_packet_inputs(
    run_dir: Path, evaluations: Sequence[Mapping[str, Any]]
) -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    """Return evaluations with packet citations and an audit index for the frozen round.

    P2-9 (one fixed evidence packet): the CitationGate ran when the packet was frozen.
    Each evaluation gets the unmasked packet citations that it cites (``cited_ids`` and
    school ids). The audit index marks them verified with the frozen tier.
    """
    from french_elections.claims_v1 import packets as packets_mod

    packets_mod.load_packets(run_dir)
    core.check_lock(run_dir, packets_mod.PACKETS_UNMASKED)
    unmasked = core.load_json(run_dir / packets_mod.PACKETS_UNMASKED)
    by_id: dict[str, dict[str, Any]] = {}
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for ev in evaluations:
        bid = str(ev["blind_id"])
        used = set(ev.get("cited_ids", []))
        for school in ev.get("schools_of_thought", []):
            used.update(school.get("citation_ids", []))
        packet = {str(c["id"]): c for c in unmasked.get(bid, [])}
        unknown = sorted(used - set(packet))
        if unknown:
            raise ValueError(f"{bid} cites ids outside its frozen packet: {unknown}")
        cits = [dict(packet[cid]) for cid in sorted(used)]
        by_id[bid] = {**ev, "proposed_citations": cits}
        for cit in cits:
            index[(bid, str(cit["id"]))] = {"verified": True, "classified_tier": cit["tier"]}
    return by_id, index


def reconcile(
    run_dir: Path,
    gemini_audit_path: Path | None,
    claude_audit_path: Path | None,
    *,
    envelope_path: Path | None = None,
    threshold: float | None = None,
    frozen_packets: bool = False,
) -> dict[str, Any]:
    """Apply live citation audits and cross-model reconciliation rules.

    With ``frozen_packets`` (P2-9), no audit file is needed: the verified citations are
    the frozen packet citations that each scorer cites.
    """
    core.check_lock(run_dir, "scores_gemini.json")
    core.check_lock(run_dir, "scores_claude.json")

    gemini_data = core.load_json(run_dir / "scores_gemini.json")
    claude_data = core.load_json(run_dir / "scores_claude.json")
    envelope_meta, _ = _load_envelope_index(envelope_path)

    if frozen_packets:
        gemini_by_id, gemini_audit = _frozen_packet_inputs(run_dir, gemini_data["evaluations"])
        claude_by_id, claude_audit = _frozen_packet_inputs(run_dir, claude_data["evaluations"])
    else:
        if gemini_audit_path is None or claude_audit_path is None:
            raise ValueError("reconcile needs both live citation audits")
        gemini_audit = _index_audit_results(gemini_audit_path, "citations_gemini.json")
        claude_audit = _index_audit_results(claude_audit_path, "citations_claude.json")
        gemini_by_id = {ev["blind_id"]: ev for ev in gemini_data["evaluations"]}
        claude_by_id = {ev["blind_id"]: ev for ev in claude_data["evaluations"]}
    if set(gemini_by_id) != set(claude_by_id):
        raise ValueError("Gemini and Claude score files do not cover the same blind_ids")

    agreed: list[dict[str, Any]] = []
    escalated: list[dict[str, Any]] = []

    for bid in sorted(gemini_by_id):
        g_raw = gemini_by_id[bid]
        c_raw = claude_by_id[bid]
        g_gated, g_cits, g_notes = _apply_citation_audit(g_raw, gemini_audit)
        c_gated, c_cits, c_notes = _apply_citation_audit(c_raw, claude_audit)
        verified_citations = _merge_verified_citations(g_cits, c_cits)
        all_gate_notes = [*[f"gemini: {n}" for n in g_notes], *[f"claude: {n}" for n in c_notes]]

        g_score = g_gated["empirical_support_score"]
        c_score = c_gated["empirical_support_score"]
        g_cons = g_gated["consensus_strength"]
        c_cons = c_gated["consensus_strength"]

        prop_meta = envelope_meta.get(bid) if envelope_meta is not None else None
        extra_meta: dict[str, Any] = {}
        if prop_meta is not None:
            extra_meta = {
                "domain": prop_meta.get("domain"),
                "claim_type": prop_meta.get("claim_type"),
                "statement_year": prop_meta.get("statement_year"),
                "neutral_proposition": prop_meta.get("neutral_proposition"),
            }
            _assert_clean_blind_text(
                json.dumps(extra_meta, ensure_ascii=False, sort_keys=True),
                f"reconcile:{bid}",
            )

        if g_score is None or c_score is None:
            # P1-6 (keep null pairs): the pair stays in cross_model_scores with null scores.
            null_pair = _null_pair_scores(
                g_score,
                c_score,
                g_cons,
                c_cons,
                gemini_data["model_id"],
                claude_data["model_id"],
            )
        if g_score is None and c_score is None:
            primary = _pick_agreed_narrative(g_gated, c_gated, g_cits, c_cits)
            agreed.append(
                {
                    "blind_id": bid,
                    "empirical_support_score": None,
                    "support_tier": None,
                    "consensus_strength": ConsensusStrength.INSUFFICIENT_DATA.value,
                    "synthesis": primary["synthesis"],
                    "steelman": primary["steelman"],
                    "counter_evidence": primary["counter_evidence"],
                    "schools_of_thought": primary["schools_of_thought"],
                    "cross_model_scores": null_pair.model_dump(mode="json"),
                    "verified_citations": verified_citations,
                    "citation_gate_notes": all_gate_notes,
                    **extra_meta,
                }
            )
            continue

        if g_score is None or c_score is None:
            escalated.append(
                {
                    "blind_id": bid,
                    "gemini_result": {**g_gated, "model_id": gemini_data["model_id"]},
                    "claude_result": {**c_gated, "model_id": claude_data["model_id"]},
                    "cross_model_scores": null_pair.model_dump(mode="json"),
                    "escalation_reason": f"consensus mismatch ({g_cons} vs {c_cons})",
                    "verified_citations": verified_citations,
                    "citation_gate_notes": all_gate_notes,
                    **extra_meta,
                }
            )
            continue

        g_in = {**g_gated, "model_id": gemini_data["model_id"]}
        c_in = {**c_gated, "model_id": claude_data["model_id"]}
        if threshold is None:
            cross_model, needs_escalation = blinding.reconcile_cross_model_scores(g_in, c_in)
        else:
            cross_model, needs_escalation = blinding.reconcile_cross_model_scores(
                g_in, c_in, threshold=threshold
            )

        if needs_escalation:
            escalated.append(
                {
                    "blind_id": bid,
                    "gemini_result": g_in,
                    "claude_result": c_in,
                    "cross_model_scores": cross_model.model_dump(mode="json"),
                    "escalation_reason": (
                        cross_model.reconciliation_notes.en
                        if cross_model.reconciliation_notes is not None
                        else "escalated"
                    ),
                    "verified_citations": verified_citations,
                    "citation_gate_notes": all_gate_notes,
                    **extra_meta,
                }
            )
            continue

        final_score, final_consensus = blinding.compute_reconciled_verdict(cross_model)
        primary = _pick_agreed_narrative(g_gated, c_gated, g_cits, c_cits)
        agreed.append(
            {
                "blind_id": bid,
                "empirical_support_score": final_score,
                "support_tier": support_tier_from_score(final_score).value,
                "consensus_strength": final_consensus.value,
                "synthesis": primary["synthesis"],
                "steelman": primary["steelman"],
                "counter_evidence": primary["counter_evidence"],
                "schools_of_thought": primary["schools_of_thought"],
                "cross_model_scores": cross_model.model_dump(mode="json"),
                "verified_citations": verified_citations,
                "citation_gate_notes": all_gate_notes,
                **extra_meta,
            }
        )

    reconciled_payload = {
        "gemini_model_id": gemini_data["model_id"],
        "claude_model_id": claude_data["model_id"],
        "agreed": agreed,
        "escalated": escalated,
    }
    core.write_json(run_dir / "reconciled.json", reconciled_payload)
    digest = core.lock(run_dir, "reconciled.json")
    return {
        "agreed": len(agreed),
        "escalated": len(escalated),
        "reconciled_sha256": digest,
    }


def _stage4_instruction(disputed_items: Sequence[Mapping[str, Any]]) -> str:
    """Build Stage 4 instruction from ``blinding.build_reconciliation_prompt``."""
    base_prompt = blinding.build_reconciliation_prompt(disputed_items)
    return (
        f"{base_prompt}\n"
        "## Output Instructions for Batch Execution (Fenced JSON Lines)\n"
        'This section replaces the "Required Output Format" above: use only the\n'
        "format below.\n"
        "Read `disputed_items.json` in this folder.\n"
        "Write one JSON object per line inside a fenced ```jsonl block (one line per\n"
        "`blind_id`), including `steelman` and `counter_evidence` so each item validates\n"
        "against `ClaimEvaluation`:\n\n"
        "```jsonl\n"
        '{"blind_id": "<uuid>", "reconciled_score": 0.0, '
        '"reconciled_consensus": "high|moderate|contested|insufficient_data", '
        '"reconciliation_notes": {"fr": "...", "en": "..."}, '
        '"synthesis": {"fr": "...", "en": "..."}, '
        '"steelman": {"fr": "...", "en": "..."}, '
        '"counter_evidence": {"fr": "...", "en": "..."}, '
        '"schools_of_thought": []}\n'
        "```\n"
    )


def stage4_folders(
    run_dir: Path,
    out_dir: Path,
    *,
    envelope_path: Path | None = None,
) -> dict[str, Any]:
    """Write one masked Stage 4 folder for escalated items in ``reconciled.json``."""
    core.check_lock(run_dir, "reconciled.json")
    reconciled = core.load_json(run_dir / "reconciled.json")
    escalated = sorted(reconciled.get("escalated", []), key=lambda item: item["blind_id"])
    if not escalated:
        return {"batches": [], "escalated_count": 0}

    envelope_meta, _ = _load_envelope_index(envelope_path)
    disputed_items: list[dict[str, Any]] = []
    for entry in escalated:
        bid = str(entry["blind_id"])
        prop_meta = envelope_meta.get(bid) if envelope_meta is not None else None
        neutral_prop = entry.get("neutral_proposition")
        if neutral_prop is None and prop_meta is not None:
            neutral_prop = prop_meta.get("neutral_proposition")

        disputed: dict[str, Any] = {
            "blind_id": bid,
            "neutral_proposition": neutral_prop,
            "gemini_result": entry["gemini_result"],
            "claude_result": entry["claude_result"],
            "cross_model_scores": entry.get("cross_model_scores"),
            "verified_citations": entry.get("verified_citations", []),
        }
        for key in ("domain", "claim_type", "statement_year"):
            val = entry.get(key)
            if val is None and prop_meta is not None:
                val = prop_meta.get(key)
            if val is not None:
                disputed[key] = val
        disputed_items.append(disputed)

    # Citations found by the scorers can name a party or a person (for example the
    # authors of an amendment). The adjudicator must stay blind, so every identity
    # token in the Stage 4 input is masked by rule before the leak check (deviation 29).
    masked_counts: dict[str, list[str]] = {}
    masked_items: list[dict[str, Any]] = []
    for item in disputed_items:
        masked, hits = mask_identity_tokens(item)
        if hits:
            masked_counts[str(item["blind_id"])] = hits
        masked_items.append(masked)
    disputed_items = masked_items

    serialized_payload = json.dumps(disputed_items, ensure_ascii=False, sort_keys=True)
    _assert_clean_blind_text(serialized_payload, "stage4_disputed_items")
    instruction = _stage4_instruction(disputed_items)
    _assert_clean_blind_text(instruction, "stage4_instruction")

    folder_name = "stage4-001"
    folder = out_dir / folder_name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "INSTRUCTION.md").write_text(instruction, encoding="utf-8")
    core.write_json(folder / "disputed_items.json", disputed_items)
    core.write_json(run_dir / STAGE4_MASKS, masked_counts)
    core.lock(run_dir, STAGE4_MASKS)
    return {
        "batches": [folder_name],
        "escalated_count": len(disputed_items),
        "masked_tokens": masked_counts,
    }


def _validate_stage4_line(
    raw: Any,
    escalated_by_id: Mapping[str, Mapping[str, Any]],
    evaluated_at_iso: str,
) -> tuple[str | None, dict[str, Any] | None, str | None]:
    """Validate one Stage 4 adjudicated item against ``ClaimEvaluation`` rules."""
    if not isinstance(raw, Mapping):
        return None, None, "bad_line"

    bid = _canonical_uuid(raw.get("blind_id"))
    if bid is None:
        return None, None, "invalid_blind_id"

    esc = escalated_by_id.get(bid)
    if esc is None:
        return None, None, "unknown_or_not_escalated"

    raw_score = raw.get("reconciled_score", raw.get("empirical_support_score"))
    raw_consensus = raw.get("reconciled_consensus", raw.get("consensus_strength"))
    score, support_tier, consensus, err = _validate_score_and_consensus(
        raw_score,
        raw_consensus,
        raw.get("support_tier"),
    )
    if err is not None:
        return None, None, err

    bilingual_fields: dict[str, dict[str, str]] = {}
    for field_name in ("synthesis", "steelman", "counter_evidence"):
        checked = _validate_bilingual(raw.get(field_name), field_name)
        if isinstance(checked, str):
            return None, None, checked
        bilingual_fields[field_name] = checked

    notes_bt: dict[str, str] | None = None
    if raw.get("reconciliation_notes") is not None:
        checked_notes = _validate_bilingual(raw.get("reconciliation_notes"), "reconciliation_notes")
        if isinstance(checked_notes, str):
            return None, None, checked_notes
        notes_bt = checked_notes

    schools, err = _validate_schools(raw.get("schools_of_thought"), consensus)
    if err is not None or schools is None:
        return None, None, err or "invalid_schools_of_thought"

    verified_cits = esc.get("verified_citations", [])
    verified_ids = {str(c["id"]) for c in verified_cits}
    for school in schools:
        if any(cid not in verified_ids for cid in school["citation_ids"]):
            return None, None, "school_unknown_citation_id"

    tier_1_2 = [c for c in verified_cits if int(c["tier"]) <= EvidenceTier.TIER_2.value]
    tier_1_3 = [c for c in verified_cits if int(c["tier"]) <= EvidenceTier.TIER_3.value]
    if consensus != ConsensusStrength.INSUFFICIENT_DATA.value and not tier_1_3:
        return None, None, "no_verified_tier1_to_3_citations"
    if consensus == ConsensusStrength.HIGH.value and not tier_1_2:
        return None, None, "high_requires_tier1_or_tier2_citation"

    cross_model_raw = esc.get("cross_model_scores")
    cross_model_dict: dict[str, Any] | None = None
    if isinstance(cross_model_raw, Mapping):
        updated_cm = dict(cross_model_raw)
        if notes_bt is not None:
            updated_cm["reconciliation_notes"] = notes_bt
        try:
            cross_model_dict = CrossModelScores.model_validate(updated_cm).model_dump(mode="json")
        except ValidationError:
            return None, None, "invalid_cross_model_scores"

    eval_payload = {
        "empirical_support_score": score,
        "support_tier": support_tier,
        "consensus_strength": consensus,
        "synthesis": bilingual_fields["synthesis"],
        "steelman": bilingual_fields["steelman"],
        "counter_evidence": bilingual_fields["counter_evidence"],
        "schools_of_thought": schools,
        "cross_model_scores": cross_model_dict,
        "evaluated_at": evaluated_at_iso,
    }
    try:
        validated = ClaimEvaluation.model_validate(eval_payload)
    except ValidationError:
        return None, None, "claim_evaluation_validation_failed"

    return bid, validated.model_dump(mode="json"), None


def _build_validated_citation_dicts(
    raw_citations: Sequence[Mapping[str, Any]],
    verified_at_iso: str,
) -> list[dict[str, Any]]:
    """Build strict Pydantic-validated ``Citation`` dicts sorted by citation id."""
    out: list[dict[str, Any]] = []
    for raw in sorted(raw_citations, key=lambda c: str(c["id"])):
        payload = {
            "id": raw["id"],
            "title": raw["title"],
            "authors": raw.get("authors", []),
            "year": raw.get("year"),
            "venue_or_institution": raw["venue_or_institution"],
            "tier": raw["tier"],
            "doi": raw.get("doi"),
            "url": raw["url"],
            "archive_url": raw.get("archive_url"),
            "verified_at": raw.get("verified_at") or verified_at_iso,
            "verification_source": raw.get("verification_source"),
            "excerpt": raw.get("excerpt"),
            "stance": raw.get("stance", "contextual"),
            "orientation_disclosure": raw.get("orientation_disclosure"),
        }
        out.append(Citation.model_validate(payload).model_dump(mode="json"))
    return out


def check_stage4(
    run_dir: Path,
    answers_path: Path | None = None,
    *,
    evaluated_at: datetime | str | None = None,
) -> dict[str, Any]:
    """Validate Stage 4 answers and merge all evaluations into ``evaluations_batch_004.json``."""
    core.check_lock(run_dir, "reconciled.json")
    core.check_lock(run_dir, "scores_gemini.json")
    core.check_lock(run_dir, "scores_claude.json")

    evaluated_at_iso = _resolve_evaluated_at(run_dir, evaluated_at)
    reconciled = core.load_json(run_dir / "reconciled.json")
    agreed_list = reconciled.get("agreed", [])
    escalated_list = reconciled.get("escalated", [])
    escalated_by_id = {entry["blind_id"]: entry for entry in escalated_list}

    rejects: list[dict[str, Any]] = []
    adjudicated: dict[str, dict[str, Any]] = {}

    if answers_path is not None and answers_path.exists():
        raw_items, extract_rejects = _extract_answer_items(answers_path)
        rejects.extend(extract_rejects)
        for item in raw_items:
            bid, validated_eval, err = _validate_stage4_line(
                item,
                escalated_by_id,
                evaluated_at_iso,
            )
            if err is not None or bid is None or validated_eval is None:
                rejects.append({"reason": err or "bad_line", "line": item})
                continue
            if bid in adjudicated:
                rejects.append({"reason": "duplicate_blind_id", "line": item})
                continue
            adjudicated[bid] = validated_eval
    elif escalated_list:
        raise FileNotFoundError(f"Stage 4 answers file required for {len(escalated_list)} items")

    for bid in sorted(set(escalated_by_id) - set(adjudicated)):
        rejects.append({"reason": "missing", "line": {"blind_id": bid}})

    evaluations_by_id: dict[str, dict[str, Any]] = {}
    citations_by_id: dict[str, list[dict[str, Any]]] = {}

    for entry in agreed_list:
        bid = str(entry["blind_id"])
        eval_obj = ClaimEvaluation.model_validate(
            {
                "empirical_support_score": entry["empirical_support_score"],
                "support_tier": entry["support_tier"],
                "consensus_strength": entry["consensus_strength"],
                "synthesis": entry["synthesis"],
                "steelman": entry["steelman"],
                "counter_evidence": entry["counter_evidence"],
                "schools_of_thought": entry.get("schools_of_thought", []),
                "cross_model_scores": entry.get("cross_model_scores"),
                "evaluated_at": evaluated_at_iso,
            }
        )
        evaluations_by_id[bid] = eval_obj.model_dump(mode="json")
        citations_by_id[bid] = _build_validated_citation_dicts(
            entry.get("verified_citations", []),
            evaluated_at_iso,
        )

    for bid, eval_dict in adjudicated.items():
        evaluations_by_id[bid] = eval_dict
        citations_by_id[bid] = _build_validated_citation_dicts(
            escalated_by_id[bid].get("verified_citations", []),
            evaluated_at_iso,
        )

    sorted_evaluations = {bid: evaluations_by_id[bid] for bid in sorted(evaluations_by_id)}
    sorted_citations = {bid: citations_by_id[bid] for bid in sorted(citations_by_id)}

    core.write_json(run_dir / "evaluations_batch_004.json", sorted_evaluations)
    core.write_json(run_dir / "citations_batch_004.json", sorted_citations)
    core.write_jsonl(run_dir / "stage4.rejected.jsonl", rejects)

    eval_sha = core.lock(run_dir, "evaluations_batch_004.json")
    cit_sha = core.lock(run_dir, "citations_batch_004.json")
    return {
        "agreed": len(agreed_list),
        "adjudicated": len(adjudicated),
        "total": len(sorted_evaluations),
        "rejected": len(rejects),
        "evaluations_sha256": eval_sha,
        "citations_sha256": cit_sha,
    }


__all__ = [
    "DEFAULT_EVALUATED_AT",
    "SCORE_BATCH_SIZE",
    "VALID_SCORERS",
    "check_scores",
    "check_stage4",
    "reconcile",
    "score_folders",
    "stage4_folders",
]
