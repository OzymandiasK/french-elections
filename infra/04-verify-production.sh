#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections-web`)
# Step 04: Automated E2E + CNIL Art. 9 Zero-Cookie / Zero-PII Verification
#
# Works identically against a local Docker container (http://127.0.0.1:8089),
# an IAM-authenticated private Cloud Run staging URL (--no-allow-unauthenticated
# via --gcloud-identity-token or --auth-bearer), and the live public Cloud Run
# HTTPS URL (https://<service>-...run.app).
#
# Checks:
#   [1/5] GET /api/health (HTTP 200, JSON schema, Cache-Control: no-store, headers)
#   [2/5] Bilingual SSR/SSG, LCEN legal & SEO routes (HTTP 200, zero Set-Cookie,
#         security headers including v0.2.0 CSP + HSTS by default):
#           /fr, /en, /fr/themes, /fr/quiz, /fr/methode,
#           /fr/mentions-legales, /en/mentions-legales,
#           /robots.txt, /sitemap.xml
#   [3/5] Baked portrait manifest, WebP plate & Guilloché blind seal
#   [4/5] GET /api/quiz/stats contract + strict POST /api/quiz/stats HTTP 400
#         rejection (with zero Set-Cookie) for unexpected PII/extra fields,
#         unknown candidate slugs, and unknown quiz item IDs
#   [5/5] Optional --smoke-write live core_completion + deepen_delta zero
#         double-counting check (local/staging ONLY)
#
# By default, runs strictly read-only + rejected-invalid-POST checks so live
# production quiz counters are NEVER mutated. Pass `--smoke-write` ONLY against
# local/staging instances to test `core_completion` + `deepen_delta` zero
# double-counting end-to-end.
#
# Usage:
#   infra/04-verify-production.sh <BASE_URL> [--auth-bearer <token> | --gcloud-identity-token] [--strict-v02 | --skip-v02-headers] [--smoke-write]
# =============================================================================
set -euo pipefail

export CLOUDSDK_METRICS_ENVIRONMENT="${CLOUDSDK_METRICS_ENVIRONMENT:+$CLOUDSDK_METRICS_ENVIRONMENT }datacloud.antigravity"

BASE_URL=""
SMOKE_WRITE="false"
AUTH_BEARER_ARG=""
AUTH_BEARER_SET="false"
USE_GCLOUD_IDENTITY_TOKEN="false"
CHECK_V02_HEADERS="true"
STRICT_V02_EXPLICIT="false"
SKIP_V02_HEADERS="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") <BASE_URL> [options]

Verifies HTTP 200 routes, CNIL Art. 9 zero-cookie compliance, security headers
(including v0.2.0 Content-Security-Policy and Strict-Transport-Security by
default), portrait assets, and strict /api/quiz/stats validation.

Options:
  --auth-bearer <token>     Send 'Authorization: Bearer <token>' on every HTTP
                            probe (for private Cloud Run staging deployed with
                            --no-allow-unauthenticated). Mutually exclusive
                            with --gcloud-identity-token. Never logged.
  --gcloud-identity-token   Fetch an identity token via
                            'gcloud auth print-identity-token' and send it as
                            'Authorization: Bearer <token>' on every probe.
                            Mutually exclusive with --auth-bearer. Never logged.
  --strict-v02              Explicitly enforce v0.2.0 Content-Security-Policy
                            and Strict-Transport-Security (max-age=) headers
                            (active by default). Mutually exclusive with
                            --skip-v02-headers.
  --skip-v02-headers        Skip v0.2.0 Content-Security-Policy and
                            Strict-Transport-Security checks (only when testing
                            against a pre-v0.2.0 build).
  --smoke-write             Run live core_completion + deepen_delta write test
                            (ONLY use against local/staging instances!).
  -h, --help                Show this help message and exit 0

