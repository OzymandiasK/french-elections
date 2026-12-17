# Phase 1 — Data, Blinding & Epistemic Verification Pipeline

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Phase Status:** Phase 1 Implementation Complete (`schema_version = 0.1.0`, verified `2026-12-15`)  
**Related Specifications:** [Technical Architecture](./architecture.md) · [Scientific Methodology](./methodology.md) · [Decision Log (D01–D39)](./decisions.md) · [Data Corpus Guide](../data/README.md) · [Polls & Candidate Sources](./phase1-polls-sources.md) · [Open-Data & Source Registry](./phase1-source-registry.md) · [Epistemology & Psychometrics Design](./phase1-epistemology-design.md)

---

## 1. Phase 1 Architecture

Phase 1 delivers the deterministic Python 3.12+ data-engineering, anti-hallucination, blinded cross-model verification, self-audit, portraiture, and open-data export stack inside [`pipeline/`](../pipeline/), unified under the `fe-pipeline` CLI.

```mermaid
flowchart TB
    subgraph S1["Stage 1: Multi-Source Primary Ingestion"]
        POLLS["polls.py\nLoi 1977 & D05 Polling"]
        PARL["ingestion/parliament.py\nAN, Sénat, EP & HowTheyVote"]
        YT["ingestion/youtube.py\nGemini Multimodal + yt-dlp Drift Gate"]
        MAN["ingestion/manifestos.py\nPre-Manifesto Tagging & D16 Revisions"]
    end

    subgraph S2["Stage 2: Anti-Hallucination Citation Gate (D09, D14)"]
        GATE["citations.py\nCrossref · OpenAlex · HAL · HTTP · Wayback\n4-Tier Classifier + Tier 4 Disclosures"]
    end

    subgraph S3["Stage 3–5: Blinded Adversarial Pipeline (D12, D13, D34)"]
        PREP["blinding.py: create_blind_batch()\nLexicon Leak Scan -> Envelope + 0600 Vault"]
        LLM["Local Handoff Sessions\nGemini AI Ultra x Claude Max x5\n(Steelman · Critique · 2D Scoring · Reconciliation)"]
        RELINK["blinding.py: relink_locked_evaluations()\nZero-Normative Gate + Pydantic v2 Lock"]
    end

    subgraph S4["Scoring, Audits, Portraits & Open-Data Releases"]
        VER["veracity.py & compass_math.py\n2D Veracity Lenses · Match Score · CNIL N>=25"]
        AUD["audits.py & typography.py\nSymmetry · Calibration · Framing · Alpha · FR Lint"]
        PORT["portraits.py\nGuilloché Seals (D39) & Monochrome Plates (D19)"]
        EXP["exports.py\nJSON · CSV · Parquet · BibTeX · APA · SHA-256"]
    end

    CLI["cli.py (`fe-pipeline` Typer + Rich CLI)"]

    S1 --> S2 --> PREP --> LLM --> RELINK
    RELINK --> VER --> AUD --> EXP
    POLLS --> EXP
    PORT --> EXP
    CLI -.-> S1
    CLI -.-> S2
    CLI -.-> S3
    CLI -.-> S4
```

### Core Engineering Guarantees
- **Strict Pydantic v2 Contracts (`schemas.py`):** Every entity uses `StrictModel(extra="forbid", validate_assignment=True)`, enforcing bilingual FR/EN parity (`D01`), zero veracity scoring for `normative_value` claims (`D06`), mandatory ≥ 2 `schools_of_thought` on `contested` claims (`D10`), Tier 1–2 requirements for `high` consensus (`D09`), and mandatory bilingual `orientation_disclosure` for Tier 4 sources.
- **Deterministic Offline Reproducibility:** Every module is fully testable offline via injectable transports, local VTT/JSON3 fixtures, and deterministic sorting/hashing (`SHA-256` envelopes and release manifests).
- **French Micro-Typography (*Imprimerie nationale*):** `typography.py` enforces narrow no-break spaces (`\u202F`) before `:`, `;`, `!`, `?`, `%`, French guillemets (`«\u202F...\u202F»`), and decimal commas while safely masking URLs, DOIs, and timestamps.

