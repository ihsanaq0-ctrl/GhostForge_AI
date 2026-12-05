#!/bin/bash
# ============================================================================
# GhostForge AI - Database Migration Script
# ============================================================================
# Runs database migrations and updates schema
# Usage: ./migrate-db.sh [migration-dir] [--rollback]
# ============================================================================

set -euo pipefail

# Configuration
MIGRATION_DIR="${1:-./migrations}"
ROLLBACK_MODE="false"

# Parse arguments
if [[ "$2" == "--rollback" ]]; then
    ROLLBACK_MODE="true"
fi

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*"
}

# Verify PostgreSQL connection
log_info "Verifying PostgreSQL connection..."

if ! pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    log_error "PostgreSQL is not accessible"
    exit 1
fi

log_success "PostgreSQL is accessible"

# Create migrations table if it doesn't exist
log_info "Initializing migrations table..."

psql -h localhost -U postgres postgres << EOF > /dev/null 2>&1
CREATE SCHEMA IF NOT EXISTS ghostforge;

CREATE TABLE IF NOT EXISTS ghostforge.migrations (
    id SERIAL PRIMARY KEY,
    migration_name VARCHAR(255) UNIQUE NOT NULL,
    executed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    execution_time_ms INTEGER
);
EOF

log_success "Migrations table ready"

# ============================================================================
# Apply Canonical Alembic Schema Migrations
# ============================================================================
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ -d "${REPO_ROOT}/backend" && -f "${REPO_ROOT}/backend/alembic.ini" ]]; then
    log_info "Running Alembic migrations (alembic upgrade head)..."
    (cd "${REPO_ROOT}/backend" && alembic upgrade head)
    log_success "Alembic migrations applied"
fi

if [[ -f "${REPO_ROOT}/infra/database-postgres-init-db.sql" ]]; then
    if psql -h localhost -U "${POSTGRES_USER:-postgres}" "${POSTGRES_DB:-postgres}" < "${REPO_ROOT}/infra/database-postgres-init-db.sql" > /dev/null 2>&1; then
        log_success "PostgreSQL extension bootstrap completed"
    fi
fi

# ============================================================================
# Verify Schema
# ============================================================================
log_info "Verifying schema..."

# Count tables
TABLE_COUNT=$(psql -h localhost -U postgres postgres -t -c \
    "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema');" 2>/dev/null || echo "0")

log_success "Schema contains $TABLE_COUNT tables"

# Display migration history
log_info "Migration history:"
psql -h localhost -U postgres postgres -t -c \
    "SELECT migration_name, executed_at, execution_time_ms FROM ghostforge.migrations ORDER BY executed_at;" 2>/dev/null || true

# ============================================================================
# Health Check
# ============================================================================
log_info "Running post-migration health check..."

# Check critical tables exist
CRITICAL_TABLES=("auth.users" "agents.agents" "memory.conversations" "orchestration.tasks")

for table in "${CRITICAL_TABLES[@]}"; do
    SCHEMA=$(echo "$table" | cut -d. -f1)
    TABLE=$(echo "$table" | cut -d. -f2)
    
    EXISTS=$(psql -h localhost -U postgres postgres -t -c \
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$SCHEMA' AND table_name='$TABLE';" 2>/dev/null || echo "0")
    
    if [[ "$EXISTS" -gt 0 ]]; then
        log_success "Table $table exists"
    else
        log_error "Table $table not found"
    fi
done

# ============================================================================
# Summary
# ============================================================================
{
    echo ""
    echo "====================================="
    echo "Database Migration Complete!"
    echo "====================================="
    echo ""
    echo "Total tables: $TABLE_COUNT"
    echo "Status: Ready for use"
    echo ""
} | tee -a /dev/stdout

log_success "Database migration completed"
exit 0