Examples:
  $(basename "$0") http://127.0.0.1:8089 --smoke-write
  $(basename "$0") https://french-elections-web-staging-xxxx-od.a.run.app --gcloud-identity-token
  $(basename "$0") https://french-elections-web-xxxx-od.a.run.app --strict-v02
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --smoke-write)
      SMOKE_WRITE="true"
      shift
      ;;
    --auth-bearer)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "ERROR: --auth-bearer requires a non-empty <token> argument." >&2
        usage >&2
        exit 1
      fi
      AUTH_BEARER_ARG="$2"
      AUTH_BEARER_SET="true"
      shift 2
      ;;
    --auth-bearer=*)
      AUTH_BEARER_ARG="${1#*=}"
      if [[ -z "$AUTH_BEARER_ARG" ]]; then
        echo "ERROR: --auth-bearer requires a non-empty <token> argument." >&2
        usage >&2
        exit 1
      fi
      AUTH_BEARER_SET="true"
      shift
      ;;
    --gcloud-identity-token)
      USE_GCLOUD_IDENTITY_TOKEN="true"
      shift
      ;;
    --strict-v02)
      STRICT_V02_EXPLICIT="true"
      CHECK_V02_HEADERS="true"
      shift
      ;;
    --skip-v02-headers)
      SKIP_V02_HEADERS="true"
      CHECK_V02_HEADERS="false"
      shift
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
      if [[ -z "$BASE_URL" ]]; then
        BASE_URL="${1%/}"
        shift
      else
        echo "ERROR: Unexpected argument: $1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$BASE_URL" ]]; then
  echo "ERROR: Missing <BASE_URL> argument." >&2
  usage >&2
  exit 1
fi

if [[ "$AUTH_BEARER_SET" == "true" && "$USE_GCLOUD_IDENTITY_TOKEN" == "true" ]]; then
  echo "ERROR: --auth-bearer and --gcloud-identity-token are mutually exclusive; pass only one." >&2
  usage >&2
  exit 1
fi

if [[ "$STRICT_V02_EXPLICIT" == "true" && "$SKIP_V02_HEADERS" == "true" ]]; then
  echo "ERROR: --strict-v02 and --skip-v02-headers are mutually exclusive; pass only one." >&2
  usage >&2
  exit 1
fi

for cmd in curl python3; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: Required command '$cmd' not found in PATH." >&2
    exit 1
  fi
done

TMP_DIR="$(mktemp -d)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

AUTH_MODE="none (public)"
AUTH_HEADER_FILE=""
if [[ "$AUTH_BEARER_SET" == "true" || "$USE_GCLOUD_IDENTITY_TOKEN" == "true" ]]; then
  AUTH_TOKEN=""
  if [[ "$USE_GCLOUD_IDENTITY_TOKEN" == "true" ]]; then
    if ! command -v gcloud >/dev/null 2>&1; then
      echo "ERROR: --gcloud-identity-token requires 'gcloud' CLI, which was not found in PATH." >&2
      exit 1
    fi
    GCLOUD_ERR_FILE="${TMP_DIR}/gcloud-auth.err"
    if ! AUTH_TOKEN="$(gcloud auth print-identity-token 2>"$GCLOUD_ERR_FILE")" || [[ -z "$AUTH_TOKEN" ]]; then
      echo "ERROR: Failed to obtain identity token via 'gcloud auth print-identity-token'." >&2
      if [[ -s "$GCLOUD_ERR_FILE" ]]; then
        head -n 3 "$GCLOUD_ERR_FILE" >&2
      fi
      echo "       Authenticate first with 'gcloud auth login' or pass --auth-bearer <token>." >&2
      exit 1
    fi
    AUTH_MODE="gcloud-identity-token (redacted)"
  else
    AUTH_TOKEN="$AUTH_BEARER_ARG"
    AUTH_BEARER_ARG=""
    AUTH_MODE="auth-bearer (redacted)"
  fi

  if [[ "$AUTH_TOKEN" == *$'\n'* || "$AUTH_TOKEN" == *$'\r'* ]]; then
    AUTH_TOKEN=""
    echo "ERROR: Authentication bearer token must be a single-line value." >&2
    exit 1
  fi

  # Write Authorization header into a mode-0600 file inside TMP_DIR and pass it
  # to curl via `-H @file` so the token never appears in stdout, stderr, or ps.
  AUTH_HEADER_FILE="${TMP_DIR}/auth-header"
  (
    umask 077
    printf 'Authorization: Bearer %s\n' "$AUTH_TOKEN" >"$AUTH_HEADER_FILE"
  )
  chmod 600 "$AUTH_HEADER_FILE"
  AUTH_TOKEN=""
