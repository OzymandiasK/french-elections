# `french-elections` Pipeline

Local Python data-engineering, citation verification, blinded adversarial evaluation, and self-audit pipeline for **France 2027 — Bas les masques** (`french-elections`).

All constants, schemas, and epistemic gates in this package mirror the foundational project specifications:
- [`docs/architecture.md`](../docs/architecture.md)
- [`docs/methodology.md`](../docs/methodology.md)
- [`docs/decisions.md`](../docs/decisions.md) (`D01–D39`)
- [`docs/phase1-pipeline.md`](../docs/phase1-pipeline.md) (detailed CLI & Gemini × Claude handoff runbook)
- [`data/README.md`](../data/README.md) (corpus inventory, schemas & zero-hallucination policy)

---

## 1. Environment Setup (`uv`)

This package requires **Python >= 3.12** and is managed exclusively with [`uv`](https://docs.astral.sh/uv/) (never global `pip install`).

```bash
cd pipeline
uv sync
```

Common commands:

```bash
# Run full cross-file corpus, Loi 1977, citation & FR micro-typography gate (9/9 gates)
cd pipeline && uv run fe-pipeline validate-all

# Run deterministic offline unit & CLI test suite (414 tests)
cd pipeline && uv run pytest -q

# Run linter
cd pipeline && uv run ruff check src tests

# CLI entry point (french_elections.cli:app)
cd pipeline && uv run fe-pipeline --help
```

---

## 2. Module Map (Phase 1 — Built & Verified)

| Module | Status | Responsibility |
|---|---|---|
| `src/french_elections/config.py` | Ready (Verified) | Methodology constants (polling thresholds, consensus weights, quiz & privacy thresholds) and canonical repo/data `Path` constants (zero filesystem side effects on import). |
| `src/french_elections/schemas.py` | Ready (Verified) | Strict Pydantic v2 contracts (`extra="forbid"`) for candidates, polls, claims, 2D evaluations, 4-tier citations, topic briefs, adaptive quiz items, blinded LLM batch envelopes, self-audit reports, portrait credits, and editorial annotations. |
| `src/french_elections/typography.py` | Ready (Verified) | *Imprimerie nationale* French micro-typography formatter & linter (`\u202F` before `: ; ! ? %`, `«\u202F...\u202F»`, French decimal/thousands formatting, URL/DOI/timestamp-safe `check_french_typography`). |
| `src/french_elections/portraits.py` | Ready (Verified — `D19` & `D39`) | Parameterized editorial portrait printmaking engine (`enquete`, `revue`, `instrument`), Wikimedia Commons fetcher/manifest, and *Mode Masqué* archival Guilloché SVG seals (rendered `27` WebP plates + `26` seals `A`–`Z` in `data/portraits/`). |
| `src/french_elections/polls.py` | Ready (Verified) | *Commission des sondages* poll ingestion, *Loi du 19 juillet 1977* metadata validation, 90-day `D05` eligibility gating, and 21-day half-life recency weighting. |
| `src/french_elections/citations.py` | Ready (Verified) | Programmatic anti-hallucination citation gate (OpenAlex, Crossref, HAL, live HTTP, Wayback, passage overlap) and deterministic 4-tier evidence classifier (`D09`, `D14`). |
| `src/french_elections/ingestion/` | Ready (Verified) | Multi-source ingestion (`parliament.py`, `youtube.py`, `manifestos.py` for `D15`, `D16`, `D37`). |
| `src/french_elections/blinding.py` | Ready (Verified) | Candidate/party/slogan identity-leak detector, `0600` private relink vaults, Gemini × Claude `BlindBatchEnvelope` handoffs, and $\lvert \Delta S \rvert > 15$ reconciliation (`D12`, `D13`, `D34`). |
| `src/french_elections/veracity.py` | Ready (Verified) | Consensus-weighted veracity scoring (`1.0 / 0.6 / 0.25 / 0.0`) and `D23` compass filter lenses. |
| `src/french_elections/compass_math.py` | Ready (Verified) | Weighted 2D coordinate projection, CHES/MARPOR deltas, hybrid multi-dimensional L1 matching, variance-maximizing Deepen Precision selector, and CNIL `N >= 25` aggregate gating (`D20`, `D27`, `D29`, `D30`). |
| `src/french_elections/audits.py` | Ready (Verified) | Published Methodology-tab self-audit suite: Coverage Symmetry (`1 − Gini`), Calibration Benchmark drift, Counterfactual Left/Right Framing sensitivity, and exact Krippendorff's $\alpha$ (`D17`). |
| `src/french_elections/exports.py` | Ready (Verified) | Deterministic versioned JSON, CSV, Snappy Parquet, pure-ASCII BibTeX, APA 7th, and SHA-256 `manifest.json` open-data export bundles (`D18`, `D25`). |
| `src/french_elections/cli.py` | Ready (Verified) | Typer + Rich CLI exposed as `fe-pipeline` (`polls`, `citations`, `blind`, `youtube`, `audit`, `export`, `portraits`, `validate-all`). |

**Verification Status:** `414 / 414` deterministic offline unit & CLI tests passing across `9` test modules (`tests/test_*.py`), `ruff check src tests` clean, and `fe-pipeline validate-all` passing `9 / 9` integrity gates.

---

## 3. Schema Contracts & Epistemic Invariants

All models inherit from `StrictModel` (`extra="forbid"`, `validate_assignment=True`) so schema drift or unintended metadata leakage fails fast:

1. **Bilingual Parity (`D01`):** `BilingualText` enforces non-empty stripped `fr` and `en` strings across all published copy.
2. **Polling Legal Metadata (`D02`, `D05`):** `Poll` requires all *Loi du 19 juillet 1977* fields (`pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `sample_size`, `sampling_method`, `margin_of_error`), monotonic dates (`fieldwork_end >= fieldwork_start`), unique candidates per hypothesis, and total intentions $\le 105\%$.
3. **Claim Taxonomy & Veracity Exclusion (`D06`):** `Claim` with `claim_type=ClaimType.NORMATIVE_VALUE` **must** have `evaluation=None` and is rejected if inserted into `CandidateVeracitySummary.by_claim_type` or `BlindProposition`.
4. **2D Scoring Rubric (`D07`, `D08`):** `support_tier_from_score(score)` maps `[0, 20) → contradicted`, `[20, 40) → mostly_contradicted`, `[40, 60) → mixed_nuanced`, `[60, 80) → mostly_supported`, `[80, 100] → supported`. `ClaimEvaluation` and `CandidateVeracitySummary` enforce tier-score consistency and require `>= 2` `SchoolOfThought` entries whenever `consensus_strength == ConsensusStrength.CONTESTED` (`D10`).
5. **Four-Tier Evidence Pyramid (`D09`, `D14`):** `EvidenceTier` (`IntEnum` `1..4`) mandates bilingual `orientation_disclosure` on every Tier 4 citation. Evaluated claims with `HIGH` consensus require at least one Tier 1–2 citation; `MODERATE` requires at least one Tier 1–3 citation (Tier 4 alone can never substantiate high/moderate verdicts).
6. **Blinded Cross-Model Escalation (`D12`, `D13`):** `BlindProposition` physically omits candidate/party/quote fields (`extra="forbid"`) and enforces `metadata_redacted=True`. `CrossModelScores` auto-computes/validates `score_delta = |gemini_score - claude_score|` and mandates `reconciliation_triggered=True` whenever $|\Delta S| > 15.0$ or consensus levels differ.
7. **Compass & Adaptive Quiz (`D20`, `D27`, `D29`):** `CandidateCoordinates` and `AxisWeights` constrain `(x, y)` to `[-1, 1]`; `AxisWeights` forbids `(0, 0)`; `CandidateStance.stance` must lie on `{-1.0, -0.5, 0.0, 0.5, 1.0}` (or `None`) and cite at least one `source_url` or `linked_claim_id` when non-null.

---

## 4. Parallel Session Non-Interference & Git Workflow

- **Explicit staging only:** Always stage explicit file paths (`git add <file1> <file2> ...`). **Never** run `git add .` or `git add -A` so concurrent work in `mockups/` or root documentation is never inadvertently staged or overwritten.
- **No secrets, blind vaults, or caches in Git (`D03`, `D12`):** `.env`, `.env.*`, `infra/config.env`, `pipeline/.venv/`, `data/cache/`, and the entire `data/blind/` directory (envelopes, handoff prompts, `0600` `relink_vault.json`, and raw model score files) are ignored via `.gitignore` (and stripped from container builds via `.dockerignore`).
- **Verification before commit:** Run `uv run pytest -q`, `uv run ruff check src tests`, and `uv run fe-pipeline validate-all` inside `pipeline/` before committing any pipeline or corpus change.
