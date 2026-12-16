# `v0.2.1` Polish, UX Anti-Bias, Visual Artifact Sweep & GCP CI/CD Runbook (`french-elections`)

This directory contains **conflict-free parallel `/swarm` execution prompts** (for separate **Gemini 4 Neon Extra High** sessions) addressing all post-`v0.2.0` visual, UX, statistical-charting, and GCP CD polish items right before live cloud launch.

---

## 1. Issue Categorization & Wave Plan

```mermaid
flowchart TD
    subgraph W1["Wave 1 — Launch ALL 4 Buckets in Parallel (Zero File Overlap)"]
        B1["Bucket 1 (01): Anti-Bias Quiz Flow & Randomization\nUnified Core+Deepen UI · Pre-Results Checkpoint · Interleaved Random Order"]
        B2["Bucket 2 (02): Candidate Polling Chart Overhaul\nHypothèses principales Default · Kernel-Smoothed Trend Line"]
        B3["Bucket 3 (03): Palette (-35% Beige), Mode Masqué Fix & Artifact Audit\n#FEFDFC / #FBFAF7 / #F8F9FA · Re-bake Portraits · Full UI Artifact Scan"]
        B4["Bucket 4 (04): GCP Keyless CI/CD Pipeline (WIF)\n.github/workflows/cd.yml · infra/06-setup-github-wif.sh · Update Launch Prompt"]
    end

    W2["Wave 2 (05): Visual Artifact Remediation, Playwright QA Sweep & v0.2.1 Release\nFix every surfaced artifact · Full build/tests/screenshots · Atomic commits"]
    W3["Wave 3 (prompts/v0.2.0/08): Live GitHub + GCP europe-west9 Staging & Public Launch\n(Operator-gated cloud deployment)"]

    B1 --> W2
    B2 --> W2
    B3 --> W2
    B4 --> W2
    W2 --> W3
```

---

## 2. Frozen `v0.2.1` Cross-Bucket Contracts

### Contract P — Crisp Archival Ivory Palette (`-35%` Additional Beige Reduction + Cool *Mode Masqué*)
Computed strictly `35%` closer to `#FFFFFF` from `v0.9.1` (`#FDFCFA` / `#F9F7F3`), while eliminating the warm-beige jump in *Mode Masqué*:
- **`--paper`:** `#FDFCFA` → **`#FEFDFC`** (`rgb(254, 253, 252)`) — crisp archival off-white, zero yellow cast
- **`--paper-recessed`:** `#F9F7F3` → **`#FBFAF7`** (`rgb(251, 250, 247)`) — ultra-subtle recessed band
- **`--paper-masked`:** `#FAF8F4` → **`#F8F9FA`** (`rgb(248, 249, 250)`) — whisper-quiet *cool* archival mist when *Mode Masqué* (*Juger à l’aveugle*) is active (**zero beige/yellow shift!**)
- **Portrait Preset (`enquete` in `portraits.py`):** `paper_hex="#FEFDFC"`, `vellum_hex="#F8F9FA"` (so Guilloché blind seals match `--paper-masked` cleanly with zero beige seam!).

---

## 3. Parallel File-Ownership Matrix (Wave 1 — ZERO Overlap)

| Bucket | Prompt File | Exclusive Write Scope | Strictly Forbidden in Wave 1 |
|---|---|---|---|
| **Bucket 1** | [`01-quiz-unbiased-flow-randomization.md`](./01-quiz-unbiased-flow-randomization.md) | `web/src/components/quiz/**`, `web/tests/quiz-flow.test.ts`, `docs/v0.2.1-quiz-ux.md` | `web/src/app/globals.css`, `web/src/components/candidates/**`, `web/src/components/methode/**`, `pipeline/`, `data/`, `infra/`, `.github/`, `next build` (`web/.next`), `git commit` |
| **Bucket 2** | [`02-candidate-polling-smoothed.md`](./02-candidate-polling-smoothed.md) | `web/src/components/candidates/PollingTrendChart.tsx`, `web/src/components/candidates/copy.ts`, `web/tests/polling-chart.test.ts`, `docs/v0.2.1-polling-chart.md` | `web/src/components/quiz/**`, `web/src/app/globals.css`, `pipeline/`, `data/`, `infra/`, `.github/`, `next build` (`web/.next`), `git commit` |
| **Bucket 3** | [`03-palette-mode-masque-artifact-audit.md`](./03-palette-mode-masque-artifact-audit.md) | `web/src/app/globals.css`, `web/src/app/icon.svg`, `web/src/components/methode/{CoverageSymmetryVisualizer,CrossModelReliabilityPanel}.tsx`, `pipeline/src/french_elections/portraits.py`, `pipeline/tests/test_portraits.py`, `data/portraits/**`, `docs/v0.2.1-visual-artifact-audit.md` | `web/src/components/quiz/**`, `web/src/components/candidates/**`, `infra/`, `.github/`, `next build` (`web/.next`), `git commit` |
| **Bucket 4** | [`04-gcp-cicd-wif-pipeline.md`](./04-gcp-cicd-wif-pipeline.md) | `.github/workflows/cd.yml`, `infra/06-setup-github-wif.sh`, `infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml`, `infra/README.md`, `infra/config.env.example`, `web/Dockerfile`, `prompts/v0.2.0/08-gcp-live-staging-and-launch.md`, `docs/v0.2.1-gcp-cicd.md` | `web/src/`, `web/tests/`, `web/messages/`, `pipeline/`, `data/`, `.github/workflows/ci.yml`, `docs/changelog.md`, `git commit` |