---

## 2. Module & Asset Inventory

### 2.1 Python Package (`pipeline/src/french_elections/`)

| Module | Primary Responsibility | Key Public APIs | Test Suite |
|---|---|---|---|
| [`config.py`](../pipeline/src/french_elections/config.py) | Frozen constants & canonical paths (`D01–D39`, zero filesystem side effects) | `CERTIFIED_POLLSTERS`, `CONSENSUS_WEIGHTS`, `DISAGREEMENT_THRESHOLD`, `CORE_DOMAINS`, `CORE_QUIZ_COUNT`, `MIN_ANON_RESPONDENTS` | [`test_schemas.py`](../pipeline/tests/test_schemas.py) |
| [`schemas.py`](../pipeline/src/french_elections/schemas.py) | Strict Pydantic v2 data contracts & epistemic invariants | `Candidate`, `Poll`, `Claim`, `ClaimEvaluation`, `Citation`, `TopicBrief`, `QuizItem`, `BlindBatchEnvelope`, `AuditReport`, `PortraitCredit` | [`test_schemas.py`](../pipeline/tests/test_schemas.py) |
| [`typography.py`](../pipeline/src/french_elections/typography.py) | *Imprimerie nationale* French micro-typography formatter & linter | `format_french_typography`, `check_french_typography`, `format_french_number`, `format_french_percent`, `quote_fr` | [`test_schemas.py`](../pipeline/tests/test_schemas.py) |
| [`polls.py`](../pipeline/src/french_elections/polls.py) | Certified pollster canonicalization, Loi 1977 gate, 90d/21d decay & D04/D05 eligibility | `load_polls_seed`, `validate_loi_1977_metadata`, `evaluate_candidate_eligibility`, `aggregate_candidate_polling`, `aggregate_all_candidates` | [`test_polls.py`](../pipeline/tests/test_polls.py) |
| [`citations.py`](../pipeline/src/french_elections/citations.py) | Anti-hallucination Citation Gate (`D14`) & 4-Tier Evidence Pyramid (`D09`) | `CitationGate`, `classify_evidence_tier`, `normalize_doi`, `compute_passage_overlap`, `get_tier_4_orientation_disclosure` | [`test_citations.py`](../pipeline/tests/test_citations.py) |
| [`blinding.py`](../pipeline/src/french_elections/blinding.py) | Identity-leak scanner, blind envelopes, `0600` vaults, Stage 3–4 prompts, cross-model reconciliation & relinking | `create_blind_batch`, `assert_no_identity_leak`, `build_steelman_prompt`, `build_critique_prompt`, `build_blind_scoring_prompt`, `reconcile_cross_model_scores`, `relink_locked_evaluations` | [`test_blinding.py`](../pipeline/tests/test_blinding.py) |
| [`veracity.py`](../pipeline/src/french_elections/veracity.py) | Consensus-weighted veracity math (`1.0 / 0.6 / 0.25 / 0.0`) & D23 lens filtering | `compute_veracity_score`, `filter_claims`, `summarize_candidate_veracity` | [`test_blinding.py`](../pipeline/tests/test_blinding.py) |
| [`compass_math.py`](../pipeline/src/french_elections/compass_math.py) | 2D compass projection, CHES/MARPOR deltas, directional candidate matching (`D48`), adaptive variance selector & CNIL `N >= 25` binning (`D20`, `D27`, `D29`, `D30`) | `compute_coordinates`, `compute_candidate_coordinates`, `compute_hybrid_match`, `rank_candidate_matches`, `select_next_deepen_item`, `compute_deepen_delta`, `gate_anonymous_aggregate` | [`test_compass_audits.py`](../pipeline/tests/test_compass_audits.py) |
| [`audits.py`](../pipeline/src/french_elections/audits.py) | Published Methodology-tab self-audit suite (`D17`) | `compute_coverage_symmetry`, `evaluate_calibration_benchmark_detailed`, `evaluate_counterfactual_framing_detailed`, `krippendorff_alpha`, `evaluate_inter_rater_reliability`, `build_audit_report` | [`test_compass_audits.py`](../pipeline/tests/test_compass_audits.py) |
| [`exports.py`](../pipeline/src/french_elections/exports.py) | Deterministic JSON/CSV/Parquet/BibTeX/APA 7th exporters & SHA-256 release manifests (`D18`, `D25`) | `export_json`, `export_csv`, `export_parquet`, `export_citations_bibtex`, `export_citations_apa`, `export_open_data_bundle`, `verify_bundle_manifest` | [`test_exports.py`](../pipeline/tests/test_exports.py) |
| [`portraits.py`](../pipeline/src/french_elections/portraits.py) | Parameterized monochrome printmaking plates (`copperplate`, `stipple`, `lithograph`), Wikimedia fetcher & Mode Masqué guilloché seals (`D19`, `D39`) | `get_style_preset`, `process_portrait_image`, `render_portrait_file`, `render_guilloche_seal_for_preset`, `fetch_wikimedia_portrait`, `build_credit_manifest` | [`test_portraits.py`](../pipeline/tests/test_portraits.py) |
| [`ingestion/parliament.py`](../pipeline/src/french_elections/ingestion/parliament.py) | AN (`Scrutins.json.zip`), Datan, NosDéputés/NosParlementaires, Sénat, EP API v2 & HowTheyVote parsers + Program vs. Vote comparator (`D15`) | `ParliamentaryVoteClient`, `parse_assemblee_scrutin_json`, `parse_senat_votes`, `parse_howtheyvote_votes`, `compare_program_vs_votes` | [`test_ingestion.py`](../pipeline/tests/test_ingestion.py) |
| [`ingestion/youtube.py`](../pipeline/src/french_elections/ingestion/youtube.py) | Gemini multimodal YouTube prompt/schema builder, curated roster validator (`@CNEWS` trap guard), `yt-dlp` caption fetcher & French drift verifier (`D37`) | `build_gemini_youtube_extraction_prompt`, `fetch_ytdlp_captions`, `parse_vtt_segments`, `parse_json3_segments`, `verify_quote_against_transcript`, `build_nocookie_embed_url` | [`test_ingestion.py`](../pipeline/tests/test_ingestion.py) |
| [`ingestion/manifestos.py`](../pipeline/src/french_elections/ingestion/manifestos.py) | Pre-manifesto 2022–2026 vs. 2027 official-program tagging, raw claim normalization & immutable `revisions[]` log (`D15`, `D16`) | `tag_pre_manifesto_context`, `ingest_raw_claim`, `append_claim_revision`, `get_verdict_timeline` | [`test_ingestion.py`](../pipeline/tests/test_ingestion.py) |
| [`cli.py`](../pipeline/src/french_elections/cli.py) | Unified `fe-pipeline` Typer + Rich command-line interface | `app` (`polls`, `citations`, `blind`, `youtube`, `audit`, `export`, `portraits`, `validate-all`) | [`test_cli.py`](../pipeline/tests/test_cli.py) |

