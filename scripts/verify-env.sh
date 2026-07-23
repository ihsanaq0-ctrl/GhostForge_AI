#!/bin/bash
set -euo pipefail

# GhostForge AI - Environment Verification Script
# ================================================

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# Configuration
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$PROJECT_DIR/.env"
DOCKER_COMPOSE_FILE="$PROJECT_DIR/docker-compose.yml"

# Required environment variables (Docker Compose convention)
REQUIRED_VARS=(
    "POSTGRES_DB"
    "POSTGRES_USER"
    "POSTGRES_PASSWORD"
)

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
# ENVIRONMENT FILE VALIDATION
# ============================================================================

check_env_file() {
    log_info "Checking .env file..."
    
    if [ ! -f "$ENV_FILE" ]; then
        log_error ".env file not found at $ENV_FILE"
        log_info "Creating from .env.example..."
        
        if [ -f "$PROJECT_DIR/.env.example" ]; then
            cp "$PROJECT_DIR/.env.example" "$ENV_FILE"
            log_success ".env created from .env.example"
            log_warning "Please review and update .env with your configuration"
            return 1
        else
            log_error ".env.example not found either"
            return 1
        fi
    fi
    
    log_success ".env file exists"
    return 0
}

validate_env_variables() {
    log_info "Validating environment variables..."
    
    # Load .env file
    if [ ! -f "$ENV_FILE" ]; then
        log_error ".env file not found"
        return 1
    fi
    
    set -a
    # shellcheck source=/dev/null
    source "$ENV_FILE"
    set +a
    
    local missing_count=0
    
    for var in "${REQUIRED_VARS[@]}"; do
        if [ -z "${!var:-}" ]; then
            log_error "Missing required variable: $var"
            missing_count=$((missing_count + 1))
        else
            log_success "$var is set"
        fi
    done
    
    if [ $missing_count -gt 0 ]; then
        log_error "$missing_count required variable(s) not set"
        return 1
    fi
    
    log_success "All required variables are set"
    return 0
}

# ============================================================================
# DOCKER VALIDATION
# ============================================================================

check_docker_installation() {
    log_info "Checking Docker installation..."
    
    if ! command -v docker &> /dev/null; then
        log_error "Docker is not installed"
        log_info "Install from: https://www.docker.com/products/docker-desktop"
        return 1
    fi
    
    log_success "Docker is installed"
    
    # Check Docker daemon
    if ! docker ps > /dev/null 2>&1; then
        log_error "Docker daemon is not running"
        log_info "Please start Docker and try again"
        return 1
    fi
    
    log_success "Docker daemon is running"
    
    # Get Docker version
    local docker_version=$(docker --version)
    log_success "$docker_version"
    
    return 0
}

check_docker_compose() {
    log_info "Checking Docker Compose..."
    
    if ! command -v docker-compose &> /dev/null; then
        log_error "Docker Compose is not installed"
        return 1
    fi
    
    local compose_version=$(docker-compose --version)
    log_success "$compose_version"
    
    return 0
}

check_docker_images() {
    log_info "Checking Docker images..."
    
    cd "$PROJECT_DIR" || return 1
    
    # List required images from docker-compose.yml
    local required_images=()
    
    if grep -q "image:" "$DOCKER_COMPOSE_FILE"; then
        log_info "Images defined in docker-compose.yml:"
        grep "image:" "$DOCKER_COMPOSE_FILE" | sed 's/.*image: *//' | sort | uniq | while read -r image; do
            if [ -n "$image" ]; then
                log_info "  - $image"
            fi
        done
    fi
    
    log_success "Docker images configuration verified"
    return 0
}

# ============================================================================
# SYSTEM REQUIREMENTS
# ============================================================================

check_system_tools() {
    log_info "Checking system tools..."
    
    local tools=("git" "curl" "make")
    local missing=0
    
    for tool in "${tools[@]}"; do
        if command -v "$tool" &> /dev/null; then
            local version=$("$tool" --version 2>&1 | head -n1)
            log_success "$tool: $version"
        else
            log_error "$tool is not installed"
            missing=$((missing + 1))
        fi
    done
    
    if [ $missing -gt 0 ]; then
        log_warning "$missing tool(s) not found (may not be required)"
        return 0
    fi
    
    return 0
}

check_python() {
    log_info "Checking Python..."
    
    if ! command -v python3 &> /dev/null; then
        log_warning "Python 3 not found in PATH (will be checked in container)"
        return 0
    fi
    
    local py_version=$(python3 --version)
    log_success "$py_version"
    
    return 0
}

check_node() {
    log_info "Checking Node.js..."
    
    if ! command -v node &> /dev/null; then
        log_warning "Node.js not found in PATH (will be checked in container)"
        return 0
    fi
    
    local node_version=$(node --version)
    log_success "Node.js $node_version"
    
    if command -v npm &> /dev/null; then
        local npm_version=$(npm --version)
        log_success "npm $npm_version"
    fi
    
    return 0
}

# ============================================================================
# DOCKER COMPOSE VALIDATION
# ============================================================================

validate_docker_compose_file() {
    log_info "Validating docker-compose.yml..."
    
    cd "$PROJECT_DIR" || return 1
    
    if [ ! -f "$DOCKER_COMPOSE_FILE" ]; then
        log_error "docker-compose.yml not found"
        return 1
    fi
    
    if docker-compose -f "$DOCKER_COMPOSE_FILE" config > /dev/null 2>&1; then
        log_success "docker-compose.yml is valid"
        return 0
    else
        log_error "docker-compose.yml has validation errors"
        docker-compose -f "$DOCKER_COMPOSE_FILE" config 2>&1 | head -20
        return 1
    fi
}

# ============================================================================
# DISK SPACE CHECK
# ============================================================================

check_disk_space() {
    log_info "Checking available disk space..."
    
    local available=$(df "$PROJECT_DIR" | tail -1 | awk '{print $4}')
    local required=$((5 * 1024 * 1024))  # 5GB
    
    if [ "$available" -lt "$required" ]; then
        log_warning "Low disk space: only $(( available / 1024 / 1024 ))GB available (5GB recommended)"
        return 1
    fi
    
    log_success "Disk space: $(( available / 1024 / 1024 ))GB available"
    return 0
}

# ============================================================================
# SUMMARY AND REPORT
# ============================================================================

print_summary() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║          Environment Verification Summary                ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
}

# ============================================================================
# MAIN EXECUTION
# ============================================================================

main() {
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║      GhostForge AI - Environment Verification            ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════╝${NC}"
    echo ""
    
    local failed=0
    
    # Environment validation
    check_env_file || failed=$((failed + 1))
    echo ""
    validate_env_variables || failed=$((failed + 1))
    echo ""
    
    # Docker validation
    check_docker_installation || failed=$((failed + 1))
    echo ""
    check_docker_compose || failed=$((failed + 1))
    echo ""
    check_docker_images
    echo ""
    validate_docker_compose_file || failed=$((failed + 1))
    echo ""
    
    # System tools
    check_system_tools
    echo ""
    check_python
    echo ""
    check_node
    echo ""
    
    # System resources
    check_disk_space || true
    echo ""
    
    print_summary
    
    if [ $failed -eq 0 ]; then
        log_success "All checks passed! Environment is ready."
        log_success "Run 'make setup' to initialize the project"
        return 0
    else
        log_error "$failed check(s) failed. Please address the issues above."
        return 1
    fi
}

main "$@"
