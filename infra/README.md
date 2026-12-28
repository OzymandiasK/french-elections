# Infrastructure, CI/CD & Production Deployment Runbook (`europe-west9` Paris)

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Target Region:** `europe-west9` (Paris, France — strict EU data residency & low latency)  
**Release Target:** `v0.2.1` Production-Hardened CI, Keyless WIF CD & IaC (Contract D aligned; static, dry-run, ShellCheck, YAML, and mocked E2E verified; live GCP provisioning executed in Wave 3)  
**Related Docs:** [`docs/v0.2.1-gcp-cicd.md`](../docs/v0.2.1-gcp-cicd.md), [`docs/v0.2.0-infra-ci.md`](../docs/v0.2.0-infra-ci.md), [`docs/decisions.md`](../docs/decisions.md) (`D03`, `D30`, `D33`, `D36`), [`docs/architecture.md`](../docs/architecture.md)

---

## 1. Architecture & EU Data Residency (`europe-west9`)

All production compute, container images, quiz counter shards, and versioned open-data exports reside exclusively in **`europe-west9` (Paris, France)**, guarded upstream by automated GitHub Actions CI and downstream by optional GCP Billing Budget and Cloud Monitoring uptime guardrails:

```mermaid
flowchart LR
    GH["GitHub Actions CI\n(.github/workflows/ci.yml)\npipeline-check · web-check · hygiene-check"] -.->|"PR & push quality gates"| REPO["Repository\n(french-elections)"]
    CB["Cloud Build (europe-west9)\ninfra/cloudbuild.yaml\nContract D NEXT_PUBLIC_* args"] -->|"Push image\n(Compute / Legacy CB SA)"| AR["Artifact Registry (europe-west9)\nfrench-elections/web\n(keep 5 recent versions)"]
    USER["Visitor Browser\n(Zero Cookies)"] -->|HTTPS| CR["Cloud Run (europe-west9)\nfrench-elections-web[-staging]\nNext.js 15 Standalone · Non-root :8080"]
    AR -->|"Image pull"| CR
    CR <-->|"IAM roles/datastore.user\n10-shard atomic batches + 45s cache"| FS["Firestore Native (europe-west9)\nstats/global_summary/shards/{0..9}\nstats/question_histograms/shards/{0..9}"]
    USER -.->|"Direct client access DENIED\n(infra/firestore.rules)"| FS
    USER -->|"Versioned CSV / JSON / Parquet / BibTeX"| GCS["Cloud Storage (europe-west9)\nVersioned Open-Data Export Bucket"]
    MON["Cloud Monitoring (Optional)\ninfra/05-setup-monitoring.sh\n5m HTTPS /api/health + Alert Policy"] -.->|"GET /api/health"| CR
```

### Provisioned Resource Inventory

| Resource | Name / Default | Region | Security & Hygiene |
|---|---|---|---|
| **GitHub Actions CI** | `.github/workflows/ci.yml` | GitHub (`ubuntu-latest`) | Least-privilege `contents: read`, concurrency cancellation, pinned actions (`@v4`/`@v5`), parallel `pipeline-check`, `web-check`, and `hygiene-check` |
| **GitHub Actions CD (Keyless WIF)** | `.github/workflows/cd.yml` + `french-elections-cd-sa` | GitHub OIDC → `europe-west9` | Zero long-lived JSON keys (`google-github-actions/auth@v2`), repository-locked WIF OIDC (`assertion.repository == '<OWNER>/<REPO>'`), `id-token: write` only on deploy jobs, non-cancelling concurrency, `staging` → approval-gated `production` promotion |
| **Cloud Run Service** | `french-elections-web` (or `--service-name` override, e.g. `french-elections-web-staging`) | `europe-west9` | Non-root container (`nextjs:nodejs`), `1 vCPU`, `512 MiB`, `--cpu-throttling`, `min=0`, `max=10`, `concurrency=80`, `--private` (`--no-allow-unauthenticated`) or `--public` (`--allow-unauthenticated`), CSP + HSTS + zero `Set-Cookie` |
| **Runtime Service Account** | `french-elections-web-sa` | Project IAM | Least-privilege: ONLY `roles/datastore.user` (`+ roles/recaptchaenterprise.agent` strictly if opt-in reCAPTCHA is enabled) |
| **Cloud Build IAM** | `${PROJECT_NUMBER}-compute@developer.gserviceaccount.com` (+ legacy `${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com` if present) | Project IAM | Least-privilege build roles: `roles/artifactregistry.writer`, `roles/logging.logWriter`, `roles/storage.objectAdmin` |
| **Artifact Registry** | `french-elections` (Docker) | `europe-west9` | Automated cleanup policy retaining the 5 most recent image versions |
| **Firestore Native** | `(default)` | `europe-west9` | `infra/firestore.rules` unconditionally denies all direct client reads/writes (`allow read, write: if false;`) |
| **Cloud Storage Bucket** | `${EXPORT_BUCKET}` | `europe-west9` | Uniform bucket-level access, object versioning, lifecycle keeping 3 noncurrent versions, `GET`/`HEAD` CORS, configurable public read |
| **Container Build** | `web/Dockerfile` + `infra/cloudbuild.yaml` | `europe-west9` | Repo-root context; propagates Contract D `NEXT_PUBLIC_*` build args; `.dockerignore` strips `data/blind/`, `data/cache/`, `pipeline/`, `mockups/`, `.env*`, and `infra/config.env` |
| **Billing Budget Alert (Optional)** | `french-elections-monthly-budget` | Cloud Billing | Scoped to `projects/${PROJECT_NUMBER}` when `BUDGET_ALERT_AMOUNT` & `GCP_BILLING_ACCOUNT` are set; 50% / 90% / 100% monthly thresholds |
| **Cloud Monitoring (Optional)** | `${SERVICE_NAME} HTTPS /api/health` | Global probes → `europe-west9` | 5-minute HTTPS SSL + `2xx` + JSONPath `$.status == "ok"` uptime check; optional email channel & multi-region alert policy (`>1` probe region failing for `300s`) |

