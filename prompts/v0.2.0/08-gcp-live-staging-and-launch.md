# Session 8 — Wave 3 Live GitHub Hosting, Private GCP `europe-west9` Staging & Public Launch

**Wave:** Wave 3 (Run **AFTER** Wave 2 Session 7 completes with all `v0.2.0` gates green)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Runbook Reference:** [`infra/README.md`](../../infra/README.md), [`prompts/v0.2.0/README.md`](./README.md)

---

## 1. Mission & Context

Take the verified `v0.2.0` release live in a disciplined, zero-surprise sequence:
1. **Private GitHub Repository Push & CI Verification (`D03`)**
2. **Private GCP `europe-west9` (Paris) Staging Provisioning & End-to-End Firestore Verification**
3. **Controlled Public Launch (GCS `v0.2.0` Exports → Public Cloud Run Traffic → Custom Domain/DNS → Optional GitHub Public Flip)**

---

## 2. Mandatory Operator Confirmation Gates (NEVER SKIP!)

Because this session creates billable cloud infrastructure, pushes code remotely, deploys Firestore rules, and exposes public endpoints, you **MUST pause and obtain explicit user confirmation** before each of these 4 gates:
- **Gate 1 (GitHub Push):** Confirm target private repository URL/name and verify `git log` / zero tracked secrets or `data/blind/` files before `git remote add origin` + `git push -u origin main`.
- **Gate 2 (GCP Bootstrap & Private Staging):** Confirm `GCP_PROJECT_ID`, `GCP_BILLING_ACCOUNT` (if needed), `EXPORT_BUCKET`, `BUDGET_ALERT_AMOUNT`, and `NEXT_PUBLIC_SITE_URL` in gitignored `infra/config.env` before running `infra/01-bootstrap-gcp.sh` and `infra/02-deploy-cloud-run.sh --private`.
- **Gate 3 (Firestore Deny-All Rules):** Confirm `infra/firestore.rules` is published via `firebase deploy --project "$GCP_PROJECT_ID" --only firestore:rules` (or verified in GCP Console) **BEFORE** exposing any public traffic.
- **Gate 4 (Public Launch):** Present the complete private-staging verification report (including live Firestore `core_completion` + `deepen_delta` verification, zero `Set-Cookie`, CSP/HSTS, legal/SEO routes, and budget/uptime monitors) and wait for explicit user approval before:
  1. Publishing `infra/03-publish-exports.sh v0.2.0 --update-latest`
  2. Switching Cloud Run to `--public` (`roles/run.invoker` for `allUsers`) & optional custom domain mapping
  3. Optionally flipping the GitHub repository from private to public (`D03`).

---

## 3. Execution Steps

### Phase A — GitHub Private Push & CI Verification
1. Audit repository hygiene (`git status`, confirm `data/blind/`, `data/cache/`, `infra/config.env`, `.env*` are untracked and ignored; scan tracked files for accidental secrets).
2. After **Gate 1**, configure `origin`, push `main` to the private GitHub repository, and verify `.github/workflows/ci.yml` passes all 3 jobs (`pipeline-check`, `web-check`, `hygiene-check`) green on GitHub Actions.

