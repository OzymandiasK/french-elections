# Session 5 — Wave 2 Visual Artifact Remediation, Full Playwright Visual QA Sweep & `v0.2.1` Release

**Wave:** Wave 2 (Run **SINGLE-THREADED** after ALL FOUR Wave 1 buckets — `01`, `02`, `03`, `04` — have finished)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.1/README.md`](./README.md) (Contract P)

---

## 1. Mission & Integration Scope

Wave 1 produced four parallel feature/polish buckets plus a comprehensive whole-site artifact audit (`docs/v0.2.1-visual-artifact-audit.md`). This single-threaded Wave 2 session integrates everything, **remediates every visual/UI artifact found across the site**, runs a thorough **live Playwright visual & interactive QA sweep** across desktop and mobile, verifies the rebuilt production Docker image, synchronizes all project documentation, and cuts clean atomic git commits so the repository is 100% launch-ready for Wave 3 (`prompts/v0.2.0/08-gcp-live-staging-and-launch.md`).

---

## 2. Execution Plan (Sequential Phases)

### Phase 1 — Verify Wave 1 Artifacts & Remediate Every Flagged Visual/UI Artifact
1. Read `git status` and all four Wave 1 documentation deliverables:
   - `docs/v0.2.1-quiz-ux.md`
   - `docs/v0.2.1-polling-chart.md`
   - `docs/v0.2.1-visual-artifact-audit.md`
   - `docs/v0.2.1-gcp-cicd.md`
2. **Remediate EVERY `P0` and `P1` visual/UI artifact** listed in Section B of `docs/v0.2.1-visual-artifact-audit.md` (and any easy `P2` polish wins), including:
   - Eliminating ANY remaining stale warm-beige hardcoded hexes or `rgba(...)` anywhere across `web/src/` (`#FBF9F5`, `#F5F1E8`, `#F2EEE6`, `#F7F4EC`, `#FAF8F4`, `#F9F7F3`, `#FDFCFA`, `#EDE9DF`, `#F4F1EA`, `rgba(251, 249, 245`, `rgba(245, 241, 232`, `rgba(242, 238, 230`).
   - Fixing any *Mode Masqué* color shifts, border seams, or identity leaks (in `CompassStage.tsx`, `ClaimSheet.tsx`, `themes/**`, `comparer/**`, `candidates/**`, `quiz/**`, `methode/**`, `layout/**`).
   - Fixing any SVG text overlaps, clipped axis labels, broken responsive layouts, or French micro-typography glitches flagged by the audit.
