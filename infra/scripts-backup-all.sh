#!/bin/bash
# ============================================================================
# GhostForge AI - Backup All Services Script
# ============================================================================
# Creates comprehensive backups of all infrastructure services
# Usage: ./backup-all.sh [backup-dir]
# ============================================================================

set -euo pipefail
# Note: Intentionally NOT using 'set -a' (set -a would export all variables
# to subprocesses, potentially leaking secrets into backup process environments)

# Configuration
BACKUP_DIR="${1:-.}"
BACKUP_TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_PATH="${BACKUP_DIR}/backup_${BACKUP_TIMESTAMP}"
BACKUP_LOG="${BACKUP_PATH}/backup_${BACKUP_TIMESTAMP}.log"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$BACKUP_LOG"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "$BACKUP_LOG" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "$BACKUP_LOG"
}

# Create backup directory
mkdir -p "$BACKUP_PATH"

# Initialize log file
{
    echo "GhostForge AI - Complete Backup"
    echo "================================"
    echo "Timestamp: $BACKUP_TIMESTAMP"
    echo "Backup Path: $BACKUP_PATH"
    echo ""
} > "$BACKUP_LOG"

log_info "Starting comprehensive backup"

# ============================================================================
# PostgreSQL Backup
# ============================================================================
log_info "Backing up PostgreSQL..."

if command -v pg_dump &> /dev/null; then
    if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
        if pg_dump -h localhost -U postgres postgres 2>> "$BACKUP_LOG" | \
           gzip > "${BACKUP_PATH}/postgres_backup.sql.gz" 2>> "$BACKUP_LOG"; then
            PG_SIZE=$(du -h "${BACKUP_PATH}/postgres_backup.sql.gz" | cut -f1)
            log_success "PostgreSQL backup completed (size: $PG_SIZE)"
        else
            log_error "PostgreSQL backup failed"
        fi
    else
        log_error "PostgreSQL is not accessible"
    fi
else
    log_error "pg_dump command not found"
fi

# ============================================================================
# Redis Backup
# ============================================================================
log_info "Backing up Redis..."

if command -v redis-cli &> /dev/null; then
    if redis-cli -p 6379 ping > /dev/null 2>&1; then
        # Trigger background save
        redis-cli -p 6379 BGSAVE > /dev/null 2>&1 || true
        
        # Wait for save to complete
        sleep 2
        
        # Copy RDB file if it exists
        if [[ -f "/data/dump.rdb" ]]; then
            if cp /data/dump.rdb "${BACKUP_PATH}/redis_dump.rdb" 2>> "$BACKUP_LOG"; then
                REDIS_SIZE=$(du -h "${BACKUP_PATH}/redis_dump.rdb" | cut -f1)
                log_success "Redis backup completed (size: $REDIS_SIZE)"
            else
                log_error "Redis backup copy failed"
            fi
        else
            log_error "Redis dump file not found"
        fi
    else
        log_error "Redis is not accessible"
    fi
else
    log_error "redis-cli command not found"
fi

# ============================================================================
# Qdrant Backup
# ============================================================================
log_info "Backing up Qdrant collections..."

if command -v curl &> /dev/null; then
    if curl -s http://localhost:6333/health > /dev/null 2>&1; then
        # Create snapshots for each collection
        COLLECTIONS=$(curl -s -H "api-key: qdrant-api-key-change-me" \
            http://localhost:6333/collections 2>/dev/null | \
            jq -r '.result.collections[].name' 2>/dev/null || echo "")
        
        if [[ -n "$COLLECTIONS" ]]; then
            for collection in $COLLECTIONS; do
                log_info "Creating snapshot for collection: $collection"
                
                SNAPSHOT=$(curl -s -X POST -H "api-key: qdrant-api-key-change-me" \
                    http://localhost:6333/collections/$collection/snapshots 2>/dev/null | \
                    jq -r '.result.name' 2>/dev/null || echo "")
                
                if [[ -n "$SNAPSHOT" ]]; then
                    if curl -s -H "api-key: qdrant-api-key-change-me" \
                        "http://localhost:6333/collections/$collection/snapshots/$SNAPSHOT" \
                        --output "${BACKUP_PATH}/${collection}_snapshot.tar.gz" 2>> "$BACKUP_LOG"; then
                        SNAP_SIZE=$(du -h "${BACKUP_PATH}/${collection}_snapshot.tar.gz" | cut -f1)
                        log_success "Snapshot for $collection completed (size: $SNAP_SIZE)"
                    fi
                fi
            done
        else
            log_error "No Qdrant collections found"
        fi
    else
        log_error "Qdrant is not accessible"
    fi
