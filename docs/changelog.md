# Changelog

All notable project milestones, methodology revisions, and architectural updates for **France 2027 — Bas les masques** are documented here.

---

## [0.8.0] — 2026-12-15

### Delivered — Phase 1 → Phase 2 Milestone: Gemini × Claude Blind Reconciliation, `v0.1.0` Open-Data Bundle & Live `web/` Veracity Hydration
Completed end-to-end strictly-blind cross-model verification on the initial 32-claim 2027 corpus (`batch-2026-12-15-001`), published the verified `v0.1.0` open-data export bundle and `audit-v0.1.0` self-audit report, and hydrated live Veracity % and Layer-2 scientific breakdowns across the bilingual *L’Enquête* web application:

- **Stage-1 Claude Max Blind Audit & Live `CitationGate` Calibration (`pipeline/src/french_elections/citations.py`, `pipeline/tests/test_citations.py`):**
  - Expanded `TIER_2_DOMAINS` with `16` official FR/EU/UK institutional domains, added `strategie-plan.gouv.fr` to `TIER_3_MACRO_MODEL_DOMAINS` and `10.1101/` to `TIER_3_DOI_PREFIXES`, and added OpenAlex abstract fallback in `CitationGate.verify_citation()` (`verification_source="crossref+openalex"` on recovery) without relaxing D14 overlap thresholds or Tier 4 disclosure rules.
  - Re-ran live strictly-blind `CitationGate` on Claude batch 001 (`188` proposed): **`188/188` live HTTP 200 / DOI resolved** (`0` dead/fabricated), raising verified acceptance from **`124/188` (`65.96%`) → `168/188` (`89.36%`, `+44` recovered)** (`T1=6, T2=113, T3=15, T4=34`; `http=137, crossref=28, crossref+openalex=3`), with `32/32` UUID match, `0` true identity leaks, `0` FR typography issues, `1/32` D09/D14 downgrade (down from `4/32` baseline), and `1/32` `insufficient_data` item (`e53bb6b8`).
  - Added parametrized unit tests covering all `16` Tier 2 domains, `strategie-plan.gouv.fr` + `10.1101/`, and OpenAlex abstract fallback (positive recovery + spoofed-DOI rejection): **`433` passing pytest tests** (`0` failed), `ruff check src tests` clean, and `fe-pipeline validate-all` `9/9` passed.
- **Stage-4 Blind Cross-Model Reconciliation (`gemini-4-neon-xhigh` × `claude-opus-5-5`, 32 matched pairs):**
  - **Pre-reconciliation independent IRR (`n=31` numeric pairs + `1` null/`insufficient_data` pair):** Krippendorff’s $\alpha = \mathbf{0.8886}$ interval ($\mathbf{0.8917}$ ordinal, passing the $\ge 0.67$ gate), mean $|\Delta S| = \mathbf{9.29}$ pts (`9.2903`), max $|\Delta S| = \mathbf{26.0}$ pts.
  - **Escalated blind adjudications:** **`18/32`** (`56.25%`; `17/31` numeric = `54.84%`) escalated vs. `14/32` agreed — **`3`** dual-trigger ($|\Delta S| > 15$ + consensus mismatch), **`1`** `insufficient_data`/null mismatch, and **`14`** consensus-mismatch-only ($|\Delta S| \le 15$).
  - **Post-reconciliation agreement (`n=31` numeric pairs vs. locked Stage-4 scores):** Gemini vs. reconciled $\alpha = \mathbf{0.9687}$ (ordinal `0.9511`), Claude vs. reconciled $\alpha = \mathbf{0.9719}$ (ordinal `0.9634`).
  - **Final locked distributions & pooled citations:** Consensus `high=14, moderate=12, contested=5` (`10` `SchoolOfThought` objects), `insufficient_data=1`; Support tier `supported=3, mostly_supported=7, mixed_nuanced=6, mostly_contradicted=10, contradicted=5, null=1`; **`276`** live-verified deduplicated citations (`T1=9, T2=198, T3=30, T4=39`; `http=211, crossref=61, crossref+openalex=3, openalex=1`), `0` identity leaks, `0` FR typography issues.