---

## 2. Automated GitHub Actions CI (`.github/workflows/ci.yml`)

Every `push` and `pull_request` triggers three independent, parallel verification jobs (`permissions: { contents: read }`, concurrency group `${{ github.workflow }}-${{ github.event.pull_request.number || github.ref }}` with `cancel-in-progress: true`):

1. **`pipeline-check` (`ubuntu-latest`, Python 3.12 + `uv`)**:
   - `uv sync --locked --group dev` (cached on `pipeline/uv.lock` and `pipeline/pyproject.toml`)
   - `uv run ruff check src tests`
   - `uv run pytest -q`
   - `uv run fe-pipeline validate-all`
2. **`web-check` (`ubuntu-latest`, Node 22, `QUIZ_STATS_BACKEND=memory`, `NEXT_TELEMETRY_DISABLED=1`)**:
   - `npm ci --legacy-peer-deps` (cached on `web/package-lock.json`)
   - `npm test`
   - `npx next typegen` (restores gitignored `web/next-env.d.ts` and `.next/types/` on clean checkouts before `tsc`)
   - `npx tsc --noEmit`
   - `npm run lint`
   - `npm run build` (runs `prebuild` portrait sync + standalone Next.js production build offline)
3. **`hygiene-check` (`ubuntu-latest`, `bash`)**:
   - Enforces zero git-tracked files under `data/blind/`, `data/cache/`, `infra/config.env`, or `.env*` (excluding `*.example` / `*.sample`).
   - Runs `bash -n infra/*.sh` and `shellcheck -S warning infra/*.sh` (pre-installed on `ubuntu-latest`).
   - Verifies zero `vertexaisearch` grounding redirect URLs across git-tracked text files in `data/` and `web/`.
   - Scans git-tracked files in `data/` and `web/` for forbidden key filenames (`.pem`, `.key`, `.p12`, `.pfx`, `.jks`, `*service*account*.json`) and leaked credentials/tokens (never printing matched secret values).

