# `v0.2.2` — Editorial Dark Mode (*Édition Nuit*) & Hero `« Découvrir mon candidat »` Quiz CTA

> **Correction (2026-12-27):** This document is a record of its date. Its "zero IP", "zero PII", "anonymous" and "CNIL compliant" statements about the quiz are not correct. The browser sends the answers when the results open. The Google Cloud request log keeps the IP address and time of each request for 30 days. Read [`../../docs/architecture.md`](../../docs/architecture.md) §2.3.

**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Design System Reference:** [`docs/design-taste-research.md`](../../docs/design-taste-research.md) (12 Anti-Slop Design Laws), [`web/src/app/globals.css`](../../web/src/app/globals.css)

---

## 1. Mission & User Requirements

Deliver two high-impact product upgrades while preserving the locked *L’Enquête* prestige-press restraint (Le Monde / Les Décodeurs × NYT Graphics × Financial Times), strict CNIL Art. 9 zero-cookie compliance, zero em dashes (`—`), and zero `"Gemini × Claude"` mentions:

### Requirement A — Hero Quiz CTA (`Découvrir mon candidat`) Next to `« Juger à l’aveugle »`
On the home page compass header (`web/src/components/compass/CompassStage.tsx`, lines ~994–1028), place a balanced editorial Quiz invitation **right next to** `« Juger à l’aveugle »`:
- **Visual Placement & Layout:**
  - Replace the single `<aside className="mask-invitation">` with a paired two-item editorial action group (e.g., `<div className={styles.heroActions}>`) sitting seamlessly in the front-page titraille:
    1. **Left action:** Existing **`«\u202FJuger à l’aveugle\u202F»`** (`<button onClick={toggleMasked} className="mask-trigger">`) + its whisper caption.
    2. **Right action:** New **`Découvrir mon candidat`** (`<Link href="/quiz" className="quiz-trigger">`) + a matching concise whisper caption:
       - **FR CTA:** `Découvrir mon candidat` (or `«\u202FDécouvrir mon candidat\u202F»` — match the subtle serif editorial trigger weight of `mask-trigger`, with a crisp 17px compass/crosshair SVG icon and an institutional accent/ochre bottom rule — **NO filled SaaS pill button!**)
       - **FR Whisper:** `Situer vos convictions en 15 questions à l’aveugle.`
       - **EN CTA:** `Find my candidate` (or `Discover my candidate`)
       - **EN Whisper:** `Map your views in 15 blind questions.`
       - *(Keep `web/messages/fr.json` & `web/messages/en.json` strictly free of em dashes `—` and aligned with Imprimerie nationale micro-typography: `’`, `\u202F`, `«\u202F...\u202F»`.)*
  - **Responsive Parity (Mobile `390×844` & Desktop `1440×900`):**
    - **Mobile (`<= 900px`, specifically `390×844` & `375×812`):** Render the two invitations **side-by-side in a clean 2-column grid** (`grid-template-columns: repeat(2, minmax(0, 1fr))` with balanced gap and matching left hairlines), filling the empty right space beside `« Juger à l’aveugle »` with zero horizontal overflow, zero awkward wrapping, and matching top baseline alignment.
    - **Desktop (`1440×900`):** Keep both editorial invitations crisp and compact (either side-by-side in a tidy right column or clean horizontal pair below the chapô) so **Anti-Slop Law #2** holds — the 2D Political Compass remains prominently visible above the fold!
    - **Hover / Active / Focus states:** Match `.mask-trigger` micro-interactions (`scale(0.97)` on `:active`, crisp `:focus-visible` outline, `@media (hover: hover)` underline accent transition).

### Requirement B — Prestige-Press Editorial Dark Mode (*Édition Nuit — L’Enquête*)
Implement a complete, calibrated Dark Mode across **every route, chart, drawer, SVG, and `<canvas>` Share Card** — feeling like *Financial Times* / *Le Monde* Night Edition (deep archival slate-obsidian, never harsh `#000000` neon dark mode):

