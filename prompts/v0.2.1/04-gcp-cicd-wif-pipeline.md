# Bucket 4 — GCP Keyless CI/CD Pipeline (Workload Identity Federation) & Launch Runbook Update

**Wave:** Wave 1 (Parallel — Safe alongside Buckets 1, 2, 3)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.1/README.md`](./README.md)

---

## 1. Mission & Deliverables

Complete the GCP `europe-west9` Continuous Deployment (CD) architecture so the site can be deployed and continuously refreshed through the 2027 campaign with **zero long-lived GCP service-account JSON keys** (strictly keyless GitHub OIDC → GCP Workload Identity Federation), wire `NEXT_PUBLIC_CONTACT_EMAIL` end-to-end through Docker / Cloud Build / deploy scripts, and bring the Wave 3 GCP Launch runbook (`prompts/v0.2.0/08-gcp-live-staging-and-launch.md`) fully up to date for `v0.2.1`.

### 1.1 Keyless GitHub Actions CD Workflow (`.github/workflows/cd.yml`)
Create a production-grade, least-privilege **`.github/workflows/cd.yml`** matching the clean engineering style of `.github/workflows/ci.yml`:
- **Triggers:**
  - `workflow_dispatch` with explicit operator inputs:
    - `environment`: choice (`staging` | `production`, default `staging`)
    - `publish_exports`: boolean (default `false`) — whether to run `infra/03-publish-exports.sh`
    - `export_version`: string (default `v0.2.0`) — version under `data/exports/<version>/`
    - `update_latest_exports`: boolean (default `false`) — whether to pass `--update-latest`
    - `allow_unpassed_audit`: boolean (default `false`) — explicit conscious opt-in passed as `--allow-unpassed-audit` ONLY when requested (never silently enabled!)
    - `promote_image_tag`: string (optional, default `""`) — if set, runs `infra/02-deploy-cloud-run.sh --skip-build --tag <tag>` to promote an already-verified staging container image straight to production without rebuilding!
  - `push` on semantic release tags `v*` (e.g., `v0.2.1`, `v0.3.0`) → automatically runs the **preflight + `staging` (`--private`) deploy + IAM-authenticated verification**, then queues the **`production` (`--public`)** job behind the GitHub Environment (`production`) **Required Reviewers** approval gate!
- **Security & Concurrency:**
  - Top-level `permissions: { contents: read }` and job-level `id-token: write` strictly on the deploy jobs only (required for GitHub OIDC token issuance).
  - Non-cancelling deploy concurrency group (`group: cd-${{ inputs.environment || 'release' }}`, `cancel-in-progress: false`) so an in-flight Cloud Run rollout is never abruptly aborted mid-deploy.
  - Authenticate exclusively via `google-github-actions/auth@v2` using `workload_identity_provider: ${{ secrets.GCP_WIF_PROVIDER }}` and `service_account: ${{ secrets.GCP_DEPLOYER_SA }}` (**zero JSON keys!**), followed by `google-github-actions/setup-gcloud@v2`.
- **Job Architecture:**
  1. **`preflight`**: Fast repo hygiene guard (identical anti-peek/secret/no-`vertexaisearch` invariants as `ci.yml`) + `fe-pipeline validate-all` + `web` `npm test` + `tsc --noEmit` so broken corpus or web changes can never deploy.
  2. **`deploy-staging`** (runs when `environment == 'staging'` OR on tag push `v*`; uses GitHub Environment `staging`):
     - Generates an ephemeral `infra/config.env` strictly in `$RUNNER_TEMP/config.env` (never inside repo workspace, `chmod 600`) from GitHub Environment/Repository variables (`GCP_PROJECT_ID`, `GCP_REGION` default `europe-west9`, `EXPORT_BUCKET`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_CONTACT_EMAIL`, `RECAPTCHA_ENTERPRISE_ENABLED` default `false`, `RECAPTCHA_SITE_KEY`).
     - Runs `infra/02-deploy-cloud-run.sh --config "$RUNNER_TEMP/config.env" --private --service-name french-elections-web-staging --tag "<sha-or-tag>"` (or `--skip-build` if `promote_image_tag` provided).
     - Resolves the deployed staging URL and runs **`infra/04-verify-production.sh "$STAGING_URL" --gcloud-identity-token`** (strictly read-only — zero Firestore counter pollution!).
     - Publishes a clean Markdown summary to `$GITHUB_STEP_SUMMARY` with the exact image tag, revision, and staging URL.
  3. **`deploy-production`** (runs when `environment == 'production'` OR after `deploy-staging` on tag push `v*`; uses GitHub Environment `production` which the operator configures with Required Reviewers):
     - Optionally publishes `data/exports/<export_version>/` via `infra/03-publish-exports.sh` when `publish_exports == true` (honoring `update_latest_exports` and `allow_unpassed_audit` strictly as explicit flags).
     - Runs `infra/02-deploy-cloud-run.sh --config "$RUNNER_TEMP/config.env" --public --service-name french-elections-web` (reusing the verified staging image tag via `--skip-build --tag ...` on tag pushes, or building cleanly on direct dispatch).
     - Runs **strictly read-only** `infra/04-verify-production.sh "$PROD_URL"` (**NEVER** `--smoke-write` against production!).
     - Writes deployment summary + one-line rollback command (`gcloud run services update-traffic ...`) to `$GITHUB_STEP_SUMMARY`.

