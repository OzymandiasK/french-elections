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
- **Internationalization (`next-intl`):** Locale-prefixed routing (`/fr/...`, `/en/...`) backed by `messages/fr.json` (strict *Imprimerie nationale* micro-typography: `\u202F` before `: ; ! ? %`, `«\u202F…\u202F»`, accented capitals `É È À Ç Œ`) and `messages/en.json`.
- **Visualization:** `d3` v7 + React SVG with deterministic tethered collision resolution (`resolveCollisions`) and `√poll%` area scaling.
- **Validation & Parity:** Strict Zod schemas (`src/lib/schemas.ts`) mirroring `../pipeline/src/french_elections/schemas.py`, paired with exact TypeScript ports of `compass_math.py` and `veracity.py` (`src/lib/math.ts`).
- **Privacy (CNIL / GDPR Art. 9):** Zero cookies, zero tracking scripts, zero accounts, zero persistent `localStorage` identifiers. `ModeMasqueContext` keeps blind-audit state strictly in ephemeral React state across client navigation.

---

## 2. Commands

Run from `web/`:

```bash
# Sync baked monochrome portraits & Guilloché seals from ../data/portraits -> public/portraits
npm run sync-portraits

# Local development server (runs predev portrait sync automatically)
npm run dev

# Strict TypeScript verification
npx tsc --noEmit

# ESLint check
npm run lint

# Production build (runs prebuild portrait sync + SSG across /fr and /en)
npm run build

# Serve production build locally
npm run start -- -p 3101
```

---

## 3. Routes (`/fr` & `/en` — 91 SSG Pages + 1 API Route)

| Route | Purpose | Data Hydrated (Validated via Zod) |
|---|---|---|
| `/[locale]` | Home 2D Political Compass (5 Bret Victor inline lenses, 22-wave timeline scrubber, NYT callouts, *Mode Masqué*, Mediapart `ClaimSheet` + `youtube-nocookie.com` facade) | `candidates_polling.json`, `candidates_2027_seed.json`, `candidate_stances_seed.json`, `initial_claims_seed.json`, `polls.json`, `portraits/manifest.json` |
| `/[locale]/themes` | Index of the 12 Flagship 2027 Scientific Evidence Briefs with inline filters & D3 range micro-bars | `topic_briefs_seed.json` (12 briefs, 80 verified Tier 1–3 citations) |
| `/[locale]/themes/[slug]` | Evidence Brief Detail (D3 Empirical Consensus Spectrum Plot, aligned candidate stances, Schools of Thought, primary bibliography) | SSG across all 12 slugs × 2 locales |
| `/[locale]/candidats/[slug]` | 5-Module Candidate Dossier (CHES 2024 audit, D3 Loi 1977 Polling Trend Chart, 2-layer Claim Explorer, Parliamentary/EU Record, Macro/Fiscal Reality Check) | SSG across all 26 polled candidates × 2 locales |
| `/[locale]/comparer` | 2–3 Candidate Side-by-Side Comparator with URL sync (`?c=...`), live Weighted L1 Agreement, `MiniCompassPlot` & divergences-only Core-15 matrix | `compassCandidates` + Core-15 propositions |
| `/[locale]/quiz` | Candidate-Blind Adaptive `15 + 25` Quiz, 5-widget Results Dashboard (D3 compass + CNIL `N >= 25` density overlay, ranked matches, histograms, `1200×630` Canvas PNG Share Card, opt-in scientific accordion) | `quiz_items_seed.json` (40 items) + `candidate_stances_seed.json` + `topic_briefs_seed.json` |
| `/[locale]/methode` | Editorial Methodology, Self-Audit Suite (Coverage Symmetry heatmap, Krippendorff’s $\alpha$ panel, 28-Fact Calibration & Counterfactual Framing Explorer), Centralized 6-Dataset JSON/CSV/BibTeX/APA Exporter & Registries | `benchmark_claims.json`, `polls.json`, `initial_claims_seed.json`, `portraits/manifest.json` |
| `/api/quiz/stats` | Zero-cookie CNIL-compliant `GET`/`POST` anonymous quiz aggregate endpoint (`.strict()` Zod, `N >= 25` redaction, atomic `deepen_delta`, 10-shard in-memory adapter with Phase 3 Firestore hook) | Ephemeral sharded counters (no cookies, IPs, or PII) |