3. **Editorial Copy Scrub — Remove ALL Em Dashes (`—`, `\u2014`) & `"Gemini × Claude"` Mentions From the Website:**
   - **Zero Em Dashes (`—` / `\u2014`) Across the Entire Rendered Website (FR & EN):**
     - Scrub every user-facing `—` (`\u2014`) across `web/messages/{fr,en}.json`, `web/src/components/**/copy.ts`, `web/src/lib/seo.ts` (`DEFAULT_SITE_NAME`: `France 2027 · Bas les masques`), `web/src/app/[locale]/mentions-legales/page.tsx`, `web/src/components/quiz/shareCard.ts`, and all TSX/UI strings (including `<title>`, OpenGraph titles, headers, tooltips, and footnotes).
     - **Natural editorial replacements (NEVER sloppy blind replacement that breaks grammar!):**
       - Title/brand separators (`France 2027 — Bas les masques`, `Boussole 2027 — ...`): use middle dot **` · `** (e.g., `France 2027 · Bas les masques`).
       - Prose parentheticals or clause breaks: rewrite cleanly using commas, colons (`\u202f:` in FR / `:` in EN), semicolons (`\u202f;` in FR / `;` in EN), parentheses, or two crisp sentences.
       - Empty/null tabular value placeholders (`—`): use en dash **`–`** or **`n.d.`** / **`N/A`**.
       - Update any unit tests in `web/tests/` asserting the old `France 2027 — Bas les masques` title string so all web tests stay green.
     - **Hydrated Corpus Sanitization (`web/src/lib/typography.ts` + `web/src/lib/data.ts`):** Because `data/processed/*.json` and `data/seeds/*.json` (`claims.json`, `candidates_polling.json` hypothesis labels, `polls.json`, `parliamentary_consistency.json`, `topic_briefs_seed.json`, `candidate_stances_seed.json`) contain em dashes (`—`) while `data/exports/v0.2.0/` checksums must stay immutable, add a deterministic, unit-tested display normalizer in `web/src/lib/typography.ts` and apply it during corpus hydration in `web/src/lib/data.ts` so **zero literal `—` (`\u2014`) characters ever reach the rendered DOM** on any page (e.g., `Hypothèse principale — ...` → `Hypothèse principale : ...` or `Hypothèse principale · ...`, paired prose `— ... —` → `, ... ,` or `(...)`).
   - **Zero `"Gemini × Claude"` / `"Gemini x Claude"` Anywhere on the Website & Zero AI-Model Mentions Outside `/[locale]/methode`:**
     - Remove EVERY `"Gemini × Claude"` / `"Gemini x Claude"` shorthand across the entire web app — **including inside `web/src/components/methode/copy.ts`** and `auditReport.notes` display formatting!
     - **Outside `/[locale]/methode` (`web/messages/{fr,en}.json`, `web/src/components/themes/copy.ts`, `ClaimSheet.tsx`, `ClaimExplorer.tsx`, and hydrated `claims.json` `evaluation.synthesis` + `evaluation.cross_model_scores.reconciliation_notes`):**
       - Remove ALL references to `"Gemini × Claude"`, `"Gemini"`, and `"Claude"` as AI models!
       - Replace `web/messages/fr.json:246` & `en.json:246` (`statClaimsEvaluated`) and `web/src/components/themes/copy.ts:232,391` with neutral editorial copy (e.g., `"{evaluated} sur {total} évaluées à l’aveugle"` / `"{evaluated} of {total} blind-audited"`, `"(double arbitrage indépendant à l’aveugle)"` / `"(independent blind cross-check)"`).
       - In `web/src/lib/data.ts` (when hydrating `evaluation.synthesis` and `evaluation.cross_model_scores.reconciliation_notes` for `ClaimSheet` and `ClaimExplorer`), neutralize AI-model references (`Gemini × Claude` → *"double arbitrage indépendant"* / *"independent cross-check"*; `Gemini` / `Claude` → *"modèle A"* / *"modèle B"* or *"évaluateur A"* / *"évaluateur B"* in FR, *"evaluator A"* / *"evaluator B"* in EN). **CRITICAL:** NEVER touch human proper names inside `citations[].authors[]` or parliamentary vote summaries (e.g., *Claude Malhuret*, *Jean-Claude*…).
     - **Inside `/[locale]/methode` ONLY (`web/src/components/methode/copy.ts`, `CrossModelReliabilityPanel.tsx`, `CalibrationExplorer.tsx`):**
       - Remove every `"Gemini × Claude"` / `"Gemini x Claude"` string (use *"Double arbitrage indépendant"* / *"Independent cross-model audit"* in headings, kickers, and badges).
       - Where methodological transparency genuinely benefits from naming the two LLMs in explanatory prose or the cross-model breakdown rows, phrase it cleanly in prose (e.g., *"deux modèles indépendants (Gemini et Claude)"* / *"two independent models (Gemini and Claude)"*, *"Passe aveugle modèle A (Gemini)"* / *"Passe aveugle modèle B (Claude)"*) — never the `"Gemini × Claude"` slogan, and also normalize `"Gemini × Claude"` / `"Gemini x Claude"` inside rendered `auditReport.notes`!
4. Verify zero stale warm-beige tokens remain via repo-wide grep across `web/src/` and `data/portraits/seals/`, and run a grep across `web/messages/` and `web/src/` confirming zero user-facing `—` (`\u2014`) and zero `Gemini × Claude` / `Gemini x Claude`.

