# Bucket 3 — Palette (`-35%` Beige), *Mode Masqué* Cool-Paper Fix, Portrait Re-Bake & Full Visual Artifact Audit

**Wave:** Wave 1 (Parallel — Safe alongside Buckets 1, 2, 4)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.1/README.md`](./README.md) (Contract P)

---

## 1. Mission & Root Causes to Fix

Resolve two direct visual issues reported on the live `v0.2.0` preview **and** systematically hunt down every visual/UI artifact across the entire web app so Wave 2 can remediate anything outside Bucket 3’s write scope cleanly:

1. **Apply `-35%` Additional Beige Reduction Everywhere (Contract P):**
   - Starting from `v0.9.1` (`#FDFCFA` / `#F9F7F3`), move each paper channel `35%` closer to `#FFFFFF`:
     - `--paper`: `#FDFCFA` → **`#FEFDFC`** (`rgb(254, 253, 252)`)
     - `--paper-recessed`: `#F9F7F3` → **`#FBFAF7`** (`rgb(251, 250, 247)`)
   - Update **`web/src/app/icon.svg`** (`#FDFCFA` → `#FEFDFC`).
   - Update hardcoded warm-beige fills/strokes in Bucket 3’s owned `/methode` visualizers:
     - **`web/src/components/methode/CoverageSymmetryVisualizer.tsx`**: replace `#F4F1EA` (zero-cell beige, lines ~162/265/348) with crisp cool-neutral `#F3F4F6` (or `#F4F5F7`), replace `rgba(251, 249, 245, 0.75)` (line ~407) with `rgba(254, 253, 252, 0.80)`, and `#FDFCFA` (line ~420) with `#FEFDFC`.
     - **`web/src/components/methode/CrossModelReliabilityPanel.tsx`**: replace `#EDE9DF` (base rail beige, line ~88) with neutral `#EAECEF` and `#FDFCFA` (line ~158) with `#FEFDFC`.
   - *(Note: `QuizResultsCompass.tsx` and `shareCard.ts` are updated to Contract P by Bucket 1 to maintain zero file overlap!)*

2. **Eliminate the *Mode Masqué* (“Juger à l’aveugle”) Beige Jump Completely:**
   - **Root causes already confirmed in `web/src/app/globals.css`:**
     - Line 13: `--paper-masked: #FAF8F4;` (warmer/beiger than `--paper`!)
     - Line 261: `.masthead-bar { background-color: rgba(251, 249, 245, 0.94); }` (stale pre-`v0.9.1` `#FBF9F5` beige!)
     - Line 268: `body[data-masked="true"] .masthead-bar { background-color: rgba(245, 241, 232, 0.95); }` (stale dark `#F5F1E8` beige!)
     - Line 461: `.masked-ribbon { background: linear-gradient(90deg, rgba(242, 238, 230, 0.72), rgba(242, 238, 230, 0.12)); }` (stale dark `#F2EEE6` beige!)
     - Plus `pipeline/src/french_elections/portraits.py:373` baked `vellum_hex="#F9F7F3"` into all `26` Guilloché seals (`seal_a.svg` .. `seal_z.svg`).
   - **Required Contract P fixes in `web/src/app/globals.css`:**
     - `--paper-masked: #F8F9FA;` (whisper-quiet **cool** archival mist — zero beige/yellow cast while maintaining a calm, unmistakable visual shift when blind mode is active!)
     - `.masthead-bar`: `background-color: rgba(254, 253, 252, 0.95);` (exact `#FEFDFC` translucent backdrop)
     - `body[data-masked="true"] .masthead-bar`: `background-color: rgba(248, 249, 250, 0.96);` (exact `#F8F9FA` translucent backdrop + subtle ochre hairline border)
     - `.masked-ribbon`: `background: linear-gradient(90deg, rgba(236, 240, 244, 0.78), rgba(248, 249, 250, 0.15));` (cool archival slate-mist tint, zero beige!)

