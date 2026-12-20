"""Command-line interface for the France 2027 — Bas les masques (`french-elections`) pipeline.

Exposes the `fe-pipeline` Typer application integrating every Phase 1 pipeline module:
- `polls aggregate`: Loi 1977 polling validation, certified institute check, and recency-weighted
  aggregation across active and historical candidates (`D02`, `D04`, `D05`).
- `citations verify`: Offline deterministic 4-tier evidence classification & Tier 4 disclosure
  audits (`--dry-run`) or live DOI/HTTP/Wayback resolution via `CitationGate` (`--live`, `D09`,
  `D14`).
- `blind prepare` / `blind relink`: Candidate-masked stage-handoff envelopes, isolated `0600`
  relink vaults, identity-leak scanning, and post-lock strict validation for local Gemini AI
  Ultra x Claude Max x5 execution (`D12`, `D13`, `D34`).
- `youtube verify-quote`: Deterministic `yt-dlp` (or local VTT/JSON3 fixture) French caption
  alignment returning canonical `?t=...s` and zero-cookie `youtube-nocookie.com` URLs (`D37`).
- `audit run`: Self-audit suite covering Coverage Symmetry, Calibration Benchmark drift,
  Counterfactual Framing sensitivity, Krippendorff's alpha, Core-15 quiz polarity balance, and
  *Imprimerie nationale* French micro-typography (`D17`).
- `export bundle`: Deterministic open-data release bundles (JSON, CSV, Parquet, BibTeX, APA 7th)
  with verified SHA-256 `manifest.json` (`D18`, `D25`).
- `portraits seals` / `portraits render`: Engraved Archival Guilloché blind seals (`A`–`L`, `D39`)
  and parameterized monochrome printmaking plate rendering (`D19`).
- `validate-all`: One-command cross-file integrity gate across `data/raw/`, `data/calibration/`,
  and `data/seeds/`.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from urllib.parse import urlparse

import typer
from pydantic import ValidationError
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from french_elections import (
    citation_archive,
    citations_retier,
    consistency_release,
    release_exports,
    stance_release,
    veracity_summary,
)
from french_elections.audits import (
    DEFAULT_MIN_KRIPPENDORFF_ALPHA,
    DEFAULT_MIN_SYMMETRY_INDEX,
    build_audit_report,
    evaluate_calibration_benchmark_detailed,
    evaluate_counterfactual_framing_detailed,
)
from french_elections.blinding import (
    IdentityLeakError,
    NormativeScoringError,
    RelinkIntegrityError,
    build_critique_prompt,
    build_steelman_prompt,
    create_blind_batch,
    find_identity_leaks,
    relink_locked_evaluations,
)
from french_elections.citations import (
    CitationGate,
    classify_evidence_tier,
    extract_domain,
    get_tier_4_orientation_disclosure,
    normalize_doi,
)
from french_elections.claims_v1 import cli as claims_v1_cli
from french_elections.compass_math import compute_item_stance_variance
from french_elections.config import (
    CORE_DOMAINS,
    CORE_QUIZ_COUNT,
    DATA_DIR,
    DATA_RAW_DIR,
    MIN_DEEPEN_STANCE_VARIANCE,
    POLL_HALF_LIFE_DAYS,
    POLL_WINDOW_DAYS,
    PROJECT_NAME,
    SCHEMA_VERSION,
)
from french_elections.exports import (
    compute_sha256,
    export_json,
    export_open_data_bundle,
    verify_bundle_manifest,
)
from french_elections.ingestion.youtube import (
    DEFAULT_MAX_DRIFT_SEC,
    DEFAULT_MIN_SIMILARITY,
    CaptionNotFoundError,
    canonicalize_curated_channel,
    extract_youtube_video_id,
    fetch_ytdlp_captions,
    parse_json3_segments,
    parse_vtt_segments,
    verify_quote_against_transcript,
)
from french_elections.polls import (
    PollSeedError,
    PollValidationError,
    aggregate_all_candidates,
    canonicalize_pollster,
    check_loi_1977_metadata,
    load_polls_seed,
    validate_certified_pollster,
    validate_loi_1977_metadata,
)
from french_elections.portraits import (
    STYLE_PRESETS,
    EngravingMode,
    PortraitCreditEntry,
    get_style_preset,
    parse_wikimedia_commons_file,
    render_guilloche_seal_for_preset,
    render_portrait_file,
)
from french_elections.retrieval import cli as retrieval_cli
from french_elections.schemas import (
    VALID_STANCES_SEED_TIERS,
    AuditReport,
    BilingualText,
    Candidate,
    CandidatePolling,
    CandidateStance,
    CandidateStatus,
    Citation,
    Claim,
    ConsensusRange,
    ConsensusStrength,
    EvidenceTier,
    PolicyDomain,
    Poll,
    PortraitCredit,
    QuizItem,
    QuizTier,
    SupportTier,
    TopicBrief,
)
from french_elections.typography import (
    NNBSP,
    TypographyIssue,
    check_french_typography,
    format_french_number,
)

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_DEFAULT_SEAL_LABELS = "A,B,C,D,E,F,G,H,I,J,K,L"
_NON_EDITORIAL_TYPOGRAPHY_CONTAINERS = frozenset({"youtube_verification_audit"})
_NON_EDITORIAL_TYPOGRAPHY_KEYS = frozenset({"matched_text_fr"})
_VALID_CHAMBERS = frozenset({"assemblee_nationale", "senat", "european_parliament"})
_VALID_CONSISTENCY_STATUSES = frozenset(
    {"aligned", "contradicted", "nuanced", "no_vote_record"}
)
_VALID_VOTE_POSITIONS = frozenset({"for", "against", "abstain", "absent", "non_voting"})

app = typer.Typer(
    name="fe-pipeline",
    help=f"{PROJECT_NAME} — data ingestion, blinded verification, audit, and export CLI.",
    no_args_is_help=True,
    rich_markup_mode="rich",
)

polls_app = typer.Typer(
    help="Validate Loi 1977 polling waves and aggregate candidate eligibility & polling.",
    no_args_is_help=True,
)
citations_app = typer.Typer(
    help="Audit citations offline (4-tier + Tier 4 disclosure) or live via CitationGate.",
    no_args_is_help=True,
)
blind_app = typer.Typer(
    help="Prepare blinded Gemini x Claude handoff batches and relink locked evaluations.",
    no_args_is_help=True,
)
youtube_app = typer.Typer(
    help="Verify French YouTube debate/interview quotes and timestamps deterministically.",
    no_args_is_help=True,
)
audit_app = typer.Typer(
    help="Run epistemic self-audits (symmetry, calibration, framing, alpha, typography).",
    no_args_is_help=True,
)
export_app = typer.Typer(
    help="Generate versioned open-data release bundles with SHA-256 manifests.",
    no_args_is_help=True,
)
portraits_app = typer.Typer(
    help="Generate Mode Masqué guilloché seals and parameterized monochrome portrait plates.",
    no_args_is_help=True,
)

app.add_typer(polls_app, name="polls")
app.add_typer(citations_app, name="citations")
app.add_typer(blind_app, name="blind")
app.add_typer(youtube_app, name="youtube")
app.add_typer(audit_app, name="audit")
app.add_typer(export_app, name="export")
app.add_typer(portraits_app, name="portraits")
app.add_typer(retrieval_cli.app, name="retrieval")
app.add_typer(claims_v1_cli.app, name="claims")
app.add_typer(consistency_release.app, name="consistency-release")
app.add_typer(release_exports.app, name="release-exports")
app.add_typer(stance_release.app, name="stance-release")
app.add_typer(veracity_summary.app, name="veracity")
app.add_typer(citation_archive.app, name="archive")
app.add_typer(citations_retier.app, name="retier")


def _console() -> Console:
    """Create a Rich console bound dynamically to current stdout."""
    return Console(soft_wrap=True)


def _err_console() -> Console:
    """Create a Rich console bound dynamically to current stderr."""
    return Console(stderr=True, soft_wrap=True)


def _fail(message: str, *, code: int = 1) -> None:
    """Print an error message to stderr and exit with a non-zero status code."""
    _err_console().print(f"[bold red]Error:[/bold red] {message}")
    raise typer.Exit(code=code)


def _load_json_file(path: Path, label: str = "JSON file") -> Any:
    """Read and parse a UTF-8 JSON file, exiting cleanly on I/O or syntax errors."""
    if not path.is_file():
        _fail(f"{label} not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        _fail(f"Invalid JSON in {label} ({path}): {exc}")


def _extract_record_list(
    payload: Any,
    candidate_keys: Sequence[str],
    *,
    label: str,
) -> list[Any]:
    """Extract a list of records from either a top-level list or a known envelope dict."""
    if isinstance(payload, list):
        return payload
    if isinstance(payload, Mapping):
        for key in candidate_keys:
            if key in payload and isinstance(payload[key], list):
                return list(payload[key])
    keys_hint = ", ".join(repr(k) for k in candidate_keys)
    _fail(f"Expected a JSON list or object containing one of ({keys_hint}) in {label}.")
    return []  # pragma: no cover


def _parse_iso_date(raw: str | None, *, default: date) -> date:
    """Parse an optional ISO YYYY-MM-DD string into a `date`, exiting on error."""
    if raw is None:
        return default
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        _fail(f"Invalid ISO date {raw!r}; expected YYYY-MM-DD.")
        raise  # pragma: no cover


def _parse_datetime_loose(value: Any, *, fallback: datetime) -> datetime:
    """Normalize ISO datetime/date strings to timezone-aware UTC datetimes."""
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=UTC)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return fallback
        if len(stripped) == 10 and stripped[4] == "-" and stripped[7] == "-":
            parsed_d = date.fromisoformat(stripped)
            return datetime(parsed_d.year, parsed_d.month, parsed_d.day, tzinfo=UTC)
        parsed_dt = datetime.fromisoformat(stripped.replace("Z", "+00:00"))
        return parsed_dt if parsed_dt.tzinfo is not None else parsed_dt.replace(tzinfo=UTC)
    return fallback


def _is_valid_http_url(value: Any) -> bool:
    """Return True if `value` is a syntactically valid HTTP or HTTPS URL with a host."""
    if not isinstance(value, str) or not value.strip():
        return False
    parsed = urlparse(value.strip())
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _is_valid_slug(value: Any) -> bool:
    """Return True if `value` conforms to `schemas.SlugStr` (`^[a-z0-9]+(?:-[a-z0-9]+)*$`)."""
    return isinstance(value, str) and bool(_SLUG_RE.match(value.strip()))


def _coerce_bilingual(value: Any) -> BilingualText | None:
    """Attempt to validate a bilingual FR/EN object, returning None if absent/invalid."""
    if value is None:
        return None
    if isinstance(value, BilingualText):
        return value
    if isinstance(value, Mapping):
        try:
            return BilingualText.model_validate(value)
        except ValidationError:
            return None
    return None


def _coerce_raw_citation(raw: Mapping[str, Any], *, now: datetime) -> Citation:
    """Normalize a strict or seed-format citation dict into a validated `Citation`."""
    raw_url = raw.get("url")
    raw_doi = raw.get("doi")
    norm_doi = normalize_doi(raw_doi) if isinstance(raw_doi, str) and raw_doi.strip() else None

    verified_at = _parse_datetime_loose(raw.get("verified_at"), fallback=now)
    verification_source = raw.get("verification_source") or raw.get("verified_via")
    if isinstance(verification_source, str) and not verification_source.strip():
        verification_source = None

    authors_raw = raw.get("authors") or []
    authors = [str(a).strip() for a in authors_raw if isinstance(a, str) and a.strip()]

    stance_raw = raw.get("stance", "contextual")
    stance = stance_raw if stance_raw in ("supporting", "contradicting", "contextual") else (
        "contextual"
    )

    payload: dict[str, Any] = {
        "id": str(raw.get("id", "")).strip(),
        "title": str(raw.get("title", "")).strip(),
        "authors": authors,
        "year": raw.get("year"),
        "venue_or_institution": str(raw.get("venue_or_institution", "")).strip(),
        "tier": int(raw["tier"]) if raw.get("tier") is not None else 4,
        "doi": norm_doi if norm_doi is not None else raw_doi,
        "url": str(raw_url).strip() if raw_url is not None else "",
        "archive_url": raw.get("archive_url") or None,
        "verified_at": verified_at,
        "verification_source": verification_source,
        "excerpt": raw.get("excerpt") or None,
        "stance": stance,
        "orientation_disclosure": raw.get("orientation_disclosure"),
    }
    return Citation.model_validate(payload)


def _coerce_topic_brief(raw: Mapping[str, Any], *, now: datetime) -> TopicBrief:
    """Validate either a strict `TopicBrief` dict or a `topic_briefs_seed.json` entry."""
    if "empirical_consensus_range" in raw:
        return TopicBrief.model_validate(raw)

    emp = raw.get("empirical_range") or {}
    raw_unit = emp.get("unit")
    unit_bt: BilingualText | None = None
    if isinstance(raw_unit, Mapping):
        unit_bt = BilingualText.model_validate(raw_unit)
    elif isinstance(raw_unit, str) and raw_unit.strip():
        parts = [part.strip() for part in raw_unit.split(" / ", 1)]
        if len(parts) == 2 and parts[0] and parts[1]:
            unit_bt = BilingualText(fr=parts[0], en=parts[1])
        else:
            unit_bt = BilingualText(fr=raw_unit.strip(), en=raw_unit.strip())

    consensus_summary = raw.get("consensus_summary")
    if not isinstance(consensus_summary, Mapping):
        raise ValueError(
            f"TopicBrief {raw.get('id')!r} requires 'empirical_consensus_range' or "
            "'consensus_summary'"
        )

    consensus_range = ConsensusRange(
        scale_type="numeric",
        unit=unit_bt,
        consensus_low=emp.get("low"),
        consensus_high=emp.get("high"),
        literature_summary=BilingualText.model_validate(consensus_summary),
    )
    citations = [_coerce_raw_citation(cit, now=now) for cit in raw.get("citations", [])]
    updated_at_raw = raw.get("updated_at")
    updated_at = (
        _parse_datetime_loose(updated_at_raw, fallback=now) if updated_at_raw is not None else None
    )

    return TopicBrief(
        id=str(raw["id"]).strip(),
        slug=str(raw["slug"]).strip(),
        domain=PolicyDomain(raw["domain"]),
        title=BilingualText.model_validate(raw["title"]),
        scientific_question=BilingualText.model_validate(raw["scientific_question"]),
        empirical_consensus_range=consensus_range,
        linked_claim_ids=list(raw.get("linked_claim_ids") or []),
        citations=citations,
        updated_at=updated_at,
    )


def _coerce_quiz_item(raw: Mapping[str, Any]) -> QuizItem:
    """Validate either a strict `QuizItem` dict or a `quiz_items_seed.json` entry.

    Supports seed-file provenance metadata (`ches_dimension`, `marpor_codes`, singular
    `linked_topic_brief_id`) by mapping `linked_topic_brief_id` into `linked_topic_brief_ids`
    and validating all strict `QuizItem` fields through Pydantic v2.
    """
    seed_only_keys = {"ches_dimension", "marpor_codes", "linked_topic_brief_id"}
    if not any(key in raw for key in seed_only_keys):
        return QuizItem.model_validate(raw)

    linked_briefs = list(raw.get("linked_topic_brief_ids") or [])
    single_brief = raw.get("linked_topic_brief_id")
    if (
        isinstance(single_brief, str)
        and (clean_brief := single_brief.strip())
        and clean_brief not in linked_briefs
    ):
        linked_briefs.append(clean_brief)

    payload: dict[str, Any] = {
        key: value
        for key, value in raw.items()
        if key not in seed_only_keys
    }
    payload["linked_topic_brief_ids"] = linked_briefs
    return QuizItem.model_validate(payload)


def _extract_citations_from_payload(payload: Any) -> list[tuple[str, Mapping[str, Any]]]:
    """Collect `(context_id, raw_citation_dict)` entries from any supported JSON payload."""
    collected: list[tuple[str, Mapping[str, Any]]] = []

    def _add_list(context_id: str, items: Any) -> None:
        if isinstance(items, list):
            for entry in items:
                if isinstance(entry, Mapping):
                    collected.append((context_id, entry))

    if isinstance(payload, list):
        for idx, item in enumerate(payload):
            if not isinstance(item, Mapping):
                continue
            item_id = str(item.get("id") or item.get("blind_id") or f"item[{idx}]")
            if "citations" in item and isinstance(item["citations"], list):
                _add_list(item_id, item["citations"])
            elif "grounded_citations" in item and isinstance(item["grounded_citations"], list):
                _add_list(item_id, item["grounded_citations"])
            elif "url" in item and ("title" in item or "venue_or_institution" in item):
                collected.append(("root", item))
        return collected

    if isinstance(payload, Mapping):
        if "citations" in payload and isinstance(payload["citations"], list):
            ctx = str(payload.get("id") or "root")
            _add_list(ctx, payload["citations"])
        for container_key in ("claims", "topic_briefs", "records", "propositions", "items"):
            container = payload.get(container_key)
            if isinstance(container, list):
                collected.extend(_extract_citations_from_payload(container))
        return collected

    return collected


def _walk_french_typography(
    payload: Any,
    *,
    path: str = "",
) -> list[tuple[str, list[TypographyIssue]]]:
    """Recursively lint all French editorial text fields (`fr`, `*_fr`) in a JSON structure.

    Excludes verbatim external YouTube ASR caption telemetry (`youtube_verification_audit` /
    `matched_text_fr`), which stores unmodified caption text rather than editorial French prose.
    """
    findings: list[tuple[str, list[TypographyIssue]]] = []
    if isinstance(payload, Mapping):
        for key, value in payload.items():
            key_str = str(key)
            if key_str in _NON_EDITORIAL_TYPOGRAPHY_CONTAINERS:
                continue
            child_path = f"{path}.{key_str}" if path else key_str
            if isinstance(value, str) and (key_str == "fr" or key_str.endswith("_fr")):
                if key_str in _NON_EDITORIAL_TYPOGRAPHY_KEYS:
                    continue
                issues = check_french_typography(value)
                if issues:
                    findings.append((child_path, issues))
            else:
                findings.extend(_walk_french_typography(value, path=child_path))
    elif isinstance(payload, list):
        for idx, item in enumerate(payload):
            findings.extend(_walk_french_typography(item, path=f"{path}[{idx}]"))
    return findings


def _check_claim_editorial_typography(claim: Claim) -> int:
    """Count French micro-typography issues across editorial fields of a validated `Claim`."""
    texts: list[str] = [claim.verbatim_quote_fr, claim.neutral_proposition.fr]
    if claim.evaluation is not None:
        ev = claim.evaluation
        texts.extend([ev.synthesis.fr, ev.steelman.fr, ev.counter_evidence.fr])
        for school in ev.schools_of_thought:
            texts.extend(
                [
                    school.label.fr,
                    school.core_assumptions.fr,
                    school.empirical_estimate_summary.fr,
                ]
            )
        if ev.cross_model_scores is not None and ev.cross_model_scores.reconciliation_notes:
            texts.append(ev.cross_model_scores.reconciliation_notes.fr)
    for cit in claim.citations:
        if cit.orientation_disclosure is not None:
            texts.append(cit.orientation_disclosure.fr)
    for rev in claim.revisions:
        texts.append(rev.reason.fr)
    for ann in claim.editorial_annotations:
        texts.append(ann.rationale.fr)
    return sum(len(check_french_typography(text)) for text in texts)


def _audit_quiz_items(quiz_items: Sequence[QuizItem]) -> dict[str, Any]:
    """Validate Core-15 count, polarity balance, axis balance, and French typography."""
    seen_ids: set[str] = set()
    duplicates: list[str] = []
    for item in quiz_items:
        if item.id in seen_ids:
            duplicates.append(item.id)
        seen_ids.add(item.id)

    core_items = [item for item in quiz_items if item.tier == QuizTier.CORE_15]
    deepen_items = [item for item in quiz_items if item.tier == QuizTier.DEEPEN_POOL]

    pos_pol = sum(1 for item in core_items if item.polarity == 1)
    neg_pol = sum(1 for item in core_items if item.polarity == -1)
    x_pos = sum(1 for item in core_items if item.axis_weights.x > 0)
    x_neg = sum(1 for item in core_items if item.axis_weights.x < 0)
    y_pos = sum(1 for item in core_items if item.axis_weights.y > 0)
    y_neg = sum(1 for item in core_items if item.axis_weights.y < 0)

    typo_issues: list[tuple[str, list[TypographyIssue]]] = []
    identity_leaks: list[str] = []
    for item in quiz_items:
        stmt_issues = check_french_typography(item.statement.fr)
        if stmt_issues:
            typo_issues.append((f"{item.id}.statement.fr", stmt_issues))
        if item.scientific_context is not None:
            ctx_issues = check_french_typography(item.scientific_context.fr)
            if ctx_issues:
                typo_issues.append((f"{item.id}.scientific_context.fr", ctx_issues))
        leaks_fr = find_identity_leaks(item.statement.fr)
        leaks_en = find_identity_leaks(item.statement.en)
        if leaks_fr or leaks_en:
            identity_leaks.append(f"{item.id}: {sorted(set(leaks_fr + leaks_en))}")

    core_sum_x = round(sum(item.axis_weights.x for item in core_items), 6)
    core_sum_y = round(sum(item.axis_weights.y for item in core_items), 6)

    errors: list[str] = []
    if duplicates:
        errors.append(f"Duplicate quiz item IDs: {sorted(set(duplicates))}")
    if len(core_items) != CORE_QUIZ_COUNT:
        errors.append(
            f"Expected exactly {CORE_QUIZ_COUNT} core_15 items, found {len(core_items)}"
        )
    if core_items and abs(pos_pol - neg_pol) > 1:
        errors.append(
            f"Core-15 polarity imbalanced: +1={pos_pol}, -1={neg_pol} (diff > 1)"
        )
    if core_items and (x_pos == 0 or x_neg == 0):
        errors.append(f"Core-15 X-axis loadings lack both signs (+={x_pos}, -={x_neg})")
    if core_items and (y_pos == 0 or y_neg == 0):
        errors.append(f"Core-15 Y-axis loadings lack both signs (+={y_pos}, -={y_neg})")
    if identity_leaks:
        errors.append(f"Candidate/party identity leaks in quiz statements: {identity_leaks[:3]}")

    return {
        "total_items": len(quiz_items),
        "core_count": len(core_items),
        "deepen_count": len(deepen_items),
        "core_polarity_plus": pos_pol,
        "core_polarity_minus": neg_pol,
        "core_sum_x": core_sum_x,
        "core_sum_y": core_sum_y,
        "core_x_positive": x_pos,
        "core_x_negative": x_neg,
        "core_y_positive": y_pos,
        "core_y_negative": y_neg,
        "identity_leak_count": len(identity_leaks),
        "typography_issue_count": sum(len(issues) for _, issues in typo_issues),
        "errors": errors,
        "passed": len(errors) == 0,
    }


# ---------------------------------------------------------------------------
# 1. Polls subcommand group (`fe-pipeline polls aggregate`)
# ---------------------------------------------------------------------------


@polls_app.command("aggregate")
def polls_aggregate(
    polls_path: Annotated[
        Path | None,
        typer.Option(
            "--polls-path",
            help="Path to raw or exported polls JSON (defaults to data/raw/polls_2027_seed.json).",
        ),
    ] = None,
    as_of: Annotated[
        str | None,
        typer.Option(
            "--as-of",
            help="Reference snapshot date in ISO YYYY-MM-DD format (defaults to today).",
        ),
    ] = None,
    output_dir: Annotated[
        Path | None,
        typer.Option(
            "--output-dir",
            help=(
                "Optional directory to write processed polls.json and "
                "candidates_polling.json."
            ),
        ),
    ] = None,
    withdrawn: Annotated[
        list[str] | None,
        typer.Option(
            "--withdrawn",
            help="Candidate slug(s) officially withdrawn as of --as-of (repeatable).",
        ),
    ] = None,
) -> None:
    """Validate Loi 1977 polls and compute recency-weighted candidate polling & D05 status.

    Loads `polls_path`, validates every wave against *Loi du 19 juillet 1977* metadata and the
    certified *Commission des sondages* roster, runs `aggregate_all_candidates`, renders a Rich
    summary table, and optionally writes `polls.json` and `candidates_polling.json` to
    `output_dir`.
    """
    console = _console()
    resolved_path = polls_path or (DATA_RAW_DIR / "polls_2027_seed.json")
    as_of_date = _parse_iso_date(as_of, default=date.today())

    try:
        polls = load_polls_seed(resolved_path, require_certified=True)
    except (FileNotFoundError, PollSeedError) as exc:
        _fail(str(exc))

    loi_errors: list[str] = []
    certified_institutes: set[str] = set()
    for poll in polls:
        try:
            validate_loi_1977_metadata(poll)
        except PollValidationError as exc:
            loi_errors.extend(exc.errors)
        canonical = canonicalize_pollster(poll.pollster)
        if canonical is not None:
            certified_institutes.add(canonical)

    if loi_errors:
        _fail("Loi 1977 validation failed:\n" + "\n".join(f"  - {err}" for err in loi_errors))

    withdrawn_set = {slug.strip() for slug in (withdrawn or []) if slug.strip()} or None
    aggregated = aggregate_all_candidates(
        polls,
        as_of=as_of_date,
        withdrawn_ids=withdrawn_set,
    )

    ordered = sorted(
        aggregated.items(),
        key=lambda kv: (
            kv[1][0] != CandidateStatus.ACTIVE,
            -kv[1][1].weighted_pct,
            kv[0],
        ),
    )

    active_count = sum(1 for _, (st, _) in ordered if st == CandidateStatus.ACTIVE)
    console.print(
        Panel.fit(
            f"[bold]{PROJECT_NAME}[/bold] — Polling Aggregation\n"
            f"Source: [cyan]{resolved_path}[/cyan]\n"
            f"As-of Date: [bold]{as_of_date.isoformat()}[/bold] | "
            f"Window: {POLL_WINDOW_DAYS}d | Half-life: {POLL_HALF_LIFE_DAYS:.0f}d\n"
            f"Validated Polls: [green]{len(polls)}[/green] across "
            f"[green]{len(certified_institutes)}[/green] certified institutes | "
            f"Candidates: {len(ordered)} ([bold green]{active_count} active[/bold green])",
            border_style="blue",
        )
    )

    table = Table(
        title=f"2027 First-Round Polling Snapshot ({as_of_date.isoformat()})",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Candidate", style="bold", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Weighted", justify="right", no_wrap=True)
    table.add_column("Waves", justify="right", no_wrap=True)
    table.add_column("Inst.", justify="right", no_wrap=True)
    table.add_column("Alt Range", justify="right", no_wrap=True)

    status_styles = {
        CandidateStatus.ACTIVE: "bold green",
        CandidateStatus.BELOW_THRESHOLD: "yellow",
        CandidateStatus.WITHDRAWN: "magenta",
        CandidateStatus.NON_QUALIFIED: "dim",
    }

    for cid, (status, polling) in ordered:
        style = status_styles.get(status, "")
        alt_range = (
            f"{polling.alt_hypothesis_min_pct:.1f}%–{polling.alt_hypothesis_max_pct:.1f}%"
            if polling.alt_hypothesis_min_pct is not None
            and polling.alt_hypothesis_max_pct is not None
            else "—"
        )
        table.add_row(
            cid,
            f"[{style}]{status.value}[/{style}]" if style else status.value,
            f"{polling.weighted_pct:.2f}%",
            f"{polling.qualifying_waves_90d}/{polling.wave_count_90d}",
            f"{polling.qualifying_institutes_90d}/{polling.institute_count_90d}",
            alt_range,
        )

    console.print(table)

    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
        now_utc = datetime.now(UTC)
        polls_out = export_json(
            polls,
            output_dir / "polls.json",
            filters_applied={"as_of": as_of_date.isoformat(), "require_certified": True},
            exported_at=now_utc,
        )
        candidates_payload = {
            "schema_version": SCHEMA_VERSION,
            "generated_at": now_utc.isoformat().replace("+00:00", "Z"),
            "as_of_date": as_of_date.isoformat(),
            "window_days": POLL_WINDOW_DAYS,
            "half_life_days": POLL_HALF_LIFE_DAYS,
            "total_polls": len(polls),
            "certified_institutes": sorted(certified_institutes),
            "candidates": [
                {
                    "candidate_id": cid,
                    "status": status.value,
                    "polling": polling.model_dump(mode="json"),
                }
                for cid, (status, polling) in ordered
            ],
        }
        cand_out = output_dir / "candidates_polling.json"
        cand_out.write_text(
            json.dumps(candidates_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]Wrote[/green] {polls_out}")
        console.print(f"[green]Wrote[/green] {cand_out}")


# ---------------------------------------------------------------------------
# 2. Citations subcommand group (`fe-pipeline citations verify`)
# ---------------------------------------------------------------------------


def _claim_types_by_context(payload: Any, envelope: Path | None = None) -> dict[str, str]:
    """Map each context id of `_extract_citations_from_payload` to its claim type.

    P3-13 (question-specific tiers) needs the claim type: a primary legal text is Tier 1
    only for a fiscal or legal claim. A claims file carries `claim_type` on each record;
    blind files (retrieval candidates, scorer citations) get it from the envelope.
    """
    types: dict[str, str] = {}

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, Mapping):
            key = node.get("id") or node.get("blind_id")
            if key and isinstance(node.get("claim_type"), str):
                types[str(key)] = str(node["claim_type"])
            for value in node.values():
                if isinstance(value, (list, Mapping)):
                    walk(value)

    walk(payload)
    if envelope is not None:
        raw = _load_json_file(envelope, label="Blind envelope")
        for prop in raw.get("propositions") or []:
            if isinstance(prop, Mapping) and isinstance(prop.get("claim_type"), str):
                types.setdefault(str(prop.get("blind_id")), str(prop["claim_type"]))
    return types


def _verify_citation_dry_run(
    context_id: str,
    raw: Mapping[str, Any],
    claim_type: str | None = None,
) -> dict[str, Any]:
    """Run deterministic offline citation classification, DOI/URL, and Tier 4 disclosure checks."""
    cit_id = str(raw.get("id") or "<missing-id>").strip()
    title = str(raw.get("title") or "").strip()
    venue = str(raw.get("venue_or_institution") or "").strip()
    url = str(raw.get("url") or "").strip()
    raw_doi = raw.get("doi")
    declared_tier_raw = raw.get("tier")

    errors: list[str] = []
    warnings: list[str] = []

    if not cit_id or cit_id == "<missing-id>":
        errors.append("Missing required field 'id'")
    if not title:
        errors.append("Missing required field 'title'")
    if not venue:
        errors.append("Missing required field 'venue_or_institution'")
    if not _is_valid_http_url(url):
        errors.append(f"Invalid or missing HTTP(S) url: {url!r}")

    norm_doi: str | None = None
    if raw_doi is not None and str(raw_doi).strip():
        norm_doi = normalize_doi(str(raw_doi))
        if norm_doi is None:
            errors.append(f"Malformed DOI: {raw_doi!r}")

    declared_tier: int | None = None
    if declared_tier_raw is None:
        errors.append("Missing required field 'tier' (expected 1..4)")
    else:
        try:
            tier_int = int(declared_tier_raw)
            if tier_int not in (1, 2, 3, 4):
                raise ValueError
            declared_tier = tier_int
        except (TypeError, ValueError):
            errors.append(f"Invalid evidence tier: {declared_tier_raw!r} (expected 1..4)")

    base_tier = classify_evidence_tier(
        url=url or None,
        doi=norm_doi,
        venue_or_institution=venue or None,
        claim_type=claim_type,
    )
    registered_t4 = get_tier_4_orientation_disclosure(
        url=url or None,
        venue_or_institution=venue or None,
    )
    is_known_think_tank = registered_t4 is not None

    effective_tier = base_tier
    if (
        base_tier == EvidenceTier.TIER_4
        and not is_known_think_tank
        and norm_doi is not None
        and declared_tier in (1, 2)
    ):
        # Peer-reviewed status for generic doi.org journal URLs requires live Crossref/OpenAlex.
        effective_tier = classify_evidence_tier(
            url=url or None,
            doi=norm_doi,
            venue_or_institution=venue or None,
            is_peer_reviewed=True,
            is_meta_analysis=(declared_tier == 1),
        )
        warnings.append("DOI peer-review confirmation pending --live lookup")

    if is_known_think_tank and declared_tier is not None and declared_tier < 4:
        errors.append(
            f"Known Tier 4 think tank ({extract_domain(url) or venue}) cannot be declared "
            f"Tier {declared_tier} (D09)"
        )

    disclosure = _coerce_bilingual(raw.get("orientation_disclosure"))
    requires_disclosure = is_known_think_tank or declared_tier == 4
    if requires_disclosure and disclosure is None:
        errors.append(
            "Tier 4 citation requires a non-empty bilingual orientation_disclosure (fr & en)"
        )
    elif disclosure is not None:
        typo_issues = check_french_typography(disclosure.fr)
        if typo_issues:
            warnings.append(f"orientation_disclosure.fr has {len(typo_issues)} typography issue(s)")

    if (
        declared_tier is not None
        and not is_known_think_tank
        and int(effective_tier) != declared_tier
    ):
        warnings.append(
            f"Declared Tier {declared_tier} differs from offline heuristic Tier "
            f"{int(effective_tier)}"
        )

    if not raw.get("verified_at"):
        warnings.append("Missing verified_at timestamp")

    status = "FAIL" if errors else ("WARN" if warnings else "PASS")
    return {
        "context_id": context_id,
        "citation_id": cit_id,
        "declared_tier": declared_tier,
        "classified_tier": int(effective_tier),
        "doi": norm_doi,
        "domain": extract_domain(url) or "",
        "status": status,
        "verified": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    }


async def _verify_citations_live(
    entries: Sequence[tuple[str, Mapping[str, Any]]],
    *,
    check_archive: bool,
    enable_cellar_fallback: bool = True,
    claim_types: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Run live `CitationGate` verification across a sequence of raw citation dicts."""
    now = datetime.now(UTC)
    outcomes: list[dict[str, Any]] = []
    async with CitationGate(enable_cellar_fallback=enable_cellar_fallback) as gate:
        for context_id, raw in entries:
            cit_id = str(raw.get("id") or "<missing-id>").strip()
            try:
                citation = _coerce_raw_citation(raw, now=now)
            except (ValidationError, ValueError) as exc:
                outcomes.append(
                    {
                        "context_id": context_id,
                        "citation_id": cit_id,
                        "declared_tier": raw.get("tier"),
                        "classified_tier": None,
                        "doi": normalize_doi(str(raw.get("doi"))) if raw.get("doi") else None,
                        "domain": extract_domain(str(raw.get("url") or "")) or "",
                        "status": "FAIL",
                        "verified": False,
                        "errors": [str(exc)],
                        "warnings": [],
                        "notes": [],
                    }
                )
                continue

            res = await gate.verify_citation(
                citation,
                check_archive=check_archive,
                claim_type=(claim_types or {}).get(context_id),
            )
            status = "FAIL" if not res.verified else ("WARN" if res.warnings else "PASS")
            outcome: dict[str, Any] = {
                "context_id": context_id,
                "citation_id": res.citation_id,
                "declared_tier": int(citation.tier),
                "classified_tier": int(res.classified_tier),
                "doi": res.normalized_doi,
                "domain": extract_domain(res.resolved_url or str(citation.url)) or "",
                "verification_source": res.verification_source,
                "archive_url": res.archive_url,
                "status": status,
                "verified": res.verified,
                "errors": list(res.rejection_reasons),
                "warnings": list(res.warnings),
                "notes": list(res.notes),
            }
            if res.cellar_fallback_used:
                outcome["cellar_fallback_used"] = True
                outcome["cellar_celex_id"] = res.cellar_celex_id
                outcome["cellar_url"] = res.cellar_url
                outcome["cellar_http_status"] = res.cellar_http_status
            outcomes.append(outcome)
    return outcomes


