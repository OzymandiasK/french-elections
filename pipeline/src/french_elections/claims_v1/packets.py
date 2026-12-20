"""Frozen and masked evidence packets for future batches (P2-9, one fixed evidence packet).

Methodology section 4 asks both scorer families to read "the exact same neutral
proposition + grounded evidence packet". In batch 004 each scorer added its own sources
(``proposed_citations``). This module adds a Stage 2 step before Stage 3 scoring:

1. ``build_packets`` writes retrieval folders for a retriever role. The retriever is a
   model session that proposes sources only and gives no score. It is not one of the
   two scorers.
2. ``check_retrieval`` validates the retriever answers. It writes and locks
   ``retrieval_candidates.json``. The operator then runs the live CitationGate on it:
   ``fe-pipeline citations verify retrieval_candidates.json --live --out <audit>``.
3. ``freeze_packets`` keeps the verified sources, removes duplicates by URL, DOI and
   title with year, and masks identity words. It writes one packet for each claim with a
   SHA-256, locks ``packets.json``, and writes a new envelope whose
   ``grounded_citations`` hold the packet.

The scoring round then uses ``score_folders(frozen_packets=True)``: both families get the
same instruction, no web search and no ``proposed_citations``. ``check_scores`` rejects a
cited id that is not in the packet. Batch 004 does not use this path; its replay is
unchanged.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Final
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from french_elections import blinding, citations
from french_elections.claims_v1 import score
from french_elections.retrieval import core
from french_elections.schemas import BlindBatchEnvelope, EvidenceTier

RETRIEVAL_BATCH_SIZE: Final[int] = 12
RETRIEVAL_CANDIDATES: Final[str] = "retrieval_candidates.json"
RETRIEVAL_REJECTED: Final[str] = "retrieval.rejected.jsonl"
PACKETS: Final[str] = "packets.json"
PACKETS_UNMASKED: Final[str] = "packets_unmasked.json"
PACKET_REJECTED: Final[str] = "packets.rejected.jsonl"
PACKET_FILE: Final[str] = "packet.json"

# A retriever line must not carry any of these fields: the retriever gives no score.
SCORE_FIELDS: Final[frozenset[str]] = frozenset(
    {
        "empirical_support_score",
        "score",
        "support_tier",
        "consensus_strength",
        "consensus",
        "synthesis",
        "steelman",
        "counter_evidence",
        "schools_of_thought",
    }
)
_TRACKING_PARAMS: Final[re.Pattern[str]] = re.compile(r"^(?:utm_.*|fbclid|gclid|xtor)$")

RETRIEVAL_INSTRUCTION: Final[str] = (
    "# STAGE 2 — EVIDENCE RETRIEVAL (RETRIEVER ROLE, NO SCORE)\n\n"
    "You are the retriever. You propose sources only. You do not score.\n\n"
    "## Rules\n"
    "1. Read `propositions.json` in this folder. Each proposition is candidate-blind.\n"
    "   NEVER speculate about the speaker.\n"
    "2. For each `blind_id`, propose academic and institutional sources that test the\n"
    "   proposition: supporting, contradicting and contextual sources.\n"
    "   Look for both directions with the same effort.\n"
    "3. **NEVER invent a source, DOI, study, or URL.** Each source is checked live\n"
    "   against Crossref, OpenAlex, and HTTP endpoints. A source that does not resolve is\n"
    "   removed.\n"
    "4. Do NOT give a score, a consensus, a synthesis, a steelman, a counter-evidence\n"
    "   text, or schools of thought. A line with one of these fields is rejected.\n"
    "5. Tier 4 think tanks need a bilingual `orientation_disclosure` (`fr` and `en`).\n\n"
    "## Required Output Format (Fenced JSON Lines)\n"
    "Write one JSON object per line inside a fenced ```jsonl block (one line for each\n"
    "`blind_id`). Each entry in `proposed_citations` must include: `id`, `title`,\n"
    "`authors`, `year`, `venue_or_institution`, `tier` (1..4), `doi` or `url`, `excerpt`,\n"
    "and `stance` (`supporting`, `contradicting`, or `contextual`).\n\n"
    "```jsonl\n"
    '{"blind_id": "<uuid>", "proposed_citations": [{"id": "<citation_id>", '
    '"title": "...", "authors": ["..."], "year": 2025, "venue_or_institution": "...", '
    '"tier": 2, "doi": "10.xxxx/...", "url": "https://...", "excerpt": "...", '
    '"stance": "supporting"}]}\n'
    "```\n"
)


def packet_sha256(serialized_citations: Sequence[Mapping[str, Any]]) -> str:
    """Return the SHA-256 of a packet: canonical JSON of the prompt form of its citations."""
    return core.sha256_text(core.canonical_json(list(serialized_citations)))


def build_packets(
    envelope_path: Path,
    out_dir: Path,
    *,
    seed: str | None = None,
    run_dir: Path | None = None,
    batch_size: int = RETRIEVAL_BATCH_SIZE,
) -> list[dict[str, Any]]:
    """Write candidate-blind retrieval folders of at most 12 propositions (Stage 2).

    Each folder holds ``INSTRUCTION.md`` (the retriever role) and ``propositions.json``.
    The order is ``seeded_order(seed + ":retriever", blind_ids)``.
    """
    resolved_seed = score._resolve_seed(seed, run_dir)
    if batch_size < 1 or batch_size > RETRIEVAL_BATCH_SIZE:
        raise ValueError(f"batch_size must be in 1..{RETRIEVAL_BATCH_SIZE}, got {batch_size}")
    envelope = BlindBatchEnvelope.model_validate(core.load_json(envelope_path))
    by_id = {str(prop.blind_id): prop for prop in envelope.propositions}
    ordered = core.seeded_order(f"{resolved_seed}:retriever", by_id)
    score._assert_clean_blind_text(RETRIEVAL_INSTRUCTION, "retrieval_instruction")

    manifest: list[dict[str, Any]] = []
    for index, start in enumerate(range(0, len(ordered), batch_size), start=1):
        chunk = ordered[start : start + batch_size]
        payload = []
        for bid in chunk:
            item = blinding._serialize_proposition_for_prompt(by_id[bid])
            score._assert_clean_proposition(by_id[bid], item)
            payload.append(item)
        name = f"retrieve-{index:03d}"
        folder = out_dir / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "INSTRUCTION.md").write_text(RETRIEVAL_INSTRUCTION, encoding="utf-8")
        core.write_json(folder / "propositions.json", payload)
        manifest.append({"batch": name, "count": len(chunk), "blind_ids": chunk})
    return manifest


def check_retrieval(
    run_dir: Path,
    answers_path: Path,
    model_id: str,
    *,
    envelope_path: Path,
) -> dict[str, Any]:
    """Validate retriever answers, then write and lock ``retrieval_candidates.json``.

    Rejects a line with a score field (the retriever gives no score), an unknown or
    repeated ``blind_id``, an invalid citation, or a repeated citation id in one line.
    """
    clean_model_id = model_id.strip()
    if not clean_model_id:
        raise ValueError("model_id must be non-empty")
    envelope_meta, _ = score._load_envelope_index(envelope_path)
    assert envelope_meta is not None
    raw_items, rejects = score._extract_answer_items(answers_path)

    kept: dict[str, list[dict[str, Any]]] = {}
    for item in raw_items:
        bid = score._canonical_uuid(item.get("blind_id")) if isinstance(item, Mapping) else None
        if bid is None:
            rejects.append({"reason": "invalid_blind_id", "line": item})
            continue
        if bid not in envelope_meta:
            rejects.append({"reason": "unknown_blind_id", "line": item})
            continue
        if bid in kept:
            rejects.append({"reason": "duplicate_blind_id", "line": item})
            continue
        if SCORE_FIELDS & set(item):
            rejects.append({"reason": "retriever_gave_score", "line": item})
            continue
        raw_list = item.get("proposed_citations")
        if not isinstance(raw_list, list):
            rejects.append({"reason": "invalid_proposed_citations", "line": item})
            continue
        clean: list[dict[str, Any]] = []
        error: str | None = None
        for entry in raw_list:
            cit, err = score._validate_proposed_citation(entry)
            if err is not None or cit is None:
                error = err or "invalid_proposed_citation"
                break
            if any(c["id"] == cit["id"] for c in clean):
                error = "duplicate_citation_id"
                break
            clean.append(cit)
        if error is not None:
            rejects.append({"reason": error, "line": item})
            continue
        kept[bid] = sorted(clean, key=lambda c: c["id"])

    for bid in sorted(set(envelope_meta) - set(kept)):
        rejects.append({"reason": "missing", "line": {"blind_id": bid}})

    payload = {
        "role": "retriever",
        "model_id": clean_model_id,
        "items": [{"blind_id": bid, "citations": kept[bid]} for bid in sorted(kept)],
    }
    core.write_json(run_dir / RETRIEVAL_CANDIDATES, payload)
    digest = core.lock(run_dir, RETRIEVAL_CANDIDATES)
    core.write_jsonl(run_dir / RETRIEVAL_REJECTED, rejects)
    return {
        "kept": len(kept),
        "citations": sum(len(v) for v in kept.values()),
        "rejected": len(rejects),
        "sha256": digest,
    }


def normalise_url(url: str) -> str:
    """Return a URL key for duplicate checks.

    Lower-case scheme and host, no ``www.``, no fragment, no tracking parameters, no
    trailing slash. ``http`` and ``https`` give the same key.
    """
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    query = urlencode(
        sorted(
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if not _TRACKING_PARAMS.match(k.lower())
        )
    )
    path = parsed.path.rstrip("/") or ""
    return urlunparse(("https", host, path, "", query, ""))


def _title_key(cit: Mapping[str, Any]) -> str | None:
    """Return ``"<folded title>|<year>"`` when both are known, else ``None``."""
    title = core.normalise(str(cit.get("title") or ""))
    title = re.sub(r"[^a-z0-9]+", " ", title).strip()
    year = cit.get("year")
    return f"{title}|{year}" if title and year else None


def dedupe_citations(
    cits: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Keep the first citation of each work: same DOI, same URL key, or same title and year.

    Returns ``(kept, removed)``; each removed row names the kept id (``duplicate_of``).
    """
    kept: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    for cit in cits:
        keys = []
        doi = citations.normalize_doi(str(cit["doi"])) if cit.get("doi") else None
        if doi:
            keys.append(f"doi:{doi.lower()}")
        if cit.get("url"):
            keys.append(f"url:{normalise_url(str(cit['url']))}")
        title_key = _title_key(cit)
        if title_key:
            keys.append(f"title:{title_key}")
        match = next((seen[k] for k in keys if k in seen), None)
        if match is not None:
            removed.append({"id": cit["id"], "duplicate_of": match})
            continue
        for key in keys:
            seen[key] = str(cit["id"])
        kept.append(dict(cit))
    return kept, removed