### 2.2 Verified Phase 1 Data Seeds (`data/`)
See [`data/README.md`](../data/README.md) for full schemas:
- `data/raw/polls_2027_seed.json` — 74 verified first-round poll hypotheses across 22 waves and 8 certified institutes (`2025-04-02` to `2026-12-11`).
- `data/raw/candidates_2027_seed.json` — 26 polled 2027 candidates with CHES/MARPOR codes and lifecycle notes.
- `data/raw/parliamentary_ids.json` & `data/raw/portrait_sources.json` — 27 contenders (`26/26` polled candidates + `bertrand`) with live-verified Wikidata QIDs, parliamentary/MEP IDs, and cleared Wikimedia Commons portrait URLs.
- `data/raw/youtube_channel_roster.json` & `data/raw/source_registry.json` — 16 balanced French media channels (+ 5 caption-verified test videos) and 21 live-probed Citation Gate & Parliamentary Open Data APIs.
- `data/calibration/benchmark_claims.json` — 28 canonical verifiable claims with 84 live-verified citations and paired left/right counterfactual frames.
- `data/seeds/topic_briefs_seed.json` — 12 flagship 2027 scientific evidence briefs (80 live-verified Tier 1–3 citations).
- `data/seeds/quiz_items_seed.json` — 40 candidate-blind bilingual quiz propositions (`15 core_15` + `25 deepen_pool`, exact zero-sum X/Y balance).
- `data/seeds/candidate_stances_seed.json` — 180 Core-15 candidate stance slots across 12 active declared contenders (`162` cited across `145` live HTTP 200 URLs; CHES cross-validation Pearson $r = 0.9592$ on $X$, $r = 0.9582$ on $Y$).
- `data/raw/initial_claims_seed.json` — 32 symmetric verbatim 2025–2026 campaign claims (`8` contenders × `4` claims across all `8` core domains; `30/30` live HTTP 200 URLs).
- `data/portraits/` — 27 baked `enquete` copperplate-lithograph WebP plates (`220×220`), 26 Engraved Archival Guilloché Blind Seals (`seal_a.svg`–`seal_z.svg`), and SHA-256 `manifest.json`.

