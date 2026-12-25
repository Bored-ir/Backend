#!/usr/bin/env bash

set -Eeuo pipefail

# ==========================================
# Configuration
# ==========================================

BASE_DIR="/home/fpna/KarBoard/deploy"
APP_DIR="$BASE_DIR/app"

LOG_DIR="$BASE_DIR/logs"
STATE_DIR="$BASE_DIR/state"

LIVE_LOG="$LOG_DIR/live.log"
ERROR_LOG="$LOG_DIR/error.log"
DEPLOYED_FILE="$STATE_DIR/deployed_commit"

BRANCH="develop"

# Match the project created by running Compose from deploy/app.
COMPOSE_PROJECT="app"

# Check GitHub every 10 seconds.
INTERVAL=10

# ==========================================
# Directories and logging
# ==========================================

mkdir -p "$LOG_DIR" "$STATE_DIR"

log_live() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LIVE_LOG"
}

log_error() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: $1" >> "$ERROR_LOG"
}

# Prevent multiple deployment processes.
exec 9>"$STATE_DIR/deploy.lock"

if ! flock -n 9; then
    log_error "Another deployment process is already running."
    exit 1
fi

# ==========================================
# Validate environment
# ==========================================

validate_environment() {
    if [[ ! -d "$APP_DIR/.git" ]]; then
        log_error "Git repository not found: $APP_DIR"
        return 1
    fi

    if [[ ! -f "$APP_DIR/.env" ]]; then
        log_error ".env file is missing."
        return 1
    fi

    if [[ ! -d "$APP_DIR/wheelhouse" ]]; then
        log_error "wheelhouse directory is missing."
        return 1
    fi

    if [[ -f "$APP_DIR/compose.yaml" ]]; then
        COMPOSE_FILE="$APP_DIR/compose.yaml"
    elif [[ -f "$APP_DIR/docker-compose.yml" ]]; then
        COMPOSE_FILE="$APP_DIR/docker-compose.yml"
    else
        log_error "Docker Compose file not found."
        return 1
    fi

    if ! git -C "$APP_DIR" remote get-url origin \
        >/dev/null 2>>"$ERROR_LOG"; then
        log_error "Git origin remote is not configured."
        return 1
    fi

    if ! command -v docker >/dev/null 2>&1; then
        log_error "Docker command not found."
        return 1
    fi

    if ! command -v flock >/dev/null 2>&1; then
        log_error "flock command not found."
        return 1
    fi

    if ! docker info >/dev/null 2>>"$ERROR_LOG"; then
        log_error "Cannot connect to Docker."
        return 1
    fi
}

# ==========================================
# Check GitHub and deploy
# ==========================================

rollback_deployment() {
    local PREVIOUS_COMMIT="$1"
    local FAILURE_REASON="$2"

    log_error "$FAILURE_REASON"

    if [[ -z "$PREVIOUS_COMMIT" ]]; then
        log_error "Rollback failed: previous deployed commit is unknown."
        return 1
    fi

    log_live "Rolling back to previous commit: ${PREVIOUS_COMMIT:0:8}"

    if ! git -C "$APP_DIR" reset --hard "$PREVIOUS_COMMIT" \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        log_error "Rollback failed: could not restore source commit ${PREVIOUS_COMMIT:0:8}."
        return 1
    fi

    if ! docker compose \
        -p "$COMPOSE_PROJECT" \
        --project-directory "$APP_DIR" \
        -f "$COMPOSE_FILE" \
        config --quiet \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        log_error "Rollback failed: previous Compose configuration is invalid."
        return 1
    fi

    if ! docker compose \
        -p "$COMPOSE_PROJECT" \
        --project-directory "$APP_DIR" \
        -f "$COMPOSE_FILE" \
        up -d --build \
        db redis migrate web celery celery-beat \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        log_error "Rollback failed: could not rebuild and restart the previous version."
        return 1
    fi

    if ! printf '%s\n' "$PREVIOUS_COMMIT" > "$DEPLOYED_FILE"; then
        log_error "Rollback completed, but could not save the restored commit."
        return 1
    fi

    log_live "Rollback successful. Restored commit: ${PREVIOUS_COMMIT:0:8}"
    return 0
}

check_for_updates() {
    log_live "Checking GitHub branch: $BRANCH"

    # Fetch the latest develop commit.
    if ! git -C "$APP_DIR" fetch \
        --quiet \
        --depth=1 \
        origin \
        "+refs/heads/$BRANCH:refs/remotes/origin/$BRANCH" \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        log_error "Git fetch failed. Retrying in ${INTERVAL}s."
        return 1
    fi

    local REMOTE_COMMIT

    if ! REMOTE_COMMIT=$(git -C "$APP_DIR" rev-parse \
        "refs/remotes/origin/$BRANCH" 2>>"$ERROR_LOG"); then

        log_error "Could not determine remote commit."
        return 1
    fi

    local DEPLOYED_COMMIT=""

    if [[ -f "$DEPLOYED_FILE" ]]; then
        DEPLOYED_COMMIT="$(cat "$DEPLOYED_FILE")"
    fi

    # Nothing changed.
    if [[ "$REMOTE_COMMIT" == "$DEPLOYED_COMMIT" ]]; then
        log_live "No changes. Commit: ${REMOTE_COMMIT:0:8}"
        return 0
    fi

    log_live "New commit detected: ${REMOTE_COMMIT:0:8}"

    # Keep the last recorded deployment available in case this update fails.
    local PREVIOUS_COMMIT="$DEPLOYED_COMMIT"

    if [[ -z "$PREVIOUS_COMMIT" ]]; then
        if ! PREVIOUS_COMMIT=$(git -C "$APP_DIR" rev-parse HEAD \
            2>>"$ERROR_LOG"); then

            log_error "Could not determine the previous commit for rollback."
            return 1
        fi
    fi

    # Update the checked-out source code.
    if ! git -C "$APP_DIR" reset --hard "$REMOTE_COMMIT" \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        log_error "Git reset failed."
        return 1
    fi

    log_live "Source code updated."

    # Validate Compose configuration.
    if ! docker compose \
        -p "$COMPOSE_PROJECT" \
        --project-directory "$APP_DIR" \
        -f "$COMPOSE_FILE" \
        config --quiet \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        rollback_deployment "$PREVIOUS_COMMIT" \
            "Compose configuration validation failed."
        return 1
    fi

    log_live "Building and starting application services."

    # Do not start the test service during deployment.
    # -d runs Compose in the background.
    if ! docker compose \
        -p "$COMPOSE_PROJECT" \
        --project-directory "$APP_DIR" \
        -f "$COMPOSE_FILE" \
        up -d --build \
        db redis migrate web celery celery-beat \
        >>"$LIVE_LOG" 2>>"$ERROR_LOG"; then

        rollback_deployment "$PREVIOUS_COMMIT" \
            "Docker Compose deployment failed."
        return 1
    fi

    # Save the commit only after Compose succeeds.
    if ! printf '%s\n' "$REMOTE_COMMIT" > "$DEPLOYED_FILE"; then
        log_error "Could not save deployed commit."
        return 1
    fi

    log_live "Deployment successful. Commit: ${REMOTE_COMMIT:0:8}"

    return 0
}

# ==========================================
# Main
# ==========================================

if ! validate_environment; then
    log_error "Environment validation failed. Monitor stopped."
    exit 1
fi

log_live "CD monitor started. Branch: $BRANCH. Interval: ${INTERVAL}s"

while true; do
    if ! check_for_updates; then
        log_live "Check or deployment failed. Will retry in ${INTERVAL}s."
    fi

    sleep "$INTERVAL"
done