- **Stage-5 Post-Lock Relink, `audit-v0.1.0` Self-Audit & `v0.1.0` Open-Data Bundle (`data/processed/claims.json`, `data/exports/v0.1.0/`, `data/exports/latest/audit_report.json`):**
  - Relinked `32/32` evaluated strict `schemas.Claim` records into `data/processed/claims.json` (`0` normative claims scored, `0` FR typography issues).
  - **Live per-candidate consensus-weighted Veracity % across all 8 audited contenders:** Édouard Philippe **`60.81%`** (`mostly_supported`, `N=3/4`), Gabriel Attal **`57.21%`** (`mixed_nuanced`, `N=4/4`), Raphaël Glucksmann **`52.69%`** (`mixed_nuanced`, `N=4/4`), Bruno Retailleau **`52.62%`** (`mixed_nuanced`, `N=4/4`), David Lisnard **`51.56%`** (`mixed_nuanced`, `N=4/4`), Fabien Roussel **`34.00%`** (`mostly_contradicted`, `N=4/4`), Jean-Luc Mélenchon **`32.94%`** (`mostly_contradicted`, `N=4/4`), Marine Le Pen **`32.16%`** (`mostly_contradicted`, `N=4/4`).
  - Generated `audit-v0.1.0` (`AuditReport`: Krippendorff’s $\alpha = 0.8886$ PASS, Quiz Psychometrics `40` items / `0` leaks PASS, FR Typography `0` issues PASS, Coverage Symmetry `0.3077` across `13` candidates / `32` claims / `77` expected v0.1.0 gaps) and published the `data/exports/v0.1.0/` open-data bundle (**`15` files**, **`2,119,409` bytes** total — JSON, CSV, Snappy Parquet, `321` deduped citations in pure-ASCII `citations.bib` & `citations_apa.txt`, `topic_briefs.json`, `quiz_items.json`, `audit_report.json`, and `manifest.json` with `verify_bundle_manifest()` **`0` mismatches**), mirrored verbatim to `data/exports/latest/audit_report.json`.
- **Live `web/` Veracity Hydration & Verification (`web/src/`, `web/messages/`):**
  - Delivered `14` targeted UI, data-hydration, and *Mode Masqué* refinements across `web/src/` and `web/messages/`: joined `sourceOutlet` and preserved YouTube/revision fields on `HydratedClaim`; added inline `(N claims)` and 4-segment consensus bars across `ClaimSheet`, `ComparatorView`, and `CandidateMatchList`; surfaced `schools_of_thought`, `reconciliation_triggered`, and bilingual `reconciliation_notes` in Layer-2 breakdowns; cleared stale pending copy on `TopicBriefDetailView`, `MethodologyView`, and `OpenDataExporterHub`; wired live `AuditReport` coverage symmetry into `CoverageSymmetryVisualizer` and veiled exporter `<option value>` attributes in *Mode Masqué*.
  - **Verification:** `14/14` unit tests (`4` suites), `0` TypeScript errors, `0` ESLint errors/warnings, **`91/91` SSG pages** compiled cleanly against live `data/processed/claims.json` and `data/exports/latest/audit_report.json`, and **`22/22` headless Chromium route×viewport checks** (`11` routes × `1440×900` & `390×844`) with **`0`** console/page/HTTP errors, **`0`** horizontal overflow, and **`0`** *Mode Masqué* text or DOM-attribute leaks.

---

## [0.7.0] — 2026-12-15

### Delivered — Phase 3 Firestore Sharded Adapter, Standalone Container & GCP `europe-west9` IaC (Verified Locally; Live GCP Deferred)
Built and locally verified the full production backend, CNIL Art. 9 zero-cookie/zero-PII hardening, standalone Docker containerization, and idempotent GCP `europe-west9` (Paris) deployment suite while keeping live GCP provisioning deferred until full project completion:

- **Firestore Native 10-Shard Quiz Stats Adapter & Zero-PII Protection (`web/src/lib/`, `web/src/app/api/quiz/stats/route.ts`, `web/tests/`):**
  - Implemented `QuizStatsStoreAdapter`, `InMemoryShardedQuizStatsStore`, `FirestoreShardedQuizStatsStore`, and lazy `getQuizStatsStore()` in `web/src/lib/quiz-stats-store.ts` backed by `@google-cloud/firestore` (ADC on Cloud Run, optional `FIRESTORE_PROJECT_ID`/`GOOGLE_CLOUD_PROJECT`/`FIRESTORE_DATABASE_ID`/`FIRESTORE_EMULATOR_HOST`, zero GCP credentials required for local dev or `next build`).
  - Persists strictly anonymous aggregates across 10 shards (`stats/global_summary/shards/{0..9}` with flat `"${y}_${x}"` grid maps; `stats/question_histograms/shards/{0..9}` with dot-safe keys `m1|m05|z0|p05|p1|skip|priority2x|total` mapped cleanly back to `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read) using atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)`, zero double-counting on `deepen_delta`, non-negative clamping, and a configurable `45s` server-side read cache (`QUIZ_STATS_CACHE_TTL_MS`, clamped `5000..60000`) with single-flight promise deduplication and generation-safe write invalidation.
  - Added `web/src/lib/quiz-protection.ts` enforcing a `16 KiB` POST payload cap, an unkeyed per-instance aggregate burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`, zero IP/cookie/User-Agent inspection), and opt-in invisible reCAPTCHA Enterprise verification (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default).
  - Added `14` deterministic offline unit & route tests in `web/tests/quiz-stats.test.ts` (`npm test` via `tsx --test`), passing `14/14` with `0` TS/ESLint errors.
- **CNIL Zero-Cookie Hardening, Security Headers & Standalone Containerization (`web/`, `.gitignore`, `.dockerignore`):**
  - Hardened `.gitignore` to ignore the entire `data/blind/` directory and `infra/config.env` (`D03` public-ready hygiene).
  - Set `localeCookie: false` in `web/src/i18n/routing.ts` so `next-intl` never emits `Set-Cookie: NEXT_LOCALE` on `/fr` or `/en`.
  - Updated `web/next.config.ts` with `output: "standalone"`, `serverExternalPackages: ["@google-cloud/firestore"]`, strict security/privacy HTTP headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy`), and long-lived public caching for `/portraits/:path*`.
  - Added lightweight zero-cookie `GET /api/health` (`web/src/app/api/health/route.ts`, `Cache-Control: no-store`).
  - Added multi-stage Node 22-alpine `web/Dockerfile` (repo-root build context, non-root `nextjs:nodejs` runtime on port `8080`, `npm ci --legacy-peer-deps` for npm 10/11 lockfile parity, copying `.next/standalone`, `.next/static`, synced `public/`, and `/app/data`) and root `.dockerignore` stripping `data/blind/`, `data/cache/`, `pipeline/`, `mockups/`, `docs/`, `infra/`, and `.env*`.
