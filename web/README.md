# France 2027 — Bas les masques (`web/`)

Bilingual French/English (`fr` default, `en`) Next.js App Router web application implementing the locked **Edition I — *L’Enquête*** visual design system (`mockups/v2/01-le-monde-enquete.html`) and the **12 Anti-Slop Design Laws** (`../docs/design-taste-research.md`).

---

## 1. Tech Stack & Editorial Architecture

- **Framework:** Next.js `15.5` (App Router) + React `19` + TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`).
- **Styling:** Tailwind CSS v4 (`@tailwindcss/postcss`) with locked *L’Enquête* tokens in `src/app/globals.css`:
  - Paper & ink: `#FBF9F5` broadsheet paper, `#F2EEE6` recessed paper, `#F5F1E8` masked-mode paper, `#161D24` charcoal-slate ink, `#57544D` muted ink, `rgba(22, 29, 36, 0.11)` hairlines.
  - Accent & mineral scales: `#025E8A` institutional press blue, `#C69214` ochre hairline highlight, desaturated left-to-right mineral spectrum (`#9A3434` → `#B5674A` → `#7B7263` → `#3D6A73` → `#1E4B7A`).
  - Typography via `next/font/google`: **Spectral** (display & editorial prose), **Libre Franklin** (utility/tabular data), **Barlow Condensed** (tracked uppercase rubriques) — zero banned default sans stacks (`Inter`, `Space Grotesk`, `Plus Jakarta Sans`, `Roboto`).
  - Motion curves: `--ease-ui`, `--ease-glide`, `--ease-sheet` (zero `transition: all`, zero `scale(0)`, full `prefers-reduced-motion` compliance).
- **Internationalization (`next-intl`):** Locale-prefixed routing (`/fr/...`, `/en/...`) with `localeCookie: false` (`src/i18n/routing.ts`, enforcing zero `NEXT_LOCALE` cookies) backed by `messages/fr.json` (strict *Imprimerie nationale* micro-typography: `\u202F` before `: ; ! ? %`, `«\u202F…\u202F»`, accented capitals `É È À Ç Œ`) and `messages/en.json`.
- **Production Runtime & Security Headers (`next.config.ts`):** Configured with `output: "standalone"` and `serverExternalPackages: ["@google-cloud/firestore"]`, enforcing `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, and `Permissions-Policy` across all routes plus long-lived public caching on `/portraits/:path*`.
- **Visualization:** `d3` v7 + React SVG with deterministic tethered collision resolution (`resolveCollisions`) and `√poll%` area scaling.
- **Validation & Parity:** Strict Zod schemas (`src/lib/schemas.ts`) mirroring `../pipeline/src/french_elections/schemas.py`, paired with exact TypeScript ports of `compass_math.py` and `veracity.py` (`src/lib/math.ts`).
- **Privacy (CNIL / GDPR Art. 9):** Zero cookies, zero tracking scripts, zero accounts, zero IP logging, zero persistent `localStorage` identifiers. `ModeMasqueContext` keeps blind-audit state strictly in ephemeral React state across client navigation.

---

## 2. Commands

Run from `web/`:

```bash
# Sync baked monochrome portraits & Guilloché seals from ../data/portraits -> public/portraits
npm run sync-portraits

# Local development server (runs predev portrait sync automatically)
npm run dev

# Offline unit, contract & integration tests (51 tests covering 10-shard Firestore mocks, CNIL gates, 40/40 stances, Contract A/B/D & S4 parliamentary hydration)
npm test

# Strict TypeScript verification
npx tsc --noEmit

# ESLint check
npm run lint

# Production standalone build (runs prebuild portrait sync + 95 SSG pages + API routes)
npm run build

