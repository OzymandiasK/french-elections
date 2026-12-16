# Bucket 2 — Candidate Page Polling Chart Overhaul (`Hypothèses principales` Default + Smoothed Trend Line)

**Wave:** Wave 1 (Parallel — Safe alongside Buckets 1, 3, 4)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.1/README.md`](./README.md)

---

## 1. Mission & User Feedback to Resolve

Redesign the candidate dossier polling chart in `web/src/components/candidates/PollingTrendChart.tsx` so it reads like a publication-grade *Le Monde / Les Décodeurs × The Economist* poll tracker instead of a noisy scatter plot:

1. **`Hypothèses principales` by Default:**
   - Currently `PollingTrendChart.tsx:64` initializes `useState(false)` for `primaryOnly`, dumping all `40–60+` multi-hypothesis alternative points onto the canvas at once (visually messy and hard to read).
   - **Fix:** Default to **`primaryOnly = true` whenever `hasPrimaryWaves` is `true`** (falling back cleanly to showing alternative hypotheses automatically when a candidate has `0` primary waves, such as `hollande`, so their chart is never empty!).
   - Keep a crisp Bret Victor inline lens toggle letting readers switch cleanly between **`Hypothèses principales`** (default) and **`Toutes les hypothèses`** (where alternative hypotheses render softly at low opacity / hollow rings without cluttering the main smoothed curve).
2. **Genuine Smoothed Trend Line (*Courbe lissée*, *L’Enquête* Editorial Craft):**
   - Currently lines 169–192 draw a jagged point-to-point path connecting raw single-day institute averages, bouncing up and down between Elabe, IFOP, OpinionWay, and Cluster17 house effects.
   - **Fix:** Build a deterministic, pure TypeScript **smoothed trend-line estimator** (tested cleanly in `web/tests/polling-chart.test.ts`!):
     - Evaluate a **time-domain Gaussian / exponential-kernel local regression (or recency-weighted moving kernel smoother, e.g., σ = 14–18 days adaptive to span)** across a clean dense date grid spanning `[firstPrimaryDate, lastPrimaryDate]`, rendered with `d3.curveCatmullRom` / `d3.curveMonotoneX` as a crisp `2.25px` editorial trend curve!
     - Keep the underlying primary poll waves visible as **quiet, low-opacity (`~0.42`) translucent dots** (highlighting cleanly to `1.0` on hover/pin with full *Loi du 19 juillet 1977* metadata tooltip: institute, commissioner, fieldwork dates, sample size `n`, ±95% margin of error, hypothesis label, and clickable primary source link!).
     - Optionally draw a very subtle `±` weighted dispersion / pollster-spread whisper band (`opacity: 0.09`, zero visual noise) behind the smoothed line when `≥ 4` primary waves exist, plus the crisp right-margin callout showing the latest recency-weighted headline average (`weightedPct`, 21-day half-life) aligned cleanly with zero label collision!
     - Preserve **100% leak-free *Mode Masqué*** (no candidate name, neutral `--masked-ring` stroke color, redacted hypothesis labels containing candidate names when `masked === true`!).
3. **Clean Mobile & Desktop Readability:**
   - Audit axis tick formatting (`Avr. 25`, `Oct. 26`, `Déc. 26`), prevent right-margin label clipping, ensure the Loi 1977 wave ledger below the chart reflects the active filter cleanly (`Hypothèses principales` by default), and maintain strict *Imprimerie nationale* French micro-typography (`\u202f%`, decimal commas, `« ... »`, `’`).

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `web/src/components/candidates/PollingTrendChart.tsx`
  - `web/src/components/candidates/copy.ts` (ONLY polling-chart copy strings if needed — do not alter unrelated candidate copy!)
  - `web/tests/polling-chart.test.ts` (**NEW** deterministic unit tests for the smoothing math, edge cases with 0/1/2/many waves, primary-only default fallback for alt-only candidates like `hollande`, and monotonic/finite output bounds `[0, 100]`)
  - `docs/v0.2.1-polling-chart.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** touch `web/src/components/quiz/**`, `web/src/app/globals.css`, other `web/src/components/candidates/*` files, `pipeline/`, `data/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `npm run build` (`web/.next` reserved for Wave 2!) or `git commit`.
- **Safe Verification Commands:**
  - `cd web && npx tsx --test tests/polling-chart.test.ts`
  - `cd web && npx tsc --noEmit`
  - `cd web && npx eslint src/components/candidates/PollingTrendChart.tsx src/components/candidates/copy.ts tests/polling-chart.test.ts`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="B2: Smoothed Primary-Default Candidate Polling Chart")` and spawn **3 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`poll-smoother-eng`** (`workspace: "share"`):
   - Designs & implements the pure kernel-smoothing helper (exported from `PollingTrendChart.tsx` or a clean co-located helper imported by it, keeping file scope strictly within `PollingTrendChart.tsx` + `tests/polling-chart.test.ts`), verifying smoothness, no overshoot below `0%` or above `100%`, proper handling of dense Nov–Dec 2026 clusters vs sparse Apr–Jul 2025 gaps, and exact endpoint coherence with the `21`-day recency-weighted average.
   - Writes thorough deterministic unit tests in `web/tests/polling-chart.test.ts` (including testing against real candidate wave data from `data/processed/candidates_polling.json`: `lepen`, `melenchon`, `lisnard`, `hollande` alt-only, and single-wave candidates).
2. **`chart-craft-eng`** (`workspace: "share"`):
   - Upgrades `PollingTrendChart.tsx` & polling copy in `copy.ts`: `primaryOnly = hasPrimaryWaves` default, smoothed curve + subtle dispersion whisper band + quiet primary wave dots + optional faded alternative-hypothesis overlay, leak-free *Mode Masqué* (including veiling candidate names inside `hypothesisLabel` when masked!), crisp responsive tooltips, and *L’Enquête* visual restraint (`docs/design-taste-research.md`).
3. **`polling-verifier`** (`workspace: "inherit"`, runs after merge):
   - Runs `npx tsx --test tests/polling-chart.test.ts`, `npx tsc --noEmit`, `npx eslint ...`, verifies *Imprimerie nationale* French copy, and writes `docs/v0.2.1-polling-chart.md`.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `PollingTrendChart.tsx` defaults to **`Hypothèses principales`** whenever a candidate has primary waves (and gracefully shows alternative waves when `hasPrimaryWaves === false`, e.g. `hollande`).
- [ ] Smooth kernel-estimated trend line (*courbe lissée*) replaces the jagged point-to-point line, paired with quiet translucent wave dots, full Loi 1977 hover/pin tooltips, and zero visual clutter.
- [ ] Zero *Mode Masqué* leaks (including inside `hypothesisLabel` tooltips/ledger when masked).
- [ ] `web/tests/polling-chart.test.ts`, `tsc --noEmit`, and `eslint` pass cleanly; `docs/v0.2.1-polling-chart.md` complete; zero `next build` or `git commit`.
