# France 2027 — Bas les masques (`web/`)

Bilingual French/English (`fr` default, `en`) Next.js App Router web application implementing the locked **Edition I — *L’Enquête*** visual design system (`mockups/v2/01-le-monde-enquete.html`) and the **12 Anti-Slop Design Laws** (`../docs/design-taste-research.md`).

---

## 1. Tech Stack & Editorial Architecture

- **Framework:** Next.js `15.5` (App Router) + React `19` + TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`).
- **Styling:** Tailwind CSS v4 (`@tailwindcss/postcss`) with locked *L’Enquête* + *Édition Nuit* tokens in `src/app/globals.css`:
  - Unified Light Edition (`:root`): `#F8F9FA` cool archival mist paper (`--paper`), `#F1F3F5` recessed paper (`--paper-recessed`), `#FFFFFF` elevated surfaces (`--paper-elevated`), `#161D24` charcoal-slate ink, `#57544D` muted ink, `rgba(22, 29, 36, 0.11)` hairlines.
  - Editorial Dark Edition (*Édition Nuit* — `@media (prefers-color-scheme: dark)` zero-FOUC CSS + explicit `[data-theme="dark"]` / `[data-theme="light"]`): `#12161B` slate-obsidian ground (`--paper`), `#181D24` recessed bands (`--paper-recessed`), `#1C222B` elevated surfaces (`--paper-elevated`), `#F1F3F5` archival ink, `#B3BBC4` muted ink, `#4DA6D4` luminance-lifted press accent, `#DDA932` ochre hairline.
  - Zero-Tint-Shift *Mode Masqué*: `--paper-masked: var(--paper)`, `--surface-canvas: var(--paper)`, and `--masthead-bg-masked: var(--masthead-bg)` keep identical ground colors in both normal and blind modes (signaling *Mode Masqué* solely via Guilloché seals, ochre masthead hairline, and `.masked-ribbon`). Candidate `.webp` plates are never inverted in Dark Mode (`brightness(0.90) contrast(1.04)`), while Guilloché seals render as silver-on-obsidian (`invert(0.88) hue-rotate(180deg) brightness(0.95)`).
  - Accent & mineral scales: `#025E8A` / `#4DA6D4` institutional press blue, `#C69214` / `#DDA932` ochre hairline highlight, desaturated left-to-right mineral spectrum (`#9A3434` → `#1E4B7A` light; `#D96868` → `#588EC9` dark via `mineralSpectrum()` and `ringColorDark`).
  - Typography via `next/font/google`: **Spectral** (display & editorial prose), **Libre Franklin** (utility/tabular data), **Barlow Condensed** (tracked uppercase rubriques) — zero banned default sans stacks (`Inter`, `Space Grotesk`, `Plus Jakarta Sans`, `Roboto`).
  - Motion curves: `--ease-ui`, `--ease-glide`, `--ease-sheet` (zero `transition: all`, zero `scale(0)`, full `prefers-reduced-motion` compliance).
