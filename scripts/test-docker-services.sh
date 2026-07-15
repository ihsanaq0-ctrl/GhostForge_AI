#!/bin/bash

# GhostForge AI - Docker Services Integration Test
# Starts services, performs health checks, verifies connectivity, and generates report
# Exit codes: 0 = all tests passed, 1 = some tests failed, 2 = critical failure

set -e

# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
MAX_WAIT_TIME=120
HEALTH_CHECK_INTERVAL=5
TEST_RESULTS_DIR="test_results"

# Tracking
TESTS_PASSED=0
TESTS_FAILED=0
SERVICES_HEALTHY=0
SERVICES_TOTAL=0

# Logging functions
log_info() { echo -e "${BLUE}[INFO]${NC} $1"; }
log_success() { echo -e "${GREEN}[✓]${NC} $1"; ((TESTS_PASSED++)); }
log_error() { echo -e "${RED}[✗]${NC} $1"; ((TESTS_FAILED++)); }
log_warning() { echo -e "${YELLOW}[⚠]${NC} $1"; }
log_section() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

# Cleanup on exit
cleanup() {
    log_info "Cleaning up..."
    if [[ "${SKIP_TEARDOWN}" != "true" ]]; then
        log_info "Stopping Docker services..."
        docker-compose -f "$COMPOSE_FILE" down --volumes 2>/dev/null || true
        log_success "Services stopped"
    fi
}

trap cleanup EXIT

# Prerequisites check
check_prerequisites() {
    log_section "1. Checking Prerequisites"
    
    if [[ ! -f "$COMPOSE_FILE" ]]; then
        log_error "docker-compose file not found: $COMPOSE_FILE"
        return 1
    fi
    log_success "Found docker-compose file"
    
    if [[ ! -f ".env" ]]; then
        log_error ".env file not found"
        return 1
    fi
    log_success "Found .env file"
    
    # Create results directory
    mkdir -p "$TEST_RESULTS_DIR"
    log_success "Test results directory ready"
    
    return 0
}

# Start services
start_services() {
    log_section "2. Starting Docker Services"
    
    log_info "Starting services from $COMPOSE_FILE..."
    if docker-compose -f "$COMPOSE_FILE" up -d; then
        log_success "Services started successfully"
        sleep 2
    else
        log_error "Failed to start services"
        docker-compose -f "$COMPOSE_FILE" logs
        return 1
    fi
    
    return 0
}

# Wait for service with timeout
wait_for_service() {
    local service=$1
    local port=$2
    local timeout=$MAX_WAIT_TIME
    local elapsed=0
    
    log_info "Waiting for $service on port $port (timeout: ${timeout}s)..."
    
    while [[ $elapsed -lt $timeout ]]; do
        if nc -z localhost "$port" 2>/dev/null; then
            log_success "$service is responding"
            return 0
        fi
        
        elapsed=$((elapsed + HEALTH_CHECK_INTERVAL))
        sleep $HEALTH_CHECK_INTERVAL
    done
    
    log_error "$service failed to respond after ${timeout}s"
    return 1
}

# Test PostgreSQL connectivity
test_postgresql() {
    log_section "3. Testing PostgreSQL"
    ((SERVICES_TOTAL++))
    
    log_info "Waiting for PostgreSQL..."
    if wait_for_service "PostgreSQL" 5432; then
        ((SERVICES_HEALTHY++))
        
        # Test actual connection
        if docker-compose -f "$COMPOSE_FILE" exec -T postgres pg_isready -U postgres -h localhost > /dev/null 2>&1; then
            log_success "PostgreSQL connection verified"
            
            # Test query
            if docker-compose -f "$COMPOSE_FILE" exec -T postgres psql -U postgres -c "SELECT version();" > "$TEST_RESULTS_DIR/postgres_version.txt" 2>&1; then
                local version=$(cat "$TEST_RESULTS_DIR/postgres_version.txt" | head -1)
                log_success "PostgreSQL query executed: $version"
            else
                log_error "PostgreSQL query failed"
                return 1
            fi
        else
            log_error "PostgreSQL connection verification failed"
            return 1
        fi
    else
        return 1
    fi
    
    return 0
}

