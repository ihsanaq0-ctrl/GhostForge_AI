#!/bin/bash

# GhostForge AI - Setup Validation Script
# Validates complete setup: Docker, Docker Compose, required files, folder structure, and ports
# Exit codes: 0 = success, 1 = warning, 2 = critical failure

set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Tracking variables
WARNINGS=0
ERRORS=0
CHECKS_PASSED=0
CHECKS_TOTAL=0

# Logging functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[✓]${NC} $1"
    ((CHECKS_PASSED++))
    ((CHECKS_TOTAL++))
}

log_warning() {
    echo -e "${YELLOW}[⚠]${NC} $1"
    ((WARNINGS++))
    ((CHECKS_TOTAL++))
}

log_error() {
    echo -e "${RED}[✗]${NC} $1"
    ((ERRORS++))
    ((CHECKS_TOTAL++))
}

log_section() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}$1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

# Check Docker installation
check_docker() {
    log_section "1. Checking Docker Installation"
    
    if command -v docker &> /dev/null; then
        DOCKER_VERSION=$(docker --version)
        log_success "Docker is installed: $DOCKER_VERSION"
        
        if docker ps &> /dev/null; then
            log_success "Docker daemon is running"
        else
            log_error "Docker daemon is not running"
            return 1
        fi
    else
        log_error "Docker is not installed"
        return 1
    fi
    return 0
}

# Check Docker Compose installation
check_docker_compose() {
    log_section "2. Checking Docker Compose"
    
    if command -v docker-compose &> /dev/null; then
        DC_VERSION=$(docker-compose --version)
        log_success "Docker Compose is installed: $DC_VERSION"
    elif docker compose version &> /dev/null; then
        log_success "Docker Compose V2 is available via docker compose"
    else
        log_error "Docker Compose is not installed"
        return 1
    fi
    return 0
}

# Check required environment files
check_env_files() {
    log_section "3. Checking Required Environment Files"
    
    local required_files=(
        ".env"
        "docker-compose.yml"
    )
    
    local found_errors=0
    for file in "${required_files[@]}"; do
        if [[ -f "$file" ]]; then
            log_success "Found: $file"
        else
            log_error "Missing: $file"
            found_errors=1
        fi
    done
    
    # Check optional but recommended files
    if [[ -f ".env.example" ]]; then
        log_success "Found: .env.example"
    else
        log_warning "Recommended: .env.example (template for environment variables)"
    fi
    
    if [[ -f "docker-compose.prod.yml" ]]; then
        log_success "Found: docker-compose.prod.yml"
    else
        log_warning "Recommended: docker-compose.prod.yml (production configuration)"
    fi
    
    return $found_errors
}

# Validate folder structure
check_folder_structure() {
    log_section "4. Verifying Folder Structure"
    
    local required_dirs=(
        "backend"
        "frontend"
        "scripts"
        "tests"
        "deployments"
        "docs"
        "services"
        "infra"
    )
    
    local found_errors=0
    for dir in "${required_dirs[@]}"; do
        if [[ -d "$dir" ]]; then
            log_success "Found directory: $dir/"
        else
            log_error "Missing directory: $dir/"
            found_errors=1
        fi
    done
    
    return $found_errors
}

# Check if ports are available
check_ports() {
    log_section "5. Checking Port Availability"
    
    local ports=(
        "5432:PostgreSQL"
        "6379:Redis"
        "6333:Qdrant"
        "8000:Backend API"
        "3000:Frontend"
        "5173:Vite Dev Server"
    )
    
    local found_warnings=0
    for port_info in "${ports[@]}"; do
        local port="${port_info%%:*}"
        local service="${port_info##*:}"
        
        if command -v lsof &> /dev/null; then
            if lsof -Pi :$port -sTCP:LISTEN -t >/dev/null 2>&1; then
                log_warning "Port $port ($service) is already in use"
                found_warnings=1
            else
                log_success "Port $port ($service) is available"
            fi
        elif command -v netstat &> /dev/null; then
            if netstat -tuln 2>/dev/null | grep -q ":$port "; then
                log_warning "Port $port ($service) may be in use"
                found_warnings=1
            else
                log_success "Port $port ($service) is available"
            fi
        else
            log_warning "Cannot verify port $port ($service) - no tool available"
        fi
    done
    
    return $found_warnings
}

