
#!/usr/bin/env bash

set -Eeuo pipefail

cd "$(dirname "$0")/.."

echo "======================================"
echo "Starting KarBoard test environment"
echo "======================================"

docker compose up -d --wait db redis

echo ""
echo "======================================"
echo "Running tests and generating coverage"
echo "======================================"

docker compose run --rm --no-deps web sh -c '
    set -e

    export COVERAGE_FILE=/tmp/karboard-coverage

    echo ""
    echo "Preparing coverage..."
    coverage erase

    echo ""
    echo "Running Django tests..."
    coverage run --rcfile=scripts/.coveragerc manage.py test "$@"

    echo ""
    echo "Generating coverage summary..."
    coverage report --rcfile=scripts/.coveragerc -m

    echo ""
    echo "Generating HTML report..."
    coverage html \
        --rcfile=scripts/.coveragerc \
        --directory=/tmp/karboard-htmlcov

    echo ""
    echo "Copying report to host..."
    cp -r /tmp/karboard-htmlcov/. /app/.coverage-data/

    echo ""
    echo "Coverage report generated successfully."
' sh "$@"

echo ""
echo "======================================"
echo "All tests passed successfully!"
echo "======================================"

echo ""
echo "HTML coverage report:"
echo "$(pwd)/.coverage-data/index.html"

if command -v xdg-open >/dev/null 2>&1; then
    xdg-open .coverage-data/index.html >/dev/null 2>&1 &
fi
