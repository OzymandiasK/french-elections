#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 06: Idempotent GCP Workload Identity Federation (Keyless GitHub Actions)
#
# Provisions keyless GitHub Actions OIDC -> GCP Workload Identity Federation
# with ZERO long-lived service-account JSON keys:
#   1. Enables `iamcredentials.googleapis.com` and `sts.googleapis.com`.
#   2. Creates a global Workload Identity Pool (`github-actions-pool`) and
#      GitHub OIDC Provider (`https://token.actions.githubusercontent.com`)
#      locked strictly with `assertion.repository == '<OWNER>/<REPO>'`.
#   3. Creates a least-privilege deployer service account
#      (`french-elections-cd-sa`) with ONLY the minimum roles required for
#      Cloud Build, Artifact Registry, Cloud Run staging/production deploys,
#      open-data export uploads, and read-only IAM verification — with
#      `roles/iam.serviceAccountUser` scoped STRICTLY to the Cloud Run runtime
#      SA (`french-elections-web-sa`) and the regional Cloud Build execution SA
#      (`${PROJECT_NUMBER}-compute@developer.gserviceaccount.com`), NEVER
#      project-wide.
#   4. Binds `roles/iam.workloadIdentityUser` on the deployer SA strictly for
#      `principalSet://iam.googleapis.com/projects/<PROJECT_NUMBER>/locations/global/workloadIdentityPools/<POOL_ID>/attribute.repository/<OWNER>/<REPO>`.
#   5. Prints copy-paste `gh secret set` / `gh variable set` commands and
#      GitHub Environments (`staging`, `production`) configuration steps.
#
# Usage:
#   infra/06-setup-github-wif.sh --github-repo <OWNER/REPO> [options]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
GITHUB_REPO_OVERRIDE=""
POOL_ID="github-actions-pool"
PROVIDER_ID="github-oidc-provider"
DEPLOYER_SA_OVERRIDE=""
DRY_RUN="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Idempotently configures keyless GCP Workload Identity Federation (WIF) for
GitHub Actions OIDC deploys (zero service-account JSON keys).

Options:
  --github-repo <OWNER/REPO>  Target GitHub repository (overrides GITHUB_REPO in config.env).
                              Must match ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ (no wildcards).
  --pool-id <id>              Workload Identity Pool ID (default: github-actions-pool)
  --provider-id <id>          OIDC Provider ID (default: github-oidc-provider)
  --deployer-sa <name>        Deployer service account name
                              (default: DEPLOYER_SA_NAME from config.env or french-elections-cd-sa)
  --config <path>             Path to config.env (default: infra/config.env)
  --dry-run                   Print planned WIF resources, IAM bindings, and gh commands
                              without mutating GCP (safe to run offline)
  -h, --help                  Show this help and exit 0

Examples:
  $(basename "$0") --github-repo octocat/french-elections --dry-run
  $(basename "$0") --github-repo octocat/french-elections --config infra/config.env
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --github-repo)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --github-repo requires an <OWNER/REPO> argument." >&2
        usage >&2
        exit 1
      fi
      GITHUB_REPO_OVERRIDE="$2"
      shift 2
      ;;
    --pool-id)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --pool-id requires a non-empty pool ID." >&2
        usage >&2
        exit 1
      fi
      POOL_ID="$2"
      shift 2
      ;;
    --provider-id)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --provider-id requires a non-empty provider ID." >&2
        usage >&2
        exit 1
      fi
      PROVIDER_ID="$2"
      shift 2
      ;;
    --deployer-sa)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --deployer-sa requires a non-empty service account name." >&2
        usage >&2
        exit 1
      fi
      DEPLOYER_SA_OVERRIDE="$2"
      shift 2
      ;;
    --config)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --config requires a file path argument." >&2
        usage >&2
        exit 1
      fi
      CONFIG_FILE="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN="true"
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "ERROR: Unknown argument: $1" >&2
      usage >&2
      exit 1
      ;;
  esac