### 1.2 Idempotent GCP Workload Identity Federation Bootstrap (`infra/06-setup-github-wif.sh`)
Create an idempotent, ShellCheck-clean (`set -euo pipefail`, `CLOUDSDK_METRICS_ENVIRONMENT` attribution header matching `infra/01..05`) script **`infra/06-setup-github-wif.sh`**:
- Reads `infra/config.env` (or `--config <path>`) and supports `--github-repo <OWNER/REPO>` (or `GITHUB_REPO` from `config.env`), `--pool-id` (default `github-actions-pool`), `--provider-id` (default `github-oidc-provider`), `--deployer-sa` (default `french-elections-cd-sa`), `--dry-run`, and `-h/--help`.
- Validates `GITHUB_REPO` strictly matches `^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$` (never allows wildcard `*` repo trust!).
- Idempotently:
  1. Enables `iamcredentials.googleapis.com` and `sts.googleapis.com`.
  2. Creates Workload Identity Pool (`global`) and GitHub OIDC Provider (`https://token.actions.githubusercontent.com`) with strict attribute condition **`assertion.repository == '<OWNER>/<REPO>'`** (and optional branch/environment guard documented).
  3. Creates least-privilege deployer service account `${DEPLOYER_SA}@${GCP_PROJECT_ID}.iam.gserviceaccount.com` with ONLY the minimum required roles:
     - `roles/run.admin` (deploy Cloud Run staging & production revisions)
     - `roles/cloudbuild.builds.editor` (submit Cloud Build image builds)
     - `roles/artifactregistry.writer` (push images to `europe-west9` AR repo — scoped to repo if supported, else project)
     - `roles/storage.objectAdmin` scoped strictly to `gs://${EXPORT_BUCKET}` (when `EXPORT_BUCKET` is set) + Cloud Build source staging bucket access (`roles/storage.admin` or `roles/cloudbuild.builds.builder` documented cleanly)
     - `roles/iam.serviceAccountUser` scoped **strictly** to the runtime SA (`french-elections-web-sa@...`) — NEVER project-wide!
     - `roles/run.invoker` on staging service (or note so `--gcloud-identity-token` works in CD verify step!)
     - `roles/serviceusage.serviceUsageConsumer` + `roles/logging.viewer` (so `gcloud builds submit` streams build logs cleanly).
  4. Binds `roles/iam.workloadIdentityUser` on the deployer SA strictly for `principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_ID}/attribute.repository/${GITHUB_REPO}`.
  5. Prints the exact copy-paste `gh secret set` and `gh variable set` commands for `GCP_WIF_PROVIDER`, `GCP_DEPLOYER_SA`, `GCP_PROJECT_ID`, `GCP_REGION`, `EXPORT_BUCKET`, `NEXT_PUBLIC_SITE_URL`, `NEXT_PUBLIC_EXPORT_BASE_URL`, `NEXT_PUBLIC_CONTACT_EMAIL` — plus instructions to configure GitHub Environments (`staging`, `production` with Required Reviewers).

