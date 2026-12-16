#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 05: Optional Idempotent Cloud Monitoring Uptime Check & Alert Policy
#
# Provisions:
#   1. Enables `monitoring.googleapis.com` in the target GCP project.
#   2. Creates an idempotent HTTPS uptime check probing `/api/health` (or
#      `UPTIME_CHECK_PATH`) every 5 minutes against the Cloud Run service URL,
#      validating SSL, 2xx status, and JSON `$.status == "ok"` (when path is
#      `/api/health`). Skips creation cleanly if the check already exists.
#   3. Optionally (when `--email <addr>` or `MONITORING_NOTIFICATION_EMAIL` is
#      set) creates an idempotent email notification channel and an uptime
#      alert policy triggering when >1 global probe regions fail for 5 minutes.
#
# Note on private vs public Cloud Run services:
#   Standard unauthenticated HTTPS uptime checks expect a publicly reachable
#   endpoint (`--public`). Against a `--private` (`--no-allow-unauthenticated`)
#   staging service, unauthenticated `/api/health` requests return HTTP 403;
#   run this script once public traffic is enabled (or preview with `--dry-run`).
#
# Usage:
#   infra/05-setup-monitoring.sh [options]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
SERVICE_URL_ARG=""
SERVICE_NAME_OVERRIDE=""
EMAIL_OVERRIDE=""
PATH_OVERRIDE=""
DRY_RUN="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Idempotently provisions a Cloud Monitoring HTTPS uptime check on /api/health
for the Cloud Run service, plus an optional email notification channel and
uptime failure alert policy when an email address is supplied.

Options:
  --service-url <url>     Explicit HTTPS service URL (default: auto-discovered from Cloud Run)
  --service-name <name>   Override Cloud Run SERVICE_NAME from config.env
  --path <path>           Override UPTIME_CHECK_PATH (default from config.env or /api/health)
  --email <addr>          Notification email (overrides MONITORING_NOTIFICATION_EMAIL)
  --config <path>         Path to config.env (default: infra/config.env)
  --dry-run               Print planned monitoring resources & gcloud commands without mutating GCP
  -h, --help              Show this help and exit 0
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --service-url)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --service-url requires an https:// URL." >&2
        usage >&2
        exit 1
      fi
      SERVICE_URL_ARG="$2"
      shift 2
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
    --path)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --path requires a path beginning with '/'." >&2
        usage >&2
        exit 1
      fi
      PATH_OVERRIDE="$2"
      shift 2
      ;;
    --email)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --email requires an email address." >&2
        usage >&2
        exit 1
      fi
      EMAIL_OVERRIDE="$2"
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
  echo "Copy infra/config.env.example to infra/config.env and fill in GCP_PROJECT_ID." >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

GCP_REGION="${GCP_REGION:-europe-west9}"
SERVICE_NAME="${SERVICE_NAME:-french-elections-web}"
UPTIME_CHECK_PATH="${UPTIME_CHECK_PATH:-/api/health}"
MONITORING_NOTIFICATION_EMAIL="${MONITORING_NOTIFICATION_EMAIL:-}"

if [[ -n "$SERVICE_NAME_OVERRIDE" ]]; then
  SERVICE_NAME="$SERVICE_NAME_OVERRIDE"
fi
if [[ -n "$PATH_OVERRIDE" ]]; then
  UPTIME_CHECK_PATH="$PATH_OVERRIDE"
fi
if [[ -n "$EMAIL_OVERRIDE" ]]; then
  NOTIFICATION_EMAIL="$EMAIL_OVERRIDE"
else
  NOTIFICATION_EMAIL="$MONITORING_NOTIFICATION_EMAIL"
fi

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID must be set in $CONFIG_FILE" >&2
  exit 1
fi

if [[ ! "$SERVICE_NAME" =~ ^[a-z]([a-z0-9-]{0,48}[a-z0-9])?$ ]]; then
  echo "ERROR: Invalid Cloud Run service name '${SERVICE_NAME}'." >&2
  exit 1
fi

