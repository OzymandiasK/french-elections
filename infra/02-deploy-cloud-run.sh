#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections-web`)
# Step 02: Idempotent Build & Cloud Run (`europe-west9`) Deployment
#
# Supports two build modes:
#   --build-mode cloudbuild  (default) Builds remotely via `infra/cloudbuild.yaml`
#   --build-mode docker      Builds locally (`linux/amd64`) and pushes to AR
#
# Usage:
#   infra/02-deploy-cloud-run.sh [--build-mode cloudbuild|docker] [--tag <tag>] [--skip-build] [--config <path>]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
BUILD_MODE="cloudbuild"
IMAGE_TAG=""
SKIP_BUILD="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Options:
  --build-mode cloudbuild|docker   Image build method (default: cloudbuild)
  --tag <tag>                      Explicit image tag (default: UTC timestamp + git short SHA)
  --skip-build                     Skip image build and deploy existing --tag directly
  --config <path>                  Path to config.env (default: infra/config.env)
  -h, --help                       Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-mode)
      BUILD_MODE="${2:-}"
      shift 2
      ;;
    --tag)
      IMAGE_TAG="${2:-}"
      shift 2
      ;;
    --skip-build)
      SKIP_BUILD="true"
      shift
      ;;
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

if [[ "$BUILD_MODE" != "cloudbuild" && "$BUILD_MODE" != "docker" ]]; then
  echo "ERROR: --build-mode must be 'cloudbuild' or 'docker' (got: '$BUILD_MODE')" >&2
  exit 1
fi

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "ERROR: Configuration file not found: $CONFIG_FILE" >&2
  echo "Copy infra/config.env.example to infra/config.env first." >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

GCP_REGION="${GCP_REGION:-europe-west9}"
AR_REPO="${AR_REPO:-french-elections}"
SERVICE_NAME="${SERVICE_NAME:-french-elections-web}"
SERVICE_ACCOUNT_NAME="${SERVICE_ACCOUNT_NAME:-french-elections-web-sa}"
FIRESTORE_DATABASE_ID="${FIRESTORE_DATABASE_ID:-(default)}"
MIN_INSTANCES="${MIN_INSTANCES:-0}"
MAX_INSTANCES="${MAX_INSTANCES:-10}"
CONCURRENCY="${CONCURRENCY:-80}"
CLOUD_RUN_CPU="${CLOUD_RUN_CPU:-1}"
CLOUD_RUN_MEMORY="${CLOUD_RUN_MEMORY:-512Mi}"
QUIZ_STATS_CACHE_TTL_MS="${QUIZ_STATS_CACHE_TTL_MS:-45000}"
QUIZ_STATS_BURST_LIMIT_PER_MIN="${QUIZ_STATS_BURST_LIMIT_PER_MIN:-600}"
RECAPTCHA_ENTERPRISE_ENABLED="${RECAPTCHA_ENTERPRISE_ENABLED:-false}"
RECAPTCHA_SITE_KEY="${RECAPTCHA_SITE_KEY:-}"

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not in PATH." >&2
  exit 1
fi

if [[ -z "$IMAGE_TAG" ]]; then
  GIT_SHA="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo "nogit")"
  IMAGE_TAG="v$(date -u +%Y%m%d-%H%M%S)-${GIT_SHA}"
fi

REGISTRY_HOST="${GCP_REGION}-docker.pkg.dev"
IMAGE_BASE="${REGISTRY_HOST}/${GCP_PROJECT_ID}/${AR_REPO}/web"
IMAGE_URI="${IMAGE_BASE}:${IMAGE_TAG}"
LATEST_URI="${IMAGE_BASE}:latest"
SA_EMAIL="${SERVICE_ACCOUNT_NAME}@${GCP_PROJECT_ID}.iam.gserviceaccount.com"

