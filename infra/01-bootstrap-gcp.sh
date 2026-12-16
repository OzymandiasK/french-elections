#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 01: Idempotent GCP `europe-west9` (Paris) Infrastructure Bootstrap
#
# Provisions:
#   1. Required GCP APIs (Cloud Run, Artifact Registry, Firestore, Storage,
#      Cloud Build, IAM, plus optional reCAPTCHA Enterprise, Cloud Billing
#      Budgets when BUDGET_ALERT_AMOUNT + GCP_BILLING_ACCOUNT are set, and
#      Cloud Monitoring when MONITORING_ENABLED=true).
#   2. Least-privilege Cloud Run runtime service account (`french-elections-web-sa`)
#      with ONLY `roles/datastore.user` (+ `roles/recaptchaenterprise.agent`
#      when RECAPTCHA_ENTERPRISE_ENABLED=true), plus least-privilege Cloud Build
#      build SA roles (`roles/artifactregistry.writer`, `roles/logging.logWriter`,
#      `roles/storage.objectAdmin`) on the default Compute Engine SA
#      (`${PROJECT_NUMBER}-compute@developer.gserviceaccount.com`) and, when
#      present, the legacy Cloud Build SA (`${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com`).
#   3. `europe-west9` Artifact Registry Docker repository (`french-elections`)
#      with cleanup policy retaining the 5 most recent image versions.
#   4. `europe-west9` Firestore Native database (skips cleanly if present).
#   5. `europe-west9` Cloud Storage open-data export bucket with uniform
#      bucket-level access, object versioning, GET/HEAD CORS, lifecycle keeping
#      3 noncurrent versions, and configurable public read.
#   6. Optional idempotent GCP Billing Budget Alert scoped to
#      `projects/${PROJECT_NUMBER}` at 50% / 90% / 100% monthly spend thresholds.
#
# Usage:
#   cp infra/config.env.example infra/config.env  # fill in project & bucket
#   infra/01-bootstrap-gcp.sh [--config path/to/config.env]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"