def _verified_retrieval(
    cit: Mapping[str, Any], outcome: Mapping[str, Any] | None
) -> tuple[dict[str, Any] | None, str | None]:
    """Apply one live CitationGate outcome to a retrieved citation."""
    if outcome is None or outcome.get("verified") is not True:
        return None, "not_verified"
    updated = dict(cit)
    if outcome.get("classified_tier") in (1, 2, 3, 4):
        updated["tier"] = int(outcome["classified_tier"])
    for key in ("doi", "archive_url", "verification_source"):
        if outcome.get(key):
            updated[key] = str(outcome[key])
    if updated["tier"] == EvidenceTier.TIER_4.value and not updated.get("orientation_disclosure"):
        disclosure = citations.get_tier_4_orientation_disclosure(
            url=updated.get("url"), venue_or_institution=updated.get("venue_or_institution")
        )
        if disclosure is None:
            return None, "tier4_without_disclosure"
        updated["orientation_disclosure"] = disclosure.model_dump(mode="json")
    return updated, None


def _mask_citation(cit: Mapping[str, Any]) -> tuple[dict[str, Any] | None, list[str], str]:
    """Mask identity words in the text fields of one citation.

    A URL, DOI or id that holds an identity word cannot be masked without breaking the
    link, so the citation is removed (reason ``identity_in_link``).
    """
    for key in ("url", "doi", "archive_url", "id"):
        value = cit.get(key)
        if isinstance(value, str) and score._find_leaks(value):
            return None, score._find_leaks(value), "identity_in_link"
    text_part = {k: v for k, v in cit.items() if k not in ("url", "doi", "archive_url", "id")}
    masked, hits = score.mask_identity_tokens(text_part)
    out = {**cit, **masked}
    return out, hits, ""


