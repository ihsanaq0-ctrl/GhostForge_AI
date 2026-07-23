#!/bin/bash
# ============================================================================
# GhostForge AI — Cron Setup for Automated Backups
# ============================================================================
# Run once to install backup cron jobs. Uses the existing backup-all script.
#
# Usage:
#   sudo ./scripts-cron-setup.sh [backup-directory]
# ============================================================================

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_DIR="${1:-${SCRIPT_DIR}/../backups}"
DEFAULT_BACKUP_SCRIPT="${SCRIPT_DIR}/scripts-backup-all.sh"

# Ensure backup directory exists
mkdir -p "${BACKUP_DIR}"

# Create the cron configuration
CRON_FILE="/etc/cron.d/ghostforge-backups"
CRON_SPEC="0 2 * * * root ${DEFAULT_BACKUP_SCRIPT} ${BACKUP_DIR} >/dev/null 2>&1"

# Install cron job
if [ -d "/etc/cron.d" ]; then
    echo "Installing backup cron job to ${CRON_FILE}..."
    echo "# GhostForge AI — Automated daily backup at 2 AM
# Installed by scripts-cron-setup.sh on $(date -I)
${CRON_SPEC}
" > "${CRON_FILE}"
    chmod 644 "${CRON_FILE}"
    echo "✅ Backup cron installed: daily at 2 AM → ${BACKUP_DIR}"
else
    echo "⚠ /etc/cron.d not found. Adding to current user's crontab instead..."
    (crontab -l 2>/dev/null || true; echo "0 2 * * * ${DEFAULT_BACKUP_SCRIPT} ${BACKUP_DIR} >/dev/null 2>&1") | crontab -
    echo "✅ Added to crontab: daily at 2 AM → ${BACKUP_DIR}"
fi

# Quick test
echo ""
echo "To test the backup script manually:"
echo "  ${DEFAULT_BACKUP_SCRIPT} ${BACKUP_DIR}"
echo ""
echo "Backup location: ${BACKUP_DIR}"
