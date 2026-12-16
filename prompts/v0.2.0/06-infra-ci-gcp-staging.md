# Session 6 — GitHub Actions CI, GCP `europe-west9` IaC Fixes, Private Staging & Monitoring Readiness

**Wave:** Wave 1 (Parallel — Safe alongside Sessions 1, 2, 3, 4, 5)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md) (Contract D)

---

## 1. Mission & Context

Fix every CI/CD and GCP `europe-west9` infrastructure gap identified in our critical review so deploying to private staging and later promoting to public production works cleanly on the first run with zero surprises:

1. **Automated GitHub Actions CI (`.github/workflows/ci.yml`):**
   - Runs on every `push` and `pull_request` across three parallel jobs:
     - **`pipeline-check`**: Python `3.12` + `uv`, `ruff check src tests`, `pytest -q`, and `fe-pipeline validate-all`.
     - **`web-check`**: Node `22`, `npm ci --legacy-peer-deps`, `npm test`, `npx tsc --noEmit`, `npm run lint`, and `npm run build`.
     - **`hygiene-check`**: Verifies zero tracked files under `data/blind/`, `data/cache/`, or `infra/config.env`, runs `bash -n` (and `shellcheck` if available) on `infra/*.sh`, and verifies zero `vertexaisearch` URLs or leaked credentials across `data/` and `web/`.
2. **Fix Cloud Build IAM & Add Optional Budget Alert / Uptime Check in `infra/01-bootstrap-gcp.sh`:**
   - Grant the Cloud Build build service account (`${PROJECT_NUMBER}-compute@developer.gserviceaccount.com` on post-2024 GCP projects AND `${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com` when present) least-privilege build roles (`roles/artifactregistry.writer`, `roles/logging.logWriter`, `roles/storage.objectAdmin` for Cloud Build source staging) so `gcloud builds submit` in `02-deploy-cloud-run.sh` succeeds reliably on brand-new GCP projects.
   - Add an idempotent, optional **GCP Billing Budget Alert** step (enabled when `BUDGET_ALERT_AMOUNT` & `GCP_BILLING_ACCOUNT` are set in `config.env`, defaulting to `20` EUR/USD at 50% / 90% / 100% thresholds) and document a lightweight Cloud Monitoring `/api/health` uptime check command (or optional `infra/05-setup-monitoring.sh` script).
   - Enable `billingbudgets.googleapis.com` and `monitoring.googleapis.com` only when those optional flags are enabled (keeping bootstrap lean and idempotent).
3. **Upgrade `infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml` & `infra/config.env.example` (`Contract D`):**
   - Add **`--private` / `--public`** access flag to `02-deploy-cloud-run.sh` (e.g., `--private` deploys with `--no-allow-unauthenticated` for pre-launch IAM-authenticated staging; `--public` deploys with `--allow-unauthenticated`; add `--service-name <name>` override so staging & prod can coexist cleanly!).
   - Support passing public build-time env vars into Docker/Cloud Build (`NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL` derived cleanly from `EXPORT_BUCKET` when `EXPORT_BUCKET_PUBLIC_READ=true`, and `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` strictly when `RECAPTCHA_ENTERPRISE_ENABLED=true`) via `--build-arg` in `infra/cloudbuild.yaml` and `02-deploy-cloud-run.sh` (documenting the matching `ARG` lines needed in `web/Dockerfile` for Wave 2 integration so we do NOT touch `web/Dockerfile` in Wave 1!).
   - Ensure `RECAPTCHA_ENTERPRISE_ENABLED=true` explicitly validates BOTH `RECAPTCHA_SITE_KEY` and build-time propagation so operators can never deploy a mismatched server/client config.
4. **Upgrade `infra/03-publish-exports.sh` (Audit-Gate Safeguard):**
   - Before uploading with `--update-latest`, inspect `data/exports/<version>/audit_report.json` (if present): if `overall_passed` is `false`, abort with a clear warning unless the operator explicitly passes `--allow-unpassed-audit` (preventing accidental publication of an unpassed pilot audit as `latest/`!).
5. **Upgrade `infra/04-verify-production.sh` (`Contract D` + Private Staging Support):**
   - Add `--auth-bearer <token>` (or `--gcloud-identity-token`) flag so the exact same verification script can audit a **private** Cloud Run staging URL (`--no-allow-unauthenticated`) using `Authorization: Bearer ...`!
   - Extend route & header checks to verify:
     - `GET /fr/mentions-legales`, `GET /en/mentions-legales`, `GET /robots.txt`, `GET /sitemap.xml` (HTTP 200, zero `Set-Cookie`)
     - `Content-Security-Policy` and `Strict-Transport-Security` security headers (configurable via `--strict-v02` or active by default with clear output)
     - Verify unknown candidate slug / unknown quiz item ID rejected with HTTP `400` on `POST /api/quiz/stats`.
