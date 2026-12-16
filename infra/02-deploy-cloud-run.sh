#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections-web`)
# Step 02: Idempotent Build & Cloud Run (`europe-west9`) Deployment
#
# Supports:
#   - Two build modes:
#       --build-mode cloudbuild  (default) Builds remotely via `infra/cloudbuild.yaml`
#       --build-mode docker      Builds locally (`linux/amd64`) and pushes to AR
#   - Private staging vs public production access modes:
#       --private                Deploys with `--no-allow-unauthenticated`
#                                (IAM-authenticated pre-launch staging)
#       --public                 Deploys with `--allow-unauthenticated` (default)
#   - Side-by-side service coexistence:
#       --service-name <name>    Overrides SERVICE_NAME without editing config.env
#                                (e.g., `french-elections-web-staging`)
#   - Contract D public build-time & runtime propagation:
#       NEXT_PUBLIC_SITE_URL, NEXT_PUBLIC_EXPORT_BASE_URL (auto-derived from
#       EXPORT_BUCKET when EXPORT_BUCKET_PUBLIC_READ="true"),
#       NEXT_PUBLIC_CONTACT_EMAIL (LCEN Mentions légales contact address), and
#       NEXT_PUBLIC_RECAPTCHA_SITE_KEY (strictly empty unless
#       RECAPTCHA_ENTERPRISE_ENABLED="true").
#
# Usage:
#   infra/02-deploy-cloud-run.sh [options]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
BUILD_MODE="cloudbuild"
IMAGE_TAG=""
SKIP_BUILD="false"
SERVICE_NAME_OVERRIDE=""
ACCESS_MODE=""
FLAG_PRIVATE="false"
FLAG_PUBLIC="false"
CONFIRM_SKIP_BUILD_RECAPTCHA="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Builds (Cloud Build or local Docker) and deploys french-elections-web to
GCP Cloud Run (europe-west9) with Contract D build-arg propagation and strict
reCAPTCHA server/client consistency checks.

Options:
  --build-mode cloudbuild|docker   Image build method (default: cloudbuild)
  --tag <tag>                      Explicit image tag (default: UTC timestamp + git short SHA)
  --skip-build                     Skip image build and deploy existing --tag directly
  --confirm-skip-build-recaptcha   Required with --skip-build when RECAPTCHA_ENTERPRISE_ENABLED=true
                                   to confirm the pre-built image matches RECAPTCHA_SITE_KEY
  --private                        Deploy IAM-authenticated staging (--no-allow-unauthenticated)
  --public                         Deploy publicly accessible service (--allow-unauthenticated; default)
  --service-name <name>            Override Cloud Run SERVICE_NAME (e.g. french-elections-web-staging)
  --config <path>                  Path to config.env (default: infra/config.env)
  -h, --help                       Show this help and exit 0
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-mode)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --build-mode requires 'cloudbuild' or 'docker'." >&2
        usage >&2
        exit 1
      fi
      BUILD_MODE="$2"
      shift 2
      ;;
    --tag)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --tag requires a non-empty value." >&2
        usage >&2
        exit 1
      fi
      IMAGE_TAG="$2"
      shift 2
      ;;
    --skip-build)
      SKIP_BUILD="true"
      shift
      ;;
    --confirm-skip-build-recaptcha)
      CONFIRM_SKIP_BUILD_RECAPTCHA="true"
      shift
      ;;
    --private)
      FLAG_PRIVATE="true"
      shift
      ;;
    --public)
      FLAG_PUBLIC="true"
      shift
      ;;
    --service-name)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --service-name requires a non-empty Cloud Run service name." >&2
        usage >&2
        exit 1
      fi
      SERVICE_NAME_OVERRIDE="$2"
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

if [[ "$FLAG_PRIVATE" == "true" && "$FLAG_PUBLIC" == "true" ]]; then
  echo "ERROR: --private and --public are mutually exclusive; specify at most one." >&2
  exit 1
fi

if [[ "$FLAG_PRIVATE" == "true" ]]; then
  ACCESS_MODE="private"
else
  # Preserve `--public` default for backward compatibility while logging explicitly.
  ACCESS_MODE="public"
fi

if [[ "$BUILD_MODE" != "cloudbuild" && "$BUILD_MODE" != "docker" ]]; then
  echo "ERROR: --build-mode must be 'cloudbuild' or 'docker' (got: '$BUILD_MODE')" >&2
  exit 1
fi

