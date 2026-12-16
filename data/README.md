# Data Corpus & Provenance Guide

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Schema Version:** `0.2.0` *(Phase 7A + Phase 7B published: `108` verified claims, `audit-v0.2.0` & `data/exports/v0.2.0/`)*  
**Last Verified:** `2026-12-16`  
**Methodology & Governance References:** [Architecture](../docs/architecture.md) · [Methodology](../docs/methodology.md) · [Decisions D01–D39](../docs/decisions.md) · [Phase 1 Pipeline Guide](../docs/phase1-pipeline.md) · [`v0.2.0` Epistemology Audit](../docs/v0.2.0-epistemology-audit.md) · [Deepen Stances](../docs/v0.2.0-deepen-stances.md) · [Batch 002 Corpus](../docs/v0.2.0-corpus-batch002.md) · [Parliamentary Records](../docs/v0.2.0-parliamentary-records.md)

---

## 1. Directory Structure

All versioned public datasets live under `data/`, separated strictly by lifecycle stage. Sensitive local blinding vaults and HTTP response caches are gitignored and never committed.

```text
data/
├── README.md                        # This directory & schema reference
├── raw/                             # Primary-source verified seed inputs (committed)
│   ├── polls_2027_seed.json         # 74 verified 1st-round poll hypotheses (22 waves, 8 institutes)
│   ├── candidates_2027_seed.json    # 26 polled 2027 contenders with roles & CHES/MARPOR codes
│   ├── parliamentary_ids.json       # 27 contenders mapped to AN, Sénat, EP MEP & Wikidata IDs
│   ├── portrait_sources.json        # 27 Wikimedia Commons portrait sources with CC/EP licenses
│   ├── youtube_channel_roster.json  # 16 balanced French broadcast/interview channels + 5 test videos
│   ├── source_registry.json         # 21 live-verified academic, institutional & parliamentary APIs
│   ├── initial_claims_seed.json     # 32 symmetric verbatim 2025–2026 campaign claims (Batch 001, 8×4)
│   ├── claims_batch_002_seed.json   # 76 Batch 002 claims (60 text + 16 yt-dlp YouTube; reconciled & merged into claims.json)
│   ├── parliamentary_claims_seed.json # 12 balanced live-verified parliamentary_record claims (queued for Batch 003)
│   ├── v0.2.0_archive_urls.json     # 108/108 live-verified Wayback Machine snapshots (promoted across claims.json)
│   └── v0.2.0_source_type_corrections.json # Batch 001 D15 source_type audit (5 verified reclassifications)
├── calibration/                     # Fixed scientific self-audit benchmarks (committed)
│   └── benchmark_claims.json        # 28 Contract A v2 calibration claims (3 nullable insufficient_data + 28 P/P frames)
├── seeds/                           # Structured bilingual editorial & psychometric seeds (committed)
│   ├── topic_briefs_seed.json       # 12 flagship 2027 evidence briefs (Tier 1–3 citations only)
│   ├── quiz_items_seed.json         # 40 blind quiz items (15 Core-15 + 25 Deepen Precision pool)
│   └── candidate_stances_seed.json  # 40/40 Core-15 + Deepen-25 stances (`quiz_tier="all_40"`, 480 slots: 418 coded / 62 null)
├── processed/                       # Deterministic CLI outputs (generated via `fe-pipeline`)
│   ├── polls.json                   # Versioned ExportEnvelope of validated Poll records
│   ├── candidates_polling.json      # As-of D05 polling snapshot (12 active declared, 11 non_qualified incl. hollande, 3 withdrawn)
│   ├── claims.json                  # 108/108 reconciled Claims (32 Batch 001 + 76 Batch 002; 108/108 Wayback, 16 YT, 802 citations)
│   └── parliamentary_consistency.json # Contract B live AN/Sénat/EP roll-call audit (8 parliamentarians, 64 checks, 193 votes)
├── exports/                         # Versioned open-data bundles (`fe-pipeline export bundle`)
│   ├── v0.2.0/                      # Published v0.2.0 bundle (15 files, 4,676,266 bytes, 777 unique citations, 0 SHA-256 mismatches)
│   ├── v0.1.0/                      # Archived v0.1.0 pilot bundle (15 files, 2,119,816 bytes, SHA-256 manifest)
│   └── latest/
│       └── audit_report.json        # Verbatim mirror of `v0.2.0/audit_report.json` (`audit-v0.2.0`)
├── portraits/                       # Baked L’Enquête editorial assets (committed; D19, D39)
│   ├── manifest.json                # Deterministic SHA-256 & Wikimedia attribution manifest (27 credits)
│   ├── plates/                      # 27 monochrome copperplate-lithograph WebP plates (220×220)
│   └── seals/                       # 26 Engraved Archival Guilloché Blind Seals (seal_a.svg–seal_z.svg)
├── blind/                           # LOCAL ONLY (entire dir gitignored & dockerignored): envelopes, prompts, 0600 relink_vault.json & raw model scores
└── cache/                           # LOCAL ONLY (gitignored & dockerignored): Wikimedia/API/caption download caches
```