---

## 3. CLI Command Reference (`fe-pipeline`)

Install and run via `uv` from [`pipeline/`](../pipeline/):

```bash
cd pipeline
uv sync
uv run fe-pipeline --help
```

### 3.1 `fe-pipeline polls aggregate`
Validates *Loi du 19 juillet 1977* metadata & certified institutes, aggregates rolling 90-day recency-weighted polling (21-day half-life), evaluates `D04`/`D05` eligibility, prints a Rich table, and optionally writes `polls.json` and `candidates_polling.json`.

```bash
uv run fe-pipeline polls aggregate \
  --polls-path ../data/raw/polls_2027_seed.json \
  --as-of 2026-12-15 \
  --withdrawn tondelier \
  --output-dir ../data/processed
```

### 3.2 `fe-pipeline citations verify`
Audits citations embedded in any claims, topic-briefs, calibration, blind-envelope, or standalone citations JSON file.
- `--dry-run` *(default)*: Runs offline deterministic 4-tier classification, DOI/URL syntax checks, think-tank non-promotion checks (`D09`), and mandatory bilingual Tier 4 `orientation_disclosure` enforcement.
- `--live`: Executes real HTTP/Crossref/OpenAlex resolution through `CitationGate` (add `--check-archive` to query Wayback Machine snapshots per `D16`).

```bash
# Offline dry-run audit
uv run fe-pipeline citations verify ../data/calibration/benchmark_claims.json --dry-run

# Live CitationGate + Wayback archive check with JSON report
uv run fe-pipeline citations verify ../data/seeds/topic_briefs_seed.json \
  --live --check-archive --out /tmp/citation_report.json
```

### 3.3 `fe-pipeline blind prepare` & `fe-pipeline blind relink`
Orchestrates the local Gemini AI Ultra × Claude Max x5 candidate-masked handoff workflow (`D12`, `D13`, `D34`).

```bash
# Stage 1->3: strip candidate identities, write 0600 vault, emit envelope + Markdown prompts
uv run fe-pipeline blind prepare ../data/blind/raw_batch_01.json \
  --batch-id batch-2026-12-01 \
  --out-envelope ../data/blind/batch_01_envelope.json \
  --vault ../data/blind/relink_vault.json \
  --shuffle-seed 2027 \
  --prompts-dir ../data/blind/prompts

# Stage 5: validate locked evaluations & citations strictly BEFORE restoring candidate identities
uv run fe-pipeline blind relink \
  ../data/blind/batch_01_locked_evals.json \
  ../data/blind/batch_01_verified_citations.json \
  --vault ../data/blind/relink_vault.json \
  --out ../data/processed/claims_batch_01.json
```