**Parallel Safety Rules for ALL Wave 1 Sessions:**
1. **NO `npm run build` (`web/.next`) in Wave 1** — run `cd web && npx tsx --test tests/<your-test>.test.ts` and `npx tsc --noEmit` only; Wave 2 runs the full `next build` + Playwright visual sweep once all 4 buckets finish.
2. **NO `git add` or `git commit` in Wave 1** — Wave 2 cuts clean atomic commits (including the uncommitted `v0.9.1` palette docs/edits).

---

## 4. Short Initiator Prompts (Copy-Paste Into Separate Neon Extra High Sessions)

### Wave 1 — Launch All 4 Simultaneously

- **Bucket 1 — Anti-Bias Unified Quiz Flow & Randomization:**
  > `/swarm Read prompts/v0.2.1/README.md and prompts/v0.2.1/01-quiz-unbiased-flow-randomization.md, then execute Bucket 1 completely using a swarm of workers. Respect all Wave 1 file-ownership boundaries, do not run next build or git commit, and verify all quiz unit tests and tsc pass.`
- **Bucket 2 — Candidate Polling Chart (Primary Default + Smoothed Trend Line):**
  > `/swarm Read prompts/v0.2.1/README.md and prompts/v0.2.1/02-candidate-polling-smoothed.md, then execute Bucket 2 completely using a swarm of workers. Respect all Wave 1 file-ownership boundaries, do not run next build or git commit, and verify all polling-chart tests and tsc pass.`
- **Bucket 3 — Palette (`-35%` Beige), *Mode Masqué* Cool-Paper Fix, Portrait Re-Bake & Visual Artifact Audit:**
  > `/swarm Read prompts/v0.2.1/README.md and prompts/v0.2.1/03-palette-mode-masque-artifact-audit.md, then execute Bucket 3 completely using a swarm of workers. Respect all Wave 1 file-ownership boundaries, do not run next build or git commit, re-bake all 27 portraits + 26 seals cleanly, and produce a thorough docs/v0.2.1-visual-artifact-audit.md.`
- **Bucket 4 — GCP Keyless CI/CD Pipeline (WIF) & Launch Runbook Update:**
  > `/swarm Read prompts/v0.2.1/README.md and prompts/v0.2.1/04-gcp-cicd-wif-pipeline.md, then execute Bucket 4 completely using a swarm of workers. Respect all Wave 1 file-ownership boundaries, never run live mutating gcloud commands or git commit, and validate all YAML and shell scripts.`

### Wave 2 — Launch Single-Threaded After All 4 Wave 1 Buckets Finish

- **Session 5 — Visual Artifact Remediation, Editorial Copy Scrub (Zero Em Dashes / Zero “Gemini × Claude”), Playwright Visual Sweep & `v0.2.1` Release:**
  > `/swarm Read prompts/v0.2.1/README.md and prompts/v0.2.1/05-visual-qa-sweep-integration-release.md, then execute Wave 2 completely using a swarm of workers to fix every artifact flagged in docs/v0.2.1-visual-artifact-audit.md, remove all em dashes and “Gemini × Claude” mentions across the website (keeping Gemini/Claude prose only on /methode if needed), pass all pipeline + web + Playwright visual/screenshot + Docker CNIL gates, sync docs, and create clean atomic commits ready for GCP launch.`

### Wave 3 — Live Upload to GitHub & GCP `europe-west9` (Ready Right After Wave 2!)

- **GCP Live Staging & Public Launch (`prompts/v0.2.0/08-gcp-live-staging-and-launch.md`):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/08-gcp-live-staging-and-launch.md, then execute Session 8 step by step using a swarm for verification, pausing for my explicit approval before any remote push, billable GCP provisioning, WIF/CI setup, Firestore rules publish, public traffic flip, or GitHub visibility change.`
