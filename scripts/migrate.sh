#!/bin/bash
set -euo pipefail

# GhostForge AI - Database Migration Script
# ==========================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"
ENV_FILE="$PROJECT_DIR/.env"

# Load environment
if [ -f "$ENV_FILE" ]; then
    set -a
    # shellcheck source=/dev/null
    source "$ENV_FILE"
    set +a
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
# DATABASE CONNECTIVITY CHECK
# ============================================================================

check_database_connectivity() {
    log_info "Checking database connectivity..."
    
    if ! docker-compose -f "$DOCKER_COMPOSE_FILE" ps postgres > /dev/null 2>&1; then
        log_error "PostgreSQL container is not running"
        log_info "Start services with: make up"
        return 1
    fi
    
    # Wait for database to be ready
    log_info "Waiting for database to be ready..."
    local max_attempts=30
    local attempt=0
    
    while [ $attempt -lt $max_attempts ]; do
        if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T postgres pg_isready -U "${POSTGRES_USER:-postgres}" > /dev/null 2>&1; then
            log_success "Database is ready"
            return 0
        fi
        
        attempt=$((attempt + 1))
        sleep 1
    done
    
    log_error "Database did not become ready in time"
    return 1
}

# ============================================================================
# MIGRATION STATUS
# ============================================================================

check_migration_status() {
    log_info "Checking current migration status..."
    
    cd "$PROJECT_DIR" || return 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic current 2>/dev/null; then
        log_success "Migration status retrieved"
        return 0
    else
        log_warning "Could not retrieve migration status"
        return 0
    fi
}

# ============================================================================
# RUN MIGRATIONS
# ============================================================================

run_migrations() {
    log_info "Running pending migrations..."
    echo ""
    
    cd "$PROJECT_DIR" || return 1
    
    # Check if migrations directory exists
    if [ ! -d "$PROJECT_DIR/backend/alembic" ] && [ ! -d "$PROJECT_DIR/alembic" ]; then
        log_warning "No alembic migrations directory found"
        log_info "To initialize migrations, run:"
        echo "  docker-compose exec backend alembic init alembic"
        return 0
    fi
    
    # Run migrations upgrade
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic upgrade head; then
        log_success "All migrations completed successfully"
        return 0
    else
        log_error "Migration failed"
        return 1
    fi
}

# ============================================================================
# MIGRATION HISTORY
# ============================================================================

show_migration_history() {
    log_info "Migration history:"
    echo ""
    
    cd "$PROJECT_DIR" || return 1
    
    docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic history --verbose 2>/dev/null || log_warning "Could not retrieve migration history"
    
    return 0
}

# ============================================================================
# MIGRATION CREATION
# ============================================================================

create_migration() {
    local migration_name="${1:-}"
    
    if [ -z "$migration_name" ]; then
        log_error "Migration name required"
        echo "Usage: migrate.sh create <migration_name>"
        return 1
    fi
    
    log_info "Creating new migration: $migration_name..."
    
    cd "$PROJECT_DIR" || return 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic revision --autogenerate -m "$migration_name"; then
        log_success "Migration created: $migration_name"
        return 0
    else
        log_error "Failed to create migration"
        return 1
    fi
}

# ============================================================================
# ROLLBACK
# ============================================================================

rollback_migration() {
    local revision="${1:-}"
    
    if [ -z "$revision" ]; then
        log_error "Revision required"
        echo "Usage: migrate.sh rollback <revision>"
        return 1
    fi
    
    log_warning "Rolling back to revision: $revision"
    
    cd "$PROJECT_DIR" || return 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic downgrade "$revision"; then
        log_success "Rollback completed"
        return 0
    else
        log_error "Rollback failed"
        return 1
    fi
}

# ============================================================================
# DOWNGRADE TO PREVIOUS
# ============================================================================

downgrade_one() {
    log_warning "Downgrading to previous migration..."
    
    cd "$PROJECT_DIR" || return 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic downgrade -1; then
        log_success "Downgraded to previous migration"
        return 0
    else
        log_error "Downgrade failed"
        return 1
    fi
}

# ============================================================================
# STAMP (FOR INITIAL SETUP)
# ============================================================================

stamp_current_head() {
    log_info "Stamping database with current migration head..."
    log_info "This marks the database as up-to-date without running migrations"
    
    cd "$PROJECT_DIR" || return 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic stamp head; then
        log_success "Database stamped successfully"
        return 0
    else
        log_error "Failed to stamp database"
        return 1
    fi
}

# ============================================================================
# DISPLAY SUMMARY
# ============================================================================

display_summary() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║              Database Migration Complete                  ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Migration Information:${NC}"
    echo "  Database:       ${POSTGRES_DB:-ghostforge}"
    echo "  Location:       $PROJECT_DIR/backend/alembic (or alembic)"
    
    echo ""
    echo -e "${GREEN}Useful Commands:${NC}"
    echo "  Check status:   make migrate"
    echo "  Create new:     scripts/migrate.sh create <name>"
    echo "  Rollback:       scripts/migrate.sh rollback <revision>"
    echo "  Downgrade:      scripts/migrate.sh downgrade"
    
    echo ""
}

# ============================================================================
# HELP
# ============================================================================

show_help() {
    echo "Usage: migrate.sh [COMMAND]"
    echo ""
    echo "Commands:"
    echo "  (no args)           Check status and run pending migrations"
    echo "  status              Show current migration status"
    echo "  history             Show migration history"
    echo "  create <name>       Create a new migration"
    echo "  rollback <rev>      Rollback to specific revision"
    echo "  downgrade           Downgrade to previous migration"
    echo "  stamp               Stamp database with current head"
    echo "  help                Show this help message"
    echo ""
    echo "Examples:"
    echo "  ./scripts/migrate.sh                      # Run migrations"
    echo "  ./scripts/migrate.sh create add_users_table"
    echo "  ./scripts/migrate.sh rollback base"
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    local command="${1:-}"
    
    if [ -z "$command" ] || [ "$command" = "status" ]; then
        echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${BLUE}║        GhostForge AI - Database Migration Manager         ║${NC}"
        echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
        echo ""
        
        check_database_connectivity || exit 1
        echo ""
        
        check_migration_status
        echo ""
        
        run_migrations || exit 1
        echo ""
        
        show_migration_history
        echo ""
        
        display_summary
        
    elif [ "$command" = "help" ]; then
        show_help
        
    elif [ "$command" = "history" ]; then
        echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${BLUE}║              Migration History                            ║${NC}"
        echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
        echo ""
        check_database_connectivity || exit 1
        show_migration_history
        
    elif [ "$command" = "create" ]; then
        create_migration "$2"
        
    elif [ "$command" = "rollback" ]; then
        check_database_connectivity || exit 1
        rollback_migration "$2"
        
    elif [ "$command" = "downgrade" ]; then
        check_database_connectivity || exit 1
        downgrade_one
        
    elif [ "$command" = "stamp" ]; then
        check_database_connectivity || exit 1
        stamp_current_head
        
    else
        log_error "Unknown command: $command"
        echo ""
        show_help
        exit 1
    fi
}

main "$@"
