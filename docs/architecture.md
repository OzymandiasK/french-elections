# Technical & GCP Architecture Specification

**Project:** France 2027 — Bas les masques (internal slug: `french-elections`)  
**Target Region:** `europe-west9` (Paris, France — EU data residency & low latency)  
**Version:** 0.8.2 — Phase 7A Sync (Updated 2026-12-16 — Phases 0–3 Completed; `v0.2.0` Phase 7A Integrated & Verified; Batch 002 Cross-Model Reconciliation, `data/exports/v0.2.0/`, and Live GCP Provisioning Pending Phase 7B)

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Local["Local Data Engineering & Blind Verification (Python)"]
        ING["Ingestion Connectors\n(Polls, Manifestos, Live AN/Sénat/EP Votes,\nYouTube TV/Debates via Gemini + yt-dlp)"]
        GATE["Programmatic Citation Gate\n(OpenAlex, Crossref, HAL, EU CELLAR, INSEE)"]
        BLIND["Blinded Adversarial Pipeline\n(Gemini Ultra × Claude Max Local Handoff)"]
        AUDIT["Schema Validation & Self-Audit\n(Pydantic v2, Contract A/B/C, Symmetry, α)"]
        ING --> BLIND
        GATE --> BLIND
        BLIND --> AUDIT
    end

    subgraph Repo["Git Repository & GitHub Actions CI"]
        DATA["data/ (Validated JSON & Parquet Corpus\n+ Stylized Editorial Portraits)"]
        CI["GitHub Actions CI\n(pipeline-check, web-check, hygiene-check)"]
        DATA --> CI
    end

    subgraph GCP["Google Cloud Platform (europe-west9 Paris)"]
        AR["Artifact Registry"]
        CR["Cloud Run\n(Next.js App Router: FR/EN UI + API Routes)"]
        FS["Firestore Native (europe-west9)\n10-Shard Pre-Aggregated Anonymous Quiz Buckets"]
        GCS["Cloud Storage\nVersioned Open-Data Export Bundles"]
        MON["Cloud Monitoring\n(/api/health Uptime Check & Budget Alerts)"]
        PROT["16 KiB + Burst & Deepen Limiters /\nOptional Lazy reCAPTCHA Enterprise"]
    end

    AUDIT -->|"Commit validated corpus"| DATA
    DATA -->|"Build-time SSG + Contract D build args"| AR --> CR
    DATA -->|"Audit-gated versioned CSV/JSON/BibTeX"| GCS
    CR <-->|"Atomic bucket increments\n& cached reads"| FS
    PROT --> CR
    MON -.->|"5-min HTTPS probe"| CR
```

---

## 2. Component Stack

### 2.1 Local Research & Data Pipeline (`pipeline/`)
- **Language & Tooling:** Python 3.12+, `uv`, `pydantic` v2, `polars` / `pyarrow` (for Parquet open-data exports), `httpx`, `pytest` (`503/503` offline tests passing, `ruff` clean).
- **Stage-Handoff Execution Model:**
  - Deterministic Python stages handle certified *Loi 1977* polling ingestion with `D05` primary-hypothesis gating (`polls.py`, `require_primary_hypothesis=True` yielding `12` active declared contenders and classifying `hollande` as `non_qualified`), live cross-chamber roll-call ingestion across **Assemblée nationale (14e–17e)**, **Sénat (2006–2026)**, and **European Parliament (EP8–EP10)** (`ingestion/parliament.py` → `data/processed/parliamentary_consistency.json`), `yt-dlp` caption-verified YouTube extraction (`ingestion/youtube.py`), proposition anonymization + Stage-1 framing neutralization + `CONSENSUS_STRENGTH_DECISION_TREE` (`blinding.py`), DOI/URL/passage verification, coordinate computation (`40/40` `all_40` stances), CHES/MARPOR validation, and Contract A self-audits (`audits.py`).
  - LLM reasoning stages (neutralization, Steelman, Critique, blinded 2D scoring, FR↔EN translation verification) emit and consume structured JSON batch envelopes under gitignored `data/blind/` so they run cleanly via local **Gemini AI Ultra** and **Claude Max x5** sessions.
- **Hard Quality Gates (`11/11` `fe-pipeline validate-all`):**
  - Zero-hallucination citation validator (`citations.py`): every citation requires verified DOI/URL status + Tier 1–4 classification, plus an automatic **EU Publications Office CELLAR API fallback** (`https://publications.europa.eu/resource/celex/<CELEX_ID>`, `--cellar-fallback`) whenever `eur-lex.europa.eu` CELEX URLs return AWS WAF challenges (`202`/`403`/`429`/`5xx`).
  - Contract A nullable `insufficient_data` calibration bands (`cal-12`, `cal-22`, `cal-25`) and `28/28` same-polarity (`P` vs. `P`) counterfactual frames validated via `strict_contract_a=True` (`docs/v0.2.0-epistemology-audit.md`).
  - Strict FR/EN bilingual parity, *Imprimerie nationale* editorial French micro-typography (`0` issues), `40/40` stance variance (`≥ 0.15` on `25/25` `deepen_pool`), processed corpus provenance (`archive_url`, `revisions[]`, Contract B `parliamentary_consistency.json`), and coverage symmetry enforced locally and in CI.

