#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 01: Idempotent GCP `europe-west9` (Paris) Infrastructure Bootstrap
#
# Provisions:
#   1. Required GCP APIs (Cloud Run, Artifact Registry, Firestore, Storage,
#      Cloud Build, IAM, and optionally reCAPTCHA Enterprise).
#   2. Least-privilege Cloud Run service account (`french-elections-web-sa`)
#      with ONLY `roles/datastore.user` (+ `roles/recaptchaenterprise.agent`
#      when RECAPTCHA_ENTERPRISE_ENABLED=true).
#   3. `europe-west9` Artifact Registry Docker repository (`french-elections`)
#      with cleanup policy retaining the 5 most recent image versions.
#   4. `europe-west9` Firestore Native database (skips cleanly if present).
#   5. `europe-west9` Cloud Storage open-data export bucket with uniform
#      bucket-level access, object versioning, GET/HEAD CORS, lifecycle keeping
#      3 noncurrent versions, and configurable public read.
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

Bootstraps idempotent GCP europe-west9 infrastructure for french-elections.
Defaults to reading configuration from infra/config.env.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --config)
      CONFIG_FILE="${2:-}"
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
AR_REPO="${AR_REPO:-french-elections}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-french-elections-web-sa}"
FIRESTORE_DATABASE_ID="${FIRESTORE_DATABASE_ID:-(default)}"
EXPORT_BUCKET_PUBLIC_READ="${EXPORT_BUCKET_PUBLIC_READ:-true}"
RECAPTCHA_ENTERPRISE_ENABLED="${RECAPTCHA_ENTERPRISE_ENABLED:-false}"

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

if [[ -z "${EXPORT_BUCKET:-}" ]]; then
  echo "ERROR: EXPORT_BUCKET must be set in $CONFIG_FILE" >&2
  exit 1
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

echo "==> [1/6] Verifying GCP project (${GCP_PROJECT_ID}) & billing"
if ! gcloud projects describe "$GCP_PROJECT_ID" >/dev/null 2>&1; then
  echo "ERROR: GCP project '${GCP_PROJECT_ID}' does not exist or you lack access." >&2
  echo "Create it first with: gcloud projects create ${GCP_PROJECT_ID} --name=\"France 2027 Bas les masques\"" >&2
  exit 1
fi

if [[ -n "${GCP_BILLING_ACCOUNT:-}" ]]; then
  CURRENT_BILLING="$(gcloud billing projects describe "$GCP_PROJECT_ID" --format='value(billingAccountName)' 2>/dev/null || true)"
  if [[ -z "$CURRENT_BILLING" ]]; then
    echo "    Linking billing account ${GCP_BILLING_ACCOUNT} -> ${GCP_PROJECT_ID}"
    gcloud billing projects link "$GCP_PROJECT_ID" --billing-account="$GCP_BILLING_ACCOUNT"
  else
    echo "    Billing already linked (${CURRENT_BILLING}) — skipping."
  fi
fi

echo "==> [2/6] Enabling required GCP APIs in ${GCP_PROJECT_ID}"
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
gcloud services enable "${APIS[@]}" --project="$GCP_PROJECT_ID"

echo "==> [3/6] Provisioning least-privilege service account (${SA_EMAIL})"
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
  echo "    Granting roles/recaptchaenterprise.agent (RECAPTCHA_ENTERPRISE_ENABLED=true)"
  gcloud projects add-iam-policy-binding "$GCP_PROJECT_ID" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/recaptchaenterprise.agent" \
    --condition=None \
    --quiet >/dev/null
fi

echo "==> [4/6] Provisioning Artifact Registry repo (${GCP_REGION}/${AR_REPO})"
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

echo "==> [5/6] Provisioning Firestore Native database (${FIRESTORE_DATABASE_ID} in ${GCP_REGION})"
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

echo "==> [6/6] Provisioning Cloud Storage open-data export bucket (gs://${EXPORT_BUCKET})"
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

cat <<EOF

===============================================================================
Bootstrap complete for project: ${GCP_PROJECT_ID} (${GCP_REGION})
  - Service Account : ${SA_EMAIL} (roles/datastore.user)
  - Artifact Repo   : ${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT_ID}/${AR_REPO}
  - Firestore DB    : ${FIRESTORE_DATABASE_ID}
  - Export Bucket   : gs://${EXPORT_BUCKET} (public_read=${EXPORT_BUCKET_PUBLIC_READ})

IMPORTANT — Apply deny-all client Firestore rules (infra/firestore.rules):
  Option A (Firebase CLI): firebase deploy --project ${GCP_PROJECT_ID} --only firestore:rules
  Option B (GCP Console) : Firestore -> Rules -> paste infra/firestore.rules -> Publish

Next step:
  infra/02-deploy-cloud-run.sh
===============================================================================
EOF