### 3.4 `fe-pipeline youtube verify-quote`
Verifies a claimed spoken French quote and timestamp against either `yt-dlp` captions or a local `.vtt` / `.json3` fixture, returning canonical `?t=<sec>s` and zero-cookie `youtube-nocookie.com/embed/<id>?start=<sec>` URLs (`D37`). Exits `0` only if similarity ≥ `--min-similarity` (`0.72`) AND drift ≤ `--max-drift` (`10.0s`).

```bash
# Offline fixture verification (VTT or JSON3)
uv run fe-pipeline youtube verify-quote "https://www.youtube.com/watch?v=ZdgBdbhKZrU" \
  --quote-fr "La dette publique française dépasse 110 % du PIB" \
  --claimed-sec 124.0 \
  --vtt-file ./fixtures/interview.vtt

# Live yt-dlp French caption verification
uv run fe-pipeline youtube verify-quote "https://www.youtube.com/watch?v=ZdgBdbhKZrU" \
  --quote-fr "..." --claimed-sec 124.0 --json-out /tmp/yt_check.json
```

### 3.5 `fe-pipeline audit run`
Executes the published Methodology-tab self-audit suite (`D17`): Coverage Symmetry, Calibration Benchmark drift, Counterfactual Left/Right Framing sensitivity, cross-model Krippendorff's alpha, Core-15 quiz polarity & identity-leak checks, and French micro-typography linting.

```bash
uv run fe-pipeline audit run \
  --claims ../data/processed/claims.json \
  --benchmark ../data/calibration/benchmark_claims.json \
  --benchmark-observed ../data/blind/calibration_observed.json \
  --framing ../data/blind/counterfactual_scores.json \
  --quiz ../data/seeds/quiz_items_seed.json \
  --report-id audit-2026-12-15 \
  --out ../data/audits/audit_report.json
```

### 3.6 `fe-pipeline export bundle`
Builds a complete, deterministic versioned open-data release bundle (JSON, CSV, Snappy Parquet, pure-ASCII BibTeX, APA 7th, optional `audit_report.json`, and SHA-256 `manifest.json`) and self-verifies every checksum via `verify_bundle_manifest()` (`D18`, `D25`).

```bash
uv run fe-pipeline export bundle \
  --out-dir ../data/exports/v0.1.0 \
  --polls ../data/raw/polls_2027_seed.json \
  --topic-briefs ../data/seeds/topic_briefs_seed.json \
  --quiz-items ../data/seeds/quiz_items_seed.json
```

### 3.7 `fe-pipeline portraits seals` & `fe-pipeline portraits render`
Generates pure-SVG **Engraved Archival Guilloché Seals** (`A`–`Z`) for *Mode Masqué* (`D39`) and renders parameterized monochrome printmaking plates (`D19`). Phase 0 locked the **`enquete`** preset (`D35`), and all `27` production WebP plates + `26` Guilloché seals (`A`–`Z`) + `manifest.json` are baked in [`data/portraits/`](../data/portraits/).

```bash
# Generate Mode Masqué blind seals matching the locked L’Enquête palette
uv run fe-pipeline portraits seals \
  --preset enquete \
  --out-dir ../data/portraits/seals

# Render a single parameterized test plate (copperplate, stipple, or lithograph)
uv run fe-pipeline portraits render \
  --input ../data/cache/sample.jpg \
  --output ../data/portraits/sample.webp \
  --preset enquete \
  --engraving-mode copperplate \
  --size 220 \
  --format WEBP
```