done

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "ERROR: Configuration file not found: $CONFIG_FILE" >&2
  echo "Copy infra/config.env.example to infra/config.env and fill in GCP_PROJECT_ID and GITHUB_REPO." >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

GCP_REGION="${GCP_REGION:-europe-west9}"
AR_REPO="${AR_REPO:-french-elections}"
SERVICE_NAME="${SERVICE_NAME:-french-elections-web}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-french-elections-web-sa}"
EXPORT_BUCKET="${EXPORT_BUCKET:-}"
EXPORT_BUCKET_PUBLIC_READ="${EXPORT_BUCKET_PUBLIC_READ:-true}"
NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-}"
NEXT_PUBLIC_EXPORT_BASE_URL="${NEXT_PUBLIC_EXPORT_BASE_URL:-}"
NEXT_PUBLIC_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL:-}"
GITHUB_REPO="${GITHUB_REPO:-}"
DEPLOYER_SA_NAME="${DEPLOYER_SA_NAME:-french-elections-cd-sa}"

if [[ -n "$GITHUB_REPO_OVERRIDE" ]]; then
  GITHUB_REPO="$GITHUB_REPO_OVERRIDE"
fi
if [[ -n "$DEPLOYER_SA_OVERRIDE" ]]; then
  DEPLOYER_SA_NAME="$DEPLOYER_SA_OVERRIDE"
fi

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

if [[ -z "$GITHUB_REPO" ]]; then
  echo "ERROR: GITHUB_REPO must be set in $CONFIG_FILE or supplied via --github-repo <OWNER/REPO>." >&2
  exit 1
fi

# Strict repository lock validation — NEVER allow wildcard (*) or malformed repos.
if [[ ! "$GITHUB_REPO" =~ ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ || "$GITHUB_REPO" == *".."* ]]; then
  echo "ERROR: Invalid GITHUB_REPO '${GITHUB_REPO}'." >&2
  echo "Must strictly match ^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$ (exact OWNER/REPO; wildcards are strictly forbidden)." >&2
  exit 1
fi

if [[ ! "$POOL_ID" =~ ^[a-z0-9]([a-z0-9-]{2,30}[a-z0-9])?$ ]]; then
  echo "ERROR: Invalid --pool-id '${POOL_ID}'. Use 4..32 lowercase letters, digits, and hyphens." >&2
  exit 1
fi

if [[ ! "$PROVIDER_ID" =~ ^[a-z0-9]([a-z0-9-]{2,30}[a-z0-9])?$ ]]; then
  echo "ERROR: Invalid --provider-id '${PROVIDER_ID}'. Use 4..32 lowercase letters, digits, and hyphens." >&2
  exit 1
fi

if [[ ! "$DEPLOYER_SA_NAME" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]]; then
  echo "ERROR: Invalid --deployer-sa '${DEPLOYER_SA_NAME}'. Use 6..30 lowercase letters, digits, and hyphens starting with a letter." >&2
  exit 1
fi

if [[ ! "$SERVICE_ACCOUNT_NAME" =~ ^[a-z][a-z0-9-]{4,28}[a-z0-9]$ ]]; then
  echo "ERROR: Invalid runtime SERVICE_ACCOUNT_NAME '${SERVICE_ACCOUNT_NAME}'." >&2
  exit 1
fi

if [[ "$DEPLOYER_SA_NAME" == "$SERVICE_ACCOUNT_NAME" ]]; then
  echo "ERROR: Deployer SA ('${DEPLOYER_SA_NAME}') must be distinct from the Cloud Run runtime SA ('${SERVICE_ACCOUNT_NAME}')." >&2
  exit 1
fi

if [[ "$DRY_RUN" == "false" ]] && ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not in PATH." >&2
  exit 1
fi