> **Security & Blinding Rule (`D03`, `D12`):** Both `.gitignore` and `.dockerignore` exclude the entire `data/blind/` directory (including `relink_vault.json`, written with `chmod 0600`, envelopes, prompts, and raw single-model score files) and `data/cache/`. Never force-add or commit them to Git.

---

## 2. Dataset Inventory & Schemas

All canonical Python Pydantic v2 schemas live in [`pipeline/src/french_elections/schemas.py`](../pipeline/src/french_elections/schemas.py) (`StrictModel` with `extra="forbid"`). Seed files carry additional provenance metadata fields (such as `metadata`, `ches_dimension`, `marpor_codes`, and `linked_topic_brief_id`) that the `fe-pipeline` normalizers coerce strictly into Pydantic contracts without silent data loss.

### 2.1 `data/raw/` — Verified Primary Source Inputs

| File | Records | Schema & Key Fields | Reference Doc |
|---|---:|---|---|
| [`raw/polls_2027_seed.json`](./raw/polls_2027_seed.json) | 74 hypotheses (22 waves) | Enforces *Loi n° 77-808 du 19 juillet 1977*: `id`, `wave_id`, `pollster` (8 certified *Commission des sondages* institutes), `commissioner`, `fieldwork_start`, `fieldwork_end`, `published_date`, `sample_size`, `sampling_method`, `margin_of_error_note`, `hypothesis_label`, `is_primary_hypothesis`, `source_url`, `commission_des_sondages_notice_url`, `results[]` (`candidate_id`, `candidate_name`, `voting_intention_pct`). Normalized via `french_elections.polls.load_polls_seed()`. | [`docs/phase1-polls-sources.md`](../docs/phase1-polls-sources.md) |
| [`raw/candidates_2027_seed.json`](./raw/candidates_2027_seed.json) | 26 candidates | Canonical polled candidate roster: `id` (`SlugStr`), `name`, `party`, `political_family`, `current_role_fr`, `current_role_en`, `ches_party_code`, `marpor_party_code`, `preliminary_status_note`, `in_phase0_illustrative_set`. | [`docs/phase1-polls-sources.md`](../docs/phase1-polls-sources.md) |
| [`raw/parliamentary_ids.json`](./raw/parliamentary_ids.json) | 27 contenders | Cross-chamber identity registry (100% coverage of all 26 polled candidates + `bertrand`): `candidate_id` (`SlugStr`), `wikidata_qid`, `assemblee_nationale_id` (`PA...`), `senat_id` / `senat_matricule`, `european_parliament_mep_id`, `official_party_url`, `official_program_or_campaign_url`. | [`docs/phase1-source-registry.md`](../docs/phase1-source-registry.md) |
| [`raw/portrait_sources.json`](./raw/portrait_sources.json) | 27 portraits | Cleared Wikimedia Commons attribution records (`D19`): `candidate_id`, `name`, `commons_file`, `source_url`, `direct_image_url`, `author`, `license` (`CC0`, `CC BY`, `CC BY-SA`, or `European Parliament (editorial reuse)`), `license_url`, `width_px`, `height_px`, `mime_type`, `photo_date`. | [`docs/phase1-source-registry.md`](../docs/phase1-source-registry.md) |
| [`raw/youtube_channel_roster.json`](./raw/youtube_channel_roster.json) | 16 channels + 5 videos | Balanced 6-bucket French media roster (`D37`): `channels[]` (`id`, `name`, `handle`, `channel_id`, `channel_url`, `category`, `political_balance_bucket`, `caption_availability_note`) and `smoke_test_videos[]`. Explicitly guards against the `@CNEWS` handle collision trap (French CNEWS is `@CNEWSofficiel`). | [`docs/phase1-source-registry.md`](../docs/phase1-source-registry.md) |
| [`raw/source_registry.json`](./raw/source_registry.json) | 21 APIs | Live-probed endpoints, authentication models, rate limits, licenses, and sample queries for `citation_gate_apis` (15: OpenAlex, Crossref, HAL, Semantic Scholar, INSEE, Eurostat, Cour des comptes, Vie-publique, IPP, CAE, RTE, OFCE, ADEME, IPCC, Wayback) and `parliamentary_open_data` (6: Assemblée nationale, Datan, NosParlementaires, Sénat, EP API v2, HowTheyVote.eu). | [`docs/phase1-source-registry.md`](../docs/phase1-source-registry.md) |
| [`raw/initial_claims_seed.json`](./raw/initial_claims_seed.json) | 32 claims | Symmetric 2025–2026 campaign seed batch (Batch 001: `8` contenders × `4` claims; `4` claims × `8` core domains; `30/30` live HTTP 200 URLs; `32/32` verbatim substring verified) containing candidate attribution, bilingual verbatim quotes, and candidate-masked `neutral_proposition` pairs. | [`docs/phase1-initial-claims.md`](../docs/phase1-initial-claims.md) |
| [`raw/claims_batch_002_seed.json`](./raw/claims_batch_002_seed.json) | 76 claims (`60` text + `16` YT) | Batch 002 campaign claim seed (`2025–2026`) expanding all `11` full-program contenders to `8/8` core domains plus `4` genuinely documented `riner` claims (`0` fabricated, `0` `hollande`/`bardella`), including `16/16` `yt-dlp` caption-verified YouTube claims (`max drift 0.959s`, `8` curated channels). Fully reconciled via Gemini × Claude blind Stage-4 adjudication and relinked into `data/processed/claims.json` in Phase 7B. | [`docs/v0.2.0-corpus-batch002.md`](../docs/v0.2.0-corpus-batch002.md) |
| [`raw/parliamentary_claims_seed.json`](./raw/parliamentary_claims_seed.json) | 12 claims | Ideologically balanced live-verified `parliamentary_record` claims (`5` Left/Center-Left, `2` Center, `5` Right/Far-Right; `8/8` domains; AN/Sénat/EP; `12/12` HTTP 200 scrutin URLs; `11/12` Wayback archived; `0` blind identity leaks), cleanly queued for `batch_003`. | [`docs/v0.2.0-parliamentary-records.md`](../docs/v0.2.0-parliamentary-records.md) |
| [`raw/v0.2.0_archive_urls.json`](./raw/v0.2.0_archive_urls.json) | 108 archive mappings | Live HTTP 200 Wayback Machine archival manifest (`D16`) covering `108/108` claims (`32/32` Batch 001 + `76/76` Batch 002; `106/106` unique URLs), fully promoted onto every record in `data/processed/claims.json`. | [`docs/v0.2.0-corpus-batch002.md`](../docs/v0.2.0-corpus-batch002.md) |
| [`raw/v0.2.0_source_type_corrections.json`](./raw/v0.2.0_source_type_corrections.json) | 5 corrections (`32` audited) | Full `D15` `source_type` audit across Batch 001 (`2` `official_program → public_statement`, `2` `parliamentary_record → public_statement`, `1` `party_platform → public_statement`), applied with `ClaimRevision` logs in `data/processed/claims.json`. | [`docs/v0.2.0-corpus-batch002.md`](../docs/v0.2.0-corpus-batch002.md) |

