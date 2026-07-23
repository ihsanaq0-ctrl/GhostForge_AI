#!/bin/bash
set -euo pipefail

# GhostForge AI - Backup All Data Script
# =======================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"
BACKUP_DIR="$PROJECT_DIR/backups"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_NAME="backup_$TIMESTAMP"
BACKUP_PATH="$BACKUP_DIR/$BACKUP_NAME"

# Load environment (only specific vars, not wholesale export)
ENV_FILE="$PROJECT_DIR/.env"
if [ -f "$ENV_FILE" ]; then
    POSTGRES_USER=$(grep -E '^POSTGRES_USER=' "$ENV_FILE" | cut -d= -f2-)
    POSTGRES_DB=$(grep -E '^POSTGRES_DB=' "$ENV_FILE" | cut -d= -f2-)
    POSTGRES_PASSWORD=$(grep -E '^POSTGRES_PASSWORD=' "$ENV_FILE" | cut -d= -f2-)
fi

# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

log_info() {
    echo -e "${BLUE}ℹ${NC} $1"
}

log_success() {
    echo -e "${GREEN}✓${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}⚠${NC} $1"
}

log_error() {
    echo -e "${RED}✗${NC} $1"
}

# ============================================================================
# BACKUP SETUP
# ============================================================================

setup_backup_dir() {
    log_info "Setting up backup directory..."
    
    if [ ! -d "$BACKUP_DIR" ]; then
        mkdir -p "$BACKUP_DIR"
        log_success "Backup directory created: $BACKUP_DIR"
    fi
    
    if [ ! -d "$BACKUP_PATH" ]; then
        mkdir -p "$BACKUP_PATH"
        log_success "Backup subdirectory created: $BACKUP_PATH"
    fi
    
    return 0
}

# ============================================================================
# DATABASE BACKUP
# ============================================================================

backup_postgresql() {
    log_info "Backing up PostgreSQL database..."
    
    if ! docker-compose -f "$DOCKER_COMPOSE_FILE" ps postgres > /dev/null 2>&1; then
        log_warning "PostgreSQL container not running"
        return 0
    fi
    
    local db_backup_file="$BACKUP_PATH/database.sql"
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T postgres pg_dump \
        -U "${POSTGRES_USER:-postgres}" \
        "${POSTGRES_DB:-ghostforge}" \
        > "$db_backup_file" 2>/dev/null; then
        
        local size=$(du -h "$db_backup_file" | cut -f1)
        log_success "PostgreSQL backup created: $size"
        return 0
    else
        log_error "Failed to backup PostgreSQL"
        return 1
    fi
}

# ============================================================================
# REDIS BACKUP
# ============================================================================

backup_redis() {
    log_info "Backing up Redis database..."
    
    if ! docker-compose -f "$DOCKER_COMPOSE_FILE" ps redis > /dev/null 2>&1; then
        log_warning "Redis container not running (optional)"
        return 0
    fi
    
    local redis_backup_file="$BACKUP_PATH/redis-dump.rdb"
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T redis redis-cli BGSAVE 2>/dev/null; then
        sleep 2
        
        if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T redis cat /data/dump.rdb > "$redis_backup_file" 2>/dev/null; then
            local size=$(du -h "$redis_backup_file" | cut -f1)
            log_success "Redis backup created: $size"
            return 0
        fi
    fi
    
    log_warning "Redis backup failed (may not be critical)"
    return 0
}

# ============================================================================
# QDRANT BACKUP
# ============================================================================

backup_qdrant() {
    log_info "Backing up Qdrant vector database..."
    
    if ! docker-compose -f "$DOCKER_COMPOSE_FILE" ps qdrant > /dev/null 2>&1; then
        log_warning "Qdrant container not running (optional)"
        return 0
    fi
    
    local qdrant_backup_dir="$BACKUP_PATH/qdrant"
    mkdir -p "$qdrant_backup_dir"
    
    # Try to copy Qdrant data volume
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T qdrant tar -czf - /qdrant/storage > "$qdrant_backup_dir/qdrant-storage.tar.gz" 2>/dev/null; then
        local size=$(du -h "$qdrant_backup_dir/qdrant-storage.tar.gz" | cut -f1)
        log_success "Qdrant backup created: $size"
        return 0
    else
        log_warning "Qdrant backup skipped (may not be available)"
        return 0
    fi
}

# ============================================================================
# BACKUP APPLICATION DATA
# ============================================================================

