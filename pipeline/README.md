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
# Run full cross-file corpus (108 claims, 108 archived), Loi 1977, Contract A, 40/40 stances, provenance & FR typography gate (11/11 gates)
cd pipeline && uv run fe-pipeline validate-all

# Run deterministic offline unit & CLI test suite (534 tests)
cd pipeline && uv run pytest -q

# Run linter
cd pipeline && uv run ruff check src tests

# CLI entry point (french_elections.cli:app)
cd pipeline && uv run fe-pipeline --help
```

---

## 2. Module Map (`v0.2.0` Phase 7B — Built & Verified)

| Module | Status | Responsibility |
|---|---|---|
| `src/french_elections/config.py` | Ready (Verified) | Methodology constants (polling thresholds, consensus weights, Core-15/Deepen-25 quiz counts, `MIN_DEEPEN_STANCE_VARIANCE = 0.15`, privacy thresholds) and canonical repo/data `Path` constants (zero filesystem side effects on import). |
| `src/french_elections/schemas.py` | Ready (Verified) | Strict Pydantic v2 contracts (`extra="forbid"`) for candidates, polls, claims (with `ClaimRevision` longitudinal `revisions[]`), 2D evaluations, 4-tier citations, topic briefs, adaptive quiz items (`QuizTier` `core_15`/`deepen_pool`, `StancesSeedTier` `core_15`/`deepen_pool`/`all_40`), blinded LLM batch envelopes, self-audit reports, portrait credits, and editorial annotations. |
| `src/french_elections/typography.py` | Ready (Verified) | *Imprimerie nationale* French micro-typography formatter & linter (`\u202F` before `: ; ! ? %`, `«\u202F...\u202F»`, French decimal/thousands formatting, URL/DOI/timestamp-safe `check_french_typography`). |
| `src/french_elections/portraits.py` | Ready (Verified — `D19` & `D39`) | Parameterized editorial portrait printmaking engine (`enquete`, `revue`, `instrument`), Wikimedia Commons fetcher/manifest, and *Mode Masqué* archival Guilloché SVG seals (rendered `27` WebP plates + `26` seals `A`–`Z` in `data/portraits/`). |
| `src/french_elections/polls.py` | Ready (Verified) | *Commission des sondages* poll ingestion, *Loi du 19 juillet 1977* metadata validation, 90-day `D05` primary-hypothesis eligibility gating (`require_primary_hypothesis=True` so undeclared alternative-hypothesis-only figures like `hollande` classify cleanly as `non_qualified` while preserving scenario bounds/notes), and 21-day half-life recency weighting. |
| `src/french_elections/citations.py` | Ready (Verified) | Programmatic anti-hallucination citation gate (OpenAlex, Crossref, HAL, live HTTP with AWS WAF/bot-challenge detection, optional EU Publications Office CELLAR REST/RDF fallback for `eur-lex.europa.eu` CELEX URLs, Wayback availability, passage overlap) and deterministic 4-tier evidence classifier with expanded official institutional Tier 2/3 domain registry (`+18` `TIER_2_DOMAINS`, `+2` `elysee.fr` constitutional `TIER_2_PATH_PREFIXES`, `+2` `TIER_3_WORKING_PAPER_DOMAINS`, `+1` `TIER_3_MACRO_MODEL_DOMAINS`, ECHR/CEDH venue patterns; `D09`, `D14`). |
| `src/french_elections/ingestion/` | Ready (Verified) | Multi-source ingestion (`parliament.py`, `youtube.py`, `manifestos.py` for `D15`, `D16`, `D37`). |
| `src/french_elections/blinding.py` | Ready (Verified) | Candidate/party/slogan identity-leak detector, `0600` private relink vaults, Stage-1 framing neutralizer & `CONSENSUS_STRENGTH_DECISION_TREE`, Gemini × Claude `BlindBatchEnvelope` handoffs, and $\lvert \Delta S \rvert > 15$ reconciliation (`D12`, `D13`, `D34`). |
| `src/french_elections/veracity.py` | Ready (Verified) | Consensus-weighted veracity scoring (`1.0 / 0.6 / 0.25 / 0.0`) and `D23` compass filter lenses. |
| `src/french_elections/compass_math.py` | Ready (Verified) | Weighted 2D coordinate projection, CHES/MARPOR deltas, directional candidate matching with a coverage rule (`D48`) (`rank_candidate_matches`), variance-maximizing Deepen Precision selector (`select_next_deepen_item`), and CNIL `N >= 25` aggregate gating (`D20`, `D27`, `D29`, `D30`). |
| `src/french_elections/audits.py` | Ready (Verified) | Published Methodology-tab self-audit suite: Coverage Symmetry (`1 − Gini`, distinguishing blocking gaps from non-blocking `partial_program:` notes via `candidate_documented_domains`), Contract A nullable Calibration Benchmark drift (`strict_contract_a=True`), nullable-pair Counterfactual Left/Right Framing sensitivity, and exact Krippendorff's $\alpha$ (`D17`). |
| `src/french_elections/exports.py` | Ready (Verified) | Deterministic versioned JSON, CSV, Snappy Parquet, pure-ASCII BibTeX, APA 7th, and SHA-256 `manifest.json` open-data export bundles (`v0.2.0`: `15` files, `777` unique citations, `0` SHA-256 mismatches; `D18`, `D25`). |
| `src/french_elections/cli.py` | Ready (Verified) | Typer + Rich CLI exposed as `fe-pipeline` (`polls`, `citations` with `--cellar-fallback/--no-cellar-fallback`, `blind`, `youtube`, `audit run` with `--documented-domains` & Contract A nullable framing support, `export`, `portraits`, `validate-all` across 11 integrity gates). |

**Verification Status (`v0.2.0`):** `534 / 534` deterministic offline unit & CLI tests passing across `9` test modules (`tests/test_*.py`), `ruff check src tests` clean, `fe-pipeline validate-all` passing `11 / 11` integrity gates (`claims=108 (108 archived, 32 revisions)`), and `fe-pipeline citations verify ../data/processed/claims.json --dry-run` passing `802 / 802` (`0` failed).

### `v0.2.0` Stage-4 Blind Adjudication & Stage-5 Relink Summary
- **Batch 002 Live `CitationGate` (`cellar_fallback=True`, `76/76` claims each):** Claude (`claude-opus-5-5`) **`271/288` passed (`94.10%`, `+76` rescued by the expanded Tier 2/3 registry, `15/15` CELEX URLs incl. `13` via `eurlex_cellar`, `0` dead/fabricated, `0` artificial `insufficient_data` downgrades)**; Gemini (`gemini-4-neon-xhigh`) **`280/289` passed (`96.89%`, `10/10` CELEX rescued via `eurlex_cellar`, `0` claim downgrades)**.
- **Batch 002 Stage-4 Blind Adjudication (`batch-2026-12-16-002`, `76/76` locked):** Pre-reconciliation IRR (`68` doubly-numeric pairs + `8` single-null mismatches): Krippendorff’s $\alpha = \mathbf{0.9101}$ interval / `0.8962` ordinal (PASS $\ge 0.67$), mean $|\Delta S| = 7.99$ pts, `34/76` (`44.74%`) escalated vs. `42/76` agreed. Post-reconciliation IRR: Gemini vs. locked $\alpha = \mathbf{0.9751}$, Claude vs. locked $\alpha = \mathbf{0.9772}$; `526` deduplicated Batch 002 verified citations (`0` identity leaks, `0` FR typography issues).
- **Stage-5 Relink & Combined `audit-v0.2.0`:** Merged `32` Batch 001 + `76` Batch 002 = **`108` verified claims** in `data/processed/claims.json` (`108/108` Wayback `archive_url`s, `16/16` YouTube timestamped claims, `802` claim-attached verified citations; `777` unique citations in `data/exports/v0.2.0/`). Combined IRR across `99` doubly-numeric pairs: Krippendorff’s $\alpha = \mathbf{0.9037}$ (PASS, `mean |ΔS| = 8.39`, bias `+0.66`, escalation `43.4%`); 12-candidate Coverage Symmetry **`0.8776`** (PASS, `0` blocking gaps, `1` transparent partial-program note for `riner` `4/8` domains via `audit run --documented-domains`).

---

## 3. Schema Contracts & Epistemic Invariants

All models inherit from `StrictModel` (`extra="forbid"`, `validate_assignment=True`) so schema drift or unintended metadata leakage fails fast:

1. **Bilingual Parity (`D01`):** `BilingualText` enforces non-empty stripped `fr` and `en` strings across all published copy.
2. **Polling Legal Metadata & `D05` Primary-Hypothesis Gate (`D02`, `D05`):** `Poll` requires all *Loi du 19 juillet 1977* fields (`pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `sample_size`, `sampling_method`, `margin_of_error`), monotonic dates (`fieldwork_end >= fieldwork_start`), unique candidates per hypothesis, and total intentions $\le 105\%$. `evaluate_candidate_eligibility()` / `aggregate_all_candidates()` enforce `require_primary_hypothesis=True` by default so undeclared figures tested solely in alternative hypotheses (e.g. `hollande`) remain `non_qualified` while preserving their alternative-hypothesis polling bounds and bilingual `scenario_notes`.
3. **Claim Taxonomy & Veracity Exclusion (`D06`):** `Claim` with `claim_type=ClaimType.NORMATIVE_VALUE` **must** have `evaluation=None` and is rejected if inserted into `CandidateVeracitySummary.by_claim_type` or `BlindProposition`. `Claim.revisions[]` enforces strict `ClaimRevision` entries (`D16`) whenever archival snapshots or `D15` provenance metadata are updated.
4. **2D Scoring Rubric & Contract A Nullable Calibration (`D07`, `D08`, `D17`):** `support_tier_from_score(score)` maps `[0, 20) → contradicted`, `[20, 40) → mostly_contradicted`, `[40, 60) → mixed_nuanced`, `[60, 80) → mostly_supported`, `[80, 100] → supported`. `ClaimEvaluation` and `CandidateVeracitySummary` enforce tier-score consistency and require `>= 2` `SchoolOfThought` entries whenever `consensus_strength == ConsensusStrength.CONTESTED` (`D10`). Under Contract A (`evaluate_calibration_benchmark_detailed(..., strict_contract_a=True)` and `validate-all`), calibration items with `expected_consensus_strength == "insufficient_data"` (`cal-12`, `cal-22`, `cal-25`) require simultaneously `null` `expected_support_min`, `expected_support_max`, and `expected_support_tier`, scoring `0.0` error on `null` abstention and incurring `NULL_VS_NUMERIC_PENALTY = 100.0` on null-vs-numeric mismatches (and symmetrically in `evaluate_counterfactual_framing_detailed`).
5. **Four-Tier Evidence Pyramid, Expanded Official Domain Registry & EU Publications Office CELLAR Fallback (`D09`, `D14`):** `EvidenceTier` (`IntEnum` `1..4`) mandates bilingual `orientation_disclosure` on every Tier 4 citation. Evaluated claims with `HIGH` consensus require at least one Tier 1–2 citation; `MODERATE` requires at least one Tier 1–3 citation (Tier 4 alone can never substantiate high/moderate verdicts). In `v0.2.0`, `citations.py` expanded its official institutional registry (`+18` `TIER_2_DOMAINS` incl. `senat.fr`, `service-public.gouv.fr`, `nato.int`, `echr.coe.int`, `europarl.europa.eu`, `igas.gouv.fr`, `ansm.sante.fr`, `juricaf.org`; `+2` `TIER_2_PATH_PREFIXES` restricting `elysee.fr` Tier 2 status strictly to constitutional text paths; `+2` `TIER_3_WORKING_PAPER_DOMAINS` `povertyactionlab.org`/`edworkingpapers.com`; `+1` `TIER_3_MACRO_MODEL_DOMAINS` `who.int`; plus ECHR/CEDH venue patterns) while strictly retaining `5` advocacy, news, and mirror domains (`ordre-infirmiers.fr`, `sistemapenale.it`, `banquedesterritoires.fr`, `kielinstitut.de`/`ifw-kiel.de`, `enssib.fr`) as Tier 4. For `eur-lex.europa.eu` CELEX citations encountering AWS WAF `202 Accepted` JS challenges, `403`, `429`, `5xx`, or WAF challenge HTML during `--live` verification, `CitationGate` (`enable_cellar_fallback=True`, CLI `--cellar-fallback/--no-cellar-fallback`) extracts canonical CELEX IDs via `extract_eurlex_celex_id()` and falls back to the official EU Publications Office CELLAR API (`https://publications.europa.eu/resource/celex/<CELEX_ID>`, percent-encoding `/` as `%2F` for treaties/protocols, bounded streaming up to `512 KB`, content negotiation for XHTML/HTML/XML/RDF), verifying HTTP `200 OK` non-empty legal content, running full passage/title overlap checks, recording `verification_source="eurlex_cellar"` + audit notes, preserving the canonical `eur-lex.europa.eu` URL, and strictly failing on CELLAR `404`/5xx/timeouts/empty/error responses.
6. **Blinded Cross-Model Escalation (`D12`, `D13`):** `BlindProposition` physically omits candidate/party/quote fields (`extra="forbid"`) and enforces `metadata_redacted=True`. `CrossModelScores` auto-computes/validates `score_delta = |gemini_score - claude_score|` and mandates `reconciliation_triggered=True` whenever $|\Delta S| > 15.0$ or consensus levels differ.
7. **Compass, 40/40 Adaptive Quiz Stances, `audit run` CLI & `validate-all` (`D17`, `D20`, `D27`, `D29`):** `CandidateCoordinates` and `AxisWeights` constrain `(x, y)` to `[-1, 1]`; `AxisWeights` forbids `(0, 0)`; `CandidateStance.stance` must lie on `{-1.0, -0.5, 0.0, 0.5, 1.0}` (or `None`) and cite at least one `source_url` or `linked_claim_id` when non-null. `fe-pipeline audit run` accepts `--documented-domains` (mapping partial-program candidate IDs to documented `PolicyDomain` lists so Coverage Symmetry separates blocking gaps from non-blocking `partial_program:` notes) and Contract A nullable (`float | None`) counterfactual framing pairs. `fe-pipeline validate-all` enforces `11/11` gates across `data/raw/`, `data/calibration/`, `data/seeds/`, and `data/processed/`, including merged `40/40` `candidate_stances_seed.json` (`quiz_tier="all_40"` alongside strict `QuizItem.tier` `core_15`/`deepen_pool`), `compute_item_stance_variance >= 0.15` across all `25/25` `deepen_pool` items, Contract A nullable calibration bands, processed `108`-claim `Claim` / `ClaimRevision` / `CandidatePolling` / Contract B `parliamentary_consistency.json` validation, and strict editorial *Imprimerie nationale* French micro-typography (excluding raw verbatim YouTube ASR caption telemetry `youtube_verification_audit` / `matched_text_fr`).

---

## 4. Parallel Session Non-Interference & Git Workflow

- **Explicit staging only:** Always stage explicit file paths (`git add <file1> <file2> ...`). **Never** run `git add .` or `git add -A` so concurrent work in `mockups/` or root documentation is never inadvertently staged or overwritten.
- **No secrets, blind vaults, or caches in Git (`D03`, `D12`):** `.env`, `.env.*`, `infra/config.env`, `pipeline/.venv/`, `data/cache/`, and the entire `data/blind/` directory (envelopes, handoff prompts, `0600` `relink_vault.json`, and raw model score files) are ignored via `.gitignore` (and stripped from container builds via `.dockerignore`).
- **Verification before commit:** Run `uv run pytest -q`, `uv run ruff check src tests`, and `uv run fe-pipeline validate-all` inside `pipeline/` before committing any pipeline or corpus change.
