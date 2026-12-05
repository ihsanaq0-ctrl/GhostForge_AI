.PHONY: help setup up down logs logs-backend logs-frontend build backend-test backend-lint backend-format frontend-test frontend-lint frontend-format lint format clean migrate seed db-backup db-restore schedule-backup shell-backend shell-db health ps reset ci

# Color definitions
RED = \033[0;31m
GREEN = \033[0;32m
YELLOW = \033[1;33m
BLUE = \033[0;34m
NC = \033[0m # No Color

# Load environment variables from .env if it exists
ifneq (,$(wildcard .env))
    include .env
    export
endif

# Default target
.DEFAULT_GOAL := help

# ============================================================================
# HELP
# ============================================================================

help: ## Display all available commands
	@echo "$(BLUE)╔════════════════════════════════════════════════════════════════╗$(NC)"
	@echo "$(BLUE)║          GhostForge AI - Build Automation Commands             ║$(NC)"
	@echo "$(BLUE)╚════════════════════════════════════════════════════════════════╝$(NC)"
	@echo ""
	@echo "$(GREEN)Setup & Infrastructure:$(NC)"
	@grep -E '^\s*[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E '(setup|up|down|ps|health|reset)' | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)Development:$(NC)"
	@grep -E '^\s*[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E '(backend|frontend|lint|format|test)' | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)Database:$(NC)"
	@grep -E '^\s*[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E '(migrate|seed|db-)' | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(GREEN)Utilities:$(NC)"
	@grep -E '^\s*[a-z-]+:.*?## .*$$' $(MAKEFILE_LIST) | grep -E '(shell|clean|ci|logs)' | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(YELLOW)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""

# ============================================================================
# SETUP & INFRASTRUCTURE
# ============================================================================

setup: ## Initial project setup (builds and starts services)
	@echo "$(BLUE)Setting up GhostForge AI...$(NC)"
	@docker compose up -d --build
	@echo "$(GREEN)✓ Setup complete!$(NC)"

up: ## Start all services
	@echo "$(BLUE)Starting services...$(NC)"
	@docker compose up -d
	@echo "$(GREEN)✓ Services started!$(NC)"

down: ## Stop all services
	@echo "$(BLUE)Stopping services...$(NC)"
	@docker compose down
	@echo "$(GREEN)✓ Services stopped!$(NC)"

ps: ## Show running services
	@echo "$(BLUE)Running services:$(NC)"
	@docker compose ps

health: ## Check service health (PostgreSQL, Redis, Qdrant, FastAPI, Next.js)
	@echo "$(BLUE)Checking service health...$(NC)"
	@bash infra/scripts-health-check.sh

reset: ## Reset development environment (stop, remove volumes, restart)
	@echo "$(YELLOW)Resetting development environment...$(NC)"
	@bash infra/scripts-reset-dev.sh
	@echo "$(GREEN)✓ Environment reset!$(NC)"

# ============================================================================
# DOCKER & BUILD
# ============================================================================

build: ## Build all Docker images
	@echo "$(BLUE)Building Docker images...$(NC)"
	@docker compose build
	@echo "$(GREEN)✓ Build complete!$(NC)"

# ============================================================================
# BACKEND
# ============================================================================

backend-test: ## Run backend tests with pytest
	@echo "$(BLUE)Running backend tests...$(NC)"
	@docker compose exec -T backend pytest tests/ -v --tb=short
	@echo "$(GREEN)✓ Tests complete!$(NC)"

backend-lint: ## Lint backend code with ruff
	@echo "$(BLUE)Linting backend code...$(NC)"
	@docker compose exec -T backend ruff check .
	@echo "$(GREEN)✓ Linting complete!$(NC)"

backend-format: ## Format backend code with ruff
	@echo "$(BLUE)Formatting backend code...$(NC)"
	@docker compose exec -T backend ruff format .
	@echo "$(GREEN)✓ Formatting complete!$(NC)"

shell-backend: ## Open Python shell in backend container
	@docker compose exec backend python

# ============================================================================
# FRONTEND
# ============================================================================

frontend-test: ## Run frontend tests with Jest
	@echo "$(BLUE)Running frontend tests...$(NC)"
	@docker compose exec -T frontend npm test -- --passWithNoTests
	@echo "$(GREEN)✓ Tests complete!$(NC)"

frontend-lint: ## Lint frontend code with ESLint
	@echo "$(BLUE)Linting frontend code...$(NC)"
	@docker compose exec -T frontend npm run lint
	@echo "$(GREEN)✓ Linting complete!$(NC)"

frontend-format: ## Format frontend code with Prettier
	@echo "$(BLUE)Formatting frontend code...$(NC)"
	@docker compose exec -T frontend npm run format
	@echo "$(GREEN)✓ Formatting complete!$(NC)"

# ============================================================================
# QUALITY & TESTING
# ============================================================================

lint: backend-lint frontend-lint ## Run all linters (backend + frontend)
	@echo "$(GREEN)✓ All linting complete!$(NC)"

format: backend-format frontend-format ## Format all code (backend + frontend)
	@echo "$(GREEN)✓ All formatting complete!$(NC)"

ci: lint backend-test frontend-test ## Run CI checks (lint + tests)
	@echo "$(GREEN)✓ CI checks passed!$(NC)"

# ============================================================================
# DATABASE
# ============================================================================

migrate: ## Run database migrations
	@echo "$(BLUE)Running database migrations...$(NC)"
	@bash infra/scripts-migrate-db.sh
	@echo "$(GREEN)✓ Migrations complete!$(NC)"

seed: ## Run database migrations (creates/updates all tables)
	@echo "$(BLUE)Running database migrations...$(NC)"
	@docker compose exec -T backend alembic upgrade head
	@echo "$(GREEN)✓ Database up to date!$(NC)"

db-backup: ## Backup database to timestamped file
	@echo "$(BLUE)Backing up database...$(NC)"
	@bash infra/scripts-backup-all.sh
	@echo "$(GREEN)✓ Backup complete!$(NC)"

db-restore: ## Restore from backup archive (interactive)
	@bash infra/database-postgres-restore.sh
	@echo "$(GREEN)✓ Restore complete!$(NC)"

schedule-backup: ## Schedule automated backups via cron
	@echo "$(BLUE)Scheduling automated backups...$(NC)"
	@bash infra/scripts-cron-setup.sh
	@echo "$(GREEN)✓ Backup scheduled!$(NC)"

shell-db: ## Open PostgreSQL shell
	@docker compose exec postgres psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)

# ============================================================================
# LOGS
# ============================================================================

logs: ## Show all service logs (follow mode)
	@docker compose logs -f

logs-backend: ## Show backend logs only (follow mode)
	@docker compose logs -f backend

logs-frontend: ## Show frontend logs only (follow mode)
	@docker compose logs -f frontend

# ============================================================================
# UTILITIES
# ============================================================================

clean: ## Clean temporary files and Docker artifacts
	@echo "$(BLUE)Cleaning temporary files...$(NC)"
	@find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name node_modules -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name '*.pyc' -delete 2>/dev/null || true
	@find . -type f -name '.DS_Store' -delete 2>/dev/null || true
	@docker compose down -v 2>/dev/null || true
	@echo "$(GREEN)✓ Cleanup complete!$(NC)"

# ============================================================================
# VALIDATION
# ============================================================================

verify-env: ## Verify environment setup (check .env, Docker, images)
	@echo "$(BLUE)Verifying environment...$(NC)"
	@bash infra/scripts-verify-setup.sh

# ============================================================================
# ERROR HANDLING
# ============================================================================

.DEFAULT:
	@echo "$(RED)✗ Unknown target: $@$(NC)"
	@echo "Run '$(YELLOW)make help$(NC)' to see available commands"
	@exit 1