# Validate docker-compose.yml syntax
check_docker_compose_syntax() {
    log_section "6. Validating docker-compose.yml"
    
    if docker-compose config > /dev/null 2>&1; then
        log_success "docker-compose.yml syntax is valid"
        return 0
    else
        log_error "docker-compose.yml has syntax errors"
        docker-compose config 2>&1 | head -10
        return 1
    fi
}

# Check .env file configuration
check_env_configuration() {
    log_section "7. Checking Environment Configuration"
    
    if [[ ! -f ".env" ]]; then
        log_warning "Skipping .env validation - file not found"
        return 1
    fi
    
    # Check for critical variables
    local critical_vars=(
        "DATABASE_URL"
        "REDIS_URL"
        "QDRANT_URL"
    )
    
    local found_errors=0
    for var in "${critical_vars[@]}"; do
        if grep -q "^${var}=" .env; then
            log_success "Found: $var in .env"
        else
            log_warning "Missing or commented: $var in .env"
            found_errors=1
        fi
    done
    
    return $found_errors
}

# Check system resources
check_system_resources() {
    log_section "8. Checking System Resources"
    
    # Check disk space
    local available_space=$(df . | tail -1 | awk '{print $4}')
    local required_space=$((5 * 1024 * 1024)) # 5GB in KB
    
    if [[ $available_space -gt $required_space ]]; then
        local space_gb=$((available_space / 1024 / 1024))
        log_success "Disk space available: ${space_gb}GB (required: 5GB)"
    else
        log_warning "Low disk space: ${available_space}KB available"
    fi
    
    # Check memory (Linux only)
    if command -v free &> /dev/null; then
        local available_mem=$(free -m | awk '/^Mem:/{print $7}')
        if [[ $available_mem -gt 2048 ]]; then
            log_success "Memory available: ${available_mem}MB (required: 2GB)"
        else
            log_warning "Memory available: ${available_mem}MB (recommended: 2GB)"
        fi
    else
        log_info "Memory check not available on this system"
    fi
    
    return 0
}

# Check Git configuration
check_git_config() {
    log_section "9. Checking Git Configuration"
    
    if command -v git &> /dev/null; then
        log_success "Git is installed"
        
        if [[ -d ".git" ]]; then
            log_success "Git repository initialized"
        else
            log_warning "Not in a Git repository"
        fi
    else
        log_warning "Git is not installed (recommended for version control)"
    fi
    
    return 0
}

# Generate summary report
generate_summary() {
    log_section "VALIDATION SUMMARY"
    
    echo ""
    echo "Total Checks: $CHECKS_TOTAL"
    echo -e "${GREEN}Passed: $CHECKS_PASSED${NC}"
    if [[ $WARNINGS -gt 0 ]]; then
        echo -e "${YELLOW}Warnings: $WARNINGS${NC}"
    fi
    if [[ $ERRORS -gt 0 ]]; then
        echo -e "${RED}Errors: $ERRORS${NC}"
    fi
    echo ""
    
    if [[ $ERRORS -eq 0 ]]; then
        if [[ $WARNINGS -eq 0 ]]; then
            echo -e "${GREEN}✓ Setup validation PASSED - Ready to deploy${NC}"
            return 0
        else
            echo -e "${YELLOW}⚠ Setup validation PASSED with WARNINGS${NC}"
            return 1
        fi
    else
        echo -e "${RED}✗ Setup validation FAILED - Fix errors before deployment${NC}"
        return 2
    fi
}

# Main execution
main() {
    log_info "Starting GhostForge AI Setup Validation"
    log_info "Current directory: $(pwd)"
    echo ""
    
    # Run all checks
    check_docker
    check_docker_compose
    check_env_files
    check_folder_structure
    check_ports
    check_docker_compose_syntax
    check_env_configuration
    check_system_resources
    check_git_config
    
    # Generate summary and exit with appropriate code
    generate_summary
    exit $?
}

# Run main function
main "$@"