if [[ "$UPTIME_CHECK_PATH" != /* || "$UPTIME_CHECK_PATH" == *\"* || "$UPTIME_CHECK_PATH" == *\\* ]]; then
  echo "ERROR: UPTIME_CHECK_PATH must start with '/' and contain no quotes or backslashes (got: '${UPTIME_CHECK_PATH}')." >&2
  exit 1
fi

if [[ -n "$NOTIFICATION_EMAIL" ]]; then
  if [[ ! "$NOTIFICATION_EMAIL" =~ ^[^[:space:]@,\\\"]+@[^[:space:]@,\\\"]+\.[^[:space:]@,\\\"]+$ ]]; then
    echo "ERROR: Invalid notification email address: '${NOTIFICATION_EMAIL}'" >&2
    exit 1
  fi
fi

if [[ "$DRY_RUN" == "false" ]] && ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not in PATH." >&2
  exit 1
fi

SERVICE_URL="$SERVICE_URL_ARG"
if [[ -z "$SERVICE_URL" ]]; then
  if [[ "$DRY_RUN" == "true" ]]; then
    SERVICE_URL="https://${SERVICE_NAME}-example.a.run.app"
    echo "NOTE: --dry-run without --service-url; using placeholder URL '${SERVICE_URL}' (would auto-discover from Cloud Run service '${SERVICE_NAME}' in ${GCP_REGION})."
  else
    echo "==> Discovering Cloud Run URL for service '${SERVICE_NAME}' in ${GCP_REGION}"
    SERVICE_URL="$(gcloud run services describe "$SERVICE_NAME" \
      --project="$GCP_PROJECT_ID" \
      --region="$GCP_REGION" \
      --format='value(status.url)')"
    if [[ -z "$SERVICE_URL" ]]; then
      echo "ERROR: Could not resolve URL for Cloud Run service '${SERVICE_NAME}' in ${GCP_REGION}. Pass --service-url explicitly." >&2
      exit 1
    fi
  fi
fi

if [[ "$SERVICE_URL" != https://* ]]; then
  echo "ERROR: --service-url must start with 'https://' for Cloud Monitoring HTTPS uptime checks (got: '${SERVICE_URL}')." >&2
  exit 1
fi

URL_NO_SCHEME="${SERVICE_URL#https://}"
UPTIME_HOST="${URL_NO_SCHEME%%/*}"
UPTIME_HOST="${UPTIME_HOST%%:*}"

if [[ -z "$UPTIME_HOST" || ! "$UPTIME_HOST" =~ ^[A-Za-z0-9.-]+$ ]]; then
  echo "ERROR: Could not extract a valid hostname from URL '${SERVICE_URL}'." >&2
  exit 1
fi

UPTIME_DISPLAY_NAME="${SERVICE_NAME} HTTPS ${UPTIME_CHECK_PATH}"
CHANNEL_DISPLAY_NAME="${SERVICE_NAME} email alerts (${NOTIFICATION_EMAIL})"
POLICY_DISPLAY_NAME="${SERVICE_NAME} uptime check failed"

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

write_alert_policy_json() {
  local out_file="$1"
  local check_id="$2"
  local channel_name="$3"

  cat >"$out_file" <<EOF
{
  "displayName": "${POLICY_DISPLAY_NAME}",
  "documentation": {
    "content": "HTTPS uptime check \`${UPTIME_DISPLAY_NAME}\` failed for \`https://${UPTIME_HOST}${UPTIME_CHECK_PATH}\` from more than 1 global probe region for 5 minutes. Verify service health with: \`infra/04-verify-production.sh https://${UPTIME_HOST}\`.",
    "mimeType": "text/markdown"
  },
  "userLabels": {
    "app": "french-elections",
    "component": "uptime-alert"
  },
  "combiner": "OR",
  "enabled": true,
  "notificationChannels": [
    "${channel_name}"
  ],
  "conditions": [
    {
      "displayName": "Uptime check failure (${UPTIME_HOST}${UPTIME_CHECK_PATH})",
      "conditionThreshold": {
        "filter": "metric.type=\"monitoring.googleapis.com/uptime_check/check_passed\" AND resource.type=\"uptime_url\" AND metric.label.check_id=\"${check_id}\"",
        "aggregations": [
          {
            "alignmentPeriod": "300s",
            "perSeriesAligner": "ALIGN_NEXT_OLDER",
            "crossSeriesReducer": "REDUCE_COUNT_FALSE",
            "groupByFields": [
              "resource.label.project_id",
              "resource.label.host"
            ]
          }
        ],
        "comparison": "COMPARISON_GT",
        "thresholdValue": 1,
        "duration": "300s",
        "trigger": {
          "count": 1
        }
      }
    }
  ]
}
EOF
}

UPTIME_CREATE_ARGS=(
  "$UPTIME_DISPLAY_NAME"
  "--project=${GCP_PROJECT_ID}"
  "--resource-type=uptime-url"
  "--resource-labels=host=${UPTIME_HOST},project_id=${GCP_PROJECT_ID}"
  "--protocol=https"
  "--path=${UPTIME_CHECK_PATH}"
  "--request-method=get"
  "--validate-ssl=true"
  "--status-classes=2xx"
  "--period=5"
  "--timeout=10"
  "--user-labels=app=french-elections,component=uptime-check"
)

if [[ "$UPTIME_CHECK_PATH" == "/api/health" ]]; then
  UPTIME_CREATE_ARGS+=(
    "--matcher-type=matches-json-path"
    '--json-path=$.status'
    "--json-path-matcher-type=exact-match"
    '--matcher-content="ok"'
  )
fi

echo "==> Monitoring Configuration"
echo "    PROJECT_ID          : ${GCP_PROJECT_ID} (${GCP_REGION})"
echo "    SERVICE_NAME        : ${SERVICE_NAME}"
echo "    TARGET_URL          : https://${UPTIME_HOST}${UPTIME_CHECK_PATH}"
echo "    UPTIME_DISPLAY_NAME : ${UPTIME_DISPLAY_NAME}"
echo "    NOTIFICATION_EMAIL  : ${NOTIFICATION_EMAIL:-<not set; alert policy skipped>}"
echo "    DRY_RUN             : ${DRY_RUN}"

if [[ "$DRY_RUN" == "true" ]]; then
  echo ""
  echo "[dry-run] Step 1/3: Enable Cloud Monitoring API:"
  echo "  gcloud services enable monitoring.googleapis.com --project=${GCP_PROJECT_ID}"
  echo ""
  echo "[dry-run] Step 2/3: Check/create HTTPS uptime check (idempotent on displayName='${UPTIME_DISPLAY_NAME}'):"
  printf '  gcloud monitoring uptime create'
  printf ' %q' "${UPTIME_CREATE_ARGS[@]}"
  printf '\n'
  echo ""
  if [[ -n "$NOTIFICATION_EMAIL" ]]; then
    echo "[dry-run] Step 3/3: Check/create email notification channel & uptime alert policy:"
    echo "  gcloud beta monitoring channels create --project=${GCP_PROJECT_ID} --display-name=\"${CHANNEL_DISPLAY_NAME}\" --type=email --channel-labels=\"email_address=${NOTIFICATION_EMAIL}\" --user-labels=\"app=french-elections,component=uptime-alert\""
    POLICY_PREVIEW="${TMP_DIR}/uptime-alert-policy.json"
    write_alert_policy_json "$POLICY_PREVIEW" "<uptime-check-id>" "projects/${GCP_PROJECT_ID}/notificationChannels/<channel-id>"
    echo "  gcloud monitoring policies create --project=${GCP_PROJECT_ID} --policy-from-file=<generated-policy.json>"
    echo ""
    echo "[dry-run] Generated Alert Policy JSON preview:"
    cat "$POLICY_PREVIEW"
  else
    echo "[dry-run] Step 3/3: Skipped (no --email or MONITORING_NOTIFICATION_EMAIL configured)."
  fi
  exit 0
fi

echo "==> [1/3] Enabling monitoring.googleapis.com in ${GCP_PROJECT_ID}"
gcloud services enable monitoring.googleapis.com --project="$GCP_PROJECT_ID"

echo "==> [2/3] Provisioning HTTPS uptime check (${UPTIME_DISPLAY_NAME})"
UPTIME_CONFIGS_LIST="$(gcloud monitoring uptime list-configs \
  --project="$GCP_PROJECT_ID" \
  --format='value(displayName,name)')"
EXISTING_UPTIME_NAME="$(awk -F'\t' -v target="$UPTIME_DISPLAY_NAME" '$1 == target {print $2; exit}' <<<"$UPTIME_CONFIGS_LIST")"

if [[ -n "$EXISTING_UPTIME_NAME" ]]; then
  echo "    Uptime check '${UPTIME_DISPLAY_NAME}' already exists (${EXISTING_UPTIME_NAME}) — skipping creation."
  UPTIME_RESOURCE_NAME="$EXISTING_UPTIME_NAME"
  UPTIME_STATUS="existing (${UPTIME_RESOURCE_NAME})"
else
  UPTIME_RESOURCE_NAME="$(gcloud monitoring uptime create \
    "${UPTIME_CREATE_ARGS[@]}" \
    --format='value(name)')"
  echo "    Created uptime check: ${UPTIME_RESOURCE_NAME}"
  UPTIME_STATUS="created (${UPTIME_RESOURCE_NAME})"
fi
UPTIME_CHECK_ID="${UPTIME_RESOURCE_NAME##*/}"

CHANNEL_STATUS="skipped (no notification email set)"
POLICY_STATUS="skipped (no notification email set)"

echo "==> [3/3] Optional email notification channel & uptime alert policy"
if [[ -n "$NOTIFICATION_EMAIL" ]]; then
  CHANNELS_LIST="$(gcloud beta monitoring channels list \
    --project="$GCP_PROJECT_ID" \
    --type=email \
    --format='value(labels.email_address,name)')"
  EXISTING_CHANNEL_NAME="$(awk -F'\t' -v target="$NOTIFICATION_EMAIL" '$1 == target {print $2; exit}' <<<"$CHANNELS_LIST")"

  if [[ -n "$EXISTING_CHANNEL_NAME" ]]; then
    echo "    Email notification channel for ${NOTIFICATION_EMAIL} already exists (${EXISTING_CHANNEL_NAME}) — reusing."
    CHANNEL_NAME="$EXISTING_CHANNEL_NAME"
    CHANNEL_STATUS="existing (${CHANNEL_NAME})"
  else
    CHANNEL_NAME="$(gcloud beta monitoring channels create \
      --project="$GCP_PROJECT_ID" \
      --display-name="$CHANNEL_DISPLAY_NAME" \
      --description="HTTPS uptime alert notifications for ${SERVICE_NAME} (${GCP_REGION})" \
      --type=email \
      --channel-labels="email_address=${NOTIFICATION_EMAIL}" \
      --user-labels="app=french-elections,component=uptime-alert" \
      --format='value(name)')"
    echo "    Created email notification channel: ${CHANNEL_NAME}"
    CHANNEL_STATUS="created (${CHANNEL_NAME})"
  fi

  POLICIES_LIST="$(gcloud monitoring policies list \
    --project="$GCP_PROJECT_ID" \
    --format='value(displayName,name)')"
  EXISTING_POLICY_NAME="$(awk -F'\t' -v target="$POLICY_DISPLAY_NAME" '$1 == target {print $2; exit}' <<<"$POLICIES_LIST")"

  if [[ -n "$EXISTING_POLICY_NAME" ]]; then
    echo "    Alert policy '${POLICY_DISPLAY_NAME}' already exists (${EXISTING_POLICY_NAME}) — skipping creation."
    POLICY_STATUS="existing (${EXISTING_POLICY_NAME})"
  else
    POLICY_FILE="${TMP_DIR}/uptime-alert-policy.json"
    write_alert_policy_json "$POLICY_FILE" "$UPTIME_CHECK_ID" "$CHANNEL_NAME"
    POLICY_NAME="$(gcloud monitoring policies create \
      --project="$GCP_PROJECT_ID" \
      --policy-from-file="$POLICY_FILE" \
      --format='value(name)')"
    echo "    Created uptime alert policy: ${POLICY_NAME}"
    POLICY_STATUS="created (${POLICY_NAME})"
  fi
else
  echo "    No --email or MONITORING_NOTIFICATION_EMAIL configured — skipping notification channel & alert policy."
fi

cat <<EOF

===============================================================================
Cloud Monitoring setup complete for project: ${GCP_PROJECT_ID}
  - Target Endpoint      : https://${UPTIME_HOST}${UPTIME_CHECK_PATH}
  - Uptime Check         : ${UPTIME_STATUS}
  - Notification Channel : ${CHANNEL_STATUS}
  - Alert Policy         : ${POLICY_STATUS}
===============================================================================
EOF
