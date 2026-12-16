# Session 7 — Wave 2 Integration, Gemini × Claude Reconciliation & `v0.2.0` Release Gate

**Wave:** Wave 2 (Run **SINGLE-THREADED** after Wave 1 Sessions 1–6 finish + after Claude Max blind scoring outputs are saved)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md)

---

## 1. Mission & Context

Integrate all six parallel Wave 1 tracks (`S1`–`S6`) cleanly, complete genuine cross-model-family **Gemini × Claude Stage-4 Blind Reconciliation** on `calibration_v2` and `batch_002` (+ parliamentary claims), generate the full **4-pillar `audit-v0.2.0` report** and **`data/exports/v0.2.0/`** open-data bundle, verify the entire stack end-to-end (Python pipeline, Next.js web app, Playwright E2E, standalone Docker + CNIL audit), synchronize all project documentation, and cut clean atomic git commits on `main`.

---

## 2. Pre-Flight Integrity Gate (CHECK FIRST!)

Before running reconciliation, verify all Wave 1 artifacts AND genuine cross-model Claude Max blind outputs exist:
1. **Wave 1 Deliverables Check:**
   - `S1`: `docs/v0.2.0-epistemology-audit.md`, `data/calibration/benchmark_claims_v2.json`, `data/processed/candidates_polling_v2.json`, `data/blind/calibration_v2/`
   - `S2`: `docs/v0.2.0-deepen-stances.md`, `data/seeds/deepen_stances_seed.json`
   - `S3`: `docs/v0.2.0-corpus-batch002.md`, `data/raw/claims_batch_002_seed.json`, `data/raw/v0.2.0_archive_urls.json`, `data/raw/v0.2.0_source_type_corrections.json`, `data/blind/batch_002/gemini_batch_002_scores.json`
   - `S4`: `docs/v0.2.0-parliamentary-records.md`, `data/processed/parliamentary_consistency.json`, `data/raw/parliamentary_claims_seed.json`
   - `S5`: `docs/v0.2.0-web-hardening.md`, updated `web/**`
   - `S6`: `docs/v0.2.0-infra-ci.md`, `.github/workflows/ci.yml`, updated `infra/**`
2. **Cross-Model Integrity Check (`D12`, `D34` — NEVER FAKE CLAUDE SCORES!):**
   - Check for Claude Max outputs in `data/blind/calibration_v2/` and `data/blind/batch_002/`.
   - **If Claude Max blind scores are NOT yet present:** Proceed with all deterministic merges (`S1`, `S2`, `S4`, `S5`, `S6`, Wayback archive updates, `web/Dockerfile` build args, schema tests), **then pause and ask the user** to run the two ready-to-paste zero-leak prompts (`data/blind/calibration_v2/claude_max_calibration_v2_prompt.md` and `data/blind/batch_002/claude_max_batch_002_master_prompt.md`) in Claude Max before finalizing Stage-4 reconciliation and `v0.2.0` release tagging. **Never fabricate or proxy Claude scores with Gemini.**

---

## 3. Integration Sequence

1. **Promote & Materialize Canonical Data Assets:**
   - Re-run `cd pipeline && uv run fe-pipeline polls aggregate` against `data/raw/polls_2027_seed.json` to regenerate canonical `data/processed/polls.json` and `data/processed/candidates_polling.json` (`12` declared active contenders, `hollande` cleanly non-qualified/alt-hypothesis), then remove temporary `data/processed/candidates_polling_v2.json`.
   - Promote `data/calibration/benchmark_claims_v2.json` → `data/calibration/benchmark_claims.json` (preserving v1 rationale history in docs), and remove the temporary `_v2` file.
   - Integrate `data/seeds/deepen_stances_seed.json` with `data/seeds/candidate_stances_seed.json` (either merging cleanly into `candidate_stances_seed.json` while ensuring both `pipeline/` `validate-all` and `web/src/lib/schemas.ts` `CandidateStancesSeedFileSchema` validate all `40` quiz items, OR loading both files seamlessly in `pipeline/` & `web/src/lib/data.ts` — choose the cleanest single-source-of-truth contract and update both Python & TS schemas in lockstep!).
   - Verify `selectNextDeepenItem` now yields positive variance (`>= 0.15`) across all `25` `deepen_pool` items and that answering deepen items actively updates L1 candidate alignment %!
2. **Apply Provenance Updates & Execute Stage-4 Blind Reconciliation + Stage-5 Relink:**
   - Apply verified `data/raw/v0.2.0_archive_urls.json` snapshots and `data/raw/v0.2.0_source_type_corrections.json` (`D15` fixes) cleanly to existing `data/processed/claims.json` records (recording `revisions[]` where provenance changed per `D16`).
   - Run live `CitationGate` on Claude Max’s blind Batch 002 scores (just like Batch 001), compute pre-reconciliation Krippendorff’s α (`interval` & `ordinal`) and escalation rate, execute Stage-4 blind adjudication on any escalated pairs (`|ΔS| > 15` or consensus mismatch), and run `fe-pipeline blind relink` to merge Batch 002 (+ parliamentary claims if included in blind batch) into `data/processed/claims.json` (`~95–115+` verified claims, `0` normative scored, `0` identity leaks, `0` FR typography issues).