### 1.3 Wire `NEXT_PUBLIC_CONTACT_EMAIL` End-to-End (LCEN *Mentions légales*)
Right now `web/src/lib/seo.ts` reads `NEXT_PUBLIC_CONTACT_EMAIL`, but Docker/Cloud Build/deploy scripts don't pass it through yet!
- **`web/Dockerfile`**: add `ARG NEXT_PUBLIC_CONTACT_EMAIL=""` and `ENV NEXT_PUBLIC_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL}"` alongside the other Contract D `NEXT_PUBLIC_*` args.
- **`infra/cloudbuild.yaml`**: add `_NEXT_PUBLIC_CONTACT_EMAIL: ""` substitution and `--build-arg NEXT_PUBLIC_CONTACT_EMAIL=${_NEXT_PUBLIC_CONTACT_EMAIL}`.
- **`infra/02-deploy-cloud-run.sh`**: source/default `NEXT_PUBLIC_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL:-}"`, validate `reject_commas`, propagate to Cloud Build substitutions, local Docker `--build-arg`, and Cloud Run `--set-env-vars` when non-empty, and log it in the deployment banner.
- **`infra/config.env.example`**: add `NEXT_PUBLIC_CONTACT_EMAIL=""` (under Contract D section) and `GITHUB_REPO=""` + `DEPLOYER_SA_NAME="french-elections-cd-sa"` (under GitHub Actions CD / WIF section).

