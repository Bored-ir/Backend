#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ $# -ne 1 || ! "$1" =~ ^(10|20|30|50|100|250)$ ]]; then
  echo "Usage: $0 {10|20|30|50|100|250}" >&2
  exit 2
fi
USERS="$1"
ENV_FILE="${LOCUST_ENV_FILE:-$ROOT/.env}"
if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy load_tests/.env.example to load_tests/.env." >&2
  exit 2
fi
set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
: "${LOCUST_PHONE:?Set LOCUST_PHONE in $ENV_FILE}"
: "${LOCUST_PASSWORD:?Set LOCUST_PASSWORD in $ENV_FILE}"
LOCUST_HOST="${LOCUST_HOST:-http://localhost:8000}"
export LOCUST_HOST LOCUST_PHONE LOCUST_PASSWORD
export LOCUST_RUN_ID="${LOCUST_RUN_ID:-run-$(date -u +%Y%m%dT%H%M%SZ)}"
mkdir -p "$ROOT/reports"
python "$ROOT/scripts/check_backend.py" || {
  echo "Backend precheck failed. Start the backend and verify the local test credentials." >&2
  exit 3
}
python -m locust \
  -f "$ROOT/locust/locustfile.py" --headless \
  --host "$LOCUST_HOST" --users "$USERS" \
  --spawn-rate "${LOCUST_SPAWN_RATE:-10}" \
  --run-time "${LOCUST_RUN_TIME:-5m}" \
  --csv "$ROOT/reports/test_${USERS}_users" --only-summary