DEPLOYER_SA_EMAIL="${DEPLOYER_SA_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
RUNTIME_SA_EMAIL="${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"
STAGING_SERVICE_NAME="${SERVICE_NAME}-staging"
ISSUER_URI="https://token.actions.githubusercontent.com"
ATTRIBUTE_MAPPING="google.subject=assertion.sub,attribute.actor=assertion.actor,attribute.repository=assertion.repository,attribute.repository_owner=assertion.repository_owner,attribute.ref=assertion.ref,attribute.environment=assertion.environment"
# Strict repository lock: only OIDC tokens issued for this exact repository are accepted.
# Optional hardening: operators may further restrict by branch/tag/environment, e.g.:
#   assertion.repository == '<OWNER>/<REPO>' && (assertion.ref == 'refs/heads/main' || assertion.ref.startsWith('refs/tags/v') || assertion.environment in ['staging', 'production'])
ATTRIBUTE_CONDITION="assertion.repository == '${GITHUB_REPO}'"

if [[ -n "$NEXT_PUBLIC_EXPORT_BASE_URL" ]]; then
  EFFECTIVE_EXPORT_BASE_URL="${NEXT_PUBLIC_EXPORT_BASE_URL}"
elif [[ "$EXPORT_BUCKET_PUBLIC_READ" == "true" && -n "$EXPORT_BUCKET" ]]; then
  EFFECTIVE_EXPORT_BASE_URL="https://storage.googleapis.com/${EXPORT_BUCKET}"
else
  EFFECTIVE_EXPORT_BASE_URL=""
fi

# Minimum project-level roles for the deployer SA.
# Note:
#   - `roles/cloudbuild.builds.builder` enables Cloud Build source staging bucket
#     access during `gcloud builds submit` without granting project-wide
#     `roles/storage.admin`.
#   - `roles/iam.serviceAccountUser` is NEVER bound project-wide; it is bound
#     strictly on `${RUNTIME_SA_EMAIL}` (Cloud Run runtime) and
#     `${PROJECT_NUMBER}-compute@developer.gserviceaccount.com` (regional Cloud
#     Build execution) below.
#   - `roles/storage.objectAdmin` is scoped strictly to `gs://${EXPORT_BUCKET}`.
DEPLOYER_PROJECT_ROLES=(
  "roles/run.admin"
  "roles/cloudbuild.builds.editor"
  "roles/cloudbuild.builds.builder"
  "roles/serviceusage.serviceUsageConsumer"
  "roles/logging.viewer"
)

print_github_setup_instructions() {
  local project_number="$1"
  local wif_provider_resource="projects/${project_number}/locations/global/workloadIdentityPools/${POOL_ID}/providers/${PROVIDER_ID}"

  cat <<EOF

===============================================================================
GitHub Actions Keyless CD Setup (copy-paste commands for ${GITHUB_REPO})
===============================================================================

1) Set repository secrets (NO GCP JSON keys — WIF OIDC identifiers only):
   gh secret set GCP_WIF_PROVIDER --repo "${GITHUB_REPO}" --body "${wif_provider_resource}"
   gh secret set GCP_DEPLOYER_SA  --repo "${GITHUB_REPO}" --body "${DEPLOYER_SA_EMAIL}"

2) Set repository variables:
   gh variable set GCP_PROJECT_ID --repo "${GITHUB_REPO}" --body "${GCP_PROJECT_ID}"
   gh variable set GCP_REGION     --repo "${GITHUB_REPO}" --body "${GCP_REGION}"
   gh variable set EXPORT_BUCKET  --repo "${GITHUB_REPO}" --body "${EXPORT_BUCKET:-<your-export-bucket>}"
   gh variable set NEXT_PUBLIC_SITE_URL        --repo "${GITHUB_REPO}" --body "${NEXT_PUBLIC_SITE_URL:-<https://your-domain-or-run-app-url>}"
   gh variable set NEXT_PUBLIC_EXPORT_BASE_URL --repo "${GITHUB_REPO}" --body "${EFFECTIVE_EXPORT_BASE_URL:-<https://storage.googleapis.com/your-export-bucket>}"
   gh variable set NEXT_PUBLIC_CONTACT_EMAIL   --repo "${GITHUB_REPO}" --body "${NEXT_PUBLIC_CONTACT_EMAIL:-<contact@example.fr>}"