1. **Theme State, OS Sync & Strict CNIL Zero-Cookie / Zero-Storage Compliance:**
   - Create **`web/src/components/layout/ThemeContext.tsx`** (`ThemeProvider` + `useTheme`) mounted inside `web/src/app/[locale]/layout.tsx` right alongside `ModeMasqueProvider`.
   - **Zero cookies (`Set-Cookie` = 0, `document.cookie` = 0) and zero `localStorage` / `sessionStorage`** (preserving 100% parity with `ModeMasqueContext` and our CNIL Art. 9 privacy pledge in `mentions-legales`!).
   - **Zero FOUC for OS Dark Mode:**
     - Define dark CSS custom properties under **BOTH**:
       1. `@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { ... } }` (instant SSR paint for OS dark-mode users with zero inline script and zero flash!)
       2. `:root[data-theme="dark"] { ... }` (explicit user override via the masthead toggle)
       3. `:root[data-theme="light"] { ... }` (explicit user override back to light mode even if OS prefers dark)
     - On mount, `ThemeProvider` reads `window.matchMedia("(prefers-color-scheme: dark)")` (subscribing to live OS changes until the user clicks the manual toggle), exposes `{ theme: "light" | "dark", isDark: boolean, toggleTheme: () => void }`, and sets `document.documentElement.dataset.theme` only when toggled explicitly (or keeps `color-scheme: light dark` in sync so native scrollbars/form controls match cleanly!).
     - Ensure zero React hydration mismatches (the toggle icon renders cleanly without mismatched SSR/CSR text — e.g. CSS-driven visibility for sun/moon or safe post-mount `aria-pressed` sync).

2. **Whisper-Quiet Theme Toggle in Top Masthead (`web/src/components/layout/MastheadNav.tsx`):**
   - Add a sleek, minimal **Sun / Moon 16–17px stroke icon button** inside `.masthead-utilities` (e.g., beside `À l’aveugle` and `FR / EN`), with accessible bilingual `aria-label` / `title` (`Passer en mode sombre` / `Passer en mode clair` in FR; `Switch to dark mode` / `Switch to light mode` in EN) and crisp `focus-visible` + hover states.
   - Verify `.masthead-bar-inner` fits cleanly on **one single top row at `390px` mobile width** alongside `— Bas les masques`, `À l’aveugle`, and `FR / EN` without crowding or overlapping!

3. **Unified Light Mode (`#F8F9FA` — Zero Tint Shift vs. *À l’aveugle*) & Calibrated *Édition Nuit* Dark Mode (`web/src/app/globals.css`, `portraits.py`):**
   - **Light Mode — Adopt the Cool `#F8F9FA` *À l’aveugle* Tint Site-Wide (Zero Tint Shift on Toggle!):**
     - The user prefers the crisp, neutral-cool `#F8F9FA` tint over warm ivory `#FEFDFC` AND wants **zero page-background tint shift** when toggling between *Bas les masques* and *À l’aveugle*!
     - Set Light Mode `:root` surfaces to:
       - `--paper`: **`#F8F9FA`** (`rgb(248, 249, 250)` — crisp cool archival mist, zero beige!)
       - `--paper-recessed`: **`#F1F3F5`** (matching cool-neutral recessed band, zero warm beige!)
       - `--paper-masked`: **`var(--paper)`** (`#F8F9FA` — **identical ground** in both normal and *À l’aveugle* modes! Only the Guilloché seals, ochre masthead hairline, and subtle `.masked-ribbon` signal blind mode.)
       - `--surface-canvas`: `var(--paper)`
       - `--paper-elevated`: **`#FFFFFF`**
     - Update `web/src/app/icon.svg`, `QuizResultsCompass.tsx`, and `shareCard.ts` light-mode paper hex `#FEFDFC` → `#F8F9FA`.
     - Update `STYLE_PRESETS["enquete"]` in `pipeline/src/french_elections/portraits.py` (`paper_hex="#F8F9FA"`, `vellum_hex="#F8F9FA"`) and `pipeline/tests/test_portraits.py`, then re-bake the **`27` candidate `.webp` portrait plates** from `data/cache/portraits/` using `render_portrait_file(cached_path, out_path, preset, fmt="WEBP", quality=88)` and refresh `data/portraits/manifest.json` (`26` Guilloché seals are ALREADY `#F8F9FA`!). Run `cd pipeline && uv run pytest -q && uv run fe-pipeline validate-all` to confirm `11/11` green!
   - **Dark Mode (*Édition Nuit*) — WCAG AA/AAA Calibrated Slate-Obsidian (Zero Tint Shift in *À l’aveugle* Too!):**
     - **Surfaces:**
       - `--paper`: **`#12161B`** (deep archival slate-obsidian)
       - `--paper-recessed`: **`#181D24`** (subtle recessed table/card band)
       - `--paper-masked`: **`var(--paper)`** (`#12161B` — identical background ground in normal and *À l’aveugle* modes; zero jarring background jump!)
       - `--surface-canvas`: `var(--paper)`
       - `--paper-elevated`: **`#1C222B`** (tooltips, popovers, drawers, dropdowns)
     - **Ink:**
       - `--ink`: `#F1F3F5`
       - `--ink-muted`: `#B3BBC4`
       - `--ink-faint`: `#8A94A0`
     - **Hairlines & Structural Rules:**
       - `--rule`: `rgba(241, 243, 245, 0.12)`
       - `--rule-grid`: `rgba(241, 243, 245, 0.085)`
       - `--rule-axis`: `rgba(241, 243, 245, 0.24)`
       - `--rule-strong`: `rgba(241, 243, 245, 0.40)`
     - **Press Accent & Ochre (luminance-lifted for dark surfaces):**
       - `--accent`: `#4DA6D4`
       - `--accent-hover`: `#72BCE2`
       - `--ochre`: `#DDA932`
       - `--ochre-soft`: `rgba(221, 169, 50, 0.45)`
     - **Consensus & Mineral Ring Spectrum (dark-calibrated, desaturated, zero neon):**
       - `--cons-high`: `#4DA6D4`, `--cons-mod`: `#6FA39B`, `--cons-cont`: `#DDA932`, `--cons-insuff`: `#49525C`, `--masked-ring`: `#8A94A0`
       - `--spectrum-far-left`: `#D96868`, `--spectrum-left`: `#DF8E6E`, `--spectrum-center`: `#9C968A`, `--spectrum-right`: `#5E9AA6`, `--spectrum-far-right`: `#588EC9`
     - **Masthead, Masked Ribbon & Overlay Semantic Tokens (Add CSS vars so every component adapts automatically!):**
       - `--masthead-bg`: `rgba(248, 249, 250, 0.95)` light / `rgba(18, 22, 27, 0.94)` dark (identical in normal & *À l’aveugle* modes; masked mode adds only the ochre bottom hairline!)
       - `--masked-ribbon-bg`: `linear-gradient(90deg, rgba(236, 240, 244, 0.72), rgba(248, 249, 250, 0.08))` light / `linear-gradient(90deg, rgba(35, 45, 58, 0.78), rgba(18, 22, 27, 0.08))` dark
       - `--backdrop-scrim`: `rgba(22, 29, 36, 0.24)` light / `rgba(0, 0, 0, 0.58)` dark
       - `--shadow-popover`: `0 12px 30px rgba(22, 29, 36, 0.09)` light / `0 14px 36px rgba(0, 0, 0, 0.48)` dark
       - `--chart-rail`: `#EAECEF` light / `#252C36` dark
       - `--chart-empty-cell`: `#ECEFF2` light / `#1E252F` dark
       - `--chart-tick-ink`: `rgba(22, 29, 36, 0.48)` light / `rgba(241, 243, 245, 0.52)` dark
       - `--selection-bg`: `rgba(2, 94, 138, 0.15)` light / `rgba(77, 166, 212, 0.26)` dark

