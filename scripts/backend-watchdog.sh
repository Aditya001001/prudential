#!/bin/bash
# Health-checks the backend and restarts it if it stops responding.
# Run periodically (e.g. via cron, see scripts/install-watchdog-cron.sh).
#
# Why this exists: gunicorn runs a fixed pool of worker processes. If every
# worker gets stuck on a hung request at once, the process is still "active"
# (systemd sees no crash) but stops answering any HTTP request. This script
# is the external check that notices that condition and recovers from it.
set -uo pipefail

LOG_TAG="prudential-backend-watchdog"
HEALTH_URL="http://127.0.0.1:5001/api/auth/session"
TIMEOUT_SECONDS=10

if curl -fsS --max-time "$TIMEOUT_SECONDS" -o /dev/null "$HEALTH_URL"; then
    exit 0
fi

logger -t "$LOG_TAG" "Health check failed (no response from $HEALTH_URL within ${TIMEOUT_SECONDS}s); restarting prudential-backend.service"
systemctl restart prudential-backend.service