fi

PASS_COUNT=0
FAIL_COUNT=0

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  echo "  [PASS] $1"
}

fail() {
  FAIL_COUNT=$((FAIL_COUNT + 1))
  echo "  [FAIL] $1" >&2
}

# Fetch URL into ${TMP_DIR}/headers (LF-normalized) and ${TMP_DIR}/body; prints HTTP status code.
# Automatically attaches the Authorization: Bearer header file when auth mode is active.
http_request() {
  local method="$1"
  local path="$2"
  local data="${3:-}"
  local url="${BASE_URL}${path}"
  local status_code
  local curl_args=(
    -sS
    --max-time 15
    -X "$method"
    -D "${TMP_DIR}/headers.raw"
    -o "${TMP_DIR}/body"
    -w "%{http_code}"
  )

  : >"${TMP_DIR}/headers.raw"
  : >"${TMP_DIR}/headers"
  : >"${TMP_DIR}/body"

  if [[ -n "$AUTH_HEADER_FILE" ]]; then
    curl_args+=(-H "@${AUTH_HEADER_FILE}")
  fi

  if [[ -n "$data" ]]; then
    curl_args+=(-H "Content-Type: application/json" --data "$data")
  fi

  status_code="$(curl "${curl_args[@]}" "$url")"

  tr -d '\r' <"${TMP_DIR}/headers.raw" >"${TMP_DIR}/headers"
  printf '%s' "$status_code"
}

assert_zero_set_cookie() {
  local label="$1"
  if grep -iE '^set-cookie:' "${TMP_DIR}/headers" >/dev/null 2>&1; then
    local found
    found="$(grep -iE '^set-cookie:' "${TMP_DIR}/headers" | tr -d '\r' | head -n 3)"
    fail "${label}: unexpected Set-Cookie header emitted (${found})"
    return 1
  fi
  pass "${label}: zero Set-Cookie headers"
}

assert_security_headers() {
  local label="$1"
  local missing=()
  local missing_joined

  grep -iE '^x-content-type-options:[[:space:]]*nosniff[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("X-Content-Type-Options: nosniff")
  grep -iE '^referrer-policy:[[:space:]]*strict-origin-when-cross-origin[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Referrer-Policy: strict-origin-when-cross-origin")
  grep -iE '^x-frame-options:[[:space:]]*deny[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("X-Frame-Options: DENY")
  grep -iE '^permissions-policy:.*camera=\(\).*microphone=\(\).*geolocation=\(\).*interest-cohort=\(\)' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Permissions-Policy")

  if [[ "$CHECK_V02_HEADERS" == "true" ]]; then
    grep -iE '^content-security-policy:[[:space:]]*[^[:space:]]' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Content-Security-Policy")
    grep -iE '^strict-transport-security:.*max-age=[0-9]+' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Strict-Transport-Security (max-age=)")
  fi

  if [[ "${#missing[@]}" -gt 0 ]]; then
    missing_joined="$(printf '%s; ' "${missing[@]}")"
    missing_joined="${missing_joined%; }"
    fail "${label}: missing/mismatched security header(s): ${missing_joined}"
    return 1
  fi
  if [[ "$CHECK_V02_HEADERS" == "true" ]]; then
    pass "${label}: security headers verified (including CSP + HSTS)"
  else
    pass "${label}: baseline security headers verified (v0.2.0 CSP + HSTS skipped)"
  fi
}

V02_HEADERS_STATUS="enabled (default)"
if [[ "$STRICT_V02_EXPLICIT" == "true" ]]; then
  V02_HEADERS_STATUS="enabled (--strict-v02)"
elif [[ "$CHECK_V02_HEADERS" != "true" ]]; then
  V02_HEADERS_STATUS="skipped (--skip-v02-headers)"
fi

