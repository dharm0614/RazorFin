#!/usr/bin/env bash
# Sync .env + credential B64 vars to Railway API and poller services, then deploy.
# Prerequisites: railway login (or RAILWAY_TOKEN), railway link in project root.
set -euo pipefail

# Railway CLI accepts RAILWAY_TOKEN or RAILWAY_API_TOKEN
if [ -n "${RAILWAY_API_TOKEN:-}" ] && [ -z "${RAILWAY_TOKEN:-}" ]; then
  export RAILWAY_TOKEN="$RAILWAY_API_TOKEN"
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v "$HOME/.local/bin/railway" &>/dev/null; then
  RAILWAY="$HOME/.local/bin/railway"
elif command -v railway &>/dev/null; then
  RAILWAY="railway"
else
  RAILWAY="npx railway"
fi

echo "Using Railway CLI: $RAILWAY"
$RAILWAY --version
echo ""
echo "=== whoami ==="
if ! $RAILWAY whoami; then
  echo ""
  echo "ERROR: Railway auth failed. Set a valid RAILWAY_TOKEN (Account → Tokens)."
  echo "Then link this directory: railway link -p <project-id> -e production"
  exit 1
fi
echo ""

if [ -n "${RAILWAY_PROJECT_ID:-}" ]; then
  echo "=== link project ${RAILWAY_PROJECT_ID} ==="
  $RAILWAY link -p "$RAILWAY_PROJECT_ID" -e "${RAILWAY_ENVIRONMENT:-production}" || true
fi
echo ""

if [ ! -f .env ]; then
  echo "ERROR: .env not found in $ROOT"
  exit 1
fi

# Service names (override if yours differ)
API_SERVICE="${RAILWAY_API_SERVICE:-}"
POLLER_SERVICE="${RAILWAY_POLLER_SERVICE:-}"

if [ -z "$API_SERVICE" ] || [ -z "$POLLER_SERVICE" ]; then
  echo "=== service list ==="
  $RAILWAY service list
  if [ -z "$API_SERVICE" ]; then
    read -r -p "Enter API service name: " API_SERVICE
  fi
  if [ -z "$POLLER_SERVICE" ]; then
    read -r -p "Enter poller service name: " POLLER_SERVICE
  fi
fi

SKIP_RE='^(APNS_KEY_PATH|FIREBASE_CREDENTIALS|GOOGLE_APPLICATION_CREDENTIALS|APNS_KEY_B64|FIREBASE_CREDENTIALS_B64|BIGQUERY_CREDENTIALS_B64)$'

set_vars_for_service() {
  local svc="$1"
  echo ""
  echo "=== Setting variables on service: $svc ==="

  local batch=()
  while IFS= read -r line || [ -n "$line" ]; do
    line="${line%%#*}"
    line="$(echo "$line" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
    [ -z "$line" ] && continue
    [[ "$line" =~ ^[A-Za-z_][A-Za-z0-9_]*= ]] || continue
    key="${line%%=*}"
    if [[ "$key" =~ $SKIP_RE ]]; then
      echo "  skip $key (handled separately)"
      continue
    fi
    batch+=("$line")
  done < .env

  # Railway-specific overrides (merged after .env batch)
  local extras=(
    "APNS_KEY_ID=KW9A23Y745"
    "APNS_TEAM_ID=QU4NC9939R"
    "APNS_BUNDLE_ID=com.razorfin.app"
    "APNS_HOST=https://api.push.apple.com"
    "FIREBASE_PROJECT_ID=razorfin-e4f31"
    "BIGQUERY_PROJECT_ID=razorfin-analytics"
    "BIGQUERY_DATASET=subscriber_behavior"
    "PLAID_ENV=sandbox"
    "RESEND_FROM_EMAIL=support@razorfin.app"
    "APP_PUBLIC_URL=https://razorfin-api-production.up.railway.app"
  )

  echo "  Setting $((${#batch[@]} + ${#extras[@]})) variables (--skip-deploys)..."
  $RAILWAY variable set --service "$svc" --skip-deploys "${batch[@]}" "${extras[@]}"

  for cred in secrets/AuthKey_KW9A23Y745.p8 secrets/firebase-adminsdk.json secrets/razorfin-bigquery-key.json; do
    if [ ! -f "$cred" ]; then
      echo "ERROR: missing $cred"
      exit 1
    fi
  done

  APNS_KEY_B64=$(base64 -i "secrets/AuthKey_KW9A23Y745.p8" | tr -d '\n')
  FIREBASE_CREDENTIALS_B64=$(base64 -i "secrets/firebase-adminsdk.json" | tr -d '\n')
  BIGQUERY_CREDENTIALS_B64=$(base64 -i "secrets/razorfin-bigquery-key.json" | tr -d '\n')

  echo "  Setting credential B64 variables..."
  $RAILWAY variable set --service "$svc" --skip-deploys \
    "APNS_KEY_B64=$APNS_KEY_B64" \
    "FIREBASE_CREDENTIALS_B64=$FIREBASE_CREDENTIALS_B64" \
    "BIGQUERY_CREDENTIALS_B64=$BIGQUERY_CREDENTIALS_B64"
}

set_vars_for_service "$API_SERVICE"
set_vars_for_service "$POLLER_SERVICE"

echo ""
echo "=== Deploy API: $API_SERVICE ==="
$RAILWAY up --service "$API_SERVICE" --detach

echo ""
echo "=== Deploy poller: $POLLER_SERVICE ==="
$RAILWAY up --service "$POLLER_SERVICE" --detach

echo ""
echo "=== status ==="
$RAILWAY status

echo ""
echo "=== domain (API) ==="
$RAILWAY domain --service "$API_SERVICE"

echo ""
echo "Done."
