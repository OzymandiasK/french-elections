#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 03: Publish Versioned Open-Data Export Bundles to Cloud Storage
#
# Uploads `data/exports/<version>/` to `gs://${EXPORT_BUCKET}/<version>/`
# with explicit `Content-Type` and immutable `Cache-Control` headers.
# Optionally mirrors to `gs://${EXPORT_BUCKET}/latest/` with short cache TTL.
#
# Audit-Gate Safeguard:
#   When `--update-latest` is passed, inspects `<export_dir>/audit_report.json`
#   (if present) BEFORE loading `infra/config.env` or contacting GCS. If
#   `overall_passed` is not strictly JSON boolean `true`, aborts with a clear
#   error unless `--allow-unpassed-audit` is explicitly supplied.
#
# Usage:
#   infra/03-publish-exports.sh <version> [--update-latest] [--allow-unpassed-audit] [--config <path>]
# Examples:
#   infra/03-publish-exports.sh v0.2.0 --update-latest
#   infra/03-publish-exports.sh v0.1.0 --update-latest --allow-unpassed-audit
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
UPDATE_LATEST="false"
ALLOW_UNPASSED_AUDIT="false"
VERSION=""

usage() {
  cat <<EOF
Usage: $(basename "$0") <version> [options]

Publishes data/exports/<version>/ to gs://\${EXPORT_BUCKET}/<version>/ with
explicit Content-Type and immutable Cache-Control headers.

Options:
  --update-latest          Also mirror files to gs://\${EXPORT_BUCKET}/latest/
                           with short cache TTL. Inspects
                           data/exports/<version>/audit_report.json (if present)
                           before loading config.env or contacting GCS, refusing
                           publication unless overall_passed is strictly true.
  --allow-unpassed-audit   Explicitly allow --update-latest even when
                           audit_report.json does not report overall_passed: true
                           (logs a prominent warning and proceeds).
  --config <path>          Path to config.env (default: infra/config.env)
  -h, --help               Show this help message and exit 0

Examples:
  $(basename "$0") v0.2.0 --update-latest
  $(basename "$0") v0.1.0
  $(basename "$0") v0.1.0 --update-latest --allow-unpassed-audit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --update-latest)
      UPDATE_LATEST="true"
      shift
      ;;
    --allow-unpassed-audit)
      ALLOW_UNPASSED_AUDIT="true"
      shift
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
    -*)
      echo "ERROR: Unknown option: $1" >&2
      usage >&2
      exit 1
      ;;
    *)
      if [[ -z "$VERSION" ]]; then
        VERSION="$1"
        shift
      else
        echo "ERROR: Unexpected positional argument: $1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$VERSION" ]]; then
  echo "ERROR: Missing <version> argument (e.g., v0.2.0)." >&2
  usage >&2
  exit 1
fi

if [[ ! "$VERSION" =~ ^[A-Za-z0-9._-]+$ || "$VERSION" == *".."* ]]; then
  echo "ERROR: Invalid version identifier: '$VERSION'" >&2
  exit 1
fi

# Verify local export bundle exists BEFORE loading config.env or contacting GCS
# so local dry-verification of the audit gate works deterministically offline.
SOURCE_DIR="${REPO_ROOT}/data/exports/${VERSION}"
if [[ ! -d "$SOURCE_DIR" ]]; then
  echo "ERROR: Export directory does not exist: ${SOURCE_DIR}" >&2
  echo "Run the pipeline export command first (e.g. fe-pipeline export-all --version ${VERSION})." >&2
  exit 1
fi

# Audit-gate safeguard for --update-latest: reliably parse audit_report.json
# via python3 before requiring infra/config.env or touching GCS.
if [[ "$UPDATE_LATEST" == "true" ]]; then
  AUDIT_REPORT_PATH="${SOURCE_DIR}/audit_report.json"
  if [[ -f "$AUDIT_REPORT_PATH" ]]; then
    if ! command -v python3 >/dev/null 2>&1; then
      echo "ERROR: python3 is required to inspect ${AUDIT_REPORT_PATH} before --update-latest." >&2
      exit 1
    fi

    AUDIT_OBSERVED_VALUE=""
    if AUDIT_OBSERVED_VALUE="$(python3 - "$AUDIT_REPORT_PATH" <<'PY'
import json
import sys

report_path = sys.argv[1]
try:
    with open(report_path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
except Exception as exc:
    print(f"<invalid JSON: {exc}>")
    sys.exit(2)

if not isinstance(payload, dict):
    print(f"<non-object JSON root: {type(payload).__name__}>")
    sys.exit(2)

if "overall_passed" not in payload:
    print("<missing>")
    sys.exit(1)

overall_passed = payload["overall_passed"]
if overall_passed is True:
    print("true")
    sys.exit(0)

print(json.dumps(overall_passed))
sys.exit(1)
PY
    )"; then
      echo "==> Audit gate passed: ${AUDIT_REPORT_PATH} (overall_passed=true)"
    else
      if [[ "$ALLOW_UNPASSED_AUDIT" == "true" ]]; then
        cat >&2 <<EOF