echo "==============================================================================="
echo "Verifying France 2027 — Bas les masques at: ${BASE_URL}"
echo "Auth mode       : ${AUTH_MODE}"
echo "v0.2.0 headers  : ${V02_HEADERS_STATUS}"
echo "Smoke-write mode: ${SMOKE_WRITE}"
echo "==============================================================================="

echo "==> [1/5] Checking GET /api/health"
STATUS="$(http_request GET /api/health)"
if [[ "$STATUS" == "200" ]]; then
  pass "GET /api/health -> HTTP 200"
else
  fail "GET /api/health -> expected HTTP 200, got ${STATUS}"
fi
assert_zero_set_cookie "GET /api/health" || true
assert_security_headers "GET /api/health" || true
if grep -iE '^cache-control:.*no-store' "${TMP_DIR}/headers" >/dev/null 2>&1; then
  pass "GET /api/health: Cache-Control contains no-store"
else
  fail "GET /api/health: missing Cache-Control: no-store"
fi
if python3 - "${TMP_DIR}/body" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    data = json.load(fh)
assert data.get("status") == "ok", f"status={data.get('status')}"
assert isinstance(data.get("service"), str) and data["service"], "missing service"
assert isinstance(data.get("region"), str) and data["region"], "missing region"
assert isinstance(data.get("quizStatsBackend"), str) and data["quizStatsBackend"], "missing quizStatsBackend"
assert isinstance(data.get("timestamp"), str) and data["timestamp"], "missing timestamp"
print(f"    health payload: service={data['service']} region={data['region']} backend={data['quizStatsBackend']}")
PY
then
  pass "GET /api/health: JSON schema valid"
else
  fail "GET /api/health: JSON schema validation failed"
fi

echo "==> [2/5] Checking bilingual SSR/SSG, legal & SEO routes + zero-cookie compliance"
ROUTES=(
  "/fr"
  "/en"
  "/fr/themes"
  "/fr/quiz"
  "/fr/methode"
  "/fr/mentions-legales"
  "/en/mentions-legales"
  "/robots.txt"
  "/sitemap.xml"
)
for route in "${ROUTES[@]}"; do
  STATUS="$(http_request GET "$route")"
  if [[ "$STATUS" == "200" ]]; then
    pass "GET ${route} -> HTTP 200"
  else
    fail "GET ${route} -> expected HTTP 200, got ${STATUS}"
  fi
  assert_zero_set_cookie "GET ${route}" || true
  assert_security_headers "GET ${route}" || true
done

echo "==> [3/5] Checking baked portrait manifest, plate, & Guilloché blind seal"
STATUS="$(http_request GET /portraits/manifest.json)"
if [[ "$STATUS" == "200" ]]; then
  pass "GET /portraits/manifest.json -> HTTP 200"
else
  fail "GET /portraits/manifest.json -> expected HTTP 200, got ${STATUS}"
fi
assert_zero_set_cookie "GET /portraits/manifest.json" || true
assert_security_headers "GET /portraits/manifest.json" || true
if grep -iE '^cache-control:.*public.*max-age=' "${TMP_DIR}/headers" >/dev/null 2>&1; then
  pass "GET /portraits/manifest.json: long-lived public Cache-Control present"
else
  fail "GET /portraits/manifest.json: missing public max-age Cache-Control header"
fi

SAMPLE_PLATE_ID="$(python3 - "${TMP_DIR}/body" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    data = json.load(fh)
credits = data.get("credits") or []
assert len(credits) > 0, "manifest credits empty"
print(credits[0]["candidate_id"])
PY
)" || SAMPLE_PLATE_ID=""

if [[ -n "$SAMPLE_PLATE_ID" ]]; then
  pass "Portrait manifest parsed (sample plate: ${SAMPLE_PLATE_ID})"
  for asset in "/portraits/plates/${SAMPLE_PLATE_ID}.webp" "/portraits/seals/seal_a.svg"; do
    STATUS="$(http_request GET "$asset")"
    if [[ "$STATUS" == "200" ]]; then
      pass "GET ${asset} -> HTTP 200"
    else
      fail "GET ${asset} -> expected HTTP 200, got ${STATUS}"
    fi
    assert_zero_set_cookie "GET ${asset}" || true
    if grep -iE '^cache-control:.*public.*max-age=' "${TMP_DIR}/headers" >/dev/null 2>&1; then
      pass "GET ${asset}: public Cache-Control present"
    else
      fail "GET ${asset}: missing public Cache-Control header"
    fi
  done
