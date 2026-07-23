#!/bin/bash
# ============================================================================
# GhostForge AI - Reset Development Environment Script
# ============================================================================
# Resets all infrastructure to a clean development state
# WARNING: This will delete all data!
# Usage: ./reset-dev.sh [--force] [--keep-volumes]
# ============================================================================

set -euo pipefail

# Configuration
FORCE_MODE="false"
KEEP_VOLUMES="false"
TIMESTAMP=$(date +'%Y-%m-%d %H:%M:%S')

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --force) FORCE_MODE="true"; shift ;;
        --keep-volumes) KEEP_VOLUMES="true"; shift ;;
        *) shift ;;
    esac
done

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*"
}

log_warn() {
    echo -e "${YELLOW}[$(date +'%Y-%m-%d %H:%M:%S')] WARNING: $*${NC}"
}

log_error() {
    echo -e "${RED}[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*${NC}"
}

log_success() {
    echo -e "${GREEN}[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*${NC}"
}

# Safety confirmation
if [[ "$FORCE_MODE" != "true" ]]; then
    log_warn "=========================================="
    log_warn "WARNING: This will DELETE ALL DATA!"
    log_warn "=========================================="
    echo ""
    read -p "Are you sure you want to reset the development environment? Type 'yes' to confirm: " confirmation
    
    if [[ "$confirmation" != "yes" ]]; then
        log_info "Reset cancelled"
        exit 0
    fi
fi

log_warn "Starting development environment reset..."

# ============================================================================
# Stop all services
# ============================================================================
log_info "Stopping all services..."

if command -v docker-compose &> /dev/null; then
    docker-compose down -v 2>/dev/null || true
    log_success "Docker Compose services stopped"
fi

# Stop individual containers if running
CONTAINERS=("postgres" "redis" "qdrant" "prometheus" "grafana" "alertmanager")
for container in "${CONTAINERS[@]}"; do
    if docker ps -a | grep -q "$container"; then
        docker stop "$container" 2>/dev/null || true
        docker rm "$container" 2>/dev/null || true
        log_success "Stopped and removed container: $container"
    fi
done

# ============================================================================
# Clean Docker volumes
# ============================================================================
if [[ "$KEEP_VOLUMES" != "true" ]]; then
    log_info "Cleaning Docker volumes..."
    
    VOLUMES=("postgres_data" "redis_data" "qdrant_data" "prometheus_data" "grafana_data")
    for volume in "${VOLUMES[@]}"; do
        if docker volume inspect "$volume" > /dev/null 2>&1; then
            docker volume rm "$volume" 2>/dev/null || true
            log_success "Removed volume: $volume"
        fi
    done
else
    log_info "Keeping Docker volumes (--keep-volumes flag set)"
fi

# ============================================================================
# Clean local data directories
# ============================================================================
log_info "Cleaning local data directories..."

DIRS_TO_CLEAN=(
    "./data"
    "./logs"
    "./backups"
    "./temp"
)

for dir in "${DIRS_TO_CLEAN[@]}"; do
    if [[ -d "$dir" ]]; then
        # Keep directory structure but clear contents
        find "$dir" -type f ! -name ".gitkeep" -delete 2>/dev/null || true
        log_success "Cleaned: $dir"
    fi
done

# ============================================================================
# Clear caches and temporary files
# ============================================================================
log_info "Clearing caches and temporary files..."

# Python cache
find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find . -name "*.pyc" -delete 2>/dev/null || true

# Node cache
rm -rf node_modules/.cache 2>/dev/null || true

# Temporary files
rm -f *.log 2>/dev/null || true
rm -f *.tmp 2>/dev/null || true

log_success "Caches and temporary files cleared"

# ============================================================================
# Reset configuration files
# ============================================================================
log_info "Resetting configuration files..."

# Create fresh directories
mkdir -p data/{postgres,redis,qdrant} logs backups temp

# Create .gitkeep files
touch data/.gitkeep logs/.gitkeep backups/.gitkeep temp/.gitkeep

log_success "Configuration directories initialized"

# ============================================================================
# Verify reset
# ============================================================================
log_info "Verifying reset completion..."

# Check no running containers
if [[ $(docker ps -q | wc -l) -eq 0 ]]; then
    log_success "No containers are running"
else
    log_warn "Some containers are still running"
fi

# Check directory cleanup
for dir in "${DIRS_TO_CLEAN[@]}"; do
    if [[ -d "$dir" ]]; then
        FILE_COUNT=$(find "$dir" -type f ! -name ".gitkeep" | wc -l)
        if [[ $FILE_COUNT -eq 0 ]]; then
            log_success "$dir is clean"
        else
            log_warn "$dir still contains $FILE_COUNT files"
        fi
    fi
done

# ============================================================================
# Summary and next steps
# ============================================================================
{
    echo ""
    echo "=========================================="
    echo "Reset Complete!"
    echo "=========================================="
    echo ""
    echo "Your development environment has been reset to a clean state."
    echo ""
    echo "Next steps:"
    echo "1. Run: docker-compose up -d"
    echo "2. Run: ./health-check.sh"
    echo "3. Review: SETUP_GUIDE.md for further instructions"
    echo ""
    echo "Timestamp: $TIMESTAMP"
    echo "=========================================="
} | tee -a "reset-dev-$(date +%Y%m%d_%H%M%S).log"

log_success "Development environment reset complete"
exit 0