- **Internationalization (`next-intl`):** Locale-prefixed routing (`/fr/...`, `/en/...`) with `localeCookie: false` (`src/i18n/routing.ts`, enforcing zero `NEXT_LOCALE` cookies) backed by `messages/fr.json` (strict *Imprimerie nationale* micro-typography: `\u202F` before `: ; ! ? %`, `«\u202F…\u202F»`, accented capitals `É È À Ç Œ`) and `messages/en.json`.
- **Production Runtime, SEO & Security Headers (`next.config.ts`, `src/lib/seo.ts`):** Configured with `output: "standalone"` and `serverExternalPackages: ["@google-cloud/firestore"]`, enforcing strict `Content-Security-Policy` (zero third-party Google hosts by default; opt-in `recaptcha.net` only when `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is configured), `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, and `Permissions-Policy` across all routes plus long-lived public caching on `/portraits/:path*`, canonical/`hreflang`/OpenGraph/Twitter SEO metadata, `/robots.txt`, and an 88-URL bilingual `/sitemap.xml`.
- **Visualization:** `d3` v7 + React SVG with deterministic tethered collision resolution (`resolveCollisions`) and `√poll%` area scaling.
- **Validation & Parity:** Strict Zod schemas (`src/lib/schemas.ts`) mirroring `../pipeline/src/french_elections/schemas.py`, paired with exact TypeScript ports of `compass_math.py` and `veracity.py` (`src/lib/math.ts`).
- **Privacy:** Zero cookies, zero tracking scripts, zero accounts, zero `localStorage` / `sessionStorage` writes. The browser sends the quiz answers to `/api/quiz/stats` when the results open. The app stores no IP address. The Cloud Run request log keeps the IP address, `User-Agent`, time and URL of each request for 30 days. `tests/privacy-claims.test.ts` fails if an old privacy promise comes back. Both `ModeMasqueContext` and `ThemeContext` keep user overrides strictly in ephemeral React state across client navigation.

---

## 2. Commands

Run from `web/`:

```bash
# Sync baked monochrome portraits & Guilloché seals from ../data/portraits -> public/portraits
npm run sync-portraits

# Local development server (runs predev portrait sync automatically)
npm run dev

# Offline unit, contract & integration tests (115 tests across 39 suites: 10-shard Firestore mocks, N >= 25 gates, 40/40 stances, 108-claim corpus, audit-v0.2.0, anti-bias quiz flow, kernel-smoothed polling chart, zero-em-dash typography, Dark Mode / #F8F9FA theme & hero CTA tests & Contract A/B/D)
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

Build from the repository root so `web/scripts/sync-portraits.mjs` and `web/src/lib/data.ts` resolve `../data/` deterministically while `.dockerignore` strips `data/blind/`, `data/cache/`, `infra/`, and `prompts/`. Stage 2 (`builder`) accepts Contract D `ARG`/`ENV` build-time variables (`NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_CONTACT_EMAIL`, `NEXT_PUBLIC_RECAPTCHA_SITE_KEY`, defaulting cleanly to `""`) for Next.js static inlining of canonical SEO origins, GCS open-data archive links, LCEN *Mentions légales* contact email, and optional reCAPTCHA Enterprise client loading:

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
| `QUIZ_STATS_BURST_LIMIT_PER_MIN` | `600` | Unkeyed per-instance aggregate POST burst cap (no IP or cookie keys) |
| `QUIZ_STATS_DEEPEN_BURST_LIMIT_PER_MIN` | `120` | Unkeyed per-instance `deepen_delta` POST burst cap (no IP or cookie keys) |
| `GCP_REGION` / `CLOUD_RUN_REGION` | `local` | Region string reported by `GET /api/health` (`europe-west9` on Cloud Run) |
| `RECAPTCHA_ENTERPRISE_ENABLED` | `false` | Optional opt-in invisible reCAPTCHA Enterprise gate (requires `RECAPTCHA_PROJECT_ID` + `RECAPTCHA_SITE_KEY`; optional `RECAPTCHA_API_KEY`, `RECAPTCHA_MIN_SCORE` default `0.5`, `RECAPTCHA_EXPECTED_ACTION` default `quiz_stats_submit`; disabled by default for zero third-party cookies) |
| `NEXT_PUBLIC_SITE_URL` / `NEXT_PUBLIC_EXPORT_BASE_URL` / `NEXT_PUBLIC_CONTACT_EMAIL` / `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` | `""` (build-time Contract D args) | Canonical SEO origin (`/robots.txt`, `/sitemap.xml`, `hreflang`), optional GCS open-data archive strip on `/[locale]/methode`, LCEN *Mentions légales* contact email, and lazy client reCAPTCHA loader (`web/src/lib/recaptcha-client.ts`) |

---

## 3. Routes (`/fr` & `/en` — 95 SSG Pages + 2 API Routes)

| Route | Purpose | Data Hydrated (Validated via Zod) |
|---|---|---|
| `/[locale]` | Home 2D Political Compass (`12` active declared contenders, `108` live verified claims, paired editorial Hero Quiz CTA `Découvrir mon candidat` / `Find my candidate` beside `« Juger à l’aveugle »`, 5 Bret Victor inline lenses, 22-wave timeline scrubber, `< 50%` partial-coverage dashed ring for `riner`, collision-free NYT callouts, *Mode Masqué*, Mediapart `ClaimSheet` + `108/108` Wayback archive links + `16` click-to-load `youtube-nocookie.com` facades) | `candidates_polling.json`, `candidates_2027_seed.json`, `candidate_stances_seed.json` (`40/40`), `claims.json` (`108` claims), `polls.json`, `portraits/manifest.json` |
| `/[locale]/themes` | Index of the 12 Flagship 2027 Scientific Evidence Briefs with inline filters & D3 range micro-bars | `topic_briefs_seed.json` (12 briefs, 80 verified Tier 1–3 citations) |
| `/[locale]/themes/[slug]` | Evidence Brief Detail (D3 Empirical Consensus Spectrum Plot hydrated across linked Core-15 & Deepen-25 stances, Schools of Thought, primary bibliography) | SSG across all 12 slugs × 2 locales |
| `/[locale]/candidats/[slug]` | 5-Module Candidate Dossier (40-item CHES 2024 audit + dynamic partial-coverage caveat e.g. `riner` `7/40` & `N < 8` pilot-veracity note, primary-default Nadaraya–Watson kernel-smoothed D3 Loi 1977 `PollingTrendChart` with `Hypothèses principales / Toutes les hypothèses` lens & *Mode Masqué* label redaction, 2-layer Claim Explorer across all `108` claims with `108/108` Wayback archive links, `16` zero-cookie YouTube timestamped facades & `32` `revisions[]`, live `ParliamentaryRecordPanel` AN/Sénat/EP roll-call matrices, Macro/Fiscal Reality Check) | SSG across all 26 polled candidates × 2 locales + `parliamentary_consistency.json` (`8` parliamentarians, `64` checks, `193` votes) |
| `/[locale]/comparer` | 2–3 Candidate Side-by-Side Comparator with URL sync (`?c=...`, cleared in *Mode Masqué*), live weighted agreement (`D48`), keyboard-accessible `MiniCompassPlot` & divergences-only Core-15 matrix | `compassCandidates` (12 active) + Core-15 propositions |
| `/[locale]/quiz` | Unified Anti-Bias Adaptive `15 + 25` Quiz (client-side domain-interleaved randomized Core-15 → strictly candidate-blind Pre-Results Checkpoint → identical full-focus stop-anytime Deepen Precision stream hydrated across all `40/40` items with domain-aware alternation & single atomic `core_completion` submission), 5-widget Results Dashboard (D3 compass + CNIL `N >= 25` density overlay, ranked matches, histograms, `1200×630` Light `#F8F9FA` & Dark `#12161B` Canvas PNG Share Card, opt-in scientific accordion) | `quiz_items_seed.json` (40 items) + `candidate_stances_seed.json` (`40/40`, `quiz_tier: "all_40"`) + `topic_briefs_seed.json` |
| `/[locale]/methode` | Editorial Methodology, live 4-pillar `audit-v0.2.0` Self-Audit Suite (Coverage Symmetry heatmap across `12` active × `8` domains & `40`-item stances separating `0` blocking gaps from transparent `partial_program:` notes such as `riner` `4/8` domains, Krippendorff’s $\alpha = 0.904$ over `99` pairs, 28-Fact Contract A Calibration & Framing Explorer supporting nullable `insufficient_data` bands), Centralized 6-Dataset JSON/CSV/BibTeX/APA Exporter dynamically reflecting all `108` live claims + optional GCS archive strip & Registries | `audit_report.json` (`audit-v0.2.0`), `benchmark_claims.json` (Contract A), `polls.json`, `claims.json` (`108` claims, `802` attached citations), `portraits/manifest.json` |
| `/[locale]/mentions-legales` | Bilingual LCEN n° 2004-575 legal notice, privacy notice (data sent, data kept, 30-day log), 1881 Press Law right of reply & immutable revision log disclosure | `polls.json`, `portraits/manifest.json` |
| `/robots.txt` & `/sitemap.xml` | Crawl directives and 88-URL bilingual canonical sitemap (`src/app/robots.ts`, `src/app/sitemap.ts`) | `candidates_2027_seed.json`, `topic_briefs_seed.json` |
| `/api/quiz/stats` | Zero-cookie `GET`/`POST` quiz counter endpoint (`runtime = "nodejs"`, `.strict()` Zod, published-corpus allowlists, `N >= 25` redaction, atomic `deepen_delta`, 10-shard `memory` / `firestore` adapter, `16 KiB` + global & `deepen_delta` burst protection) | Sharded counters (`stats/global_summary/shards/{0..9}`, `stats/question_histograms/shards/{0..9}`; no cookies and no IP addresses in the counters) |
| `/api/health` | Lightweight zero-cookie `GET` liveness/readiness probe (`dynamic = "force-dynamic"`, `Cache-Control: no-store`) returning `{ status, service, region, quizStatsBackend, timestamp }` | Zero upstream I/O; safe for scale-to-zero Cloud Run probes |

---

## 4. Shared Core Modules (`src/lib/`)

| Module | Scope | Responsibilities |
|---|---|---|
| `src/lib/schemas.ts` | Client & Server | Zod contracts mirroring `pipeline/src/french_elections/schemas.py` (`Candidate`, `Poll`, `Claim`, `TopicBrief`, `QuizItem`, `CandidateStance`, `CalibrationClaim` with Contract A nullable bands, `ParliamentaryConsistencyFile` Contract B, `PortraitCredit`, `AuditReport`) plus seed/processed envelopes (`CandidateStancesSeedFileSchema` supporting `all_40` / `core_15` / `deepen_pool`). |
| `src/lib/math.ts` | Client & Server | Exact TypeScript port of `compass_math.py`, `veracity.py`, `resolveCollisions`, `computePollingRadius`, and `mineralSpectrum`. |
| `src/lib/coverage.ts` | Client & Server | Partial-coverage (`< 50%` of stance-hydrated benchmark items, e.g. `riner` `7/40`), pilot-veracity (`1 <= N < 8`), `audit-v0.2.0` symmetry gap partitioning (`parsePartialProgramNote`, `partitionSymmetryGaps` separating blocking coverage gaps from non-blocking `partial_program:` transparency caveats), and `veilAuditNoteForMaskedMode()` (redacting candidate slugs in `auditReport.notes` under *Mode Masqué*) with *Mode Masqué*–safe bilingual labels. |
| `src/lib/typography.ts` | Client & Server | *Imprimerie nationale* formatting (`formatNumber`, `formatPercent`, `formatCoord`, `formatQuote`, `formatEditorialDate`, `pickLocaleText`) plus `v0.2.1` zero-em-dash and neutral editorial normalizers (`stripEmDashes`, `stripEmDashesBilingual`, `neutralizeAiModelNames`, `scrubCrossModelBrand`). |
| `src/lib/seo.ts` | Server only | Canonical `metadataBase`, `hreflang` alternates, OpenGraph, and Twitter card helpers backed by Contract D `NEXT_PUBLIC_SITE_URL`. |
| `src/lib/data.ts` | Server only | Memoized (`React.cache`) build-time loader reading real validated JSON directly from `../data/`, hydrating all `108` reconciled claims (resolving exact `source_outlet` names across Batch 001 & Batch 002 seeds, `108/108` Wayback `archive_url`s, `16` YouTube timestamped claims, `32` `revisions[]`), `40/40` quiz stances, `parliamentary_consistency.json` (`8` parliamentarians, `64` checks, `193` votes), Contract A calibration benchmarks, and `data/exports/latest/audit_report.json` (`audit-v0.2.0`). |
| `src/lib/quiz-stats-store.ts` | Server only | Pluggable 10-shard quiz stats adapter (`InMemoryShardedQuizStatsStore` & `FirestoreShardedQuizStatsStore`) using atomic `WriteBatch` `FieldValue.increment(±1)`, dot-safe Likert keys (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`), `deepen_delta` non-double-counting, and `45s` single-flight read caching. |
| `src/lib/quiz-protection.ts` & `src/lib/recaptcha-client.ts` | Server & Client | Abuse protection for `/api/quiz/stats`: `16 KiB` payload cap, published-corpus candidate/quiz-item allowlists (`HTTP 400`), unkeyed global (`600/min`) and `deepen_delta` (`120/min`) aggregate burst token buckets, plus optional lazy invisible reCAPTCHA Enterprise loader/verifier (`false` by default). |

---

## 5. Implemented Feature Modules (`src/components/`)

Each of the 5 *L’Enquête* views is cleanly isolated under its own component directory on top of the shared core (`src/lib/`, `src/components/layout/`):

1. **Shared Layout & Theme (`src/components/layout/`)**: `ThemeContext` (zero-cookie/zero-storage OS-aware *Édition Nuit* provider), `ModeMasqueContext`, `MastheadNav` (with whisper-quiet Sun/Moon theme toggle & single-row `390px` mobile bar), `CandidatePortrait` (non-inverted plates + silver-on-obsidian dark Guilloché seals), `EditorialColophon`.
2. **Home Compass (`src/components/compass/`)**: `CompassStage` (paired `« Juger à l’aveugle »` + `Découvrir mon candidat` / `Find my candidate` hero actions), `CompassTooltip`, `ClaimSheet`, `YouTubeFacade`, `timeline.ts`, `copy.ts` — D3/SVG 2D compass, 5 Bret Victor lenses, 22-wave gold-ochre timeline scrubber, 3 collision-cleared NYT callouts, Mediapart claim sheet, and zero-leak *Mode Masqué*.
3. **Evidence Briefs (`src/components/themes/`)**: `TopicsIndexView`, `TopicBriefDetailView`, `EmpiricalRangeMicroBar`, `EmpiricalConsensusPlot`, `copy.ts` — inline filter ledger and dual-register D3 consensus spectrum with aligned candidate stances and citation jump links.
4. **Dossiers & Comparator (`src/components/candidates/`)**: `CandidateDossierView`, `PollingTrendChart`, `ClaimExplorer`, `YouTubeNoCookieFacade`, `ParliamentaryRecordPanel`, `MacroFiscalRealityCheck`, `ComparatorView`, `MiniCompassPlot`, `copy.ts`.
5. **Adaptive Quiz & Share Card (`src/components/quiz/` + `src/app/api/quiz/stats/route.ts`)**: `QuizWorkspace`, `ordering.ts` (unified 5-phase state machine, domain-interleaved Fisher-Yates Core-15 shuffle, domain-aware deepen selector, zero-double-counting stats payload builders), `QuizResultsCompass` (4-slot collision-free `"Vous"`/`"You"` label halo + CNIL `N >= 25` `d3.contours` density overlay), `CandidateMatchList`, `RespondentDistributions`, `ShareAndSciencePanel`, `shareCard.ts` (Light `#F8F9FA` & Dark `#12161B` `1200×630` PNG export), `copy.ts`.
6. **Methodology, Self-Audit & Exports (`src/components/methode/`)**: `MethodologyView`, `EditorialMethodologySections`, `CoverageSymmetryVisualizer`, `CrossModelReliabilityPanel`, `CalibrationExplorer`, `OpenDataExporterHub`, `RegistriesSection`, `exporters.ts`, `copy.ts`.

> **Verified `v0.2.2` Invariants:** 12 Anti-Slop Design Laws (`../docs/design-taste-research.md`), unified cool `#F8F9FA` Light Mode + `#12161B` *Édition Nuit* Dark Mode (zero-FOUC OS `prefers-color-scheme: dark` + explicit toggle, zero cookies, zero `localStorage`/`sessionStorage`, exact zero background tint shift in *Mode Masqué*, non-inverted portraits, silver-on-obsidian Guilloché seals), paired editorial Hero Quiz CTA (`Découvrir mon candidat` / `Find my candidate`) beside `« Juger à l’aveugle »`, **`147/147`** Playwright 4-state Desktop (`1440×900`) / Mobile (`390×844`) / Tablet (`1024×900`) assertions & **`44/44`** visually inspected screenshots passing (`0` console/page/HTTP/horizontal-overflow/*Mode Masqué*/`Set-Cookie`/SVG-clipping defects), zero rendered em dashes (`—`), **`115/115`** offline unit/contract/integration tests passing (`39` suites), `0` TypeScript / ESLint / build errors across all `95` SSG pages + `2` API routes (`/api/quiz/stats` & `/api/health`), LCEN `/[locale]/mentions-legales` + `/robots.txt` + 88-URL `/sitemap.xml` + strict CSP/HSTS headers, **`59/59`** `infra/04-verify-production.sh --smoke-write` standalone Docker (`french-elections-web:v0.2.2`) checks passing, `108/108` live reconciled claims & Wayback `archive_url`s, `16/16` zero-cookie click-to-load `youtube-nocookie.com` facades, unified anti-bias `40/40` quiz flow, primary-default kernel-smoothed polling curves, live `parliamentary_consistency.json` matrices (`8` parliamentarians, `64` checks, `193` votes), and live 4-pillar `audit-v0.2.0` hydration. See [`../docs/v0.2.2-dark-mode-and-hero-cta.md`](../docs/v0.2.2-dark-mode-and-hero-cta.md) for the full `v0.2.2` report and [`../docs/v0.2.1-gcp-cicd.md`](../docs/v0.2.1-gcp-cicd.md) for keyless GitHub Actions WIF CD.