else
  fail "Could not parse candidate_id from /portraits/manifest.json"
fi

echo "==> [4/5] Checking GET /api/quiz/stats & strict PII / allowlist rejection on POST"
STATUS="$(http_request GET /api/quiz/stats)"
if [[ "$STATUS" == "200" ]]; then
  pass "GET /api/quiz/stats -> HTTP 200"
else
  fail "GET /api/quiz/stats -> expected HTTP 200, got ${STATUS}"
fi
assert_zero_set_cookie "GET /api/quiz/stats" || true
assert_security_headers "GET /api/quiz/stats" || true

BEFORE_COMPLETIONS="$(python3 - "${TMP_DIR}/body" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    data = json.load(fh)
assert data.get("threshold") == 25, f"threshold={data.get('threshold')}"
assert data.get("gridBins") == 20, f"gridBins={data.get('gridBins')}"
assert isinstance(data.get("totalCompletions"), int) and data["totalCompletions"] >= 0
assert isinstance(data.get("thresholdMet"), bool)
assert data.get("storageBackend") in ("memory_sharded", "firestore_sharded")
if data["totalCompletions"] < 25:
    assert data["thresholdMet"] is False
    assert data["densityGrid"] is None
    assert data["questionHistograms"] is None
    assert data["topMatchCounts"] is None
print(data["totalCompletions"])
PY
)" || BEFORE_COMPLETIONS=""

if [[ -n "$BEFORE_COMPLETIONS" ]]; then
  pass "GET /api/quiz/stats: valid JSON (threshold=25, totalCompletions=${BEFORE_COMPLETIONS})"
else
  fail "GET /api/quiz/stats: JSON contract validation failed"
fi

# Valid real corpus candidate ('glucksmann') & quiz item ('q-core-01'); ONLY
# unexpected PII fields are invalid.
PII_PAYLOAD='{"kind":"core_completion","binX":10,"binY":10,"topMatchCandidateId":"glucksmann","questionDeltas":[{"itemId":"q-core-01","bucket":"0.5","priority2x":false}],"ip":"203.0.113.42","email":"citizen@example.fr","userAgent":"Mozilla/5.0"}'
STATUS="$(http_request POST /api/quiz/stats "$PII_PAYLOAD")"
if [[ "$STATUS" == "400" ]]; then
  pass "POST /api/quiz/stats (PII/extra fields) -> rejected with HTTP 400"
else
  fail "POST /api/quiz/stats (PII/extra fields) -> expected HTTP 400, got ${STATUS}"
fi
assert_zero_set_cookie "POST /api/quiz/stats (rejected PII)" || true

# Strict corpus allowlist check #1: otherwise valid payload isolating ONLY an
# unknown candidate slug (syntactically valid kebab-case, absent from corpus).
UNKNOWN_CANDIDATE_PAYLOAD='{"kind":"core_completion","binX":10,"binY":10,"topMatchCandidateId":"unknown-candidate-slug","questionDeltas":[{"itemId":"q-core-01","bucket":"0.5","priority2x":false}]}'
STATUS="$(http_request POST /api/quiz/stats "$UNKNOWN_CANDIDATE_PAYLOAD")"
if [[ "$STATUS" == "400" ]]; then
  pass "POST /api/quiz/stats (unknown candidate slug) -> rejected with HTTP 400"
else
  fail "POST /api/quiz/stats (unknown candidate slug) -> expected HTTP 400, got ${STATUS}"
fi
assert_zero_set_cookie "POST /api/quiz/stats (rejected unknown candidate slug)" || true