if [[ "$SKIP_BUILD" == "true" && -z "$IMAGE_TAG" ]]; then
  echo "ERROR: --skip-build requires --tag <existing-image-tag> so an existing Artifact Registry image is deployed." >&2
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
EXPORT_BUCKET="${EXPORT_BUCKET:-}"
EXPORT_BUCKET_PUBLIC_READ="${EXPORT_BUCKET_PUBLIC_READ:-true}"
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
NEXT_PUBLIC_SITE_URL="${NEXT_PUBLIC_SITE_URL:-}"
NEXT_PUBLIC_EXPORT_BASE_URL="${NEXT_PUBLIC_EXPORT_BASE_URL:-}"
NEXT_PUBLIC_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL:-}"

if [[ -n "$SERVICE_NAME_OVERRIDE" ]]; then
  SERVICE_NAME="$SERVICE_NAME_OVERRIDE"
fi

if [[ ! "$SERVICE_NAME" =~ ^[a-z]([a-z0-9-]{0,48}[a-z0-9])?$ ]]; then
  echo "ERROR: Invalid Cloud Run service name '${SERVICE_NAME}'. Use lowercase letters, digits, and hyphens (1..50 chars, starting with a letter)." >&2
  exit 1
fi

if [[ "$EXPORT_BUCKET_PUBLIC_READ" != "true" && "$EXPORT_BUCKET_PUBLIC_READ" != "false" ]]; then
  echo "ERROR: EXPORT_BUCKET_PUBLIC_READ must be 'true' or 'false' (got: '${EXPORT_BUCKET_PUBLIC_READ}')" >&2
  exit 1
fi

if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" != "true" && "$RECAPTCHA_ENTERPRISE_ENABLED" != "false" ]]; then
  echo "ERROR: RECAPTCHA_ENTERPRISE_ENABLED must be 'true' or 'false' (got: '${RECAPTCHA_ENTERPRISE_ENABLED}')" >&2
  exit 1
fi

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

# --- Contract D Public Build-Time Env Var Resolution -------------------------
EFFECTIVE_SITE_URL="${NEXT_PUBLIC_SITE_URL}"
EFFECTIVE_CONTACT_EMAIL="${NEXT_PUBLIC_CONTACT_EMAIL}"

if [[ -n "$NEXT_PUBLIC_EXPORT_BASE_URL" ]]; then
  EFFECTIVE_EXPORT_BASE_URL="${NEXT_PUBLIC_EXPORT_BASE_URL}"
elif [[ "$EXPORT_BUCKET_PUBLIC_READ" == "true" && -n "$EXPORT_BUCKET" ]]; then
  EFFECTIVE_EXPORT_BASE_URL="https://storage.googleapis.com/${EXPORT_BUCKET}"
else
  EFFECTIVE_EXPORT_BASE_URL=""
fi

# Strict reCAPTCHA consistency guard (BEFORE building or deploying):
# `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is populated STRICTLY when
# `RECAPTCHA_ENTERPRISE_ENABLED="true"`, and ALWAYS forced empty otherwise.
if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
  if [[ -z "$RECAPTCHA_SITE_KEY" ]]; then
    echo "ERROR: RECAPTCHA_SITE_KEY must be set and non-empty when RECAPTCHA_ENTERPRISE_ENABLED=true." >&2
    echo "Both build-time NEXT_PUBLIC_RECAPTCHA_SITE_KEY and runtime RECAPTCHA_SITE_KEY are required to prevent a server/client mismatch." >&2
    exit 1
  fi
  EFFECTIVE_RECAPTCHA_SITE_KEY="${RECAPTCHA_SITE_KEY}"
  if [[ "$SKIP_BUILD" == "true" ]]; then
    if [[ "$CONFIRM_SKIP_BUILD_RECAPTCHA" != "true" ]]; then
      echo "ERROR: Refusing --skip-build while RECAPTCHA_ENTERPRISE_ENABLED=true." >&2
      echo "Server-side reCAPTCHA enforcement will reject quiz submissions if the pre-built image was not compiled with matching NEXT_PUBLIC_RECAPTCHA_SITE_KEY." >&2
      echo "Either rebuild without --skip-build, or pass --confirm-skip-build-recaptcha after verifying image tag '${IMAGE_TAG}'." >&2
      exit 1
    fi
    echo "WARNING: --skip-build combined with RECAPTCHA_ENTERPRISE_ENABLED=true (explicitly confirmed via --confirm-skip-build-recaptcha)." >&2
    echo "WARNING: Verify that image tag '${IMAGE_TAG}' was compiled with the exact matching NEXT_PUBLIC_RECAPTCHA_SITE_KEY." >&2
  fi
