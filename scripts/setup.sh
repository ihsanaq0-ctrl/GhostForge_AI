#!/bin/bash
set -euo pipefail

# GhostForge AI - Initial Setup Script
# ====================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPTS_DIR="$PROJECT_DIR/scripts"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"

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

check_command() {
    if ! command -v "$1" &> /dev/null; then
        log_error "$1 not found. Please install $1 first."
        return 1
    fi
    log_success "$1 is installed"
    return 0
}

# ============================================================================
# REQUIREMENT CHECKS
# ============================================================================

check_requirements() {
    log_info "Checking system requirements..."
    
    local missing=0
    
    if ! check_command docker; then
        missing=$((missing + 1))
    fi
    
    if ! check_command docker-compose; then
        missing=$((missing + 1))
    fi
    
    if ! check_command make; then
        missing=$((missing + 1))
    fi
    
    if ! check_command git; then
        missing=$((missing + 1))
    fi
    
    if [ $missing -gt 0 ]; then
        log_error "Missing $missing required tool(s). Please install them and try again."
        return 1
    fi
    
    log_success "All required tools are installed"
    return 0
}

# ============================================================================
# ENVIRONMENT SETUP
# ============================================================================

setup_environment() {
    log_info "Setting up environment..."
    
    # Check if .env exists, if not copy from example
    if [ ! -f "$PROJECT_DIR/.env" ]; then
        if [ -f "$PROJECT_DIR/.env.example" ]; then
            log_info "Creating .env from .env.example..."
            cp "$PROJECT_DIR/.env.example" "$PROJECT_DIR/.env"
            log_warning "Please review and update .env file with your configuration"
        else
            log_error ".env file not found and .env.example not available"
            return 1
        fi
    else
        log_success ".env file already exists"
    fi
    
    # Verify .env contains required variables
    if bash "$SCRIPTS_DIR/verify-env.sh"; then
        log_success "Environment variables verified"
    else
        log_error "Environment verification failed"
        return 1
    fi
    
    return 0
}

# ============================================================================
# DOCKER SETUP
# ============================================================================

setup_docker() {
    log_info "Setting up Docker..."
    
    # Check if Docker daemon is running
    if ! docker ps > /dev/null 2>&1; then
        log_error "Docker daemon is not running. Please start Docker and try again."
        return 1
    fi
    
    log_success "Docker daemon is running"
    
    # Build images
    log_info "Building Docker images..."
    if docker-compose -f "$DOCKER_COMPOSE_FILE" build --no-cache; then
        log_success "Docker images built successfully"
    else
        log_error "Failed to build Docker images"
        return 1
    fi
    
    return 0
}

# ============================================================================
# SERVICE INITIALIZATION
# ============================================================================

initialize_services() {
    log_info "Initializing services..."
    
    # Start services
    log_info "Starting services..."
    if docker-compose -f "$DOCKER_COMPOSE_FILE" up -d; then
        log_success "Services started"
    else
        log_error "Failed to start services"
        return 1
    fi
    
    # Wait for services to be ready
    log_info "Waiting for services to become healthy..."
    sleep 10
    
    # Run health checks
    if bash "$SCRIPTS_DIR/health-check.sh"; then
        log_success "All services are healthy"
    else
        log_warning "Some services may not be fully ready yet, but startup completed"
    fi
    
    return 0
}

# ============================================================================
# DATABASE INITIALIZATION
# ============================================================================

initialize_database() {
    log_info "Initializing database..."
    
    # Run migrations
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend alembic upgrade head; then
        log_success "Database migrations completed"
    else
        log_warning "Database migrations completed with issues"
    fi
    
    # Seed database (optional)
    log_info "Seeding database with initial data..."
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T backend python -c "from scripts.seed_db import main; main()" 2>/dev/null; then
        log_success "Database seeded"
    else
        log_info "No seed script available, skipping..."
    fi
    
    return 0
}

# ============================================================================
# STATUS DISPLAY
# ============================================================================

display_status() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║              GhostForge AI Setup Complete!                ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Services Status:${NC}"
    docker-compose -f "$DOCKER_COMPOSE_FILE" ps
    
    echo ""
    echo -e "${GREEN}Access Information:${NC}"
    echo "  Backend API:  http://localhost:8000"
    echo "  API Docs:     http://localhost:8000/docs"
    echo "  Frontend:     http://localhost:3000"
    echo "  PostgreSQL:   localhost:5432"
    echo "  Redis:        localhost:6379"
    echo "  Qdrant:       http://localhost:6333"
    
    echo ""
    echo -e "${GREEN}Next Steps:${NC}"
    echo "  • Review logs with: make logs"
    echo "  • Access API docs: http://localhost:8000/docs"
    echo "  • Run tests with: make ci"
    echo "  • Stop services with: make down"
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║        GhostForge AI - Initial Setup & Configuration      ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    cd "$PROJECT_DIR" || exit 1
    
    # Run setup steps
    check_requirements || exit 1
    echo ""
    
    setup_environment || exit 1
    echo ""
    
    setup_docker || exit 1
    echo ""
    
    initialize_services || exit 1
    echo ""
    
    initialize_database || exit 1
    echo ""
    
    display_status
}

# Execute main function
main "$@"