if [[ "$SKIP_BUILD" == "false" ]]; then
  echo "==> [1/2] Building production image (${BUILD_MODE}) -> ${IMAGE_URI}"
  if [[ "$BUILD_MODE" == "cloudbuild" ]]; then
    gcloud builds submit \
      --project="$GCP_PROJECT_ID" \
      --region="$GCP_REGION" \
      --config="${REPO_ROOT}/infra/cloudbuild.yaml" \
      --substitutions="_REGION=${GCP_REGION},_AR_REPO=${AR_REPO},_IMAGE_TAG=${IMAGE_TAG}" \
      "$REPO_ROOT"
  else
    if ! command -v docker >/dev/null 2>&1; then
      echo "ERROR: docker CLI is required for --build-mode docker." >&2
      exit 1
    fi
    gcloud auth configure-docker "$REGISTRY_HOST" --quiet
    DOCKER_BUILDKIT=1 docker build \
      --platform=linux/amd64 \
      -f "${REPO_ROOT}/web/Dockerfile" \
      -t "$IMAGE_URI" \
      -t "$LATEST_URI" \
      "$REPO_ROOT"
    docker push "$IMAGE_URI"
    docker push "$LATEST_URI"
  fi
else
  echo "==> [1/2] Skipping build (--skip-build); deploying ${IMAGE_URI}"
fi

ENV_VARS="QUIZ_STATS_BACKEND=firestore"
ENV_VARS="${ENV_VARS},FIRESTORE_PROJECT_ID=${GCP_PROJECT_ID}"
ENV_VARS="${ENV_VARS},FIRESTORE_DATABASE_ID=${FIRESTORE_DATABASE_ID}"
ENV_VARS="${ENV_VARS},QUIZ_STATS_CACHE_TTL_MS=${QUIZ_STATS_CACHE_TTL_MS}"
ENV_VARS="${ENV_VARS},QUIZ_STATS_BURST_LIMIT_PER_MIN=${QUIZ_STATS_BURST_LIMIT_PER_MIN}"
ENV_VARS="${ENV_VARS},GCP_REGION=${GCP_REGION}"
ENV_VARS="${ENV_VARS},RECAPTCHA_ENTERPRISE_ENABLED=${RECAPTCHA_ENTERPRISE_ENABLED}"

if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
  if [[ -z "$RECAPTCHA_SITE_KEY" ]]; then
    echo "ERROR: RECAPTCHA_SITE_KEY must be set when RECAPTCHA_ENTERPRISE_ENABLED=true" >&2
    exit 1
  fi
  ENV_VARS="${ENV_VARS},RECAPTCHA_PROJECT_ID=${GCP_PROJECT_ID},RECAPTCHA_SITE_KEY=${RECAPTCHA_SITE_KEY}"
fi

echo "==> [2/2] Deploying Cloud Run service '${SERVICE_NAME}' in ${GCP_REGION}"
gcloud run deploy "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --image="$IMAGE_URI" \
  --platform=managed \
  --allow-unauthenticated \
  --service-account="$SA_EMAIL" \
  --port=8080 \
  --cpu="$CLOUD_RUN_CPU" \
  --memory="$CLOUD_RUN_MEMORY" \
  --cpu-throttling \
  --min-instances="$MIN_INSTANCES" \
  --max-instances="$MAX_INSTANCES" \
  --concurrency="$CONCURRENCY" \
  --timeout=30s \
  --labels="app=french-elections,env=prod,phase=phase3" \
  --set-env-vars="$ENV_VARS"

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --format='value(status.url)')"

cat <<EOF

===============================================================================
Deployment succeeded!
  - Service     : ${SERVICE_NAME} (${GCP_REGION})
  - Image       : ${IMAGE_URI}
  - Live URL    : ${SERVICE_URL}
  - Health URL  : ${SERVICE_URL}/api/health

Verify production (read-only + CNIL zero-cookie audit):
  infra/04-verify-production.sh "${SERVICE_URL}"
===============================================================================
EOF