### Phase 2 — Full Pipeline, Web & IaC Verification Gates
Run the complete test & build suites sequentially (never concurrently on `web/.next`):
1. **Pipeline:**
   ```bash
   cd pipeline && uv run ruff check src tests && uv run pytest -q && uv run fe-pipeline validate-all
   ```
2. **Web (including `sync-portraits.mjs` prebuild & full SSG):**
   ```bash
   cd web && npm test && npx next typegen && npx tsc --noEmit && npm run lint && npm run build
   ```
   - Confirm `web/public/portraits/manifest.json` now reflects `paper_hex: "#FEFDFC"` and `vellum_hex: "#F8F9FA"` and all `27` portraits + `26` seals synced cleanly!
3. **IaC & CI/CD Hygiene:**
   ```bash
   bash -n infra/*.sh && (command -v shellcheck >/dev/null 2>&1 && shellcheck -S warning infra/*.sh || true)
   python3 -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml")); yaml.safe_load(open(".github/workflows/cd.yml")); yaml.safe_load(open("infra/cloudbuild.yaml")); print("ALL YAML OK")'
   ```

### Phase 3 — Production Docker Build & Live Playwright Visual/Interactive QA Sweep
1. Build **`french-elections-web:v0.2.1`** from the repo root:
   ```bash
   docker build -f web/Dockerfile -t french-elections-web:v0.2.1 .
   ```
2. Start a local test container (e.g., `fe-verify-v021` on `http://127.0.0.1:8089` with `QUIZ_STATS_BACKEND=memory`, or refresh `fe-preview-v020` cleanly onto `8088` after verification — leave a clean `v0.2.1` container running on `http://localhost:8088` if the user wants to inspect immediately, and stop/remove temporary `fe-verify-v021`).
3. Run **`infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write`** and confirm 100% PASS (zero `Set-Cookie`, CSP/HSTS headers, `/api/health`, `/robots.txt`, `/sitemap.xml`, `/fr/mentions-legales`, `/en/mentions-legales`, quiz stats smoke write).
4. Run a **comprehensive Playwright headless visual & interactive QA sweep** (saving verification screenshots to a temporary scratch folder outside git — NEVER committing screenshots into the repo!) across **Desktop (`1440×900`)** and **Mobile (`390×844`)**, asserting **zero console errors**, **zero failed network requests**, **zero horizontal overflow**, **zero cookies**, and visually inspecting screenshots for:
   - **`/fr` and `/en` (Normal + *Mode Masqué*):**
     - Assert computed `body` background color is `rgb(254, 253, 252)` (`#FEFDFC`) in normal mode and `rgb(248, 249, 250)` (`#F8F9FA`) after clicking *"Juger à l’aveugle"* — **zero beige shift!**
     - Assert `.masthead-bar` background stays clean cool-mist in *Mode Masqué* and Guilloché seals blend seamlessly with zero warm rim.
     - Assert zero candidate surname leaks in DOM text when *Mode Masqué* is active.
   - **`/fr/quiz` (Full Anti-Bias Flow):**
     - Load twice (or reset once) and assert Core-15 question order is **randomized** AND **no two adjacent questions share the same domain** (when avoidable).
     - Complete all `15` questions → assert the **Pre-Results Checkpoint** renders **WITHOUT** showing any candidate names, coordinates, or rankings!
     - Click **"Poursuivre l’affinage"** → assert question `16` renders in the **exact same full-focus question UI** (identical layout & controls to Core-15) with a persistent **"Arrêter l’affinage et voir mes résultats"** button.
     - Answer `2–3` deepen questions → click stop → assert **ONE** `POST /api/quiz/stats` (`kind: "core_completion"`) fires with `17–18` items (zero double-counting), Results Compass & Share Card render crisply, and zero console errors occur.
   - **`/fr/candidats/lepen`, `/fr/candidats/philippe`, `/fr/candidats/hollande`, `/fr/candidats/riner`:**
     - On `lepen` & `philippe`: assert **`Hypothèses principales`** is active by default, a **smooth trend curve** (*courbe lissée*) renders cleanly with discrete primary dots, tooltips never clip, and toggling *"Toutes les hypothèses"* overlays secondary waves cleanly.
     - On `hollande` (zero primary waves): assert graceful fallback showing alternative waves with clear explanatory note (never an empty broken chart!).
     - Toggle *Mode Masqué* on a candidate page: assert candidate identity & polling `hypothesisLabel` stay veiled cleanly.
   - **`/fr/themes`, `/fr/comparer`, `/fr/methode`, `/fr/mentions-legales`:**
     - Inspect rendered screenshots for visual polish, alignment, zero clipped SVGs, zero stale beige cards/rails, and crisp typography.
   - **Global Editorial Copy DOM Assertions (EVERY Tested Route in `/fr` and `/en`):**
     - Assert `document.title` and `document.body.innerText` contain **ZERO** em dashes (`!text.includes("—")` / `\u2014`) on every single route (including open `ClaimSheet` drawer, open `ClaimExplorer` rows, quiz checkpoint/results, and candidate polling tooltips!).
     - Assert `document.body.innerText` contains **ZERO** matches for `/gemini\s*[×x]\s*claude/i` on **EVERY** route (including `/fr/methode` and `/en/methode`).
     - Assert on every **non-methodology route** (`/fr`, `/en`, `/fr/quiz`, `/fr/themes`, `/fr/themes/...`, `/fr/candidats/...`, `/fr/comparer`, `/fr/mentions-legales`, including open `ClaimSheet` and `ClaimExplorer` details) there are **ZERO** AI-model mentions of `Gemini` or `Claude` (verifying any matched `Claude` in a citation list is strictly a human author name, never an AI-model label or reconciliation note!).
