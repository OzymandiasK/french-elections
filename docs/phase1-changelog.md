# Phase 1 Changelog & Release Summary

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Phase:** Phase 1 — Python Data Engineering, Blinded Verification Pipeline & Real 2027 Seed Corpus  
**Date:** 2026-12-15  
**Branch:** `main`  

> **Historical Milestone Record:** This document preserves the point-in-time Phase 1 release summary (`60dc598`). Subsequent milestones—locking *L’Enquête*, baking all `27` WebP plates + `26` Guilloché seals (`data/portraits/`), building the Phase 2 bilingual Next.js web app (`web/`), hardening `.gitignore` to exclude all of `data/blind/` & `infra/config.env`, and building/locally verifying Phase 3 (`infra/` + Firestore 10-shard adapter + standalone Docker)—are tracked in [`docs/changelog.md`](./changelog.md).  

---

## 1. Executive Summary

Phase 1 delivered the complete local Python (`uv`, Python `>= 3.12`, Pydantic v2, Polars, PyArrow, Pillow, NumPy, HTTPX, Typer, Rich, `yt-dlp`) data-engineering, anti-hallucination citation gate, blinded Gemini AI Ultra × Claude Max x5 adversarial verification workflow, spatial compass/quiz mathematics, self-audit suite, open-data exporters, and real live-verified 2027 French presidential seed datasets—all verified independently by two read-only verification agents (`verifier` and `verifier-2`) with zero hallucinations and zero regressions.

- **Test suite:** `414 / 414` unit & CLI tests passing (`0` warnings, `100%` offline deterministic).
- **Linter:** `ruff check src tests` — `All checks passed!`.
- **Data Integrity Gate:** `fe-pipeline validate-all` — `9 / 9 PASS` (`0` warnings, `0` failed, `0` skipped) across all `11` JSON seed/raw/calibration datasets, including `0` French *Imprimerie nationale* micro-typography issues.
- **Materialized Phase 1 Outputs:**
  - Processed polling snapshot as of `2026-12-15` (with `tondelier`, `ruffin`, `bouamrane` marked `withdrawn` per `D04`): [`data/processed/polls.json`](../data/processed/polls.json) and [`data/processed/candidates_polling.json`](../data/processed/candidates_polling.json).
  - Primed zero-leak Stage-3 blinded batch (`batch-2026-12-15-001`, 32 shuffled propositions, SHA-256 `547d52f1e7e2b0ad152c7eed9cb4894dafff85bafcf817d4ec841309615e80de`, `0` identity leaks; local-only inside gitignored `data/blind/`): `data/blind/batch_001_envelope.json`, `data/blind/prompts/batch-2026-12-15-001_steelman_prompt.md`, and `data/blind/prompts/batch-2026-12-15-001_critique_prompt.md`.
  - Private `0600` relink vault (`data/blind/relink_vault.json`) and the entire `data/blind/` directory are excluded from Git via [`.gitignore`](../.gitignore) (hardened in `0.7.0`) and from container builds via [`.dockerignore`](../.dockerignore) to guarantee strict anti-peek blinding.

---

## 2. Module & Test Inventory (`pipeline/`)

All modules live under [`pipeline/src/french_elections/`](../pipeline/src/french_elections/) with documentation in [`pipeline/README.md`](../pipeline/README.md) and [`docs/phase1-pipeline.md`](phase1-pipeline.md).

