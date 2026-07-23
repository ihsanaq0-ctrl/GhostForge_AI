#!/bin/bash
# GhostForge AI — Restore from Backup
#
# Restores data from a backup archive created by backup-all.sh.
#
# Usage:
#   bash scripts/restore.sh                    # Interactive (lists backups)
#   bash scripts/restore.sh backups/backup_20240101_120000.tar.gz

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="$PROJECT_DIR/backups"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"

log_info()    { echo -e "${BLUE}ℹ${NC} $1"; }
log_success() { echo -e "${GREEN}✓${NC} $1"; }
log_warning() { echo -e "${YELLOW}⚠${NC} $1"; }
log_error()   { echo -e "${RED}✗${NC} $1"; }

# ── Find backup to restore ──────────────────────────────────────────────
if [ $# -ge 1 ]; then
  ARCHIVE="$1"
else
  echo "Available backups:"
  ls -1t "$BACKUP_DIR"/backup_*.tar.gz 2>/dev/null | head -10 || { log_error "No backups found in $BACKUP_DIR"; exit 1; }
  echo ""
  read -p "Enter backup filename (or full path): " ARCHIVE
fi

if [ ! -f "$ARCHIVE" ]; then
  ARCHIVE="$BACKUP_DIR/$ARCHIVE"
fi
if [ ! -f "$ARCHIVE" ]; then
  log_error "Backup file not found: $ARCHIVE"
  exit 1
fi

log_info "Using backup: $ARCHIVE"

# ── Extract ─────────────────────────────────────────────────────────────
RESTORE_DIR=$(mktemp -d)
log_info "Extracting to $RESTORE_DIR ..."
tar -xzf "$ARCHIVE" -C "$RESTORE_DIR"
EXTRACTED_DIR=$(ls "$RESTORE_DIR" | head -1)
RESTORE_PATH="$RESTORE_DIR/$EXTRACTED_DIR"
log_success "Extracted"

# ── Restore PostgreSQL ──────────────────────────────────────────────────
if [ -f "$RESTORE_PATH/database.sql" ] && [ -s "$RESTORE_PATH/database.sql" ]; then
  log_warning "This will OVERWRITE the current database."
  read -p "Restore PostgreSQL database? (y/N): " CONFIRM
  if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    log_info "Restoring PostgreSQL..."
    if docker compose -f "$DOCKER_COMPOSE_FILE" ps postgres > /dev/null 2>&1; then
      docker compose -f "$DOCKER_COMPOSE_FILE" exec -T postgres \
        psql -U "${POSTGRES_USER:-ghostforge}" -d "${POSTGRES_DB:-ghostforge}" \
        < "$RESTORE_PATH/database.sql" && \
        log_success "PostgreSQL restored" || log_error "PostgreSQL restore failed"
    else
      log_warning "PostgreSQL container not running — skipping"
    fi
  else
    log_info "Skipped PostgreSQL restore"
  fi
else
  log_info "No PostgreSQL backup found"
fi

# ── Restore Redis ───────────────────────────────────────────────────────
if [ -f "$RESTORE_PATH/redis-dump.rdb" ] && [ -s "$RESTORE_PATH/redis-dump.rdb" ]; then
  read -p "Restore Redis data? (y/N): " CONFIRM
  if [ "$CONFIRM" = "y" ] || [ "$CONFIRM" = "Y" ]; then
    log_info "Restoring Redis..."
    if docker compose -f "$DOCKER_COMPOSE_FILE" ps redis > /dev/null 2>&1; then
      docker compose -f "$DOCKER_COMPOSE_FILE" cp "$RESTORE_PATH/redis-dump.rdb" redis:/data/dump.rdb && \
      log_success "Redis restored (restart Redis to apply: docker compose restart redis)" || \
      log_error "Redis restore failed"
    else
      log_warning "Redis container not running — skipping"
    fi
  else
    log_info "Skipped Redis restore"
  fi
else
  log_info "No Redis backup found"
fi

# ── Cleanup ─────────────────────────────────────────────────────────────
rm -rf "$RESTORE_DIR"
log_success "Restore complete"