> **First-Push Note (Wave 2):** Three Phase 1 files under `data/blind/` were committed before `.gitignore` excluded `data/blind/`. Remove them from the Git index with `git rm --cached` before pushing to GitHub so `hygiene-check` passes cleanly — see [`docs/v0.2.0-infra-ci.md`](../docs/v0.2.0-infra-ci.md#5-wave-2-session-7-integration-handoff) for the exact command.

---

## 3. Keyless GitHub Actions CD (`infra/06-setup-github-wif.sh` + `.github/workflows/cd.yml`)

Continuous Deployment to `europe-west9` uses **strictly keyless GitHub OIDC → GCP Workload Identity Federation (WIF)** with **zero long-lived GCP service-account JSON keys**. See [`docs/v0.2.1-gcp-cicd.md`](../docs/v0.2.1-gcp-cicd.md) for the full IAM matrix and architecture diagram.

### 3.1 One-Time WIF Bootstrap (`infra/06-setup-github-wif.sh`)

After running `infra/01-bootstrap-gcp.sh` and setting `GITHUB_REPO="<OWNER>/<REPO>"` in `infra/config.env` (or passing `--github-repo`), preview and apply the idempotent WIF setup:

```bash
# Preview every planned gcloud IAM / WIF command offline (zero cloud mutations):
infra/06-setup-github-wif.sh --github-repo "<OWNER>/<REPO>" --dry-run

# Provision Workload Identity Pool, repo-locked OIDC Provider, and deployer SA:
infra/06-setup-github-wif.sh --github-repo "<OWNER>/<REPO>"
```

**Security guarantees enforced by `06-setup-github-wif.sh`:**
- Rejects wildcard or malformed repository identifiers (strict `^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$` validation).
- Locks the GitHub OIDC provider attribute condition strictly to `assertion.repository == '<OWNER>/<REPO>'`.
- Creates least-privilege deployer SA `french-elections-cd-sa` (override via `--deployer-sa`) and scopes `roles/iam.serviceAccountUser` **strictly to the Cloud Run runtime SA** (`french-elections-web-sa@...`) **and the regional Cloud Build execution SA** (`${PROJECT_NUMBER}-compute@developer.gserviceaccount.com`, when present) — never project-wide.
- Prints exact copy-paste `gh secret set` and `gh variable set` commands at completion.

### 3.2 GitHub Environments, Secrets & Variables

Configure two GitHub Environments in **Settings → Environments**:
1. **`staging`** — Private IAM-authenticated Cloud Run (`french-elections-web-staging`, `--private`).
2. **`production`** — Public Cloud Run (`french-elections-web`, `--public`), protected with **Required Reviewers** so every release pauses for explicit human approval before touching public traffic.

| Kind | Name | Purpose |
|---|---|---|
| Secret | `GCP_WIF_PROVIDER` | Full Workload Identity Provider resource path printed by `06-setup-github-wif.sh` |
| Secret | `GCP_DEPLOYER_SA` | Deployer SA email (`french-elections-cd-sa@<project>.iam.gserviceaccount.com`) |
| Variable | `GCP_PROJECT_ID` | Target GCP project ID |
| Variable | `GCP_REGION` | Target region (default `europe-west9`) |
| Variable | `EXPORT_BUCKET` | GCS open-data export bucket name |
| Variable | `NEXT_PUBLIC_SITE_URL` | Canonical public origin (Contract D) |
| Variable | `NEXT_PUBLIC_EXPORT_BASE_URL` | Optional explicit open-data base URL (auto-derived from `EXPORT_BUCKET` if blank) |
| Variable | `NEXT_PUBLIC_CONTACT_EMAIL` | Optional LCEN *Mentions légales* contact email (Contract D) |
| Variable | `RECAPTCHA_ENTERPRISE_ENABLED` | Optional (`false` by default per `D30`) |
| Variable | `RECAPTCHA_SITE_KEY` | Optional (strictly required only when `RECAPTCHA_ENTERPRISE_ENABLED=true`) |

### 3.3 Tag-Driven Promotion vs. Manual `workflow_dispatch`

`.github/workflows/cd.yml` enforces top-level `permissions: { contents: read }`, grants `id-token: write` **strictly on deploy jobs**, uses a non-cancelling concurrency group (`cd-${{ inputs.environment || 'release' }}`, `cancel-in-progress: false`), writes an ephemeral mode-`0600` config strictly inside `$RUNNER_TEMP/config.env` (never inside the repo workspace), and runs strictly read-only `infra/04-verify-production.sh` (never `--smoke-write` against production):

- **Tag-Driven Release (`git tag v0.2.1 && git push origin v0.2.1`):**
  1. `preflight` — Runs repo hygiene/secret/no-`vertexaisearch` guards, `infra/*.sh` syntax + ShellCheck, `fe-pipeline validate-all`, web `npm test`, and `npx tsc --noEmit`.
  2. `deploy-staging` (Environment `staging`) — Builds & deploys `french-elections-web-staging` (`--private`) tagged `v0.2.1`, then verifies it read-only via `infra/04-verify-production.sh "$STAGING_URL" --gcloud-identity-token`.
  3. `deploy-production` (Environment `production`, paused on **Required Reviewers**) — Promotes the **exact verified staging image** to `french-elections-web` (`--public --skip-build --tag v0.2.1`) without rebuilding, runs read-only `infra/04-verify-production.sh "$PROD_URL"`, and writes the deployment summary + one-line rollback command to `$GITHUB_STEP_SUMMARY`.
- **Manual `workflow_dispatch` (Actions → *CD (GCP europe-west9)* → *Run workflow*):**
  - `environment`: `staging` (default) or `production`.
  - `promote_image_tag`: Optional existing Artifact Registry tag to deploy directly via `--skip-build --tag <tag>`.
  - `publish_exports` (`false` by default) + `export_version` (default `v0.2.0`) + `update_latest_exports` (`false`) + `allow_unpassed_audit` (`false`, explicit operator opt-in only) — Optionally invokes `infra/03-publish-exports.sh` during `deploy-production`.

### 3.4 CD Rollback

Every `deploy-production` run prints a ready-to-paste instant traffic rollback command in `$GITHUB_STEP_SUMMARY`:

```bash
gcloud run services update-traffic french-elections-web \
  --project="<GCP_PROJECT_ID>" \
  --region="europe-west9" \
  --to-revisions="<previous-revision-name>=100"
```

Alternatively, re-deploy any prior known-good Artifact Registry image tag via **Actions → CD (GCP europe-west9) → Run workflow** with `environment=production` and `promote_image_tag=<known-good-tag>`.

---

## 4. Lean Serverless Cost Envelope (`~$0–$15/mo` Typical)

Configured for **scale-to-zero** at idle while absorbing live presidential TV-debate traffic spikes cleanly (`10 instances × 80 concurrent requests = 800 concurrent requests`):

| Workload Profile | Cloud Run (`1 vCPU / 512 MiB`, `min=0`) | Firestore Native (`10` shards + `45s` cache) | Artifact Registry + Cloud Storage | Estimated Monthly Total |
|---|---|---|---|---|
| **Idle / Low Traffic** (~1k visits/mo, ~100 quizzes/mo) | `$0` (within Cloud Run free tier: 2M requests, 180k vCPU-s, 360k GiB-s) | `$0` (within Firestore free tier: 50k reads/day, 20k writes/day) | `< $0.50` (5 pruned images + small export bundles) | **`~$0–$1/mo`** |
| **Steady Campaign Traffic** (~50k visits/mo, ~5k quizzes/mo) | `~$1–$4/mo` (most pages are static SSG + long-lived `/portraits/` cache) | `~$0.10/mo` (2 writes/quiz + 20 shard reads per 45s cache window) | `~$0.50–$1/mo` | **`~$2–$6/mo`** |
| **Viral TV-Debate Spike** (100k visits / 15k quiz completions in 24h) | `~$5–$10/mo` (`max-instances=10` caps spend deterministically) | `~$0.50/mo` (`30k` shard writes + `~38k` cached shard reads across 10 instances) | `~$1–$2/mo` (egress on open-data exports) | **`~$7–$15/mo`** |

> **Cost Guardrails:**
> - `--max-instances=10` on Cloud Run acts as a hard ceiling against runaway compute billing during bot floods or sudden virality.
> - The `45s` server-side shard-merge read cache (`QUIZ_STATS_CACHE_TTL_MS=45000`) bounds Firestore reads to at most `20 docs / 45s` per active instance regardless of page-view volume.
> - Set `BUDGET_ALERT_AMOUNT="20"` and `GCP_BILLING_ACCOUNT="<id>"` in `infra/config.env` to provision a monthly GCP Billing Budget alert at **50% / 90% / 100%** spend thresholds during `infra/01-bootstrap-gcp.sh`.

---

## 5. Prerequisites

1. Authenticated `gcloud` CLI (`gcloud auth login`) with permissions to enable APIs, manage IAM, Artifact Registry, Firestore, Cloud Storage, Cloud Build, Cloud Run, and (optionally) Cloud Billing Budgets / Cloud Monitoring on your target project.
2. An existing GCP project with billing linked (or `GCP_BILLING_ACCOUNT` specified in `infra/config.env`).
3. `python3` and `curl` (used by `03-publish-exports.sh` audit gate and `04-verify-production.sh`).
4. Optional: `docker` (for local container verification or `--build-mode docker`), `firebase` CLI (optional for automated Firestore rules deployment), `gh` CLI (optional for applying the GitHub Actions WIF secrets/variables printed by `06-setup-github-wif.sh`).

All six `infra/0*.sh` scripts enforce `set -euo pipefail`, preserve `CLOUDSDK_METRICS_ENVIRONMENT="datacloud.antigravity"`, contain zero hardcoded project IDs or secrets, and support `-h` / `--help` (exit `0`).

---

## 6. Step-by-Step Deployment Procedure

### Step 0 — Create Local Operator Config (`infra/config.env`)

```bash
cp infra/config.env.example infra/config.env
# Edit infra/config.env and set at minimum:
#   GCP_PROJECT_ID="your-gcp-project-id"
#   EXPORT_BUCKET="french-elections-exports-your-unique-suffix"
# Optional Contract D, WIF CD & guardrails:
#   NEXT_PUBLIC_SITE_URL="https://france2027-baslesmasques.fr"
#   NEXT_PUBLIC_EXPORT_BASE_URL=""          # auto-derived from EXPORT_BUCKET when EXPORT_BUCKET_PUBLIC_READ="true"
#   NEXT_PUBLIC_CONTACT_EMAIL=""            # optional LCEN Mentions légales contact address
#   GITHUB_REPO="owner/french-elections"    # required only for infra/06-setup-github-wif.sh
#   GCP_BILLING_ACCOUNT="XXXXXX-XXXXXX-XXXXXX"
#   BUDGET_ALERT_AMOUNT="20"                # enables 50% / 90% / 100% monthly budget alert
#   BUDGET_ALERT_CURRENCY="EUR"
#   MONITORING_ENABLED="true"               # enables monitoring.googleapis.com in step 1
#   MONITORING_NOTIFICATION_EMAIL="ops@example.org"
```

`infra/config.env` is listed in `.gitignore`, `.dockerignore`, and CI `hygiene-check` — it is never committed or bundled into container images.

### Step 1 — Bootstrap GCP Infrastructure (Idempotent)

```bash
infra/01-bootstrap-gcp.sh
```

Safe to re-run at any time (`--config <path>` supported). Executes 7 idempotent phases:
1. Verifies `GCP_PROJECT_ID`, resolves `PROJECT_NUMBER`, and links `GCP_BILLING_ACCOUNT` if not already linked.
2. Enables core GCP APIs (`run`, `artifactregistry`, `firestore`, `storage`, `cloudbuild`, `iam`), plus optional APIs ONLY when configured (`recaptchaenterprise.googleapis.com` when `RECAPTCHA_ENTERPRISE_ENABLED="true"`, `billingbudgets.googleapis.com` when `BUDGET_ALERT_AMOUNT` + `GCP_BILLING_ACCOUNT` are set, `monitoring.googleapis.com` when `MONITORING_ENABLED="true"`).
3. Provisions least-privilege runtime SA `french-elections-web-sa` (`roles/datastore.user`, plus `roles/recaptchaenterprise.agent` if enabled) **and grants least-privilege Cloud Build build SA roles** (`roles/artifactregistry.writer`, `roles/logging.logWriter`, `roles/storage.objectAdmin`) to:
   - `${PROJECT_NUMBER}-compute@developer.gserviceaccount.com` (post-2024 GCP default Compute Engine SA used by Cloud Build), and
   - `${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com` (legacy Cloud Build SA when present; cleanly skipped if absent on brand-new projects without swallowing real IAM errors).
4. Creates/reconciles the `europe-west9` Artifact Registry Docker repo with a 5-version cleanup policy.
5. Initializes Firestore Native in `europe-west9` (skips cleanly if already present).
6. Creates/reconciles the `europe-west9` versioned GCS open-data export bucket (uniform access, CORS, 3-version lifecycle, configurable public read).
7. Optionally provisions an idempotent monthly **GCP Billing Budget Alert** (`projects/${PROJECT_NUMBER}`, 50% / 90% / 100% thresholds) when both `BUDGET_ALERT_AMOUNT` and `GCP_BILLING_ACCOUNT` are set (skips cleanly if `BUDGET_ALERT_DISPLAY_NAME` already exists, or warns and skips if `BUDGET_ALERT_AMOUNT` is set without `GCP_BILLING_ACCOUNT`).

### Step 2 — Deploy Deny-All Client Firestore Security Rules

`gcloud` does not provide a standalone `firestore rules deploy` subcommand; apply [`infra/firestore.rules`](./firestore.rules) using either:

- **Option A (Firebase CLI):**
  ```bash
  firebase deploy --project "$GCP_PROJECT_ID" --only firestore:rules
  ```
- **Option B (GCP Console):** Open **Firestore → Rules** in the target project, paste [`infra/firestore.rules`](./firestore.rules), and click **Publish**.

Because the Cloud Run backend authenticates via IAM (`french-elections-web-sa` with `roles/datastore.user`), server-side SDK calls succeed while every direct browser/client attempt is unconditionally rejected.

### Step 3 — Build & Deploy to Cloud Run (`europe-west9`): Private Staging → Public Launch

`infra/02-deploy-cloud-run.sh` supports `--private` (`--no-allow-unauthenticated`, label `env=staging`) vs `--public` (`--allow-unauthenticated`, label `env=prod`; default for backward compatibility), `--service-name <name>` for side-by-side staging/production coexistence, `--build-mode cloudbuild|docker`, and Contract D build-time + runtime `NEXT_PUBLIC_*` propagation.

> **Wave 2 Dockerfile Note:** Ensure the 3 Contract D `ARG`/`ENV` lines documented in [`docs/v0.2.0-infra-ci.md`](../docs/v0.2.0-infra-ci.md#51-webdockerfile-stage-2-builder--contract-d-build-args) are applied to `web/Dockerfile` before building `v0.2.0` images so Next.js inlines `NEXT_PUBLIC_*` values at build time.

#### Recommended: Deploy IAM-Authenticated Private Staging First

```bash
infra/02-deploy-cloud-run.sh \
  --private \
  --service-name french-elections-web-staging
```

#### Contract D Build-Time & Runtime Variables Propagated Automatically

| Variable | Resolution Rule in `02-deploy-cloud-run.sh` | Passed To |
|---|---|---|
| `NEXT_PUBLIC_SITE_URL` | Value from `config.env` (or empty → safe Next.js default) | Cloud Build `--substitutions=_NEXT_PUBLIC_SITE_URL=...` / Docker `--build-arg` + Cloud Run runtime env (when non-empty) |
| `NEXT_PUBLIC_EXPORT_BASE_URL` | Explicit value from `config.env`, else auto-derived `https://storage.googleapis.com/${EXPORT_BUCKET}` when `EXPORT_BUCKET_PUBLIC_READ="true"` & `EXPORT_BUCKET` is set, else empty | Cloud Build `--substitutions=_NEXT_PUBLIC_EXPORT_BASE_URL=...` / Docker `--build-arg` + Cloud Run runtime env (when non-empty) |
| `NEXT_PUBLIC_CONTACT_EMAIL` | Optional LCEN *Mentions légales* contact email from `config.env` (comma-rejected) | Cloud Build `--substitutions=_NEXT_PUBLIC_CONTACT_EMAIL=...` / Docker `--build-arg` + Cloud Run runtime env (when non-empty) |
| `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` | Set to `RECAPTCHA_SITE_KEY` **STRICTLY** when `RECAPTCHA_ENTERPRISE_ENABLED="true"`; **ALWAYS forced `""`** when `"false"` so zero Google reCAPTCHA scripts load | Cloud Build `--substitutions=_NEXT_PUBLIC_RECAPTCHA_SITE_KEY=...` / Docker `--build-arg` + Cloud Run runtime env (strictly when enabled) |

> **Strict reCAPTCHA Server/Client Parity Guard:** If `RECAPTCHA_ENTERPRISE_ENABLED="true"`, `02-deploy-cloud-run.sh` aborts before building if `RECAPTCHA_SITE_KEY` is empty, and refuses `--skip-build` unless `--confirm-skip-build-recaptcha` is explicitly passed so a server enforcing reCAPTCHA can never be deployed with an image missing the matching client site key.

#### Promote Verified Staging Image to Public Production

Once private staging passes `04-verify-production.sh`, promote the exact verified Artifact Registry image tag to public production without rebuilding:

```bash
infra/02-deploy-cloud-run.sh --public --skip-build --tag "<verified-image-tag>"
```

(Or build and deploy directly to public production with `infra/02-deploy-cloud-run.sh --public`, or build locally via `infra/02-deploy-cloud-run.sh --public --build-mode docker`.)

### Step 4 — Verify Private Staging or Public Production (CNIL Zero-Cookie + Contract D Audit)

For **private staging** (`--no-allow-unauthenticated`), authenticate every probe using your GCP IAM identity token (stored in a mode-`0600` temp file passed to `curl -H @file`, never printed to stdout/stderr or process lists):

```bash
infra/04-verify-production.sh "https://<staging-service-url>" --gcloud-identity-token
```

Or pass an explicit bearer token via `--auth-bearer <token>` (mutually exclusive with `--gcloud-identity-token`).

For **public production** (read-only):

```bash
infra/04-verify-production.sh "https://<prod-service-url>"
```

**What `04-verify-production.sh` verifies across 5 stages:**
1. **`GET /api/health`**: HTTP `200`, valid JSON schema (`status == "ok"`, `service`, `region`, `quizStatsBackend`, `timestamp`), `Cache-Control: no-store`, zero `Set-Cookie`, security headers.
2. **Bilingual SSR/SSG, LCEN Legal & SEO Routes (9 routes)**: `/fr`, `/en`, `/fr/themes`, `/fr/quiz`, `/fr/methode`, `/fr/mentions-legales`, `/en/mentions-legales`, `/robots.txt`, `/sitemap.xml` — HTTP `200`, **zero `Set-Cookie`**, baseline headers (`X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`) plus **v0.2.0 Contract D headers active by default** (`Content-Security-Policy` and `Strict-Transport-Security` with `max-age=`). Use `--strict-v02` (explicit default) or `--skip-v02-headers` (pre-v0.2.0 builds only; mutually exclusive).
3. **Baked Portrait Assets**: `/portraits/manifest.json`, sample WebP plate (`/portraits/plates/<id>.webp`), and Guilloché blind seal (`/portraits/seals/seal_a.svg`) — HTTP `200`, zero `Set-Cookie`, public `max-age` caching.
4. **Quiz Stats & Strict Abuse/Allowlist Rejection**:
   - `GET /api/quiz/stats` (`threshold: 25`, `gridBins: 20`, null redaction while `totalCompletions < 25`).
   - `POST /api/quiz/stats` rejected with **HTTP `400`** and zero `Set-Cookie` for:
     - Unexpected PII/extra fields (`ip`, `email`, `userAgent`),
     - Unknown candidate slug (`topMatchCandidateId: "unknown-candidate-slug"`),
     - Unknown quiz item ID (`questionDeltas[0].itemId: "q-unknown-item-999"`).
5. **Optional `--smoke-write` (Local / Staging ONLY)**: Live `core_completion` + `deepen_delta` write check using real corpus IDs (`glucksmann`, `attal`, `q-core-01`, `q-deep-01`) verifying **zero double-counting** on `totalCompletions`.

> **Live Counter Hygiene:** Leave `--smoke-write` **OFF** against production so live respondent counters remain untouched. Use `--smoke-write` only against local Docker or private staging instances:
> ```bash
> docker build -f web/Dockerfile -t french-elections-web:local .
> docker run --rm -d --name fe-local -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:local
> infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
> docker stop fe-local
> ```

### Step 5 — Publish Versioned Open-Data Export Bundles (With Audit-Gate Safeguard)

After generating a release bundle in `data/exports/<version>/` (via `cd pipeline && uv run fe-pipeline export bundle --out-dir ../data/exports/v0.2.0 ...`):

```bash
infra/03-publish-exports.sh v0.2.0 --update-latest
```

Uploads every file to `gs://${EXPORT_BUCKET}/<version>/` with explicit `Content-Type` headers and `Cache-Control: public, max-age=31536000, immutable` (plus a `latest/` mirror with `Cache-Control: public, max-age=300, must-revalidate` when `--update-latest` is passed).

**Audit-Gate Safeguard (`--update-latest`):**
- Before loading `infra/config.env` or contacting GCS, `03-publish-exports.sh` inspects `data/exports/<version>/audit_report.json` (if present) using `python3` and requires `overall_passed` to be strictly JSON boolean `true`.
- If `overall_passed` is `false`, missing, non-boolean, or invalid JSON, the script aborts immediately (exit `1`) so an unpassed pilot audit (such as `v0.1.0`) is never accidentally promoted to `latest/`.
- **Publishing an immutable snapshot only:** omit `--update-latest` (`infra/03-publish-exports.sh v0.1.0`).
- **Explicit operator override:** pass `--allow-unpassed-audit` (`infra/03-publish-exports.sh v0.1.0 --update-latest --allow-unpassed-audit`), which prints a prominent warning to stderr before continuing.

### Step 6 — Optional Cloud Monitoring Uptime Check & Alert Policy

Once public traffic is enabled (`--public`), provision an idempotent 5-minute HTTPS `/api/health` uptime check (and optional email alert policy triggering when `>1` global probe region fails for `300s`):

```bash
# Preview planned gcloud commands & generated Alert Policy JSON offline (zero cloud mutations):
infra/05-setup-monitoring.sh --dry-run

# Apply against the live public Cloud Run service (auto-discovers URL from Cloud Run):
infra/05-setup-monitoring.sh --email "ops@example.org"

# Or target a specific service name / explicit HTTPS URL / path:
infra/05-setup-monitoring.sh \
  --service-name french-elections-web \
  --service-url "https://<prod-service-url>" \
  --path /api/health \
  --email "ops@example.org"
```

> **Private Staging Note:** Standard unauthenticated Cloud Monitoring HTTPS uptime checks expect a publicly reachable (`--public`) endpoint (`--private` staging returns HTTP `403` to unauthenticated probes). Preview with `--dry-run` before launch and apply once public traffic is enabled.

---

## 7. Privacy, Rate Limiting & Optional reCAPTCHA Enterprise Trade-Off (`D30`)

Political opinion is sensitive personal data under **GDPR Art. 9**. The app sets no cookies and writes no IP address to Firestore. But the Cloud Run request log keeps the IP address, `User-Agent`, time and URL of each request in the `_Default` log bucket for 30 days, also for quiz submissions. It does not keep the answers. The log bucket has the location `global`, not France. This deployment has these rules:

1. **Zero Cookies Everywhere:**
   - `web/src/i18n/routing.ts` sets `localeCookie: false` (locale is always explicit in `/fr` and `/en` URLs).
   - No session, analytics, or consent cookies are emitted anywhere; `04-verify-production.sh` enforces `Set-Cookie` absence on every route and API probe.
2. **Abuse Protection without IP or Cookie Keys (Active by Default):**
   - Strict `.strict()` Zod schema + published-corpus candidate/quiz-item allowlist reject unknown/PII fields and fabricated IDs with HTTP `400`.
   - `16 KiB` request payload ceiling + global aggregate per-instance burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN=600`) + stricter `deepen_delta` burst limiter with no IP or device-fingerprint keys.
   - Cloud Run `--max-instances=10` and `--concurrency=80` bound peak blast radius.
   - Respondent distributions remain redacted (`null`) until `N >= 25` completions.
3. **Optional Invisible reCAPTCHA Enterprise (`RECAPTCHA_ENTERPRISE_ENABLED=false` by Default):**
   - **Why disabled by default:** Loading the third-party Google reCAPTCHA Enterprise JS SDK introduces external Google network beacons and can set third-party/functional anti-abuse cookies or local storage in visitor browsers—weakening the site's pure zero-third-party-request, zero-cookie posture. The legal page says that reCAPTCHA is not active. Correct `privacyThirdPartyBody` in `web/messages/fr.json` and `en.json` before you enable it.
   - **When to enable:** Only if sustained automated counter-stuffing materially skews the quiz aggregates in production.
   - **How to enable:** Set `RECAPTCHA_ENTERPRISE_ENABLED="true"` and `RECAPTCHA_SITE_KEY="<key>"` in `infra/config.env`, re-run `infra/01-bootstrap-gcp.sh` (enables `recaptchaenterprise.googleapis.com` and grants `roles/recaptchaenterprise.agent` to `french-elections-web-sa`), and rebuild/redeploy via `infra/02-deploy-cloud-run.sh` (which validates and propagates BOTH build-time `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` and runtime `RECAPTCHA_SITE_KEY`).

---

## 8. Rollback & Teardown

### Instant Cloud Run Traffic Rollback

```bash
source infra/config.env
# List recent revisions
gcloud run revisions list \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --service="$SERVICE_NAME"

# Shift 100% of traffic back to a known-good revision
gcloud run services update-traffic "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --to-revisions="<previous-revision-name>=100"
```

### Full Infrastructure Teardown

> **Warning:** Permanently deletes Cloud Run services, container images, export bucket, service account, and quiz counters.

```bash
source infra/config.env
gcloud run services delete "$SERVICE_NAME" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --quiet
# Delete staging service if provisioned:
# gcloud run services delete "${SERVICE_NAME}-staging" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --quiet
gcloud artifacts repositories delete "$AR_REPO" --project="$GCP_PROJECT_ID" --location="$GCP_REGION" --quiet
gcloud storage rm -r "gs://${EXPORT_BUCKET}" --project="$GCP_PROJECT_ID"
gcloud iam service-accounts delete "${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com" --project="$GCP_PROJECT_ID" --quiet
# Optional: remove Cloud Monitoring uptime checks / alert policies / billing budget via GCP Console or `gcloud monitoring` / `gcloud billing budgets delete`.
# Firestore (default) database deletion requires explicit confirmation in GCP Console or:
# gcloud firestore databases delete --project="$GCP_PROJECT_ID" --database="$FIRESTORE_DATABASE_ID"
```
