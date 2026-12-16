# Infrastructure & Production Deployment Runbook (`europe-west9` Paris)

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Target Region:** `europe-west9` (Paris, France — strict EU data residency & low latency)  
**Status:** Built & Locally Verified (`43/43` standalone Docker + CNIL zero-cookie checks passing; live GCP provisioning intentionally deferred until full completion)  
**Design Decisions:** `D03`, `D30`, `D33`, `D36` ([`docs/decisions.md`](../docs/decisions.md), [`docs/architecture.md`](../docs/architecture.md))

---

## 1. Architecture & EU Data Residency (`europe-west9`)

All production compute, container images, anonymous aggregate quiz shards, and versioned open-data exports reside exclusively in **`europe-west9` (Paris, France)**:

```mermaid
flowchart LR
    USER["Visitor Browser\n(Zero Cookies / Zero PII)"] -->|HTTPS| CR["Cloud Run (europe-west9)\nfrench-elections-web\nNext.js 15 Standalone · Non-root :8080"]
    AR["Artifact Registry (europe-west9)\nfrench-elections/web\n(keep 5 recent versions)"] -->|Image pull| CR
    CR <-->|"IAM roles/datastore.user\n10-shard atomic batches + 45s cache"| FS["Firestore Native (europe-west9)\nstats/global_summary/shards/{0..9}\nstats/question_histograms/shards/{0..9}"]
    USER -.->|"Direct client access DENIED\n(infra/firestore.rules)"| FS
    USER -->|"Versioned CSV / JSON / Parquet / BibTeX"| GCS["Cloud Storage (europe-west9)\nVersioned Open-Data Export Bucket"]
```

### Provisioned Resource Inventory

| Resource | Name / Default | Region | Security & Hygiene |
|---|---|---|---|
| **Cloud Run Service** | `french-elections-web` | `europe-west9` | Non-root container (`nextjs:nodejs`), `1 vCPU`, `512 MiB`, `--cpu-throttling`, `min=0`, `max=10`, `concurrency=80`, security headers + zero `Set-Cookie` |
| **Runtime Service Account** | `french-elections-web-sa` | Project IAM | Least-privilege: ONLY `roles/datastore.user` (`+ roles/recaptchaenterprise.agent` strictly if opt-in reCAPTCHA is enabled) |
| **Artifact Registry** | `french-elections` (Docker) | `europe-west9` | Automated cleanup policy retaining the 5 most recent image versions |
| **Firestore Native** | `(default)` | `europe-west9` | `infra/firestore.rules` unconditionally denies all direct client reads/writes (`allow read, write: if false;`) |
| **Cloud Storage Bucket** | `${EXPORT_BUCKET}` | `europe-west9` | Uniform bucket-level access, object versioning, lifecycle keeping 3 noncurrent versions, `GET`/`HEAD` CORS, configurable public read |
| **Container Build** | `web/Dockerfile` + `infra/cloudbuild.yaml` | `europe-west9` | Repo-root context; `.dockerignore` strips `data/blind/`, `data/cache/`, `pipeline/`, `mockups/`, `.env*`, and `infra/config.env` |

---

## 2. Lean Serverless Cost Envelope (`~$0–$15/mo` Typical)

Configured for **scale-to-zero** at idle while absorbing live presidential TV-debate traffic spikes cleanly (`10 instances × 80 concurrent requests = 800 concurrent requests`):

| Workload Profile | Cloud Run (`1 vCPU / 512 MiB`, `min=0`) | Firestore Native (`10` shards + `45s` cache) | Artifact Registry + Cloud Storage | Estimated Monthly Total |
|---|---|---|---|---|
| **Idle / Low Traffic** (~1k visits/mo, ~100 quizzes/mo) | `$0` (within Cloud Run free tier: 2M requests, 180k vCPU-s, 360k GiB-s) | `$0` (within Firestore free tier: 50k reads/day, 20k writes/day) | `< $0.50` (5 pruned images + small export bundles) | **`~$0–$1/mo`** |
| **Steady Campaign Traffic** (~50k visits/mo, ~5k quizzes/mo) | `~$1–$4/mo` (most pages are static SSG + long-lived `/portraits/` cache) | `~$0.10/mo` (2 writes/quiz + 20 shard reads per 45s cache window) | `~$0.50–$1/mo` | **`~$2–$6/mo`** |
| **Viral TV-Debate Spike** (100k visits / 15k quiz completions in 24h) | `~$5–$10/mo` (`max-instances=10` caps spend deterministically) | `~$0.50/mo` (`30k` shard writes + `~38k` cached shard reads across 10 instances) | `~$1–$2/mo` (egress on open-data exports) | **`~$7–$15/mo`** |