# Serve production build locally
npm run start -- -p 3101
```

### Production Standalone Docker Build (from Repository Root)

Build from the repository root so `web/scripts/sync-portraits.mjs` and `web/src/lib/data.ts` resolve `../data/` deterministically while `.dockerignore` strips `data/blind/`, `data/cache/`, `infra/`, and `prompts/`. Stage 2 (`builder`) accepts Contract D `ARG`/`ENV` build-time variables (`NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_RECAPTCHA_SITE_KEY`, defaulting cleanly to `""`) for Next.js static inlining of canonical SEO origins, GCS open-data archive links, and optional reCAPTCHA Enterprise client loading:

```bash
docker build -f web/Dockerfile -t french-elections-web:local .
docker run --rm -d --name fe-local -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:local
infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
docker stop fe-local
```

### Runtime Environment Variables (Firestore Adapter & Protection)

Zero GCP credentials are needed during `npm run dev`, `npm test`, or `npm run build`. In production on Cloud Run (`europe-west9`), the following optional environment variables configure `/api/quiz/stats` and `/api/health`:

| Variable | Default | Purpose |
|---|---|---|
| `QUIZ_STATS_BACKEND` | auto (`firestore` if `FIRESTORE_PROJECT_ID` or `K_SERVICE` is set, else `memory`) | Explicitly force `memory` or `firestore` 10-shard store |
| `FIRESTORE_PROJECT_ID` / `GOOGLE_CLOUD_PROJECT` | ADC project | Target GCP project ID for Firestore Native |
| `FIRESTORE_DATABASE_ID` | `(default)` | Firestore Native database ID |
| `FIRESTORE_EMULATOR_HOST` | unset | Point Firestore client at a local emulator for integration testing |
| `QUIZ_STATS_CACHE_TTL_MS` | `45000` (clamped `5000..60000`) | Server-side shard-merge read cache TTL (ms) with single-flight dedupe |
| `QUIZ_STATS_BURST_LIMIT_PER_MIN` | `600` | Unkeyed per-instance aggregate POST burst cap (zero IP/cookie keying) |
| `GCP_REGION` / `CLOUD_RUN_REGION` | `local` | Region string reported by `GET /api/health` (`europe-west9` on Cloud Run) |
| `RECAPTCHA_ENTERPRISE_ENABLED` | `false` | Optional opt-in invisible reCAPTCHA Enterprise gate (requires `RECAPTCHA_PROJECT_ID` + `RECAPTCHA_SITE_KEY`; optional `RECAPTCHA_API_KEY`, `RECAPTCHA_MIN_SCORE` default `0.5`, `RECAPTCHA_EXPECTED_ACTION` default `quiz_stats_submit`; disabled by default for zero third-party cookies) |

---

## 3. Routes (`/fr` & `/en` — 95 SSG Pages + 2 API Routes)

| Route | Purpose | Data Hydrated (Validated via Zod) |
|---|---|---|
| `/[locale]` | Home 2D Political Compass (12 active declared contenders, 5 Bret Victor inline lenses, 22-wave timeline scrubber, NYT callouts, *Mode Masqué*, Mediapart `ClaimSheet` + Wayback archive links + `youtube-nocookie.com` facade) | `candidates_polling.json`, `candidates_2027_seed.json`, `candidate_stances_seed.json` (`40/40`), `claims.json`, `polls.json`, `portraits/manifest.json` |
| `/[locale]/themes` | Index of the 12 Flagship 2027 Scientific Evidence Briefs with inline filters & D3 range micro-bars | `topic_briefs_seed.json` (12 briefs, 80 verified Tier 1–3 citations) |
| `/[locale]/themes/[slug]` | Evidence Brief Detail (D3 Empirical Consensus Spectrum Plot hydrated across linked Core-15 & Deepen-25 stances, Schools of Thought, primary bibliography) | SSG across all 12 slugs × 2 locales |
| `/[locale]/candidats/[slug]` | 5-Module Candidate Dossier (40-item CHES 2024 audit + dynamic partial-coverage caveat e.g. `7/40`, D3 Loi 1977 Polling Trend Chart, 2-layer Claim Explorer with Wayback archive links & `revisions[]`, live `ParliamentaryRecordPanel` roll-call matrices, Macro/Fiscal Reality Check) | SSG across all 26 polled candidates × 2 locales + `parliamentary_consistency.json` (8 audited contenders) |
| `/[locale]/comparer` | 2–3 Candidate Side-by-Side Comparator with URL sync (`?c=...`), live Weighted L1 Agreement, `MiniCompassPlot` & divergences-only Core-15 matrix | `compassCandidates` (12 active) + Core-15 propositions |
| `/[locale]/quiz` | Candidate-Blind Adaptive `15 + 25` Quiz (all `40/40` items hydrated with verified candidate stances, live variance-ordered Deepen Precision updating both `(X, Y)` and L1 rankings), 5-widget Results Dashboard (D3 compass + CNIL `N >= 25` density overlay, ranked matches, histograms, `1200×630` Canvas PNG Share Card, opt-in scientific accordion) | `quiz_items_seed.json` (40 items) + `candidate_stances_seed.json` (`40/40`, `quiz_tier: "all_40"`) + `topic_briefs_seed.json` |
| `/[locale]/methode` | Editorial Methodology, Self-Audit Suite (Coverage Symmetry heatmap across 12 active × 8 domains & 40-item stances, Krippendorff’s $\alpha$ panel, 28-Fact Calibration Explorer supporting Contract A nullable `insufficient_data` bands), Centralized 6-Dataset JSON/CSV/BibTeX/APA Exporter & Registries | `benchmark_claims.json` (Contract A), `polls.json`, `claims.json`, `portraits/manifest.json` |
| `/[locale]/mentions-legales` | LCEN legal notice, CNIL / GDPR Art. 9 zero-cookie privacy policy, 1881 Press Law right of reply & immutable revision log disclosure | `polls.json`, `portraits/manifest.json` |
| `/api/quiz/stats` | Zero-cookie CNIL-compliant `GET`/`POST` anonymous quiz aggregate endpoint (`runtime = "nodejs"`, `.strict()` Zod, `N >= 25` redaction, atomic `deepen_delta`, 10-shard `memory` / `firestore` adapter, 16 KiB + aggregate burst protection) | Sharded counters (`stats/global_summary/shards/{0..9}`, `stats/question_histograms/shards/{0..9}`; zero cookies, IPs, or PII) |
| `/api/health` | Lightweight zero-cookie `GET` liveness/readiness probe (`dynamic = "force-dynamic"`, `Cache-Control: no-store`) returning `{ status, service, region, quizStatsBackend, timestamp }` | Zero upstream I/O; safe for scale-to-zero Cloud Run probes |

---

## 4. Shared Core Modules (`src/lib/`)

| Module | Scope | Responsibilities |
|---|---|---|
| `src/lib/schemas.ts` | Client & Server | Zod contracts mirroring `pipeline/src/french_elections/schemas.py` (`Candidate`, `Poll`, `Claim`, `TopicBrief`, `QuizItem`, `CandidateStance`, `CalibrationClaim` with Contract A nullable bands, `ParliamentaryConsistencyFile` Contract B, `PortraitCredit`, `AuditReport`) plus seed/processed envelopes (`CandidateStancesSeedFileSchema` supporting `all_40` / `core_15` / `deepen_pool`). |
| `src/lib/math.ts` | Client & Server | Exact TypeScript port of `compass_math.py`, `veracity.py`, `resolveCollisions`, `computePollingRadius`, and `mineralSpectrum`. |
| `src/lib/coverage.ts` | Client & Server | Partial-coverage (`< 50%` of stance-hydrated benchmark items, e.g. `7/40`) and pilot-veracity (`1 <= N < 8`) threshold helpers & Mode Masqué–safe bilingual labels. |
| `src/lib/typography.ts` | Client & Server | *Imprimerie nationale* formatting (`formatNumber`, `formatPercent`, `formatCoord`, `formatQuote`, `formatEditorialDate`, `pickLocaleText`). |
| `src/lib/data.ts` | Server only | Memoized (`React.cache`) build-time loader reading real validated JSON directly from `../data/`, hydrating all `40/40` quiz stances, `parliamentary_consistency.json` (8 audited contenders), Contract A calibration benchmarks, and `claims.json` (`archive_url`, D15 `source_type`, `revisions[]`). |
| `src/lib/quiz-stats-store.ts` | Server only | Pluggable 10-shard anonymous quiz stats adapter (`InMemoryShardedQuizStatsStore` & `FirestoreShardedQuizStatsStore`) using atomic `WriteBatch` `FieldValue.increment(±1)`, dot-safe Likert keys (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`), `deepen_delta` non-double-counting, and `45s` single-flight read caching. |
| `src/lib/quiz-protection.ts` | Server only | Zero-PII abuse protection for `/api/quiz/stats`: `16 KiB` payload cap, unkeyed global aggregate burst token bucket (`600/min` default), and opt-in invisible reCAPTCHA Enterprise verifier (`false` by default). |