- **GCP `europe-west9` (Paris) Idempotent IaC & Verification Suite (`infra/`):**
  - Added `infra/config.env.example`, deny-all client `infra/firestore.rules`, `infra/cloudbuild.yaml`, idempotent provisioning/deploy/export scripts (`infra/01-bootstrap-gcp.sh`, `infra/02-deploy-cloud-run.sh`, `infra/03-publish-exports.sh`), automated E2E + CNIL zero-cookie/zero-PII verifier (`infra/04-verify-production.sh`), and comprehensive operator runbook (`infra/README.md`).
  - Live GCP provisioning and Git push remain intentionally deferred until full project completion (local Docker + CNIL verification only for now).
- **Local Phase 3 Verification Summary:**
  - `cd web && npm test && npx tsc --noEmit && npm run lint && npm run build`: **14/14** offline unit & route tests passing, **0** TypeScript errors, **0** ESLint errors/warnings, and **91/91** static/SSG pages + Next.js standalone output compiled cleanly.
  - Production Docker container (`web/Dockerfile`, non-root `nextjs` `uid=1001`, zero `data/blind`/`data/cache`/`infra` inside image): **43/43** `infra/04-verify-production.sh --smoke-write` checks passed, plus fresh-container `N=25` anonymity threshold & `deepen_delta` zero-double-count verification (`N=1` & `N=24` redacted, `N=25` unlocked with exact 20×20 grid shift and `"-0.5"`/`"0.5"` histograms) with **0** `Set-Cookie` headers across every request.

---

## [0.6.0] — 2026-12-15

### Delivered — Phase 2 Bilingual Next.js *L’Enquête* Web Application (`web/`)
Built and verified the complete bilingual (`fr` / `en`) **Next.js `15.5` App Router** production web application in `web/`, faithful to the locked **Edition I — *L’Enquête*** visual identity (`mockups/v2/01-le-monde-enquete.html`) and the **12 Anti-Slop Design Laws** (`docs/design-taste-research.md`), hydrated directly from the validated Phase-1 `data/` corpus and `data/portraits/`:

- **Shared Architecture, Parity & Build-Time Asset Sync (`web/src/lib/`, `web/src/components/layout/`, `web/scripts/`):**
  - **Next.js `15.5` + React `19` + Tailwind CSS v4 + `next-intl` v4 + `d3` v7 + Zod**: Strict TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`), locked *L’Enquête* broadsheet tokens (`#FBF9F5` paper, `#161D24` charcoal-slate ink, `#025E8A` institutional blue, `#C69214` ochre hairline, *Spectral* + *Libre Franklin* + *Barlow Condensed*), and `messages/{fr,en}.json` with strict *Imprimerie nationale* French micro-typography.
  - **Python↔TypeScript Contract Parity (`schemas.ts`, `math.ts`, `typography.ts`, `data.ts`):** Strict Zod mirror of `pipeline/src/french_elections/schemas.py`, exact TypeScript ports of `compass_math.py`, `veracity.py`, `resolveCollisions`, `computePollingRadius`, and `mineralSpectrum`, plus build-time `React.cache` hydration from `../data/` that surfaces honest pending-audit status until `processed/claims.json` is relinked.
  - **Zero-Duplication Portrait Sync (`scripts/sync-portraits.mjs`) & Ephemeral *Mode Masqué* (`ModeMasqueContext.tsx`):** `predev`/`prebuild` hook syncs `54` baked copperplate-lithograph plates, Engraved Archival Guilloché blind seals, and `manifest.json` from `data/portraits/` into gitignored `web/public/portraits/`; *Mode Masqué* persists strictly in zero-cookie ephemeral React state across client navigation.
