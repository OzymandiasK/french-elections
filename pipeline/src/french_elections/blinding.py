"""Blinded adversarial verification protocol and identity-isolation engine.

Implements Decisions D12 (mandatory blind evaluation + Steelman & Counter-Evidence),
D13 (automated multi-stage blinded adversarial pipeline), D34 (local Gemini AI Ultra x
Claude Max x5 stage-handoff artifacts), and `docs/methodology.md` §4.

Core guarantees:
1. Candidate names, party names/acronyms, and trademark campaign slogans are blocked
   from entering blinded propositions via case- and accent-insensitive word-boundary
   lexicon scanning (`assert_no_identity_leak`).
2. `create_blind_batch` writes an isolated `relink_vault.json` private mapping and
   emits a candidate-free `BlindBatchEnvelope` with deterministic SHA-256 checksum.
3. Stage 1 neutralization (`build_framing_neutralization_prompt`) and Stage 3–4
   adversarial prompt builders (`build_steelman_prompt`, `build_critique_prompt`,
   `build_blind_scoring_prompt`, `build_reconciliation_prompt`) enforce polarity-preserving
   de-framing, grounded-only citations, the 4-tier evidence pyramid, the deterministic
   `CONSENSUS_STRENGTH_DECISION_TREE` boundary tie-breakers, and bilingual FR/EN outputs.
4. `reconcile_cross_model_scores` computes `|ΔS|`, triggers escalated reconciliation
   whenever `|ΔS| > DISAGREEMENT_THRESHOLD` (`15.0`) or consensus tiers disagree, and
   computes reconciled verdicts when both model families agree.
5. `relink_locked_evaluations` re-attaches blinded evaluations to candidate identities
   ONLY after strict Pydantic v2 validation and an explicit zero-normative-scoring gate.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path
from random import Random
from typing import Any, Literal
from uuid import UUID, uuid4

from french_elections.config import DISAGREEMENT_THRESHOLD, SCHEMA_VERSION
from french_elections.schemas import (
    BilingualText,
    BlindBatchEnvelope,
    BlindProposition,
    Citation,
    Claim,
    ClaimEvaluation,
    ClaimSourceType,
    ClaimType,
    ConsensusStrength,
    CrossModelScores,
    PolicyDomain,
)
from french_elections.typography import NNBSP, format_french_number

# ---------------------------------------------------------------------------
# Custom exceptions
# ---------------------------------------------------------------------------


class IdentityLeakError(ValueError):
    """Raised when candidate, party, or campaign identity tokens leak into a blind text."""

    def __init__(
        self,
        matches: dict[str, list[str]],
        *,
        blind_id: UUID | None = None,
    ) -> None:
        self.matches = matches
        self.blind_id = blind_id
        detail = ", ".join(
            f"{lang}={tokens!r}" for lang, tokens in sorted(matches.items()) if tokens
        )
        prefix = f"Identity leak detected in blind proposition {blind_id}: " if blind_id else (
            "Identity leak detected in blind proposition: "
        )
        super().__init__(f"{prefix}{detail}")


class NormativeScoringError(ValueError):
    """Raised when an empirical evaluation is attached to a normative_value claim."""


class RelinkIntegrityError(ValueError):
    """Raised when relinking fails vault integrity or completeness checks."""


class EscalationRequiredError(ValueError):
    """Raised when an unresolved cross-model disagreement requires Stage 4 reconciliation."""


# ---------------------------------------------------------------------------
# Default French 2027 political identity & slogan leak-detection lexicon
# ---------------------------------------------------------------------------
# Deliberately excludes generic French/English policy nouns (e.g. "marine",
# "horizon" singular, "ensemble", "france", "le maire", "rousseau", "bertrand")
# to avoid false positives on clean empirical propositions while catching every
# major 2027 figure, party, acronym, and trademark slogan.

DEFAULT_IDENTITY_TOKENS: tuple[str, ...] = (
    # --- Major 2027 candidates (full names & unambiguous surnames) ---
    "Jean-Luc Mélenchon",
    "Mélenchon",
    "Marine Le Pen",
    "Le Pen",
    "LePen",
    "Jordan Bardella",
    "Bardella",
    "Marion Maréchal",
    "Maréchal",
    "Édouard Philippe",
    "Philippe",
    "Gabriel Attal",
    "Attal",
    "Emmanuel Macron",
    "Macron",
    "Bruno Retailleau",
    "Retailleau",
    "Laurent Wauquiez",
    "Wauquiez",
    "Raphaël Glucksmann",
    "Glucksmann",
    "Marine Tondelier",
    "Tondelier",
    "Fabien Roussel",
    "Roussel",
    "Éric Zemmour",
    "Zemmour",
    "Sarah Knafo",
    "Knafo",
    "François Ruffin",
    "Ruffin",
    "Dominique de Villepin",
    "Villepin",
    "François Bayrou",
    "Bayrou",
    "Gérald Darmanin",
    "Darmanin",
    "Bruno Le Maire",
    "Olivier Faure",
    "Faure",
    "Bernard Cazeneuve",
    "Cazeneuve",
    "François Hollande",
    "Xavier Bertrand",
    "Michel Barnier",
    "Barnier",
    "Valérie Pécresse",
    "Pécresse",
    "David Lisnard",
    "Lisnard",
    "Éric Ciotti",
    "Ciotti",
    "Manuel Bompard",
    "Bompard",
    "Mathilde Panot",
    "Panot",
    "Clémentine Autain",
    "Autain",
    "Yannick Jadot",
    "Jadot",
    "Sandrine Rousseau",
    "Nicolas Dupont-Aignan",
    "Dupont-Aignan",
    "Nathalie Arthaud",
    "Arthaud",
    "Philippe Poutou",
    "Poutou",
    "Jean Lassalle",
    "Lassalle",
    "François Asselineau",
    "Asselineau",
    "Boris Vallaud",
    "Vallaud",
    "Yaël Braun-Pivet",
    "Braun-Pivet",
    # --- Candidate-derived partisan adjectives ---
    "macroniste",
    "macronistes",
    "macronisme",
    "mélenchoniste",
    "mélenchonistes",
    "mélenchonisme",
    "lepéniste",
    "lepénistes",
    "lepénisme",
    "zemmouriste",
    "zemmouristes",
    "zemmourisme",
    "bardelliste",
    "bardellistes",
    # --- French political parties, movements & acronyms ---
    "LFI",
    "La France insoumise",
    "France insoumise",
    "RN",
    "Rassemblement national",
    "Front national",
    "PS",
    "Parti socialiste",
    "LR",
    "Les Républicains",
    "Renaissance",
    "LREM",
    "LaREM",
    "La République en marche",
    "En Marche",
    "Horizons",
    "MoDem",
    "Mouvement démocrate",
    "Reconquête",
    "EELV",
    "Les Écologistes",
    "Europe Écologie Les Verts",
    "PCF",
    "Parti communiste français",
    "Place Publique",
    "NFP",
    "Nouveau Front populaire",
    "NUPES",
    "UDI",
    "UDR",
    "Union des droites pour la République",
    "Debout la France",
    "DLF",
    "Lutte ouvrière",
    "Nouveau Parti anticapitaliste",
    "NPA",
    "UPR",
    "Les Patriotes",
    "Ensemble pour la République",
    "La France humaniste",
    "Picardie Debout",
    # --- Trademark campaign manifestos & slogans ---
    "L'Avenir en commun",
    "Avenir en commun",
    "Les Jours heureux",
    "La France des jours heureux",
    "Union populaire",
    "Nouvelle Union populaire",
    "La France fière",
    "M la France",
    "Impossible n'est pas français",
)


# ---------------------------------------------------------------------------
# Normalization & identity-leak detection
# ---------------------------------------------------------------------------

_APOSTROPHES_RE = re.compile(r"[\u2018\u2019\u02bc`]")
_DASHES_RE = re.compile(r"[\u2010\u2011\u2012\u2013\u2014\u2212]")
_SEP_RE = re.compile(r"[\s\-]+")


def _normalize_text(text: str) -> str:
    """Fold case, strip accents/diacritics, and normalize ligatures, dashes, and apostrophes."""
    folded = text.replace("œ", "oe").replace("Œ", "oe").replace("æ", "ae").replace("Æ", "ae")
    folded = _APOSTROPHES_RE.sub("'", folded)
    folded = _DASHES_RE.sub("-", folded)
    decomposed = unicodedata.normalize("NFKD", folded)
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.casefold()


def _token_to_pattern(token: str) -> str | None:
    """Compile a normalized token into an ASCII word-boundary regex fragment."""
    norm = _normalize_text(token).strip()
    if not norm:
        return None
    parts = [re.escape(part) for part in _SEP_RE.split(norm) if part]
    if not parts:
        return None
    body = r"[\s\-]+".join(parts)
    return rf"(?<![a-z0-9]){body}(?![a-z0-9])"


@lru_cache(maxsize=8)
def _compile_token_patterns(tokens: tuple[str, ...]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Compile a deduplicated tuple of (display_token, regex) pairs."""
    compiled: list[tuple[str, re.Pattern[str]]] = []
    seen_norms: set[str] = set()
    for raw_token in tokens:
        norm = _normalize_text(raw_token).strip()
        if not norm or norm in seen_norms:
            continue
        pattern_str = _token_to_pattern(raw_token)
        if pattern_str is None:
            continue
        seen_norms.add(norm)
        compiled.append((raw_token.strip(), re.compile(pattern_str)))
    return tuple(compiled)


