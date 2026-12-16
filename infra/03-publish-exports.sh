#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections`)
# Step 03: Publish Versioned Open-Data Export Bundles to Cloud Storage
#
# Uploads `data/exports/<version>/` to `gs://${EXPORT_BUCKET}/<version>/`
# with explicit `Content-Type` and immutable `Cache-Control` headers.
# Optionally mirrors to `gs://${EXPORT_BUCKET}/latest/` with short cache TTL.
#
# Usage:
#   infra/03-publish-exports.sh <version> [--update-latest] [--config <path>]
# Example:
#   infra/03-publish-exports.sh v0.1.0 --update-latest
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
CONFIG_FILE="${SCRIPT_DIR}/config.env"
UPDATE_LATEST="false"
VERSION=""

usage() {
  cat <<EOF
Usage: $(basename "$0") <version> [--update-latest] [--config <path>]

Publishes data/exports/<version>/ to gs://\${EXPORT_BUCKET}/<version>/ with
explicit Content-Type and immutable Cache-Control headers.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --update-latest)
      UPDATE_LATEST="true"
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
  echo "ERROR: Missing <version> argument (e.g., v0.1.0)." >&2
  usage >&2
  exit 1
fi

if [[ ! "$VERSION" =~ ^[A-Za-z0-9._-]+$ || "$VERSION" == *".."* ]]; then
  echo "ERROR: Invalid version identifier: '$VERSION'" >&2
  exit 1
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

SOURCE_DIR="${REPO_ROOT}/data/exports/${VERSION}"
if [[ ! -d "$SOURCE_DIR" ]]; then
  echo "ERROR: Export directory does not exist: ${SOURCE_DIR}" >&2
  echo "Run the pipeline export command first (e.g. fe-pipeline export-all --version ${VERSION})." >&2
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
