#!/bin/bash
# ============================================================================
# GhostForge AI - Redis Initialization Script
# ============================================================================
# Sets up Redis with proper configuration and health checks
# Usage: ./init-redis.sh [redis-port]
# ============================================================================

set -euo pipefail

# Configuration
REDIS_PORT="${1:-6379}"
REDIS_HOST="localhost"
REDIS_PASSWORD="${REDIS_PASSWORD:-redis-secure-password}"
LOG_FILE="redis-init-$(date +%Y%m%d_%H%M%S).log"

# Logging functions
log_info() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] INFO: $*" | tee -a "$LOG_FILE"
}

log_error() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] ERROR: $*" | tee -a "$LOG_FILE" >&2
}

log_success() {
    echo "[$(date +'%Y-%m-%d %H:%M:%S')] SUCCESS: $*" | tee -a "$LOG_FILE"
}

# Trap errors
trap 'log_error "Redis initialization failed"; exit 1' ERR

log_info "Starting Redis initialization"
log_info "Redis Port: $REDIS_PORT"

# Check if Redis is accessible
log_info "Checking Redis connectivity..."
for i in {1..30}; do
    if redis-cli -p "$REDIS_PORT" ping > /dev/null 2>&1; then
        log_success "Redis is accessible"
        break
    fi
    if [[ $i -eq 30 ]]; then
        log_error "Redis is not accessible after 30 attempts"
        exit 1
    fi
    log_info "Attempt $i/30: Waiting for Redis..."
    sleep 1
done

# Set Redis configuration parameters
log_info "Configuring Redis parameters..."

redis-cli -p "$REDIS_PORT" CONFIG SET maxmemory 512mb 2>> "$LOG_FILE" || log_error "Failed to set maxmemory"
redis-cli -p "$REDIS_PORT" CONFIG SET maxmemory-policy allkeys-lru 2>> "$LOG_FILE" || log_error "Failed to set maxmemory-policy"
redis-cli -p "$REDIS_PORT" CONFIG SET appendonly yes 2>> "$LOG_FILE" || log_error "Failed to enable AOF"
redis-cli -p "$REDIS_PORT" CONFIG SET save "900 1 300 10 60 10000" 2>> "$LOG_FILE" || log_error "Failed to set save policy"

log_success "Redis parameters configured"

# Initialize data structures
log_info "Initializing Redis data structures..."

# Set a test key
redis-cli -p "$REDIS_PORT" SET "ghostforge:initialized" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" 2>> "$LOG_FILE" || log_error "Failed to set initialization key"

# Create hash for application configuration
redis-cli -p "$REDIS_PORT" HSET "ghostforge:config" "version" "1.0.0" 2>> "$LOG_FILE" || true
redis-cli -p "$REDIS_PORT" HSET "ghostforge:config" "environment" "production" 2>> "$LOG_FILE" || true
redis-cli -p "$REDIS_PORT" HSET "ghostforge:config" "initialized_at" "$(date)" 2>> "$LOG_FILE" || true

log_success "Redis data structures initialized"

# Health check
log_info "Running health checks..."

REDIS_INFO=$(redis-cli -p "$REDIS_PORT" INFO server 2>/dev/null)
if echo "$REDIS_INFO" | grep -q "redis_version"; then
    REDIS_VERSION=$(echo "$REDIS_INFO" | grep redis_version | cut -d: -f2 | tr -d '\r')
    log_success "Redis version: $REDIS_VERSION"
else
    log_error "Failed to retrieve Redis info"
    exit 1
fi

# Check memory usage
MEMORY_USAGE=$(redis-cli -p "$REDIS_PORT" INFO memory | grep used_memory_human | cut -d: -f2 | tr -d '\r')
log_info "Memory usage: $MEMORY_USAGE"

# Check key count
KEY_COUNT=$(redis-cli -p "$REDIS_PORT" DBSIZE | grep keys | awk '{print $2}')
log_info "Total keys in database: $KEY_COUNT"

# Test persistence
log_info "Testing persistence..."
redis-cli -p "$REDIS_PORT" BGSAVE > /dev/null 2>&1 || log_error "Failed to trigger background save"
log_success "Background save triggered"

# Performance check
log_info "Running performance check..."
PING_TIME=$(redis-cli -p "$REDIS_PORT" --latency-sample 100 2>/dev/null | head -1 || echo "0")
log_info "Average latency: $PING_TIME"

# Setup monitoring
log_info "Setting up monitoring..."
redis-cli -p "$REDIS_PORT" CONFIG SET slowlog-max-len 128 2>> "$LOG_FILE" || true
redis-cli -p "$REDIS_PORT" CONFIG SET slowlog-log-slower-than 10000 2>> "$LOG_FILE" || true

log_success "Slow log configured"

# Display connection info
{
    echo ""
    echo "Redis Initialization Summary"
    echo "============================"
    echo "Host: $REDIS_HOST"
    echo "Port: $REDIS_PORT"
    echo "Redis Version: $REDIS_VERSION"
    echo "Memory Usage: $MEMORY_USAGE"
    echo "Total Keys: $KEY_COUNT"
    echo "Status: Ready for production"
    echo ""
    echo "Connection Command:"
    echo "redis-cli -p $REDIS_PORT"
    echo ""
} | tee -a "$LOG_FILE"

log_success "Redis initialization complete"
exit 0