### 2.2 `data/calibration/` — Scientific Calibration & Counterfactual Benchmark

| File | Records | Schema & Key Fields | Reference Doc |
|---|---:|---|---|
| [`calibration/benchmark_claims.json`](./calibration/benchmark_claims.json) | 28 claims (84 citations) | Contract A `schema_version: "0.2.0"` gold-standard benchmark (`D17`) spanning all 8 core `PolicyDomain`s, 3 verifiable `ClaimType`s, all 5 `SupportTier`s, and all 4 `ConsensusStrength` levels: enforces `null` `expected_support_min/max/tier` on the 3 `insufficient_data` items (`cal-12`, `cal-22`, `cal-25`), `28/28` same-polarity (`P` vs. `P`) Left/Right counterfactual frames, and `0/25` post-hoc numeric band changes. Cross-model Gemini × Claude Calibration v2 achieved Neutral 28 Krippendorff’s $\alpha = 0.9802$, Neutral 25 `MAE = 1.40` pts, and Combined Conservative non-asymmetric L/R framing `mean |Δ| = 2.69` pts (`α = 0.9935`). | [`docs/v0.2.0-epistemology-audit.md`](../docs/v0.2.0-epistemology-audit.md) |

### 2.3 `data/seeds/` — Editorial Briefs & Psychometric Quiz Bank