- **All 5 Upgraded *L’Enquête* Views (`91/91` SSG Pages across `/fr` & `/en`):**
  1. **Home 2D Political Compass (`/[locale]`, `src/components/compass/`):** All 5 Bret Victor inline lenses in a single `36px` hairline bar (Policy Domain with orthogonal-axis preservation, Claim Source, Claim Type, Campaign Wave, and Withdrawn/`<2%` toggle expanding `12 → 17` nodes + Reset), gold-ochre 22-wave Campaign Timeline Scrubber (`21`-day exponential decay / `90`-day rolling window, verified `0.0000` max diff vs. `candidates_polling.json`), D3/SVG canvas with 3 NYT direct callouts and Axis Marginalia popovers, `0ms`-glide viewport-clamped `CompassTooltip`, Apple-curve Mediapart `ClaimSheet` drawer with D37 zero-cookie `youtube-nocookie.com` `YouTubeFacade`, and leak-free *Mode Masqué* veiling.
  2. **Scientific Evidence Briefs (`/[locale]/themes` & `/[locale]/themes/[slug]`, `src/components/themes/`):** Index and 12 SSG brief pages (`80` verified Tier 1–3 citations) featuring inline domain/consensus filters, D3/SVG `EmpiricalRangeMicroBar` & dual-register `EmpiricalConsensusPlot` (plausibility band + aligned candidate stance honeycomb markers), Schools-of-Thought clickable citation jump links into a filterable primary bibliography, and leak-free *Mode Masqué* veiling.
  3. **Candidate Dossiers & Side-by-Side Comparator (`/[locale]/candidats/[slug]` & `/[locale]/comparer`, `src/components/candidates/`):** 26 SSG candidate dossiers with a 5-module layout (Header & CHES 2024 coordinate audit, D3/SVG Loi 1977 `PollingTrendChart`, 2-layer `ClaimExplorer` with `YouTubeNoCookieFacade`, `ParliamentaryRecordPanel` linking verified Assemblée nationale/Sénat/EP/Wikidata profiles, and `MacroFiscalRealityCheck` linked to flagship fiscal `TopicBrief`s) plus a 2–3 candidate comparator with URL query sync (`?c=...`), live pairwise Weighted Multi-Dimensional L1 Agreement %, `MiniCompassPlot`, and domain-filterable Core-15 stance matrix with *« Voir uniquement les divergences »* toggle.
  4. **Adaptive Blind Quiz, 5-Widget Results, Share Card & CNIL Stats API (`/[locale]/quiz` & `/api/quiz/stats`, `src/components/quiz/`):** Strictly candidate-blind Core-15 (`1–5`, `S`, `P`, `←/→` keyboard shortcuts, `2×` priority) + anytime-stoppable `+1..25` Deepen Precision stream (`selectNextDeepenItem`) with live `(X, Y)` drift trail; 5-widget results view (`QuizResultsCompass` with 4-slot collision-free `"Vous"`/`"You"` label halo & toggleable `20×20` `d3.contours` respondent density overlay gated on CNIL `N >= 25`, ranked L1 `CandidateMatchList` with convergence/divergence drawer, `RespondentDistributions` per-question & top-match histograms gated on `N >= 25`, client-side HTML5 `<canvas>` `1200×630` PNG Share Card + stateless quantized share URL, and opt-in scientific context accordion); zero-cookie `/api/quiz/stats` (`GET`/`POST`, `.strict()` Zod rejecting extra fields/PII, atomic `deepen_delta` preventing double-counting, 10-shard in-memory aggregate adapter with documented Phase 3 Firestore Native hook).
  5. **Methodology, Self-Audit Suite & Open-Data Exports Hub (`/[locale]/methode`, `src/components/methode/`):** Editorial methodology sections, D3/SVG `CoverageSymmetryVisualizer` (`1 − Gini` across active contenders × 8 domains), `CrossModelReliabilityPanel` (Krippendorff’s $\alpha \ge 0.80$ scale + Batch 001 metadata), interactive 28-fact `CalibrationExplorer` with side-by-side Left vs. Right Counterfactual Framing viewer, centralized filtered 6-dataset exporter (**JSON**, RFC-4180 **CSV** with UTF-8 BOM, pure-ASCII **BibTeX** with Tier 4 disclosures, bilingual **APA 7th**), and full 8-institute Loi 1977 & 27-portrait Wikimedia Commons attribution registries.
