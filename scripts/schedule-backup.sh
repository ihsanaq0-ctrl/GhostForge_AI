#!/bin/bash
# GhostForge AI — Schedule Automated Backups
#
# Sets up a cron job to run backup-all.sh on a schedule.
# For Windows, see instead: scripts/schedule-backup.ps1
#
# Usage:
#   bash scripts/schedule-backup.sh                  # Daily at 3 AM (default)
#   bash scripts/schedule-backup.sh --hourly         # Every hour
#   bash scripts/schedule-backup.sh --custom "0 2 * * 0"  # Weekly (Sunday 2 AM)
#   bash scripts/schedule-backup.sh --remove         # Remove the cron job

set -euo pipefail

SCRIPTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPTS_DIR/.." && pwd)"
CRON_JOB_TAG="# ghostforge-backup"

case "${1:-}" in
  --remove)
    echo "Removing GhostForge backup cron job..."
    crontab -l 2>/dev/null | grep -v "$CRON_JOB_TAG" | grep -v "$SCRIPTS_DIR/backup-all.sh" | crontab -
    echo "✓ Removed"
    exit 0
    ;;
  --hourly)
    SCHEDULE="0 * * * *"
    LABEL="hourly"
    ;;
  --custom)
    SCHEDULE="${2:-}"
    if [ -z "$SCHEDULE" ]; then echo "Error: --custom requires a cron expression"; exit 1; fi
    LABEL="custom ($SCHEDULE)"
    ;;
  *)
    SCHEDULE="0 3 * * *"  # Daily at 3 AM
    LABEL="daily at 3 AM"
    ;;
esac

# Build the cron line
CRON_LINE="$SCHEDULE cd $PROJECT_DIR && bash $SCRIPTS_DIR/backup-all.sh >> $PROJECT_DIR/logs/backup.log 2>&1 $CRON_JOB_TAG"

# Check if already scheduled
EXISTING=$(crontab -l 2>/dev/null | grep "$CRON_JOB_TAG" || true)
if [ -n "$EXISTING" ]; then
  echo "Replacing existing cron job..."
  crontab -l 2>/dev/null | grep -v "$CRON_JOB_TAG" | crontab -
fi

# Add the job
(crontab -l 2>/dev/null || true; echo "$CRON_LINE") | crontab -

echo "✓ Backup scheduled: $LABEL"
echo "  Logs: $PROJECT_DIR/logs/backup.log"
echo ""
echo "To remove: bash scripts/schedule-backup.sh --remove"
