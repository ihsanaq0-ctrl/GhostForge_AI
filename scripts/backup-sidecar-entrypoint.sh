#!/bin/bash
# GhostForge AI — Backup sidecar entrypoint
#
# Designed to run as a Docker sidecar container alongside the main stack.
# Runs backup-all.sh on a configurable schedule, then sleeps.
#
# Usage: docker run --rm -v /var/run/docker.sock:/var/run/docker.sock ...
#
# Environment variables:
#   BACKUP_SCHEDULE  cron expression (default: "0 3 * * *" = daily 3 AM)
#   BACKUP_DIR       backup output directory (default: /backups)

set -euo pipefail

SCHEDULE="${BACKUP_SCHEDULE:-"0 3 * * *"}"
BACKUP_DIR="${BACKUP_DIR:-/backups}"

echo "Starting GhostForge backup sidecar..."
echo "  Schedule: $SCHEDULE"
echo "  Output:   $BACKUP_DIR"
echo ""

# Run once on startup (immediate verification)
echo "Running initial backup..."
bash /scripts/backup-all.sh
echo ""

# Install cron schedule and run
echo "$SCHEDULE root bash /scripts/backup-all.sh >> /var/log/backup.log 2>&1" > /etc/crontab

echo "Entering cron loop with schedule: $SCHEDULE"
exec crond -f -l 2
