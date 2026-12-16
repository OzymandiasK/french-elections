# Technical & GCP Architecture Specification

**Project:** France 2027 — Bas les masques (internal slug: `french-elections`)  
**Target Region:** `europe-west9` (Paris, France — EU data residency & low latency)  
**Version:** 0.7.0 (Updated 2026-12-15 — Phase 0 Completed, Phase 1 Pipeline & Portraits Verified, Phase 2 Bilingual *L’Enquête* Web App Completed, Phase 3 Firestore Sharded Adapter, Standalone Container & `europe-west9` IaC Built & Locally Verified — Live GCP Provisioning Deferred)

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Local["Local Data Engineering & Blind Verification (Python)"]
        ING["Ingestion Connectors\n(Polls, Manifestos, Parl. Votes,\nYouTube TV/Debates via Gemini + yt-dlp)"]
        GATE["Programmatic Citation Gate\n(OpenAlex, Crossref, HAL, INSEE, Eurostat)"]
        BLIND["Blinded Adversarial Pipeline\n(Gemini Ultra × Claude Max Local Handoff)"]
        AUDIT["Schema Validation & Self-Audit\n(Pydantic v2, Symmetry, Calibration, α)"]
        ING --> BLIND
        GATE --> BLIND
        BLIND --> AUDIT
    end

    subgraph Repo["Git Repository (Single Source of Truth)"]
        DATA["data/ (Validated JSON & Parquet Corpus\n+ Stylized Editorial Portraits)"]
    end

    subgraph GCP["Google Cloud Platform (europe-west9 Paris)"]
        AR["Artifact Registry"]
        CR["Cloud Run\n(Next.js App Router: FR/EN UI + API Routes)"]
        FS["Firestore Native (europe-west9)\n10-Shard Pre-Aggregated Anonymous Quiz Buckets"]
        GCS["Cloud Storage\nVersioned Open-Data Export Bundles"]
        PROT["16 KiB + Burst Limiter /\nOptional Invisible reCAPTCHA Enterprise"]
    end

    AUDIT -->|"Commit validated corpus"| DATA
    DATA -->|"Build-time SSG + API data"| AR --> CR
    DATA -->|"Publish versioned CSV/JSON/BibTeX"| GCS
    CR <-->|"Atomic bucket increments\n& cached reads"| FS
    PROT --> CR