---

## 5. Implemented Feature Modules (`src/components/`)

Each of the 5 *L’Enquête* views is cleanly isolated under its own component directory on top of the shared core (`src/lib/`, `src/components/layout/`):

1. **Home Compass (`src/components/compass/`)**: `CompassStage`, `CompassTooltip`, `ClaimSheet`, `YouTubeFacade`, `timeline.ts`, `copy.ts` — D3/SVG 2D compass, 5 Bret Victor lenses, 22-wave gold-ochre timeline scrubber, 3 NYT callouts, Mediapart claim sheet, and zero-leak *Mode Masqué*.
2. **Evidence Briefs (`src/components/themes/`)**: `TopicsIndexView`, `TopicBriefDetailView`, `EmpiricalRangeMicroBar`, `EmpiricalConsensusPlot`, `copy.ts` — inline filter ledger and dual-register D3 consensus spectrum with aligned candidate stances and citation jump links.
3. **Dossiers & Comparator (`src/components/candidates/`)**: `CandidateDossierView`, `PollingTrendChart`, `ClaimExplorer`, `YouTubeNoCookieFacade`, `ParliamentaryRecordPanel`, `MacroFiscalRealityCheck`, `ComparatorView`, `MiniCompassPlot`, `copy.ts`.
4. **Adaptive Quiz & Share Card (`src/components/quiz/` + `src/app/api/quiz/stats/route.ts`)**: `QuizWorkspace`, `DeepenPrecisionPanel`, `QuizResultsCompass` (4-slot collision-free `"Vous"`/`"You"` label halo + CNIL `N >= 25` `d3.contours` density overlay), `CandidateMatchList`, `RespondentDistributions`, `ShareAndSciencePanel`, `shareCard.ts`, `copy.ts`.
5. **Methodology, Self-Audit & Exports (`src/components/methode/`)**: `MethodologyView`, `EditorialMethodologySections`, `CoverageSymmetryVisualizer`, `CrossModelReliabilityPanel`, `CalibrationExplorer`, `OpenDataExporterHub`, `RegistriesSection`, `exporters.ts`, `copy.ts`.

> **Verified Invariants:** 12 Anti-Slop Design Laws (`../docs/design-taste-research.md`) audited across desktop (`1440×900`) and mobile (`390×844`), zero `ModeMasqueContext` DOM/ARIA leaks, zero *Imprimerie nationale* French micro-typography errors across `messages/fr.json` and all 5 `copy.ts` modules, `51/51` offline unit/contract/integration tests passing, `0` TypeScript / ESLint / build / console / HTTP defects across all `95` SSG pages + `2` API routes (`/api/quiz/stats` & `/api/health`), Contract D `web/Dockerfile` build-arg propagation (`NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_RECAPTCHA_SITE_KEY`), `40/40` quiz stance hydration (adaptive Deepen Precision live `(X, Y)` + L1 ranking updates & dynamic `7/40` partial-coverage caveat), and live `parliamentary_consistency.json` (8 audited contenders) + `32/32` Wayback `archive_url` hydration.