5. **If Playwright or screenshot inspection reveals ANY remaining visual defect, fix it immediately, re-run the affected tests + `next build` + Docker rebuild, and re-verify until every screenshot is spotless!**

### Phase 4 — Documentation Synchronization & Clean Atomic Commits
1. Synchronize all top-level documentation (per mandatory project documentation rules):
   - **`docs/decisions.md`**: Record concise ADR entries for `v0.2.1` architectural decisions (Unified Anti-Bias Pre-Results Quiz Checkpoint & Interleaved Randomization; Contract P `#FEFDFC` / `#FBFAF7` / `#F8F9FA` Palette & Cool *Mode Masqué*; Primary-Default Kernel-Smoothed Candidate Polling Curve; Keyless GitHub Actions WIF CD).
   - **`docs/architecture.md`**: Update CI/CD section with `.github/workflows/cd.yml` & WIF diagram/summary, and note `NEXT_PUBLIC_CONTACT_EMAIL`.
   - **`docs/changelog.md`**: Add a comprehensive `v0.2.1` changelog entry (absorbing the uncommitted `v0.9.1` palette step cleanly into the full `v0.2.1` editorial polish & CD release).
   - **`README.md`** and **`web/README.md`**: Update palette summary, quiz flow summary, polling chart summary, and CI/CD reference.
   - Update **`docs/v0.2.1-visual-artifact-audit.md`** marking every remediated `P0`/`P1` finding as `[x] RESOLVED` with the final Playwright pass summary.
2. Verify repository hygiene (`git status`, zero untracked scratch screenshots, zero tracked `data/blind/`, `data/cache/`, `infra/config.env`, `.env*`).
3. Cut clean, logical **atomic git commits** on `main` (never `git push` — Wave 3 handles remote push after Gate 1):
   - Commit 1: `feat(web): unify anti-bias quiz checkpoint, deepen flow, and domain-interleaved randomization`
   - Commit 2: `feat(web): default candidate polling chart to primary hypotheses with kernel-smoothed trend line`
   - Commit 3: `style(web,portraits): adopt Contract P archival ivory palette (-35% beige), fix Mode Masqué cool ground, re-bake portraits & fix UI artifacts`
   - Commit 4: `ci(infra): add keyless GCP WIF CD workflow, wire NEXT_PUBLIC_CONTACT_EMAIL, and update v0.2.1 launch runbook & docs`