@citations_app.command("verify")
def citations_verify(
    json_path: Annotated[
        Path,
        typer.Argument(
            help="Path to claims, topic briefs, calibration, or standalone citations JSON file.",
        ),
    ],
    live: Annotated[
        bool,
        typer.Option(
            "--live/--dry-run",
            help=(
                "Use --live for real HTTP/DOI/Crossref/OpenAlex CitationGate checks, or "
                "--dry-run (default) for deterministic offline 4-tier & Tier 4 checks."
            ),
        ),
    ] = False,
    check_archive: Annotated[
        bool,
        typer.Option(
            "--check-archive/--no-check-archive",
            help="Query Wayback Machine snapshots during --live verification (D16).",
        ),
    ] = False,
    cellar_fallback: Annotated[
        bool,
        typer.Option(
            "--cellar-fallback/--no-cellar-fallback",
            help=(
                "Enable EU Publications Office CELLAR REST/RDF fallback when EUR-Lex CELEX "
                "URLs encounter WAF/bot-challenge responses during --live checks (default on)."
            ),
        ),
    ] = True,
    out: Annotated[
        Path | None,
        typer.Option(
            "--out",
            help="Optional destination path to write the JSON citation verification report.",
        ),
    ] = None,
    envelope: Annotated[
        Path | None,
        typer.Option(
            "--envelope",
            help="Blind envelope: gives the claim type of each blind id (P3-13 tiers).",
        ),
    ] = None,
) -> None:
    """Verify citations in a claims, topic-briefs, or calibration JSON file.

    In `--dry-run` mode (default), performs deterministic offline validation: URL/DOI syntax,
    4-tier evidence classification, think-tank misclassification prevention (`D09`), and
    mandatory bilingual `orientation_disclosure` enforcement for Tier 4 sources. In `--live`
    mode, executes real `CitationGate` resolution against Crossref, OpenAlex, and institutional
    HTTP endpoints (including EU Publications Office CELLAR fallback for EUR-Lex CELEX URLs
    and optional Wayback Machine lookups via `--check-archive`).
    """
    console = _console()
    payload = _load_json_file(json_path, label="Citations JSON")
    entries = _extract_citations_from_payload(payload)
    if not entries:
        _fail(f"No citations found in {json_path}.")
    claim_types = _claim_types_by_context(payload, envelope)

    if live:
        outcomes = asyncio.run(
            _verify_citations_live(
                entries,
                check_archive=check_archive,
                enable_cellar_fallback=cellar_fallback,
                claim_types=claim_types,
            )
        )
    else:
        outcomes = [
            _verify_citation_dry_run(ctx, raw, claim_types.get(ctx)) for ctx, raw in entries
        ]

    passed = sum(1 for item in outcomes if item["verified"])
    failed = len(outcomes) - passed
    warned = sum(1 for item in outcomes if item["status"] == "WARN")
    mode_label = "LIVE (CitationGate)" if live else "DRY-RUN (Offline 4-Tier & Tier 4 Gate)"

    table = Table(
        title=f"Citation Verification — {json_path.name} [{mode_label}]",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Citation ID", style="bold")
    table.add_column("Context")
    table.add_column("Decl.", justify="center")
    table.add_column("Class.", justify="center")
    table.add_column("DOI / Domain")
    table.add_column("Status", justify="center")
    table.add_column("Notes")

    for item in outcomes:
        st = item["status"]
        badge = (
            "[bold green]PASS[/bold green]"
            if st == "PASS"
            else "[bold yellow]WARN[/bold yellow]"
            if st == "WARN"
            else "[bold red]FAIL[/bold red]"
        )
        notes = "; ".join(item["errors"] or item["warnings"] or item.get("notes") or []) or "OK"
        table.add_row(
            str(item["citation_id"]),
            str(item["context_id"]),
            str(item["declared_tier"]) if item["declared_tier"] is not None else "—",
            str(item["classified_tier"]) if item["classified_tier"] is not None else "—",
            str(item["doi"] or item["domain"] or "—"),
            badge,
            notes,
        )

    console.print(table)
    console.print(
        f"Summary: [bold]{len(outcomes)}[/bold] citations checked — "
        f"[green]{passed} passed[/green], [yellow]{warned} warnings[/yellow], "
        f"[red]{failed} failed[/red]."
    )

    if out is not None:
        report_payload = {
            "source_file": str(json_path),
            "mode": "live" if live else "dry_run",
            "check_archive": check_archive,
            "cellar_fallback": cellar_fallback,
            "checked_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "total": len(outcomes),
            "passed": passed,
            "warnings": warned,
            "failed": failed,
            "results": outcomes,
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(report_payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]Wrote[/green] {out}")

    if failed > 0:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# 3. Blinded handoff subcommand group (`fe-pipeline blind prepare|relink`)
# ---------------------------------------------------------------------------


@blind_app.command("prepare")
def blind_prepare(
    raw_claims_json: Annotated[
        Path,
        typer.Argument(help="JSON file of raw ingested claims (list or envelope with 'claims')."),
    ],
    batch_id: Annotated[
        str,
        typer.Option("--batch-id", help="Unique batch identifier for stage-handoff tracking."),
    ],
    out_envelope: Annotated[
        Path,
        typer.Option(
            "--out-envelope",
            help="Destination path for the candidate-free BlindBatchEnvelope JSON.",
        ),
    ],
    vault: Annotated[
        Path,
        typer.Option(
            "--vault",
            help="Private local path for relink_vault.json (chmod 0600; NEVER commit to git).",
        ),
    ],
    stage: Annotated[
        Literal["steelman", "critique", "blind_scoring", "reconciliation", "translation_qa"],
        typer.Option("--stage", help="Pipeline handoff stage stamped on the envelope."),
    ] = "steelman",
    target_model: Annotated[
        Literal["gemini", "claude", "both"],
        typer.Option(
            "--target-model",
            help="Target local LLM family ('gemini', 'claude', 'both').",
        ),
    ] = "both",
    skip_normative: Annotated[
        bool,
        typer.Option(
            "--skip-normative/--fail-on-normative",
            help="Skip normative_value claims instead of failing fast (default fails fast).",
        ),
    ] = False,
    shuffle_seed: Annotated[
        int | None,
        typer.Option(
            "--shuffle-seed",
            help="Optional RNG seed to shuffle proposition order across candidates.",
        ),
    ] = None,
    prompts_dir: Annotated[
        Path | None,
        typer.Option(
            "--prompts-dir",
            help="Optional directory to emit ready-to-paste Steelman & Critique Markdown prompts.",
        ),
    ] = None,
) -> None:
    """Create a candidate-masked `BlindBatchEnvelope` and private `relink_vault.json`.

    Scans every neutral bilingual proposition against the French 2027 identity/party/slogan
    leakage lexicon (`assert_no_identity_leak`), assigns opaque UUIDs, writes an isolated
    `0600` relink vault, and outputs a SHA-256 checksummed batch envelope for local Gemini AI
    Ultra x Claude Max x5 evaluation (`D12`, `D13`, `D34`).
    """
    console = _console()
    payload = _load_json_file(raw_claims_json, label="Raw claims JSON")
    raw_claims = _extract_record_list(
        payload,
        ("claims", "records", "items"),
        label=str(raw_claims_json),
    )

    try:
        envelope, resolved_vault = create_blind_batch(
            raw_claims,
            batch_id=batch_id,
            vault_path=vault,
            stage=stage,
            target_model_family=target_model,
            envelope_output_path=out_envelope,
            skip_normative=skip_normative,
            shuffle_seed=shuffle_seed,
        )
    except (IdentityLeakError, NormativeScoringError, ValidationError, ValueError) as exc:
        _fail(str(exc))

    written_prompts: list[Path] = []
    if prompts_dir is not None:
        prompts_dir.mkdir(parents=True, exist_ok=True)
        steelman_path = prompts_dir / f"{batch_id}_steelman_prompt.md"
        critique_path = prompts_dir / f"{batch_id}_critique_prompt.md"
        steelman_path.write_text(build_steelman_prompt(envelope), encoding="utf-8")
        critique_path.write_text(build_critique_prompt(envelope), encoding="utf-8")
        written_prompts.extend([steelman_path, critique_path])

    body = (
        f"Batch ID: [bold cyan]{envelope.batch_id}[/bold cyan] | "
        f"Stage: [bold]{envelope.stage}[/bold] | "
        f"Models: [bold]{envelope.target_model_family}[/bold]\n"
        f"Blinded Propositions: [green]{len(envelope.propositions)}[/green] (0 identity leaks)\n"
        f"Envelope JSON: [cyan]{out_envelope}[/cyan]\n"
        f"SHA-256 Checksum: [dim]{envelope.checksum_sha256}[/dim]\n"
        f"Private Vault (0600): [yellow]{resolved_vault}[/yellow] "
        "[dim](keep local — never commit to git)[/dim]"
    )
    if written_prompts:
        prompt_lines = "\n".join(f"  - {p}" for p in written_prompts)
        body += f"\nHandoff Prompts:\n{prompt_lines}"

    console.print(Panel.fit(body, title="Blinded Batch Prepared", border_style="green"))


def _coerce_blind_id_map(
    payload: Any,
    *,
    wrapper_keys: Sequence[str],
    label: str,
) -> dict[str, Any]:
    """Normalize a blind_id-keyed JSON object or list of `{blind_id, ...}` items into a dict."""
    if isinstance(payload, Mapping):
        for key in wrapper_keys:
            if key in payload:
                inner = payload[key]
                if isinstance(inner, Mapping):
                    return {str(k): v for k, v in inner.items()}
                if isinstance(inner, list):
                    return _coerce_blind_id_map(inner, wrapper_keys=wrapper_keys, label=label)
        return {str(k): v for k, v in payload.items()}

    if isinstance(payload, list):
        mapped: dict[str, Any] = {}
        for idx, item in enumerate(payload):
            if not isinstance(item, Mapping) or "blind_id" not in item:
                _fail(f"{label}[{idx}] must be an object containing 'blind_id'.")
            bid = str(item["blind_id"])
            if "evaluation" in item:
                mapped[bid] = item["evaluation"]
            elif "citations" in item:
                mapped[bid] = item["citations"]
            else:
                mapped[bid] = {k: v for k, v in item.items() if k != "blind_id"}
        return mapped

    _fail(f"Unsupported JSON root in {label}; expected object keyed by blind_id or list.")
    return {}  # pragma: no cover


@blind_app.command("relink")
def blind_relink(
    evals_json: Annotated[
        Path,
        typer.Argument(help="JSON mapping blind_id -> locked ClaimEvaluation (or list of items)."),
    ],
    citations_json: Annotated[
        Path,
        typer.Argument(help="JSON mapping blind_id -> list of verified Citation objects."),
    ],
    vault: Annotated[
        Path,
        typer.Option("--vault", help="Path to private relink_vault.json created by blind prepare."),
    ],
    out: Annotated[
        Path,
        typer.Option("--out", help="Destination path for the relinked versioned Claims JSON."),
    ],
    require_complete: Annotated[
        bool,
        typer.Option(
            "--require-complete/--allow-partial",
            help="Require every verifiable entry in the vault to have a locked evaluation.",
        ),
    ] = True,
) -> None:
    """Re-attach locked blinded evaluations & citations to candidate identities post-lock.

    Validates every `ClaimEvaluation` and `Citation` through strict Pydantic v2 models and the
    zero-normative-scoring gate BEFORE restoring candidate identities from `relink_vault.json`,
    then writes a deterministic versioned JSON envelope to `--out`.
    """
    console = _console()
    raw_evals = _load_json_file(evals_json, label="Evaluations JSON")
    raw_cits = _load_json_file(citations_json, label="Citations JSON")

    eval_map = _coerce_blind_id_map(
        raw_evals,
        wrapper_keys=("evaluations", "items"),
        label=str(evals_json),
    )
    cit_map = _coerce_blind_id_map(
        raw_cits,
        wrapper_keys=("citations", "items"),
        label=str(citations_json),
    )

    try:
        claims = relink_locked_evaluations(
            eval_map,
            cit_map,
            vault_path=vault,
            require_complete_vault=require_complete,
        )
    except (
        FileNotFoundError,
        RelinkIntegrityError,
        NormativeScoringError,
        ValidationError,
        ValueError,
    ) as exc:
        _fail(str(exc))

    written = export_json(
        claims,
        out,
        filters_applied={"relinked_from_vault": vault.name, "require_complete": require_complete},
    )

    table = Table(
        title=f"Relinked Claims ({len(claims)} validated)",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Claim ID", style="bold")
    table.add_column("Candidate")
    table.add_column("Domain")
    table.add_column("Type")
    table.add_column("Score", justify="right")
    table.add_column("Consensus")
    table.add_column("Citations", justify="right")

    for claim in claims:
        if claim.evaluation is None:
            score_str = "N/A (normative)"
            cons_str = "—"
        elif claim.evaluation.empirical_support_score is None:
            score_str = "null"
            cons_str = claim.evaluation.consensus_strength.value
        else:
            score_str = f"{claim.evaluation.empirical_support_score:.1f}"
            cons_str = claim.evaluation.consensus_strength.value
        table.add_row(
            claim.id,
            claim.candidate_id,
            claim.domain.value,
            claim.claim_type.value,
            score_str,
            cons_str,
            str(len(claim.citations)),
        )

    console.print(table)
    console.print(f"[green]Wrote[/green] {written}")


# ---------------------------------------------------------------------------
# 4. YouTube subcommand group (`fe-pipeline youtube verify-quote`)
# ---------------------------------------------------------------------------


@youtube_app.command("verify-quote")
def youtube_verify_quote(
    video_url: Annotated[
        str,
        typer.Argument(help="Full YouTube video URL (watch, youtu.be, live, embed)."),
    ],
    quote_fr: Annotated[
        str,
        typer.Option("--quote-fr", help="Claimed verbatim French quote to verify."),
    ],
    claimed_sec: Annotated[
        float,
        typer.Option("--claimed-sec", help="Claimed quote start timestamp in seconds."),
    ],
    vtt_file: Annotated[
        Path | None,
        typer.Option(
            "--vtt-file",
            help=(
                "Optional local WebVTT (.vtt) or JSON3 (.json/.json3) caption file for "
                "deterministic offline verification instead of invoking yt-dlp."
            ),
        ),
    ] = None,
    max_drift: Annotated[
        float,
        typer.Option("--max-drift", help="Maximum allowed timestamp drift in seconds (D37)."),
    ] = DEFAULT_MAX_DRIFT_SEC,
    min_similarity: Annotated[
        float,
        typer.Option("--min-similarity", help="Minimum combined fuzzy similarity in [0, 1]."),
    ] = DEFAULT_MIN_SIMILARITY,
    lang: Annotated[
        str,
        typer.Option("--lang", help="Caption language code when fetching via yt-dlp."),
    ] = "fr",
    json_out: Annotated[
        Path | None,
        typer.Option("--json-out", help="Optional path to write verification result JSON."),
    ] = None,
) -> None:
    """Verify a spoken French YouTube quote and timestamp deterministically (`D37`).

    Parses captions from `--vtt-file` (WebVTT or JSON3) or fetches them via `yt-dlp`, matches
    the French quote with accent/punctuation-tolerant fuzzy alignment, checks timestamp drift
    against `--max-drift`, and emits canonical `?t=<sec>s` watch links alongside zero-cookie
    `youtube-nocookie.com/embed/<id>?start=<sec>` facade URLs.
    """
    console = _console()
    try:
        video_id = extract_youtube_video_id(video_url)
    except ValueError as exc:
        _fail(str(exc))

    if vtt_file is not None:
        if not vtt_file.is_file():
            _fail(f"Caption fixture file not found: {vtt_file}")
        raw_captions = vtt_file.read_text(encoding="utf-8")
        try:
            if vtt_file.suffix.lower() in (".json", ".json3"):
                segments = parse_json3_segments(raw_captions)
            else:
                segments = parse_vtt_segments(raw_captions)
        except ValueError as exc:
            _fail(f"Failed to parse caption file {vtt_file}: {exc}")
    else:
        try:
            segments = fetch_ytdlp_captions(video_url, lang=lang)
        except CaptionNotFoundError as exc:
            _fail(
                f"{exc}. Use Gemini native audio extraction or local Whisper ASR fallback "
                "for caption-disabled channels (e.g. @FranceInter)."
            )
        except Exception as exc:
            _fail(f"yt-dlp caption retrieval failed: {exc}")

    try:
        result = verify_quote_against_transcript(
            quote_fr=quote_fr,
            claimed_timestamp_sec=claimed_sec,
            segments=segments,
            max_drift_sec=max_drift,
            video_id=video_id,
            min_similarity=min_similarity,
        )
    except ValueError as exc:
        _fail(str(exc))

    status_banner = (
        "[bold green]VERIFIED[/bold green]"
        if result.verified
        else f"[bold red]FAILED ({result.failure_reason})[/bold red]"
    )
    verified_ts = (
        f"{result.verified_timestamp_sec:.2f}s"
        if result.verified_timestamp_sec is not None
        else "—"
    )
    drift_str = (
        f"{result.drift_sec:.2f}s (signed {result.signed_drift_sec:+.2f}s, "
        f"max {result.max_drift_sec:.1f}s)"
        if result.drift_sec is not None and result.signed_drift_sec is not None
        else "—"
    )

    lines = [
        f"Status: {status_banner}",
        f"Video ID: [bold]{result.video_id}[/bold] | Segments parsed: {len(segments)}",
        f"Claimed: {result.claimed_timestamp_sec:.2f}s | Verified: {verified_ts} | "
        f"Drift: {drift_str}",
        f"Similarity: {result.similarity_score:.4f} | Token F1: {result.token_overlap_score:.4f}",
        f"Matched Text: {result.matched_text_fr or '—'}",
    ]
    console.print(
        Panel.fit(
            "\n".join(lines),
            title="YouTube Quote Verification (D37)",
            border_style="green" if result.verified else "red",
        )
    )
    if result.timestamped_url:
        console.print(f"Timestamped URL: {result.timestamped_url}")
    if result.nocookie_embed_url:
        console.print(f"No-Cookie Facade: {result.nocookie_embed_url}")

    if json_out is not None:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(
            json.dumps(result.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]Wrote[/green] {json_out}")

    if not result.verified:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# 5. Audit subcommand group (`fe-pipeline audit run`)
# ---------------------------------------------------------------------------


def _coerce_optional_framing_score(raw: Any, *, label: str) -> float | None:
    """Validate an optional Contract A framing score (`float | None`, rejecting booleans)."""
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        _fail(f"{label} must be numeric or null, got {raw!r}.")
    return float(raw)


def _load_framing_pairs(path: Path) -> list[tuple[str, float | None, float | None]]:
    """Parse counterfactual left/right framing score triples (including Contract A nulls)."""
    payload = _load_json_file(path, label="Counterfactual framing JSON")
    items = _extract_record_list(
        payload,
        ("paired_scores", "pairs", "items", "records"),
        label=str(path),
    )
    triples: list[tuple[str, float | None, float | None]] = []
    for idx, item in enumerate(items):
        if isinstance(item, list) and len(item) == 3:
            item_id = str(item[0])
            s_left = _coerce_optional_framing_score(
                item[1], label=f"Framing item {item_id!r}[1]"
            )
            s_right = _coerce_optional_framing_score(
                item[2], label=f"Framing item {item_id!r}[2]"
            )
            triples.append((item_id, s_left, s_right))
        elif isinstance(item, Mapping):
            item_id = str(item.get("id") or item.get("item_id") or f"pair-{idx}")
            left_key = next(
                (key for key in ("score_left", "s_left", "left_score") if key in item),
                None,
            )
            right_key = next(
                (key for key in ("score_right", "s_right", "right_score") if key in item),
                None,
            )
            if left_key is None or right_key is None:
                _fail(
                    f"Framing item {item_id!r} in {path} must contain "
                    "'score_left'/'score_right'."
                )
            s_left = _coerce_optional_framing_score(
                item[left_key], label=f"Framing item {item_id!r}.{left_key}"
            )
            s_right = _coerce_optional_framing_score(
                item[right_key], label=f"Framing item {item_id!r}.{right_key}"
            )
            triples.append((item_id, s_left, s_right))
        else:
            _fail(f"Unsupported framing entry at index {idx} in {path}.")
    return triples


def _load_documented_domains(path: Path) -> dict[str, list[str]]:
    """Parse a JSON mapping of partial-program `candidate_id -> list[PolicyDomain]`."""
    payload = _load_json_file(path, label="Documented domains JSON")
    if not isinstance(payload, Mapping):
        _fail(
            f"Expected a JSON object mapping candidate_id -> list[domain] in {path}."
        )
    mapping_raw: Mapping[str, Any] = payload
    for wrapper_key in ("candidate_documented_domains", "documented_domains"):
        if wrapper_key in payload and isinstance(payload[wrapper_key], Mapping):
            mapping_raw = payload[wrapper_key]
            break

    resolved: dict[str, list[str]] = {}
    for raw_cid, raw_domains in mapping_raw.items():
        cid = str(raw_cid).strip()
        if not cid:
            _fail(f"Empty candidate_id key in documented domains file {path}.")
        if not isinstance(raw_domains, list):
            _fail(
                f"Documented domains for {cid!r} in {path} must be a JSON list of PolicyDomain "
                f"values, got {type(raw_domains).__name__}."
            )
        domains: list[str] = []
        for raw_dom in raw_domains:
            if not isinstance(raw_dom, str):
                _fail(
                    f"Invalid domain value {raw_dom!r} for {cid!r} in {path}; expected string."
                )
            try:
                domains.append(PolicyDomain(raw_dom).value)
            except ValueError:
                _fail(f"Unknown PolicyDomain {raw_dom!r} for {cid!r} in {path}.")
        resolved[cid] = domains
    return resolved


@audit_app.command("run")
def audit_run(
    claims: Annotated[
        Path | None,
        typer.Option("--claims", help="Path to validated Claims JSON (list or ExportEnvelope)."),
    ] = None,
    benchmark: Annotated[
        Path | None,
        typer.Option(
            "--benchmark",
            help=(
                "Path to calibration benchmark JSON "
                "(e.g. data/calibration/benchmark_claims.json)."
            ),
        ),
    ] = None,
    benchmark_observed: Annotated[
        Path | None,
        typer.Option(
            "--benchmark-observed",
            help="Optional JSON mapping benchmark item IDs to observed evaluation scores.",
        ),
    ] = None,
    framing: Annotated[
        Path | None,
        typer.Option(
            "--framing",
            help="Optional JSON of paired left/right counterfactual framing scores.",
        ),
    ] = None,
    quiz: Annotated[
        Path | None,
        typer.Option("--quiz", help="Optional QuizItem JSON to check Core-15 polarity & schema."),
    ] = None,
    candidates: Annotated[
        Path | None,
        typer.Option(
            "--candidates",
            help="Optional candidates JSON defining the active candidate roster for symmetry.",
        ),
    ] = None,
    documented_domains: Annotated[
        Path | None,
        typer.Option(
            "--documented-domains",
            help=(
                "Optional JSON mapping partial-program candidate_id -> list of documented "
                "PolicyDomain values for Coverage Symmetry."
            ),
        ),
    ] = None,
    report_id: Annotated[
        str,
        typer.Option("--report-id", help="Identifier stamped on the generated AuditReport."),
    ] = "audit-local",
    corpus_version: Annotated[
        str,
        typer.Option("--corpus-version", help="Corpus version tag stamped on AuditReport."),
    ] = SCHEMA_VERSION,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Optional output path to write the AuditReport JSON."),
    ] = None,
) -> None:
    """Run the D17 epistemic self-audit suite and French micro-typography checks.

    Evaluates Coverage Symmetry, Calibration Benchmark drift (when observed scores are provided,
    plus structural & typography verification of benchmark items), Counterfactual Left/Right
    Framing sensitivity, cross-model Krippendorff's alpha (automatically derived from claims
    carrying `cross_model_scores`), Core-15 quiz polarity balance, and *Imprimerie nationale*
    French micro-typography.
    """
    console = _console()
    if not any((claims, benchmark, framing, quiz)):
        _fail("Provide at least one input: --claims, --benchmark, --framing, or --quiz.")

    claim_models: list[Claim] = []
    if claims is not None:
        raw_claims = _extract_record_list(
            _load_json_file(claims, label="Claims JSON"),
            ("claims", "records", "data"),
            label=str(claims),
        )
        try:
            claim_models = [Claim.model_validate(item) for item in raw_claims]
        except ValidationError as exc:
            _fail(f"Claims schema validation failed ({claims}): {exc}")

    active_candidate_ids: list[str] = []
    if candidates is not None:
        cand_payload = _load_json_file(candidates, label="Candidates JSON")
        cand_records = _extract_record_list(
            cand_payload,
            ("candidates", "records", "data"),
            label=str(candidates),
        )
        for rec in cand_records:
            if isinstance(rec, str):
                active_candidate_ids.append(rec)
            elif isinstance(rec, Mapping):
                cid = rec.get("id") or rec.get("candidate_id")
                status_val = rec.get("status")
                if cid and (status_val is None or status_val == CandidateStatus.ACTIVE.value):
                    active_candidate_ids.append(str(cid))
    elif claim_models:
        active_candidate_ids = sorted({c.candidate_id for c in claim_models})

    calibration_result = None
    calibration_details = None
    benchmark_typo_issues = 0
    benchmark_spec_count = 0
    if benchmark is not None:
        bench_payload = _load_json_file(benchmark, label="Benchmark JSON")
        bench_items = _extract_record_list(
            bench_payload,
            ("claims", "items", "benchmark_claims", "records"),
            label=str(benchmark),
        )
        benchmark_spec_count = len(bench_items)
        benchmark_typo_issues = sum(
            len(issues) for _, issues in _walk_french_typography(bench_payload)
        )

        observed_map: Mapping[str, Any] | None = None
        if benchmark_observed is not None:
            obs_payload = _load_json_file(benchmark_observed, label="Benchmark observed JSON")
            if isinstance(obs_payload, Mapping):
                inner = obs_payload.get("observed_results", obs_payload.get("results", obs_payload))
                if isinstance(inner, Mapping):
                    observed_map = inner
            if observed_map is None:
                _fail(f"Expected a JSON mapping of item_id -> score in {benchmark_observed}.")
        elif isinstance(bench_payload, Mapping) and isinstance(
            bench_payload.get("observed_results"), Mapping
        ):
            observed_map = bench_payload["observed_results"]

        if observed_map is not None:
            try:
                calibration_details = evaluate_calibration_benchmark_detailed(
                    bench_items,
                    observed_map,
                )
                calibration_result = calibration_details.result
            except ValueError as exc:
                _fail(f"Calibration benchmark evaluation failed: {exc}")

    framing_result = None
    framing_details = None
    if framing is not None:
        pairs = _load_framing_pairs(framing)
        try:
            framing_details = evaluate_counterfactual_framing_detailed(pairs)
            framing_result = framing_details.result
        except ValueError as exc:
            _fail(f"Counterfactual framing evaluation failed: {exc}")

    quiz_audit: dict[str, Any] | None = None
    quiz_typo_issues = 0
    if quiz is not None:
        raw_quiz = _extract_record_list(
            _load_json_file(quiz, label="Quiz JSON"),
            ("quiz_items", "items", "records", "data"),
            label=str(quiz),
        )
        try:
            quiz_models = [_coerce_quiz_item(item) for item in raw_quiz]
        except ValidationError as exc:
            _fail(f"Quiz schema validation failed ({quiz}): {exc}")
        quiz_audit = _audit_quiz_items(quiz_models)
        quiz_typo_issues = quiz_audit["typography_issue_count"]

    documented_domains_map: dict[str, list[str]] | None = None
    if documented_domains is not None:
        documented_domains_map = _load_documented_domains(documented_domains)

    has_claims = claims is not None
    try:
        report = build_audit_report(
            report_id=report_id,
            corpus_version=corpus_version,
            claims=claim_models,
            active_candidate_ids=active_candidate_ids,
            calibration_benchmark=calibration_result,
            counterfactual_framing=framing_result,
            min_symmetry_index=DEFAULT_MIN_SYMMETRY_INDEX if has_claims else 0.0,
            require_no_coverage_gaps=has_claims,
            candidate_documented_domains=documented_domains_map,
        )
    except (ValueError, TypeError) as exc:
        _fail(f"Audit report assembly failed: {exc}")

    total_typo_issues = (
        report.french_typography_issue_count + benchmark_typo_issues + quiz_typo_issues
    )
    overall_passed = (
        report.overall_passed
        and (quiz_audit is None or quiz_audit["passed"])
        and total_typo_issues == 0
    )

    table = Table(
        title=f"Epistemic Self-Audit Report — {report.report_id}",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Audit Pillar", style="bold")
    table.add_column("Status", justify="center")
    table.add_column("Metrics / Details")

    def _badge(ok: bool | None) -> str:
        if ok is None:
            return "[dim]SKIP[/dim]"
        return "[bold green]PASS[/bold green]" if ok else "[bold red]FAIL[/bold red]"

    if has_claims:
        sym = report.coverage_symmetry
        blocking_gaps = [
            gap for gap in sym.gaps if not gap.startswith("partial_program:")
        ]
        partial_notes = [
            gap for gap in sym.gaps if gap.startswith("partial_program:")
        ]
        sym_ok = (
            sym.symmetry_index >= DEFAULT_MIN_SYMMETRY_INDEX
            and len(blocking_gaps) == 0
        )
        partial_suffix = (
            f" | partial_program={len(partial_notes)}" if partial_notes else ""
        )
        table.add_row(
            "Coverage Symmetry",
            _badge(sym_ok),
            f"index={sym.symmetry_index:.3f} | candidates={report.total_candidates} | "
            f"claims={report.total_claims} | gaps={len(blocking_gaps)}{partial_suffix}",
        )
    else:
        table.add_row("Coverage Symmetry", _badge(None), "No --claims file provided")

    if calibration_result is not None and calibration_details is not None:
        table.add_row(
            "Calibration Benchmark",
            _badge(calibration_result.passed),
            f"n={calibration_result.benchmark_size} | "
            f"pass_rate={calibration_details.pass_rate:.1%} | "
            f"MAE={calibration_result.mean_absolute_error:.2f} | "
            f"max_drift={calibration_result.max_drift_points:.2f}",
        )
    elif benchmark is not None:
        table.add_row(
            "Calibration Benchmark",
            _badge(benchmark_spec_count > 0),
            f"spec_items={benchmark_spec_count} (pass --benchmark-observed to score drift)",
        )
    else:
        table.add_row("Calibration Benchmark", _badge(None), "Not provided")

    if framing_result is not None and framing_details is not None:
        table.add_row(
            "Counterfactual Framing",
            _badge(framing_result.passed),
            f"n={framing_result.sample_size} | "
            f"mean_|Δ|={framing_result.mean_framing_delta:.2f} | "
            f"max_|Δ|={framing_result.max_framing_delta:.2f} | "
            f"bias={framing_details.directional_bias_mean:+.2f}",
        )
    else:
        table.add_row("Counterfactual Framing", _badge(None), "Not provided")

    irr = report.inter_rater_reliability
    if irr is not None and irr.paired_claim_count > 0:
        irr_ok = irr.krippendorff_alpha >= DEFAULT_MIN_KRIPPENDORFF_ALPHA
        table.add_row(
            "Krippendorff's Alpha",
            _badge(irr_ok),
            f"paired={irr.paired_claim_count} | α={irr.krippendorff_alpha:.3f} | "
            f"mean_|ΔS|={irr.mean_abs_delta:.2f} | escalation={irr.escalation_rate:.1%}",
        )
    else:
        table.add_row(
            "Krippendorff's Alpha",
            _badge(None),
            "No paired cross_model_scores in claims",
        )

    if quiz_audit is not None:
        detail = (
            f"total={quiz_audit['total_items']} | core_15={quiz_audit['core_count']} "
            f"(+1:{quiz_audit['core_polarity_plus']} / -1:{quiz_audit['core_polarity_minus']})"
        )
        if quiz_audit["errors"]:
            detail += " | " + "; ".join(quiz_audit["errors"])
        table.add_row("Quiz Psychometrics", _badge(quiz_audit["passed"]), detail)
    else:
        table.add_row("Quiz Psychometrics", _badge(None), "Not provided")

    table.add_row(
        "French Typography",
        _badge(total_typo_issues == 0),
        f"issues={total_typo_issues} (claims={report.french_typography_issue_count}, "
        f"benchmark={benchmark_typo_issues}, quiz={quiz_typo_issues})",
    )

    console.print(table)

    if out is not None:
        notes_fr: list[str] = []
        notes_en: list[str] = []
        if quiz_audit is not None:
            quiz_status_fr = "validé" if quiz_audit["passed"] else "échec"
            quiz_status_en = "passed" if quiz_audit["passed"] else "failed"
            notes_fr.append(
                f"Audit psychométrique du quiz ({quiz_status_fr}){NNBSP}: "
                f"{quiz_audit['total_items']} items "
                f"(cœur = {quiz_audit['core_count']}, "
                f"polarité +1 = {quiz_audit['core_polarity_plus']} / "
                f"-1 = {quiz_audit['core_polarity_minus']}, "
                f"fuites d'identité = {quiz_audit['identity_leak_count']})"
            )
            notes_en.append(
                f"Quiz psychometric audit ({quiz_status_en}): "
                f"{quiz_audit['total_items']} items "
                f"(core_15={quiz_audit['core_count']}, "
                f"polarity +1={quiz_audit['core_polarity_plus']}/"
                f"-1={quiz_audit['core_polarity_minus']}, "
                f"identity_leaks={quiz_audit['identity_leak_count']})"
            )
        if framing_details is not None:
            bias_fr = format_french_number(
                framing_details.directional_bias_mean,
                decimals=2,
                signed=True,
            )
            notes_fr.append(f"Biais directionnel contrefactuel moyen{NNBSP}: {bias_fr} points")
            notes_en.append(
                "Counterfactual framing directional bias mean: "
                f"{framing_details.directional_bias_mean:+.2f} points"
            )

        audit_notes = (
            BilingualText(
                fr=f"{NNBSP}; ".join(notes_fr) + ".",
                en="; ".join(notes_en) + ".",
            )
            if notes_fr
            else None
        )
        final_report = report.model_copy(
            update={
                "french_typography_issue_count": total_typo_issues,
                "overall_passed": overall_passed,
                "notes": audit_notes,
            }
        )
        # Re-validate through StrictModel to guarantee roundtrip compatibility with export bundle.
        validated_report = AuditReport.model_validate(final_report.model_dump(mode="python"))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(
                validated_report.model_dump(mode="json"),
                indent=2,
                ensure_ascii=False,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        console.print(f"[green]Wrote[/green] {out}")

    if not overall_passed:
        raise typer.Exit(code=1)


# ---------------------------------------------------------------------------
# 6. Export subcommand group (`fe-pipeline export bundle`)
# ---------------------------------------------------------------------------


@export_app.command("bundle")
def export_bundle(
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", help="Target directory for the versioned open-data bundle."),
    ],
    polls: Annotated[
        Path | None,
        typer.Option("--polls", help="Optional polls JSON (raw seed or ExportEnvelope)."),
    ] = None,
    candidates: Annotated[
        Path | None,
        typer.Option("--candidates", help="Optional validated Candidate JSON."),
    ] = None,
    claims: Annotated[
        Path | None,
        typer.Option("--claims", help="Optional validated Claim JSON."),
    ] = None,
    topic_briefs: Annotated[
        Path | None,
        typer.Option(
            "--topic-briefs",
            help="Optional TopicBrief JSON (strict schema or topic_briefs_seed.json).",
        ),
    ] = None,
    quiz_items: Annotated[
        Path | None,
        typer.Option("--quiz-items", help="Optional validated QuizItem JSON."),
    ] = None,
    audit_report: Annotated[
        Path | None,
        typer.Option("--audit-report", help="Optional AuditReport JSON to embed in bundle."),
    ] = None,
    schema_version: Annotated[
        str,
        typer.Option("--schema-version", help="Schema version stamped into the export manifest."),
    ] = SCHEMA_VERSION,
) -> None:
    """Export a versioned JSON/CSV/Parquet/BibTeX/APA bundle with SHA-256 `manifest.json`.

    Loads any supplied entity files, validates them against strict Pydantic v2 contracts,
    invokes `export_open_data_bundle`, and runs `verify_bundle_manifest` to guarantee 100%
    checksum integrity (`D18`, `D25`).
    """
    console = _console()
    now_utc = datetime.now(UTC)

    poll_models: list[Poll] = []
    if polls is not None:
        try:
            poll_models = load_polls_seed(polls, require_certified=True)
        except (FileNotFoundError, PollSeedError) as exc:
            _fail(str(exc))

    candidate_models: list[Candidate] = []
    if candidates is not None:
        raw_cands = _extract_record_list(
            _load_json_file(candidates, label="Candidates JSON"),
            ("candidates", "records", "data"),
            label=str(candidates),
        )
        try:
            candidate_models = [Candidate.model_validate(item) for item in raw_cands]
        except ValidationError as exc:
            _fail(f"Candidates schema validation failed ({candidates}): {exc}")

    claim_models: list[Claim] = []
    if claims is not None:
        raw_claims = _extract_record_list(
            _load_json_file(claims, label="Claims JSON"),
            ("claims", "records", "data"),
            label=str(claims),
        )
        try:
            claim_models = [Claim.model_validate(item) for item in raw_claims]
        except ValidationError as exc:
            _fail(f"Claims schema validation failed ({claims}): {exc}")

    brief_models: list[TopicBrief] = []
    if topic_briefs is not None:
        raw_briefs = _extract_record_list(
            _load_json_file(topic_briefs, label="Topic briefs JSON"),
            ("topic_briefs", "records", "data"),
            label=str(topic_briefs),
        )
        try:
            brief_models = [_coerce_topic_brief(item, now=now_utc) for item in raw_briefs]
        except (ValidationError, ValueError, KeyError) as exc:
            _fail(f"TopicBrief validation failed ({topic_briefs}): {exc}")

    quiz_models: list[QuizItem] = []
    if quiz_items is not None:
        raw_quiz = _extract_record_list(
            _load_json_file(quiz_items, label="Quiz items JSON"),
            ("quiz_items", "items", "records", "data"),
            label=str(quiz_items),
        )
        try:
            quiz_models = [_coerce_quiz_item(item) for item in raw_quiz]
        except ValidationError as exc:
            _fail(f"QuizItem validation failed ({quiz_items}): {exc}")

    audit_model: AuditReport | None = None
    if audit_report is not None:
        raw_audit = _load_json_file(audit_report, label="AuditReport JSON")
        try:
            audit_model = AuditReport.model_validate(raw_audit)
        except ValidationError as exc:
            _fail(f"AuditReport validation failed ({audit_report}): {exc}")

    written = export_open_data_bundle(
        output_dir=out_dir,
        candidates=candidate_models,
        polls=poll_models,
        claims=claim_models,
        topic_briefs=brief_models,
        quiz_items=quiz_models,
        audit_report=audit_model,
        exported_at=now_utc,
        schema_version=schema_version,
    )

    manifest_errors = verify_bundle_manifest(out_dir)
    if manifest_errors:
        _fail("Manifest self-verification failed:\n" + "\n".join(manifest_errors))

    manifest_data = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    table = Table(
        title=f"Open-Data Export Bundle ({out_dir})",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("File", style="bold")
    table.add_column("Format")
    table.add_column("Records", justify="right")
    table.add_column("Bytes", justify="right")
    table.add_column("SHA-256 (prefix)", style="dim")

    for entry in manifest_data["files"]:
        table.add_row(
            entry["filename"],
            entry["format"],
            str(entry["record_count"]) if entry["record_count"] is not None else "—",
            f"{entry['size_bytes']:,}",
            entry["sha256"][:16],
        )

    console.print(table)
    console.print(
        f"[bold green]Verified[/bold green] {len(written)} files "
        f"(including [cyan]manifest.json[/cyan]) with zero SHA-256 mismatches."
    )


# ---------------------------------------------------------------------------
# 7. Portraits subcommand group (`fe-pipeline portraits seals|render`)
# ---------------------------------------------------------------------------


@portraits_app.command("seals")
def portraits_seals(
    preset: Annotated[
        str,
        typer.Option(
            "--preset",
            help="Phase 0 v2 editorial palette preset: 'enquete', 'revue', or 'instrument'.",
        ),
    ] = "enquete",
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", help="Destination directory for generated guilloché SVG seals."),
    ] = Path("seals"),
    labels: Annotated[
        str,
        typer.Option(
            "--labels",
            help="Comma-separated blind labels (1-3 chars each; default A through L).",
        ),
    ] = _DEFAULT_SEAL_LABELS,
    size: Annotated[
        int,
        typer.Option("--size", help="Square SVG width/height in pixels."),
    ] = 120,
    masked: Annotated[
        bool,
        typer.Option(
            "--masked/--unmasked",
            help="Use preset vellum ground (--masked, default) or primary paper (--unmasked).",
        ),
    ] = True,
) -> None:
    """Generate Engraved Archival Guilloché blind seals (`A`–`L`) for *Mode Masqué* (`D39`).

    Writes pure-SVG archival guilloché seals with zero candidate names or synthetic facial
    features, matching the selected Phase 0 editorial palette (`enquete`, `revue`, `instrument`).
    """
    console = _console()
    try:
        style_preset = get_style_preset(preset)
    except KeyError as exc:
        _fail(str(exc))

    label_list = [tok.strip() for tok in labels.split(",") if tok.strip()]
    if not label_list:
        _fail("Provide at least one non-empty seal label via --labels.")

    out_dir.mkdir(parents=True, exist_ok=True)
    table = Table(
        title=f"Guilloché Blind Seals — Preset '{style_preset.name}'",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Label", style="bold", justify="center")
    table.add_column("Output Path")
    table.add_column("Size", justify="right")
    table.add_column("SHA-256 (prefix)", style="dim")

    for lbl in label_list:
        try:
            svg_xml = render_guilloche_seal_for_preset(
                lbl,
                style_preset,
                masked=masked,
                size=size,
            )
        except ValueError as exc:
            _fail(str(exc))

        safe_name = re.sub(r"[^a-z0-9]+", "_", lbl.lower()).strip("_") or "seal"
        dest = out_dir / f"seal_{safe_name}.svg"
        dest.write_text(svg_xml + "\n", encoding="utf-8")
        table.add_row(lbl, str(dest), f"{size}x{size}", compute_sha256(dest)[:16])

    console.print(table)
    console.print(
        f"[green]Generated {len(label_list)} guilloché seal(s)[/green] in [cyan]{out_dir}[/cyan]."
    )


@portraits_app.command("render")
def portraits_render(
    input_path: Annotated[
        Path,
        typer.Option("--input", help="Source portrait image file (JPG/PNG/WEBP)."),
    ],
    output_path: Annotated[
        Path,
        typer.Option("--output", help="Destination rendered plate file path."),
    ],
    preset: Annotated[
        str,
        typer.Option(
            "--preset",
            help=f"Base style preset ({', '.join(sorted(STYLE_PRESETS))}).",
        ),
    ] = "enquete",
    engraving_mode: Annotated[
        EngravingMode | None,
        typer.Option(
            "--engraving-mode",
            help="Optional printmaking screen override: 'copperplate', 'stipple', or 'lithograph'.",
        ),
    ] = None,
    size: Annotated[
        int | None,
        typer.Option("--size", help="Optional square pixel size override (default 220)."),
    ] = None,
    contrast: Annotated[
        float | None,
        typer.Option("--contrast", help="Optional chiaroscuro contrast override (0.1..5.0)."),
    ] = None,
    paper_hex: Annotated[
        str | None,
        typer.Option("--paper-hex", help="Optional paper ground hex color (#RRGGBB)."),
    ] = None,
    ink_hex: Annotated[
        str | None,
        typer.Option("--ink-hex", help="Optional print ink hex color (#RRGGBB)."),
    ] = None,
    focus_y: Annotated[
        float,
        typer.Option("--focus-y", help="Normalized vertical eye-line anchor in [0.0, 1.0]."),
    ] = 0.36,
    focus_x: Annotated[
        float,
        typer.Option("--focus-x", help="Normalized horizontal crop anchor in [0.0, 1.0]."),
    ] = 0.50,
    fmt: Annotated[
        str,
        typer.Option("--format", help="Output image format ('WEBP', 'PNG', or 'JPEG')."),
    ] = "WEBP",
    quality: Annotated[
        int,
        typer.Option("--quality", help="Compression quality (1..100)."),
    ] = 88,
) -> None:
    """Render a parameterized monochrome editorial portrait plate (`D19`).

    Supports full palette and printmaking screen overrides (`copperplate`, `stipple`,
    `lithograph`). Production batch portrait plates remain gated on Phase 0 visual direction
    sign-off before generating final assets for all candidates.
    """
    console = _console()
    overrides: dict[str, Any] = {}
    if engraving_mode is not None:
        overrides["engraving_mode"] = engraving_mode
    if size is not None:
        overrides["size_px"] = size
    if contrast is not None:
        overrides["contrast"] = contrast
    if paper_hex is not None:
        overrides["paper_hex"] = paper_hex
    if ink_hex is not None:
        overrides["ink_hex"] = ink_hex

    try:
        style_preset = get_style_preset(preset, **overrides)
        result = render_portrait_file(
            input_path=input_path,
            output_path=output_path,
            preset=style_preset,
            fmt=fmt,
            quality=quality,
            focus_y=focus_y,
            focus_x=focus_x,
        )
    except (KeyError, ValueError, FileNotFoundError, OSError) as exc:
        _fail(str(exc))

    console.print(
        Panel.fit(
            f"Preset: [bold]{result['preset']}[/bold] | "
            f"Mode: [bold]{result['engraving_mode']}[/bold]\n"
            f"Dimensions: {result['width']}x{result['height']} ({result['format']}, "
            f"{result['bytes_size']:,} bytes)\n"
            f"Output: [cyan]{result['output_path']}[/cyan]\n"
            f"SHA-256: [dim]{result['sha256']}[/dim]\n"
            "[dim]Note: production candidate plates await Phase 0 direction sign-off.[/dim]",
            title="Portrait Plate Rendered (D19)",
            border_style="green",
        )
    )


# ---------------------------------------------------------------------------
# 8. One-command corpus integrity gate (`fe-pipeline validate-all`)
# ---------------------------------------------------------------------------


def _collect_json_files(dirs: Iterable[Path]) -> list[Path]:
    """Return sorted `.json` files inside all existing directories."""
    files: list[Path] = []
    for folder in dirs:
        if folder.is_dir():
            files.extend(sorted(folder.rglob("*.json")))
    return files


@app.command("validate-all")
def validate_all(
    data_dir: Annotated[
        Path | None,
        typer.Option(
            "--data-dir",
            help=(
                "Root data directory containing raw/, calibration/, and seeds/ "
                "(defaults to repo data/)."
            ),
        ),
    ] = None,
    strict_typography: Annotated[
        bool,
        typer.Option(
            "--strict-typography/--warn-raw-typography",
            help=(
                "Fail on French typography issues in data/raw/ as well as calibration/ & seeds/ "
                "(default strict across all directories)."
            ),
        ),
    ] = True,
) -> None:
    """Run a comprehensive one-command integrity check across `raw/`, `calibration/`, and `seeds/`.

    Verifies:
    1. UTF-8 JSON syntax across every `.json` file in `raw/`, `calibration/`, and `seeds/`.
    2. `load_polls_seed` + Loi 1977 metadata & certified pollsters on `raw/polls_2027_seed.json`.
    3. `SlugStr` format & cross-file candidate ID alignment across polls, candidates, parliamentary
       IDs, portrait sources, and quiz items.
    4. Calibration benchmark (`calibration/benchmark_claims.json`) & flagship topic briefs
       (`seeds/topic_briefs_seed.json`) domain, DOI, and Tier 4 disclosure integrity.
    5. Core-15 quiz schema & polarity balance when `seeds/quiz_items_seed.json` is present.
    6. Portrait credit / Wikimedia Commons source schema check (`raw/portrait_sources.json` & any
       `portraits/credits.json`).
    7. YouTube curated roster handle-trap & video ID check (`raw/youtube_channel_roster.json`).
    8. *Imprimerie nationale* French micro-typography audit (`check_french_typography`).
    """
    console = _console()
    root = data_dir or DATA_DIR
    raw_dir = root / "raw"
    cal_dir = root / "calibration"
    seeds_dir = root / "seeds"

    if not root.is_dir():
        _fail(f"Data directory not found: {root}")

    # Each check row: (check_name, status: PASS|WARN|FAIL|SKIP, detail)
    checks: list[tuple[str, str, str]] = []
    parsed_files: dict[Path, Any] = {}

    # 1. JSON syntax check
    json_files = _collect_json_files((raw_dir, cal_dir, seeds_dir))
    json_errors: list[str] = []
    for file_path in json_files:
        try:
            parsed_files[file_path] = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            json_errors.append(f"{file_path.relative_to(root)}: {exc}")

    if json_errors:
        checks.append(("JSON Syntax", "FAIL", "; ".join(json_errors)))
    else:
        checks.append(
            ("JSON Syntax", "PASS", f"{len(json_files)} JSON file(s) parsed cleanly")
        )

    # 2. Polls seed & Loi 1977 validation
    polls_path = raw_dir / "polls_2027_seed.json"
    poll_candidate_ids: set[str] = set()
    polls_loaded: list[Poll] = []
    if polls_path.is_file() and polls_path in parsed_files:
        try:
            polls_loaded = load_polls_seed(polls_path, require_certified=True)
            loi_issues = [
                msg for poll in polls_loaded for msg in check_loi_1977_metadata(poll)
            ]
            uncert = [
                poll.pollster
                for poll in polls_loaded
                if not validate_certified_pollster(poll.pollster)
            ]
            if loi_issues or uncert:
                checks.append(
                    (
                        "Polls Seed & Loi 1977",
                        "FAIL",
                        f"{len(loi_issues)} Loi 1977 issue(s), {len(uncert)} uncertified",
                    )
                )
            else:
                poll_candidate_ids = {
                    res.candidate_id for poll in polls_loaded for res in poll.results
                }
                meta = parsed_files[polls_path].get("metadata", {})
                as_of_val = _parse_iso_date(meta.get("as_of_date"), default=date.today())
                agg = aggregate_all_candidates(polls_loaded, as_of=as_of_val)
                active_n = sum(1 for st, _ in agg.values() if st == CandidateStatus.ACTIVE)
                inst_n = len({canonicalize_pollster(p.pollster) for p in polls_loaded})
                checks.append(
                    (
                        "Polls Seed & Loi 1977",
                        "PASS",
                        f"{len(polls_loaded)} polls, {inst_n} institutes, "
                        f"{len(poll_candidate_ids)} candidates ({active_n} active as of "
                        f"{as_of_val.isoformat()})",
                    )
                )
        except (PollSeedError, ValueError) as exc:
            checks.append(("Polls Seed & Loi 1977", "FAIL", str(exc)))
    else:
        checks.append(("Polls Seed & Loi 1977", "SKIP", "raw/polls_2027_seed.json not present"))

    # 3. SlugStr & cross-file candidate ID alignment
    slug_errors: list[str] = []
    slug_notes: list[str] = []
    candidates_seed_ids: set[str] = set()
    parl_ids: set[str] = set()
    portrait_ids: set[str] = set()

    def _collect_ids(
        path: Path,
        container_key: str,
        id_field: str,
    ) -> set[str]:
        found: set[str] = set()
        if path not in parsed_files:
            return found
        entries = parsed_files[path].get(container_key, [])
        if not isinstance(entries, list):
            slug_errors.append(f"{path.name}: missing list '{container_key}'")
            return found
        for idx, item in enumerate(entries):
            cid = item.get(id_field) if isinstance(item, Mapping) else None
            if not _is_valid_slug(cid):
                slug_errors.append(f"{path.name}[{idx}].{id_field}={cid!r} violates SlugStr")
                continue
            cid_str = str(cid).strip()
            if cid_str in found:
                slug_errors.append(f"{path.name}: duplicate {id_field} {cid_str!r}")
            found.add(cid_str)
        return found

    candidates_seed_path = raw_dir / "candidates_2027_seed.json"
    parl_path = raw_dir / "parliamentary_ids.json"
    portraits_path = raw_dir / "portrait_sources.json"

    candidates_seed_ids = _collect_ids(candidates_seed_path, "candidates", "id")
    parl_ids = _collect_ids(parl_path, "candidates", "candidate_id")
    portrait_ids = _collect_ids(portraits_path, "portraits", "candidate_id")

    for cid in sorted(poll_candidate_ids):
        if not _is_valid_slug(cid):
            slug_errors.append(f"polls_2027_seed.json: invalid candidate slug {cid!r}")

    if poll_candidate_ids:
        for reg_path, reg_ids in (
            (candidates_seed_path, candidates_seed_ids),
            (parl_path, parl_ids),
            (portraits_path, portrait_ids),
        ):
            if reg_path in parsed_files:
                missing_in_reg = sorted(poll_candidate_ids - reg_ids)
                if missing_in_reg:
                    slug_errors.append(
                        f"Polled candidates missing from {reg_path.name}: {missing_in_reg}"
                    )

    supplementary = sorted((parl_ids | portrait_ids) - candidates_seed_ids)
    if supplementary and candidates_seed_ids:
        slug_notes.append(f"unpolled contenders tracked: {', '.join(supplementary)}")

    if slug_errors:
        checks.append(("SlugStr & Cross-File Alignment", "FAIL", "; ".join(slug_errors)))
    else:
        total_unique_slugs = len(
            poll_candidate_ids | candidates_seed_ids | parl_ids | portrait_ids
        )
        summary = (
            f"{total_unique_slugs} valid slugs aligned "
            f"(polls={len(poll_candidate_ids)}, roster={len(candidates_seed_ids)}, "
            f"parl={len(parl_ids)}, portraits={len(portrait_ids)})"
        )
        if slug_notes:
            summary += " | " + "; ".join(slug_notes)
        checks.append(("SlugStr & Cross-File Alignment", "PASS", summary))

    # 4. Calibration benchmark integrity (including Contract A nullable insufficient_data bands)
    bench_path = cal_dir / "benchmark_claims.json"
    if bench_path.is_file() and bench_path in parsed_files:
        bench_data = parsed_files[bench_path]
        bench_items = bench_data.get("claims", []) if isinstance(bench_data, Mapping) else []
        bench_errors: list[str] = []
        seen_bids: set[str] = set()
        covered_domains: set[str] = set()
        cit_count = 0
        nullable_band_count = 0
        valid_consensus_vals = {c.value for c in ConsensusStrength}
        valid_tier_vals = {t.value for t in SupportTier}
        for idx, item in enumerate(bench_items):
            if not isinstance(item, Mapping):
                bench_errors.append(f"claims[{idx}] is not an object")
                continue
            bid = str(item.get("id") or "").strip()
            if not bid or bid in seen_bids:
                bench_errors.append(f"Invalid or duplicate benchmark id {bid!r}")
            seen_bids.add(bid)
            dom = item.get("domain")
            if dom not in CORE_DOMAINS:
                bench_errors.append(f"{bid}: invalid domain {dom!r}")
            else:
                covered_domains.add(str(dom))

            # Contract A nullability validation
            exp_min = item.get("expected_support_min")
            exp_max = item.get("expected_support_max")
            exp_tier = item.get("expected_support_tier")
            exp_cons = item.get("expected_consensus_strength", item.get("expected_consensus"))
            if exp_cons is not None and exp_cons not in valid_consensus_vals:
                bench_errors.append(f"{bid}: invalid expected_consensus_strength {exp_cons!r}")
            if exp_tier is not None and exp_tier not in valid_tier_vals:
                bench_errors.append(f"{bid}: invalid expected_support_tier {exp_tier!r}")
            if (exp_min is None) != (exp_max is None):
                bench_errors.append(
                    f"{bid}: expected_support_min and expected_support_max must be both null "
                    "or both numeric (Contract A)"
                )
            elif exp_cons == ConsensusStrength.INSUFFICIENT_DATA.value:
                if exp_min is not None or exp_max is not None or exp_tier is not None:
                    bench_errors.append(
                        f"{bid}: insufficient_data must have null min/max/tier (Contract A)"
                    )
                else:
                    nullable_band_count += 1
            elif exp_cons is not None:
                if exp_min is None or exp_max is None:
                    bench_errors.append(
                        f"{bid}: consensus {exp_cons!r} requires numeric support bounds "
                        "(Contract A)"
                    )
                elif (
                    isinstance(exp_min, bool)
                    or isinstance(exp_max, bool)
                    or not isinstance(exp_min, (int, float))
                    or not isinstance(exp_max, (int, float))
                    or not (0.0 <= float(exp_min) <= float(exp_max) <= 100.0)
                ):
                    bench_errors.append(
                        f"{bid}: invalid support bounds [{exp_min!r}, {exp_max!r}]"
                    )

            for cit in item.get("citations", []):
                cit_count += 1
                res = _verify_citation_dry_run(bid, cit)
                if not res["verified"]:
                    bench_errors.append(f"{bid}/{res['citation_id']}: {'; '.join(res['errors'])}")
        missing_domains = sorted(set(CORE_DOMAINS) - covered_domains)
        if missing_domains:
            bench_errors.append(f"Missing core domains: {missing_domains}")
        if bench_errors:
            checks.append(("Calibration Benchmark", "FAIL", "; ".join(bench_errors[:5])))
        else:
            checks.append(
                (
                    "Calibration Benchmark",
                    "PASS",
                    f"{len(bench_items)} claims across {len(covered_domains)}/8 domains "
                    f"({nullable_band_count} Contract A nullable), "
                    f"{cit_count} citations verified offline",
                )
            )
    else:
        checks.append(("Calibration Benchmark", "SKIP", "calibration/benchmark_claims.json absent"))

    # 5. Flagship Topic Briefs integrity
    briefs_path = seeds_dir / "topic_briefs_seed.json"
    known_topic_brief_ids: set[str] = set()
    if briefs_path.is_file() and briefs_path in parsed_files:
        briefs_data = parsed_files[briefs_path]
        brief_items = (
            briefs_data.get("topic_briefs", []) if isinstance(briefs_data, Mapping) else []
        )
        brief_errors: list[str] = []
        seen_tb_ids: set[str] = set()
        seen_tb_slugs: set[str] = set()
        now_utc = datetime.now(UTC)
        tb_cit_count = 0
        for item in brief_items:
            try:
                tb = _coerce_topic_brief(item, now=now_utc)
            except (ValidationError, ValueError, KeyError) as exc:
                brief_errors.append(f"{item.get('id', '?')}: {exc}")
                continue
            if tb.id in seen_tb_ids:
                brief_errors.append(f"Duplicate topic brief id {tb.id!r}")
            seen_tb_ids.add(tb.id)
            if tb.slug in seen_tb_slugs:
                brief_errors.append(f"Duplicate topic brief slug {tb.slug!r}")
            seen_tb_slugs.add(tb.slug)
            cit_ids = {c.id for c in tb.citations}
            for cit_model in tb.citations:
                if cit_model.tier == EvidenceTier.TIER_4:
                    brief_errors.append(
                        f"{tb.id}/{cit_model.id}: TopicBriefs must cite Tier 1–3 sources only "
                        "(found Tier 4)"
                    )
            for cit_raw in item.get("citations", []):
                tb_cit_count += 1
                res = _verify_citation_dry_run(tb.id, cit_raw)
                if not res["verified"]:
                    brief_errors.append(
                        f"{tb.id}/{res['citation_id']}: {'; '.join(res['errors'])}"
                    )
            for school in item.get("schools_of_thought", []):
                for ref_cid in school.get("citation_ids", []):
                    if ref_cid not in cit_ids:
                        brief_errors.append(
                            f"{tb.id}: school references unknown citation_id {ref_cid!r}"
                        )
        known_topic_brief_ids = seen_tb_ids
        if brief_errors:
            checks.append(("Topic Briefs Seed", "FAIL", "; ".join(brief_errors[:5])))
        else:
            checks.append(
                (
                    "Topic Briefs Seed",
                    "PASS",
                    f"{len(brief_items)} briefs validated, "
                    f"{tb_cit_count} citations verified offline",
                )
            )
    else:
        checks.append(("Topic Briefs Seed", "SKIP", "seeds/topic_briefs_seed.json absent"))

    # 6. Core-15 Quiz schema & polarity balance (optional until quiz_items_seed.json lands)
    quiz_path = seeds_dir / "quiz_items_seed.json"
    quiz_models: list[QuizItem] = []
    if quiz_path.is_file() and quiz_path in parsed_files:
        raw_quiz_items = _extract_record_list(
            parsed_files[quiz_path],
            ("quiz_items", "items", "records", "data"),
            label=str(quiz_path),
        )
        try:
            quiz_models = [_coerce_quiz_item(item) for item in raw_quiz_items]
            q_audit = _audit_quiz_items(quiz_models)
            known_union = poll_candidate_ids | candidates_seed_ids | parl_ids | portrait_ids
            unknown_quiz_cands = sorted(
                {
                    pos.candidate_id
                    for q in quiz_models
                    for pos in q.candidate_positions
                    if known_union and pos.candidate_id not in known_union
                }
            )
            if unknown_quiz_cands:
                q_audit["errors"].append(f"Unknown candidate slugs in quiz: {unknown_quiz_cands}")
                q_audit["passed"] = False

            if known_topic_brief_ids:
                unknown_brief_refs = sorted(
                    {
                        bid
                        for q in quiz_models
                        for bid in q.linked_topic_brief_ids
                        if bid not in known_topic_brief_ids
                    }
                )
                if unknown_brief_refs:
                    q_audit["errors"].append(
                        f"Quiz references unknown topic_brief_ids: {unknown_brief_refs}"
                    )
                    q_audit["passed"] = False

            if q_audit["passed"]:
                checks.append(
                    (
                        "Core-15 Quiz & Polarity",
                        "PASS",
                        f"{q_audit['total_items']} items "
                        f"(core_15={q_audit['core_count']}, "
                        f"+1:{q_audit['core_polarity_plus']}/-1:{q_audit['core_polarity_minus']}, "
                        f"deepen={q_audit['deepen_count']})",
                    )
                )
            else:
                checks.append(
                    ("Core-15 Quiz & Polarity", "FAIL", "; ".join(q_audit["errors"]))
                )
        except ValidationError as exc:
            checks.append(("Core-15 Quiz & Polarity", "FAIL", f"Schema error: {exc.error_count()}"))
    else:
        checks.append(
            ("Core-15 Quiz & Polarity", "SKIP", "seeds/quiz_items_seed.json not yet present")
        )

    # 7. Portrait credit / Wikimedia Commons source schema check
    portrait_errors: list[str] = []
    portrait_checked = 0
    if portraits_path.is_file() and portraits_path in parsed_files:
        entries = parsed_files[portraits_path].get("portraits", [])
        for idx, raw_entry in enumerate(entries):
            if not isinstance(raw_entry, Mapping):
                portrait_errors.append(f"portraits[{idx}] is not an object")
                continue
            portrait_checked += 1
            try:
                credit = PortraitCreditEntry(
                    candidate_id=str(raw_entry.get("candidate_id") or "").strip(),
                    name=str(raw_entry.get("name") or "").strip(),
                    author=str(raw_entry.get("author") or "").strip(),
                    license=str(raw_entry.get("license") or "").strip(),
                    source_url=str(raw_entry.get("source_url") or "").strip(),
                    license_url=raw_entry.get("license_url"),
                )
                if not all(
                    (
                        _is_valid_slug(credit.candidate_id),
                        credit.name,
                        credit.author,
                        credit.license,
                        _is_valid_http_url(credit.source_url),
                    )
                ):
                    portrait_errors.append(
                        f"portraits[{idx}] ({credit.candidate_id!r}) missing required credit fields"
                    )
                elif "wikimedia.org" in credit.source_url or "wikipedia.org" in credit.source_url:
                    parse_wikimedia_commons_file(credit.source_url)
            except (ValueError, TypeError) as exc:
                portrait_errors.append(f"portraits[{idx}]: {exc}")

    rendered_credits_path = root / "portraits" / "credits.json"
    if rendered_credits_path.is_file():
        try:
            rendered_payload = json.loads(rendered_credits_path.read_text(encoding="utf-8"))
            for item in rendered_payload.get("credits", []):
                if "generated_at" in item and "alt_text" in item:
                    PortraitCredit.model_validate(item)
                    portrait_checked += 1
        except (OSError, json.JSONDecodeError, ValidationError) as exc:
            portrait_errors.append(f"portraits/credits.json: {exc}")

    if portrait_errors:
        checks.append(("Portrait Credit Schema", "FAIL", "; ".join(portrait_errors[:5])))
    elif portrait_checked > 0:
        checks.append(
            (
                "Portrait Credit Schema",
                "PASS",
                f"{portrait_checked} portrait attribution records & Wikimedia URLs valid",
            )
        )
    else:
        checks.append(("Portrait Credit Schema", "SKIP", "raw/portrait_sources.json not present"))

    # 8. YouTube curated roster check
    yt_path = raw_dir / "youtube_channel_roster.json"
    if yt_path.is_file() and yt_path in parsed_files:
        yt_data = parsed_files[yt_path]
        yt_errors: list[str] = []
        channels = yt_data.get("channels", []) if isinstance(yt_data, Mapping) else []
        videos = yt_data.get("smoke_test_videos", []) if isinstance(yt_data, Mapping) else []
        for ch in channels:
            handle = str(ch.get("handle") or "")
            if handle.strip().lower() == "@cnews":
                yt_errors.append("Disallowed handle trap '@CNEWS' found (must be @CNEWSofficiel)")
            if handle and canonicalize_curated_channel(handle) is None:
                yt_errors.append(f"Unrecognized channel handle {handle!r}")
        for vid in videos:
            try:
                extract_youtube_video_id(str(vid.get("url") or ""))
            except ValueError as exc:
                yt_errors.append(str(exc))
        if yt_errors:
            checks.append(("YouTube Channel Roster", "FAIL", "; ".join(yt_errors[:5])))
        else:
            checks.append(
                (
                    "YouTube Channel Roster",
                    "PASS",
                    f"{len(channels)} verified channels, {len(videos)} smoke-test videos",
                )
            )
    else:
        checks.append(
            ("YouTube Channel Roster", "SKIP", "raw/youtube_channel_roster.json not present")
        )

    # 9. French micro-typography audit
    editorial_typo_count = 0
    raw_typo_count = 0
    raw_typo_files: list[str] = []
    editorial_typo_files: list[str] = []

    for file_path, payload in parsed_files.items():
        findings = _walk_french_typography(payload)
        issue_total = sum(len(issues) for _, issues in findings)
        if issue_total == 0:
            continue
        rel = str(file_path.relative_to(root))
        if file_path.is_relative_to(cal_dir) or file_path.is_relative_to(seeds_dir):
            editorial_typo_count += issue_total
            editorial_typo_files.append(f"{rel} ({issue_total})")
        else:
            raw_typo_count += issue_total
            raw_typo_files.append(f"{rel} ({issue_total})")

    if editorial_typo_count > 0 or (strict_typography and raw_typo_count > 0):
        detail = (
            f"editorial={editorial_typo_count} [{', '.join(editorial_typo_files) or 'none'}]; "
            f"raw={raw_typo_count} [{', '.join(raw_typo_files) or 'none'}]"
        )
        checks.append(("French Micro-Typography", "FAIL", detail))
    elif raw_typo_count > 0:
        checks.append(
            (
                "French Micro-Typography",
                "WARN",
                f"editorial=0 (PASS); raw metadata={raw_typo_count} in "
                f"{', '.join(raw_typo_files)} (use --strict-typography to fail on raw/)",
            )
        )
    else:
        checks.append(
            ("French Micro-Typography", "PASS", "0 issues across calibration/, seeds/, and raw/")
        )

    # 10. Candidate Stances Seed (40/40 all_40 / core_15 / deepen_pool & variance >= 0.15)
    stances_path = seeds_dir / "candidate_stances_seed.json"
    if stances_path.is_file() and stances_path in parsed_files:
        stances_data = parsed_files[stances_path]
        stances_errors: list[str] = []
        stances_warnings: list[str] = []
        if not isinstance(stances_data, Mapping):
            stances_errors.append("candidate_stances_seed.json root must be a JSON object")
        else:
            seed_tier = stances_data.get("quiz_tier")
            if seed_tier not in VALID_STANCES_SEED_TIERS:
                stances_errors.append(
                    f"Invalid quiz_tier {seed_tier!r} (expected one of {VALID_STANCES_SEED_TIERS})"
                )
            stances_map = stances_data.get("stances_by_quiz_item")
            if not isinstance(stances_map, Mapping) or not stances_map:
                stances_errors.append("Missing non-empty 'stances_by_quiz_item' mapping")
                stances_map = {}

            known_union = poll_candidate_ids | candidates_seed_ids | parl_ids | portrait_ids
            validated_stances: dict[str, list[CandidateStance]] = {}
            total_slots = 0
            coded_slots = 0
            discovered_cands: list[str] = []
            for qid, raw_entries in stances_map.items():
                if not isinstance(raw_entries, list):
                    stances_errors.append(f"{qid}: stances entry must be a list")
                    continue
                seen_q_cands: set[str] = set()
                parsed_entries: list[CandidateStance] = []
                for idx, entry in enumerate(raw_entries):
                    try:
                        stance_obj = CandidateStance.model_validate(entry)
                    except ValidationError as exc:
                        stances_errors.append(
                            f"{qid}[{idx}]: CandidateStance schema error ({exc.error_count()})"
                        )
                        continue
                    if stance_obj.candidate_id in seen_q_cands:
                        stances_errors.append(
                            f"{qid}: duplicate candidate_id {stance_obj.candidate_id!r}"
                        )
                    seen_q_cands.add(stance_obj.candidate_id)
                    if known_union and stance_obj.candidate_id not in known_union:
                        stances_errors.append(
                            f"{qid}: unknown candidate slug {stance_obj.candidate_id!r}"
                        )
                    if stance_obj.candidate_id not in discovered_cands:
                        discovered_cands.append(stance_obj.candidate_id)
                    total_slots += 1
                    if stance_obj.stance is not None:
                        coded_slots += 1
                    parsed_entries.append(stance_obj)
                validated_stances[str(qid)] = parsed_entries

            deepen_checked = 0
            if quiz_models:
                quiz_by_id = {q.id: q for q in quiz_models}
                unknown_qids = sorted(set(validated_stances) - set(quiz_by_id))
                if unknown_qids:
                    stances_errors.append(f"Unknown quiz_item IDs in stances seed: {unknown_qids}")
                if seed_tier == "all_40":
                    missing_qids = sorted(set(quiz_by_id) - set(validated_stances))
                    if missing_qids:
                        stances_errors.append(
                            f"quiz_tier='all_40' missing quiz items: {missing_qids[:5]}"
                        )

                meta = stances_data.get("metadata")
                active_ids: list[str] = (
                    [str(c) for c in meta["active_candidate_ids"]]
                    if isinstance(meta, Mapping)
                    and isinstance(meta.get("active_candidate_ids"), list)
                    and meta["active_candidate_ids"]
                    else discovered_cands
                )
                # Owner exceptions to the variance rule D20 (the deepen item must separate the
                # candidates). Each entry names the decision that accepts it.
                raw_exceptions = (
                    meta.get("deepen_variance_exceptions") if isinstance(meta, Mapping) else None
                )
                variance_exceptions: dict[str, str] = (
                    {str(k): str(v) for k, v in raw_exceptions.items()}
                    if isinstance(raw_exceptions, Mapping)
                    else {}
                )
                for q_item in quiz_models:
                    if q_item.tier != QuizTier.DEEPEN_POOL or q_item.id not in validated_stances:
                        continue
                    deepen_checked += 1
                    hydrated = q_item.model_copy(
                        update={"candidate_positions": validated_stances[q_item.id]}
                    )
                    var = compute_item_stance_variance(hydrated, active_ids)
                    if var < MIN_DEEPEN_STANCE_VARIANCE and q_item.id in variance_exceptions:
                        deepen_checked -= 1
                        stances_warnings.append(
                            f"{q_item.id}: deepen stance variance {var:.4f} < "
                            f"{MIN_DEEPEN_STANCE_VARIANCE:.2f}, owner exception "
                            f"({variance_exceptions[q_item.id]})"
                        )
                    elif var < MIN_DEEPEN_STANCE_VARIANCE:
                        stances_errors.append(
                            f"{q_item.id}: deepen stance variance {var:.4f} < "
                            f"{MIN_DEEPEN_STANCE_VARIANCE:.2f}"
                        )

            if stances_errors:
                checks.append(("Candidate Stances Seed", "FAIL", "; ".join(stances_errors[:5])))
            else:
                null_slots = total_slots - coded_slots
                deepen_note = (
                    f", {deepen_checked} deepen var>={MIN_DEEPEN_STANCE_VARIANCE:.2f}"
                    if deepen_checked
                    else ""
                )
                detail = (
                    f"{len(validated_stances)} items (quiz_tier={seed_tier}, "
                    f"{total_slots} slots: {coded_slots} coded / {null_slots} null"
                    f"{deepen_note})"
                )
                if stances_warnings:
                    detail += "; " + "; ".join(stances_warnings)
                checks.append(
                    ("Candidate Stances Seed", "WARN" if stances_warnings else "PASS", detail)
                )
    else:
        checks.append(
            ("Candidate Stances Seed", "SKIP", "seeds/candidate_stances_seed.json absent")
        )

    # 11. Processed Corpus & Provenance (`claims.json`, `candidates_polling.json`,
    # `parliamentary_consistency.json`)
    processed_dir = root / "processed"
    proc_claims_path = processed_dir / "claims.json"
    proc_polling_path = processed_dir / "candidates_polling.json"
    proc_parl_path = processed_dir / "parliamentary_consistency.json"
    if (
        proc_claims_path.is_file()
        or proc_polling_path.is_file()
        or proc_parl_path.is_file()
    ):
        proc_errors: list[str] = []
        proc_parts: list[str] = []

        if proc_polling_path.is_file():
            try:
                poll_proc = json.loads(proc_polling_path.read_text(encoding="utf-8"))
                cands_proc = (
                    poll_proc.get("candidates") if isinstance(poll_proc, Mapping) else None
                )
                if not isinstance(cands_proc, list) or not cands_proc:
                    proc_errors.append(
                        "processed/candidates_polling.json: missing non-empty 'candidates' list"
                    )
                else:
                    active_proc = 0
                    for idx, entry in enumerate(cands_proc):
                        if not isinstance(entry, Mapping):
                            proc_errors.append(
                                f"processed/candidates_polling.json[{idx}] is not an object"
                            )
                            continue
                        cid = entry.get("candidate_id")
                        if not _is_valid_slug(cid):
                            proc_errors.append(
                                f"processed/candidates_polling.json[{idx}]: invalid slug {cid!r}"
                            )
                        try:
                            st = CandidateStatus(entry.get("status"))
                            polling_obj = CandidatePolling.model_validate(entry.get("polling"))
                            if st == CandidateStatus.ACTIVE:
                                active_proc += 1
                            if polling_obj.scenario_notes is not None and check_french_typography(
                                polling_obj.scenario_notes.fr
                            ):
                                proc_errors.append(
                                    f"processed/candidates_polling.json ({cid}): "
                                    "FR typography issue in scenario_notes.fr"
                                )
                        except (ValueError, ValidationError) as exc:
                            proc_errors.append(
                                f"processed/candidates_polling.json ({cid}): {exc}"
                            )
                    proc_parts.append(f"polling={active_proc} active/{len(cands_proc)} total")
            except (OSError, json.JSONDecodeError) as exc:
                proc_errors.append(f"processed/candidates_polling.json: {exc}")

        if proc_claims_path.is_file():
            try:
                claims_payload = json.loads(proc_claims_path.read_text(encoding="utf-8"))
                raw_claims = (
                    claims_payload
                    if isinstance(claims_payload, list)
                    else claims_payload.get("records", claims_payload.get("claims", []))
                    if isinstance(claims_payload, Mapping)
                    else None
                )
                if not isinstance(raw_claims, list):
                    proc_errors.append("processed/claims.json: expected list or 'records' array")
                else:
                    seen_cids: set[str] = set()
                    seen_bids_proc: set[str] = set()
                    archived_claims = 0
                    revision_count = 0
                    claims_typo_issues = 0
                    for idx, rec in enumerate(raw_claims):
                        try:
                            claim_obj = Claim.model_validate(rec)
                        except ValidationError as exc:
                            proc_errors.append(
                                f"processed/claims.json[{idx}]: Claim schema error "
                                f"({exc.error_count()})"
                            )
                            continue
                        if claim_obj.id in seen_cids:
                            proc_errors.append(
                                f"processed/claims.json: duplicate id {claim_obj.id!r}"
                            )
                        seen_cids.add(claim_obj.id)
                        bid_str = str(claim_obj.blind_id)
                        if bid_str in seen_bids_proc:
                            proc_errors.append(
                                f"processed/claims.json: duplicate blind_id {bid_str!r}"
                            )
                        seen_bids_proc.add(bid_str)
                        if claim_obj.archive_url is not None:
                            archived_claims += 1
                        revision_count += len(claim_obj.revisions)
                        claims_typo_issues += _check_claim_editorial_typography(claim_obj)
                    if claims_typo_issues > 0:
                        proc_errors.append(
                            f"processed/claims.json: {claims_typo_issues} FR typography issue(s)"
                        )
                    proc_parts.append(
                        f"claims={len(seen_cids)} ({archived_claims} archived, "
                        f"{revision_count} revisions)"
                    )
            except (OSError, json.JSONDecodeError) as exc:
                proc_errors.append(f"processed/claims.json: {exc}")

        if proc_parl_path.is_file():
            try:
                parl_payload = json.loads(proc_parl_path.read_text(encoding="utf-8"))
                if not isinstance(parl_payload, Mapping):
                    proc_errors.append("processed/parliamentary_consistency.json: root not object")
                else:
                    for req_key in ("schema_version", "generated_at", "as_of_date", "candidates"):
                        if req_key not in parl_payload:
                            proc_errors.append(
                                f"processed/parliamentary_consistency.json: missing {req_key!r}"
                            )
                    cands_list = parl_payload.get("candidates")
                    if not isinstance(cands_list, list):
                        proc_errors.append(
                            "processed/parliamentary_consistency.json: 'candidates' must be a list"
                        )
                    else:
                        parl_checks_total = 0
                        for idx, cand_rec in enumerate(cands_list):
                            if not isinstance(cand_rec, Mapping):
                                proc_errors.append(
                                    f"parliamentary_consistency.json[{idx}] is not an object"
                                )
                                continue
                            cid = cand_rec.get("candidate_id")
                            if not _is_valid_slug(cid):
                                proc_errors.append(
                                    f"parliamentary_consistency.json[{idx}]: invalid slug {cid!r}"
                                )
                            chambers = cand_rec.get("chambers_audited", [])
                            if not isinstance(chambers, list) or any(
                                ch not in _VALID_CHAMBERS for ch in chambers
                            ):
                                proc_errors.append(
                                    f"parliamentary_consistency.json ({cid}): invalid chambers"
                                )
                            for chk in cand_rec.get("checks", []):
                                parl_checks_total += 1
                                try:
                                    PolicyDomain(chk.get("domain"))
                                except ValueError:
                                    proc_errors.append(
                                        f"parliamentary_consistency.json ({cid}): "
                                        f"invalid domain {chk.get('domain')!r}"
                                    )
                                if chk.get("status") not in _VALID_CONSISTENCY_STATUSES:
                                    proc_errors.append(
                                        f"parliamentary_consistency.json ({cid}): "
                                        f"invalid status {chk.get('status')!r}"
                                    )
                                sum_fr = chk.get("summary_fr")
                                sum_en = chk.get("summary_en")
                                if not isinstance(sum_fr, str) or not sum_fr.strip():
                                    proc_errors.append(
                                        f"parliamentary_consistency.json ({cid}): empty summary_fr"
                                    )
                                elif check_french_typography(sum_fr):
                                    proc_errors.append(
                                        f"parliamentary_consistency.json ({cid}/{chk.get('domain')}"
                                        "): FR typography issue in summary_fr"
                                    )
                                if not isinstance(sum_en, str) or not sum_en.strip():
                                    proc_errors.append(
                                        f"parliamentary_consistency.json ({cid}): empty summary_en"
                                    )
                                for vote_key in (
                                    "supporting_votes",
                                    "discrepancy_votes",
                                    "abstain_or_absent_votes",
                                    "neutral_context_votes",
                                ):
                                    for vote in chk.get(vote_key) or []:
                                        if vote.get("chamber") not in _VALID_CHAMBERS:
                                            proc_errors.append(
                                                f"parliamentary_consistency.json ({cid}): "
                                                f"invalid vote chamber {vote.get('chamber')!r}"
                                            )
                                        if vote.get("position") not in _VALID_VOTE_POSITIONS:
                                            proc_errors.append(
                                                f"parliamentary_consistency.json ({cid}): "
                                                f"invalid vote position {vote.get('position')!r}"
                                            )
                                        if not _is_valid_http_url(vote.get("source_url")):
                                            bad_src = vote.get("source_url")
                                            proc_errors.append(
                                                f"parliamentary_consistency.json ({cid}): "
                                                f"invalid vote source_url {bad_src!r}"
                                            )
                                        arch = vote.get("archive_url")
                                        if arch is not None and not _is_valid_http_url(arch):
                                            proc_errors.append(
                                                f"parliamentary_consistency.json ({cid}): "
                                                f"invalid vote archive_url {arch!r}"
                                            )
                        proc_parts.append(
                            f"parliamentary={len(cands_list)} candidates "
                            f"({parl_checks_total} checks)"
                        )
            except (OSError, json.JSONDecodeError) as exc:
                proc_errors.append(f"processed/parliamentary_consistency.json: {exc}")

        if proc_errors:
            checks.append(("Processed Corpus & Provenance", "FAIL", "; ".join(proc_errors[:5])))
        else:
            checks.append(("Processed Corpus & Provenance", "PASS", "; ".join(proc_parts)))
    else:
        checks.append(
            (
                "Processed Corpus & Provenance",
                "SKIP",
                "processed/claims.json & parliamentary_consistency.json absent",
            )
        )

    table = Table(
        title=f"Data Integrity Gate — {root}",
        box=box.SIMPLE_HEAVY,
        header_style="bold cyan",
    )
    table.add_column("Check", style="bold")
    table.add_column("Status", justify="center")
    table.add_column("Summary")

    badge_map = {
        "PASS": "[bold green]PASS[/bold green]",
        "WARN": "[bold yellow]WARN[/bold yellow]",
        "FAIL": "[bold red]FAIL[/bold red]",
        "SKIP": "[dim]SKIP[/dim]",
    }
    for name, status, detail in checks:
        table.add_row(name, badge_map[status], detail)

    console.print(table)

    fail_count = sum(1 for _, st, _ in checks if st == "FAIL")
    warn_count = sum(1 for _, st, _ in checks if st == "WARN")
    pass_count = sum(1 for _, st, _ in checks if st == "PASS")
    skip_count = sum(1 for _, st, _ in checks if st == "SKIP")
    console.print(
        f"Overall: [green]{pass_count} passed[/green], [yellow]{warn_count} warnings[/yellow], "
        f"[red]{fail_count} failed[/red], [dim]{skip_count} skipped[/dim]."
    )

    if fail_count > 0:
        raise typer.Exit(code=1)


def main() -> None:
    """Entrypoint wrapper for invoking `fe-pipeline` as a script or module."""
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