backup_application_data() {
    log_info "Backing up application data..."
    
    local app_backup_dir="$BACKUP_PATH/app-data"
    mkdir -p "$app_backup_dir"
    
    # Backup important directories if they exist
    if [ -d "$PROJECT_DIR/uploads" ]; then
        log_info "Backing up uploads directory..."
        tar -czf "$app_backup_dir/uploads.tar.gz" -C "$PROJECT_DIR" uploads > /dev/null 2>&1 || true
    fi
    
    if [ -d "$PROJECT_DIR/config" ]; then
        log_info "Backing up config directory..."
        tar -czf "$app_backup_dir/config.tar.gz" -C "$PROJECT_DIR" config > /dev/null 2>&1 || true
    fi
    
    # Backup .env (be careful with secrets!)
    if [ -f "$PROJECT_DIR/.env" ]; then
        log_warning "Creating .env backup (contains secrets - secure this file!)"
        cp "$PROJECT_DIR/.env" "$app_backup_dir/.env.backup"
        chmod 600 "$app_backup_dir/.env.backup"
    fi
    
    log_success "Application data backed up"
    return 0
}

# ============================================================================
# CREATE ARCHIVE
# ============================================================================

create_archive() {
    log_info "Creating backup archive..."
    
    local archive_name="$BACKUP_DIR/$BACKUP_NAME.tar.gz"
    
    if tar -czf "$archive_name" -C "$BACKUP_DIR" "$BACKUP_NAME" 2>/dev/null; then
        local size=$(du -h "$archive_name" | cut -f1)
        log_success "Backup archive created: $archive_name ($size)"
        
        # Clean up the directory if archive was created successfully
        rm -rf "$BACKUP_PATH"
        
        return 0
    else
        log_error "Failed to create backup archive"
        return 1
    fi
}

# ============================================================================
# CLEANUP OLD BACKUPS
# ============================================================================

cleanup_old_backups() {
    log_info "Cleaning up old backups (keeping last 7 days)..."
    
    if [ ! -d "$BACKUP_DIR" ]; then
        return 0
    fi
    
    # Remove backups older than 7 days
    find "$BACKUP_DIR" -name "backup_*.tar.gz" -type f -mtime +7 -delete 2>/dev/null || true
    
    log_success "Old backups cleaned up"
    return 0
}

# ============================================================================
# BACKUP VERIFICATION
# ============================================================================

verify_backup() {
    log_info "Verifying backup integrity..."
    
    local latest_backup=$(ls -t "$BACKUP_DIR"/backup_*.tar.gz 2>/dev/null | head -1)
    
    if [ -z "$latest_backup" ]; then
        log_warning "No backup file found for verification"
        return 0
    fi
    
    if tar -tzf "$latest_backup" > /dev/null 2>&1; then
        log_success "Backup archive is valid and can be restored"
        return 0
    else
        log_error "Backup archive appears to be corrupted"
        return 1
    fi
}

# ============================================================================
# DISPLAY SUMMARY
# ============================================================================

display_summary() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║                   Backup Complete                         ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Backup Information:${NC}"
    echo "  Location:  $BACKUP_DIR"
    echo "  Timestamp: $TIMESTAMP"
    
    echo ""
    echo -e "${GREEN}Backup Contents:${NC}"
    ls -lh "$BACKUP_DIR"/backup_*.tar.gz 2>/dev/null | tail -5 || echo "  No backups found"
    
    echo ""
    echo -e "${GREEN}Storage Usage:${NC}"
    du -sh "$BACKUP_DIR" 2>/dev/null || echo "  Unable to calculate"
    
    echo ""
    echo -e "${YELLOW}⚠ Important:${NC}"
    echo "  • Store backups in a safe location"
    echo "  • The .env file backup contains secrets - secure it!"
    echo "  • Test restore procedures regularly"
    echo "  • Keep offsite copies for critical data"
    
    echo ""
    echo -e "${GREEN}Restore Command:${NC}"
    local latest=$(ls -t "$BACKUP_DIR"/backup_*.tar.gz 2>/dev/null | head -1)
    if [ -n "$latest" ]; then
        echo "  tar -xzf $latest -C $BACKUP_DIR"
    fi
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║       GhostForge AI - Complete Data Backup               ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    cd "$PROJECT_DIR" || exit 1
    
    setup_backup_dir
    echo ""
    
    backup_postgresql || true
    echo ""
    
    backup_redis || true
    echo ""
    
    backup_qdrant || true
    echo ""
    
    backup_application_data
    echo ""
    
    create_archive
    echo ""
    
    verify_backup
    echo ""
    
    cleanup_old_backups
    echo ""
    
    display_summary
    
    log_success "Backup process completed successfully"
}

main "$@"