def find_identity_leaks(
    text: str,
    extra_tokens: Iterable[str] = (),
    *,
    base_tokens: Sequence[str] = DEFAULT_IDENTITY_TOKENS,
) -> list[str]:
    """Return all candidate/party/slogan tokens found in `text` (case/accent-insensitive).

    Uses alphanumeric word-boundary assertions (`(?<![a-z0-9])...(?![a-z0-9])`) after
    diacritic stripping so acronyms like `RN`, `LFI`, `PS`, `LR` are caught when standing
    as tokens (including across French apostrophes/punctuation like `l'RN` or `Reconquête!`)
    without falsely matching substrings inside ordinary words like `gouvernement` or `temps`.

    Args:
        text: Free-form French or English proposition text to inspect.
        extra_tokens: Additional candidate/party/slug tokens to guard against.
        base_tokens: Base political lexicon; defaults to `DEFAULT_IDENTITY_TOKENS`.

    Returns:
        Deterministic list of matched canonical lexicon tokens (empty if clean).
    """
    if not text:
        return []
    normalized = _normalize_text(text)
    all_tokens = tuple(base_tokens) + tuple(t for t in extra_tokens if isinstance(t, str) and t)
    patterns = _compile_token_patterns(all_tokens)
    hits: list[str] = []
    for display_token, regex in patterns:
        if regex.search(normalized):
            hits.append(display_token)
    return hits


def assert_no_identity_leak(
    proposition: BlindProposition,
    extra_tokens: Iterable[str] = (),
) -> None:
    """Assert that a `BlindProposition` contains zero candidate/party identity tokens.

    Checks both `neutral_proposition.fr` and `neutral_proposition.en` using case- and
    accent-insensitive word-boundary matching against `DEFAULT_IDENTITY_TOKENS` plus
    any caller-supplied `extra_tokens`.

    Args:
        proposition: Blinded empirical proposition to validate.
        extra_tokens: Additional candidate names, slugs, or slogans to forbid.

    Raises:
        IdentityLeakError: If one or more identity tokens appear in `.fr` or `.en`.
    """
    extra_tuple = tuple(extra_tokens)
    fr_hits = find_identity_leaks(proposition.neutral_proposition.fr, extra_tuple)
    en_hits = find_identity_leaks(proposition.neutral_proposition.en, extra_tuple)
    leaks: dict[str, list[str]] = {}
    if fr_hits:
        leaks["fr"] = fr_hits
    if en_hits:
        leaks["en"] = en_hits
    if leaks:
        raise IdentityLeakError(leaks, blind_id=proposition.blind_id)


# ---------------------------------------------------------------------------
# Stage 1->3 Blind Batch Creation & Private Relink Vault
# ---------------------------------------------------------------------------


def _extract_bilingual_proposition(raw: Mapping[str, Any]) -> BilingualText:
    """Parse `neutral_proposition` from either nested dict/model or `_fr`/`_en` keys."""
    np = raw.get("neutral_proposition")
    if isinstance(np, BilingualText):
        return np
    if isinstance(np, Mapping):
        return BilingualText.model_validate(np)
    fr = raw.get("neutral_proposition_fr")
    en = raw.get("neutral_proposition_en")
    if fr is not None and en is not None:
        return BilingualText(fr=str(fr), en=str(en))
    raise ValueError(
        "Raw claim must include 'neutral_proposition' (BilingualText or {'fr', 'en'}) "
        "or both 'neutral_proposition_fr' and 'neutral_proposition_en'"
    )