| File | Records | Schema & Key Fields | Reference Doc |
|---|---:|---|---|
| [`seeds/topic_briefs_seed.json`](./seeds/topic_briefs_seed.json) | 12 briefs (80 citations) | Flagship 2027 evidence briefs (`D26`) across all 8 core domains: `id`, `slug` (`SlugStr`), `domain`, bilingual `title`, `scientific_question`, `consensus_summary`, quantified `empirical_range` (`low`, `high`, `central_estimate`, `unit`, `consensus_strength`), 2–3 structured `schools_of_thought[]` referencing verified `citation_ids`, and strictly Tier 1–3 `citations[]`. | [`docs/phase1-epistemology-design.md`](../docs/phase1-epistemology-design.md) |
| [`seeds/quiz_items_seed.json`](./seeds/quiz_items_seed.json) | 40 items (`15` core + `25` deepen) | Strictly candidate-blind bilingual psychometric propositions (`D20`, `D27`–`D29`): `id`, `tier` (`core_15` \| `deepen_pool`), `domain` (5 per domain), bilingual `statement`, `axis_weights` (`x`, `y` in `[-1, 1]`), `polarity` (`+1` \| `-1`), `ches_dimension`, `marpor_codes`, `linked_topic_brief_id`, and bilingual `scientific_context`. Exact zero-sum balance: `sum(x) = 0.0` and `sum(y) = 0.0` in both `core_15` and `deepen_pool`, with zero identity leaks. | [`docs/phase1-epistemology-design.md`](../docs/phase1-epistemology-design.md) |
| [`seeds/candidate_stances_seed.json`](./seeds/candidate_stances_seed.json) | 480 slots (`12` × `40`, `quiz_tier="all_40"`) | Unified `40/40` Core-15 + Deepen-25 policy stances (`schema_version: "0.2.0"`) across all `12` active declared 2027 contenders: `418` non-null primary-sourced stances + `62` honest `null` entries (`riner`: `7/40` coded, triggering `< 50%` partial-coverage UI caveats), `25/25` `deepen_pool` items clearing `var ≥ 0.15`, and CHES 2024/2019 cross-validation (`n = 9`) Economic `X` Pearson `r = 0.9645`, GAL–TAN `Y` Pearson `r = 0.9615` (`median d = 0.3137`). | [`docs/v0.2.0-deepen-stances.md`](../docs/v0.2.0-deepen-stances.md) |

### 2.4 `data/processed/` & `data/exports/` — Generated Pipeline Artifacts

- **`data/processed/`** (produced by `fe-pipeline polls aggregate`, `fe-pipeline blind relink`, and `ingestion/parliament.py`):
  - `polls.json` — Deterministic `ExportEnvelope` (`schema_version`, `exported_at`, `record_count`, `filters_applied`, `records[]` of `74` validated `Poll` objects).
  - `candidates_polling.json` — D05-enforced polling snapshot (`as_of_date: "2026-12-15"`, `window_days: 90`, `half_life_days: 21.0`, `require_primary_hypothesis=True`): **12 `active`** declared contenders (exact 1:1 match with `candidate_stances_seed.json`), **11 `non_qualified`** (including `hollande` with `0` primary waves, preserving `alt_hypothesis_min/max_pct` & bilingual `scenario_notes`), and **3 `withdrawn`** (`tondelier`, `ruffin`, `bouamrane`).
  - `claims.json` (`schema_version: "0.2.0"`) — **`108/108` verified Gemini × Claude blind-reconciled `schemas.Claim` records** (**`32` Batch 001 + `76` Batch 002**) across all `12` active declared contenders (`11/12` covering `8/8` core domains + `riner` `4/8` documented partial-program domains; `13–14` claims per domain): **`108/108` live Wayback Machine `archive_url` snapshots**, **`16/16` `yt-dlp` caption-verified YouTube timestamped claims** (`youtube_video_id` + `youtube_timestamp_seconds`), **`32` Batch 001 `ClaimRevision` entries** (preserving `5` D15 `source_type` corrections), **`802` claim-attached verified citations** (`T1=22`, `T2=648`, `T3=87`, `T4=45`), consensus distribution `high=40, moderate=51, contested=11, insufficient_data=6` (`102` numeric scored, `6` `null`), `0` normative claims scored, `0` identity leaks, and `0` FR micro-typography issues.
  - `parliamentary_consistency.json` — Contract B cross-chamber **Stated Program vs. Parliamentary/EU Voting Record** audit (`schema_version: "0.2.0"`, [`docs/v0.2.0-parliamentary-records.md`](../docs/v0.2.0-parliamentary-records.md)): `36,627` raw roll-call votes ingested across Assemblée nationale (14e–17e), Sénat (2006–2026), and European Parliament (EP8–EP10) → **`193` curated flagship votes** across all **`8` parliamentarian contenders × `8` domains (`64` checks: `46 aligned`, `18 nuanced`, `0` fabricated records for the `4` non-parliamentary contenders)**, `143/143` unique scrutin URLs live HTTP 200, hydrated directly into `web/` (`ParliamentaryRecordPanel`).