4. **Complete Whole-Site Dark Mode Token Audit (Zero Leftover Light-Only Surfaces!):**
   Audit and update **every single component and CSS file in `web/src/`** so nothing stays glaringly white, unreadable, or low-contrast in dark mode:
   - **`web/src/components/compass/`** (`CompassStage.tsx`, `CompassTooltip.tsx`, `ClaimSheet.tsx`, `compass.module.css`): replace hardcoded `rgba(22, 29, 36, ...)` borders/shadows/ticks/scrims and light hover backgrounds with the CSS tokens above; ensure the 2D compass quadrants, axes, ticks, candidate labels, filter popovers, timeline scrubber, and slide-over `ClaimSheet` look razor-sharp in both light and dark modes (normal AND *Mode Masqué*). **Also fix the minor annotation overlap** where Fabien Roussel's portrait slightly clips the right edge of `"Des gauches économiquement écartées"` on narrow/tablet viewports (reposition or tighten the annotation offset cleanly).
   - **`web/src/components/layout/CandidatePortrait.tsx` + SVG medallions in `CompassStage`, `MiniCompassPlot`, `EmpiricalConsensusPlot`, `QuizResultsCompass`:**
     - **Candidate WebP portraits (`*.webp`):** NEVER invert human faces! Keep monochrome archival plates mounted cleanly inside their circular rings, applying a gentle dark-mode luminance restraint (`brightness(0.90) contrast(1.04)`) so paper highlights don't glare against `#12161B`.
     - **Guilloché Blind Seals (`seal_*.svg`):** In dark mode, style blind seals cleanly (`filter: invert(0.88) hue-rotate(180deg) brightness(0.95)`) so they render as luminous silver-on-obsidian archival seals that blend seamlessly into `#12161B` (verify visually in Playwright!).
   - **`web/src/components/candidates/`** (`CandidateDossierView.tsx`, `PollingTrendChart.tsx`, `ClaimExplorer.tsx`, `ParliamentaryRecordPanel.tsx`, `ComparatorView.tsx`, `MiniCompassPlot.tsx`): verify polling curves, dispersion band, hover tooltips, Loi 1977 table, stance bars, parliamentary badges, and comparator tables all use semantic CSS variables (`var(--accent)`, `var(--rule)`, `var(--surface-canvas)`, `var(--paper-elevated)`). Also check candidate spectrum ring colors returned from `lib/data.ts` or CSS variables so far-right `#1E4B7A` / far-left `#9A3434` rings remain legible on `#12161B` (map spectrum buckets to CSS variables `var(--spectrum-*)` where possible!).
   - **`web/src/components/themes/`** (`TopicsIndexView.tsx`, `TopicBriefDetailView.tsx`, `EmpiricalConsensusPlot.tsx`, `EmpiricalRangeMicroBar.tsx`): ensure dual-register empirical plots, confidence bands, and cards adapt cleanly.
   - **`web/src/components/quiz/`** (`QuizWorkspace.tsx`, `QuizResultsCompass.tsx`, `CandidateMatchList.tsx`, `RespondentDistributions.tsx`, `shareCard.ts`):
     - Ensure Core-15, Pre-Results Checkpoint, unified Deepen UI, Likert buttons, progress bar, Results Compass, and respondent histograms look crisp in Dark Mode.
     - Update **`shareCard.ts`** (`1200×630` PNG export) to accept `theme: "light" | "dark"` so users in Dark Mode can download a crisp *Édition Nuit* (`#12161B`) PNG share card (and Light Mode users get the unified crisp `#F8F9FA` card)!
   - **`web/src/components/methode/`** (`MethodologyView.tsx`, `CoverageSymmetryVisualizer.tsx`, `CrossModelReliabilityPanel.tsx`, `CalibrationExplorer.tsx`, `OpenDataExporterHub.tsx`, `RegistriesSection.tsx`): update the coverage heatmap color scale (`#F3F4F6` → `var(--chart-empty-cell)` + dark-safe blue ramp when `isDark`), IRR rail (`var(--chart-rail)`), and export buttons.
   - **`web/src/app/[locale]/mentions-legales/page.tsx`** & **`EditorialColophon.tsx`**: verify full legibility and contrast in dark mode.