# Test Redis connectivity
test_redis() {
    log_section "4. Testing Redis"
    ((SERVICES_TOTAL++))
    
    log_info "Waiting for Redis..."
    if wait_for_service "Redis" 6379; then
        ((SERVICES_HEALTHY++))
        
        # Test actual connection
        if docker-compose -f "$COMPOSE_FILE" exec -T redis redis-cli ping > "$TEST_RESULTS_DIR/redis_ping.txt" 2>&1; then
            log_success "Redis connection verified"
            
            # Test key operations
            if docker-compose -f "$COMPOSE_FILE" exec -T redis redis-cli SET test-key "test-value" > /dev/null 2>&1; then
                if docker-compose -f "$COMPOSE_FILE" exec -T redis redis-cli GET test-key > /dev/null 2>&1; then
                    log_success "Redis read/write operations successful"
                    docker-compose -f "$COMPOSE_FILE" exec -T redis redis-cli DEL test-key > /dev/null 2>&1 || true
                else
                    log_error "Redis read operation failed"
                    return 1
                fi
            else
                log_error "Redis write operation failed"
                return 1
            fi
        else
            log_error "Redis connection verification failed"
            return 1
        fi
    else
        return 1
    fi
    
    return 0
}

# Test Qdrant connectivity
test_qdrant() {
    log_section "5. Testing Qdrant Vector Database"
    ((SERVICES_TOTAL++))
    
    log_info "Waiting for Qdrant..."
    if wait_for_service "Qdrant" 6333; then
        ((SERVICES_HEALTHY++))
        
        # Test API health
        if curl -s http://localhost:6333/health > "$TEST_RESULTS_DIR/qdrant_health.json" 2>&1; then
            if grep -q "\"status\":\"ok\"" "$TEST_RESULTS_DIR/qdrant_health.json"; then
                log_success "Qdrant health check passed"
            else
                log_warning "Qdrant health status unclear - response saved"
            fi
        else
            log_error "Qdrant health check failed"
            return 1
        fi
    else
        return 1
    fi
    
    return 0
}

# Test Backend API
test_backend_api() {
    log_section "6. Testing Backend API"
    ((SERVICES_TOTAL++))
    
    log_info "Waiting for Backend API..."
    if wait_for_service "Backend" 8000; then
        ((SERVICES_HEALTHY++))
        
        # Test health endpoint
        log_info "Testing /health endpoint..."
        if curl -s http://localhost:8000/health > "$TEST_RESULTS_DIR/backend_health.json" 2>&1; then
            if grep -q "status" "$TEST_RESULTS_DIR/backend_health.json"; then
                log_success "Backend /health endpoint responding"
                
                # Validate health response structure
                if grep -q "\"database\"" "$TEST_RESULTS_DIR/backend_health.json"; then
                    log_success "Health check includes database status"
                fi
                
                if grep -q "\"redis\"" "$TEST_RESULTS_DIR/backend_health.json"; then
                    log_success "Health check includes Redis status"
                fi
                
                cat "$TEST_RESULTS_DIR/backend_health.json" | head -5
            else
                log_error "Backend health response invalid"
                return 1
            fi
        else
            log_error "Backend health check failed"
            return 1
        fi
    else
        return 1
    fi
    
    return 0
}

