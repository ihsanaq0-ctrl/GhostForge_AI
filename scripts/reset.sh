#!/bin/bash
set -euo pipefail

# GhostForge AI - Reset Development Environment Script
# =====================================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"
SCRIPTS_DIR="$PROJECT_DIR/scripts"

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

confirm() {
    local prompt="$1"
    local response
    
    read -p "$(echo -e ${YELLOW}$prompt${NC})" -n 1 -r
    echo
    
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        return 0
    else
        return 1
    fi
}

# ============================================================================
# RESET STEPS
# ============================================================================

stop_services() {
    log_info "Stopping services..."
    
    cd "$PROJECT_DIR" || exit 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" down --timeout 30 2>/dev/null; then
        log_success "Services stopped"
    else
        log_warning "Services stopped with warnings"
    fi
    
    return 0
}

remove_volumes() {
    log_info "Removing volumes..."
    
    cd "$PROJECT_DIR" || exit 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" down -v 2>/dev/null; then
        log_success "Volumes removed"
    else
        log_warning "Volumes removed with warnings"
    fi
    
    return 0
}

reset_database() {
    log_info "Resetting database..."
    
    # Remove database files if they exist locally
    if [ -d "$PROJECT_DIR/data" ]; then
        log_info "Removing local database data..."
        rm -rf "$PROJECT_DIR/data" || true
        log_success "Local database data removed"
    fi
    
    # Remove database backups (optional)
    if [ -d "$PROJECT_DIR/backups" ]; then
        log_warning "Database backups directory exists at $PROJECT_DIR/backups"
        if confirm "Remove backups? (y/n) "; then
            rm -rf "$PROJECT_DIR/backups" || true
            log_success "Backups removed"
        fi
    fi
    
    return 0
}

clean_cache() {
    log_info "Cleaning cache and temporary files..."
    
    # Python cache
    find "$PROJECT_DIR" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
    find "$PROJECT_DIR" -type f -name "*.pyc" -delete 2>/dev/null || true
    
    # Node cache
    find "$PROJECT_DIR" -type d -name node_modules -exec rm -rf {} + 2>/dev/null || true
    find "$PROJECT_DIR" -type d -name ".next" -exec rm -rf {} + 2>/dev/null || true
    
    # System cache
    find "$PROJECT_DIR" -type f -name ".DS_Store" -delete 2>/dev/null || true
    find "$PROJECT_DIR" -type f -name "Thumbs.db" -delete 2>/dev/null || true
    
    # Logs
    if [ -d "$PROJECT_DIR/logs" ]; then
        log_info "Removing logs..."
        rm -rf "$PROJECT_DIR/logs" || true
    fi
    
    log_success "Cache and temporary files cleaned"
    return 0
}

remove_docker_containers() {
    log_info "Removing Docker containers..."
    
    # Remove dangling containers
    docker container prune -f --filter "label!=keep" 2>/dev/null || true
    
    log_success "Docker containers cleaned"
    return 0
}

# ============================================================================
# RESTART SERVICES
# ============================================================================

rebuild_images() {
    log_info "Rebuilding Docker images..."
    
    cd "$PROJECT_DIR" || exit 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" build --no-cache; then
        log_success "Docker images rebuilt"
    else
        log_error "Failed to rebuild Docker images"
        return 1
    fi
    
    return 0
}

restart_services() {
    log_info "Starting services..."
    
    cd "$PROJECT_DIR" || exit 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" up -d; then
        log_success "Services started"
    else
        log_error "Failed to start services"
        return 1
    fi
    
    return 0
}

run_health_checks() {
    log_info "Running health checks..."
    
    sleep 10
    
    if bash "$SCRIPTS_DIR/health-check.sh" 2>/dev/null; then
        log_success "All services are healthy"
        return 0
    else
        log_warning "Some services may need more time to start"
        return 0
    fi
}

# ============================================================================
# DISPLAY STATUS
# ============================================================================

display_reset_summary() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║          Environment Reset Complete Successfully!         ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}What Was Reset:${NC}"
    echo "  ✓ All services stopped"
    echo "  ✓ Docker volumes removed"
    echo "  ✓ Database data reset"
    echo "  ✓ Cache and temporary files cleared"
    echo "  ✓ Docker images rebuilt"
    echo "  ✓ Services restarted"
    
    echo ""
    echo -e "${GREEN}Current Service Status:${NC}"
    docker-compose -f "$DOCKER_COMPOSE_FILE" ps
    
    echo ""
    echo -e "${GREEN}Next Steps:${NC}"
    echo "  • Initialize database: make migrate"
    echo "  • Seed initial data: make seed"
    echo "  • View logs: make logs"
    echo "  • Run tests: make ci"
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║      GhostForge AI - Reset Development Environment       ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    log_warning "This will:"
    echo "  • Stop all services"
    echo "  • Remove all Docker volumes"
    echo "  • Delete database data"
    echo "  • Clean cache and temporary files"
    echo "  • Rebuild and restart services"
    echo ""
    
    if ! confirm "Continue with full environment reset? (y/n) "; then
        log_info "Reset cancelled"
        exit 0
    fi
    
    echo ""
    
    stop_services
    echo ""
    
    remove_volumes
    echo ""
    
    reset_database
    echo ""
    
    clean_cache
    echo ""
    
    remove_docker_containers
    echo ""
    
    rebuild_images
    echo ""
    
    restart_services
    echo ""
    
    run_health_checks
    echo ""
    
    display_reset_summary
}

main "$@"
