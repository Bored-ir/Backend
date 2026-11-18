#!/usr/bin/env bash

set -Eeuo pipefail

cd "$(dirname "$0")/.."

if [[ -n "${COMPOSE_FILE:-}" ]]; then
    export COMPOSE_FILE="${COMPOSE_FILE}:compose.test.yaml"
else
    export COMPOSE_FILE="compose.yaml:compose.test.yaml"
fi

docker_compose() {
    docker compose "$@"
}

echo "======================================"
echo "Starting KarBoard test environment"
echo "======================================"

# Prepare coverage directory
mkdir -p coverage-report
sudo chown -R 10001:10001 coverage-report

# Start PostgreSQL and wait until healthy
docker compose up -d --wait db

echo ""
echo "======================================"
echo "Running pytest and generating coverage"
echo "======================================"

# Run tests without pytest cache to avoid permission warnings
docker compose run --rm test \
    pytest \
    -p no:cacheprovider \
    -v \
    --cov \
    --cov-report=term-missing \
    --cov-report=html:/coverage-report

echo ""
echo "======================================"
echo "Tests completed successfully!"
echo "======================================"

echo ""
echo "Coverage report:"
echo "$(pwd)/coverage-report/index.html"

# Restore host ownership
sudo chown -R "$(id -u):$(id -g)" coverage-report

# Open coverage report
if command -v xdg-open >/dev/null 2>&1; then
    xdg-open coverage-report/index.html >/dev/null 2>&1 &
fi
