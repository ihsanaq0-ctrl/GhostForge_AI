#!/bin/bash
# ============================================================================
# GhostForge AI - Health Check Script
# ============================================================================
# Comprehensive health check for all infrastructure services
# Usage: ./health-check.sh [verbose]
# ============================================================================

set -euo pipefail

# Configuration
VERBOSE="${1:-false}"
TIMESTAMP=$(date +'%Y-%m-%d %H:%M:%S')
HEALTH_REPORT="health-check-$(date +%Y%m%d_%H%M%S).log"
FAILED_CHECKS=0
PASSED_CHECKS=0

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Logging functions
log_header() {
    echo -e "${GREEN}========== $* ==========${NC}" | tee -a "$HEALTH_REPORT"
}

log_check() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] $*" | tee -a "$HEALTH_REPORT"
}

log_pass() {
    echo -e "${GREEN}✓ PASS${NC}: $*" | tee -a "$HEALTH_REPORT"
    PASSED_CHECKS=$((PASSED_CHECKS + 1))
}

log_fail() {
    echo -e "${RED}✗ FAIL${NC}: $*" | tee -a "$HEALTH_REPORT"
    FAILED_CHECKS=$((FAILED_CHECKS + 1))
}

log_warn() {
    echo -e "${YELLOW}⚠ WARN${NC}: $*" | tee -a "$HEALTH_REPORT"
}

# Start health check
{
    echo "GhostForge AI - Health Check Report"
    echo "==================================="
    echo "Timestamp: $TIMESTAMP"
    echo ""
} | tee "$HEALTH_REPORT"

# ============================================================================
# PostgreSQL Health Check
# ============================================================================
log_header "PostgreSQL Health Check"

