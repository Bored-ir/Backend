#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/.."

ENV_FILE="${LOCUST_ENV_FILE:-$ROOT/.env}"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy load_tests/.env.example to load_tests/.env and set credentials." >&2
  exit 2
fi
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a

: "${LOCUST_PHONE:?Set LOCUST_PHONE in $ENV_FILE}"
: "${LOCUST_PASSWORD:?Set LOCUST_PASSWORD in $ENV_FILE}"
LOCUST_HOST="${LOCUST_HOST:-http://localhost:8000}"
LOCUST_SPAWN_RATE="${LOCUST_SPAWN_RATE:-10}"
LOCUST_RUN_TIME="${LOCUST_RUN_TIME:-5m}"
export LOCUST_HOST LOCUST_PHONE LOCUST_PASSWORD
export LOCUST_RUN_ID="${LOCUST_RUN_ID:-run-$(date -u +%Y%m%dT%H%M%SZ)}"

mkdir -p "$ROOT/reports"
if ! python "$ROOT/scripts/check_backend.py"; then
  echo "Backend precheck failed. Start the backend and verify the local test credentials." >&2
  exit 3
fi
if ! python -m locust --version >/dev/null 2>&1; then
  echo "Locust is unavailable in this Python environment. Install load_tests/requirements.txt first." >&2
  exit 4
fi

echo "Run id: $LOCUST_RUN_ID (keep this value for cleanup after an interrupted run)."
for users in 10 20 30 50 100 250; do
  echo "Starting $users-user test; reports use test_${users}_users prefix."
  python -m locust \
    -f "$ROOT/locust/locustfile.py" \
    --headless \
    --host "$LOCUST_HOST" \
    --users "$users" \
    --spawn-rate "$LOCUST_SPAWN_RATE" \
    --run-time "$LOCUST_RUN_TIME" \
    --csv "$ROOT/reports/test_${users}_users" \
    --only-summary
done

python "$ROOT/scripts/generate_comparison.py"
echo "All six levels completed. Reports: $ROOT/reports"