6. **Synchronize `infra/README.md` & Author `docs/v0.2.0-infra-ci.md`:**
   - Update `infra/README.md` to document `--private` staging, `--gcloud-identity-token` verification, Cloud Build IAM provisioning, budget alerts, uptime checks, audit-gate safeguard, and `Contract D` build args.

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `.github/**` (**NEW**)
  - `infra/**` (`01-bootstrap-gcp.sh`, `02-deploy-cloud-run.sh`, `03-publish-exports.sh`, `04-verify-production.sh`, optional `05-setup-monitoring.sh`, `cloudbuild.yaml`, `config.env.example`, `README.md`)
  - `docs/v0.2.0-infra-ci.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** touch `web/**` (including `web/Dockerfile` — document the 3-line `ARG`/`ENV` snippet for `web/Dockerfile` clearly in `docs/v0.2.0-infra-ci.md` so Wave 2 applies it cleanly without colliding with Session 5!), `pipeline/`, `data/`, or `docs/changelog.md`.
  - Do **NOT** execute any live `gcloud` mutating commands against real cloud projects during Wave 1 (local static & dry-run verification only!).
  - Do **NOT** run `git add` or `git commit`.

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="S6: GitHub Actions CI & GCP europe-west9 IaC Hardening")` and spawn **4 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`github-ci-eng`** (`workspace: "share"`):
   - Creates `.github/workflows/ci.yml` covering `pipeline-check`, `web-check`, and `hygiene-check` (including zero-`data/blind` guard, `bash -n`, and zero-`vertexaisearch` check), using pinned GitHub Actions versions and concurrency cancellation.
2. **`gcp-iac-hardening-eng`** (`workspace: "share"`):
   - Updates `infra/config.env.example`, `infra/cloudbuild.yaml`, `infra/01-bootstrap-gcp.sh` (Cloud Build SA IAM + optional budget alert), `infra/02-deploy-cloud-run.sh` (`--private`/`--public`, `--service-name`, `NEXT_PUBLIC_*` build args), and optional `infra/05-setup-monitoring.sh` (idempotent `/api/health` uptime check + alert policy).
3. **`verify-publish-eng`** (`workspace: "share"`):
   - Updates `infra/03-publish-exports.sh` (audit `overall_passed` gate + `--allow-unpassed-audit`) and `infra/04-verify-production.sh` (`--gcloud-identity-token` / `--auth-bearer`, `/mentions-legales`, `/robots.txt`, `/sitemap.xml`, CSP + HSTS, allowlist rejection check).
4. **`infra-qa-verifier`** (`workspace: "inherit"`, runs after workers 1–3 merge):
   - Runs `bash -n infra/*.sh`, `shellcheck infra/*.sh` (if installed), Python YAML validation on `.github/workflows/ci.yml` and `infra/cloudbuild.yaml`, verifies `--help` exit `0` on every `infra/*.sh` script, verifies `03-publish-exports.sh` properly rejects unpassed `v0.1.0 --update-latest` in dry-check without `--allow-unpassed-audit`, updates `infra/README.md`, and writes `docs/v0.2.0-infra-ci.md` (including the exact `web/Dockerfile` build-arg patch for Wave 2).

Every worker brief MUST preserve `CLOUDSDK_METRICS_ENVIRONMENT` attribution (`datacloud.antigravity`), strict `set -euo pipefail` idempotency, zero hardcoded project IDs/secrets, and thorough documentation updates.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `.github/workflows/ci.yml` created and YAML-validated with `pipeline-check`, `web-check`, and `hygiene-check` jobs.
- [ ] `infra/01-bootstrap-gcp.sh` grants Cloud Build SA Artifact Registry / Logging / Staging Storage roles and supports optional billing budget alerts cleanly.
- [ ] `infra/02-deploy-cloud-run.sh` & `infra/cloudbuild.yaml` support `--private`/`--public`, `--service-name`, and `Contract D` `NEXT_PUBLIC_*` build args cleanly.
- [ ] `infra/03-publish-exports.sh` enforces the `overall_passed` audit gate before `--update-latest`.
- [ ] `infra/04-verify-production.sh` supports `--gcloud-identity-token` / `--auth-bearer` and checks `/fr/mentions-legales`, `/en/mentions-legales`, `/robots.txt`, `/sitemap.xml`, CSP, and HSTS.
- [ ] All `infra/*.sh` pass `bash -n` and `--help`; `infra/README.md` & `docs/v0.2.0-infra-ci.md` updated; zero edits outside owned paths; zero `git commit` calls.