---

## 2. Recommended `/swarm` Topology

Call `swarm(action="title", title="v0.2.2: Editorial Dark Mode & Hero Quiz CTA")` and spawn **4 focused workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`theme-foundation-eng`** (`workspace: "share"`):
   - Builds `ThemeContext.tsx`, mounts it in `web/src/app/[locale]/layout.tsx`, adds the compact Sun/Moon toggle to `MastheadNav.tsx`, defines the unified `#F8F9FA` Light Mode (zero tint shift between normal & *À l’aveugle*) AND complete *Édition Nuit* `#12161B` Dark Mode token system in `web/src/app/globals.css` (both `@media (prefers-color-scheme: dark)` and `[data-theme="dark"]` / `[data-theme="light"]`, zero cookies, zero `localStorage`), updates `web/src/app/icon.svg`, `CandidatePortrait.tsx` (gentle dark brightness for plates + obsidian-silver styling for Guilloché seals), `pipeline/src/french_elections/portraits.py` (`paper_hex="#F8F9FA"`, `vellum_hex="#F8F9FA"`) + `test_portraits.py` + re-bakes the `27` `.webp` portraits & `data/portraits/manifest.json`, and adds bilingual FR/EN nav/hero copy keys in `web/messages/{fr,en}.json` (zero em dashes!).
2. **`hero-cta-compass-eng`** (`workspace: "share"`):
   - Adds the **`Découvrir mon candidat`** / **`Find my candidate`** editorial Quiz CTA side-by-side with `« Juger à l’aveugle »` in `CompassStage.tsx` + `compass.module.css` (perfect 2-column alignment on mobile `390px` and compact above-the-fold layout on desktop `1440px`), fixes the `"Des gauches économiquement écartées"` annotation overlap next to Roussel's portrait, and updates `CompassStage.tsx`, `CompassTooltip.tsx`, `ClaimSheet.tsx`, and `compass.module.css` for crisp Dark Mode + zero-tint-shift *Mode Masqué* harmony.
