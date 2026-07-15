#!/bin/bash
# ============================================================================
# GhostForge AI - PostgreSQL Restore Script
# ============================================================================
# Restores a PostgreSQL database from backup
# Usage: ./restore.sh backup_file [database_name]
# ============================================================================

set -euo pipefail

# Configuration
BACKUP_FILE="$1"
DB_NAME="${2:-postgres}"
RESTORE_LOG="${DB_NAME}_restore_$(date +%Y%m%d_%H%M%S).log"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$RESTORE_LOG"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "$RESTORE_LOG" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "$RESTORE_LOG"
}

# Validation
if [[ ! -f "$BACKUP_FILE" ]]; then
    log_error "Backup file not found: $BACKUP_FILE"
    exit 1
fi

if [[ ! "$BACKUP_FILE" =~ \.sql\.gz$ ]]; then
    log_error "Invalid backup file format. Expected .sql.gz file"
    exit 1
fi

# Trap errors
trap 'log_error "Restore failed"; exit 1' ERR

log_info "Starting PostgreSQL restore"
log_info "Backup file: $BACKUP_FILE"
log_info "Target database: $DB_NAME"

# Check database connectivity
if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    log_error "PostgreSQL server is not accessible"
    exit 1
fi

log_info "PostgreSQL server is accessible"

# Verify backup integrity
log_info "Verifying backup integrity..."
if ! gzip -t "$BACKUP_FILE"; then
    log_error "Backup file is corrupted"
    exit 1
fi

log_info "Backup integrity verified"

# Check if database exists
if psql -h localhost -U postgres -lqt | cut -d \| -f 1 | grep -qw "$DB_NAME"; then
    log_info "Database $DB_NAME already exists. Dropping it..."
    dropdb -h localhost -U postgres "$DB_NAME" 2>> "$RESTORE_LOG" || true
fi

# Create empty database
log_info "Creating new database: $DB_NAME"
createdb -h localhost -U postgres "$DB_NAME" || log_error "Failed to create database"

# Restore from backup
log_info "Restoring database from backup..."
if gunzip < "$BACKUP_FILE" | psql -h localhost -U postgres "$DB_NAME" 2>> "$RESTORE_LOG"; then
    log_success "Database restored successfully"
else
    log_error "psql restore failed"
    exit 1
fi

# Verify restore
log_info "Verifying restored database..."
TABLE_COUNT=$(psql -h localhost -U postgres "$DB_NAME" -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema');")
log_info "Restored tables count: $TABLE_COUNT"

if [[ "$TABLE_COUNT" -gt 0 ]]; then
    log_success "Restore verification complete. Database is ready to use."
else
    log_error "Restore verification failed. No tables found."
    exit 1
fi

log_info "Restore log saved to: $RESTORE_LOG"
exit 0