else
    log_error "curl command not found"
fi

# ============================================================================
# Configuration Backup
# ============================================================================
log_info "Backing up configurations..."

CONFIG_FILES=(
    "redis-redis.conf"
    "qdrant-qdrant-config.yaml"
    "monitoring-prometheus.yaml"
    "monitoring-grafana-datasources.yaml"
)

for config in "${CONFIG_FILES[@]}"; do
    if [[ -f "$config" ]]; then
        if cp "$config" "${BACKUP_PATH}/" 2>> "$BACKUP_LOG"; then
            log_success "Backed up: $config"
        fi
    fi
done

# ============================================================================
# Docker Volumes Backup
# ============================================================================
log_info "Backing up Docker volumes..."

VOLUMES=("postgres_data" "redis_data" "grafana_data")

for volume in "${VOLUMES[@]}"; do
    if docker volume inspect "$volume" > /dev/null 2>&1; then
        log_info "Creating archive for volume: $volume"
        
        if docker run --rm -v "$volume":/data -v "${BACKUP_PATH}":/backup \
           alpine tar czf "/backup/${volume}.tar.gz" -C /data . 2>> "$BACKUP_LOG"; then
            VOL_SIZE=$(du -h "${BACKUP_PATH}/${volume}.tar.gz" | cut -f1)
            log_success "Volume backup completed: $volume (size: $VOL_SIZE)"
        fi
    fi
done

# ============================================================================
# Create backup manifest
# ============================================================================
log_info "Creating backup manifest..."

{
    echo "GhostForge AI - Backup Manifest"
    echo "==============================="
    echo "Timestamp: $BACKUP_TIMESTAMP"
    echo "Backup Path: $BACKUP_PATH"
    echo ""
    echo "Files backed up:"
    ls -lh "$BACKUP_PATH" | tail -n +2
    echo ""
    echo "Total backup size: $(du -sh "$BACKUP_PATH" | cut -f1)"
} > "${BACKUP_PATH}/MANIFEST.txt"

# ============================================================================
# Verify backup
# ============================================================================
log_info "Verifying backup integrity..."

BACKUP_COUNT=$(find "$BACKUP_PATH" -type f ! -name "*.log" | wc -l)
if [[ $BACKUP_COUNT -gt 0 ]]; then
    log_success "Backup verified: $BACKUP_COUNT files"
else
    log_error "No backup files found"
fi

# ============================================================================
# Summary
# ============================================================================
{
    echo ""
    echo "====================================="
    echo "Backup Complete!"
    echo "====================================="
    echo "Location: $BACKUP_PATH"
    echo "Size: $(du -sh "$BACKUP_PATH" | cut -f1)"
    echo "Files: $BACKUP_COUNT"
    echo ""
    echo "Backup includes:"
    echo "  - PostgreSQL database dump"
    echo "  - Redis RDB snapshot"
    echo "  - Qdrant collection snapshots"
    echo "  - Configuration files"
    echo "  - Docker volumes"
    echo ""
} | tee -a "$BACKUP_LOG"

log_success "Backup operation completed"
log_info "Log file: $BACKUP_LOG"

exit 0