### 1.4 Update `infra/README.md` & `prompts/v0.2.0/08-gcp-live-staging-and-launch.md`
- **`infra/README.md`**: Add a clear **Keyless GitHub Actions CD (`06-setup-github-wif.sh` + `.github/workflows/cd.yml`)** section covering WIF setup, GitHub Environments (`staging` / `production`), tag-driven promotion, manual dispatch, and rollback.
- **`prompts/v0.2.0/08-gcp-live-staging-and-launch.md`**: Update cleanly for the `v0.2.1` launch state so the user can run it directly as Wave 3 right after Wave 2 completes:
  1. Reference `v0.2.1` release readiness (after `prompts/v0.2.1/05-visual-qa-sweep-integration-release.md` passes).
  2. Include `NEXT_PUBLIC_CONTACT_EMAIL` and `GITHUB_REPO` in Phase B `infra/config.env` checklist.
  3. Add **Optional Phase B.5 / Gate 2.5**: wiring keyless GitHub Actions CD via `infra/06-setup-github-wif.sh` + GitHub Environments (`staging` / `production`) and verifying a private staging dispatch through `.github/workflows/cd.yml`.
  4. Add an explicit, transparent **Gate 4 Audit-Gate Operator Decision Note**:
     - Document truthfully that `data/exports/v0.2.0/audit_report.json` passes IRR (`α = 0.904`, `99` paired claims) and Coverage Symmetry (`0.878`, `0` blocking gaps), while strict Contract A null penalties (`100.0` pts on single-null `insufficient_data` asymmetries) cause `overall_passed: false` (even though numeric-25 calibration achieves `MAE = 1.40 pts` and `26` non-asymmetric framing pairs achieve `mean |Δ| = 2.69 pts`, `α = 0.994`).
     - Explain that `infra/03-publish-exports.sh v0.2.0 --update-latest` will rightly enforce its safety gate and require the operator’s explicit approval to pass `--allow-unpassed-audit` (or publish `v0.2.0` versioned-only without `--update-latest`) at Gate 4.

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `.github/workflows/cd.yml` (**NEW**)
  - `infra/06-setup-github-wif.sh` (**NEW**, `chmod +x`)
  - `infra/02-deploy-cloud-run.sh`
  - `infra/cloudbuild.yaml`
  - `infra/config.env.example`
  - `infra/README.md`
  - `web/Dockerfile`
  - `prompts/v0.2.0/08-gcp-live-staging-and-launch.md`
  - `docs/v0.2.1-gcp-cicd.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** touch any file under `web/src/`, `web/tests/`, `web/messages/`, `pipeline/`, `data/`, `.github/workflows/ci.yml`, or `docs/changelog.md`.
  - Do **NOT** run any live mutating `gcloud` commands, `docker build`, `npm run build`, or `git commit`.
- **Safe Verification Commands (Offline Static Checks Only):**
  - `bash -n infra/*.sh`
  - `shellcheck -S warning infra/*.sh` (if installed locally)
  - `infra/06-setup-github-wif.sh --help` and `infra/02-deploy-cloud-run.sh --help`
  - `python3 -c 'import yaml; yaml.safe_load(open(".github/workflows/cd.yml")); yaml.safe_load(open("infra/cloudbuild.yaml")); print("YAML OK")'`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="B4: GCP Keyless CI/CD Pipeline (WIF) & Launch Runbook")` and spawn **3 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`wif-infra-eng`** (`workspace: "share"`):
   - Creates `infra/06-setup-github-wif.sh` (`chmod +x`), updates `infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml`, `infra/config.env.example`, and `web/Dockerfile` (`NEXT_PUBLIC_CONTACT_EMAIL` + `GITHUB_REPO` + `DEPLOYER_SA_NAME`).
2. **`cd-workflow-eng`** (`workspace: "share"`):
   - Creates `.github/workflows/cd.yml` (keyless WIF OIDC, `preflight` → `deploy-staging` → environment-gated `deploy-production`, `--skip-build` image promotion, strictly read-only post-deploy verification, step summaries + rollback hints).
   - Updates `infra/README.md` and `prompts/v0.2.0/08-gcp-live-staging-and-launch.md` (integrating WIF CD, `NEXT_PUBLIC_CONTACT_EMAIL`, `v0.2.1` release handoff, and the honest Gate 4 `audit-v0.2.0` decision note).
3. **`cicd-auditor`** (`workspace: "inherit"`, runs after merging):
   - Runs `bash -n`, `shellcheck -S warning`, YAML validation, `--help` CLI smoke tests, verifies least-privilege IAM bindings (zero wildcard repos, zero project-wide `serviceAccountUser`, zero JSON keys, zero `--smoke-write` on prod), and writes **`docs/v0.2.1-gcp-cicd.md`**.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `.github/workflows/cd.yml` validates as clean YAML, authenticates strictly via WIF OIDC (`google-github-actions/auth@v2`), supports both manual `workflow_dispatch` and `v*` release tags, supports staging→production image promotion, never passes `--smoke-write` to production, and requires explicit opt-in for `--allow-unpassed-audit`.
- [ ] `infra/06-setup-github-wif.sh` is executable, idempotent, passes `bash -n` and `shellcheck -S warning`, locks OIDC strictly to `assertion.repository == '<OWNER>/<REPO>'`, scopes `roles/iam.serviceAccountUser` strictly to the runtime SA, and prints exact `gh secret/variable set` setup commands.
- [ ] `NEXT_PUBLIC_CONTACT_EMAIL` flows cleanly across `infra/config.env.example`, `infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml`, `web/Dockerfile`, and `.github/workflows/cd.yml`.
- [ ] `infra/README.md` and `prompts/v0.2.0/08-gcp-live-staging-and-launch.md` are updated and consistent.
- [ ] `docs/v0.2.1-gcp-cicd.md` documents the complete CD pipeline, IAM matrix, GitHub Environment setup, and operational rollback workflow.
- [ ] Zero live `gcloud` mutations, zero forbidden files touched, zero `git commit`.