if command -v pg_isready &> /dev/null; then
    if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
        log_pass "PostgreSQL is accessible"
        
        # Check database size
        DB_SIZE=$(psql -h localhost -U postgres -t -c "SELECT pg_size_pretty(pg_database_size('postgres'));" 2>/dev/null || echo "unknown")
        log_check "Database size: $DB_SIZE"
        
        # Check table count
        TABLE_COUNT=$(psql -h localhost -U postgres -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema NOT IN ('pg_catalog', 'information_schema');" 2>/dev/null || echo "0")
        log_check "Tables: $TABLE_COUNT"
        
        # Check connections
        CONNECTION_COUNT=$(psql -h localhost -U postgres -t -c "SELECT count(*) FROM pg_stat_activity;" 2>/dev/null || echo "0")
        log_check "Active connections: $CONNECTION_COUNT"
    else
        log_fail "PostgreSQL is not accessible"
    fi
else
    log_warn "pg_isready command not found, skipping PostgreSQL check"
fi

# ============================================================================
# Redis Health Check
# ============================================================================
log_header "Redis Health Check"

if command -v redis-cli &> /dev/null; then
    if redis-cli -p 6379 PING > /dev/null 2>&1; then
        log_pass "Redis is accessible"
        
        # Check memory
        REDIS_MEMORY=$(redis-cli -p 6379 INFO memory | grep used_memory_human | cut -d: -f2 | tr -d '\r' || echo "unknown")
        log_check "Memory usage: $REDIS_MEMORY"
        
        # Check key count
        REDIS_KEYS=$(redis-cli -p 6379 DBSIZE | grep keys | awk '{print $2}' || echo "0")
        log_check "Total keys: $REDIS_KEYS"
        
        # Check replication
        REDIS_ROLE=$(redis-cli -p 6379 INFO replication | grep role | cut -d: -f2 | tr -d '\r' || echo "unknown")
        log_check "Replication role: $REDIS_ROLE"
    else
        log_fail "Redis is not accessible"
    fi
else
    log_warn "redis-cli command not found, skipping Redis check"
fi

# ============================================================================
# Qdrant Health Check
# ============================================================================
log_header "Qdrant Health Check"

if command -v curl &> /dev/null; then
    if curl -s -f http://localhost:6333/healthz > /dev/null 2>&1; then
        log_pass "Qdrant is accessible"

        # Check collections
        QDRANT_HEADERS=()
        if [[ -n "${QDRANT_API_KEY:-}" ]]; then
            QDRANT_HEADERS=(-H "api-key: ${QDRANT_API_KEY}")
        fi
        QDRANT_COLLECTIONS=$(curl -s "${QDRANT_HEADERS[@]}" \
            http://localhost:6333/collections 2>/dev/null | jq '.result.collections | length' 2>/dev/null || echo "0")
        log_check "Collections: $QDRANT_COLLECTIONS"
    else
        log_fail "Qdrant is not accessible"
    fi
else
    log_warn "curl command not found, skipping Qdrant check"
fi

# ============================================================================
# Docker Health Check
# ============================================================================
log_header "Docker Health Check"

if command -v docker &> /dev/null; then
    if docker ps > /dev/null 2>&1; then
        log_pass "Docker is accessible"
        
        # Count running containers
        RUNNING_CONTAINERS=$(docker ps --format '{{.Names}}' 2>/dev/null | wc -l || echo "0")
        log_check "Running containers: $RUNNING_CONTAINERS"
        
        # List containers
        if [[ "$VERBOSE" == "true" ]]; then
            docker ps --format "table {{.Names}}\t{{.Status}}" 2>/dev/null | tee -a "$HEALTH_REPORT" || true
        fi
    else
        log_fail "Docker is not accessible"
    fi
else
    log_warn "docker command not found, skipping Docker check"
fi

# ============================================================================
# System Health Check
# ============================================================================
log_header "System Health Check"

# CPU usage
if command -v top &> /dev/null; then
    CPU_USAGE=$(top -bn1 | grep "Cpu(s)" | sed "s/.*, *\([0-9.]*\)%* id.*/\1/" | awk '{print 100 - $1"%"}' 2>/dev/null || echo "unknown")
    log_check "CPU usage: $CPU_USAGE"
fi

# Memory usage
if command -v free &> /dev/null; then
    MEMORY_USAGE=$(free | grep Mem | awk '{printf("%.2f%%", ($3/$2) * 100)}' 2>/dev/null || echo "unknown")
    log_check "Memory usage: $MEMORY_USAGE"
fi

# Disk usage
if command -v df &> /dev/null; then
    DISK_USAGE=$(df -h / | tail -1 | awk '{print $5}' 2>/dev/null || echo "unknown")
    log_check "Disk usage: $DISK_USAGE"
fi

# ============================================================================
# Network Health Check
# ============================================================================
log_header "Network Health Check"

# Check internet connectivity
if curl -s -m 2 http://1.1.1.1 > /dev/null 2>&1; then
    log_pass "Internet connectivity is available"
else
    log_warn "Internet connectivity check failed"
fi

# Check DNS
if nslookup google.com > /dev/null 2>&1; then
    log_pass "DNS resolution is working"
else
    log_fail "DNS resolution failed"
fi

# ============================================================================
# Summary
# ============================================================================
log_header "Health Check Summary"

TOTAL_CHECKS=$((PASSED_CHECKS + FAILED_CHECKS))
{
    echo ""
    echo "Passed checks: $PASSED_CHECKS/$TOTAL_CHECKS"
    echo "Failed checks: $FAILED_CHECKS/$TOTAL_CHECKS"
    echo ""
    
    if [[ $FAILED_CHECKS -eq 0 ]]; then
        echo -e "${GREEN}All checks passed!${NC}"
    else
        echo -e "${RED}Some checks failed. Review the report.${NC}"
    fi
} | tee -a "$HEALTH_REPORT"

log_check "Health check report saved to: $HEALTH_REPORT"

# Exit with status
if [[ $FAILED_CHECKS -gt 0 ]]; then
    exit 1
else
    exit 0
fi