WARNING: Proceeding with --update-latest despite unpassed audit gate (--allow-unpassed-audit supplied).
  Audit report : ${AUDIT_REPORT_PATH}
  Observed     : overall_passed=${AUDIT_OBSERVED_VALUE}
  Risk         : Promoting an unpassed bundle updates gs://\${EXPORT_BUCKET}/latest/ for public consumers.
EOF
      else
        cat >&2 <<EOF
ERROR: Audit gate blocked --update-latest publication for '${VERSION}'.
  Audit report : ${AUDIT_REPORT_PATH}
  Observed     : overall_passed=${AUDIT_OBSERVED_VALUE} (expected strictly JSON boolean true)

--update-latest refuses to promote unpassed audits to gs://\${EXPORT_BUCKET}/latest/
unless --allow-unpassed-audit is explicitly supplied.
  - To publish ONLY the immutable versioned archive without updating latest/, omit --update-latest.
  - To override this safeguard intentionally, re-run with --allow-unpassed-audit.
EOF
        exit 1
      fi
    fi
  else
    echo "NOTE: No audit_report.json found at ${AUDIT_REPORT_PATH}; skipping audit_report.json gate."
  fi
fi

if [[ ! -f "$CONFIG_FILE" ]]; then
  echo "ERROR: Configuration file not found: $CONFIG_FILE" >&2
  exit 1
fi

# shellcheck source=/dev/null
source "$CONFIG_FILE"

if [[ -z "${GCP_PROJECT_ID:-}" || -z "${EXPORT_BUCKET:-}" ]]; then
  echo "ERROR: GCP_PROJECT_ID and EXPORT_BUCKET must be set in $CONFIG_FILE" >&2
  exit 1
fi

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud CLI is not installed or not in PATH." >&2
  exit 1
fi

detect_content_type() {
  local filepath="$1"
  local ext="${filepath##*.}"
  ext="$(printf '%s' "$ext" | tr '[:upper:]' '[:lower:]')"
  case "$ext" in
    json)    echo "application/json; charset=utf-8" ;;
    csv)     echo "text/csv; charset=utf-8" ;;
    parquet) echo "application/vnd.apache.parquet" ;;
    bib)     echo "application/x-bibtex; charset=utf-8" ;;
    md)      echo "text/markdown; charset=utf-8" ;;
    txt|sha256) echo "text/plain; charset=utf-8" ;;
    *)       echo "application/octet-stream" ;;
  esac
}

IMMUTABLE_CC="public, max-age=31536000, immutable"
LATEST_CC="public, max-age=300, must-revalidate"

UPLOADED_COUNT=0

echo "==> Publishing versioned open-data bundle '${VERSION}' -> gs://${EXPORT_BUCKET}/${VERSION}/"

while IFS= read -r -d '' file; do
  rel_path="${file#"${SOURCE_DIR}/"}"
  content_type="$(detect_content_type "$file")"
  dest_uri="gs://${EXPORT_BUCKET}/${VERSION}/${rel_path}"

  echo "    [upload] ${rel_path} (${content_type})"
  gcloud storage cp "$file" "$dest_uri" \
    --project="$GCP_PROJECT_ID" \
    --content-type="$content_type" \
    --cache-control="$IMMUTABLE_CC" \
    --quiet

  if [[ "$UPDATE_LATEST" == "true" ]]; then
    latest_uri="gs://${EXPORT_BUCKET}/latest/${rel_path}"
    gcloud storage cp "$file" "$latest_uri" \
      --project="$GCP_PROJECT_ID" \
      --content-type="$content_type" \
      --cache-control="$LATEST_CC" \
      --quiet
  fi

  UPLOADED_COUNT=$((UPLOADED_COUNT + 1))
done < <(find "$SOURCE_DIR" -type f -print0 | sort -z)

if [[ "$UPLOADED_COUNT" -eq 0 ]]; then
  echo "ERROR: No files found inside ${SOURCE_DIR}" >&2
  exit 1
fi

cat <<EOF

===============================================================================
Published ${UPLOADED_COUNT} open-data export file(s):
  - GCS Versioned Path : gs://${EXPORT_BUCKET}/${VERSION}/
  - Public HTTPS Base  : https://storage.googleapis.com/${EXPORT_BUCKET}/${VERSION}/
EOF
if [[ "$UPDATE_LATEST" == "true" ]]; then
  echo "  - Latest Mirror      : https://storage.googleapis.com/${EXPORT_BUCKET}/latest/"
fi
echo "==============================================================================="