### 3.8 `fe-pipeline validate-all`
Comprehensive one-command integrity gate across `data/raw/`, `data/calibration/`, and `data/seeds/`. Checks UTF-8 JSON syntax, `load_polls_seed` + Loi 1977 compliance, `SlugStr` cross-file alignment, calibration benchmark & topic-brief citation integrity, Core-15 quiz schema/polarity/blindness balance, portrait attribution schemas & Wikimedia URLs, YouTube channel roster (`@CNEWS` trap guard), and *Imprimerie nationale* French micro-typography.

```bash
uv run fe-pipeline validate-all
```

---

## 4. Gemini AI Ultra × Claude Max x5 Blinded Handoff Runbook (`D12`, `D13`, `D34`)

To eliminate single-model bias at minimal marginal API cost, LLM verification runs locally via structured stage-handoff artifacts:

1. **Stage 1 — Extract & Neutralize (Deterministic + Ingestion):**
   - Ingest verbatim French quotes from manifestos (`ingestion/manifestos.py`), parliamentary roll calls (`ingestion/parliament.py`), or YouTube broadcasts (`ingestion/youtube.py` + `fe-pipeline youtube verify-quote`).
   - Draft neutral, candidate-free bilingual propositions (`neutral_proposition.fr` / `.en`) and classify into the 4 epistemic `ClaimType`s (`D06`). Route `normative_value` claims directly to political compass coding (never into empirical scoring).
2. **Stage 2 — Grounded Citation Retrieval (`CitationGate`):**
   - Retrieve candidate studies from OpenAlex, Crossref, HAL, INSEE, Eurostat, COR, IPP, RTE, etc., and verify every citation via `fe-pipeline citations verify <batch.json> --live --check-archive`.
   - Reject unverified DOIs/URLs and ensure any Tier 4 source includes a bilingual `orientation_disclosure`.
3. **Stage 3A — Blind Envelope & Vault Creation:**
   - Run `fe-pipeline blind prepare <raw_claims.json> --batch-id <id> --out-envelope data/blind/<id>_envelope.json --vault data/blind/relink_vault.json --shuffle-seed 2027 --prompts-dir data/blind/prompts`.
   - `assert_no_identity_leak` blocks any candidate name, party, acronym, or slogan from entering the envelope. The entire `data/blind/` directory (including `0600` `data/blind/relink_vault.json`, envelopes, prompts, and raw model score files) is excluded via `.gitignore` and `.dockerignore` and must remain strictly local and uncommitted.
4. **Stage 3B — Independent Cross-Model Adversarial Passes:**
   - Feed `<id>_steelman_prompt.md` (Pass A) and `<id>_critique_prompt.md` (Pass B) into separate local **Gemini AI Ultra** and **Claude Max x5** sessions. Neither model sees candidate names, party labels, or verbatim quotes.
   - Generate the blinded 2D scoring prompt via `blinding.build_blind_scoring_prompt(envelope, steelman_map, critique_map)` and score independently on both model families.
5. **Stage 4 — Reconciliation & Escalation Gate:**
   - Run `blinding.reconcile_cross_model_scores(gemini_result, claude_result)` on every `blind_id`.
   - When `|ΔS| <= 15.0` AND both models agree on `consensus_strength`, `compute_reconciled_verdict()` computes the agreed midpoint score.
   - When `|ΔS| > 15.0` OR consensus tiers diverge, `reconciliation_triggered=True` halts automatic averaging and routes the item through `build_reconciliation_prompt()` (still candidate-blind!) to diagnose the disagreement, document ≥ 2 `schools_of_thought` if genuinely `contested`, or downgrade to `insufficient_data`.