```

---

## 2. Component Stack

### 2.1 Local Research & Data Pipeline (`pipeline/`)
- **Language & Tooling:** Python 3.12+, `uv`, `pydantic` v2, `polars` / `pyarrow` (for Parquet open-data exports), `httpx`, `pytest`.
- **Stage-Handoff Execution Model:**
  - Deterministic Python stages handle scraping/API ingestion, proposition anonymization, DOI/URL/passage verification, coordinate computation, CHES/MARPOR validation, and self-audits.
  - LLM reasoning stages (neutralization, Steelman, Critique, blinded 2D scoring, FR↔EN translation verification) emit and consume structured JSON batch envelopes so they can be executed cleanly via local **Gemini AI Ultra** and **Claude Max x5** sessions (with optional direct API adapters as a fallback).
- **Hard Quality Gates:**
  - Zero-hallucination citation validator: every citation requires verified DOI/URL status + Tier 1–4 classification.
  - Strict FR/EN bilingual completeness check across all published fields.
  - Coverage symmetry and schema conformance enforced in CI/local pre-commit.

### 2.2 Bilingual Web Application (`web/`)
- **Framework & Runtime:** **Next.js `15.5` (App Router)** + **React `19`** + **TypeScript** (`strict: true`, `noUncheckedIndexedAccess: true`) + **Tailwind CSS v4** (`@tailwindcss/postcss`).
- **Locked Visual Design System (`D19`, `D35`):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times* warm broadsheet aesthetic (`#FBF9F5` paper, `#161D24` charcoal-slate ink, `#025E8A` institutional blue, `#C69214` ochre-gold hairline rules, *Spectral* + *Libre Franklin* + *Barlow Condensed* via `next/font/google`, *Imprimerie nationale* micro-typography, Bret Victor inline lens prose, NYT direct canvas annotations, monochrome copperplate-lithograph portraits + Engraved Archival Guilloché Blind Seals, Mediapart-style documentary claim sheets), strictly governed by the **12 Testable Anti-Slop Design Laws** in [`docs/design-taste-research.md`](./design-taste-research.md). **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is retained in `mockups/v2/` as a secondary reserve reference.
- **Asset & Corpus Hydration:** Build-time memoized (`React.cache`) server loader (`web/src/lib/data.ts`) reads validated JSON directly from `../data/` and fails fast through strict **Zod** schemas (`web/src/lib/schemas.ts`) mirroring Python Pydantic v2 contracts, paired with exact TypeScript ports of `compass_math.py` and `veracity.py` (`web/src/lib/math.ts`). A deterministic `web/scripts/sync-portraits.mjs` predev/prebuild hook copies the 54 baked portrait assets (`27` WebP plates, `26` Guilloché seals, and `manifest.json`) from `../data/portraits/` into gitignored `web/public/portraits/`.
- **Internationalization, Security Headers & Static Generation (`91` SSG Pages + `2` API Routes):** `next-intl` v4 with clean locale-prefixed routes (`/fr/...`, `/en/...`) and `localeCookie: false` (strict CNIL Art. 9 zero-cookie posture), localized SEO metadata, Next.js `output: "standalone"` with `serverExternalPackages: ["@google-cloud/firestore"]`, strict security/privacy HTTP headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy`, `X-Frame-Options: DENY`, `Permissions-Policy`), long-lived `/portraits/:path*` caching, lightweight zero-cookie `GET /api/health` liveness probe, and ephemeral `ModeMasqueContext` across all 5 views:
  1. `/[locale]` — Interactive 2D Political Compass (5 Bret Victor inline lenses, 22-wave gold-ochre Campaign Timeline Scrubber, 3 NYT direct callouts, Axis Marginalia popovers, `0ms`-glide tooltip, Apple-curve Mediapart `ClaimSheet` drawer with zero-cookie `youtube-nocookie.com` facade, and leak-free *Mode Masqué* Guilloché seals).
  2. `/[locale]/themes` & `/[locale]/themes/[slug]` (`12` slugs × `2` locales) — Scientific Evidence Briefs with D3/SVG `EmpiricalRangeMicroBar` & dual-register `EmpiricalConsensusPlot` (plausibility band + aligned candidate stance markers), Schools of Thought, and filterable Tier 1–3 citation bibliographies.
  3. `/[locale]/candidats/[slug]` (`26` polled contenders × `2` locales) & `/[locale]/comparer` — 5-module Candidate Dossiers (Header & CHES 2024 audit, D3/SVG Loi 1977 `PollingTrendChart`, 2-layer `ClaimExplorer` with `YouTubeNoCookieFacade`, verified AN/Sénat/EP/Wikidata `ParliamentaryRecordPanel`, `MacroFiscalRealityCheck`) and 2–3 Candidate Side-by-Side Comparator with URL sync (`?c=...`), live Weighted L1 Agreement %, `MiniCompassPlot`, and divergences-only Core-15 matrix.
  4. `/[locale]/quiz` & `/api/quiz/stats` — Strictly candidate-blind Core-15 + anytime-stoppable `+1..25` Deepen Precision stream (`selectNextDeepenItem`), 5-widget post-quiz dashboard (D3 `QuizResultsCompass` with collision-free `"Vous"`/`"You"` label halo & CNIL `N >= 25` `20×20` `d3.contours` density overlay, ranked L1 `CandidateMatchList`, per-question & top-match `RespondentDistributions`, client-side HTML5 `<canvas>` `1200×630` PNG Share Card + stateless quantized share URL, opt-in scientific context accordion), and zero-cookie CNIL-compliant `/api/quiz/stats` (`GET`/`POST`, `runtime = "nodejs"`, `.strict()` Zod, atomic `deepen_delta`, 10-shard `InMemoryShardedQuizStatsStore` / `FirestoreShardedQuizStatsStore` adapter, and zero-PII 16 KiB + aggregate burst protection).
  5. `/[locale]/methode` — Editorial methodology, D3/SVG Coverage Symmetry heatmap (`1 − Gini`), Krippendorff’s $\alpha$ reliability scale, interactive 28-fact Calibration & Left/Right Counterfactual Framing Explorer, centralized 6-dataset filtered exporter (**JSON**, RFC-4180 **CSV** with UTF-8 BOM, pure-ASCII **BibTeX**, bilingual **APA 7th**), and full 8-institute Loi 1977 & 27-portrait Wikimedia Commons attribution registries.

### 2.3 Privacy-by-Design Anonymous Quiz Analytics (Firestore)
Strict compliance with **CNIL / GDPR Art. 9** (political opinion is sensitive data):
- **Never Collected:** No accounts, no cookies, no IP addresses, no device fingerprints, no user-agent logs, no persistent localStorage tracking IDs.
- **Data Stored in Firestore (Strictly Aggregated, `web/src/lib/quiz-stats-store.ts`):**
  - `stats/global_summary/shards/{0..9}`: `completions`, flat `grid` map keyed by `"${y}_${x}"` (`20 × 20` binned `(X, Y)` counts — never nested arrays), `topMatch` map keyed by candidate slug, and `updatedAt: FieldValue.serverTimestamp()`.
  - `stats/question_histograms/shards/{0..9}`: per-question maps under dot-safe keys (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`, `priority2x`, `total`) mapped back to `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read so Firestore dot notation never splits decimal bucket keys.
  - **Sharded Counters & Single-Flight Read Cache:** Distributed across 10 shards per hot aggregate document via atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)` and merged server-side with a configurable in-memory cache (`QUIZ_STATS_CACHE_TTL_MS`, default `45000`, clamped `5000..60000`) plus single-flight promise deduplication and write invalidation to eliminate write contention and minimize read costs during viral TV-debate spikes.
  - **Zero-PII Abuse Protection (`web/src/lib/quiz-protection.ts`) & Client Lockout (`infra/firestore.rules`):** Enforces a `16 KiB` payload cap, an unkeyed per-instance aggregate burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`, zero IP/cookie keying), optional opt-in invisible reCAPTCHA Enterprise (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default to preserve zero third-party cookies), and deny-all client Firestore rules (`allow read, write: if false;`) so only the least-privilege Cloud Run service account (`french-elections-web-sa`, `roles/datastore.user`) accesses shards.
  - **Deepen Precision Atomic Delta:** When a user completes the 15-question core quiz, the client submits their anonymized core delta; if they continue into Deepen Precision (`1..N` extra questions), only the incremental question counts and the `(old_bin → new_bin, old_top_match → new_top_match)` aggregate shift are transmitted via a single-page-lifetime ephemeral state—never storing an individual user profile and never double-counting respondents.
- **Sample Disclaimer & Thresholding:** Respondent distributions display only after reaching a minimum anonymity threshold ($N \ge 25$ respondents) and clearly state they represent an opt-in web sample, not a representative French poll.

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
| **Phase 1 (Built & Verified — Awaiting Final Blind Reconciliation)** | Complete Python `pipeline/` (`uv`, Pydantic v2, `fe-pipeline` CLI, `414/414` offline tests, `ruff` clean, `9/9` `validate-all` gates), live-verified 2027 poll waves (`74` hypotheses across `8` certified institutes) & `26` candidate roster, baked `enquete` editorial portraits (`27` `220×220` copperplate-lithograph WebP plates + `26` Guilloché blind seals `A`–`Z` + `manifest.json` in `data/portraits/`), `28` calibration claims, `12` flagship Tier 1–3 topic briefs, `40` blind quiz items, CHES-calibrated Core-15 stances ($r \approx 0.96$), and `32` symmetric verbatim claims primed into candidate-masked `batch-2026-12-15-001`. | Pipeline, portraits, and seed corpus 100% verified; awaiting only final Gemini × Claude blind batch reconciliation, Stage 5 relink, and v0.1.0 open-data export bundle. |
| **Phase 2 (Completed)** | Bilingual FR/EN Next.js `15.5` App Router `web/` app implementing the **locked Edition I (*L’Enquête*) design system** (`mockups/v2/01-le-monde-enquete.html`) and **12 Anti-Slop Design Laws** ([`docs/design-taste-research.md`](./design-taste-research.md)) across all 5 views (Compass, Topics/Briefs, Candidate Dossiers + Comparator, Adaptive Quiz + Results + Share Card + `/api/quiz/stats`, Methodology + Self-Audit Suite + Open-Data Exporter), hydrated from `data/` and `data/portraits/`. | **Completed (2026-12-15):** `npx tsc --noEmit`, `npm run lint`, and `npm run build` (`91/91` SSG pages + `/api/quiz/stats`) passed with `0` errors/warnings; `24/24` headless Chrome E2E checks clean at `1440×900` & `390×844` across `/fr` & `/en` (`0` console/HTTP/overflow/FR-typography/Mode-Masqué-leak defects; 12-Law Anti-Slop audit passed). |
| **Phase 3 (Built & Locally Verified — Live GCP Deferred)** | Firestore Native 10-shard quiz stats adapter (`web/src/lib/quiz-stats-store.ts`), CNIL Art. 9 zero-PII protection (`web/src/lib/quiz-protection.ts`, `localeCookie: false`), `/api/health`, standalone multi-stage `web/Dockerfile` + `.dockerignore`, hardened `.gitignore` (`data/blind/`, `infra/config.env`), and idempotent GCP `europe-west9` IaC & E2E audit suite (`infra/`). | **Built & Locally Verified (2026-12-15):** `14/14` offline unit/route tests, `0` TS/ESLint warnings, `91/91` SSG pages + `2` API routes, and standalone Docker container verification (`43/43` `infra/04-verify-production.sh --smoke-write` + `N=25` anonymity threshold & `deepen_delta` checks, `0` `Set-Cookie` headers); live GCP provisioning intentionally deferred until full completion. |