| Module(s) | Test Suite | Tests | Scope & Spec Alignment |
|---|---|---:|---|
| `config.py`, `schemas.py`, `typography.py`, `__init__.py` | `tests/test_schemas.py` | 53 | Methodology constants, strict Pydantic v2 models (`extra="forbid"`), 2D rubric & 4-tier pyramid invariants (`D01–D39`), *Imprimerie nationale* FR formatter & linter. |
| `portraits.py` | `tests/test_portraits.py` | 46 | Parameterized printmaking engine (`enquete`, `revue`, `instrument`; `copperplate`/`stipple`/`lithograph`), Wikimedia Commons fetcher/manifest (`D19`), and *Mode Masqué* archival Guilloché SVG seals (`D39`). |
| `polls.py` | `tests/test_polls.py` | 71 | Certified *Commission des sondages* canonicalization, Loi du 19 juillet 1977 metadata enforcement, rolling 90-day window, 21-day half-life decay, multi-hypothesis deduplication (`D04`, `D05`). |
| `citations.py` | `tests/test_citations.py` | 79 | Deterministic 4-tier classifier (`D09`), Crossref → OpenAlex DOI fallback, HAL search, live URL & passage overlap verification, Wayback lookup, hard `INSUFFICIENT_DATA` downgrade (`D14`). |
| `blinding.py`, `veracity.py` | `tests/test_blinding.py` | 38 | Candidate/party/slogan identity-leak detector, `0600` relink vault & SHA-256 `BlindBatchEnvelope` handoffs, $\lvert \Delta S \rvert > 15$ / consensus-mismatch reconciliation (`D12`, `D13`, `D34`), consensus-weighted veracity engine (`D07`, `D08`, `D23`). |
| `compass_math.py`, `audits.py` | `tests/test_compass_audits.py` | 24 | Weighted 2D coordinate projection, multi-dimensional L1 hybrid matching, variance-maximizing Deepen Precision selector, CNIL 20×20 grid & `N >= 25` privacy gates (`D20`, `D27`, `D29`, `D30`), Coverage Symmetry, Calibration Benchmark, Counterfactual Framing, and exact Krippendorff's $\alpha$ (`D17`). |
| `exports.py` | `tests/test_exports.py` | 21 | Deterministic UTF-8 JSON/CSV/Parquet (Snappy + Arrow metadata), 6-dimension claim filters, pure-ASCII BibTeX & APA 7th FR/EN bibliography exporters, SHA-256 release `manifest.json` (`D18`, `D25`). |
| `ingestion/{parliament,youtube,manifestos}.py` | `tests/test_ingestion.py` | 55 | Assemblée nationale 17e / Datan / Sénat / HowTheyVote / EP API v2 parsers & program-vs-votes comparator (`D15`), Gemini multimodal prompt + `yt-dlp` caption drift verifier & `youtube-nocookie.com` facade builder (`D37`), immutable longitudinal claim revisions (`D16`). |
| `cli.py` | `tests/test_cli.py` | 27 | Unified Typer + Rich `fe-pipeline` CLI (`polls`, `citations`, `blind`, `youtube`, `audit`, `export`, `portraits`, `validate-all`). |
| **Total** | **9 test suites** | **414** | **`414 passed`, `0 warnings`, `ruff check src tests` clean.** |

---

## 3. Live-Verified 2027 Datasets Summary (`data/`)

Complete schema and provenance rules live in [`data/README.md`](../data/README.md). Every external URL, DOI, parliamentary identifier, and Wikimedia Commons portrait was live-verified on `2026-12-15` (zero fabricated citations or synthetic poll figures):