6. **Stage 5 — Post-Lock Relinking, Audit & Export:**
   - Run `fe-pipeline blind relink <evals.json> <citations.json> --vault data/blind/relink_vault.json --out data/processed/claims_<id>.json`.
   - Run `fe-pipeline audit run` (verifying Coverage Symmetry, Calibration Benchmark, Counterfactual Framing, Krippendorff's `α >= 0.67`, and zero French typography issues) followed by `fe-pipeline validate-all` and `fe-pipeline export bundle`.

---

## 5. Git Commit & Non-Interference Conventions

- **Parallel Phase 0 Isolation:** Phase 0 visual exploration operates exclusively inside `mockups/` (plus `docs/design-taste-research.md`, `README.md`, and `docs/changelog.md`). Pipeline development stays strictly inside `pipeline/`, `data/`, and `docs/phase1-*.md` to prevent merge conflicts.
- **Explicit-Path Commits Only:** Never run `git add -A` or `git add .` when multiple workstreams are active. Stage only explicit, verified file paths (`git add <file1> <file2>`) and verify tests (`uv run pytest`) + linting (`uv run ruff check`) before committing.
- **Zero Secrets & Public-Ready Docs (`D03`):**
  - Never commit `.env`, API keys (`OPENALEX_API_KEY`, `SEMANTIC_SCHOLAR_API_KEY`, `WAYBACK_*`), `data/blind/`, or `data/cache/`.
  - All Markdown documentation uses repository-relative links only (never local filesystem URIs or machine-specific paths).

---

## 6. Phase 0 → Phase 2 Handoff Contract *(Implemented in `web/` & `infra/`)*

> **Status (2026-12-15):** Phase 0 locked **Edition I — *L’Enquête*** (`enquete`), all `27` production plates + `26` Guilloché seals (`A`–`Z`) are baked in [`data/portraits/`](../data/portraits/), and this handoff contract is fully implemented in [`web/`](../web/) (Phase 2) and [`infra/`](../infra/) (Phase 3).

1. **Schema Parity (Pydantic v2 ↔ Zod):** Mirror every model in [`pipeline/src/french_elections/schemas.py`](../pipeline/src/french_elections/schemas.py) (`Candidate`, `Poll`, `Claim`, `TopicBrief`, `QuizItem`, `AuditReport`, `PortraitCredit`) in TypeScript Zod schemas (`web/src/lib/schemas.ts`) so Next.js SSG fails fast on any contract drift.
2. **Design-Direction Lock → Production Portrait Plates (`D19`, `D39`):**
   - Locked to `enquete` (`D35`): all 27 cleared portraits from `data/raw/portrait_sources.json` are rendered as uniform `220×220` monochrome WebP plates with `manifest.json` and 26 *Mode Masqué* blind seals `A`–`Z` in [`data/portraits/`](../data/portraits/) (synced into gitignored `web/public/portraits/` at build time via `web/scripts/sync-portraits.mjs`).
3. **Veracity & Compass Math Parity (`D07`, `D08`, `D20`, `D23`, `D29`):**
   - Client-side interactive filtering (`web/`) must reproduce the exact consensus weights in `veracity.py` (`high=1.00`, `moderate=0.60`, `contested=0.25`, `insufficient_data=0.00`) and the exact weighted 2D projection & directional match equations (`D48`) in `compass_math.py`.
4. **Privacy-by-Design Controls (`D30`, `D37`):**
   - Embed YouTube claims exclusively via click-to-load `youtube-nocookie.com/embed/<id>?start=<sec>` facades generated by `ingestion/youtube.py` (zero cookies/scripts until click).
   - Gate Firestore anonymous respondent density heatmaps and histograms strictly at `N >= 25` (`MIN_ANON_RESPONDENTS`) with atomic Deepen Precision bin deltas (`respondent_count_delta = 0`) matching `compass_math.compute_deepen_delta()` and `gate_anonymous_aggregate()`.
5. **Pre-Deploy Release Gate:** Before building the Next.js production container or uploading open-data bundles to Cloud Storage (`europe-west9`), run:
   ```bash
   cd pipeline
   uv run pytest
   uv run ruff check src tests
   uv run fe-pipeline validate-all
   ```