3. **Run Full 4-Pillar `audit-v0.2.0` & Publish `data/exports/v0.2.0/`:**
   - Run `fe-pipeline audit run` using the reconciled corpus (`12` declared active contenders, documenting `riner` partial-program policy transparently), full Gemini × Claude Calibration Benchmark v2, Counterfactual Framing v2 (after Stage-1 neutralization), and Krippendorff’s α.
   - Inspect all 4 pillars honestly (**never massage results**); confirm `overall_passed` status and document any real empirical outlier candidly.
   - Generate `data/exports/v0.2.0/` (`fe-pipeline export bundle --out-dir ../data/exports/v0.2.0 ...`), verify `verify_bundle_manifest()` == `0` mismatches, and mirror `data/exports/v0.2.0/audit_report.json` verbatim to `data/exports/latest/audit_report.json`.
4. **Apply `web/Dockerfile` Build Args & Run Full-Stack Verification:**
   - Apply the `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` build-arg lines documented in `docs/v0.2.0-infra-ci.md` to `web/Dockerfile` (and verify `.dockerignore` excludes `prompts/`, `data/blind/`, `data/cache/`, `infra/`).
   - **Pipeline Gates:** `cd pipeline && uv run fe-pipeline validate-all && uv run pytest -q && uv run ruff check src tests`
   - **Web Gates:** `cd web && npm test && npx tsc --noEmit && npm run lint && npm run build`
   - **Playwright E2E (`1440×900` & `390×844`, `/fr` & `/en`):** Verify live `v0.2.0` Veracity % across all declared contenders, YouTube click-to-load `youtube-nocookie.com` facades on video claims, Wayback archive links, live `ParliamentaryRecordPanel` consistency matrices on `lepen`/`attal`/`retailleau`/`glucksmann`, `riner` partial-coverage caveat, `40`-item Deepen Precision quiz updating BOTH `(X, Y)` AND candidate L1 alignment %, `/fr/mentions-legales`, `/en/mentions-legales`, `/robots.txt`, `/sitemap.xml`, live 4-pillar `audit-v0.2.0` on `/[locale]/methode`, `0` console/page/HTTP/overflow errors, `0` *Mode Masqué* leaks, `0` `Set-Cookie` headers.
   - **Standalone Docker & CNIL Gate:**
     ```bash
     docker build -f web/Dockerfile -t french-elections-web:v0.2.0 .
     docker run --rm -d --name fe-v020 -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:v0.2.0
     infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
     docker stop fe-v020
     ```
     Also assert `data/blind`, `data/cache`, `infra`, and `prompts` do NOT exist inside the container image.
5. **Documentation Sync & Clean Atomic Git Commits:**
   - Synchronize `README.md`, `docs/changelog.md` (`[0.9.0]` / `v0.2.0` release entry), `docs/decisions.md` (annotate any clarified `D05`/`D17`/`D30` implementation details), `docs/architecture.md`, `data/README.md`, `web/README.md`, and `pipeline/README.md`.
   - Group changes into clean, logical atomic commits (e.g., `fix(pipeline): ...`, `data(stances): ...`, `data(corpus): ...`, `feat(parliament): ...`, `feat(web): ...`, `ci(infra): ...`, `chore(release): publish v0.2.0 open-data bundle and audit report`), verifying `git status` is spotless and zero ignored/blind/secret files are staged.

---

## 4. Recommended `/swarm` Topology

Call `swarm(action="title", title="S7: Wave 2 Integration, Reconciliation & v0.2.0 Release")` and spawn **4 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`data-reconciliation-eng`** (`workspace: "inherit"` — runs pipeline merges, Stage-4 blind reconciliation, Stage-5 relink, `audit-v0.2.0`, and `data/exports/v0.2.0/` generation).
2. **`web-integration-eng`** (`workspace: "share"` — aligns `CandidateStancesSeedFileSchema` / `data.ts` with merged 40-item stances, applies `web/Dockerfile` build args, fixes any contract mismatches surfaced against live `parliamentary_consistency.json` or `benchmark_claims.json` v2).
3. **`e2e-docker-verifier`** (`workspace: "inherit"` — executes full `pipeline/` gates, `web/` gates, Playwright headless Chromium E2E suite across desktop + mobile, and standalone Docker + `04-verify-production.sh --smoke-write` audit).
4. **`docs-release-editor`** (`workspace: "share"` — consolidates `docs/v0.2.0-*.md` summaries into `README.md`, `docs/changelog.md`, `docs/architecture.md`, `data/README.md`, `web/README.md`, and `pipeline/README.md` with exact verified counts and *Imprimerie nationale* French typography).

---

## 5. Acceptance Criteria & Definition of Done

- [ ] `fe-pipeline validate-all` PASS (all gates), `pytest` 0 failures, `ruff` 0 errors.
- [ ] All `40/40` quiz items (`15` Core + `25` Deepen) hydrated with verified candidate stances (`variance ≥ 0.15`); Deepen Precision live-updates candidate L1 rankings.
- [ ] `data/processed/claims.json` hydrated with Batch 001 + Batch 002 reconciled claims, YouTube timestamped claims (`≥ 12`), parliamentary consistency dataset (`parliamentary_consistency.json`), and Wayback `archive_url` snapshots.
- [ ] `data/exports/v0.2.0/` (`manifest.json` 0 mismatches) and `data/exports/latest/audit_report.json` published with all 4 audit pillars live.
- [ ] `web/` passes `npm test`, `tsc --noEmit`, `eslint`, `next build`, Playwright E2E (`0` errors, `0` *Mode Masqué* leaks), and standalone Docker `infra/04-verify-production.sh --smoke-write` (`0` `Set-Cookie`, CSP/HSTS/legal/SEO verified).
- [ ] All docs synchronized; clean atomic commits on `main`; `git status` clean; zero `data/blind/` or secrets tracked.