else
  if [[ -n "$RECAPTCHA_SITE_KEY" ]]; then
    echo "NOTE: RECAPTCHA_ENTERPRISE_ENABLED=false; forcing NEXT_PUBLIC_RECAPTCHA_SITE_KEY=\"\" so zero third-party reCAPTCHA scripts load."
  fi
  EFFECTIVE_RECAPTCHA_SITE_KEY=""
fi

reject_commas() {
  local name="$1"
  local value="$2"
  if [[ "$value" == *,* ]]; then
    echo "ERROR: ${name} cannot contain commas (','): '${value}'" >&2
    exit 1
  fi
}

reject_commas "NEXT_PUBLIC_SITE_URL" "$EFFECTIVE_SITE_URL"
reject_commas "NEXT_PUBLIC_EXPORT_BASE_URL" "$EFFECTIVE_EXPORT_BASE_URL"
reject_commas "NEXT_PUBLIC_CONTACT_EMAIL" "$EFFECTIVE_CONTACT_EMAIL"
reject_commas "NEXT_PUBLIC_RECAPTCHA_SITE_KEY" "$EFFECTIVE_RECAPTCHA_SITE_KEY"
reject_commas "FIRESTORE_DATABASE_ID" "$FIRESTORE_DATABASE_ID"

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

if [[ "$ACCESS_MODE" == "private" ]]; then
  CLOUD_RUN_AUTH_FLAG="--no-allow-unauthenticated"
  DEPLOY_ENV_LABEL="staging"
else
  CLOUD_RUN_AUTH_FLAG="--allow-unauthenticated"
  DEPLOY_ENV_LABEL="prod"
fi

echo "==> Deployment Configuration"
echo "    PROJECT_ID                   : ${GCP_PROJECT_ID} (${GCP_REGION})"
echo "    SERVICE_NAME                 : ${SERVICE_NAME}"
echo "    ACCESS_MODE                  : ${ACCESS_MODE} (${CLOUD_RUN_AUTH_FLAG})"
echo "    IMAGE_URI                    : ${IMAGE_URI}"
echo "    NEXT_PUBLIC_SITE_URL         : ${EFFECTIVE_SITE_URL:-<default>}"
echo "    NEXT_PUBLIC_EXPORT_BASE_URL  : ${EFFECTIVE_EXPORT_BASE_URL:-<disabled>}"
echo "    NEXT_PUBLIC_CONTACT_EMAIL    : ${EFFECTIVE_CONTACT_EMAIL:-<not set>}"
echo "    RECAPTCHA_ENTERPRISE_ENABLED : ${RECAPTCHA_ENTERPRISE_ENABLED} (client_key_configured=$([[ -n "$EFFECTIVE_RECAPTCHA_SITE_KEY" ]] && echo "true" || echo "false"))"

if [[ "$SKIP_BUILD" == "false" ]]; then
  echo "==> [1/2] Building production image (${BUILD_MODE}) -> ${IMAGE_URI}"
  if [[ "$BUILD_MODE" == "cloudbuild" ]]; then
    CLOUDBUILD_SUBSTITUTIONS="_REGION=${GCP_REGION}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_AR_REPO=${AR_REPO}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_IMAGE_TAG=${IMAGE_TAG}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_NEXT_PUBLIC_SITE_URL=${EFFECTIVE_SITE_URL}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_NEXT_PUBLIC_EXPORT_BASE_URL=${EFFECTIVE_EXPORT_BASE_URL}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_NEXT_PUBLIC_CONTACT_EMAIL=${EFFECTIVE_CONTACT_EMAIL}"
    CLOUDBUILD_SUBSTITUTIONS="${CLOUDBUILD_SUBSTITUTIONS},_NEXT_PUBLIC_RECAPTCHA_SITE_KEY=${EFFECTIVE_RECAPTCHA_SITE_KEY}"

    gcloud builds submit \
      --project="$GCP_PROJECT_ID" \
      --region="$GCP_REGION" \
      --config="${REPO_ROOT}/infra/cloudbuild.yaml" \
      --substitutions="$CLOUDBUILD_SUBSTITUTIONS" \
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
      --build-arg "NEXT_PUBLIC_SITE_URL=${EFFECTIVE_SITE_URL}" \
      --build-arg "NEXT_PUBLIC_EXPORT_BASE_URL=${EFFECTIVE_EXPORT_BASE_URL}" \
      --build-arg "NEXT_PUBLIC_CONTACT_EMAIL=${EFFECTIVE_CONTACT_EMAIL}" \
      --build-arg "NEXT_PUBLIC_RECAPTCHA_SITE_KEY=${EFFECTIVE_RECAPTCHA_SITE_KEY}" \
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