| Dataset | File(s) | Verified Counts & Audit Highlights | Reference Doc |
|---|---|---|---|
| **2027 Polls & Candidate Roster** | [`data/raw/polls_2027_seed.json`](../data/raw/polls_2027_seed.json), [`data/raw/candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json) | **74** Loi 1977 first-round hypotheses across **22** waves (**17** in 90d window + **5** historical) from **8** certified institutes (`28/28` primary URLs HTTP 200); **26** real polled candidates (**12** active declared `D05` qualifiers + alt-only Hollande, **3** withdrawn: `tondelier`, `ruffin`, `bouamrane`). | [`docs/phase1-polls-sources.md`](phase1-polls-sources.md) |
| **Processed Polls Snapshot** | [`data/processed/polls.json`](../data/processed/polls.json), [`data/processed/candidates_polling.json`](../data/processed/candidates_polling.json) | Materialized `as_of=2026-12-15` via `fe-pipeline polls aggregate` (21-day half-life WAvg; top 5: `lepen` `31.42%`, `melenchon` `17.68%`, `lisnard` `14.00%`, `glucksmann` `10.67%`, `philippe` `8.46%`). | [`docs/phase1-pipeline.md`](phase1-pipeline.md) |
| **Open-Data & Media Registry** | [`data/raw/source_registry.json`](../data/raw/source_registry.json), [`data/raw/youtube_channel_roster.json`](../data/raw/youtube_channel_roster.json) | **21** live-verified APIs (`15` Citation Gate `D14` + `6` Parliamentary/EU `D15`); **16** balanced French YouTube channels + **5** `yt-dlp`-verified smoke-test videos (`D37`). | [`docs/phase1-source-registry.md`](phase1-source-registry.md) |
| **Parliamentary IDs & Portraits** | [`data/raw/parliamentary_ids.json`](../data/raw/parliamentary_ids.json), [`data/raw/portrait_sources.json`](../data/raw/portrait_sources.json) | **27** contenders mapped (`26/26` = `100%` polled coverage + `bertrand`): `27/27` Wikidata QIDs, `13` AN `PA...` IDs, `3` Sénat IDs, `6` EP MEP IDs, and **27/27** live-verified Wikimedia Commons portraits (`3` CC0, `7` CC BY, `15` CC BY-SA, `2` EP editorial reuse). | [`docs/phase1-source-registry.md`](phase1-source-registry.md) |
| **Epistemology & Psychometrics** | [`data/calibration/benchmark_claims.json`](../data/calibration/benchmark_claims.json), [`data/seeds/topic_briefs_seed.json`](../data/seeds/topic_briefs_seed.json), [`data/seeds/quiz_items_seed.json`](../data/seeds/quiz_items_seed.json) | **28** calibration benchmark claims (`D17`), **12** flagship 2027 topic briefs strictly Tier 1–3 (`D26`), **40** candidate-blind quiz items (`15 core_15` + `25 deepen_pool`, exact `sum(x)=0.0`, `sum(y)=0.0`, `0` identity leaks). **83 / 83** unique DOIs (`58/58`) & institutional URLs (`25/25`) live HTTP 200; **164 / 164** strict `schemas.Citation` validated. | [`docs/phase1-epistemology-design.md`](phase1-epistemology-design.md) |
| **Core-15 Candidate Stances & CHES Calibration** | [`data/seeds/candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json) | **180** slots (`12` active declared contenders × `15` items): **162** cited non-null stances (`145` unique live HTTP 200 URLs; `283` refs) + **18** honest `null` stances (`riner`: 11). CHES 2024/2019 cross-validation (`n=9`): Economic `X` Pearson **`r = 0.9592`**, GAL–TAN `Y` Pearson **`r = 0.9582`**. | [`docs/phase1-stances-calibration.md`](phase1-stances-calibration.md) |
| **Symmetric 8×4 Initial Claims & Primed Blind Batch** | [`data/raw/initial_claims_seed.json`](../data/raw/initial_claims_seed.json), local-only `data/blind/batch_001_envelope.json` & `data/blind/prompts/` (gitignored) | **32** real verbatim 2025–2026 claims (`8` contenders × `4` claims; `4` claims × `8` core domains; `30/30` live HTTP 200 URLs; `32/32` verbatim substring verified). Primed into `batch-2026-12-15-001` (`--shuffle-seed 2027`, **0** identity leaks across envelope and Steelman/Critique prompts). | [`docs/phase1-initial-claims.md`](phase1-initial-claims.md) |

---

## 4. Phase 1 Git Commit Log (`main`)

All commits were staged with explicit file paths only (never `git add .` / `git add -A`) by the single git-shepherd (`foundation`) after independent verification:

| Commit | Summary |
|---|---|
| `c0ac741` | `chore: initialize git repository with foundational specs` |
| `145eef6` | `feat(pipeline): scaffold uv package, Pydantic v2 schemas, and FR typography utilities` |
| `47c2a11` | `feat(pipeline): add parameterized editorial portrait and Guilloche seal engine` |
| `27ff04e` | `data(phase1): add live-verified source registry, parliamentary IDs, YouTube roster, and portrait credits` |
| `826de04` | `fix(pipeline): tighten CandidatePolling bounds, protect bare DOIs, sync README` |
| `4ace14a` | `feat(pipeline): implement blinded Gemini x Claude verification protocol and veracity engine` |
| `202194b` | `feat(pipeline): implement versioned JSON, CSV, Parquet, BibTeX, and APA open-data exporters` |
| `4d14988` | `feat(pipeline): implement compass/quiz math and epistemic self-audit suite` |
| `347853d` | `feat(pipeline): implement polling eligibility and recency-weighted aggregator` |
| `d54f7d9` | `fix(data): align dupont-aignan slug, relative doc links, and YouTube roster summary` |
| `4999571` | `feat(pipeline): implement programmatic citation gate and 4-tier evidence classifier` |
| `f92c7dd` | `data(phase1): add 74 verified 2025-2026 presidential poll waves and 26 candidate seeds` |
| `6b99946` | `feat(pipeline): add parliament, YouTube yt-dlp verifier, and manifesto ingestion modules` |
| `d043282` | `fix(pipeline): enforce threshold ceiling in reconcile_cross_model_scores` |
| `6de1230` | `fix(pipeline): harden DOI dedup, APA 7th FR formatting, BibTeX symbols, and surname sorting` |
| `1914589` | `fix(data): normalize FR typography in poll/candidate seeds and update slug note` |
| `0012cb4` | `data(phase1): add DOI-verified calibration benchmark, 12 topic briefs, and 40-item quiz bank` |
| `68d1ad2` | `data(phase1): add remaining 7 real 2027 contenders for 100% registry and portrait coverage` |
| `a6c3db4` | `fix(pipeline): tighten ingestion domain boundaries, neutral votes, finite guards, and FR typography` |
| `2db26cb` | `fix(data): align Citation verification_source and UTC verified_at in epistemology datasets` |
| `af7580d` | `feat(pipeline): add fe-pipeline CLI, end-to-end tests, and Phase 1 pipeline docs` |
| `25197be` | `fix(pipeline): enforce strict AuditReport roundtrip and full validate-all cross-file gates` |
| `5d8415f` | `data(phase1): add symmetric 32-claim verbatim 2027 campaign seed batch for blinded verification` |
| `54d9d0d` | `fix(data): normalize FR micro-typography on verbatim_quote_fr in initial_claims_seed` |
| `0796074` | `data(phase1): add CHES-calibrated Core-15 candidate stances across 12 active 2027 contenders` |
| *(release)* | `docs(phase1): materialize processed polls, primed blind batch, and Phase 1 changelog` |

---

## 5. Parallel Phase 0 Non-Interference Boundary

Because a concurrent session ran Phase 0 visual mockup work in parallel inside the same workspace, Phase 1 strictly honored a zero-interference isolation boundary:

- **Untouched & Unstaged Throughout Phase 1:** `mockups/`, `README.md`, `docs/changelog.md`, and `docs/design-taste-research.md` were never modified, staged, committed, checked out, stashed, or cleaned by any Phase 1 agent.
- **Unbaked Production Portraits:** Per `D19`, `pipeline/src/french_elections/portraits.py` is fully parameterized for all three Phase 0 v2 directions (`enquete`, `revue`, `instrument`), and final production portrait plates are intentionally deferred until the winning Phase 0 aesthetic direction is selected.

---

## 6. Next Steps (Phase 0 Sign-Off → Corpus Publication → Phase 2 `web/`)

1. **Bake Final Editorial Portraits & Blind Seals (post Phase 0 direction selection):**
   - Run `cd pipeline && uv run fe-pipeline portraits seals --preset <enquete|revue|instrument> --out-dir ../data/portraits/seals` and render candidate plates from [`data/raw/portrait_sources.json`](../data/raw/portrait_sources.json) with `fe-pipeline portraits render --preset <chosen>`.
2. **Execute Local Blinded Adversarial Scoring (Gemini AI Ultra × Claude Max x5):**
   - Feed local-only (gitignored) `data/blind/prompts/batch-2026-12-15-001_steelman_prompt.md` and `data/blind/prompts/batch-2026-12-15-001_critique_prompt.md` plus `data/blind/batch_001_envelope.json` into independent Gemini and Claude sessions (`D12`, `D13`, `D34`).
   - Run live citation gating (`fe-pipeline citations verify <citations.json> --live --check-archive`), reconcile cross-model scores (`|ΔS| > 15` escalation), and re-attach candidate identities using the local `0600` `data/blind/relink_vault.json` via `fe-pipeline blind relink`.
3. **Self-Audit & Open-Data Export Bundle:**
   - Run `fe-pipeline audit run` (generating a strictly schema-valid `AuditReport` JSON) and `fe-pipeline export bundle --out-dir ../data/exports/v0.1.0` (versioned JSON, CSV, Snappy Parquet, BibTeX, APA 7th, and SHA-256 `manifest.json`).
4. **Consolidate Changelog & Launch Phase 2 (`web/`):**
   - Once the concurrent Phase 0 session concludes, merge this summary (`docs/phase1-changelog.md`) into `docs/changelog.md` and commit the winning Phase 0 design tokens.
   - Scaffold the bilingual FR/EN Next.js App Router application (`web/`) with Zod schemas mirroring [`pipeline/src/french_elections/schemas.py`](../pipeline/src/french_elections/schemas.py) and consuming the validated `data/` corpus.