def freeze_packets(
    run_dir: Path,
    audit_path: Path,
    *,
    envelope_path: Path,
    out_envelope_path: Path,
    verified_at: str | None = None,
) -> dict[str, Any]:
    """Freeze one masked evidence packet for each claim and write the packet envelope.

    Steps for each proposition:
    1. Start with the envelope ``grounded_citations``, then add the retrieved citations
       that the live audit verifies (Tier 4 needs a disclosure).
    2. Remove duplicates by DOI, URL key, and title with year (first one stays).
    3. Mask identity words in titles, authors, venues and excerpts. Remove a citation
       whose URL, DOI or id holds an identity word.
    4. Validate each citation, compute the packet SHA-256, and run the leak check.

    Writes and locks ``packets.json`` (masked, what the scorers read) and
    ``packets_unmasked.json`` (the same ids before masking, for the release). Writes the
    new envelope to ``out_envelope_path``.
    """
    core.check_lock(run_dir, RETRIEVAL_CANDIDATES)
    retrieved = core.load_json(run_dir / RETRIEVAL_CANDIDATES)
    audit_index = score._index_audit_results(audit_path, RETRIEVAL_CANDIDATES)
    checked_at = verified_at or str(core.load_json(audit_path).get("checked_at") or "")
    if not checked_at:
        checked_at = score.DEFAULT_EVALUATED_AT
    retrieved_by_id = {
        str(item["blind_id"]): item.get("citations", []) for item in retrieved["items"]
    }
    raw_envelope = core.load_json(envelope_path)
    envelope = BlindBatchEnvelope.model_validate(raw_envelope)

    rejects: list[dict[str, Any]] = []
    masked_by_id: dict[str, list[dict[str, Any]]] = {}
    unmasked_by_id: dict[str, list[dict[str, Any]]] = {}
    masked_tokens: dict[str, list[str]] = {}
    for prop in envelope.propositions:
        bid = str(prop.blind_id)
        candidates = [c.model_dump(mode="json") for c in prop.grounded_citations]
        for cit in sorted(retrieved_by_id.get(bid, []), key=lambda c: str(c["id"])):
            verified, reason = _verified_retrieval(cit, audit_index.get((bid, str(cit["id"]))))
            if verified is None:
                rejects.append({"blind_id": bid, "id": cit["id"], "reason": reason})
                continue
            candidates.append(verified)
        ids = [str(c["id"]) for c in candidates]
        if len(ids) != len(set(ids)):
            kept_ids: set[str] = set()
            unique = []
            for cit in candidates:
                if str(cit["id"]) in kept_ids:
                    rejects.append({"blind_id": bid, "id": cit["id"], "reason": "repeated_id"})
                    continue
                kept_ids.add(str(cit["id"]))
                unique.append(cit)
            candidates = unique
        deduped, removed = dedupe_citations(candidates)
        rejects.extend({"blind_id": bid, **row, "reason": "duplicate_work"} for row in removed)

        validated = score._build_validated_citation_dicts(deduped, checked_at)
        masked_list: list[dict[str, Any]] = []
        unmasked_list: list[dict[str, Any]] = []
        for cit in validated:
            masked, hits, reason = _mask_citation(cit)
            if masked is None:
                rejects.append({"blind_id": bid, "id": cit["id"], "reason": reason, "hits": hits})
                continue
            if hits:
                masked_tokens.setdefault(bid, []).extend(hits)
            masked_list.append(masked)
            unmasked_list.append(cit)
        masked_by_id[bid] = score._build_validated_citation_dicts(masked_list, checked_at)
        unmasked_by_id[bid] = unmasked_list

    for entry in raw_envelope["propositions"]:
        bid = score._canonical_uuid(entry["blind_id"])
        entry["grounded_citations"] = masked_by_id[str(bid)]
    raw_envelope["checksum_sha256"] = None
    packet_envelope = BlindBatchEnvelope.model_validate(raw_envelope)
    packet_envelope = packet_envelope.model_copy(
        update={
            "checksum_sha256": blinding._compute_propositions_checksum(packet_envelope.propositions)
        }
    )

    packets: dict[str, dict[str, Any]] = {}
    for prop in packet_envelope.propositions:
        serialized = blinding._serialize_proposition_for_prompt(prop)
        score._assert_clean_proposition(prop, serialized)
        cits = serialized["grounded_citations"]
        packets[str(prop.blind_id)] = {"sha256": packet_sha256(cits), "citations": cits}

    core.write_json(out_envelope_path, packet_envelope.model_dump(mode="json"))
    core.write_json(
        run_dir / PACKETS,
        {
            "retriever_model_id": retrieved.get("model_id"),
            "audit_source": RETRIEVAL_CANDIDATES,
            "envelope_checksum_sha256": packet_envelope.checksum_sha256,
            "packets": dict(sorted(packets.items())),
        },
    )
    core.write_json(run_dir / PACKETS_UNMASKED, dict(sorted(unmasked_by_id.items())))
    core.write_jsonl(run_dir / PACKET_REJECTED, rejects)
    packets_sha = core.lock(run_dir, PACKETS)
    core.lock(run_dir, PACKETS_UNMASKED)
    return {
        "packets": len(packets),
        "citations": sum(len(p["citations"]) for p in packets.values()),
        "rejected": len(rejects),
        "masked_tokens": {k: sorted(set(v)) for k, v in sorted(masked_tokens.items())},
        "packets_sha256": packets_sha,
    }


