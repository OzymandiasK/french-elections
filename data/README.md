# Data Corpus & Provenance Guide

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Schema Version:** `0.1.0`  
**Last Verified:** `2026-12-15`  
**Methodology & Governance References:** [Architecture](../docs/architecture.md) · [Methodology](../docs/methodology.md) · [Decisions D01–D39](../docs/decisions.md) · [Phase 1 Pipeline Guide](../docs/phase1-pipeline.md)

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
│   └── initial_claims_seed.json     # 32 symmetric verbatim 2025–2026 campaign claims (8×4)
├── calibration/                     # Fixed scientific self-audit benchmarks (committed)
│   └── benchmark_claims.json        # 28 canonical verifiable claims + L/R counterfactual frames
├── seeds/                           # Structured bilingual editorial & psychometric seeds (committed)
│   ├── topic_briefs_seed.json       # 12 flagship 2027 evidence briefs (Tier 1–3 citations only)
│   ├── quiz_items_seed.json         # 40 blind quiz items (15 Core-15 + 25 Deepen Precision pool)
│   └── candidate_stances_seed.json  # 180 Core-15 candidate stance slots (12 contenders, CHES-calibrated)
├── processed/                       # Deterministic CLI outputs (generated via `fe-pipeline`)
│   ├── polls.json                   # Versioned ExportEnvelope of validated Poll records
│   ├── candidates_polling.json      # As-of recency-weighted polling & D05 eligibility snapshots
│   └── claims.json                  # 32/32 Gemini × Claude blind-reconciled Claim records (`schemas.Claim`)
├── exports/                         # Versioned open-data bundles (`fe-pipeline export bundle`)
│   ├── v0.1.0/                      # Published v0.1.0 bundle (15 files, 2,119,816 bytes, SHA-256 manifest)
│   └── latest/
│       └── audit_report.json        # Verbatim mirror of `v0.1.0/audit_report.json` (`audit-v0.1.0`, all 4 pillars)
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
| [`raw/initial_claims_seed.json`](./raw/initial_claims_seed.json) | 32 claims | Symmetric 2025–2026 campaign seed batch (`8` contenders × `4` claims; `4` claims × `8` core domains; `30/30` live HTTP 200 URLs; `32/32` verbatim substring verified) containing candidate attribution, bilingual verbatim quotes, and candidate-masked `neutral_proposition` pairs ready for blinded verification. | [`docs/phase1-initial-claims.md`](../docs/phase1-initial-claims.md) |

### 2.2 `data/calibration/` — Scientific Calibration & Counterfactual Benchmark

| File | Records | Schema & Key Fields | Reference Doc |
|---|---:|---|---|
| [`calibration/benchmark_claims.json`](./calibration/benchmark_claims.json) | 28 claims (84 citations) | Fixed gold-standard benchmark (`D17`) spanning all 8 core `PolicyDomain`s, 3 verifiable `ClaimType`s (`empirical_fact`, `causal_policy`, `fiscal_legal_feasibility`), all 5 `SupportTier`s, and all 4 `ConsensusStrength` levels. Each item specifies `id`, `domain`, `claim_type`, bilingual `neutral_proposition`, `[expected_support_min, expected_support_max]`, `expected_support_tier`, `expected_consensus_strength`, bilingual `rationale`, paired `counterfactual_left_frame_fr` / `counterfactual_right_frame_fr`, and live-verified `citations[]`. | [`docs/phase1-epistemology-design.md`](../docs/phase1-epistemology-design.md) |

### 2.3 `data/seeds/` — Editorial Briefs & Psychometric Quiz Bank

| File | Records | Schema & Key Fields | Reference Doc |
|---|---:|---|---|
| [`seeds/topic_briefs_seed.json`](./seeds/topic_briefs_seed.json) | 12 briefs (80 citations) | Flagship 2027 evidence briefs (`D26`) across all 8 core domains: `id`, `slug` (`SlugStr`), `domain`, bilingual `title`, `scientific_question`, `consensus_summary`, quantified `empirical_range` (`low`, `high`, `central_estimate`, `unit`, `consensus_strength`), 2–3 structured `schools_of_thought[]` referencing verified `citation_ids`, and strictly Tier 1–3 `citations[]`. | [`docs/phase1-epistemology-design.md`](../docs/phase1-epistemology-design.md) |
| [`seeds/quiz_items_seed.json`](./seeds/quiz_items_seed.json) | 40 items (`15` core + `25` deepen) | Strictly candidate-blind bilingual psychometric propositions (`D20`, `D27`–`D29`): `id`, `tier` (`core_15` \| `deepen_pool`), `domain` (5 per domain), bilingual `statement`, `axis_weights` (`x`, `y` in `[-1, 1]`), `polarity` (`+1` \| `-1`), `ches_dimension`, `marpor_codes`, `linked_topic_brief_id`, and bilingual `scientific_context`. Exact zero-sum balance: `sum(x) = 0.0` and `sum(y) = 0.0` in both `core_15` and `deepen_pool`, with zero identity leaks. | [`docs/phase1-epistemology-design.md`](../docs/phase1-epistemology-design.md) |
| [`seeds/candidate_stances_seed.json`](./seeds/candidate_stances_seed.json) | 180 slots (`12` × `15`) | Cited Core-15 policy stances across all `12` active declared 2027 contenders: `162` non-null stances backed by `145` unique live HTTP 200 primary URLs (`283` refs) + `18` honest `null` entries (`riner`: 11). Cross-validated against CHES 2024/2019 (`n=9`): Economic `X` Pearson `r = 0.9592`, GAL–TAN `Y` Pearson `r = 0.9582`. | [`docs/phase1-stances-calibration.md`](../docs/phase1-stances-calibration.md) |