3. **Re-Bake All 27 Candidate Portraits & 26 Guilloché Seals for Contract P:**
   - Update `STYLE_PRESETS["enquete"]` in **`pipeline/src/french_elections/portraits.py`** (lines ~370–385):
     - `paper_hex="#FEFDFC"`
     - `vellum_hex="#F8F9FA"`
   - Update any exact-hex assertions in **`pipeline/tests/test_portraits.py`**.
   - Regenerate all **26 Guilloché blind seals** into `data/portraits/seals/`:
     ```bash
     cd pipeline && uv run fe-pipeline portraits seals \
       --preset enquete \
       --out-dir ../data/portraits/seals \
       --labels "A,B,C,D,E,F,G,H,I,J,K,L,M,N,O,P,Q,R,S,T,U,V,W,X,Y,Z" \
       --masked
     ```
     Verify every `data/portraits/seals/seal_*.svg` contains `#F8F9FA` and zero `#F9F7F3` / `#F5F1E8` / `#F2EEE6`!
   - Re-bake all **27 candidate portrait `.webp` plates** from the local Wikimedia cache (`data/cache/portraits/`) into `data/portraits/*.webp` and update `data/portraits/manifest.json` (`paper_hex: "#FEFDFC"`, `vellum_hex: "#F8F9FA"`, updated per-plate `sha256` & `bytes_size`).
   - **Exact Python API signature (avoid past kwarg mistakes!):**
     ```python
     from french_elections.portraits import get_style_preset, render_portrait_file
     preset = get_style_preset("enquete")
     result = render_portrait_file(cached_path, out_path, preset, fmt="WEBP", quality=88)
     ```
     *(Verify `27/27` plates re-baked with `0` missing, and verify `data/portraits/manifest.json` passes `fe-pipeline validate-all`!)*
   - Also note: `web/public/portraits/` is synced automatically by `web/scripts/sync-portraits.mjs` during `npm run build` in Wave 2 — do **NOT** run `npm run build` here, and do **NOT** leave stale un-synced files if `web/public/portraits/` is gitignored (verify via `git status`).