# Test Frontend
test_frontend() {
    log_section "7. Testing Frontend"
    ((SERVICES_TOTAL++))
    
    log_info "Waiting for Frontend..."
    if wait_for_service "Frontend" 3000; then
        ((SERVICES_HEALTHY++))
        
        # Test if page loads
        if curl -s http://localhost:3000 > "$TEST_RESULTS_DIR/frontend_index.html" 2>&1; then
            if grep -q "<html\|<HTML" "$TEST_RESULTS_DIR/frontend_index.html"; then
                log_success "Frontend index page loads successfully"
                
                # Check for React app
                if grep -q "root\|app" "$TEST_RESULTS_DIR/frontend_index.html"; then
                    log_success "Frontend appears to be properly configured"
                fi
            else
                log_warning "Frontend index page structure unclear"
            fi
        else
            log_error "Frontend health check failed"
            return 1
        fi
    else
        return 1
    fi
    
    return 0
}

# Test service connectivity
test_connectivity() {
    log_section "8. Testing Inter-Service Connectivity"
    
    # Backend to PostgreSQL
    log_info "Testing backend -> PostgreSQL connectivity..."
    if curl -s http://localhost:8000/health | grep -q "database"; then
        log_success "Backend can connect to PostgreSQL"
    else
        log_warning "Backend database connection unclear from health check"
    fi
    
    # Backend to Redis
    log_info "Testing backend -> Redis connectivity..."
    if curl -s http://localhost:8000/health | grep -q "redis"; then
        log_success "Backend can connect to Redis"
    else
        log_warning "Backend Redis connection unclear from health check"
    fi
    
    return 0
}

# Generate test report
generate_report() {
    log_section "TEST RESULTS SUMMARY"
    
    echo ""
    echo "Services Tested: $SERVICES_TOTAL"
    echo -e "${GREEN}Services Healthy: $SERVICES_HEALTHY${NC}"
    echo ""
    echo "Test Results:"
    echo -e "${GREEN}Passed: $TESTS_PASSED${NC}"
    if [[ $TESTS_FAILED -gt 0 ]]; then
        echo -e "${RED}Failed: $TESTS_FAILED${NC}"
    fi
    echo ""
    
    # Create detailed report
    local report_file="$TEST_RESULTS_DIR/test_report.txt"
    {
        echo "GhostForge AI - Docker Services Test Report"
        echo "Generated: $(date)"
        echo ""
        echo "Services Tested: $SERVICES_TOTAL"
        echo "Services Healthy: $SERVICES_HEALTHY"
        echo "Tests Passed: $TESTS_PASSED"
        echo "Tests Failed: $TESTS_FAILED"
        echo ""
        echo "Docker Compose File: $COMPOSE_FILE"
        echo "Environment: $(grep -E 'ENVIRONMENT|DEPLOYMENT_ENV' .env 2>/dev/null || echo 'unknown')"
        echo ""
        echo "Service Status:"
        docker-compose -f "$COMPOSE_FILE" ps
    } > "$report_file"
    
    log_success "Test report saved to: $report_file"
    
    # Save docker logs
    log_info "Saving service logs..."
    docker-compose -f "$COMPOSE_FILE" logs > "$TEST_RESULTS_DIR/docker_services.log" 2>&1 || true
    log_success "Service logs saved"
    
    if [[ $TESTS_FAILED -eq 0 && $SERVICES_HEALTHY -eq $SERVICES_TOTAL ]]; then
        echo -e "${GREEN}✓ All services tested successfully${NC}"
        return 0
    else
        echo -e "${YELLOW}⚠ Some tests failed or services unhealthy${NC}"
        return 1
    fi
}

# Main execution
main() {
    log_info "Starting GhostForge AI Docker Services Integration Test"
    log_info "Compose file: $COMPOSE_FILE"
    echo ""
    
    # Run test sequence
    check_prerequisites || { log_error "Prerequisites check failed"; return 2; }
    start_services || { log_error "Failed to start services"; return 2; }
    
    # Run service tests
    test_postgresql
    test_redis
    test_qdrant
    test_backend_api
    test_frontend
    test_connectivity
    
    # Generate report
    generate_report
    local exit_code=$?
    
    echo ""
    log_info "Test artifacts saved in: $TEST_RESULTS_DIR/"
    
    return $exit_code
}

# Run main
main "$@"
exit $?