- **Zero-Defect Verification & Hygiene:**
  - `cd web && npx tsc --noEmit && npm run lint && npm run build`: **0** TypeScript errors, **0** ESLint errors/warnings, **91 / 91** static SSG pages + `/api/quiz/stats` compiled cleanly.
  - **Headless Chrome / Playwright E2E Audit (`1440×900` & `390×844` across `/fr` & `/en`):** `24 / 24 PASS` (`0` console/page/HTTP errors, `0` horizontal overflow, *Spectral* + *Libre Franklin* + *Barlow Condensed* loaded, `0` *Imprimerie nationale* FR micro-typography issues, `0` *Mode Masqué* DOM/ARIA leaks, `1200×630` PNG Share Card & all 4 open-data export formats verified, 12 Anti-Slop Design Laws passed).
  - Updated root `.gitignore`, `README.md`, `web/README.md`, `docs/architecture.md`, and `docs/changelog.md`.

### Next Up (Phase 1 Blind Reconciliation & Phase 3 GCP Deployment)
- Complete local Gemini × Claude blinded scoring & reconciliation on `batch-2026-12-15-001` (`data/blind/`), relink verified verdicts into `data/processed/claims.json` (which auto-hydrate live veracity scores across the Phase 2 web app), and publish `data/exports/v0.1.0`.
- Build Phase 3 GCP `europe-west9` (Paris) Cloud Run + Firestore Native (plugging into `/api/quiz/stats`) + Cloud Storage IaC and run production security/CNIL verification.

---

## [0.5.0] — 2026-12-15

### Consolidated — Phase 1 Pipeline, Live-Verified 2027 Seed Corpus & Baked *L’Enquête* Portraits
Merged the completed parallel Phase 1 engineering track (full module and commit breakdown preserved in [`docs/phase1-changelog.md`](./phase1-changelog.md)) with the locked Phase 0 *L’Enquête* visual system and prepared the Phase 1 → Phase 2 bridge:

- **Python Data-Engineering & Blinded Verification Pipeline (`pipeline/`):**
  - Implemented the complete local `uv` / Python `>= 3.12` package (`french_elections`) across 9 domain areas: strict Pydantic v2 contracts & *Imprimerie nationale* French micro-typography linter (`config.py`, `schemas.py`, `typography.py`), parameterized monochrome printmaking & Guilloché seal engine (`portraits.py`), Loi du 19 juillet 1977 poll validator & recency-weighted aggregator (`polls.py`), 4-tier programmatic Citation Gate with Crossref/OpenAlex/HAL/Wayback support (`citations.py`), candidate-masked Gemini × Claude stage-handoff & veracity engine (`blinding.py`, `veracity.py`), 2D compass/quiz math & epistemic self-audit suite including Krippendorff's $\alpha$ (`compass_math.py`, `audits.py`), deterministic JSON/CSV/Snappy Parquet/BibTeX/APA 7th open-data exporters (`exports.py`), parliamentary/YouTube `yt-dlp`/manifesto ingestion connectors (`ingestion/`), and unified Typer + Rich `fe-pipeline` CLI (`cli.py`).
  - **Verification:** `414 / 414` deterministic offline unit & CLI tests passing (`0` warnings), `ruff check src tests` clean, and `fe-pipeline validate-all` passing `9 / 9` integrity gates (`0` warnings, `0` FR micro-typography issues across all `11` seed/raw/calibration JSON files).
- **Live-Verified 2027 Seed Corpus (`data/`):**
  - **Polls & Candidate Roster:** `74` Loi 1977 first-round hypotheses (`22` waves, `8` certified institutes, `28/28` primary URLs HTTP 200) and `26` polled contenders (`data/raw/polls_2027_seed.json`, `data/raw/candidates_2027_seed.json`), materialized as of `2026-12-15` in `data/processed/polls.json` and `data/processed/candidates_polling.json` (`12` active declared D05 qualifiers; `tondelier`, `ruffin`, `bouamrane` marked `withdrawn`).
  - **Source Registry, Parliamentary IDs & YouTube Roster:** `21` live-probed open-data/parliamentary APIs (`data/raw/source_registry.json`), `16` balanced French YouTube channels + `5` `yt-dlp`-verified smoke-test videos (`data/raw/youtube_channel_roster.json`), and `27/27` contenders mapped across Wikidata, Assemblée nationale, Sénat, European Parliament, and Wikimedia Commons (`data/raw/parliamentary_ids.json`, `data/raw/portrait_sources.json`).
  - **Epistemology, Psychometrics & CHES-Calibrated Stances:** `28` calibration benchmark claims (`84` live-verified citations), `12` flagship Tier 1–3 topic briefs (`80` citations), `40` zero-sum candidate-blind quiz items (`15` Core-15 + `25` Deepen Precision, exact `sum(x)=0.0`, `sum(y)=0.0`, `0` identity leaks), and `180` Core-15 stance slots across `12` active contenders (`162` cited across `145` live HTTP 200 URLs; CHES cross-validation Pearson $r = 0.9592$ on Economic $X$ and $r = 0.9582$ on GAL–TAN $Y$).
  - **Symmetric 8×4 Initial Campaign Claims & Blinded Batch 001:** `32` real verbatim 2025–2026 claims (`8` contenders × `4`, `4` × `8` core domains; `30/30` live HTTP 200 URLs) in `data/raw/initial_claims_seed.json`, primed into candidate-masked `batch-2026-12-15-001` (`data/blind/batch_001_envelope.json`, `0` identity leaks, private `0600` `relink_vault.json` gitignored).