3. **`charts-views-dark-eng`** (`workspace: "share"`):
   - Audits and adapts all remaining views and charts for Dark Mode: `web/src/components/candidates/**`, `web/src/components/themes/**`, `web/src/components/quiz/**` (including dark-mode `shareCard.ts`), `web/src/components/methode/**` (including dark-mode `CoverageSymmetryVisualizer` ramp & `CrossModelReliabilityPanel`), `web/src/app/[locale]/mentions-legales/page.tsx`, and `EditorialColophon.tsx`; adds deterministic unit tests (`web/tests/theme-and-cta.test.ts`).
4. **`visual-qa-release-eng`** (`workspace: "inherit"`, runs sequentially after coordinator merges workers 1–3):
   - Runs full verification gates (`npm test`, `next typegen`, `tsc --noEmit`, `eslint`, `npm run build`), builds `french-elections-web:v0.2.2`, runs `infra/04-verify-production.sh --smoke-write` (zero `Set-Cookie`, CSP/HSTS), and executes a comprehensive **Playwright visual & screenshot QA sweep** across **Desktop (`1440×900`)** and **Mobile (`390×844`)** in **ALL 4 visual states** (Light, Light + *Mode Masqué*, Dark, Dark + *Mode Masqué*), verifying:
     - Hero `Découvrir mon candidat` CTA renders cleanly beside `« Juger à l’aveugle »` on mobile & desktop and navigates to `/fr/quiz` (`/en/quiz`).
     - Dark Mode toggles cleanly via masthead button AND honors `colorScheme: "dark"` emulated OS preference with zero FOUC, zero cookies, zero `localStorage` writes, zero console errors, zero horizontal overflow, crisp contrast on every chart/drawer/table, non-inverted portraits, and sleek dark Guilloché seals.
     - Zero em dashes (`—`) and zero `"Gemini × Claude"` across all rendered routes.
   - Synchronizes project documentation (`docs/v0.2.2-dark-mode-and-hero-cta.md`, `docs/decisions.md`, `docs/changelog.md`, `README.md`, `web/README.md`).

Coordinator integrates worker workspaces cleanly, resolves any remaining visual defects surfaced by Playwright, refreshes the local preview container if running, and cuts clean atomic git commits on `main` (do **NOT** `git push` or trigger remote Cloud Run deploys without asking the user first!).

---

## 3. Acceptance Criteria & Deliverables

- [ ] **Unified Cool `#F8F9FA` Light Mode & Zero Tint Shift:** Both normal (*Bas les masques*) and masked (*À l’aveugle*) modes share the exact same background ground (`#F8F9FA` in Light Mode, `#12161B` in Dark Mode; zero page/masthead background jump on toggle), all `27` `.webp` portraits are re-baked to `paper_hex="#F8F9FA"` (`fe-pipeline validate-all` `11/11` PASS), and Roussel's portrait no longer clips `"Des gauches économiquement écartées"`.
- [ ] **`Découvrir mon candidat`** (`Find my candidate` in EN) renders side-by-side next to `« Juger à l’aveugle »` on mobile (`390px`) and cleanly in the desktop (`1440px`) hero titraille without pushing the compass below the fold, navigating directly to `/[locale]/quiz`.
- [ ] **Editorial Dark Mode (*Édition Nuit*)** works seamlessly across all routes (`/`, `/themes`, `/themes/[slug]`, `/comparer`, `/candidats/[slug]`, `/quiz`, `/methode`, `/mentions-legales`), respecting `prefers-color-scheme: dark` automatically and toggling via a whisper-quiet masthead button with **zero cookies** and **zero `localStorage`**.
- [ ] All charts, SVGs, rings, drawers, tables, tooltips, `shareCard.ts` PNG exports, portraits (never face-inverted!), and Guilloché seals look crisp and WCAG-legible in **Light**, **Light + *Mode Masqué***, **Dark**, and **Dark + *Mode Masqué***.
- [ ] All tests & gates pass 100%: `npm test` (including new `theme-and-cta.test.ts`), `npx next typegen`, `npx tsc --noEmit`, `npm run lint`, `npm run build`, Docker `french-elections-web:v0.2.2` + `infra/04-verify-production.sh --smoke-write`, and Playwright Desktop + Mobile visual/screenshot sweep (zero console errors, zero overflow, zero `Set-Cookie`, zero em dashes `—`, zero `"Gemini × Claude"`).
- [ ] Documentation synchronized (`docs/v0.2.2-dark-mode-and-hero-cta.md`, `docs/decisions.md`, `docs/changelog.md`, `README.md`, `web/README.md`) and clean atomic git commits on `main` (ready for the user to push & tag `v0.2.2` via the live GitHub Actions WIF CD pipeline `.github/workflows/cd.yml` — never `git push` without explicit user approval!).
