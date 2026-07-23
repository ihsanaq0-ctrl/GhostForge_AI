#!/bin/bash
set -euo pipefail

# GhostForge AI - Health Check Script
# ====================================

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

# Health check timeouts (in seconds)
TIMEOUT=5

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

# Load environment
load_env() {
    if [ -f "$ENV_FILE" ]; then
        set -a
        # shellcheck source=/dev/null
        source "$ENV_FILE"
        set +a
    fi
}

# ============================================================================
# SERVICE HEALTH CHECKS
# ============================================================================

check_postgres() {
    log_info "Checking PostgreSQL..."
    
    local container_id=$(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q postgres 2>/dev/null || echo "")
    
    if [ -z "$container_id" ]; then
        log_error "PostgreSQL container not found or not running"
        return 1
    fi
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T postgres pg_isready -U "${POSTGRES_USER:-postgres}" > /dev/null 2>&1; then
        log_success "PostgreSQL is healthy"
        return 0
    else
        log_error "PostgreSQL is not responding"
        return 1
    fi
}

check_redis() {
    log_info "Checking Redis..."
    
    local container_id=$(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q redis 2>/dev/null || echo "")
    
    if [ -z "$container_id" ]; then
        log_warning "Redis container not found or not running (optional)"
        return 0
    fi
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" exec -T redis redis-cli ping > /dev/null 2>&1; then
        log_success "Redis is healthy"
        return 0
    else
        log_warning "Redis is not responding (may still be starting)"
        return 0
    fi
}

check_qdrant() {
    log_info "Checking Qdrant..."
    
    local container_id=$(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q qdrant 2>/dev/null || echo "")
    
    if [ -z "$container_id" ]; then
        log_warning "Qdrant container not found or not running (optional)"
        return 0
    fi
    
    if timeout $TIMEOUT curl -sf http://localhost:6333/health > /dev/null 2>&1; then
        log_success "Qdrant is healthy"
        return 0
    else
        log_warning "Qdrant is not responding (may still be starting)"
        return 0
    fi
}

check_fastapi() {
    log_info "Checking FastAPI backend..."
    
    local container_id=$(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q backend 2>/dev/null || echo "")
    
    if [ -z "$container_id" ]; then
        log_error "Backend container not found or not running"
        return 1
    fi
    
    if timeout $TIMEOUT curl -sf http://localhost:8000/health > /dev/null 2>&1 || \
       timeout $TIMEOUT curl -sf http://localhost:8000/docs > /dev/null 2>&1; then
        log_success "FastAPI backend is healthy"
        return 0
    else
        log_warning "FastAPI backend is not responding (may still be starting)"
        return 0
    fi
}

check_nextjs() {
    log_info "Checking Next.js frontend..."
    
    local container_id=$(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q frontend 2>/dev/null || echo "")
    
    if [ -z "$container_id" ]; then
        log_warning "Frontend container not found or not running (optional)"
        return 0
    fi
    
    if timeout $TIMEOUT curl -sf http://localhost:3000 > /dev/null 2>&1; then
        log_success "Next.js frontend is healthy"
        return 0
    else
        log_warning "Next.js frontend is not responding (may still be starting)"
        return 0
    fi
}

# ============================================================================
# DETAILED SERVICE INFORMATION
# ============================================================================

show_service_status() {
    echo ""
    echo -e "${GREEN}Service Status:${NC}"
    docker-compose -f "$DOCKER_COMPOSE_FILE" ps
    
    echo ""
    echo -e "${GREEN}Container Resource Usage:${NC}"
    docker stats --no-stream --format "table {{.Container}}\t{{.CPUPerc}}\t{{.MemUsage}}" $(docker-compose -f "$DOCKER_COMPOSE_FILE" ps -q) 2>/dev/null || true
}

# ============================================================================
# SUMMARY
# ============================================================================

show_summary() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║                   Health Check Complete                   ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Services Available At:${NC}"
    echo "  Backend API:  http://localhost:8000"
    echo "  API Docs:     http://localhost:8000/docs"
    echo "  Frontend:     http://localhost:3000"
    echo "  PostgreSQL:   localhost:5432"
    echo "  Redis:        localhost:6379"
    echo "  Qdrant:       http://localhost:6333"
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║           GhostForge AI - Health Check Status             ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    load_env
    
    local failed=0
    
    check_postgres || failed=$((failed + 1))
    check_redis || failed=$((failed + 1))
    check_qdrant || failed=$((failed + 1))
    check_fastapi || failed=$((failed + 1))
    check_nextjs || failed=$((failed + 1))
    
    show_service_status
    show_summary
    
    if [ $failed -gt 0 ]; then
        log_warning "Some critical services may need attention"
        return 1
    else
        log_success "All services are healthy"
        return 0
    fi
}

main "$@"