if [[ -n "$EFFECTIVE_SITE_URL" ]]; then
  ENV_VARS="${ENV_VARS},NEXT_PUBLIC_SITE_URL=${EFFECTIVE_SITE_URL}"
fi
if [[ -n "$EFFECTIVE_EXPORT_BASE_URL" ]]; then
  ENV_VARS="${ENV_VARS},NEXT_PUBLIC_EXPORT_BASE_URL=${EFFECTIVE_EXPORT_BASE_URL}"
fi
if [[ -n "$EFFECTIVE_CONTACT_EMAIL" ]]; then
  ENV_VARS="${ENV_VARS},NEXT_PUBLIC_CONTACT_EMAIL=${EFFECTIVE_CONTACT_EMAIL}"
fi

if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
  ENV_VARS="${ENV_VARS},RECAPTCHA_PROJECT_ID=${GCP_PROJECT_ID}"
  ENV_VARS="${ENV_VARS},RECAPTCHA_SITE_KEY=${RECAPTCHA_SITE_KEY}"
  ENV_VARS="${ENV_VARS},NEXT_PUBLIC_RECAPTCHA_SITE_KEY=${EFFECTIVE_RECAPTCHA_SITE_KEY}"
fi

echo "==> [2/2] Deploying Cloud Run service '${SERVICE_NAME}' in ${GCP_REGION} (ACCESS_MODE=${ACCESS_MODE})"
gcloud run deploy "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --image="$IMAGE_URI" \
  --platform=managed \
  "$CLOUD_RUN_AUTH_FLAG" \
  --service-account="$SA_EMAIL" \
  --port=8080 \
  --cpu="$CLOUD_RUN_CPU" \
  --memory="$CLOUD_RUN_MEMORY" \
  --cpu-throttling \
  --min-instances="$MIN_INSTANCES" \
  --max-instances="$MAX_INSTANCES" \
  --concurrency="$CONCURRENCY" \
  --timeout=30s \
  --labels="app=french-elections,env=${DEPLOY_ENV_LABEL},phase=phase3" \
  --set-env-vars="$ENV_VARS"

SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" \
  --project="$GCP_PROJECT_ID" \
  --region="$GCP_REGION" \
  --format='value(status.url)')"

if [[ "$ACCESS_MODE" == "private" ]]; then
  VERIFY_CMD="infra/04-verify-production.sh \"${SERVICE_URL}\" --gcloud-identity-token"
  VERIFY_LABEL="Verify private staging (IAM-authenticated read-only + CNIL zero-cookie audit):"
  PROMOTE_EXTRA=""
  if [[ "$RECAPTCHA_ENTERPRISE_ENABLED" == "true" ]]; then
    PROMOTE_EXTRA=" --confirm-skip-build-recaptcha"
  fi
  EXTRA_NEXT_STEP="Promote to public production when ready:\n  infra/02-deploy-cloud-run.sh --public --skip-build${PROMOTE_EXTRA} --tag \"${IMAGE_TAG}\""
else
  VERIFY_CMD="infra/04-verify-production.sh \"${SERVICE_URL}\""
  VERIFY_LABEL="Verify production (read-only + CNIL zero-cookie audit):"
  EXTRA_NEXT_STEP="Optional Cloud Monitoring /api/health uptime check:\n  infra/05-setup-monitoring.sh --service-url \"${SERVICE_URL}\" --service-name \"${SERVICE_NAME}\""
fi

cat <<EOF

===============================================================================
Deployment succeeded!
  - Service     : ${SERVICE_NAME} (${GCP_REGION})
  - Access Mode : ${ACCESS_MODE} (${CLOUD_RUN_AUTH_FLAG})
  - Image       : ${IMAGE_URI}
  - Live URL    : ${SERVICE_URL}
  - Health URL  : ${SERVICE_URL}/api/health

${VERIFY_LABEL}
  ${VERIFY_CMD}

$(printf '%b' "$EXTRA_NEXT_STEP")
===============================================================================
EOF