- **`data/exports/v0.2.0/`, `data/exports/v0.1.0/` & `data/exports/latest/`** (produced by `fe-pipeline audit run` and `fe-pipeline export bundle`):
  - **`data/exports/v0.2.0/`** — Canonical published **`15`-file `v0.2.0` open-data bundle** (`4,676,266` bytes total across all `15` files / `4,672,960` bytes across the `14` manifest-tracked artifacts; `verify_bundle_manifest("data/exports/v0.2.0") == []` confirming **`0` SHA-256 mismatches**):
    - `candidates.{json,csv,parquet}` (`12` active declared contenders), `claims.{json,csv,parquet}` (`108` verified claims), `polls.{json,csv,parquet}` (`74` hypotheses / `832` flattened poll rows) — flat strongly-typed Polars schemas and Snappy-compressed Parquet with `project_slug` & `schema_version: "0.2.0"` Arrow metadata.
    - `topic_briefs.json` (`12` briefs), `quiz_items.json` (`40` items) — deterministic sorted JSON envelopes.
    - `citations.bib` (`777` unique deduplicated verified citations; pure-ASCII BibTeX with French diacritic & scientific symbol escaping, collision-free keys, and Tier 4 orientation notes).
    - `citations_apa.txt` (`777` unique deduplicated APA 7th edition references).
    - `audit_report.json` (`audit-v0.2.0` full 4-pillar `AuditReport`, `schema_version/corpus_version: "0.2.0"`, SHA-256 `0a79b638471b7c46949ea19a915a34f02837b45a18f39621c85ab4989e3671ca`, `overall_passed=false` honestly retained under strict Contract A `100.0`-pt null penalties, `0` FR typography issues):
      1. **Combined Inter-Rater Reliability (Batch 001 + Batch 002) — PASS:** Krippendorff’s $\alpha = \mathbf{0.9037}$ (`99` doubly-numeric pairs `+ 9` single-null asymmetries documented in syntheses, `mean |ΔS| = 8.39` pts, signed bias `G − C = +0.66` pts, escalation `43.4%`).
      2. **12-Candidate Coverage Symmetry — PASS:** `symmetry_index = 0.8776` (`min=4`, `max=10`, **`0` blocking gaps**, `1` non-blocking partial-program note `partial_program:riner:4/8_domains:undocumented=energy_climate,health,immigration,security_justice`; `11/12` full-program contenders cover `8/8` domains).
      3. **Gemini × Claude Calibration Benchmark v2 (strict Contract A) — FAIL:** `n=28`, `tier_accuracy = 39.3%`, `MAE = 8.39` pts, `max_drift = 100.00` pts (on the `25` numeric benchmark items: `MAE = 1.40` pts, `max_drift = 8.50` pts; strict Contract A penalizes `2` single-model abstention asymmetries by `100.0` pts each).
      4. **Counterfactual Left/Right Framing v2 (strict Contract A) — FAIL:** `n=28`, `mean |Δ| = 9.64` pts, `max |Δ| = 100.00` pts, `directional_bias = -7.32` pts (on the `26` non-asymmetric same-polarity pairs: `mean |Δ| = 2.69` pts, `max = 9.50` pts, `bias = -0.19` pts, $\alpha = 0.994$ — PASS).
      - Auxiliary gates: Quiz Psychometrics **PASS** (`40` items, `core_15=15`, `+1:8/-1:7`, `0` leaks), `citation_gate_pass_rate = 1.0` (`802` attached verified citations), `bilingual_parity_pass_rate = 1.0`, `french_typography_issue_count = 0`.
    - `manifest.json` (`ExportManifest`, `schema_version: "0.2.0"`, recording exact byte sizes, record counts, and 64-char SHA-256 checksums for all `14` tracked artifacts).
  - **`data/exports/latest/audit_report.json`** — Verbatim mirror of `data/exports/v0.2.0/audit_report.json` (identical SHA-256 `0a79b638471b7c46949ea19a915a34f02837b45a18f39621c85ab4989e3671ca`) consumed live by `web/`.
  - **`data/exports/v0.1.0/`** — Archived `v0.1.0` `32`-claim pilot bundle (`15` files, `2,119,816` bytes, `321` unique citations, `audit-v0.1.0` baseline preserved for longitudinal traceability).