> **Cost Guardrail:** `--max-instances=10` on Cloud Run acts as a hard ceiling against runaway compute billing during bot floods or sudden virality, while the `45s` server-side shard-merge read cache (`QUIZ_STATS_CACHE_TTL_MS=45000`) bounds Firestore reads to at most `20 docs / 45s` per active instance regardless of page-view volume.

---

## 3. Prerequisites

1. Authenticated `gcloud` CLI (`gcloud auth login`) with permissions to enable APIs, manage IAM, Artifact Registry, Firestore, Cloud Storage, Cloud Build, and Cloud Run on your target project.
2. An existing GCP project with billing linked (or `GCP_BILLING_ACCOUNT` specified in `infra/config.env`).
3. Optional: `docker` (for local container verification or `--build-mode docker`), `firebase` CLI (optional for automated Firestore rules deployment).

---

## 4. Step-by-Step Deployment Procedure

### Step 0 — Create Local Operator Config (`infra/config.env`)

```bash
cp infra/config.env.example infra/config.env
# Edit infra/config.env and set at minimum:
#   GCP_PROJECT_ID="your-gcp-project-id"
#   EXPORT_BUCKET="french-elections-exports-your-unique-suffix"
```

`infra/config.env` is listed in both `.gitignore` and `.dockerignore` and is never committed or bundled into containers.

### Step 1 — Bootstrap GCP Infrastructure (Idempotent)

```bash
infra/01-bootstrap-gcp.sh
```

Safe to re-run at any time: enables required APIs, creates `french-elections-web-sa` with `roles/datastore.user`, creates the `europe-west9` Artifact Registry repo + 5-version cleanup policy, initializes Firestore Native in `europe-west9`, and provisions/reconciles the versioned Cloud Storage export bucket.

### Step 2 — Deploy Deny-All Client Firestore Security Rules

`gcloud` does not provide a standalone `firestore rules deploy` subcommand; apply [`infra/firestore.rules`](./firestore.rules) using either:

- **Option A (Firebase CLI):**
  ```bash
  firebase deploy --project "$GCP_PROJECT_ID" --only firestore:rules
  ```
- **Option B (GCP Console):** Open **Firestore → Rules** in the target project, paste [`infra/firestore.rules`](./firestore.rules), and click **Publish**.

Because the Cloud Run backend authenticates via IAM (`french-elections-web-sa` with `roles/datastore.user`), server-side SDK calls succeed while every direct browser/client attempt is unconditionally rejected.

### Step 3 — Build & Deploy to Cloud Run (`europe-west9`)

Default remote build via Cloud Build (`infra/cloudbuild.yaml`):

```bash
infra/02-deploy-cloud-run.sh
```

Alternative local Docker build (`linux/amd64` cross-build for Apple Silicon / Linux hosts) + push to Artifact Registry:

```bash
infra/02-deploy-cloud-run.sh --build-mode docker
```

Redeploy an existing tag without rebuilding:

```bash
infra/02-deploy-cloud-run.sh --skip-build --tag v20261215-210000-abcdef1
```

> **Optional Private Staging Revision (`--no-allow-unauthenticated`):** To deploy a pre-launch staging service restricted to authenticated GCP IAM principals before opening public traffic, deploy with `--no-allow-unauthenticated` (either directly via `gcloud run deploy ... --no-allow-unauthenticated` or by overriding the IAM policy via `gcloud run services remove-iam-policy-binding "$SERVICE_NAME" --region="$GCP_REGION" --member="allUsers" --role="roles/run.invoker"`). You can then probe the private staging URL with `curl -H "Authorization: Bearer $(gcloud auth print-identity-token)" <STAGING_URL>/api/health` and grant `allUsers` `roles/run.invoker` only when ready for public launch.

### Step 4 — Verify Production (Read-Only + CNIL Zero-Cookie Audit)

```bash
infra/04-verify-production.sh "https://<your-cloud-run-service-url>"
```

