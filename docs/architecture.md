# Technical & GCP Architecture Specification

**Project:** France 2027 — Bas les masques (internal slug: `french-elections`)  
**Target Region:** `europe-west9` (Paris, France — EU data residency & low latency)  
**Version:** 0.5.0 (Updated 2026-12-15 — Phase 0 Completed, Phase 1 Pipeline & Portraits Built/Verified, Phase 2 Active)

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
        FS["Firestore Native (eur3/europe-west9)\nPre-Aggregated Anonymous Quiz Buckets"]
        GCS["Cloud Storage\nVersioned Open-Data Export Bundles"]
        PROT["Cloud Run Rate Limits /\nOptional Invisible reCAPTCHA Enterprise"]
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
- **Framework:** **Next.js (App Router)** + **TypeScript** + **Tailwind CSS**.
- **Locked Visual Design System (`D19`, `D35`):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times* warm broadsheet aesthetic (`#FBF9F5` paper, `#161D24` charcoal-slate ink, `#025E8A` institutional blue, `#C69214` ochre-gold hairline rules, *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* micro-typography, Bret Victor inline lens prose, NYT direct canvas annotations, monochrome copperplate-lithograph portraits + Engraved Archival Guilloché Blind Seals, Mediapart-style documentary claim sheets), strictly governed by the **12 Testable Anti-Slop Design Laws** in [`docs/design-taste-research.md`](./design-taste-research.md). **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is retained in `mockups/v2/` as a secondary reserve reference.
- **Internationalization:** `next-intl` with clean locale-prefixed routes (`/fr/...`, `/en/...`) and localized SEO metadata.
- **Data Visualization:** Custom **D3.js + React SVG** components for:
  - Interactive 2D Cartesian Compass (polling-scaled circular portraits, smooth X-axis gradient rings, force-directed anti-overlap nudging with exact-coordinate anchor indicators, hover tooltips on desktop & tap-to-inspect on mobile, smooth animated filter transitions, and the interactive **"Mode Masqué / Bas les masques"** blind-reveal toggle).
  - Zero-cookie click-to-load `youtube-nocookie.com` timestamped clip facade inside Layer 2 of YouTube-sourced claim cards (loads zero third-party scripts/cookies until user interaction).
  - Anonymous Respondent 2D Kernel Density / Contour overlay on the Quiz Results compass.
  - Schools-of-Thought Empirical Consensus Range & Candidate Claim Marker plots.
  - Polling trend charts & Per-Question Respondent Histograms.
  - Client-side Canvas/SVG privacy-safe PNG Share Card exporter.
- **Validation:** Shared **Zod** schemas mirroring Python Pydantic contracts so build-time data loading fails fast on any contract drift.

### 2.3 Privacy-by-Design Anonymous Quiz Analytics (Firestore)
Strict compliance with **CNIL / GDPR Art. 9** (political opinion is sensitive data):
- **Never Collected:** No accounts, no cookies, no IP addresses, no device fingerprints, no user-agent logs, no persistent localStorage tracking IDs.
- **Data Stored in Firestore (Strictly Aggregated):**
  - `stats/global_summary`: total completions, 2D density grid (`20 × 20` binned `(X, Y)` counts), candidate top-match counts.
  - `stats/question_histograms`: per-question counts across the 5 Likert buckets + `skip` + `important_2x` counts.
  - **Sharded Counters:** Distributed across e.g. 10 shards per hot aggregate document and merged server-side with a short in-memory cache (`30–60s` TTL) to eliminate Firestore write contention and minimize read costs during viral TV-debate spikes.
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
| **Phase 2 (Active)** | Bilingual FR/EN Next.js `web/` app implementing the **locked Edition I (*L’Enquête*) design system** (`mockups/v2/01-le-monde-enquete.html`) and **12 Anti-Slop Design Laws** ([`docs/design-taste-research.md`](./design-taste-research.md)) across all 5 views (Compass, Candidate Dossiers + Comparator, Topics/Briefs, Adaptive Quiz + Results + Share Card, Methodology & Filtered Data Exports), hydrated from `data/` and `data/portraits/`, retaining Edition III (*L’Instrument*) as secondary reserve reference. | All interactive features verified locally (desktop + mobile) with automated tests, zero console/layout defects, and 12-Law Anti-Slop audit. |
| **Phase 3 (Planned)** | GCP `europe-west9` IaC/deployment scripts (Cloud Run, Firestore sharded aggregates, Cloud Storage exports, optional reCAPTCHA Enterprise/rate limits), security & CNIL privacy audit, production launch. | Live URL running smoothly on GCP `europe-west9` within target budget. |