### 2.2 Bilingual Web Application (`web/`)
- **Framework & Runtime:** **Next.js `15.5` (App Router)** + **React `19`** + **TypeScript** (`strict: true`, `noUncheckedIndexedAccess: true`) + **Tailwind CSS v4** (`@tailwindcss/postcss`), verified by `51/51` offline unit, contract, and Phase 7A integration tests.
- **Locked Visual Design System (`D19`, `D35`):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times* warm broadsheet aesthetic (`#FBF9F5` paper, `#161D24` charcoal-slate ink, `#025E8A` institutional blue, `#C69214` ochre-gold hairline rules, *Spectral* + *Libre Franklin* + *Barlow Condensed* via `next/font/google`, *Imprimerie nationale* micro-typography, Bret Victor inline lens prose, NYT direct canvas annotations, monochrome copperplate-lithograph portraits + Engraved Archival Guilloché Blind Seals, Mediapart-style documentary claim sheets), strictly governed by the **12 Testable Anti-Slop Design Laws** in [`docs/design-taste-research.md`](./design-taste-research.md). **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is retained in `mockups/v2/` as a secondary reserve reference.
- **Asset & Corpus Hydration:** Build-time memoized (`React.cache`) server loader (`web/src/lib/data.ts`) reads validated JSON directly from `../data/` and fails fast through strict **Zod** schemas (`web/src/lib/schemas.ts`) mirroring Python Pydantic v2 contracts (including Contract A nullable calibration bands, Contract B `ParliamentaryConsistencyFileSchema`, and `all_40` `CandidateStancesSeedFileSchema`), paired with exact TypeScript ports of `compass_math.py` and `veracity.py` (`web/src/lib/math.ts`) plus methodological coverage predicates (`web/src/lib/coverage.ts`: `< 50%` partial-coverage dashed rings/caveats e.g. `riner` `7/40`, and `1 <= N < 8` pilot-sample veracity labels). A deterministic `web/scripts/sync-portraits.mjs` predev/prebuild hook copies the 54 baked portrait assets (`27` WebP plates, `26` Guilloché seals, and `manifest.json`) from `../data/portraits/` into gitignored `web/public/portraits/`.
- **Internationalization, SEO, Security Headers, Docker Contract D & Static Generation (`95` SSG Pages + `2` API Routes):** `next-intl` v4 with clean locale-prefixed routes (`/fr/...`, `/en/...`) and `localeCookie: false` (strict CNIL Art. 9 zero-cookie posture), canonical `metadataBase` / `hreflang` / OpenGraph / Twitter SEO (`web/src/lib/seo.ts`), `/robots.txt` (`web/src/app/robots.ts`), 88-URL bilingual `/sitemap.xml` (`web/src/app/sitemap.ts`), Next.js `output: "standalone"` with `serverExternalPackages: ["@google-cloud/firestore"]`, Contract D `web/Dockerfile` `ARG`/`ENV` build-time propagation (`NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_RECAPTCHA_SITE_KEY`), strict security/privacy HTTP headers (`Content-Security-Policy` with zero Google hosts by default, `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, `Permissions-Policy`), long-lived `/portraits/:path*` caching, lightweight zero-cookie `GET /api/health` liveness probe, and ephemeral `ModeMasqueContext` across all 6 route groups:
  1. `/[locale]` — Interactive 2D Political Compass (12 active declared contenders, 5 Bret Victor inline lenses, 22-wave gold-ochre Campaign Timeline Scrubber, `< 50%` dashed partial-coverage rings, 3 NYT direct callouts, Axis Marginalia popovers, `0ms`-glide tooltip, Apple-curve Mediapart `ClaimSheet` drawer with Wayback `archive_url` links & zero-cookie `youtube-nocookie.com` facade, and leak-free *Mode Masqué* Guilloché seals).
  2. `/[locale]/themes` & `/[locale]/themes/[slug]` (`12` slugs × `2` locales) — Scientific Evidence Briefs with D3/SVG `EmpiricalRangeMicroBar` & dual-register `EmpiricalConsensusPlot` (plausibility band + aligned Core-15 & Deepen-25 candidate stance markers), Schools of Thought, and filterable Tier 1–3 citation bibliographies.
  3. `/[locale]/candidats/[slug]` (`26` polled contenders × `2` locales) & `/[locale]/comparer` — 5-module Candidate Dossiers (Header & 40-item CHES 2024 audit + partial-coverage caveats, D3/SVG Loi 1977 `PollingTrendChart`, 2-layer `ClaimExplorer` with Wayback archive links, `revisions[]` & `YouTubeNoCookieFacade`, live Contract B AN/Sénat/EP `ParliamentaryRecordPanel` with full *Mode Masqué* redaction, `MacroFiscalRealityCheck`) and 2–3 Candidate Side-by-Side Comparator with URL sync (`?c=...`), live Weighted L1 Agreement %, `MiniCompassPlot`, and divergences-only Core-15 matrix.
  4. `/[locale]/quiz` & `/api/quiz/stats` — Strictly candidate-blind Core-15 + anytime-stoppable `+1..25` Deepen Precision stream hydrated across all `40/40` items (`selectNextDeepenItem` variance-ordered, live `(X, Y)` + L1 ranking updates), 5-widget post-quiz dashboard (D3 `QuizResultsCompass` with collision-free `"Vous"`/`"You"` label halo & CNIL `N >= 25` `20×20` `d3.contours` density overlay, ranked L1 `CandidateMatchList`, per-question & top-match `RespondentDistributions`, client-side HTML5 `<canvas>` `1200×630` PNG Share Card + stateless quantized share URL, opt-in scientific context accordion), lazy opt-in `recaptcha-client.ts`, and zero-cookie CNIL-compliant `/api/quiz/stats` (`GET`/`POST`, `runtime = "nodejs"`, `.strict()` Zod, published-corpus allowlists, atomic `deepen_delta`, 10-shard `memory`/`firestore` adapter, `16 KiB` + global & `deepen_delta` burst protection).
  5. `/[locale]/methode` — Editorial methodology, D3/SVG Coverage Symmetry heatmap (`1 − Gini` across 12 active × 8 domains & 40-item stances), Krippendorff’s $\alpha$ reliability scale, interactive 28-fact Contract A Calibration & Left/Right Counterfactual Framing Explorer (handling nullable `insufficient_data` bands), centralized 6-dataset filtered exporter (**JSON**, RFC-4180 **CSV** with UTF-8 BOM, pure-ASCII **BibTeX**, bilingual **APA 7th**) + optional GCS open-data archive strip (`NEXT_PUBLIC_EXPORT_BASE_URL`), and full 8-institute Loi 1977 & 27-portrait Wikimedia Commons attribution registries.
  6. `/[locale]/mentions-legales` (`2` locales) — Bilingual LCEN n° 2004-575 legal notice, CNIL / RGPD Art. 9 zero-cookie privacy policy, 1881 Press Law right of reply & immutable `revisions[]` disclosure, and 1977 Polling Law / iconography credits linked from `EditorialColophon`.

### 2.3 Privacy-by-Design Anonymous Quiz Analytics (Firestore)
Strict compliance with **CNIL / GDPR Art. 9** (political opinion is sensitive data):
- **Never Collected:** No accounts, no cookies, no IP addresses, no device fingerprints, no user-agent logs, no persistent localStorage tracking IDs.
- **Data Stored in Firestore (Strictly Aggregated, `web/src/lib/quiz-stats-store.ts`):**
  - `stats/global_summary/shards/{0..9}`: `completions`, flat `grid` map keyed by `"${y}_${x}"` (`20 × 20` binned `(X, Y)` counts — never nested arrays), `topMatch` map keyed by candidate slug, and `updatedAt: FieldValue.serverTimestamp()`.
  - `stats/question_histograms/shards/{0..9}`: per-question maps under dot-safe keys (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`, `priority2x`, `total`) mapped back to `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read so Firestore dot notation never splits decimal bucket keys.
  - **Sharded Counters & Single-Flight Read Cache:** Distributed across 10 shards per hot aggregate document via atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)` and merged server-side with a configurable in-memory cache (`QUIZ_STATS_CACHE_TTL_MS`, default `45000`, clamped `5000..60000`) plus single-flight promise deduplication and write invalidation to eliminate write contention and minimize read costs during viral TV-debate spikes.
  - **Zero-PII Abuse Protection (`web/src/lib/quiz-protection.ts`, `web/src/lib/recaptcha-client.ts`) & Client Lockout (`infra/firestore.rules`):** Enforces a `16 KiB` payload cap, strict published-corpus allowlists for candidate slugs and quiz item IDs (`HTTP 400`), an unkeyed per-instance aggregate burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`) plus a stricter `deepen_delta` bucket (`QUIZ_STATS_DEEPEN_BURST_LIMIT_PER_MIN`, default `120/min`, zero IP/cookie keying), optional lazy opt-in invisible reCAPTCHA Enterprise (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default to preserve zero third-party cookies), and deny-all client Firestore rules (`allow read, write: if false;`) so only the least-privilege Cloud Run service account (`french-elections-web-sa`, `roles/datastore.user`) accesses shards.
  - **Deepen Precision Atomic Delta:** When a user completes the 15-question core quiz, the client submits their anonymized core delta; if they continue into Deepen Precision (`1..N` extra questions), only the incremental question counts and the `(old_bin → new_bin, old_top_match → new_top_match)` aggregate shift are transmitted via a single-page-lifetime ephemeral state—never storing an individual user profile and never double-counting respondents.
- **Sample Disclaimer & Thresholding:** Respondent distributions display only after reaching a minimum anonymity threshold ($N \ge 25$ respondents) and clearly state they represent an opt-in web sample, not a representative French poll.

### 2.4 Continuous Integration & GCP `europe-west9` Operations (`ci.yml` & `infra/`)
- **Automated GitHub Actions CI (`.github/workflows/ci.yml`):** Runs three parallel jobs on every push and pull request (`permissions: { contents: read }`): `pipeline-check` (`uv sync --locked`, `ruff`, `pytest`, `fe-pipeline validate-all`), `web-check` (`npm ci`, `npm test`, `npx next typegen`, `tsc --noEmit`, `lint`, `build`), and `hygiene-check` (zero git-tracked `data/blind/`, `data/cache/`, `infra/config.env`, or secrets; `bash -n` + `shellcheck` on `infra/*.sh`; zero `vertexaisearch` URLs).
- **Idempotent GCP `europe-west9` IaC (`infra/01..05-*.sh` & `infra/cloudbuild.yaml`, [`docs/v0.2.0-infra-ci.md`](./v0.2.0-infra-ci.md)):**
  - `01-bootstrap-gcp.sh`: Provisions APIs, Artifact Registry, Firestore Native, GCS exports bucket, least-privilege runtime SA, post-2024 Cloud Build dual-SA IAM bindings (default Compute Engine SA + conditional legacy Cloud Build SA), and optional monthly Billing Budget Alerts.
  - `02-deploy-cloud-run.sh` + `cloudbuild.yaml`: Supports `--private` staging vs. `--public` launch, `--service-name` overrides, Contract D `NEXT_PUBLIC_*` build-arg + runtime propagation, and strict reCAPTCHA server/client parity checks.
  - `03-publish-exports.sh`: Enforces an offline `overall_passed === true` gate on `<export_dir>/audit_report.json` before permitting `--update-latest` (overrideable explicitly with `--allow-unpassed-audit`).
  - `04-verify-production.sh`: Verifies live deployments (including `--gcloud-identity-token` / `--auth-bearer` private staging), Contract D LCEN/SEO routes, CSP/HSTS headers, zero `Set-Cookie`, and `/api/quiz/stats` corpus-allowlist HTTP `400` + `N >= 25` probes.
  - `05-setup-monitoring.sh`: Idempotently provisions a 5-minute HTTPS `/api/health` Cloud Monitoring uptime check (`--dry-run` previewable offline) plus an optional email alert policy.

---

## 3. Core Data Entities (Logical Schema Overview)

1. **`Candidate`**: `id`, `name`, `party`, `status` (`active|below_threshold|withdrawn|non_qualified`), `portrait_asset`, `polling` (latest weighted %, scenario notes, historical waves), `coordinates` (`x`, `y`, domain-level breakdowns, CHES/MARPOR reference delta), `veracity_summary`, `voting_record_summary`, `fiscal_summary`.
2. **`Poll`**: `id`, `pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `sample_size`, `margin_of_error`, `hypothesis_label`, `is_primary_hypothesis`, `source_url`, `results[]`.
3. **`Claim`**: `id`, `blind_id`, `candidate_id`, `domain`, `source_type` (`official_program|public_statement|party_platform`), `claim_type` (`empirical_fact|causal_policy|fiscal_legal_feasibility|normative_value`), `verbatim_quote_fr`, `verbatim_quote_en`, `source_url`, `archive_url`, `statement_date`, `neutral_proposition` (`fr`/`en`), `evaluation` (`empirical_support_score`, `support_tier`, `consensus_strength`, `synthesis`, `steelman`, `counter_evidence`, `schools_of_thought[]`, `cross_model_scores`), `citations[]` (with `tier` 1–4, `doi`, `url`, `verified_at`, `orientation_disclosure`), `revisions[]`.
4. **`TopicBrief`**: `id`, `slug`, `domain`, `title` (`fr`/`en`), `scientific_question` (`fr`/`en`), `empirical_consensus_range` (numeric/ordinal scale + literature summary), `linked_claim_ids[]`, `citations[]`.
5. **`QuizItem`**: `id`, `tier` (`core_15|deepen_pool`), `domain`, `statement` (`fr`/`en`), `axis_weights` (`x`, `y`), `polarity`, `candidate_positions[]` (stance `-1..+1` + citation links), `scientific_context` (`fr`/`en` + linked `TopicBrief`/`Claim` IDs).

---

## 4. Phased Delivery Plan

| Phase | Scope & Deliverables | Exit Criteria |
|---|---|---|
| **Phase 0 (Completed)** | Project documentation (`README.md`, `docs/`, including [`docs/design-taste-research.md`](./design-taste-research.md) & 12 Anti-Slop Laws) + Phase-0 v1 archive (`mockups/01–05*.html`) + 3 contrasting Phase-0 v2 flagship editorial editions (`mockups/v2/`) with 12 verified Wikimedia Commons monochrome copperplate-lithograph portraits & Engraved Archival Guilloché Blind Seals. | **Completed (2026-12-15):** User locked **Edition I (*L’Enquête*)** as the flagship design system and preserved **Edition III (*L’Instrument*)** as a retained reserve reference. |
| **Phase 1 (Completed — `v0.1.0`)** | Complete Python `pipeline/`, live-verified 2027 poll waves (`74` hypotheses, `8` institutes) & `26` candidate roster, baked `enquete` editorial portraits (`27` WebP plates + `26` Guilloché seals + `manifest.json`), `28` calibration claims, `12` topic briefs, `40` blind quiz items, Core-15 stances, and **32/32 Gemini × Claude strictly-blind reconciled claims** (`data/processed/claims.json`, `276` live citations), published with the full 4-pillar `audit-v0.1.0` report in `data/exports/v0.1.0/`. | **Completed (2026-12-15):** `v0.1.0` `15`-file open-data bundle verified (`0` manifest mismatches) and hydrated live into `web/`. |
| **Phase 2 (Completed)** | Bilingual FR/EN Next.js `15.5` App Router `web/` app implementing the **locked Edition I (*L’Enquête*) design system** (`mockups/v2/01-le-monde-enquete.html`) and **12 Anti-Slop Design Laws** ([`docs/design-taste-research.md`](./design-taste-research.md)) across all 5 views, hydrated from `data/` and `data/portraits/`. | **Completed (2026-12-15):** Clean TS/ESLint/build and desktop/mobile headless Chromium QA (`0` defects, 12-Law Anti-Slop audit passed). |
| **Phase 3 (Built & Locally Verified)** | Firestore Native 10-shard quiz stats adapter (`web/src/lib/quiz-stats-store.ts`), CNIL Art. 9 zero-PII protection (`web/src/lib/quiz-protection.ts`, `localeCookie: false`), `/api/health`, standalone multi-stage `web/Dockerfile` + `.dockerignore`, hardened `.gitignore`, and idempotent GCP `europe-west9` IaC & E2E audit suite (`infra/`). | **Verified Locally (2026-12-15):** Standalone Docker E2E verification (`43/43` checks, `0` `Set-Cookie`); live GCP provisioning deferred pending `v0.2.0` completion. |
| **`v0.2.0` Phase 7A (Completed — 2026-12-16)** | D05 primary-hypothesis eligibility (`12` active, `hollande` `non_qualified`), Contract A nullable calibration benchmark v2 + Gemini × Claude Calibration v2 cross-model audit ([`v0.2.0-epistemology-audit.md`](./v0.2.0-epistemology-audit.md)), EU CELLAR fallback in `citations.py`, unified `40/40` `candidate_stances_seed.json` ([`v0.2.0-deepen-stances.md`](./v0.2.0-deepen-stances.md)), Batch 001 Wayback/D15 updates + staged Batch 002 & YouTube seeds ([`v0.2.0-corpus-batch002.md`](./v0.2.0-corpus-batch002.md)), live AN/Sénat/EP roll-call ingestion & `parliamentary_consistency.json` ([`v0.2.0-parliamentary-records.md`](./v0.2.0-parliamentary-records.md)), LCEN `/mentions-legales` + SEO + CSP/HSTS + lazy reCAPTCHA + UX caveats + Contract D `Dockerfile` ([`v0.2.0-web-hardening.md`](./v0.2.0-web-hardening.md)), and `.github/workflows/ci.yml` + `infra/05-setup-monitoring.sh` ([`v0.2.0-infra-ci.md`](./v0.2.0-infra-ci.md)). | **Completed (2026-12-16):** `503/503` pipeline tests, `11/11` `fe-pipeline validate-all` gates, `51/51` web tests, `95` SSG pages + `2` API routes, `ruff` / `tsc` / `lint` / `shellcheck` clean. |
| **`v0.2.0` Phase 7B (Pending)** | Independent Claude Max blinded pass on staged Batch 002 (`76` claims), Stage-4 Gemini × Claude reconciliation & relink into `data/processed/claims.json`, `audit-v0.2.0` + `data/exports/v0.2.0/` open-data bundle publication, final `v0.2.0` release changelog entry, and operator-gated GCP `europe-west9` staging/launch. | Pending Claude Max Batch 002 scoring & Stage-4 cross-model reconciliation. |