4. Refresh the live local preview container on `http://localhost:8088` with `french-elections-web:v0.2.1` so the user can immediately click through the finished `v0.2.1` build before launching Wave 3!

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="W2: v0.2.1 Visual Remediation, Playwright QA & Release")` and spawn **3 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`artifact-remediator`** (`workspace: "inherit"` — sequential in Phase 1):
   - Fixes every `P0`/`P1` defect from `docs/v0.2.1-visual-artifact-audit.md` across `web/src/` and `web/messages/`, scrubs all user-facing em dashes (`—`) + adds the tested corpus display normalizer in `web/src/lib/{typography,data}.ts`, removes all `"Gemini × Claude"` mentions site-wide and all AI-model `Gemini`/`Claude` mentions outside `/[locale]/methode`, confirms zero stale warm-beige tokens remain, and marks each item resolved in `docs/v0.2.1-visual-artifact-audit.md`.
2. **`playwright-qa-engineer`** (`workspace: "inherit"` — runs in Phase 3 against `french-elections-web:v0.2.1`):
   - Executes `infra/04-verify-production.sh --smoke-write` + full Playwright Desktop (`1440×900`) & Mobile (`390×844`) interactive & screenshot inspection across all routes, normal + *Mode Masqué*, quiz flow, and polling charts; reports any remaining visual glitch immediately for fix-and-retest.
3. **`release-doc-curator`** (`workspace: "inherit"` — runs in Phase 4 after all tests/QA pass):
   - Synchronizes `docs/decisions.md`, `docs/architecture.md`, `docs/changelog.md`, `README.md`, `web/README.md`, and `docs/v0.2.1-visual-artifact-audit.md`, verifies git hygiene, and prepares the final `v0.2.1` release summary ready for Wave 3 GCP launch.

Coordinator orchestrates the phase transitions, runs `next build` + `docker build`, executes the clean atomic `git commit`s, and restarts the local `http://localhost:8088` preview container on `french-elections-web:v0.2.1`.

---

## 4. Acceptance Criteria & Deliverables

- [ ] Every `P0` and `P1` artifact in `docs/v0.2.1-visual-artifact-audit.md` is fixed and verified (zero stale warm-beige hexes anywhere in `web/src/` or `data/portraits/`).
- [ ] **Zero em dashes (`—` / `\u2014`)** appear in `document.title` or `document.body.innerText` on any rendered page (FR or EN), **zero `"Gemini × Claude"` / `"Gemini x Claude"`** strings appear anywhere on the website, and **zero AI-model mentions of `Gemini` or `Claude`** appear anywhere outside `/[locale]/methode` (while preserving human author names in citations).
- [ ] All pipeline checks (`ruff`, `pytest`, `fe-pipeline validate-all`), web checks (`npm test`, `next typegen`, `tsc --noEmit`, `eslint`, `npm run build`), and IaC checks (`bash -n`, `shellcheck`, YAML parse) pass 100%.
- [ ] `french-elections-web:v0.2.1` Docker image builds cleanly and passes `infra/04-verify-production.sh --smoke-write` (zero `Set-Cookie`, CSP/HSTS, legal/SEO routes).
- [ ] Playwright Desktop + Mobile visual & interactive sweep passes with zero console errors, zero overflow, verified `#FEFDFC` / `#F8F9FA` computed backgrounds, verified randomized Core-15 → Pre-Results Checkpoint → unified Deepen stop-anytime flow, and verified primary-default smoothed polling curves.
- [ ] All project docs synchronized, clean atomic commits on `main`, `git status` clean, local `http://localhost:8088` updated to `v0.2.1`, ready for Wave 3 (`prompts/v0.2.0/08-gcp-live-staging-and-launch.md`).
