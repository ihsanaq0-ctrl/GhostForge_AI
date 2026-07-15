#!/bin/bash
set -euo pipefail

# GhostForge AI - Service Startup Script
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
ENV_FILE="$PROJECT_DIR/.env"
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

# ============================================================================
# ENVIRONMENT VALIDATION
# ============================================================================

validate_environment() {
    log_info "Validating environment..."
    
    if [ ! -f "$ENV_FILE" ]; then
        log_error ".env file not found at $ENV_FILE"
        return 1
    fi
    
    # Source .env file
    set -a
    # shellcheck source=/dev/null
    source "$ENV_FILE"
    set +a
    
    # Check required variables
    local required_vars=("POSTGRES_DB" "POSTGRES_USER" "POSTGRES_PASSWORD")
    for var in "${required_vars[@]}"; do
        if [ -z "${!var:-}" ]; then
            log_warning "Missing environment variable: $var"
        fi
    done
    
    log_success "Environment validated"
    return 0
}

# ============================================================================
# SERVICE STARTUP
# ============================================================================

start_services() {
    log_info "Starting Docker services..."
    
    cd "$PROJECT_DIR" || exit 1
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" up -d; then
        log_success "Services started"
    else
        log_error "Failed to start services"
        return 1
    fi
    
    return 0
}

# ============================================================================
# HEALTH CHECKS
# ============================================================================

wait_for_services() {
    log_info "Waiting for services to become healthy (max 120 seconds)..."
    
    local max_attempts=60
    local attempt=0
    local all_healthy=false
    
    while [ $attempt -lt $max_attempts ]; do
        attempt=$((attempt + 1))
        
        if bash "$SCRIPTS_DIR/health-check.sh" 2>/dev/null; then
            all_healthy=true
            break
        fi
        
        # Show progress
        if [ $((attempt % 10)) -eq 0 ]; then
            log_info "Waiting... ($attempt/$max_attempts)"
        fi
        
        sleep 2
    done
    
    if [ "$all_healthy" = true ]; then
        log_success "All services are healthy"
        return 0
    else
        log_warning "Some services may not be fully ready yet"
        return 0
    fi
}

# ============================================================================
# STATUS DISPLAY
# ============================================================================

display_startup_info() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║               Services Started Successfully!              ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Running Services:${NC}"
    docker-compose -f "$DOCKER_COMPOSE_FILE" ps
    
    echo ""
    echo -e "${GREEN}Access Information:${NC}"
    
    # Try to get ports from docker-compose
    local backend_port=$(docker-compose -f "$DOCKER_COMPOSE_FILE" port backend 8000 2>/dev/null | cut -d: -f2 || echo "8000")
    local frontend_port=$(docker-compose -f "$DOCKER_COMPOSE_FILE" port frontend 3000 2>/dev/null | cut -d: -f2 || echo "3000")
    
    echo "  Backend API:  http://localhost:${backend_port}"
    echo "  API Docs:     http://localhost:${backend_port}/docs"
    echo "  Frontend:     http://localhost:${frontend_port}"
    echo "  PostgreSQL:   localhost:5432"
    echo "  Redis:        localhost:6379"
    echo "  Qdrant:       http://localhost:6333"
    
    echo ""
    echo -e "${GREEN}Useful Commands:${NC}"
    echo "  • View logs:         make logs"
    echo "  • Backend logs:      make logs-backend"
    echo "  • Frontend logs:     make logs-frontend"
    echo "  • Health status:     make health"
    echo "  • Stop services:     make down"
    echo "  • Run tests:         make ci"
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║           GhostForge AI - Starting Services              ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    validate_environment || exit 1
    echo ""
    
    start_services || exit 1
    echo ""
    
    wait_for_services
    echo ""
    
    display_startup_info
}

main "$@"