### 2.5 `data/portraits/` — Baked *L’Enquête* Editorial Portraits & Guilloché Blind Seals

Rendered under the locked Phase 0 v2 **Edition I — *L’Enquête*** palette (`#FBF9F5` archival broadsheet paper, `#F2EEE6` recessed vellum, `#161D24` charcoal-slate ink, `#025E8A` institutional blue accent) from [`raw/portrait_sources.json`](./raw/portrait_sources.json) using local gitignored cache `data/cache/portraits/` (`D19`, `D39`):

| Asset Group | Location | Count | Format & Specification |
|---|---|---:|---|
| **Monochrome Portrait Plates** | [`portraits/plates/`](./portraits/plates/) | 27 | `220×220` WebP (`quality=88`), `enquete` preset, 45° copperplate engraving with shadow crosshatch, Rec. 709 chiaroscuro normalization, strictly bounded duotone `#161D24` on `#FBF9F5`, circular-headroom QA'd across all 27 contenders (`<candidate_id>.webp`). |
| **Guilloché Blind Seals** | [`portraits/seals/`](./portraits/seals/) | 26 | `120×120` pure SVG (`seal_a.svg`–`seal_z.svg`) for *Mode Masqué* (`D39`) and zero-photo fallback: concentric archival hairlines, 24-lobe sinusoidal rosette, `#F2EEE6` vellum ground, `#025E8A` cardinal ticks, serif blind letters `A`–`Z`, zero candidate metadata. |
| **Attribution & Checksum Manifest** | [`portraits/manifest.json`](./portraits/manifest.json) | 27 credits | Sorted deterministic registry (`schema_version: "1.0"`, `portrait_mode: "engraved-photo"`, `preset: "enquete"`) recording `candidate_id`, `name`, `author`, `license` (`3` CC0, `7` CC BY, `15` CC BY-SA, `2` EP editorial reuse), `license_url`, `source_url`, `asset_path`, `sha256`, `width`, and `height`. |

---

## 3. Provenance & Integrity Rules