4. **Comprehensive Whole-Site Visual & UI Artifact Audit (`docs/v0.2.1-visual-artifact-audit.md`):**
   - Perform a **systematic, read-only code & static audit across ALL of `web/src/`** (every page, component, stylesheet, SVG, chart, drawer, card, and locale message catalog) hunting for artifacts that pollute the editorial quality:
     1. **Color & Surface Drift:** Any remaining hardcoded beige/warm hexes (`#FBF9F5`, `#F5F1E8`, `#F2EEE6`, `#F7F4EC`, `#FAF8F4`, `#F9F7F3`, `#FDFCFA`, `#EDE9DF`, `#F4F1EA`, `rgba(251,249,245`, `rgba(245,241,232`, `rgba(242,238,230`) or un-tokenized `bg-[#...]` / `fill="#..."` / `stroke="#..."` across all TSX/CSS files.
     2. ***Mode Masqué* Continuity & Leak Audit:** Every component checking `masked` or `body[data-masked="true"]` — check for jarring color jumps, missing masked seals, leaked candidate names/parties/URLs in aria-labels, tooltips, `title` attributes, table headers, comparison matrices, or chart legends.
     3. **SVG & Chart Hygiene:** Overlapping labels, clipped text near SVG viewBox edges, non-`tabular-nums` numeric columns, inconsistent stroke/gridline opacities, missing `aria-label` or keyboard focus indicators.
     4. **Layout, Spacing & Responsive Artifacts:** Horizontal overflow risks on mobile (`390px`), cramped headers/tabs, double borders, orphaned hairlines, misaligned baselines, `12 Anti-Slop Design Laws` violations (unnecessary pill badges, SaaS shadows, cluttered chrome).
     5. **Typography & Copy Glitches:** Broken French micro-typography (missing `\u202f` before `; : ! ? %`, ASCII straight apostrophes `'`, raw `"quotes"` instead of `« ... »`), truncated strings, English/French leakage between `/fr` and `/en`, or stale `v0.1.0` / `v0.9.1` copy references.
   - Write **`docs/v0.2.1-visual-artifact-audit.md`** organized into:
     - **Section A — Fixed in Bucket 3** (exact file:line edits, palette math table, portrait/seal re-bake verification checksums).
     - **Section B — Actionable Remediation Queue for Wave 2 (`05`)** (prioritized `P0` / `P1` / `P2` checklist with exact `file:line`, concrete defect description, and exact recommended patch for every artifact outside Bucket 3’s Wave 1 write scope — e.g., `CompassStage.tsx`, `ClaimSheet.tsx`, `themes/**`, `comparer/**`, `layout/**`, `messages/{fr,en}.json`, etc.).
     - **Section C — Playwright Visual Verification Checklist for Wave 2** (exact routes, viewport sizes, and DOM/computed-style assertions Wave 2 should run after `next build`).

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `web/src/app/globals.css`
  - `web/src/app/icon.svg`
  - `web/src/components/methode/CoverageSymmetryVisualizer.tsx`
  - `web/src/components/methode/CrossModelReliabilityPanel.tsx`
  - `pipeline/src/french_elections/portraits.py`
  - `pipeline/tests/test_portraits.py`
  - `data/portraits/**` (`*.webp`, `seals/seal_*.svg`, `manifest.json`)
  - `docs/v0.2.1-visual-artifact-audit.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** modify `web/src/components/quiz/**`, `web/src/components/candidates/**`, `web/src/components/compass/**`, `web/src/components/themes/**`, `web/src/components/comparer/**`, `web/src/components/layout/**`, `web/messages/**`, `infra/`, `.github/`, or `docs/changelog.md` — **audit those read-only and log every finding in `docs/v0.2.1-visual-artifact-audit.md` for Wave 2!**
  - Do **NOT** run `npm run build` (`web/.next` reserved for Wave 2!) or `git commit`.
- **Safe Verification Commands (Isolated Caches):**
  - `cd pipeline && uv run pytest -o cache_dir=/tmp/pytest-fe-b3 tests/test_portraits.py -q`
  - `cd pipeline && uv run ruff check --cache-dir /tmp/ruff-fe-b3 src/french_elections/portraits.py tests/test_portraits.py`
  - `cd pipeline && uv run fe-pipeline validate-all`
  - `cd web && npx tsc --noEmit`
  - `cd web && npx eslint src/components/methode/CoverageSymmetryVisualizer.tsx src/components/methode/CrossModelReliabilityPanel.tsx`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="B3: Palette -35% Beige, Mode Masqué Fix & Artifact Audit")` and spawn **3 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`palette-portraits-eng`** (`workspace: "share"`):
   - Updates `web/src/app/globals.css`, `web/src/app/icon.svg`, `CoverageSymmetryVisualizer.tsx`, `CrossModelReliabilityPanel.tsx`, `pipeline/src/french_elections/portraits.py`, and `pipeline/tests/test_portraits.py` to Contract P (`#FEFDFC` / `#FBFAF7` / `#F8F9FA`).
   - Re-bakes all `26` Guilloché seals and all `27` portrait `.webp` plates from `data/cache/portraits/` using `render_portrait_file(cached_path, out_path, preset, fmt="WEBP", quality=88)`, updates `data/portraits/manifest.json` SHA-256 checksums, and confirms zero stale beige hexes in `data/portraits/`.
2. **`artifact-hunter`** (`workspace: "inherit"` — strictly read-only across `web/src/`, `web/messages/`, `data/portraits/`):
   - Performs an exhaustive static, color-token, *Mode Masqué* leak, SVG geometry, responsive-layout, anti-slop, and French micro-typography audit across EVERY file in `web/src/` and `web/messages/`.
   - Compiles the prioritized `P0`/`P1`/`P2` remediation list (with exact `file:line` and concrete fix specs) + Playwright visual checklist for `docs/v0.2.1-visual-artifact-audit.md`.
3. **`bucket3-verifier`** (`workspace: "inherit"`, runs after merging `palette-portraits-eng` into workspace):
   - Runs isolated `pytest`, `ruff`, `fe-pipeline validate-all`, `tsc --noEmit`, and `eslint` on Bucket 3’s touched files; runs a repo-wide grep confirming zero stale beige hexes remain in Bucket 3’s owned files and `data/portraits/seals/`; merges `artifact-hunter`’s findings and verification evidence into **`docs/v0.2.1-visual-artifact-audit.md`**.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `web/src/app/globals.css` uses Contract P (`--paper: #FEFDFC`, `--paper-recessed: #FBFAF7`, `--paper-masked: #F8F9FA`), `.masthead-bar` uses `rgba(254, 253, 252, 0.95)`, `body[data-masked="true"] .masthead-bar` uses `rgba(248, 249, 250, 0.96)`, and `.masked-ribbon` uses cool mist gradient (zero warm beige shift when pressing *"Juger à l’aveugle"*).
- [ ] `web/src/app/icon.svg`, `CoverageSymmetryVisualizer.tsx`, and `CrossModelReliabilityPanel.tsx` contain zero stale warm-beige hexes (`#F4F1EA`, `#EDE9DF`, `#FDFCFA`, `rgba(251, 249, 245, ...)`).
- [ ] `STYLE_PRESETS["enquete"]` uses `paper_hex="#FEFDFC"` and `vellum_hex="#F8F9FA"`; all `27/27` candidate `.webp` portraits and `26/26` Guilloché SVG seals are re-baked and `data/portraits/manifest.json` checksums match disk 100%.
- [ ] `pytest tests/test_portraits.py`, `ruff`, `fe-pipeline validate-all`, `tsc --noEmit`, and `eslint` pass cleanly.
- [ ] `docs/v0.2.1-visual-artifact-audit.md` documents all Bucket 3 changes AND a complete, prioritized Wave 2 remediation queue (`file:line` + concrete fixes) plus Playwright visual QA checks.
- [ ] Zero forbidden files touched, zero `next build`, zero `git commit`.
