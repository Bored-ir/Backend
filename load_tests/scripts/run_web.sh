#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$ROOT/.." && pwd)"
ENV_FILE="${LOCUST_ENV_FILE:-$ROOT/.env}"

if [[ ! -f "$ENV_FILE" ]]; then
  echo "Missing $ENV_FILE. Copy load_tests/.env.example to load_tests/.env and set local test credentials." >&2
  exit 2
fi

if [[ -x "$REPO_ROOT/.venv-load/bin/python" ]]; then
  PYTHON="$REPO_ROOT/.venv-load/bin/python"
elif [[ -n "${VIRTUAL_ENV:-}" && -x "$VIRTUAL_ENV/bin/python" ]]; then
  PYTHON="$VIRTUAL_ENV/bin/python"
else
  PYTHON="$(command -v python3 || true)"
fi
if [[ -z "$PYTHON" ]] || ! "$PYTHON" -m locust --version >/dev/null 2>&1; then
  echo "Locust is unavailable. Install load_tests/requirements.txt in .venv-load or the active Python environment." >&2
  exit 4
fi

set -a
# shellcheck disable=SC1090
source "$ENV_FILE"
set +a
: "${LOCUST_PHONE:?Set LOCUST_PHONE in $ENV_FILE}"
: "${LOCUST_PASSWORD:?Set LOCUST_PASSWORD in $ENV_FILE}"
LOCUST_HOST="${LOCUST_HOST:-http://localhost:8000}"
LOCUST_WEB_HOST="${LOCUST_WEB_HOST:-127.0.0.1}"
LOCUST_WEB_PORT="${LOCUST_WEB_PORT:-8089}"
export LOCUST_HOST LOCUST_PHONE LOCUST_PASSWORD
export LOCUST_RUN_ID="${LOCUST_RUN_ID:-gui-$(date -u +%Y%m%dT%H%M%SZ)}"

echo "Locust UI: http://localhost:$LOCUST_WEB_PORT (target: $LOCUST_HOST)"
echo "Run id: $LOCUST_RUN_ID (keep it for cleanup if the process is interrupted)."
exec "$PYTHON" -m locust \
  -f "$ROOT/locust/locustfile.py" \
  --host "$LOCUST_HOST" \
  --web-host "$LOCUST_WEB_HOST" \
  --web-port "$LOCUST_WEB_PORT"