Checks `/api/health`, `/fr`, `/en`, `/fr/themes`, `/fr/quiz`, `/fr/methode`, `/portraits/manifest.json`, sample portrait plate + Guilloché blind seal, `GET /api/quiz/stats` (`threshold: 25`), strict HTTP `400` rejection of PII/extra fields on `POST /api/quiz/stats`, strict security headers, and **zero `Set-Cookie` headers on every response**.

> **Live Counter Hygiene:** Leave `--smoke-write` **OFF** against production so live respondent counters remain untouched. Use `--smoke-write` only against local Docker or staging instances:
> ```bash
> docker build -f web/Dockerfile -t french-elections-web:local .
> docker run --rm -d --name fe-local -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:local
> infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
> docker stop fe-local
> ```

### Step 5 — Publish Versioned Open-Data Export Bundles

After generating a release bundle in `data/exports/<version>/` (via `cd pipeline && uv run fe-pipeline export bundle --out-dir ../data/exports/v0.1.0 ...`):

```bash
infra/03-publish-exports.sh v0.1.0 --update-latest
```

Uploads every file to `gs://${EXPORT_BUCKET}/v0.1.0/` with explicit `Content-Type` headers and `Cache-Control: public, max-age=31536000, immutable` (plus an optional `latest/` mirror with a 5-minute cache TTL).

---

## 5. Privacy, Rate Limiting & Optional reCAPTCHA Enterprise Trade-Off (`D30`)

Political opinion is sensitive personal data under **GDPR Art. 9 / CNIL**. This deployment enforces a strict **zero-cookie, zero-IP, zero-PII** posture by default:

1. **Zero Cookies Everywhere:**
   - `web/src/i18n/routing.ts` sets `localeCookie: false` (locale is always explicit in `/fr` and `/en` URLs).
   - No session, analytics, or consent cookies are emitted anywhere; `04-verify-production.sh` enforces `Set-Cookie` absence on every route.
2. **Zero-PII Abuse Protection (Active by Default):**
   - Strict `.strict()` Zod schema rejects unknown/PII fields with HTTP `400`.
   - `16 KiB` request payload ceiling + global aggregate per-instance burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN=600`) with zero IP or device-fingerprint keying.
   - Cloud Run `--max-instances=10` and `--concurrency=80` bound peak blast radius.
   - Respondent distributions remain redacted (`null`) until `N >= 25` completions.
3. **Optional Invisible reCAPTCHA Enterprise (`RECAPTCHA_ENTERPRISE_ENABLED=false` by Default):**
   - **Why disabled by default:** Loading the third-party Google reCAPTCHA Enterprise JS SDK introduces external Google network beacons and can set third-party/functional anti-abuse cookies or local storage in visitor browsers—weakening the site's pure zero-third-party-request, zero-cookie CNIL posture and requiring explicit privacy-notice updates.
   - **When to enable:** Only if sustained automated counter-stuffing materially skews anonymous quiz aggregates in production.
   - **How to enable:** Set `RECAPTCHA_ENTERPRISE_ENABLED="true"` and `RECAPTCHA_SITE_KEY="<key>"` in `infra/config.env`, re-run `infra/01-bootstrap-gcp.sh` (enables `recaptchaenterprise.googleapis.com` and grants `roles/recaptchaenterprise.agent` to `french-elections-web-sa`), and re-run `infra/02-deploy-cloud-run.sh`.

---

## 6. Rollback & Teardown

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

> **Warning:** Permanently deletes Cloud Run, container images, export bucket, and anonymous quiz counters.

```bash
source infra/config.env
gcloud run services delete "$SERVICE_NAME" --project="$GCP_PROJECT_ID" --region="$GCP_REGION" --quiet
gcloud artifacts repositories delete "$AR_REPO" --project="$GCP_PROJECT_ID" --location="$GCP_REGION" --quiet
gcloud storage rm -r "gs://${EXPORT_BUCKET}" --project="$GCP_PROJECT_ID"
gcloud iam service-accounts delete "${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com" --project="$GCP_PROJECT_ID" --quiet
# Firestore (default) database deletion requires explicit confirmation in GCP Console or:
# gcloud firestore databases delete --project="$GCP_PROJECT_ID" --database="$FIRESTORE_DATABASE_ID"
```