- **Baked Production *L’Enquête* Portraits & Engraved Guilloché Blind Seals (`data/portraits/`):**
  - Rendered all **27** production `220×220` monochrome copperplate-lithograph WebP plates (`--preset enquete`: `#161D24` charcoal-slate ink on `#FBF9F5` archival paper, circular headroom visually QA'd across all 27 contenders) into [`data/portraits/plates/`](../data/portraits/plates/) via local gitignored cache (`data/cache/portraits/`).
  - Generated **26** Engraved Archival Guilloché Blind Seals (`A`–`Z`, `#F2EEE6` vellum ground + `#025E8A` institutional blue cardinal ticks) in [`data/portraits/seals/`](../data/portraits/seals/) for *Mode Masqué* (`D39`).
  - Wrote deterministic attribution & SHA-256 registry in [`data/portraits/manifest.json`](../data/portraits/manifest.json) covering all 27 Wikimedia Commons credits (`3` CC0, `7` CC BY, `15` CC BY-SA, `2` EP editorial reuse).
- **Zero-Leak Claude Max Master Prompt (Local Handoff):**
  - Prepared local unstaged handoff prompt `data/blind/prompts/claude_max_batch_001_master_prompt.md` embedding all 32 candidate-masked propositions from `batch_001_envelope.json`, strict Pydantic v2 output contract for `data/blind/claude_batch_001_scores.json`, and a Stage 0–4 maximum-parallel subagent orchestration plan (`0` identity leaks verified via `find_identity_leaks`).
- **Documentation Sync:** Updated [`README.md`](../README.md), [`docs/architecture.md`](./architecture.md), [`data/README.md`](../data/README.md), and `docs/changelog.md` to reflect Phase 0 Completed, Phase 1 Built & Verified (awaiting final Gemini × Claude blind batch reconciliation), and Phase 2 (`web/`) Active in the locked *L’Enquête* visual system.

### Active Next Steps (Phase 1 Finalization & Phase 2 `web/`)
- Complete local Gemini × Claude blinded scoring on `batch-2026-12-15-001`, run live `CitationGate` verification & Stage 4 cross-model reconciliation, execute Stage 5 `fe-pipeline blind relink`, and publish the first open-data export bundle (`data/exports/v0.1.0`).
- Build the bilingual FR/EN Next.js App Router web application (`web/`) implementing the locked *L’Enquête* design system (`mockups/v2/01-le-monde-enquete.html`) and 12 Anti-Slop Design Laws hydrated directly from the validated `data/` corpus and `data/portraits/`.

---

## [0.4.0] — 2026-12-15

### Locked — Phase 0 Completed & Visual Identity Finalized (`D19`, `D35`)
- **Selected Flagship Design System:** Locked **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html` — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times*) as the production visual design system for Phase 2: warm broadsheet paper (`#FBF9F5` / `#F2EEE6`), charcoal-slate ink (`#161D24`), institutional blue (`#025E8A`) + razor-thin ochre-gold hairline (`#C69214`), *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* French micro-typography, front-page *Titraille*, Bret Victor inline editorial lens prose, NYT direct canvas annotations, uniform monochrome copperplate-lithograph press portraits (`#181D23` on `#F7F4EC`) + Engraved Archival Guilloché Blind Seals, quiet gold-ochre timeline rail, and Mediapart-style documentary claim sheets, governed by the 12 Anti-Slop Design Laws in [`docs/design-taste-research.md`](./design-taste-research.md).
- **Retained Reserve Reference:** Preserved **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html` — *Apple Deference × Dieter Rams × Bret Victor Magic Ink*) in `mockups/v2/` as a secondary architectural reserve reference (all v2 editions and v1 archive files preserved intact).
- **Documentation Sync:** Updated [`docs/decisions.md`](./decisions.md) (`D19`, `D35`), [`docs/architecture.md`](./architecture.md) (Phase 0 completed, Phase 1 active/next up, Phase 2 locked to *L’Enquête* + 12 Anti-Slop Laws), [`docs/design-taste-research.md`](./design-taste-research.md), [`README.md`](../README.md), [`mockups/README.md`](../mockups/README.md), and `docs/changelog.md`.

### Next Up (Phase 1)
- Build the Python data-engineering & blinded verification pipeline (`pipeline/`), real 2027 poll ingestion, automated monochrome copperplate-lithograph portrait engraving pipeline, and initial symmetric verified claim corpus.

## [0.3.0-phase0-v2] — 2026-12-15

### Added — Anti-Slop Design Research, Press Portraiture & Phase-0 v2 Flagship Editions
- Authored permanent design reference [`docs/design-taste-research.md`](./design-taste-research.md):
  - Forensic post-mortem of Phase 0 v1 (`01`–`05` + `portraits.js`) diagnosing SaaS dashboard chrome bloat, meta-system/pill-badge leakage, flat clip-art avatars, and why v1 #3's restraint succeeded structurally while remaining too clinical.
  - Primary-source synthesis covering distributional convergence & AI-slop tells (Anthropic, `Impeccable`), the 50ms visual-credibility link (Lindgaard 2006; Fogg/Stanford), discernment & interaction craft (Paul Graham, Frank Chimero, Craig Mod, Karri Saarinen, Jony Ive, Rauno Freiberg, Emil Kowalski, Paco Coursey, Stripe Press / *Works in Progress* / *Le Grand Continent*), French visual journalism (*Le Monde / Les Décodeurs*, *Imprimerie nationale* micro-typography, NYT Graphics, FT Visual Vocabulary, *The Economist*, *The Pudding*, Mediapart, Sciences Po Atelier de cartographie), and design masters (Apple HIG / *Fluid Interfaces*, Dieter Rams, Kenya Hara *Ma*, Massimo Vignelli, Edward Tufte, Bret Victor) paired with 20+ verified GitHub repositories and distilled CSS/motion tokens.
  - Established the **12 Testable Anti-Slop Design Laws** as the hard binary evaluation gate for Phase 0 v2 and future Phase 2 production views.
- Built the Phase-0 v2 shared editorial layer in `mockups/v2/shared/` layered cleanly over `mockups/shared/{data,engine}.js`:
  - `mockups/v2/shared/portraits-v2.js` (`window.FE_V2_PORTRAITS`, `mode: "engraved-photo"`, 176 KB self-contained): replaced v1's flat clip-art busts with **12 uniform `220×220` monochrome charcoal-ink (`#181D23`) on warm paper (`#F7F4EC`) copperplate-lithograph WebP data URIs** processed offline from verified Wikimedia Commons portraits (`CC BY 4.0`, `CC BY-SA 4.0/3.0`, `CC0`, European Parliament editorial reuse — full author/license/URL registry in `FE_V2_PORTRAITS.credits`), plus **3-style Engraved Archival Guilloché Blind Seals** (`paper`, `vellum`, `alabaster`) for *Mode Masqué* (`D39`).
  - `mockups/v2/shared/data-v2.js` (`window.FE_V2_DATA`): calibrated mineral-pigment X-axis spectrum (`#9A3434` → `#1E4B7A`), 3 candidate-name-free NYT-style on-canvas annotations, authentic French *Imprimerie nationale* journalistic copy (`\u202F`, `« ... »`, accented capitals, zero meta-leakage above the fold), and `computeV2Candidates(state)`.
  - `mockups/v2/shared/switcher-v2.js` (`window.FE_V2_SWITCHER`): whisper-quiet `34px` editorial folio navigation bar (`#fe-v2-switcher`) adapting to each page's paper ground, linking all v2 editions + `Archive v1`, and syncing `FR / EN` (`?lang=`, `sessionStorage.fe_lang`, `fe:langchange`).
- Built the open-paper v2 Sommaire & live copperplate / *Mode Masqué* portrait gallery (`mockups/v2/index.html`) and **3 deeply contrasting flagship editorial prototypes**:
  - `mockups/v2/01-le-monde-enquete.html` (**Edition I: *L’Enquête*** — *Le Monde / Les Décodeurs × NYT Graphics × FT* broadsheet, *Spectral* + *Libre Franklin* + *Barlow Condensed*, Bret Victor inline editorial lens prose, direct NYT canvas annotations, Mediapart documentary sheet).
  - `mockups/v2/02-la-revue-monographe.html` (**Edition II: *La Revue*** — *Le Grand Continent × Stripe Press × Kenya Hara × Tufte* cotton/vellum open book spread, *Cormorant Garamond* + *Newsreader* + *Source Sans 3*, carmine lacquer accent, Living Tufte Sidenote Margin).
  - `mockups/v2/03-l-instrument-clarte.html` (**Edition III: *L’Instrument*** — *Apple Deference × Dieter Rams × Bret Victor × Linear* gallery alabaster instrument, *Newsreader* + *Source Sans 3*, ≥65% full-canvas dominance, hover crosshairs + node dimming, frosted Apple floating bottom dock).
- Updated `README.md`, `mockups/README.md` (with full Wikimedia Commons portrait provenance table & v2/v1 architecture guide), and `docs/changelog.md`.

## [0.2.0-phase0] — 2026-12-15

### Added — Phase-0 Shared Foundation & Interactive Visual Prototypes
- Built the zero-dependency, browser-global Phase-0 shared foundation in `mockups/shared/` (works over both `http://` and `file://`):
  - `mockups/shared/data.js` (`window.FE_DATA`): Bilingual FR/EN UI dictionary, neutral political-science axis definitions (`D21`), 9 policy domains, 3 claim sources, 4 claim types, 5 campaign timeline waves (`2026-Q1` → `2027-Q1`), and 12 illustrative 2027 French political figures (10 active across all quadrants with close clusters + 2 archived: `ruffin` below threshold, `villepin` withdrawn), each with realistic bilingual `sampleClaim` dossiers and 1977 polling-law notices.
  - `mockups/shared/portraits.js` (`window.FE_PORTRAITS`): 12 uniform mid-century stylized editorial SVG bust portraits (`D19`) and 3 neutral Mode Masqué medallion variants (`light`, `dark`, `theatrical`) displaying `Candidat A–L` (`D39`).
  - `mockups/shared/engine.js` (`window.FE_ENGINE`): Exact consensus-weighted veracity engine (`high: 1.0`, `moderate: 0.6`, `contested: 0.25`, `insufficient` excluded per `docs/methodology.md` §2.3), 5-tier support mapping (§2.2), gentle square-root polling radius scaling (`D22`), continuous algorithmic X-axis spectrum gradient (`light` & `dark`), and deterministic iterative circle collision solver with exact-coordinate anchor tethers.
  - `mockups/shared/switcher.js` (`window.FE_SWITCHER`): Auto-mounted `42px` fixed top switcher bar (`#fe-mockup-switcher`, `--fe-switcher-height: 42px`, light/dark theme support) linking the gallery and all 5 prototypes with cross-page `FR | EN` persistence (`sessionStorage`, URL `?lang=`, and `fe:langchange` custom event).
- Built the bilingual Phase-0 Gallery Launcher (`mockups/index.html`) comparing all 5 visual directions with live miniature compass previews and an interactive portrait / Mode Masqué strip.
- Built 5 live interactive Home-Page Political Compass & Tooltip prototypes (`mockups/01-scientific-editorial.html` through `mockups/05-modern-informative.html`) covering all 5 analytical lenses (`D23`), Mode Masqué / Bas les masques (`D39`), neutral axis definitions (`D21`), smart hover/tap tooltips, and sample verified-claim drawers.
- Added `mockups/README.md` documenting the visual directions, local preview options, frozen shared JS contract, and illustrative data scope; updated `README.md` with Phase-0 structure and quickstart instructions.

## [0.1.1] — 2026-12-15

### Added / Updated
- Completed 3 bonus questions (`D37–D39`, bringing total specification to 39 decisions):
  - Adopted `french-elections` as the internal repository/package/GCP slug (retaining **France 2027 — Bas les masques** as the public display brand).
  - Added **YouTube TV appearances, debates, and interviews** as a first-class ingestion stream using **Gemini native multimodal URL analysis** + deterministic **`yt-dlp` timestamp/quote verification** and zero-cookie click-to-load `youtube-nocookie.com` facades on the web frontend.
  - Scoped Phase-0 mockups to **5 live interactive HTML/CSS/JS Home-Page Compass & Tooltip prototypes**.
  - Added the signature interactive **"Mode Masqué / Bas les masques"** blind-reveal toggle across the Compass, Topics Briefs, and Claim Explorer.
- Synchronized `README.md`, `docs/decisions.md`, `docs/methodology.md`, and `docs/architecture.md`.

## [0.1.0] — 2026-12-15

### Added
- Completed 36-question architecture, epistemology, UX, and GCP infrastructure specification (`/grill-me`).
- Established project name: **France 2027 — Bas les masques**.
- Created foundational project documentation:
  - `README.md` (project overview, pillars, planned repo layout, phased roadmap)
  - `docs/decisions.md` (full 36-decision ADR table across all 6 areas)
  - `docs/methodology.md` (polling rules, 4-type claim taxonomy, 2D rubric, 4-tier evidence pyramid, Gemini × Claude blinded protocol, self-audit suite, shared compass/quiz math)
  - `docs/architecture.md` (Python pipeline + Next.js App Router + GCP `europe-west9` Cloud Run/Firestore architecture, CNIL/GDPR privacy model, core logical schemas, 4-phase delivery plan)
  - `docs/changelog.md` (this file)

### Next Up (Phase 0)
- Build and present **5 distinct visual design mockups** (Scientific Editorial, Modern Interactive Data-Lab, Academic Swiss Monograph, Wildly Creative, and Modern Informative) for user selection before finalizing the design system.