### 2.4 `data/processed/` & `data/exports/` — Generated Pipeline Artifacts

- **`data/processed/`** (produced by `fe-pipeline polls aggregate` and `fe-pipeline blind relink`):
  - `polls.json` — Deterministic `ExportEnvelope` (`schema_version`, `exported_at`, `record_count`, `filters_applied`, `records[]` of validated `Poll` objects).
  - `candidates_polling.json` — Snapshot keyed by `as_of_date`, `window_days` (`90`), `half_life_days` (`21.0`), and sorted `candidates[]` with `candidate_id`, `status` (`active`, `below_threshold`, `withdrawn`, `non_qualified`), and full `CandidatePolling` bounds & wave history.
  - `claims.json` — Stage-5 relinked `32/32` evaluated `schemas.Claim` records (`0` normative claims scored, `0` FR typography issues, `0` identity leaks) reconciled strictly blind across independent `gemini-4-neon-xhigh` × `claude-opus-5-5` passes (pre-reconciliation Krippendorff’s $\alpha = 0.8886$ interval / $0.8917$ ordinal over `n=31` numeric pairs, mean $|\Delta S| = 9.29$ pts, `18/32` escalated blind adjudications; post-reconciliation agreement $\alpha = 0.9687$ Gemini / $0.9719$ Claude) backed by `276` live-verified deduplicated citations (`T1=9, T2=198, T3=30, T4=39`). Hydrates live consensus-weighted Veracity % in `web/` across all 8 audited contenders (`philippe` `60.81%`, `attal` `57.21%`, `glucksmann` `52.69%`, `retailleau` `52.62%`, `lisnard` `51.56%`, `roussel` `34.00%`, `melenchon` `32.94%`, `lepen` `32.16%`).