### Phase B — GCP `europe-west9` Bootstrap & Private Staging
1. Verify `gcloud auth list` and active account permissions; populate local gitignored `infra/config.env` from `infra/config.env.example` with user-supplied `GCP_PROJECT_ID`, `EXPORT_BUCKET`, `NEXT_PUBLIC_SITE_URL`, and `BUDGET_ALERT_AMOUNT` (keep `RECAPTCHA_ENTERPRISE_ENABLED="false"` by default per `D30`).
2. After **Gate 2**, run:
   - `infra/01-bootstrap-gcp.sh` (APIs, `french-elections-web-sa`, Cloud Build SA IAM, `europe-west9` Artifact Registry + cleanup policy, `europe-west9` Firestore Native, `europe-west9` GCS export bucket, optional billing budget alert).
   - **Gate 3:** Deploy deny-all `infra/firestore.rules` (via Firebase CLI or pause for user GCP Console publish) and verify unauthenticated direct Firestore client reads/writes are rejected!
   - Deploy **private staging** service: `infra/02-deploy-cloud-run.sh --private --service-name french-elections-web-staging` (or primary service with `--private`).
   - Run full staging audit against the private Cloud Run URL using `--gcloud-identity-token`:
     - `infra/04-verify-production.sh "<STAGING_URL>" --gcloud-identity-token --smoke-write` *(only on staging or clean test DB; note: if sharing the production `(default)` Firestore DB, run read-only first or reset test shards cleanly before public launch so `totalCompletions` starts honestly at `0`!)*
   - Verify `/api/health` reports `"quizStatsBackend": "firestore_sharded"` and `"region": "europe-west9"`.
   - Set up Cloud Monitoring `/api/health` uptime check (`infra/05-setup-monitoring.sh` if created in S6).

### Phase C — Controlled Public Launch (After Gate 4)
1. Publish open-data bundle: `infra/03-publish-exports.sh v0.2.0 --update-latest` (confirming `overall_passed` audit gate passes cleanly and `https://storage.googleapis.com/${EXPORT_BUCKET}/v0.2.0/manifest.json` returns HTTP 200 with immutable cache headers).
2. Deploy public production revision: `infra/02-deploy-cloud-run.sh --public` (with `NEXT_PUBLIC_EXPORT_BASE_URL` and `NEXT_PUBLIC_SITE_URL` propagated).
3. Run **strictly read-only** production verification (NEVER pass `--smoke-write` against live production counters!):
   - `infra/04-verify-production.sh "<PROD_URL>"`
   - Run a headless Playwright live smoke check against `<PROD_URL>` verifying `/fr`, `/en`, `/fr/themes`, `/fr/quiz`, `/fr/methode`, `/fr/mentions-legales`, `/robots.txt`, `/sitemap.xml`, live GCS open-data links, zero console errors, zero `Set-Cookie` headers, and zero third-party cookies.
4. Configure optional custom domain mapping (`gcloud beta run domain-mappings create ...`) if requested by user, and record final live deployment URLs (without secrets!) in `docs/v0.2.0-launch-report.md` and `docs/changelog.md`.

---

## 4. Recommended `/swarm` Topology

Call `swarm(action="title", title="S8: Live GitHub & GCP europe-west9 Staging/Launch")` and spawn **2 helper workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`security-hygiene-auditor`** (`workspace: "inherit"` — read-only pre-flight audit before Gate 1 & Gate 4: verifies zero secrets/PII in git history, Firestore deny-all enforcement, zero `Set-Cookie`, CSP/HSTS headers, and GCS CORS/cache headers).
2. **`live-smoke-verifier`** (`workspace: "inherit"` — executes read-only `infra/04-verify-production.sh`, Playwright live browser verification, and drafts `docs/v0.2.0-launch-report.md` with exact live check results and rollback commands).

Coordinator directly executes all gated `git` / `gcloud` operator commands after obtaining explicit user confirmation at Gates 1–4.

---

## 5. Acceptance Criteria & Deliverables

- [ ] Private GitHub remote configured, `main` pushed, and GitHub Actions CI green (`pipeline-check`, `web-check`, `hygiene-check`).
- [ ] GCP `europe-west9` resources provisioned (`french-elections-web-sa`, Artifact Registry, Firestore Native with deny-all client rules verified, versioned GCS export bucket, billing budget alert + `/api/health` uptime check).
- [ ] `v0.2.0` open-data bundle published to `gs://${EXPORT_BUCKET}/v0.2.0/` and `latest/`, linked cleanly from `/[locale]/methode`.
- [ ] Read-only `infra/04-verify-production.sh <PROD_URL>` + live Playwright smoke test pass 100% (zero `Set-Cookie`, CSP + HSTS verified, `firestore_sharded` healthy, live respondent counters clean at `0`).
- [ ] Launch summary and rollback instructions documented in `docs/v0.2.0-launch-report.md` and `docs/changelog.md`.