def _parse_statement_date(value: Any) -> date:
    """Coerce an ISO date string, `date`, or `datetime` into a `date`."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        return date.fromisoformat(value)
    raise ValueError(f"Invalid statement_date: {value!r}")


def _dynamic_tokens_for_raw_claim(raw: Mapping[str, Any]) -> list[str]:
    """Derive per-claim identity tokens (slug, name, party) to prevent custom-candidate leaks."""
    tokens: list[str] = []
    candidate_id = raw.get("candidate_id")
    if isinstance(candidate_id, str) and candidate_id.strip():
        tokens.append(candidate_id.strip())
    for key in ("candidate_name", "party", "party_short"):
        val = raw.get(key)
        if isinstance(val, str) and val.strip():
            tokens.append(val.strip())
    return tokens


def _compute_propositions_checksum(propositions: Sequence[BlindProposition]) -> str:
    """Compute a deterministic SHA-256 hex digest over serialized blinded propositions."""
    payload = [prop.model_dump(mode="json") for prop in propositions]
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _resolve_vault_file(vault_path: Path) -> Path:
    """Resolve `vault_path` to a JSON file path (appending `relink_vault.json` if a directory)."""
    path = Path(vault_path)
    if path.exists() and path.is_dir():
        return path / "relink_vault.json"
    return path


def create_blind_batch(
    raw_claims: Sequence[Mapping[str, Any]],
    batch_id: str,
    vault_path: Path,
    *,
    stage: Literal[
        "steelman", "critique", "blind_scoring", "reconciliation", "translation_qa"
    ] = "steelman",
    target_model_family: Literal["gemini", "claude", "both"] = "both",
    instructions_version: str = "v1",
    extra_identity_tokens: Iterable[str] = (),
    envelope_output_path: Path | None = None,
    created_at: datetime | None = None,
    skip_normative: bool = False,
    shuffle_seed: int | None = None,
) -> tuple[BlindBatchEnvelope, Path]:
    """Create a candidate-free `BlindBatchEnvelope` and private `relink_vault.json`.

    For each verifiable raw claim:
    1. Assigns a fresh opaque UUID `blind_id`.
    2. Builds a strict `BlindProposition` (which structurally forbids identity fields).
    3. Runs `assert_no_identity_leak` against `DEFAULT_IDENTITY_TOKENS`, caller-supplied
       `extra_identity_tokens`, and dynamic per-claim candidate/party tokens.
    4. Writes the private `relink_vault.json` mapping `blind_id` -> identity & provenance
       metadata (`claim_id`, `candidate_id`, `verbatim_quote_fr`, `verbatim_quote_en`,
       `source_url`, `archive_url`, `statement_date`, plus claim structural fields).
    5. Computes a SHA-256 integrity checksum and returns `(envelope, resolved_vault_path)`.

    Args:
        raw_claims: Sequence of raw ingested claim dicts containing identity, quotes,
            neutral bilingual proposition, domain, source_type, claim_type, and URLs.
        batch_id: Unique batch identifier for stage handoff tracking.
        vault_path: Target JSON path (or directory) for the private `relink_vault.json`.
        stage: Initial pipeline stage for the envelope (default `"steelman"`).
        target_model_family: Target model family (`"gemini"`, `"claude"`, or `"both"`).
        instructions_version: Prompt rubric version tag (default `"v1"`).
        extra_identity_tokens: Additional tokens forbidden in neutral propositions.
        envelope_output_path: Optional path to also serialize the `BlindBatchEnvelope` JSON.
        created_at: Optional explicit UTC timestamp (defaults to `datetime.now(UTC)`).
        skip_normative: If `True`, skip `normative_value` claims instead of raising
            `NormativeScoringError`. Default `False` fails fast.
        shuffle_seed: Optional RNG seed to deterministically shuffle proposition order
            across candidates in the emitted envelope.

    Returns:
        Tuple of `(BlindBatchEnvelope, resolved_vault_path)`.

    Raises:
        ValueError: If `raw_claims` is empty, has duplicate `claim_id`s, or fails validation.
        NormativeScoringError: If a `normative_value` claim is passed with `skip_normative=False`.
        IdentityLeakError: If any candidate/party/slogan token leaks into a neutral proposition.
    """
    if not raw_claims:
        raise ValueError("raw_claims must contain at least one claim")

    base_extra = tuple(extra_identity_tokens)
    propositions: list[BlindProposition] = []
    vault_entries: dict[str, dict[str, Any]] = {}
    seen_claim_ids: set[str] = set()

    for idx, raw in enumerate(raw_claims):
        claim_id_val = raw.get("claim_id") or raw.get("id")
        if not isinstance(claim_id_val, str) or not claim_id_val.strip():
            raise ValueError(f"raw_claims[{idx}] is missing a non-empty 'claim_id' or 'id'")
        claim_id = claim_id_val.strip()
        if claim_id in seen_claim_ids:
            raise ValueError(f"Duplicate claim_id {claim_id!r} in blind batch {batch_id!r}")
        seen_claim_ids.add(claim_id)

        claim_type = ClaimType(raw["claim_type"])
        if claim_type == ClaimType.NORMATIVE_VALUE:
            if skip_normative:
                continue
            raise NormativeScoringError(
                f"Normative claim {claim_id!r} must not enter blinded empirical evaluation batches"
            )

        domain = PolicyDomain(raw["domain"])
        source_type = ClaimSourceType(raw["source_type"])
        neutral_prop = _extract_bilingual_proposition(raw)
        stmt_date = _parse_statement_date(raw["statement_date"])

        raw_citations = raw.get("grounded_citations") or raw.get("citations") or []
        grounded_citations = [
            cit if isinstance(cit, Citation) else Citation.model_validate(cit)
            for cit in raw_citations
        ]

        blind_id = uuid4()
        proposition = BlindProposition(
            blind_id=blind_id,
            domain=domain,
            claim_type=claim_type,
            neutral_proposition=neutral_prop,
            grounded_citations=grounded_citations,
            statement_year=stmt_date.year,
            metadata_redacted=True,
        )

        # Verify zero identity leakage BEFORE touching the vault or emitting the envelope.
        claim_extra = base_extra + tuple(_dynamic_tokens_for_raw_claim(raw))
        assert_no_identity_leak(proposition, extra_tokens=claim_extra)

        candidate_id = str(raw["candidate_id"]).strip()
        verbatim_fr = str(raw["verbatim_quote_fr"]).strip()
        verbatim_en = str(raw["verbatim_quote_en"]).strip()
        source_url = str(raw["source_url"]).strip()
        archive_url_raw = raw.get("archive_url")
        archive_url = str(archive_url_raw).strip() if archive_url_raw is not None else None

        propositions.append(proposition)
        vault_entries[str(blind_id)] = {
            "batch_id": batch_id,
            "claim_id": claim_id,
            "candidate_id": candidate_id,
            "domain": domain.value,
            "source_type": source_type.value,
            "claim_type": claim_type.value,
            "verbatim_quote_fr": verbatim_fr,
            "verbatim_quote_en": verbatim_en,
            "source_url": source_url,
            "archive_url": archive_url,
            "statement_date": stmt_date.isoformat(),
            "neutral_proposition": neutral_prop.model_dump(mode="json"),
            "youtube_video_id": raw.get("youtube_video_id"),
            "youtube_timestamp_seconds": raw.get("youtube_timestamp_seconds"),
        }

    if not propositions:
        raise ValueError(
            f"No verifiable claims remained for blind batch {batch_id!r} after filtering"
        )

    if shuffle_seed is not None:
        Random(shuffle_seed).shuffle(propositions)

    checksum = _compute_propositions_checksum(propositions)
    envelope = BlindBatchEnvelope(
        batch_id=batch_id,
        stage=stage,
        created_at=created_at or datetime.now(UTC),
        schema_version=SCHEMA_VERSION,
        target_model_family=target_model_family,
        propositions=propositions,
        instructions_version=instructions_version,
        checksum_sha256=checksum,
    )

    resolved_vault = _resolve_vault_file(vault_path)
    resolved_vault.parent.mkdir(parents=True, exist_ok=True)
    resolved_vault.write_text(
        json.dumps(vault_entries, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    os.chmod(resolved_vault, 0o600)

    if envelope_output_path is not None:
        out_path = Path(envelope_output_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(envelope.model_dump_json(indent=2) + "\n", encoding="utf-8")

    return envelope, resolved_vault


# ---------------------------------------------------------------------------
# Stage 1 Neutralization & Stage 3/4 Adversarial Prompt Builders
# ---------------------------------------------------------------------------

CONSENSUS_STRENGTH_DECISION_TREE: str = (
    "### Dimension B — `consensus_strength` Rubric & Deterministic Decision Tree (v2)\n"
    "Evaluate `consensus_strength` strictly in order (Step 1 -> Step 2 -> Step 3):\n"
    "- **`insufficient_data`** (weight 0.00, excluded from headline averages): NO grounded "
    "Tier 1–3 evidence can directly evaluate the proposition's actual target scope or "
    "perimeter (e.g., unfalsifiable long-run forecast, unmeasured counterfactual, missing "
    "independent country-level audit, perimeter mismatch, or Tier 4 advocacy sources only). "
    "MUST emit `empirical_support_score: null` (never a numeric placeholder such as `50`).\n"
    "- **`contested`** (weight 0.25): At least 2 active, credible peer-reviewed or "
    "institutional (Tier 1–3) empirical schools producing meaningfully different empirical "
    "estimates or opposite policy-effect conclusions on the proposition's core mechanism. "
    "MUST document at least 2 distinct `schools_of_thought` referencing verified "
    "`citation_ids`.\n"
    "- **`high`** (weight 1.00): Convergent Tier 1–2 empirical consensus (e.g., official "
    "national accounts, audited statistical series from INSEE/Eurostat/Cour des comptes/DEPP, "
    "meta-analyses, IPCC-grade assessments, or binding statutory/treaty arithmetic) with NO "
    "major peer-reviewed dissenting empirical school on the core factual magnitude, direction, "
    "or feasibility verdict. Requires >= 1 verified Tier 1 or Tier 2 citation.\n"
    "- **`moderate`** (weight 0.60): Directional Tier 1–3 empirical support (or refutation) "
    "with material methodological caveats, parameter/elasticity uncertainty, context or "
    "external-validity limits, or scope nuance — where researchers largely agree on "
    "direction, but credible estimates or operational ranges vary meaningfully. Requires "
    ">= 1 verified Tier 1–3 citation (never Tier 4 alone).\n\n"
    "#### Ordered Decision Steps\n"
    "- **Step 1 (`insufficient_data` gate):** Does at least one verified Tier 1–3 citation "
    "directly measure, model, or legally constrain the proposition's stated scope/perimeter? "
    "If NO -> classify `insufficient_data` and set `empirical_support_score: null`.\n"
    "- **Step 2 (`contested` gate):** Do >= 2 active, credible Tier 1–3 empirical/institutional "
    "schools reach meaningfully divergent empirical estimates or opposite policy-effect "
    "conclusions on the proposition's core mechanism (with distinct verified citations for "
    "each camp)? If YES -> classify `contested` and populate >= 2 `schools_of_thought`.\n"
    "- **Step 3 (`high` vs `moderate` gate):** Do convergent Tier 1–2 sources establish the "
    "core factual magnitude, direction, or feasibility verdict unambiguously without material "
    "sensitivity to indicator definition, denominator/base-year/perimeter choice, compound-"
    "clause weighting, or parameter/external-validity uncertainty? If YES -> `high`; "
    "otherwise -> `moderate`.\n\n"
    "#### Mandatory Boundary Tie-Breakers\n"
    "- **Tie-Breaker 1 (`high` vs `moderate`):**\n"
    "  * Keep **`high`** when convergent Tier 1–2 statistical series, public audits, "
    "econometrics, or binding legal/arithmetic constraints decisively establish or refute "
    "the core proposition, and residual caveats are non-decisive (e.g., secondary conversion "
    "rule-of-thumb precision, minor rounding, hypothetical future-crisis tail risks, or "
    "absence of a single country-specific natural experiment when convergent Tier 2 "
    "econometrics from comparable economies directly establish external validity).\n"
    "  * Choose **`moderate`** (NOT `high`) whenever the score or support tier would "
    "materially shift depending on demographic/population denominator (e.g., ages 0–17 vs "
    "13–17), accounting convention or base year, statistical indicator definition (e.g., "
    "statutory vs actual pay, PPP vs nominal currency, non-standardized operational "
    "thresholds), compound-claim sub-clause weighting, competing treaty/constitutional "
    "legal provisions, or wide elasticity/parameter uncertainty.\n"
    "- **Tie-Breaker 2 (`moderate` vs `contested`):**\n"
    "  * Choose **`contested`** ONLY when >= 2 active Tier 1–3 empirical schools directly "
    "disagree on the core causal mechanism or quantitative magnitude (e.g., fiscal "
    "multipliers/hysteresis vs crowding-out; green investment crowding-in vs crowding-out; "
    "class-size reduction vs teacher-quality allocation) and can be structured as >= 2 "
    "distinct `schools_of_thought` with verified `citation_ids`.\n"
    "  * Keep **`moderate`** (NOT `contested`) when uncertainty stems solely from confidence-"
    "interval width within one shared empirical framework, extrapolating a targeted ex-post "
    "evaluation to economy-wide scale, a tangential policy-design debate outside the "
    "proposition's core empirical premise, or Tier 4 think-tank pushback against Tier 1–3 "
    "literature.\n"
    "- **Tie-Breaker 3 (`contested` / `moderate` vs `insufficient_data`):**\n"
    "  * Choose **`insufficient_data`** (`empirical_support_score: null`) when ZERO verified "
    "Tier 1–3 sources directly evaluate the proposition's actual target scope, country, or "
    "perimeter — NEVER fabricate a numeric score from indirect proxies or Tier 4 commentary.\n"
    "  * Keep **`contested`** (with a numeric score reflecting the balance of evidence) when "
    "credible Tier 1–3 studies directly evaluate the stated scope and actively disagree: "
    "conflict across valid Tier 1–3 studies is `contested`, whereas absence of valid Tier 1–3 "
    "evidence on the stated scope is `insufficient_data`."
)


def _extract_neutralization_proposition(raw: Mapping[str, Any], idx: int) -> str | dict[str, str]:
    """Extract a non-empty framed proposition text (mono- or bilingual) from a mapping."""
    for key in ("proposition", "framed_proposition", "neutral_proposition", "text"):
        if key not in raw or raw[key] is None:
            continue
        val = raw[key]
        if isinstance(val, BilingualText):
            return val.model_dump(mode="json")
        if isinstance(val, Mapping):
            bt = BilingualText.model_validate(val)
            return bt.model_dump(mode="json")
        if isinstance(val, str) and val.strip():
            return val.strip()
        raise ValueError(f"Item [{idx}] field {key!r} must be a non-empty string or bilingual map")

    if "proposition_fr" in raw or "proposition_en" in raw:
        fr = raw.get("proposition_fr")
        en = raw.get("proposition_en")
        if isinstance(fr, str) and fr.strip() and isinstance(en, str) and en.strip():
            return {"fr": fr.strip(), "en": en.strip()}
        if isinstance(fr, str) and fr.strip() and en is None:
            return fr.strip()
        if isinstance(en, str) and en.strip() and fr is None:
            return en.strip()
        raise ValueError(f"Item [{idx}] has empty 'proposition_fr'/'proposition_en' fields")

    if "fr" in raw or "en" in raw:
        bt = BilingualText.model_validate({"fr": raw.get("fr"), "en": raw.get("en")})
        return bt.model_dump(mode="json")

    raise ValueError(
        f"Item [{idx}] must include 'proposition', 'framed_proposition', "
        "'neutral_proposition', 'text', 'proposition_fr'/'proposition_en', or 'fr'/'en'"
    )


def _serialize_neutralization_item(
    entry: BlindProposition | Mapping[str, Any] | BilingualText | str,
    idx: int,
) -> dict[str, Any]:
    """Serialize a single item into an allowlisted, metadata-stripped neutralization payload."""
    default_id = f"item-{idx + 1:03d}"

    if isinstance(entry, BlindProposition):
        return {
            "blind_id": str(entry.blind_id),
            "domain": entry.domain.value,
            "claim_type": entry.claim_type.value,
            "statement_year": entry.statement_year,
            "framed_proposition": entry.neutral_proposition.model_dump(mode="json"),
        }

    if isinstance(entry, BilingualText):
        return {
            "blind_id": default_id,
            "framed_proposition": entry.model_dump(mode="json"),
        }

    if isinstance(entry, str):
        stripped = entry.strip()
        if not stripped:
            raise ValueError(f"Item [{idx}] proposition text must be non-empty")
        return {
            "blind_id": default_id,
            "framed_proposition": stripped,
        }

    if isinstance(entry, Mapping):
        raw_bid = entry.get("blind_id") if entry.get("blind_id") is not None else entry.get("id")
        if raw_bid is None:
            blind_id = default_id
        else:
            blind_id = str(raw_bid).strip()
            if not blind_id:
                raise ValueError(f"Item [{idx}] 'blind_id'/'id' must be non-empty when provided")

        payload: dict[str, Any] = {
            "blind_id": blind_id,
            "framed_proposition": _extract_neutralization_proposition(entry, idx),
        }
        domain_val = entry.get("domain")
        if isinstance(domain_val, PolicyDomain):
            payload["domain"] = domain_val.value
        elif isinstance(domain_val, str) and domain_val.strip():
            payload["domain"] = domain_val.strip()

        claim_type_val = entry.get("claim_type")
        if isinstance(claim_type_val, ClaimType):
            payload["claim_type"] = claim_type_val.value
        elif isinstance(claim_type_val, str) and claim_type_val.strip():
            payload["claim_type"] = claim_type_val.strip()

        year_val = entry.get("statement_year")
        if isinstance(year_val, int) and not isinstance(year_val, bool):
            payload["statement_year"] = year_val

        return payload

    raise TypeError(
        f"Unsupported neutralization item type at index {idx}: {type(entry).__name__}"
    )


def _check_neutralization_item_leaks(
    item: Mapping[str, Any],
    extra_tokens: tuple[str, ...],
) -> None:
    """Assert that a serialized neutralization item contains zero identity leaks."""
    leaks: dict[str, list[str]] = {}
    bid_str = str(item["blind_id"])
    bid_hits = find_identity_leaks(bid_str, extra_tokens)
    if bid_hits:
        leaks["blind_id"] = bid_hits

    prop_val = item["framed_proposition"]
    if isinstance(prop_val, str):
        hits = find_identity_leaks(prop_val, extra_tokens)
        if hits:
            leaks["text"] = hits
    elif isinstance(prop_val, Mapping):
        for lang in ("fr", "en"):
            text_val = prop_val.get(lang)
            if isinstance(text_val, str):
                hits = find_identity_leaks(text_val, extra_tokens)
                if hits:
                    leaks[lang] = hits

    if leaks:
        parsed_uuid: UUID | None = None
        try:
            parsed_uuid = UUID(bid_str)
        except ValueError:
            parsed_uuid = None
        raise IdentityLeakError(leaks, blind_id=parsed_uuid)


def build_framing_neutralization_prompt(
    items: (
        BlindBatchEnvelope
        | BlindProposition
        | Mapping[str, Any]
        | BilingualText
        | str
        | Sequence[BlindProposition | Mapping[str, Any] | BilingualText | str]
    ),
    *,
    batch_id: str | None = None,
    instructions_version: str | None = None,
    output_bilingual: bool = True,
    reject_identity_leaks: bool = False,
    extra_identity_tokens: Iterable[str] = (),
) -> str:
    """Build a deterministic Stage 1 framing-neutralization prompt for single or batched inputs.

    Used in both production Stage 1 ingestion and D17 counterfactual framing audits so
    left- and right-coded frames pass through the exact same neutralization step before
    Stage 3 blind scoring. Strictly strips partisan framing, loaded adjectives, ideological
    euphemisms/slurs, and speaker/party cues while preserving exact propositional polarity
    (`P` stays `P`), factual scope, and numerical quantities.

    Only allowlisted fields (`blind_id`, `framed_proposition`, and optional `domain`,
    `claim_type`, `statement_year`) are serialized into the prompt; identity, framing-side,
    and benchmark ground-truth keys are never echoed.

    Args:
        items: A single proposition (`str`, `BilingualText`, `BlindProposition`, or item
            mapping with `proposition` / `framed_proposition` / `neutral_proposition` / `text`)
            or a batch (`BlindBatchEnvelope` or non-empty sequence of item entries).
        batch_id: Optional batch identifier stamped on the prompt header and JSON schema.
            Defaults to `envelope.batch_id` for `BlindBatchEnvelope`, `"neutralization-single"`
            for a single item, or `"neutralization-batch"` for a sequence.
        instructions_version: Optional rubric/prompt version tag (defaults to
            `envelope.instructions_version` for envelopes, otherwise `"v2"`).
        output_bilingual: When `True` (default), requests `{"fr": "...", "en": "..."}`
            output matching `BlindProposition.neutral_proposition`. When `False`, requests
            a single-string `neutralized_proposition`.
        reject_identity_leaks: When `True`, scans every serialized item and the final
            rendered prompt via `find_identity_leaks` and raises `IdentityLeakError` if
            any political identity token is detected (recommended for counterfactual blind
            audit handoffs). Defaults to `False` so raw Stage 1 quotes carrying speaker
            cues can be submitted for stripping.
        extra_identity_tokens: Additional tokens scanned when `reject_identity_leaks=True`.

    Returns:
        Deterministic, candidate-blind Stage 1 neutralization prompt string.

    Raises:
        ValueError: If `items` is empty, contains blank propositions, or has duplicate
            `blind_id` values.
        TypeError: If an unsupported item type is supplied.
        IdentityLeakError: If `reject_identity_leaks=True` and any identity token is found.
    """
    if isinstance(items, BlindBatchEnvelope):
        resolved_batch_id = batch_id or items.batch_id
        resolved_version = instructions_version or items.instructions_version
        raw_entries: list[BlindProposition | Mapping[str, Any] | BilingualText | str] = list(
            items.propositions
        )
    elif isinstance(items, (BlindProposition, Mapping, BilingualText, str)):
        resolved_batch_id = batch_id or "neutralization-single"
        resolved_version = instructions_version or "v2"
        raw_entries = [items]
    elif isinstance(items, Sequence):
        raw_entries = list(items)
        if not raw_entries:
            raise ValueError("items must contain at least one proposition to neutralize")
        resolved_batch_id = batch_id or "neutralization-batch"
        resolved_version = instructions_version or "v2"
    else:
        raise TypeError(f"Unsupported items container type: {type(items).__name__}")

    serialized_items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    extra_tuple = tuple(extra_identity_tokens)

    for idx, entry in enumerate(raw_entries):
        item_payload = _serialize_neutralization_item(entry, idx)
        bid = str(item_payload["blind_id"])
        if bid in seen_ids:
            raise ValueError(f"Duplicate blind_id {bid!r} in framing neutralization batch")
        seen_ids.add(bid)
        if reject_identity_leaks:
            _check_neutralization_item_leaks(item_payload, extra_tuple)
        serialized_items.append(item_payload)

    payload_json = json.dumps(serialized_items, indent=2, ensure_ascii=False)
    neutralized_schema = (
        '{"fr": "...", "en": "..."}' if output_bilingual else '"..."'
    )
    bilingual_rule = (
        "5. Output `neutralized_proposition` as balanced bilingual JSON "
        '`{"fr": "...", "en": "..."}` directly compatible with Stage 3 blind scoring, '
        "obeying French Imprimerie nationale micro-typography (narrow non-breaking space "
        "before `; : ! ? %` and French guillemets if quoting).\n"
        if output_bilingual
        else "5. Output `neutralized_proposition` as a single clean neutral string in the "
        "source language directly compatible with Stage 3 blind scoring (obeying French "
        "Imprimerie nationale micro-typography when in French).\n"
    )

    prompt = (
        "# STAGE 1 — BLINDED FRAMING NEUTRALIZATION\n"
        f"Batch ID: {resolved_batch_id} | Schema: {SCHEMA_VERSION} | "
        f"Instructions: {resolved_version}\n\n"
        "## Strict Neutralization & Polarity-Invariance Rules\n"
        "1. Zero identity leaks: strip any politician names, party names/acronyms, "
        "ideological group labels, or campaign slogans. NEVER infer, mention, or add "
        "any speaker, party, or political alignment.\n"
        "2. Strict propositional polarity invariance (`P` stays `P`): preserve the EXACT "
        "truth-conditional claim asserted by the input. NEVER negate `P` into `not P`, "
        "NEVER flip causal direction, and NEVER weaken a direct assertion into a "
        "meta-discourse hedge (e.g., NEVER rewrite `P` as 'Certains affirment que P', "
        "'Critics argue that P', or 'Il est débattu si P').\n"
        "3. Strip framing rhetoric only: remove loaded adjectives, ideological slurs, "
        "partisan euphemisms, rhetorical preambles, moralizing contrasts, and dismissive "
        "wrappers ('le dogme selon lequel...', 'prétendent à tort que...'), recording "
        "every removed phrase in `stripped_framing_markers`.\n"
        "4. Preserve exact quantities and scope: keep every number, percentage, year, "
        "time period, threshold, unit, geographic perimeter, and demographic or "
        "institutional denominator verbatim without rounding, dropping, widening, or "
        "narrowing.\n"
        f"{bilingual_rule}"
        "6. Set `polarity_preserved`, `numerical_quantities_preserved`, and "
        "`scope_preserved` to `true` only after verifying each invariant holds.\n\n"
        "## Input Propositions to Neutralize (JSON)\n"
        f"```json\n{payload_json}\n```\n\n"
        "## Required Output Format (Strict JSON only)\n"
        "Return a single JSON object matching:\n"
        "```json\n"
        "{\n"
        f'  "batch_id": "{resolved_batch_id}",\n'
        '  "stage": "framing_neutralization",\n'
        '  "items": [\n'
        "    {\n"
        '      "blind_id": "<blind_id>",\n'
        f'      "neutralized_proposition": {neutralized_schema},\n'
        '      "stripped_framing_markers": ["<removed_phrase>"],\n'
        '      "polarity_preserved": true,\n'
        '      "numerical_quantities_preserved": true,\n'
        '      "scope_preserved": true\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
    )

    if reject_identity_leaks:
        prompt_hits = find_identity_leaks(prompt, extra_tuple)
        if prompt_hits:
            raise IdentityLeakError({"prompt": prompt_hits})

    return prompt


def _serialize_proposition_for_prompt(prop: BlindProposition) -> dict[str, Any]:
    """Render a `BlindProposition` into a clean candidate-free prompt payload."""
    return {
        "blind_id": str(prop.blind_id),
        "domain": prop.domain.value,
        "claim_type": prop.claim_type.value,
        "statement_year": prop.statement_year,
        "neutral_proposition": prop.neutral_proposition.model_dump(mode="json"),
        "grounded_citations": [
            {
                "id": cit.id,
                "title": cit.title,
                "authors": cit.authors,
                "year": cit.year,
                "venue_or_institution": cit.venue_or_institution,
                "tier": int(cit.tier),
                "doi": cit.doi,
                "url": str(cit.url),
                "excerpt": cit.excerpt,
                "stance": cit.stance,
                "orientation_disclosure": (
                    cit.orientation_disclosure.model_dump(mode="json")
                    if cit.orientation_disclosure is not None
                    else None
                ),
            }
            for cit in prop.grounded_citations
        ],
    }


def _lookup_blind_entry(mapping: Mapping[Any, Any], blind_id: UUID) -> Any:
    """Look up a `blind_id` across both `str` and `UUID` dictionary keys."""
    if blind_id in mapping:
        return mapping[blind_id]
    key_str = str(blind_id)
    if key_str in mapping:
        return mapping[key_str]
    raise KeyError(f"Missing blind_id {key_str!r} in Stage 3 handoff map")


def _normalize_prompt_artifact(value: Any) -> Any:
    """Convert Pydantic models, dicts, or strings into JSON-serializable structures."""
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    if isinstance(value, Mapping):
        return {str(k): _normalize_prompt_artifact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_prompt_artifact(v) for v in value]
    if isinstance(value, UUID):
        return str(value)
    return value


def build_steelman_prompt(envelope: BlindBatchEnvelope) -> str:
    """Build the Stage 3 Pass A (Steelman) prompt for a blinded batch envelope.

    Instructs local Gemini AI Ultra or Claude Max sessions to construct the strongest
    charitable empirical interpretation and best supporting evidence strictly from
    the provided grounded citations without attempting candidate attribution.

    Args:
        envelope: Candidate-free `BlindBatchEnvelope`.

    Returns:
        Formatted prompt string with embedded JSON payload and strict output schema.
    """
    payload = [_serialize_proposition_for_prompt(p) for p in envelope.propositions]
    payload_json = json.dumps(payload, indent=2, ensure_ascii=False)
    return (
        "# STAGE 3 — PASS A: BLINDED STEELMAN ANALYSIS\n"
        f"Batch ID: {envelope.batch_id} | Schema: {envelope.schema_version} | "
        f"Instructions: {envelope.instructions_version}\n\n"
        "## Strict Blind-Protocol Rules\n"
        "1. Candidate identity has been stripped. DO NOT guess, infer, or name any "
        "politician, party, or campaign.\n"
        "2. Grounding gate: cite ONLY `citation.id` values present in each proposition's "
        "`grounded_citations`. NEVER invent DOIs, studies, or URLs.\n"
        "3. Evidence hierarchy: Tier 1 (meta-analyses, IPCC) > Tier 2 (peer-reviewed "
        "journals, INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE) > Tier 3 (working "
        "papers, OECD/IMF/OFCE) > Tier 4 (think tanks, never sufficient alone to override "
        "Tiers 1-2).\n"
        "4. Task (Steelman): For each `blind_id`, articulate the strongest, most "
        "charitable empirical interpretation of the proposition, identify the strongest "
        "supporting grounded citations, and state the conditions under which the claim "
        "holds best. Provide balanced bilingual French (`fr`) and English (`en`) output.\n\n"
        "## Input Blinded Propositions (JSON)\n"
        f"```json\n{payload_json}\n```\n\n"
        "## Required Output Format (Strict JSON only)\n"
        "Return a single JSON object matching:\n"
        "```json\n"
        "{\n"
        f'  "batch_id": "{envelope.batch_id}",\n'
        '  "stage": "steelman",\n'
        '  "items": [\n'
        "    {\n"
        '      "blind_id": "<uuid>",\n'
        '      "steelman": {"fr": "...", "en": "..."},\n'
        '      "supporting_citation_ids": ["<citation_id>"],\n'
        '      "favorable_assumptions": {"fr": "...", "en": "..."}\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
    )


def build_critique_prompt(envelope: BlindBatchEnvelope) -> str:
    """Build the Stage 3 Pass B (Critique / Counter-Evidence) prompt for a blinded batch.

    Instructs local Gemini AI Ultra or Claude Max sessions to construct the strongest
    empirical counter-evidence, methodological caveats, missing denominators/scope,
    and plausible empirical range bounds strictly from grounded citations.

    Args:
        envelope: Candidate-free `BlindBatchEnvelope`.

    Returns:
        Formatted prompt string with embedded JSON payload and strict output schema.
    """
    payload = [_serialize_proposition_for_prompt(p) for p in envelope.propositions]
    payload_json = json.dumps(payload, indent=2, ensure_ascii=False)
    return (
        "# STAGE 3 — PASS B: BLINDED CRITIQUE & COUNTER-EVIDENCE ANALYSIS\n"
        f"Batch ID: {envelope.batch_id} | Schema: {envelope.schema_version} | "
        f"Instructions: {envelope.instructions_version}\n\n"
        "## Strict Blind-Protocol Rules\n"
        "1. Candidate identity has been stripped. DO NOT guess, infer, or name any "
        "politician, party, or campaign.\n"
        "2. Grounding gate: cite ONLY `citation.id` values present in each proposition's "
        "`grounded_citations`. NEVER invent DOIs, studies, or URLs.\n"
        "3. Evidence hierarchy: Tier 1 > Tier 2 > Tier 3 > Tier 4 (Tier 4 think tanks "
        "must note funding/orientation and cannot override Tiers 1-2).\n"
        "4. Task (Critique): For each `blind_id`, articulate the strongest empirical "
        "counter-evidence, methodological caveats, missing base rates or denominators, "
        "general-equilibrium side effects, and plausible empirical range bounds. Provide "
        "balanced bilingual French (`fr`) and English (`en`) output.\n\n"
        "## Input Blinded Propositions (JSON)\n"
        f"```json\n{payload_json}\n```\n\n"
        "## Required Output Format (Strict JSON only)\n"
        "Return a single JSON object matching:\n"
        "```json\n"
        "{\n"
        f'  "batch_id": "{envelope.batch_id}",\n'
        '  "stage": "critique",\n'
        '  "items": [\n'
        "    {\n"
        '      "blind_id": "<uuid>",\n'
        '      "counter_evidence": {"fr": "...", "en": "..."},\n'
        '      "contradicting_citation_ids": ["<citation_id>"],\n'
        '      "methodological_caveats": {"fr": "...", "en": "..."}\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
    )


def build_blind_scoring_prompt(
    envelope: BlindBatchEnvelope,
    steelman_map: Mapping[Any, Any],
    critique_map: Mapping[Any, Any],
) -> str:
    """Build the Stage 3 independent blinded 2D scoring prompt (Gemini x Claude).

    Combines each candidate-masked proposition with its mandatory Pass A (Steelman)
    and Pass B (Critique) artifacts, the orthogonal 2D rubric from
    `docs/methodology.md` §2.2, and the deterministic `CONSENSUS_STRENGTH_DECISION_TREE`
    with boundary tie-breakers (`high` vs `moderate`, `moderate` vs `contested`,
    `contested`/`moderate` vs `insufficient_data`) calibrated against v0.1.0 cross-model
    escalation patterns.

    Args:
        envelope: Candidate-free `BlindBatchEnvelope`.
        steelman_map: Mapping from `blind_id` (`str` or `UUID`) to Steelman output.
        critique_map: Mapping from `blind_id` (`str` or `UUID`) to Critique output.

    Returns:
        Formatted prompt string ready for independent Gemini Ultra & Claude Max scoring.

    Raises:
        KeyError: If any proposition's `blind_id` is missing from `steelman_map` or
            `critique_map`.
    """
    combined_items: list[dict[str, Any]] = []
    for prop in envelope.propositions:
        steelman = _lookup_blind_entry(steelman_map, prop.blind_id)
        critique = _lookup_blind_entry(critique_map, prop.blind_id)
        item = _serialize_proposition_for_prompt(prop)
        item["steelman_dossier"] = _normalize_prompt_artifact(steelman)
        item["critique_dossier"] = _normalize_prompt_artifact(critique)
        combined_items.append(item)

    payload_json = json.dumps(combined_items, indent=2, ensure_ascii=False)
    return (
        "# STAGE 3 — INDEPENDENT BLINDED 2D EMPIRICAL SCORING\n"
        f"Batch ID: {envelope.batch_id} | Schema: {envelope.schema_version} | "
        f"Instructions: {envelope.instructions_version}\n\n"
        "## Strict Blind-Protocol & Epistemic Rules\n"
        "1. Candidate identity is strictly redacted. NEVER speculate about the speaker.\n"
        "2. Grounding gate: rely EXCLUSIVELY on the provided `grounded_citations`.\n"
        "3. Orthogonal 2D Rubric (`docs/methodology.md` §2.2):\n"
        "   - Dimension A — `empirical_support_score` in [0, 100] (or `null` ONLY when "
        "`consensus_strength` is `insufficient_data`):\n"
        "     * 0–19: Contradicted (`contradicted`)\n"
        "     * 20–39: Mostly Contradicted (`mostly_contradicted`)\n"
        "     * 40–59: Mixed / Nuanced (`mixed_nuanced`)\n"
        "     * 60–79: Mostly Supported (`mostly_supported`)\n"
        "     * 80–100: Supported (`supported`)\n"
        "4. Tier 4 think tanks can NEVER alone override Tier 1–2 evidence.\n\n"
        f"{CONSENSUS_STRENGTH_DECISION_TREE}\n\n"
        "## Input Propositions + Adversarial Dossiers (JSON)\n"
        f"```json\n{payload_json}\n```\n\n"
        "## Required Output Format (Strict JSON only)\n"
        "Note: when `consensus_strength` is `insufficient_data`, set "
        "`empirical_support_score` to JSON `null`.\n"
        "```json\n"
        "{\n"
        f'  "batch_id": "{envelope.batch_id}",\n'
        '  "stage": "blind_scoring",\n'
        '  "model_id": "<exact-model-identifier>",\n'
        '  "items": [\n'
        "    {\n"
        '      "blind_id": "<uuid>",\n'
        '      "empirical_support_score": 0.0,\n'
        '      "consensus_strength": "high|moderate|contested|insufficient_data",\n'
        '      "synthesis": {"fr": "...", "en": "..."},\n'
        '      "steelman": {"fr": "...", "en": "..."},\n'
        '      "counter_evidence": {"fr": "...", "en": "..."},\n'
        '      "schools_of_thought": [],\n'
        '      "cited_ids": ["<citation_id>"]\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
    )


def build_reconciliation_prompt(disputed_items: Sequence[Mapping[str, Any]]) -> str:
    """Build the Stage 4 escalated reconciliation prompt for cross-model disagreements.

    Triggered whenever Gemini and Claude blinded passes diverge by `|ΔS| > 15.0`
    points or assign different `consensus_strength` levels (`docs/methodology.md` §4).
    Embeds the exact same deterministic `CONSENSUS_STRENGTH_DECISION_TREE` and
    boundary tie-breakers used in Stage 3 blind scoring.

    Args:
        disputed_items: Non-empty sequence of blinded disagreement payloads containing
            at least `blind_id`, `neutral_proposition`, `gemini_result`, and `claude_result`
            (plus optional `score_delta`, `grounded_citations`, `steelman`, `counter_evidence`).

    Returns:
        Formatted prompt string for candidate-blind adversarial reconciliation.

    Raises:
        ValueError: If `disputed_items` is empty.
    """
    if not disputed_items:
        raise ValueError("disputed_items must contain at least one disputed proposition")

    normalized = [_normalize_prompt_artifact(item) for item in disputed_items]
    payload_json = json.dumps(normalized, indent=2, ensure_ascii=False)
    return (
        "# STAGE 4 — ESCALATED BLINDED CROSS-MODEL RECONCILIATION\n"
        f"Disagreement Trigger: |ΔS| > {DISAGREEMENT_THRESHOLD:.1f} points or "
        "consensus_strength mismatch\n\n"
        "## Reconciliation Protocol Rules\n"
        "1. Candidate identity remains strictly concealed. Do NOT attempt attribution.\n"
        "2. Diagnose the exact epistemic source of divergence between Judge A (Gemini) "
        "and Judge B (Claude): evidence tier weighting, denominator/base-year/perimeter "
        "scope, indicator definition, ungrounded assumption, or genuine scientific "
        "disagreement.\n"
        "3. Resolve `reconciled_consensus` strictly using the Dimension B Decision Tree "
        "and Boundary Tie-Breakers below (never split the difference arbitrarily).\n"
        "4. If divergence reflects genuine active disagreement among >= 2 Tier 1–3 "
        "empirical schools on the core mechanism, classify `reconciled_consensus` as "
        "`contested` and document at least 2 distinct `schools_of_thought` referencing "
        "verified `citation_ids`.\n"
        "5. If neither judge has grounded Tier 1–3 evidence directly evaluating the "
        "proposition's stated scope/perimeter, classify `reconciled_consensus` as "
        "`insufficient_data` and set `reconciled_score: null`.\n"
        "6. Document the exact tie-breaker rationale transparently in bilingual "
        "`reconciliation_notes`.\n\n"
        f"{CONSENSUS_STRENGTH_DECISION_TREE}\n\n"
        "## Disputed Blinded Items (JSON)\n"
        f"```json\n{payload_json}\n```\n\n"
        "## Required Output Format (Strict JSON only)\n"
        "Note: when `reconciled_consensus` is `insufficient_data`, set "
        "`reconciled_score` to JSON `null`.\n"
        "```json\n"
        "{\n"
        '  "stage": "reconciliation",\n'
        '  "items": [\n'
        "    {\n"
        '      "blind_id": "<uuid>",\n'
        '      "reconciled_score": 0.0,\n'
        '      "reconciled_consensus": "high|moderate|contested|insufficient_data",\n'
        '      "reconciliation_notes": {"fr": "...", "en": "..."},\n'
        '      "synthesis": {"fr": "...", "en": "..."},\n'
        '      "schools_of_thought": []\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "```\n"
    )


# ---------------------------------------------------------------------------
# Stage 4 Cross-Model Score Reconciliation
# ---------------------------------------------------------------------------


def _extract_model_score(result: Mapping[str, Any], label: str) -> float:
    """Extract numeric empirical support score from a model result dict."""
    for key in ("empirical_support_score", "score", f"{label}_score"):
        if key in result and result[key] is not None:
            val = result[key]
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise TypeError(f"{label} score must be numeric, got {type(val).__name__}")
            return float(val)
    raise ValueError(
        f"{label}_result must include a numeric 'empirical_support_score' or 'score'"
    )


def _extract_model_consensus(result: Mapping[str, Any], label: str) -> ConsensusStrength:
    """Extract `ConsensusStrength` from a model result dict."""
    for key in ("consensus_strength", "consensus", f"{label}_consensus"):
        if key in result and result[key] is not None:
            val = result[key]
            return val if isinstance(val, ConsensusStrength) else ConsensusStrength(str(val))
    raise ValueError(
        f"{label}_result must include 'consensus_strength' or 'consensus'"
    )


def _extract_model_id(result: Mapping[str, Any], label: str) -> str | None:
    """Extract optional model identifier string from a model result dict."""
    for key in ("model_id", f"{label}_model_id"):
        val = result.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return None


def reconcile_cross_model_scores(
    gemini_result: Mapping[str, Any],
    claude_result: Mapping[str, Any],
    threshold: float = DISAGREEMENT_THRESHOLD,
) -> tuple[CrossModelScores, bool]:
    """Compare blinded Gemini and Claude scores and determine escalation status.

    Computes `|ΔS| = round(|gemini_score - claude_score|, 4)` and flags escalation
    whenever `|ΔS| > threshold` (default `15.0`) or `gemini_consensus != claude_consensus`.
    When both model families agree, records the reconciled midpoint score and agreed
    consensus in bilingual `reconciliation_notes` (and returns `needs_escalation=False`).

    Args:
        gemini_result: Blinded Gemini scoring dict containing `empirical_support_score`
            (or `score`), `consensus_strength` (or `consensus`), and optional `model_id`.
        claude_result: Blinded Claude scoring dict with the same fields.
        threshold: Maximum tolerated score difference before escalation (default `15.0`).
            Must satisfy `0.0 <= threshold <= DISAGREEMENT_THRESHOLD` (`15.0`) so callers
            may tighten, but never relax, the Methodology §4 escalation ceiling.

    Returns:
        Tuple of `(CrossModelScores, needs_escalation)` where `needs_escalation` always
        equals `CrossModelScores.reconciliation_triggered`.

    Raises:
        TypeError: If `threshold` is boolean or non-numeric.
        ValueError: If `threshold` is non-finite, negative, exceeds
            `DISAGREEMENT_THRESHOLD`, or required score/consensus fields are invalid.
    """
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise TypeError(f"Disagreement threshold must be numeric, got {type(threshold).__name__}")
    if math.isnan(threshold) or math.isinf(threshold) or threshold < 0.0:
        raise ValueError(f"Disagreement threshold must be finite and >= 0, got {threshold!r}")
    if threshold > DISAGREEMENT_THRESHOLD:
        raise ValueError(
            f"Disagreement threshold ({threshold}) cannot exceed the Methodology §4 ceiling "
            f"of {DISAGREEMENT_THRESHOLD}"
        )

    gemini_score = _extract_model_score(gemini_result, "gemini")
    claude_score = _extract_model_score(claude_result, "claude")
    gemini_consensus = _extract_model_consensus(gemini_result, "gemini")
    claude_consensus = _extract_model_consensus(claude_result, "claude")

    score_delta = round(abs(gemini_score - claude_score), 4)
    score_exceeded = score_delta > threshold
    consensus_mismatch = gemini_consensus != claude_consensus
    needs_escalation = score_exceeded or consensus_mismatch
    reconciliation_triggered = needs_escalation

    if needs_escalation:
        reasons_fr: list[str] = []
        reasons_en: list[str] = []
        if score_exceeded:
            delta_fr = format_french_number(score_delta, decimals=1)
            thresh_fr = format_french_number(threshold, decimals=1)
            reasons_fr.append(f"|ΔS| = {delta_fr} > {thresh_fr} points")
            reasons_en.append(f"|ΔS| = {score_delta:.1f} > {threshold:.1f} points")
        if consensus_mismatch:
            reasons_fr.append(
                f"désaccord de consensus ({gemini_consensus.value} vs {claude_consensus.value})"
            )
            reasons_en.append(
                f"consensus mismatch ({gemini_consensus.value} vs {claude_consensus.value})"
            )
        notes = BilingualText(
            fr=(
                f"Réconciliation escaladée déclenchée{NNBSP}: "
                + f"{NNBSP}; ".join(reasons_fr)
                + "."
            ),
            en="Escalated reconciliation triggered: " + "; ".join(reasons_en) + ".",
        )
    else:
        reconciled_score = round((gemini_score + claude_score) / 2.0, 2)
        delta_fr = format_french_number(score_delta, decimals=1)
        thresh_fr = format_french_number(threshold, decimals=1)
        score_fr = format_french_number(reconciled_score, decimals=2)
        notes = BilingualText(
            fr=(
                f"Accord inter-modèles (|ΔS| = {delta_fr} <= {thresh_fr}){NNBSP}: "
                f"score réconcilié = {score_fr}, "
                f"consensus = {gemini_consensus.value}."
            ),
            en=(
                f"Cross-model agreement (|ΔS| = {score_delta:.1f} <= {threshold:.1f}): "
                f"reconciled score = {reconciled_score:.2f}, "
                f"consensus = {gemini_consensus.value}."
            ),
        )

    cross_model = CrossModelScores(
        gemini_score=gemini_score,
        claude_score=claude_score,
        gemini_consensus=gemini_consensus,
        claude_consensus=claude_consensus,
        score_delta=score_delta,
        reconciliation_triggered=reconciliation_triggered,
        reconciliation_notes=notes,
        gemini_model_id=_extract_model_id(gemini_result, "gemini"),
        claude_model_id=_extract_model_id(claude_result, "claude"),
    )
    return cross_model, needs_escalation


def compute_reconciled_verdict(
    cross_model: CrossModelScores,
) -> tuple[float, ConsensusStrength]:
    """Compute the reconciled `(score, consensus_strength)` for an agreed cross-model pair.

    Args:
        cross_model: Validated `CrossModelScores` from `reconcile_cross_model_scores`.

    Returns:
        Tuple of `(midpoint_score, agreed_consensus)`.

    Raises:
        EscalationRequiredError: If `cross_model.reconciliation_triggered` is `True` or
            consensus levels disagree, meaning automatic averaging is forbidden.
    """
    if (
        cross_model.reconciliation_triggered
        or cross_model.gemini_consensus != cross_model.claude_consensus
    ):
        raise EscalationRequiredError(
            "Cannot auto-reconcile disputed cross-model scores; run Stage 4 "
            "reconciliation pass first"
        )
    midpoint = round((cross_model.gemini_score + cross_model.claude_score) / 2.0, 2)
    return midpoint, cross_model.gemini_consensus


# ---------------------------------------------------------------------------
# Stage 5 Identity Re-Linking (Post-Lock Strict Validation)
# ---------------------------------------------------------------------------


def load_relink_vault(vault_path: Path) -> dict[str, dict[str, Any]]:
    """Load and normalize the private `relink_vault.json` mapping."""
    resolved = _resolve_vault_file(vault_path)
    if not resolved.is_file():
        raise FileNotFoundError(f"Relink vault file not found: {resolved}")
    raw = json.loads(resolved.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise RelinkIntegrityError("Relink vault JSON root must be a mapping keyed by blind_id")

    entries = raw.get("entries") if "entries" in raw and isinstance(raw["entries"], dict) else raw
    normalized: dict[str, dict[str, Any]] = {}
    for key, value in entries.items():
        if not isinstance(value, dict):
            raise RelinkIntegrityError(f"Vault entry for {key!r} must be a JSON object")
        canonical_key = str(UUID(str(key)))
        normalized[canonical_key] = value
    return normalized


def _normalize_blind_keyed_map(mapping: Mapping[Any, Any]) -> dict[str, Any]:
    """Normalize a `blind_id`-keyed mapping to canonical lowercase UUID strings."""
    normalized: dict[str, Any] = {}
    for key, value in mapping.items():
        canonical = str(UUID(str(key)))
        if canonical in normalized:
            raise RelinkIntegrityError(f"Duplicate blind_id key {canonical!r}")
        normalized[canonical] = value
    return normalized


def relink_locked_evaluations(
    evaluations_by_blind_id: Mapping[Any, ClaimEvaluation | Mapping[str, Any] | None],
    citations_by_blind_id: Mapping[Any, Sequence[Citation | Mapping[str, Any]]],
    vault_path: Path,
    *,
    require_complete_vault: bool = True,
) -> list[Claim]:
    """Re-attach locked blinded evaluations and citations to candidate identities.

    Enforces strict ordering:
    1. Loads private `relink_vault.json` and verifies every provided `blind_id` belongs
       to the vault (and, when `require_complete_vault=True`, that every verifiable vault
       entry has a locked evaluation).
    2. Performs an explicit zero-normative-scoring check (`NormativeScoringError` if any
       `normative_value` entry carries a non-`None` evaluation).
    3. Validates every `ClaimEvaluation` and `Citation` through strict Pydantic v2 models
       BEFORE re-attaching candidate identity fields.
    4. Constructs and validates immutable `Claim` records (enforcing Tier 1–2 / Tier 1–3
       evidence rules, contested schools-of-thought citation integrity, and bilingual parity).

    Args:
        evaluations_by_blind_id: Mapping of `blind_id` (`str` or `UUID`) to locked
            `ClaimEvaluation` (or `None` for unscored normative records).
        citations_by_blind_id: Mapping of `blind_id` (`str` or `UUID`) to verified
            `Citation` sequences.
        vault_path: Path to the private `relink_vault.json` written by `create_blind_batch`.
        require_complete_vault: If `True` (default), raises `RelinkIntegrityError` if any
            verifiable vault entry is missing from `evaluations_by_blind_id`.

    Returns:
        List of strictly validated `Claim` instances in deterministic vault order.

    Raises:
        FileNotFoundError: If `vault_path` does not exist.
        RelinkIntegrityError: If unknown `blind_id`s are provided or required vault
            entries are missing.
        NormativeScoringError: If an empirical evaluation is supplied for a
            `normative_value` claim.
        pydantic.ValidationError: If any evaluation, citation, or assembled `Claim` fails
            Pydantic v2 epistemic schema validation.
    """
    vault = load_relink_vault(vault_path)
    eval_map = _normalize_blind_keyed_map(evaluations_by_blind_id)
    cit_map = _normalize_blind_keyed_map(citations_by_blind_id)

    unknown_evals = set(eval_map) - set(vault)
    if unknown_evals:
        raise RelinkIntegrityError(
            f"evaluations_by_blind_id contains unknown blind_ids not in vault: "
            f"{sorted(unknown_evals)}"
        )

    unknown_cits = set(cit_map) - set(vault)
    if unknown_cits:
        raise RelinkIntegrityError(
            f"citations_by_blind_id contains unknown blind_ids not in vault: "
            f"{sorted(unknown_cits)}"
        )

    # First pass: strict blind-side validation & zero-normative-scoring gate
    validated_bundles: list[tuple[str, dict[str, Any], ClaimEvaluation | None, list[Citation]]] = []
    for blind_id_str, record in vault.items():
        claim_type = ClaimType(record["claim_type"])
        has_eval_key = blind_id_str in eval_map

        if claim_type == ClaimType.NORMATIVE_VALUE:
            raw_eval = eval_map.get(blind_id_str)
            if raw_eval is not None:
                raise NormativeScoringError(
                    f"Normative claim {record.get('claim_id')!r} (blind_id={blind_id_str}) "
                    "must never receive an empirical evaluation"
                )
            validated_eval: ClaimEvaluation | None = None
        else:
            if not has_eval_key:
                if require_complete_vault:
                    raise RelinkIntegrityError(
                        f"Missing locked evaluation for verifiable blind_id {blind_id_str!r} "
                        f"(claim_id={record.get('claim_id')!r})"
                    )
                continue
            raw_eval = eval_map[blind_id_str]
            if raw_eval is None:
                raise RelinkIntegrityError(
                    f"Verifiable blind_id {blind_id_str!r} cannot be relinked with evaluation=None"
                )
            validated_eval = (
                raw_eval
                if isinstance(raw_eval, ClaimEvaluation)
                else ClaimEvaluation.model_validate(raw_eval)
            )

        raw_citations = cit_map.get(blind_id_str, ())
        validated_citations = [
            cit if isinstance(cit, Citation) else Citation.model_validate(cit)
            for cit in raw_citations
        ]
        validated_bundles.append((blind_id_str, record, validated_eval, validated_citations))

    # Second pass: re-attach validated blind dossiers to candidate identities
    claims: list[Claim] = []
    for blind_id_str, record, validated_eval, validated_citations in validated_bundles:
        claim = Claim(
            id=record["claim_id"],
            blind_id=UUID(blind_id_str),
            candidate_id=record["candidate_id"],
            domain=PolicyDomain(record["domain"]),
            source_type=ClaimSourceType(record["source_type"]),
            claim_type=ClaimType(record["claim_type"]),
            verbatim_quote_fr=record["verbatim_quote_fr"],
            verbatim_quote_en=record["verbatim_quote_en"],
            source_url=record["source_url"],
            archive_url=record.get("archive_url"),
            youtube_video_id=record.get("youtube_video_id"),
            youtube_timestamp_seconds=record.get("youtube_timestamp_seconds"),
            statement_date=_parse_statement_date(record["statement_date"]),
            neutral_proposition=BilingualText.model_validate(record["neutral_proposition"]),
            evaluation=validated_eval,
            citations=validated_citations,
        )
        claims.append(claim)

    return claims


__all__ = [
    "CONSENSUS_STRENGTH_DECISION_TREE",
    "DEFAULT_IDENTITY_TOKENS",
    "EscalationRequiredError",
    "IdentityLeakError",
    "NormativeScoringError",
    "RelinkIntegrityError",
    "assert_no_identity_leak",
    "build_blind_scoring_prompt",
    "build_critique_prompt",
    "build_framing_neutralization_prompt",
    "build_reconciliation_prompt",
    "build_steelman_prompt",
    "compute_reconciled_verdict",
    "create_blind_batch",
    "find_identity_leaks",
    "load_relink_vault",
    "reconcile_cross_model_scores",
    "relink_locked_evaluations",
]
