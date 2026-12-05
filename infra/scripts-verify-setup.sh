#!/bin/bash
# ============================================================================
# GhostForge AI - Infrastructure Setup Verification Script
# ============================================================================
# Verifies that all infrastructure components are properly set up
# Usage: ./verify-setup.sh [--fix] [--verbose]
# ============================================================================

set -euo pipefail

# Configuration
FIX_MODE="false"
VERBOSE="false"
VERIFICATION_REPORT="setup-verification-$(date +%Y%m%d_%H%M%S).log"

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --fix) FIX_MODE="true"; shift ;;
        --verbose) VERBOSE="true"; shift ;;
        *) shift ;;
    esac
done

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

CHECKS_PASSED=0
CHECKS_FAILED=0

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$VERIFICATION_REPORT"
}

log_pass() {
    echo -e "${GREEN}✓${NC} $*" | tee -a "$VERIFICATION_REPORT"
    CHECKS_PASSED=$((CHECKS_PASSED + 1))
}

log_fail() {
    echo -e "${RED}✗${NC} $*" | tee -a "$VERIFICATION_REPORT"
    CHECKS_FAILED=$((CHECKS_FAILED + 1))
}

log_warn() {
    echo -e "${YELLOW}⚠${NC} $*" | tee -a "$VERIFICATION_REPORT"
}

log_header() {
    echo -e "\n${BLUE}=== $* ===${NC}" | tee -a "$VERIFICATION_REPORT"
}

# Start verification
{
    echo "GhostForge AI - Infrastructure Verification Report"
    echo "=================================================="
    echo "Timestamp: $(date +'%Y-%m-%d %H:%M:%S')"
    echo ""
} | tee "$VERIFICATION_REPORT"

# ============================================================================
# File Structure Verification
# ============================================================================
log_header "File Structure Verification"

# Check required files
REQUIRED_FILES=(
    "database-postgres-init-db.sql"
    "database-postgres-schema-init.sql"
    "database-postgres-backup.sh"
    "database-postgres-restore.sh"
    "redis-redis.conf"
    "redis-init-redis.sh"
    "qdrant-qdrant-config.yaml"
    "qdrant-init-qdrant.sh"
    "monitoring-docker-compose.yml"
    "monitoring-prometheus.yaml"
    "scripts-health-check.sh"
    "scripts-verify-setup.sh"
)

for file in "${REQUIRED_FILES[@]}"; do
    if [[ -f "$file" ]]; then
        log_pass "Found: $file"
    else
        log_fail "Missing: $file"
    fi
done

# ============================================================================
# Permissions Verification
# ============================================================================
log_header "Permissions Verification"

EXECUTABLE_FILES=(
    "database-postgres-backup.sh"
    "database-postgres-restore.sh"
    "redis-init-redis.sh"
    "qdrant-init-qdrant.sh"
    "scripts-health-check.sh"
    "scripts-verify-setup.sh"
)

for file in "${EXECUTABLE_FILES[@]}"; do
    if [[ -f "$file" ]]; then
        if [[ -x "$file" ]]; then
            log_pass "$file is executable"
        else
            log_warn "$file is not executable"
            if [[ "$FIX_MODE" == "true" ]]; then
                chmod +x "$file"
                log_info "Made $file executable"
            fi
        fi
    fi
done

# ============================================================================
# Configuration Validation
# ============================================================================
log_header "Configuration Validation"

# Check PostgreSQL init script
if [[ -f "database-postgres-init-db.sql" ]]; then
    if grep -q "CREATE EXTENSION" database-postgres-init-db.sql; then
        log_pass "PostgreSQL extensions configuration found"
    else
        log_fail "PostgreSQL extensions configuration missing"
    fi
    
    if grep -q "CREATE SCHEMA" database-postgres-init-db.sql; then
        log_pass "PostgreSQL schemas configured"
    else
        log_fail "PostgreSQL schemas not configured"
    fi
fi

# Check Redis configuration
if [[ -f "redis-redis.conf" ]]; then
    if grep -q "maxmemory" redis-redis.conf; then
        log_pass "Redis memory configuration found"
    else
        log_warn "Redis memory configuration missing"
    fi
fi

# Check Qdrant configuration
if [[ -f "qdrant-qdrant-config.yaml" ]]; then
    if grep -q "api_key" qdrant-qdrant-config.yaml; then
        log_pass "Qdrant API key configuration found"
    else
        log_warn "Qdrant API key configuration might be missing"
    fi
fi

# Check Prometheus configuration
if [[ -f "monitoring-prometheus.yaml" ]]; then
    if grep -q "scrape_configs" monitoring-prometheus.yaml; then
        log_pass "Prometheus scrape configuration found"
    else
        log_fail "Prometheus scrape configuration missing"
    fi