- **`data/exports/v0.1.0/` & `data/exports/latest/`** (produced by `fe-pipeline audit run` and `fe-pipeline export bundle`):
  - `data/exports/v0.1.0/` — Published `15`-file open-data bundle (`2,119,816` bytes total; `verify_bundle_manifest()` returned `0` mismatches):
    - `candidates.{json,csv,parquet}`, `polls.{json,csv,parquet}`, `claims.{json,csv,parquet}` (flat strongly-typed Polars schemas; Snappy-compressed Parquet with `project_slug` & `schema_version` Arrow metadata).
    - `topic_briefs.json` (`12` briefs), `quiz_items.json` (`40` items) — deterministic sorted JSON envelopes.
    - `citations.bib` (`321` deduped citations; pure-ASCII BibTeX with French diacritic & scientific symbol escaping, collision-free keys, and Tier 4 orientation notes).
    - `citations_apa.txt` (`321` deduplicated APA 7th edition references).
    - `audit_report.json` (`audit-v0.1.0` full 4-pillar `AuditReport`, SHA-256 `e9dd21cbc82445a209410e523192ee21ff8b65daee9d71e5baf5f7f8324cd58e`, `overall_passed=false`):
      1. **Krippendorff’s $\alpha$ — PASS:** `0.8886` (`31` paired claims, `mean |ΔS| = 9.29`, escalation `54.8%`).
      2. **Coverage Symmetry — FAIL:** `0.3077` (`13` candidates, `32` claims, `77` expected `v0.1.0` pilot gaps).
      3. **Calibration Benchmark — FAIL:** `n=28` single-pass blind (`pass_rate = 46.4%` [`13/28`], `MAE = 5.11` pts, `max_drift = 20.00` pts; diagnoses single-pass bimodal polarization on middle-band hedged items, validating full Steelman/Critique + Gemini × Claude reconciliation for production claims).
      4. **Counterfactual Framing — FAIL:** `n=28` paired blind (raw `mean |Δ| = 34.61` pts, `max |Δ| = 88.00` pts, `directional_bias = +12.96` pts; `14/15` flagged items in `benchmark_claims.json` carry polarity-inverted `P` vs `¬P` frames, whereas the `14` same-polarity pairs average `mean |Δ| = 4.57` pts with `12/14` within `|Δ| ≤ 4.0` pts and only `1` outlier `cal-04` — targeted for `v0.2.0` benchmark revision).
      - Additional gates: Quiz Psychometrics (`40` items, `0` leaks, PASS), FR Typography (`0` issues, PASS), `bilingual_parity_pass_rate = 1.0`, `citation_gate_pass_rate = 1.0` (`276` citations).
    - `manifest.json` (`ExportManifest` recording exact byte sizes, record counts, and 64-char SHA-256 checksums for all `14` tracked artifacts).
  - `data/exports/latest/audit_report.json` — Verbatim mirror of `data/exports/v0.1.0/audit_report.json` (identical SHA-256 `e9dd21cbc82445a209410e523192ee21ff8b65daee9d71e5baf5f7f8324cd58e`) consumed directly by `web/` (`/fr/methode` & `/en/methode` across all 4 live audit pillars).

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
2. **Polling Law Compliance (`D02`, `D05`):** Every poll must originate from a certified *Commission des sondages* institute in `french_elections.config.CERTIFIED_POLLSTERS` and carry full *Loi du 19 juillet 1977* metadata (`pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `sample_size`, `sampling_method`, `margin_of_error`, `source_url`). Multi-hypothesis waves are deduplicated per wave before applying the 90-day / `≥ 2%` / `≥ 3` waves / `≥ 2` institutes eligibility gate.
3. **Bilingual Parity (`D01`):** Published claim summaries, neutral propositions, evaluations, topic briefs, quiz items, and Tier 4 disclosures must provide non-empty French (`fr`) and English (`en`) fields.
4. **French Micro-Typography (*Imprimerie nationale*):** All French text fields (`fr`, `*_fr`) must pass `french_elections.typography.check_french_typography()` with zero issues — narrow no-break space (`\u202F`) before `:`, `;`, `!`, `?`, `%`, French guillemets `«\u202F...\u202F»`, and decimal commas (`2,4\u202F%`).
5. **Portrait Licensing (`D19`):** Every portrait reference in `raw/portrait_sources.json` requires verifiable Wikimedia Commons or institutional attribution (`author`, `license`, `source_url`), zero scraped press photos, and zero synthetic cartoon likenesses.

---

## 4. Zero-Hallucination Policy (`D09`, `D14`, `D16`, `D37`)

No LLM-generated claim verdict, academic citation, polling number, parliamentary vote, or video quote may enter `data/` unverified:

- **Programmatic Citation Gate (`D14`):** Every DOI must resolve via Crossref or OpenAlex; every non-DOI institutional URL must resolve live via HTTP 200 (with Wayback Machine archival tracking per `D16`); and excerpts undergo token-overlap verification to block fabricated quotes or spoofed DOIs.
- **4-Tier Evidence Pyramid (`D09`):**
  - **Tier 1:** Peer-reviewed meta-analyses, systematic reviews, Cochrane/Campbell, IPCC, IPBES.
  - **Tier 2:** Peer-reviewed journal studies & independent public bodies (INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE, Haut Conseil pour le Climat, Conseil d'État, Conseil constitutionnel, COR, DREES, DARES, Vie-publique).
  - **Tier 3:** Academic working papers (NBER, CEPR, HAL, IZA, SSRN) & institutional macro models (OECD, IMF, World Bank, ECB, OFCE, ADEME, Banque de France).
  - **Tier 4:** Think tanks & expert commentary (e.g., Institut Montaigne, Terra Nova, iFRAP, Institut Rousseau, Fondapol, CEPII) — **always** require a bilingual `orientation_disclosure`, can **never** be promoted to Tiers 1–3, and can **never** override unanimous Tier 1–2 evidence on their own.
- **Hard Consensus Downgrades:** Claims with zero surviving verified Tier 1–3 citations are deterministically downgraded to `ConsensusStrength.INSUFFICIENT_DATA` (`weight = 0.0`, excluded from headline veracity averages). `ConsensusStrength.HIGH` requires at least one verified Tier 1–2 citation. `ClaimType.NORMATIVE_VALUE` claims are structurally barred from veracity scoring (`evaluation=None`).
- **YouTube Quote Verification (`D37`):** Multimodal Gemini video extractions must pass deterministic `yt-dlp` VTT/JSON3 caption matching (`drift <= 10.0s`) before publishing `?t=<sec>s` links and zero-cookie `youtube-nocookie.com` embeds.

---

## 5. Quick Validation Commands

Run from the `pipeline/` directory using `uv`:

```bash
# 1. Comprehensive cross-file integrity gate across raw/, calibration/, and seeds/
cd pipeline && uv run fe-pipeline validate-all

# 2. Aggregate certified 2027 polling waves as of 2026-12-15
uv run fe-pipeline polls aggregate --as-of 2026-12-15

# 3. Audit citations offline (4-tier classification + Tier 4 disclosure checks)
uv run fe-pipeline citations verify ../data/processed/claims.json --dry-run
uv run fe-pipeline citations verify ../data/calibration/benchmark_claims.json --dry-run
uv run fe-pipeline citations verify ../data/seeds/topic_briefs_seed.json --dry-run
```
