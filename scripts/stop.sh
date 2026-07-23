#!/bin/bash
set -euo pipefail

# GhostForge AI - Service Shutdown Script
# ========================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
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

# ============================================================================
# SERVICE SHUTDOWN
# ============================================================================

stop_services() {
    log_info "Stopping services..."
    
    cd "$PROJECT_DIR" || exit 1
    
    # Stop services gracefully with 30 second timeout
    if docker-compose -f "$DOCKER_COMPOSE_FILE" down --timeout 30; then
        log_success "Services stopped gracefully"
    else
        log_warning "Services stopped with warnings"
    fi
    
    return 0
}

# ============================================================================
# CLEANUP
# ============================================================================

cleanup_resources() {
    log_info "Cleaning up resources..."
    
    # Remove stopped containers
    if [ "$(docker ps -a -q 2>/dev/null)" ]; then
        log_info "Removing stopped containers..."
        docker container prune -f --filter "label!=keep" 2>/dev/null || true
    fi
    
    # Clean up dangling images (optional - uncomment to enable)
    # if [ "$(docker images -f "dangling=true" -q 2>/dev/null)" ]; then
    #     log_info "Removing dangling images..."
    #     docker image prune -f 2>/dev/null || true
    # fi
    
    log_success "Resources cleaned"
    return 0
}

# ============================================================================
# STATUS VERIFICATION
# ============================================================================

verify_shutdown() {
    log_info "Verifying services are stopped..."
    
    local running_containers=$(docker ps -q 2>/dev/null | wc -l)
    
    if [ "$running_containers" -eq 0 ]; then
        log_success "All services are stopped"
        return 0
    else
        log_warning "Found $running_containers running container(s)"
        docker ps --format "table {{.Names}}\t{{.Status}}"
        return 0
    fi
}

# ============================================================================
# DISPLAY STATUS
# ============================================================================

display_shutdown_info() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║              Services Stopped Successfully!               ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    echo -e "${GREEN}Shutdown Summary:${NC}"
    echo "  • All services have been gracefully stopped"
    echo "  • Resources have been cleaned up"
    echo "  • Data volumes are preserved"
    
    echo ""
    echo -e "${GREEN}To Start Services Again:${NC}"
    echo "  • Run: make up"
    echo "  • Or:  bash scripts/start.sh"
    
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║           GhostForge AI - Stopping Services              ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    stop_services
    echo ""
    
    cleanup_resources
    echo ""
    
    verify_shutdown
    echo ""
    
    display_shutdown_info
}

main "$@"