def load_packets(run_dir: Path) -> dict[str, dict[str, Any]]:
    """Return the locked packets by ``blind_id``."""
    core.check_lock(run_dir, PACKETS)
    return core.load_json(run_dir / PACKETS)["packets"]  # type: ignore[no-any-return]


def check_envelope_matches_packets(
    envelope: BlindBatchEnvelope, packets: Mapping[str, Mapping[str, Any]]
) -> None:
    """Raise ``ValueError`` when a proposition's grounded citations differ from its packet."""
    for prop in envelope.propositions:
        bid = str(prop.blind_id)
        packet = packets.get(bid)
        if packet is None:
            raise ValueError(f"No frozen packet for blind_id {bid}")
        serialized = blinding._serialize_proposition_for_prompt(prop)["grounded_citations"]
        if packet_sha256(serialized) != packet["sha256"]:
            raise ValueError(f"Grounded citations of {bid} do not match the frozen packet")


def packet_rows(
    packets: Mapping[str, Mapping[str, Any]], blind_ids: Sequence[str]
) -> list[dict[str, Any]]:
    """Return the ``packet.json`` rows of one scoring folder (sorted by ``blind_id``)."""
    return [
        {
            "blind_id": bid,
            "sha256": packets[bid]["sha256"],
            "citations": packets[bid]["citations"],
        }
        for bid in sorted(blind_ids)
    ]


__all__ = [
    "PACKETS",
    "PACKETS_UNMASKED",
    "PACKET_FILE",
    "RETRIEVAL_CANDIDATES",
    "RETRIEVAL_INSTRUCTION",
    "build_packets",
    "check_envelope_matches_packets",
    "check_retrieval",
    "dedupe_citations",
    "freeze_packets",
    "load_packets",
    "normalise_url",
    "packet_rows",
    "packet_sha256",
]
