#!/usr/bin/env bash
# =============================================================================
# France 2027 — Bas les masques (`french-elections-web`)
# Step 04: Automated E2E + CNIL Art. 9 Zero-Cookie / Zero-PII Verification
#
# Works identically against a local Docker container (http://127.0.0.1:8089)
# and the live GCP Cloud Run HTTPS URL (https://<service>-...run.app).
#
# By default, runs strictly read-only + rejected-invalid-POST checks so live
# production quiz counters are NEVER mutated. Pass `--smoke-write` ONLY against
# local/staging instances to test `core_completion` + `deepen_delta` zero
# double-counting end-to-end.
#
# Usage:
#   infra/04-verify-production.sh <BASE_URL> [--smoke-write]
# =============================================================================
set -euo pipefail

BASE_URL=""
SMOKE_WRITE="false"

usage() {
  cat <<EOF
Usage: $(basename "$0") <BASE_URL> [--smoke-write]

Examples:
  $(basename "$0") http://127.0.0.1:8089 --smoke-write
  $(basename "$0") https://french-elections-web-xxxx-od.a.run.app
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --smoke-write)
      SMOKE_WRITE="true"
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
http_request() {
  local method="$1"
  local path="$2"
  local data="${3:-}"
  local url="${BASE_URL}${path}"
  local status_code

  : >"${TMP_DIR}/headers.raw"
  : >"${TMP_DIR}/headers"
  : >"${TMP_DIR}/body"

  if [[ -n "$data" ]]; then
    status_code="$(curl -sS --max-time 15 \
      -X "$method" \
      -H "Content-Type: application/json" \
      -D "${TMP_DIR}/headers.raw" \
      -o "${TMP_DIR}/body" \
      -w "%{http_code}" \
      --data "$data" \
      "$url")"
  else
    status_code="$(curl -sS --max-time 15 \
      -X "$method" \
      -D "${TMP_DIR}/headers.raw" \
      -o "${TMP_DIR}/body" \
      -w "%{http_code}" \
      "$url")"
  fi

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

  grep -iE '^x-content-type-options:[[:space:]]*nosniff[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("X-Content-Type-Options: nosniff")
  grep -iE '^referrer-policy:[[:space:]]*strict-origin-when-cross-origin[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Referrer-Policy: strict-origin-when-cross-origin")
  grep -iE '^x-frame-options:[[:space:]]*deny[[:space:]]*$' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("X-Frame-Options: DENY")
  grep -iE '^permissions-policy:.*camera=\(\).*microphone=\(\).*geolocation=\(\).*interest-cohort=\(\)' "${TMP_DIR}/headers" >/dev/null 2>&1 || missing+=("Permissions-Policy")

  if [[ "${#missing[@]}" -gt 0 ]]; then
    fail "${label}: missing/mismatched security header(s): ${missing[*]}"
    return 1
  fi
  pass "${label}: security headers verified"
}

echo "==============================================================================="
echo "Verifying France 2027 — Bas les masques at: ${BASE_URL}"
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

echo "==> [2/5] Checking bilingual SSR/SSG routes & zero-cookie compliance"
ROUTES=(
  "/fr"
  "/en"
  "/fr/themes"
  "/fr/quiz"
  "/fr/methode"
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

echo "==> [4/5] Checking GET /api/quiz/stats & strict PII rejection on POST"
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

PII_PAYLOAD='{"kind":"core_completion","binX":10,"binY":10,"topMatchCandidateId":"bardella","questionDeltas":[{"itemId":"core-01","bucket":"0.5","priority2x":false}],"ip":"203.0.113.42","email":"citizen@example.fr","userAgent":"Mozilla/5.0"}'
STATUS="$(http_request POST /api/quiz/stats "$PII_PAYLOAD")"
if [[ "$STATUS" == "400" ]]; then
  pass "POST /api/quiz/stats (PII/extra fields) -> rejected with HTTP 400"
else
  fail "POST /api/quiz/stats (PII/extra fields) -> expected HTTP 400, got ${STATUS}"
fi
assert_zero_set_cookie "POST /api/quiz/stats (rejected PII)" || true

echo "==> [5/5] Smoke-write & deepen_delta non-double-count check"
if [[ "$SMOKE_WRITE" == "true" ]]; then
  if [[ -z "$BEFORE_COMPLETIONS" ]]; then
    fail "--smoke-write skipped because initial GET /api/quiz/stats failed"
  else
    CORE_PAYLOAD='{"kind":"core_completion","binX":10,"binY":11,"topMatchCandidateId":"glucksmann","questionDeltas":[{"itemId":"core-01","bucket":"-0.5","priority2x":true}]}'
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

    DEEPEN_PAYLOAD='{"kind":"deepen_delta","oldBinX":10,"oldBinY":11,"newBinX":12,"newBinY":12,"oldTopMatchCandidateId":"glucksmann","newTopMatchCandidateId":"attal","questionDeltas":[{"itemId":"deepen-01","bucket":"0.5","priority2x":false}]}'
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