# Strict corpus allowlist check #2: otherwise valid payload isolating ONLY an
# unknown quiz item ID (syntactically valid kebab-case, absent from corpus).
UNKNOWN_ITEM_PAYLOAD='{"kind":"core_completion","binX":10,"binY":10,"topMatchCandidateId":"glucksmann","questionDeltas":[{"itemId":"q-unknown-item-999","bucket":"0.5","priority2x":false}]}'
STATUS="$(http_request POST /api/quiz/stats "$UNKNOWN_ITEM_PAYLOAD")"
if [[ "$STATUS" == "400" ]]; then
  pass "POST /api/quiz/stats (unknown quiz item ID) -> rejected with HTTP 400"
else
  fail "POST /api/quiz/stats (unknown quiz item ID) -> expected HTTP 400, got ${STATUS}"
fi
assert_zero_set_cookie "POST /api/quiz/stats (rejected unknown quiz item ID)" || true

echo "==> [5/5] Smoke-write & deepen_delta non-double-count check"
if [[ "$SMOKE_WRITE" == "true" ]]; then
  if [[ -z "$BEFORE_COMPLETIONS" ]]; then
    fail "--smoke-write skipped because initial GET /api/quiz/stats failed"
  else
    CORE_PAYLOAD='{"kind":"core_completion","binX":10,"binY":11,"topMatchCandidateId":"glucksmann","questionDeltas":[{"itemId":"q-core-01","bucket":"-0.5","priority2x":true}]}'
    STATUS="$(http_request POST /api/quiz/stats "$CORE_PAYLOAD")"
    if [[ "$STATUS" == "200" ]]; then
      pass "POST /api/quiz/stats (core_completion) -> HTTP 200"
    else
      fail "POST /api/quiz/stats (core_completion) -> expected HTTP 200, got ${STATUS}"
    fi
    assert_zero_set_cookie "POST /api/quiz/stats (core_completion)" || true

    EXPECTED_AFTER=$((BEFORE_COMPLETIONS + 1))
    if python3 - "${TMP_DIR}/body" "$EXPECTED_AFTER" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    data = json.load(fh)
expected = int(sys.argv[2])
assert data.get("accepted") is True, f"accepted={data.get('accepted')}"
assert data.get("totalCompletions") == expected, f"got {data.get('totalCompletions')}, expected {expected}"
PY
    then
      pass "core_completion incremented totalCompletions (${BEFORE_COMPLETIONS} -> ${EXPECTED_AFTER})"
    else
      fail "core_completion counter assertion failed"
    fi

    DEEPEN_PAYLOAD='{"kind":"deepen_delta","oldBinX":10,"oldBinY":11,"newBinX":12,"newBinY":12,"oldTopMatchCandidateId":"glucksmann","newTopMatchCandidateId":"attal","questionDeltas":[{"itemId":"q-deep-01","bucket":"0.5","priority2x":false}]}'
    STATUS="$(http_request POST /api/quiz/stats "$DEEPEN_PAYLOAD")"
    if [[ "$STATUS" == "200" ]]; then
      pass "POST /api/quiz/stats (deepen_delta) -> HTTP 200"
    else
      fail "POST /api/quiz/stats (deepen_delta) -> expected HTTP 200, got ${STATUS}"
    fi
    assert_zero_set_cookie "POST /api/quiz/stats (deepen_delta)" || true

    if python3 - "${TMP_DIR}/body" "$EXPECTED_AFTER" <<'PY'
import json, sys
with open(sys.argv[1], "r", encoding="utf-8") as fh:
    data = json.load(fh)
expected = int(sys.argv[2])
assert data.get("accepted") is True, f"accepted={data.get('accepted')}"
assert data.get("applied") is True, f"applied={data.get('applied')}"
assert data.get("totalCompletions") == expected, f"double-counted! got {data.get('totalCompletions')}, expected {expected}"
PY
    then
      pass "deepen_delta applied with ZERO double-counting (totalCompletions stayed ${EXPECTED_AFTER})"
    else
      fail "deepen_delta non-double-count assertion failed"
    fi
  fi
else
  echo "  [SKIP] --smoke-write not passed (live production counters untouched)."
fi

echo "==============================================================================="
echo "Verification summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed"
echo "==============================================================================="

if [[ "$FAIL_COUNT" -gt 0 ]]; then
  exit 1
fi