fi

# ============================================================================
# Dependencies Verification
# ============================================================================
log_header "Dependencies Verification"

DEPENDENCIES=(
    "bash"
    "curl"
    "jq"
    "docker"
)

for dep in "${DEPENDENCIES[@]}"; do
    if command -v "$dep" &> /dev/null; then
        VERSION=$(eval "$dep --version 2>/dev/null" | head -1 || echo "unknown")
        log_pass "$dep is installed ($VERSION)"
    else
        log_warn "$dep is not installed"
    fi
done

# ============================================================================
# Docker Verification
# ============================================================================
log_header "Docker Verification"

if command -v docker &> /dev/null; then
    # Check Docker daemon
    if docker ps > /dev/null 2>&1; then
        log_pass "Docker daemon is running"
    else
        log_fail "Docker daemon is not accessible"
    fi
    
    # Check Docker images
    REQUIRED_IMAGES=(
        "postgres:latest"
        "redis:latest"
        "qdrant/qdrant:latest"
        "prom/prometheus:latest"
        "grafana/grafana:latest"
    )
    
    for image in "${REQUIRED_IMAGES[@]}"; do
        if docker image inspect "$image" > /dev/null 2>&1; then
            log_pass "Docker image found: $image"
        else
            log_warn "Docker image not found: $image (will be pulled on startup)"
        fi
    done
else
    log_fail "Docker is not installed"
fi

# ============================================================================
# Documentation Verification
# ============================================================================
log_header "Documentation Verification"

DOCUMENTATION_FILES=(
    "database-postgres-README.md"
    "redis-README.md"
    "qdrant-README.md"
    "monitoring-README.md"
)

for doc in "${DOCUMENTATION_FILES[@]}"; do
    if [[ -f "$doc" ]]; then
        LINES=$(wc -l < "$doc")
        log_pass "Documentation found: $doc ($LINES lines)"
    else
        log_warn "Documentation missing: $doc"
    fi
done

# ============================================================================
# Security Verification
# ============================================================================
log_header "Security Verification"

# Check for default credentials
if grep -q "change-me-immediately" database-postgres-init-db.sql; then
    log_warn "Default PostgreSQL credentials found - CHANGE IN PRODUCTION"
fi

if grep -q "your-secure-password-here" redis-redis.conf; then
    log_warn "Default Redis password placeholder found - CHANGE IN PRODUCTION"
fi

if grep -q "qdrant-api-key-change-me" qdrant-qdrant-config.yaml; then
    log_warn "Default Qdrant API key found - CHANGE IN PRODUCTION"
fi

# Check for sensitive files
if grep -q "password" database-postgres-init-db.sql; then
    log_warn "Password found in SQL file - ensure file permissions are restricted"
fi

# ============================================================================
# Network Verification
# ============================================================================
log_header "Network Verification"

# Check port availability
REQUIRED_PORTS=(
    "5432:postgres"
    "6379:redis"
    "6333:qdrant"
    "9090:prometheus"
    "3000:grafana"
)

for port_info in "${REQUIRED_PORTS[@]}"; do
    PORT=$(echo "$port_info" | cut -d: -f1)
    SERVICE=$(echo "$port_info" | cut -d: -f2)
    
    if ! nc -z localhost "$PORT" 2>/dev/null; then
        log_info "Port $PORT ($SERVICE) is available"
    else
        log_warn "Port $PORT ($SERVICE) is already in use"
    fi
done

# ============================================================================
# Summary and Recommendations
# ============================================================================
log_header "Verification Summary"

TOTAL_CHECKS=$((CHECKS_PASSED + CHECKS_FAILED))
{
    echo ""
    echo "Total checks: $TOTAL_CHECKS"
    echo "Passed: $CHECKS_PASSED"
    echo "Failed: $CHECKS_FAILED"
    echo ""
    
    if [[ $CHECKS_FAILED -eq 0 ]]; then
        echo -e "${GREEN}✓ All verification checks passed!${NC}"
    else
        echo -e "${YELLOW}⚠ Some verification checks failed. Review the report.${NC}"
    fi
    
    echo ""
    echo "Next steps:"
    echo "1. Review all WARNING messages above"
    echo "2. Update all default credentials"
    echo "3. Run health-check.sh to verify running services"
    echo "4. Review SETUP_GUIDE.md for complete setup instructions"
    
} | tee -a "$VERIFICATION_REPORT"

log_info "Verification report saved to: $VERIFICATION_REPORT"

# Exit with status
if [[ $CHECKS_FAILED -gt 0 ]]; then
    exit 1
else
    exit 0
fi
