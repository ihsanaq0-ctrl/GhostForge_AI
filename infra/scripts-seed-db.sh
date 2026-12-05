#!/bin/bash
# ============================================================================
# GhostForge AI - Database Seeding Script
# ============================================================================
# Seeds the PostgreSQL database with initial organization baseline data
# matching the Alembic schema (public.organizations). Users and memberships
# should be registered via /api/v1/auth/register (no hardcoded credentials).
# Usage: ./scripts-seed-db.sh
# ============================================================================

set -euo pipefail

PGHOST="${POSTGRES_HOST:-localhost}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:-ghostforge}"
PGDATABASE="${POSTGRES_DB:-ghostforge}"

log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*"
}

log_info "Verifying PostgreSQL connection (${PGHOST}:${PGPORT}/${PGDATABASE})..."
if ! pg_isready -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" > /dev/null 2>&1; then
    log_error "PostgreSQL is not accessible"
    exit 1
fi
log_success "PostgreSQL is accessible"

log_info "Seeding baseline organization..."
psql -v ON_ERROR_STOP=1 -h "$PGHOST" -p "$PGPORT" -U "$PGUSER" "$PGDATABASE" << 'EOF'
INSERT INTO organizations (name, slug, description, is_active, max_users, max_teams, max_projects)
VALUES (
    'Default Organization',
    'default-org',
    'Default organization for GhostForge AI operations',
    true,
    1000,
    50,
    100
)
ON CONFLICT (slug) DO NOTHING;
EOF

log_success "Baseline organization seeded. Register users via /api/v1/auth/register."