3) Configure GitHub Environments (GitHub UI -> Settings -> Environments):
   - Create environment: \`staging\`
     * Used by \`deploy-staging\` (--private Cloud Run + IAM-authenticated verify).
     * Optional: restrict deployment branches/tags to \`main\` and \`v*\`.
   - Create environment: \`production\`
     * Enable "Required reviewers" and add yourself (or release maintainers) so
       every \`v*\` release tag pauses for explicit human approval after staging
       verification passes!
     * Optional: restrict deployment branches/tags to \`main\` and \`v*\`.

4) Optional stricter OIDC branch/environment condition:
   The provider is currently locked strictly to \`${ATTRIBUTE_CONDITION}\`.
   To additionally restrict token exchange to \`main\`, \`v*\` tags, or the
   \`staging\`/\`production\` GitHub Environments, run:
     gcloud iam workload-identity-pools providers update-oidc "${PROVIDER_ID}" \\
       --project="${GCP_PROJECT_ID}" \\
       --location="global" \\
       --workload-identity-pool="${POOL_ID}" \\
       --attribute-condition="assertion.repository == '${GITHUB_REPO}' && (assertion.ref == 'refs/heads/main' || assertion.ref.startsWith('refs/tags/v') || assertion.environment in ['staging', 'production'])"
===============================================================================
EOF
}

echo "==> WIF & Deployer SA Configuration"
echo "    PROJECT_ID          : ${GCP_PROJECT_ID} (${GCP_REGION})"
echo "    GITHUB_REPO         : ${GITHUB_REPO}"
echo "    WIF_POOL_ID         : ${POOL_ID} (location=global)"
echo "    WIF_PROVIDER_ID     : ${PROVIDER_ID}"
echo "    ATTRIBUTE_CONDITION : ${ATTRIBUTE_CONDITION}"
echo "    DEPLOYER_SA         : ${DEPLOYER_SA_EMAIL}"
echo "    RUNTIME_SA          : ${RUNTIME_SA_EMAIL} (strict roles/iam.serviceAccountUser target)"
echo "    AR_REPO             : ${GCP_REGION}/${AR_REPO}"
echo "    EXPORT_BUCKET       : ${EXPORT_BUCKET:-<not set; bucket IAM skipped>}"
echo "    DRY_RUN             : ${DRY_RUN}"

if [[ "$DRY_RUN" == "true" ]]; then
  PLACEHOLDER_NUM="<PROJECT_NUMBER>"
  PLACEHOLDER_PRINCIPAL="principalSet://iam.googleapis.com/projects/${PLACEHOLDER_NUM}/locations/global/workloadIdentityPools/${POOL_ID}/attribute.repository/${GITHUB_REPO}"
  echo ""
  echo "[dry-run] Step 1/5: Verify project number & enable WIF APIs:"
  echo "  gcloud projects describe \"${GCP_PROJECT_ID}\" --format='value(projectNumber)'"
  echo "  gcloud services enable iamcredentials.googleapis.com sts.googleapis.com --project=\"${GCP_PROJECT_ID}\""
  echo ""
  echo "[dry-run] Step 2/5: Create/reconcile global WIF pool & GitHub OIDC provider:"
  echo "  gcloud iam workload-identity-pools create \"${POOL_ID}\" --project=\"${GCP_PROJECT_ID}\" --location=\"global\" --display-name=\"GitHub Actions OIDC Pool\""
  echo "  gcloud iam workload-identity-pools providers create-oidc \"${PROVIDER_ID}\" \\"
  echo "    --project=\"${GCP_PROJECT_ID}\" --location=\"global\" --workload-identity-pool=\"${POOL_ID}\" \\"
  echo "    --display-name=\"GitHub Actions OIDC Provider\" \\"
  echo "    --issuer-uri=\"${ISSUER_URI}\" \\"
  echo "    --attribute-mapping=\"${ATTRIBUTE_MAPPING}\" \\"
  echo "    --attribute-condition=\"${ATTRIBUTE_CONDITION}\""
  echo ""
  echo "[dry-run] Step 3/5: Create deployer SA (${DEPLOYER_SA_EMAIL}) & least-privilege IAM:"
  echo "  gcloud iam service-accounts create \"${DEPLOYER_SA_NAME}\" --project=\"${GCP_PROJECT_ID}\" --display-name=\"France 2027 GitHub Actions CD Deployer\""
  for role in "${DEPLOYER_PROJECT_ROLES[@]}"; do
    echo "  gcloud projects add-iam-policy-binding \"${GCP_PROJECT_ID}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"${role}\" --condition=None"
  done
  echo "  gcloud artifacts repositories add-iam-policy-binding \"${AR_REPO}\" --project=\"${GCP_PROJECT_ID}\" --location=\"${GCP_REGION}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"roles/artifactregistry.writer\""
  if [[ -n "$EXPORT_BUCKET" ]]; then
    echo "  gcloud storage buckets add-iam-policy-binding \"gs://${EXPORT_BUCKET}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"roles/storage.objectAdmin\""
  fi
  echo "  gcloud iam service-accounts add-iam-policy-binding \"${RUNTIME_SA_EMAIL}\" --project=\"${GCP_PROJECT_ID}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"roles/iam.serviceAccountUser\" --condition=None"
  echo "  # (If default Compute / Cloud Build SA exists): gcloud iam service-accounts add-iam-policy-binding \"${PLACEHOLDER_NUM}-compute@developer.gserviceaccount.com\" --project=\"${GCP_PROJECT_ID}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"roles/iam.serviceAccountUser\" --condition=None"
  echo "  # (If ${STAGING_SERVICE_NAME} exists): gcloud run services add-iam-policy-binding \"${STAGING_SERVICE_NAME}\" --project=\"${GCP_PROJECT_ID}\" --region=\"${GCP_REGION}\" --member=\"serviceAccount:${DEPLOYER_SA_EMAIL}\" --role=\"roles/run.invoker\""
  echo ""
  echo "[dry-run] Step 4/5: Bind roles/iam.workloadIdentityUser strictly to ${GITHUB_REPO}:"
  echo "  gcloud iam service-accounts add-iam-policy-binding \"${DEPLOYER_SA_EMAIL}\" --project=\"${GCP_PROJECT_ID}\" --member=\"${PLACEHOLDER_PRINCIPAL}\" --role=\"roles/iam.workloadIdentityUser\" --condition=None"
  echo ""
  echo "[dry-run] Step 5/5: GitHub Actions configuration commands preview:"
  print_github_setup_instructions "$PLACEHOLDER_NUM"
  exit 0
fi

echo "==> [1/5] Verifying GCP project (${GCP_PROJECT_ID}) & enabling WIF APIs"
if ! PROJECT_NUMBER="$(gcloud projects describe "$GCP_PROJECT_ID" --format='value(projectNumber)' 2>/dev/null)" || [[ -z "$PROJECT_NUMBER" ]]; then
  echo "ERROR: GCP project '${GCP_PROJECT_ID}' does not exist or you lack access." >&2
  exit 1
fi
echo "    Project verified: ${GCP_PROJECT_ID} (projectNumber=${PROJECT_NUMBER})"

gcloud services enable \
  iamcredentials.googleapis.com \
  sts.googleapis.com \
  --project="$GCP_PROJECT_ID"

echo "==> [2/5] Provisioning global WIF pool (${POOL_ID}) & GitHub OIDC provider (${PROVIDER_ID})"
if gcloud iam workload-identity-pools describe "$POOL_ID" \
  --project="$GCP_PROJECT_ID" \
  --location="global" >/dev/null 2>&1; then
  echo "    Workload Identity Pool '${POOL_ID}' already exists — reusing."
else
  gcloud iam workload-identity-pools create "$POOL_ID" \
    --project="$GCP_PROJECT_ID" \
    --location="global" \
    --display-name="GitHub Actions OIDC Pool" \
    --description="Keyless GitHub Actions OIDC pool for France 2027 (${GITHUB_REPO})."
fi

if gcloud iam workload-identity-pools providers describe "$PROVIDER_ID" \
  --project="$GCP_PROJECT_ID" \
  --location="global" \
  --workload-identity-pool="$POOL_ID" >/dev/null 2>&1; then
  echo "    OIDC Provider '${PROVIDER_ID}' already exists — reconciling attribute mapping & strict repo condition."
  gcloud iam workload-identity-pools providers update-oidc "$PROVIDER_ID" \
    --project="$GCP_PROJECT_ID" \
    --location="global" \
    --workload-identity-pool="$POOL_ID" \
    --issuer-uri="$ISSUER_URI" \
    --attribute-mapping="$ATTRIBUTE_MAPPING" \
    --attribute-condition="$ATTRIBUTE_CONDITION"
else
  gcloud iam workload-identity-pools providers create-oidc "$PROVIDER_ID" \
    --project="$GCP_PROJECT_ID" \
    --location="global" \
    --workload-identity-pool="$POOL_ID" \
    --display-name="GitHub Actions OIDC Provider" \
    --description="GitHub OIDC provider locked strictly to ${GITHUB_REPO}." \
    --issuer-uri="$ISSUER_URI" \
    --attribute-mapping="$ATTRIBUTE_MAPPING" \
    --attribute-condition="$ATTRIBUTE_CONDITION"
fi

echo "==> [3/5] Provisioning least-privilege deployer SA (${DEPLOYER_SA_EMAIL}) & IAM bindings"
if gcloud iam service-accounts describe "$DEPLOYER_SA_EMAIL" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "    Deployer SA '${DEPLOYER_SA_EMAIL}' already exists — reconciling IAM roles."
else
  gcloud iam service-accounts create "$DEPLOYER_SA_NAME" \
    --project="$GCP_PROJECT_ID" \
    --display-name="France 2027 GitHub Actions CD Deployer" \
    --description="Keyless least-privilege CD deployer for ${GITHUB_REPO} (zero JSON keys)."
fi

for role in "${DEPLOYER_PROJECT_ROLES[@]}"; do
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="$role" \
    --condition=None \
    --quiet >/dev/null
done
echo "    Bound minimum project roles: ${DEPLOYER_PROJECT_ROLES[*]}"

# Scope Artifact Registry writer strictly to the europe-west9 AR repo when it exists.
if gcloud artifacts repositories describe "$AR_REPO" \
  --project="$GCP_PROJECT_ID" \
  --location="$GCP_REGION" >/dev/null 2>&1; then
  gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" \
    --project="$GCP_PROJECT_ID" \
    --location="$GCP_REGION" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="roles/artifactregistry.writer" \
    --quiet >/dev/null
  echo "    Bound roles/artifactregistry.writer strictly on repo ${GCP_REGION}/${AR_REPO}."
else
  echo "    NOTE: Artifact Registry repo '${GCP_REGION}/${AR_REPO}' not found yet; binding project-level roles/artifactregistry.writer."
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="roles/artifactregistry.writer" \
    --condition=None \
    --quiet >/dev/null
fi

# Scope export bucket objectAdmin strictly to gs://${EXPORT_BUCKET} when configured.
if [[ -n "$EXPORT_BUCKET" ]]; then
  if gcloud storage buckets describe "gs://${EXPORT_BUCKET}" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
    gcloud storage buckets add-iam-policy-binding "gs://${EXPORT_BUCKET}" \
      --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
      --role="roles/storage.objectAdmin" \
      --quiet >/dev/null
    echo "    Bound roles/storage.objectAdmin strictly on gs://${EXPORT_BUCKET}."
  else
    echo "    WARNING: Export bucket gs://${EXPORT_BUCKET} does not exist yet — run infra/01-bootstrap-gcp.sh then re-run this script to bind bucket IAM." >&2
  fi
else
  echo "    EXPORT_BUCKET not set in ${CONFIG_FILE} — skipping export bucket IAM binding."
fi

# If the default Cloud Build source staging bucket already exists, grant explicit objectAdmin on it.
CLOUDBUILD_STAGING_BUCKET="${GCP_PROJECT_ID}_cloudbuild"
if gcloud storage buckets describe "gs://${CLOUDBUILD_STAGING_BUCKET}" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud storage buckets add-iam-policy-binding "gs://${CLOUDBUILD_STAGING_BUCKET}" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="roles/storage.objectAdmin" \
    --quiet >/dev/null
  echo "    Bound roles/storage.objectAdmin on Cloud Build staging bucket gs://${CLOUDBUILD_STAGING_BUCKET}."
fi

# Bind roles/iam.serviceAccountUser STRICTLY on the Cloud Run runtime SA (NEVER project-wide).
if ! gcloud iam service-accounts describe "$RUNTIME_SA_EMAIL" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "ERROR: Runtime service account '${RUNTIME_SA_EMAIL}' does not exist yet." >&2
  echo "Run infra/01-bootstrap-gcp.sh first so roles/iam.serviceAccountUser can be scoped strictly to ${RUNTIME_SA_EMAIL}." >&2
  exit 1
fi

gcloud iam service-accounts add-iam-policy-binding "$RUNTIME_SA_EMAIL" \
  --project="$GCP_PROJECT_ID" \
  --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
  --role="roles/iam.serviceAccountUser" \
  --condition=None \
  --quiet >/dev/null
echo "    Bound roles/iam.serviceAccountUser STRICTLY on runtime SA ${RUNTIME_SA_EMAIL}."

# Bind roles/iam.serviceAccountUser STRICTLY on the default Compute Engine SA
# used by regional Cloud Build (`gcloud builds submit --region=europe-west9`)
# on post-2024 GCP projects — still NEVER project-wide.
DEFAULT_COMPUTE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
if gcloud iam service-accounts describe "$DEFAULT_COMPUTE_SA" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  gcloud iam service-accounts add-iam-policy-binding "$DEFAULT_COMPUTE_SA" \
    --project="$GCP_PROJECT_ID" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="roles/iam.serviceAccountUser" \
    --condition=None \
    --quiet >/dev/null
  echo "    Bound roles/iam.serviceAccountUser STRICTLY on Cloud Build execution SA ${DEFAULT_COMPUTE_SA}."
else
  echo "    Default Compute / Cloud Build SA (${DEFAULT_COMPUTE_SA}) not present in this project — skipped cleanly."
fi

# Bind roles/run.invoker on private staging service if it already exists
# (roles/run.admin already includes run.routes.invoke for --gcloud-identity-token).
if gcloud run services describe "$STAGING_SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" >/dev/null 2>&1; then
  gcloud run services add-iam-policy-binding "$STAGING_SERVICE_NAME" \
    --project="$GCP_PROJECT_ID" \
    --region="$GCP_REGION" \
    --member="serviceAccount:${DEPLOYER_SA_EMAIL}" \
    --role="roles/run.invoker" \
    --quiet >/dev/null
  echo "    Bound roles/run.invoker on staging service ${STAGING_SERVICE_NAME}."
else
  echo "    Staging service '${STAGING_SERVICE_NAME}' not yet deployed (roles/run.admin already permits IAM-authenticated --gcloud-identity-token verification)."
fi

echo "==> [4/5] Binding roles/iam.workloadIdentityUser strictly for ${GITHUB_REPO}"
WIF_PRINCIPAL_SET="principalSet://iam.googleapis.com/projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/${POOL_ID}/attribute.repository/${GITHUB_REPO}"
gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER_SA_EMAIL" \
  --project="$GCP_PROJECT_ID" \
  --member="$WIF_PRINCIPAL_SET" \
  --role="roles/iam.workloadIdentityUser" \
  --condition=None \
  --quiet >/dev/null
echo "    Bound roles/iam.workloadIdentityUser -> ${WIF_PRINCIPAL_SET}"

echo "==> [5/5] WIF bootstrap complete! Next: configure GitHub Actions secrets, variables, and environments."
print_github_setup_instructions "$PROJECT_NUMBER"