---

## 4. Shared Core Modules (`src/lib/`)

| Module | Scope | Responsibilities |
|---|---|---|
| `src/lib/schemas.ts` | Client & Server | Zod contracts mirroring `pipeline/src/french_elections/schemas.py` (`Candidate`, `Poll`, `Claim`, `TopicBrief`, `QuizItem`, `CandidateStance`, `CalibrationClaim`, `PortraitCredit`, `AuditReport`) plus seed/processed envelopes. |
| `src/lib/math.ts` | Client & Server | Exact TypeScript port of `compass_math.py`, `veracity.py`, `resolveCollisions`, `computePollingRadius`, and `mineralSpectrum`. |
| `src/lib/typography.ts` | Client & Server | *Imprimerie nationale* formatting (`formatNumber`, `formatPercent`, `formatCoord`, `formatQuote`, `formatEditorialDate`, `pickLocaleText`). |
| `src/lib/data.ts` | Server only | Memoized (`React.cache`) build-time loader reading real validated JSON directly from `../data/`. Honestly surfaces `"Évaluation à l’aveugle en cours"` / `"Blinded audit in progress"` for un-relinked claims rather than fabricating verdicts. |

---

## 5. Implemented Feature Modules (`src/components/`)

Each of the 5 *L’Enquête* views is cleanly isolated under its own component directory on top of the shared core (`src/lib/`, `src/components/layout/`):

1. **Home Compass (`src/components/compass/`)**: `CompassStage`, `CompassTooltip`, `ClaimSheet`, `YouTubeFacade`, `timeline.ts`, `copy.ts` — D3/SVG 2D compass, 5 Bret Victor lenses, 22-wave gold-ochre timeline scrubber, 3 NYT callouts, Mediapart claim sheet, and zero-leak *Mode Masqué*.
2. **Evidence Briefs (`src/components/themes/`)**: `TopicsIndexView`, `TopicBriefDetailView`, `EmpiricalRangeMicroBar`, `EmpiricalConsensusPlot`, `copy.ts` — inline filter ledger and dual-register D3 consensus spectrum with aligned candidate stances and citation jump links.
3. **Dossiers & Comparator (`src/components/candidates/`)**: `CandidateDossierView`, `PollingTrendChart`, `ClaimExplorer`, `YouTubeNoCookieFacade`, `ParliamentaryRecordPanel`, `MacroFiscalRealityCheck`, `ComparatorView`, `MiniCompassPlot`, `copy.ts`.
4. **Adaptive Quiz & Share Card (`src/components/quiz/` + `src/app/api/quiz/stats/route.ts`)**: `QuizWorkspace`, `DeepenPrecisionPanel`, `QuizResultsCompass` (4-slot collision-free `"Vous"`/`"You"` label halo + CNIL `N >= 25` `d3.contours` density overlay), `CandidateMatchList`, `RespondentDistributions`, `ShareAndSciencePanel`, `shareCard.ts`, `copy.ts`.
5. **Methodology, Self-Audit & Exports (`src/components/methode/`)**: `MethodologyView`, `EditorialMethodologySections`, `CoverageSymmetryVisualizer`, `CrossModelReliabilityPanel`, `CalibrationExplorer`, `OpenDataExporterHub`, `RegistriesSection`, `exporters.ts`, `copy.ts`.

> **Verified Invariants:** 12 Anti-Slop Design Laws (`../docs/design-taste-research.md`) audited across desktop (`1440×900`) and mobile (`390×844`), zero `ModeMasqueContext` DOM/ARIA leaks, zero *Imprimerie nationale* French micro-typography errors across `messages/fr.json` and all 5 `copy.ts` modules, and `0` TypeScript / ESLint / build / console / HTTP defects across all `91` SSG pages + `/api/quiz/stats`.
