#!/bin/bash
# ============================================================================
# GhostForge AI - PostgreSQL Backup Script
# ============================================================================
# Creates a timestamped backup of the PostgreSQL database
# Usage: ./backup.sh [database_name] [backup_dir]
# ============================================================================

set -euo pipefail

# Configuration
DB_NAME="${1:-postgres}"
BACKUP_DIR="${2:-.}"
BACKUP_TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="${BACKUP_DIR}/backup_${DB_NAME}_${BACKUP_TIMESTAMP}.sql.gz"
BACKUP_MANIFEST="${BACKUP_DIR}/backup_manifest_${BACKUP_TIMESTAMP}.txt"

# Ensure backup directory exists
mkdir -p "$BACKUP_DIR"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "${BACKUP_MANIFEST}"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "${BACKUP_MANIFEST}" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "${BACKUP_MANIFEST}"
}

# Trap errors
trap 'log_error "Backup failed"; exit 1' ERR

# Start backup
log_info "Starting PostgreSQL backup for database: $DB_NAME"
log_info "Backup directory: $BACKUP_DIR"
log_info "Backup file: $BACKUP_FILE"

# Check database connectivity
if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    log_error "PostgreSQL server is not accessible"
    exit 1
fi

log_info "PostgreSQL server is accessible"

# Perform backup with compression
if pg_dump -h localhost -U postgres "$DB_NAME" 2>> "${BACKUP_MANIFEST}" | gzip > "$BACKUP_FILE" 2>> "${BACKUP_MANIFEST}"; then
    BACKUP_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    log_success "Backup completed successfully"
    log_info "Backup size: $BACKUP_SIZE"
    log_info "Location: $BACKUP_FILE"
else
    log_error "pg_dump failed"
    exit 1
fi

# Verify backup integrity
if gzip -t "$BACKUP_FILE" 2>> "${BACKUP_MANIFEST}"; then
    log_info "Backup integrity verified"
else
    log_error "Backup integrity check failed"
    exit 1
fi

# Generate backup metadata
{
    echo "Backup Information"
    echo "=================="
    echo "Database: $DB_NAME"
    echo "Timestamp: $BACKUP_TIMESTAMP"
    echo "File: $BACKUP_FILE"
    echo "Size: $BACKUP_SIZE"
    echo "Status: Success"
    echo ""
    echo "To restore, use:"
    echo "gunzip < $BACKUP_FILE | psql -h localhost -U postgres $DB_NAME"
} >> "${BACKUP_MANIFEST}"

log_info "Backup manifest saved to: $BACKUP_MANIFEST"

# Optional: Remove old backups (older than 30 days)
if command -v find &> /dev/null; then
    log_info "Cleaning up old backups (older than 30 days)..."
    find "$BACKUP_DIR" -name "backup_${DB_NAME}_*.sql.gz" -mtime +30 -delete || log_info "No old backups to remove"
fi

exit 0