usage() {
  cat <<EOF
Usage: $(basename "$0") [--config <path>]

Bootstraps idempotent GCP europe-west9 infrastructure for french-elections:
  - Enables required APIs (plus optional reCAPTCHA, Billing Budgets, Monitoring)
  - Provisions least-privilege Cloud Run runtime SA and Cloud Build build SA IAM
  - Creates/reconciles Artifact Registry repo (5-version cleanup policy)
  - Initializes Firestore Native database in europe-west9
  - Creates/reconciles versioned open-data export GCS bucket
  - Optionally creates a monthly GCP Billing Budget Alert (50% / 90% / 100%)

Options:
  --config <path>   Path to config.env (default: infra/config.env)
  -h, --help        Show this help and exit 0
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --config requires a file path argument." >&2
        usage >&2
        exit 1
      fi
      CONFIG_FILE="$2"
      shift 2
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
  echo "Copy infra/config.env.example to infra/config.env and fill in GCP_PROJECT_ID and EXPORT_BUCKET." >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

GCP_REGION="${GCP_REGION:-europe-west9}"
GCP_BILLING_ACCOUNT="${GCP_BILLING_ACCOUNT:-}"
AR_REPO="${AR_REPO:-french-elections}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-french-elections-web-sa}"
FIRESTORE_DATABASE_ID="${FIRESTORE_DATABASE_ID:-(default)}"
EXPORT_BUCKET_PUBLIC_READ="${EXPORT_BUCKET_PUBLIC_READ:-true}"
RECAPTCHA_ENTERPRISE_ENABLED="${RECAPTCHA_ENTERPRISE_ENABLED:-false}"
BUDGET_ALERT_AMOUNT="${BUDGET_ALERT_AMOUNT:-}"
BUDGET_ALERT_CURRENCY="${BUDGET_ALERT_CURRENCY:-EUR}"
BUDGET_ALERT_DISPLAY_NAME="${BUDGET_ALERT_DISPLAY_NAME:-french-elections-monthly-budget}"
MONITORING_ENABLED="${MONITORING_ENABLED:-false}"

validate_bool() {
  local name="$1"
  local value="$2"
  if [[ "$value" != "true" && "$value" != "false" ]]; then
    echo "ERROR: ${name} must be 'true' or 'false' (got: '${value}')" >&2
    exit 1
  fi
}

validate_bool "EXPORT_BUCKET_PUBLIC_READ" "$EXPORT_BUCKET_PUBLIC_READ"
validate_bool "RECAPTCHA_ENTERPRISE_ENABLED" "$RECAPTCHA_ENTERPRISE_ENABLED"
validate_bool "MONITORING_ENABLED" "$MONITORING_ENABLED"

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

if [[ -z "${EXPORT_BUCKET:-}" ]]; then
  echo "ERROR: EXPORT_BUCKET must be set in $CONFIG_FILE" >&2
  exit 1
fi

BUDGET_STEP_ENABLED="false"
BUDGET_SKIP_REASON="BUDGET_ALERT_AMOUNT not set"
if [[ -n "$BUDGET_ALERT_AMOUNT" ]]; then
  if [[ ! "$BUDGET_ALERT_AMOUNT" =~ ^[0-9]+(\.[0-9]{1,2})?$ ]] || [[ "$BUDGET_ALERT_AMOUNT" =~ ^0+(\.0+)?$ ]]; then
    echo "ERROR: BUDGET_ALERT_AMOUNT must be a positive number (e.g. '20' or '20.50'), got: '${BUDGET_ALERT_AMOUNT}'" >&2
    exit 1
  fi
  if [[ -n "$BUDGET_ALERT_CURRENCY" && ! "$BUDGET_ALERT_CURRENCY" =~ ^[A-Z]{3}$ ]]; then
    echo "ERROR: BUDGET_ALERT_CURRENCY must be a 3-letter uppercase ISO currency code (e.g. EUR, USD), got: '${BUDGET_ALERT_CURRENCY}'" >&2
    exit 1
  fi
  if [[ -z "$BUDGET_ALERT_DISPLAY_NAME" || ${#BUDGET_ALERT_DISPLAY_NAME} -gt 60 ]]; then
    echo "ERROR: BUDGET_ALERT_DISPLAY_NAME must be 1..60 characters (got ${#BUDGET_ALERT_DISPLAY_NAME})." >&2
    exit 1
  fi
  if [[ -z "$GCP_BILLING_ACCOUNT" ]]; then
    echo "WARNING: BUDGET_ALERT_AMOUNT=${BUDGET_ALERT_AMOUNT} is set, but GCP_BILLING_ACCOUNT is empty — skipping optional GCP Billing Budget Alert." >&2
    BUDGET_SKIP_REASON="GCP_BILLING_ACCOUNT not set"
  else
    BUDGET_STEP_ENABLED="true"
  fi
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not in PATH." >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

SA_EMAIL="${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

echo "==> [1/7] Verifying GCP project (${GCP_PROJECT_ID}), project number & billing"
if ! PROJECT_NUMBER="$(gcloud projects describe "$GCP_PROJECT_ID" --format='value(projectNumber)' 2>/dev/null)" || [[ -z "$PROJECT_NUMBER" ]]; then
  echo "ERROR: GCP project '${GCP_PROJECT_ID}' does not exist or you lack access." >&2
  echo "Create it first with: gcloud projects create ${GCP_PROJECT_ID} --name=\"France 2027 Bas les masques\"" >&2
  exit 1
fi
echo "    Project verified: ${GCP_PROJECT_ID} (projectNumber=${PROJECT_NUMBER})"

if [[ -n "$GCP_BILLING_ACCOUNT" ]]; then
  CURRENT_BILLING="$(gcloud billing projects describe "$GCP_PROJECT_ID" --format='value(billingAccountName)' 2>/dev/null || true)"
  if [[ -z "$CURRENT_BILLING" ]]; then
    echo "    Linking billing account ${GCP_BILLING_ACCOUNT} -> ${GCP_PROJECT_ID}"
    gcloud billing projects link "$GCP_PROJECT_ID" --billing-account="$GCP_BILLING_ACCOUNT"
  else
    echo "    Billing already linked (${CURRENT_BILLING}) — skipping."
  fi
fi

echo "==> [2/7] Enabling required GCP APIs in ${GCP_PROJECT_ID}"
APIS=(
  "run.googleapis.com"
  "artifactregistry.googleapis.com"
  "firestore.googleapis.com"
  "storage.googleapis.com"
  "cloudbuild.googleapis.com"
  "iam.googleapis.com"
)
if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
  APIS+=("recaptchaenterprise.googleapis.com")
fi
if [[ "$BUDGET_STEP_ENABLED" == "true" ]]; then
  APIS+=("billingbudgets.googleapis.com")
fi
if [[ "$MONITORING_ENABLED" == "true" ]]; then
  APIS+=("monitoring.googleapis.com")
fi
gcloud services enable "${APIS[@]}" --project="$GCP_PROJECT_ID"

echo "==> [3/7] Provisioning least-privilege runtime SA (${SA_EMAIL}) & Cloud Build SA IAM"
if gcloud iam service-accounts describe "$SA_EMAIL" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "    Service account ${SA_EMAIL} already exists — skipping creation."
else
  gcloud iam service-accounts create "$SERVICE_ACCOUNT_NAME" \
    --project="$GCP_PROJECT_ID" \
    --display-name="France 2027 Cloud Run Runtime SA" \
    --description="Least-privilege runtime identity for french-elections-web (Firestore anonymous counters only)."
fi

gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/datastore.user" \
  --condition=None \
  --quiet >/dev/null

if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
  echo "    Granting roles/recaptchaenterprise.agent to ${SA_EMAIL} (RECAPTCHA_ENTERPRISE_ENABLED=true)"
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/recaptchaenterprise.agent" \
    --condition=None \
    --quiet >/dev/null
fi

# Grant least-privilege Cloud Build roles so `gcloud builds submit` succeeds on
# post-2024 GCP projects (default Compute Engine SA) as well as projects where
# the legacy Cloud Build service account is present.
CLOUDBUILD_ROLES=(
  "roles/artifactregistry.writer"
  "roles/logging.logWriter"
  "roles/storage.objectAdmin"
)
DEFAULT_COMPUTE_SA="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
LEGACY_CLOUDBUILD_SA="${PROJECT_NUMBER}@cloudbuild.gserviceaccount.com"

for role in "${CLOUDBUILD_ROLES[@]}"; do
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${DEFAULT_COMPUTE_SA}" \
    --role="$role" \
    --condition=None \
    --quiet >/dev/null
done
echo "    Granted Cloud Build roles (${CLOUDBUILD_ROLES[*]}) to ${DEFAULT_COMPUTE_SA}."

# Legacy Cloud Build SA may be absent on brand-new projects (post-2024 GCP change)
# or exist as a Google-managed service agent outside project-local IAM describe.
LEGACY_CLOUDBUILD_BOUND="false"
if gcloud iam service-accounts describe "$LEGACY_CLOUDBUILD_SA" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  for role in "${CLOUDBUILD_ROLES[@]}"; do
    gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
      --member="serviceAccount:${LEGACY_CLOUDBUILD_SA}" \
      --role="$role" \
      --condition=None \
      --quiet >/dev/null
  done
  LEGACY_CLOUDBUILD_BOUND="true"
else
  LEGACY_MISSING="false"
  for role in "${CLOUDBUILD_ROLES[@]}"; do
    if ! ERR_OUT="$(gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
      --member="serviceAccount:${LEGACY_CLOUDBUILD_SA}" \
      --role="$role" \
      --condition=None \
      --quiet 2>&1 >/dev/null)"; then
      if grep -qiE "does not exist|not found|invalid" <<<"$ERR_OUT"; then
        LEGACY_MISSING="true"
        break
      fi
      echo "ERROR: Failed granting ${role} to ${LEGACY_CLOUDBUILD_SA}: ${ERR_OUT}" >&2
      exit 1
    fi
  done
  if [[ "$LEGACY_MISSING" == "false" ]]; then
    LEGACY_CLOUDBUILD_BOUND="true"
  fi
fi

if [[ "$LEGACY_CLOUDBUILD_BOUND" == "true" ]]; then
  echo "    Granted Cloud Build roles (${CLOUDBUILD_ROLES[*]}) to legacy SA ${LEGACY_CLOUDBUILD_SA}."
else
  echo "    Legacy Cloud Build SA (${LEGACY_CLOUDBUILD_SA}) not present in this project — skipped cleanly."
fi

echo "==> [4/7] Provisioning Artifact Registry repo (${GCP_REGION}/${AR_REPO})"
if gcloud artifacts repositories describe "$AR_REPO" \
  --project="$GCP_PROJECT_ID" \
  --location="$GCP_REGION" >/dev/null 2>&1; then
  echo "    Artifact Registry repository '${AR_REPO}' already exists — updating cleanup policy."
else
  gcloud artifacts repositories create "$AR_REPO" \
    --project="$GCP_PROJECT_ID" \
    --location="$GCP_REGION" \
    --repository-format=docker \
    --description="Docker images for France 2027 — Bas les masques (europe-west9)" \
    --labels="app=french-elections,env=prod,phase=phase3"
fi

cat >"${TMP_DIR}/ar-cleanup-policy.json" <<'EOF'
[
  {
    "name": "delete-stale-images",
    "action": {
      "type": "Delete"
    },
    "condition": {
      "tagState": "ANY",
      "olderThan": "86400s"
    }
  },
  {
    "name": "keep-5-recent-versions",
    "action": {
      "type": "Keep"
    },
    "mostRecentVersions": {
      "keepCount": 5
    }
  }
]
EOF

gcloud artifacts repositories set-cleanup-policies "$AR_REPO" \
  --project="$GCP_PROJECT_ID" \
  --location="$GCP_REGION" \
  --policy="${TMP_DIR}/ar-cleanup-policy.json" \
  --no-dry-run

echo "==> [5/7] Provisioning Firestore Native database (${FIRESTORE_DATABASE_ID} in ${GCP_REGION})"
if gcloud firestore databases describe \
  --project="$GCP_PROJECT_ID" \
  --database="$FIRESTORE_DATABASE_ID" >/dev/null 2>&1; then
  EXISTING_LOC="$(gcloud firestore databases describe \
    --project="$GCP_PROJECT_ID" \
    --database="$FIRESTORE_DATABASE_ID" \
    --format='value(locationId)')"
  echo "    Firestore database '${FIRESTORE_DATABASE_ID}' already exists in '${EXISTING_LOC}' — skipping creation."
else
  gcloud firestore databases create \
    --project="$GCP_PROJECT_ID" \
    --database="$FIRESTORE_DATABASE_ID" \
    --location="$GCP_REGION" \
    --type=firestore-native
fi

echo "==> [6/7] Provisioning Cloud Storage open-data export bucket (gs://${EXPORT_BUCKET})"
if gcloud storage buckets describe "gs://${EXPORT_BUCKET}" --project="$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "    Bucket gs://${EXPORT_BUCKET} already exists — reconciling security, versioning, CORS, and lifecycle."
else
  if [[ "$EXPORT_BUCKET_PUBLIC_READ" == "true" ]]; then
    PAP_FLAG="--public-access-prevention=inherited"
  else
    PAP_FLAG="--public-access-prevention"
  fi
  gcloud storage buckets create "gs://${EXPORT_BUCKET}" \
    --project="$GCP_PROJECT_ID" \
    --location="$GCP_REGION" \
    --default-storage-class=STANDARD \
    --uniform-bucket-level-access \
    "$PAP_FLAG"
fi

cat >"${TMP_DIR}/gcs-cors.json" <<'EOF'
[
  {
    "origin": ["*"],
    "method": ["GET", "HEAD"],
    "responseHeader": ["Content-Type", "Content-Length", "ETag", "Cache-Control"],
    "maxAgeSeconds": 3600
  }
]
EOF

cat >"${TMP_DIR}/gcs-lifecycle.json" <<'EOF'
{
  "rule": [
    {
      "action": {
        "type": "Delete"
      },
      "condition": {
        "numNewerVersions": 3,
        "isLive": false
      }
    }
  ]
}
EOF

gcloud storage buckets update "gs://${EXPORT_BUCKET}" \
  --uniform-bucket-level-access \
  --versioning \
  --cors-file="${TMP_DIR}/gcs-cors.json" \
  --lifecycle-file="${TMP_DIR}/gcs-lifecycle.json" \
  --update-labels="app=french-elections,env=prod,phase=phase3"

if [[ "$EXPORT_BUCKET_PUBLIC_READ" == "true" ]]; then
  gcloud storage buckets update "gs://${EXPORT_BUCKET}" --no-public-access-prevention
  gcloud storage buckets add-iam-policy-binding "gs://${EXPORT_BUCKET}" \
    --member="allUsers" \
    --role="roles/storage.objectViewer" \
    --quiet >/dev/null
  echo "    Public open-data read enabled (allUsers -> roles/storage.objectViewer)."
else
  gcloud storage buckets update "gs://${EXPORT_BUCKET}" --public-access-prevention
  gcloud storage buckets remove-iam-policy-binding "gs://${EXPORT_BUCKET}" \
    --member="allUsers" \
    --role="roles/storage.objectViewer" \
    --quiet >/dev/null 2>&1 || true
  echo "    Bucket kept private (public access prevention enforced)."
fi

BUDGET_STATUS="disabled (${BUDGET_SKIP_REASON})"
echo "==> [7/7] Optional GCP Billing Budget Alert"
if [[ "$BUDGET_STEP_ENABLED" == "true" ]]; then
  EXISTING_BUDGETS="$(gcloud billing budgets list \
    --billing-account="$GCP_BILLING_ACCOUNT" \
    --format='value(displayName)')"
  if [[ -n "$EXISTING_BUDGETS" ]] && grep -Fxq -- "$BUDGET_ALERT_DISPLAY_NAME" <<<"$EXISTING_BUDGETS"; then
    echo "    Billing budget '${BUDGET_ALERT_DISPLAY_NAME}' already exists on ${GCP_BILLING_ACCOUNT} — skipping creation."
    BUDGET_STATUS="present (${BUDGET_ALERT_DISPLAY_NAME})"
  else
    BUDGET_AMOUNT_SPEC="${BUDGET_ALERT_AMOUNT}${BUDGET_ALERT_CURRENCY}"
    echo "    Creating monthly budget '${BUDGET_ALERT_DISPLAY_NAME}' (${BUDGET_AMOUNT_SPEC}) scoped to projects/${PROJECT_NUMBER} at 50% / 90% / 100%."
    gcloud billing budgets create \
      --billing-account="$GCP_BILLING_ACCOUNT" \
      --display-name="$BUDGET_ALERT_DISPLAY_NAME" \
      --budget-amount="$BUDGET_AMOUNT_SPEC" \
      --calendar-period=month \
      --filter-projects="projects/${PROJECT_NUMBER}" \
      --threshold-rule=percent=0.5 \
      --threshold-rule=percent=0.9 \
      --threshold-rule=percent=1.0
    BUDGET_STATUS="created (${BUDGET_ALERT_DISPLAY_NAME}: ${BUDGET_AMOUNT_SPEC}/month @ 50%/90%/100%)"
  fi
else
  echo "    Skipping optional Billing Budget Alert (${BUDGET_SKIP_REASON})."
fi

cat <<EOF

===============================================================================
Bootstrap complete for project: ${GCP_PROJECT_ID} (number=${PROJECT_NUMBER}, region=${GCP_REGION})
  - Runtime SA      : ${SA_EMAIL} (roles/datastore.user)
  - Cloud Build IAM : ${DEFAULT_COMPUTE_SA} (+ legacy SA bound=${LEGACY_CLOUDBUILD_BOUND})
  - Artifact Repo   : ${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO}
  - Firestore DB    : ${FIRESTORE_DATABASE_ID}
  - Export Bucket   : gs://${EXPORT_BUCKET} (public_read=${EXPORT_BUCKET_PUBLIC_READ})
  - Budget Alert    : ${BUDGET_STATUS}
  - Monitoring API  : enabled=${MONITORING_ENABLED}

IMPORTANT — Apply deny-all client Firestore rules (infra/firestore.rules):
  Option A (Firebase CLI): firebase deploy --project ${GCP_PROJECT_ID} --only firestore:rules
  Option B (GCP Console) : Firestore -> Rules -> paste infra/firestore.rules -> Publish

Next steps:
  1. Deploy private IAM-authenticated staging (recommended before launch):
       infra/02-deploy-cloud-run.sh --private --service-name french-elections-web-staging
  2. Or deploy public production directly:
       infra/02-deploy-cloud-run.sh --public
  3. Optional Cloud Monitoring /api/health uptime check (after public deploy):
       infra/05-setup-monitoring.sh
===============================================================================
EOF