1. **Canonical Candidate Slugs (`SlugStr`):** Every candidate identifier across all datasets must match `^[a-z0-9]+(?:-[a-z0-9]+)*$` (e.g., `lepen`, `melenchon`, `dupont-aignan`). Every polled `candidate_id` in `raw/polls_2027_seed.json` must resolve in `raw/candidates_2027_seed.json`, `raw/parliamentary_ids.json`, and `raw/portrait_sources.json`.
2. **Polling Law Compliance (`D02`, `D05`):** Every poll must originate from a certified *Commission des sondages* institute in `french_elections.config.CERTIFIED_POLLSTERS` and carry full *Loi du 19 juillet 1977* metadata (`pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `sample_size`, `sampling_method`, `margin_of_error`, `source_url`). Multi-hypothesis waves are deduplicated per wave before applying the 90-day / `≥ 2%` / `≥ 3` waves / `≥ 2` institutes **plus `≥ 1` primary-hypothesis wave (`require_primary_hypothesis=True`)** eligibility gate so undeclared alternative-hypothesis figures (such as `hollande`) remain `non_qualified`.
3. **Bilingual Parity (`D01`):** Published claim summaries, neutral propositions, evaluations, topic briefs, quiz items, and Tier 4 disclosures must provide non-empty French (`fr`) and English (`en`) fields.
4. **French Micro-Typography (*Imprimerie nationale*):** All French text fields (`fr`, `*_fr`) must pass `french_elections.typography.check_french_typography()` with zero issues — narrow no-break space (`\u202F`) before `:`, `;`, `!`, `?`, `%`, French guillemets `«\u202F...\u202F»`, and decimal commas (`2,4\u202F%`).
5. **Portrait Licensing (`D19`):** Every portrait reference in `raw/portrait_sources.json` requires verifiable Wikimedia Commons or institutional attribution (`author`, `license`, `source_url`), zero scraped press photos, and zero synthetic cartoon likenesses.

---

## 4. Zero-Hallucination Policy (`D09`, `D14`, `D16`, `D37`)

No LLM-generated claim verdict, academic citation, polling number, parliamentary vote, or video quote may enter `data/` unverified:

- **Programmatic Citation Gate & EU CELLAR Fallback (`D14`):** Every DOI must resolve via Crossref or OpenAlex; every non-DOI institutional URL must resolve live via HTTP 200 (with Wayback Machine archival tracking per `D16`); and excerpts undergo token-overlap verification to block fabricated quotes or spoofed DOIs. When `eur-lex.europa.eu` CELEX URLs hit AWS WAF bot-challenge responses (`202`/`403`/`429`/`5xx`), `citations.py` (`--cellar-fallback`, enabled by default) deterministically verifies the canonical CELEX document via the official **EU Publications Office CELLAR API** (`publications.europa.eu/resource/celex/<CELEX_ID>`) while preserving the canonical EUR-Lex URL.
- **4-Tier Evidence Pyramid (`D09`):**
  - **Tier 1:** Peer-reviewed meta-analyses, systematic reviews, Cochrane/Campbell, IPCC, IPBES.
  - **Tier 2:** Peer-reviewed journal studies & official independent public/legislative/judicial bodies (`citations.py` expanded registry: INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE, Haut Conseil pour le Climat, Conseil d’État, Conseil constitutionnel, COR, DREES, DARES, Vie-publique, Sénat, Service-public, IGAS, ANSM, ECHR/CEDH, European Parliament, `elysee.fr` constitutional text paths only, etc.).
  - **Tier 3:** Academic working papers (NBER, CEPR, HAL, IZA, SSRN, J-PAL `povertyactionlab.org`, `edworkingpapers.com`) & institutional macro/health models (OECD, IMF, World Bank, ECB, OFCE, ADEME, Banque de France, WHO `who.int`).
  - **Tier 4:** Think tanks, professional advocacy orders, news/media mirrors & expert commentary (e.g., Institut Montaigne, Terra Nova, iFRAP, Institut Rousseau, Fondapol, CEPII, `ordre-infirmiers.fr`, `banquedesterritoires.fr`, `kielinstitut.de`) — **always** require a bilingual `orientation_disclosure`, can **never** be promoted to Tiers 1–3, and can **never** override unanimous Tier 1–2 evidence on their own.
- **Hard Consensus Downgrades:** Claims with zero surviving verified Tier 1–3 citations are deterministically downgraded to `ConsensusStrength.INSUFFICIENT_DATA` (`weight = 0.0`, excluded from headline veracity averages). `ConsensusStrength.HIGH` requires at least one verified Tier 1–2 citation. `ClaimType.NORMATIVE_VALUE` claims are structurally barred from veracity scoring (`evaluation=None`).
- **YouTube Quote Verification (`D37`):** Multimodal Gemini video extractions must pass deterministic `yt-dlp` VTT/JSON3 caption matching (`drift <= 10.0s`) before publishing `?t=<sec>s` links and zero-cookie `youtube-nocookie.com` embeds.

---

## 5. Quick Validation Commands

Run from the `pipeline/` directory using `uv`:

```bash
# 1. Comprehensive 11/11 cross-file integrity gate across raw/, calibration/, seeds/, and processed/
cd pipeline && uv run fe-pipeline validate-all

# 2. Aggregate certified 2027 polling waves as of 2026-12-15 (D05 primary-hypothesis gate)
uv run fe-pipeline polls aggregate --as-of 2026-12-15

# 3. Audit citations offline (4-tier classification + Tier 4 disclosure checks; use --live --cellar-fallback for online verification)
uv run fe-pipeline citations verify ../data/processed/claims.json --dry-run
uv run fe-pipeline citations verify ../data/calibration/benchmark_claims.json --dry-run
uv run fe-pipeline citations verify ../data/seeds/topic_briefs_seed.json --dry-run
```
