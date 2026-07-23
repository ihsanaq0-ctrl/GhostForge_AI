# GhostForge AI - Automation Scripts & Makefile Guide

## Overview

This directory contains comprehensive build automation, deployment, and maintenance scripts for the GhostForge AI project. The automation is built around a central **Makefile** that orchestrates Docker services, tests, and deployment.

## Quick Start

### Initial Setup
```bash
# Install requirements and start services
make setup

# Or manually:
bash scripts/setup.sh
```

### Daily Operations
```bash
# Start services
make up

# Stop services
make down

# View logs
make logs

# Run all tests
make ci

# Check service health
make health
```

## Makefile Targets

### Infrastructure Management

| Target | Description |
|--------|-------------|
| `make help` | Display all available commands |
| `make setup` | Initial project setup (requirements, build, start) |
| `make up` | Start all Docker services |
| `make down` | Stop all Docker services |
| `make ps` | Show running services status |
| `make health` | Check health of all services |
| `make reset` | Full environment reset (destructive) |

### Development & Testing

| Target | Description |
|--------|-------------|
| `make lint` | Run all linters (backend + frontend) |
| `make format` | Format all code (backend + frontend) |
| `make ci` | Run full CI pipeline (lint + tests) |
| `make backend-lint` | Lint backend code with ruff |
| `make backend-format` | Format backend code with ruff |
| `make backend-test` | Run backend tests with pytest |
| `make frontend-lint` | Lint frontend code with ESLint |
| `make frontend-format` | Format frontend code with Prettier |
| `make frontend-test` | Run frontend tests with Jest |

### Database Management

| Target | Description |
|--------|-------------|
| `make migrate` | Run database migrations |
| `make seed` | Seed database with initial data |
| `make db-backup` | Backup all databases |
| `make db-restore` | Restore database from backup |
| `make shell-db` | Open PostgreSQL shell |

### Logs & Debugging

| Target | Description |
|--------|-------------|
| `make logs` | Show all service logs (follow mode) |
| `make logs-backend` | Show backend logs only |
| `make logs-frontend` | Show frontend logs only |
| `make shell-backend` | Open Python shell in backend |

### Utilities

| Target | Description |
|--------|-------------|
| `make build` | Build Docker images |
| `make clean` | Clean temporary files and volumes |
| `make verify-env` | Verify environment setup |

## Scripts

### setup.sh
Comprehensive project initialization:
- ✓ Checks system requirements (Docker, Make, Git, Python, Node)
- ✓ Validates environment configuration
- ✓ Builds Docker images
- ✓ Starts all services
- ✓ Runs database migrations
- ✓ Verifies service health

**Usage:**
```bash
bash scripts/setup.sh
# or
make setup
```

### start.sh
Graceful service startup:
- ✓ Validates .env configuration
- ✓ Starts Docker Compose services
- ✓ Waits for services to become healthy
- ✓ Displays access information

**Usage:**
```bash
bash scripts/start.sh
# or
make up
```

### stop.sh
Graceful service shutdown:
- ✓ Stops services with 30-second timeout
- ✓ Cleans up resources
- ✓ Preserves data volumes
- ✓ Displays shutdown summary

**Usage:**
```bash
bash scripts/stop.sh
# or
make down
```

### health-check.sh
Comprehensive service health verification:
- ✓ PostgreSQL connectivity
- ✓ Redis availability
- ✓ Qdrant vector DB health
- ✓ FastAPI backend responsiveness
- ✓ Next.js frontend availability
- ✓ Resource usage monitoring

**Usage:**
```bash
bash scripts/health-check.sh
# or
make health
```

### reset.sh
Full environment reset (destructive):
- ⚠ Stops all services
- ⚠ Removes Docker volumes
- ⚠ Deletes database data
- ⚠ Cleans cache and temporary files
- ⚠ Rebuilds Docker images
- ⚠ Restarts services

**Usage:**
```bash
bash scripts/reset.sh
# or
make reset
```

**Warning:** This is destructive! Data will be lost. Use with caution.

### verify-env.sh
Environment verification and validation:
- ✓ Checks .env file exists
- ✓ Validates required environment variables
- ✓ Verifies Docker installation
- ✓ Checks Docker Compose availability
- ✓ Validates docker-compose.yml
- ✓ Checks system tools (git, curl, make)
- ✓ Verifies Python and Node.js
- ✓ Checks available disk space

**Usage:**
```bash
bash scripts/verify-env.sh
# or
make verify-env
```

### test-all.sh
Comprehensive test execution:
- ✓ Backend linting (ruff)
- ✓ Backend unit tests (pytest)
- ✓ Frontend linting (ESLint)
- ✓ Frontend tests (Jest)
- ✓ Integration tests
- ✓ Security checks (bandit)
- ✓ Coverage report generation

**Usage:**
```bash
bash scripts/test-all.sh
# or
make ci
```

### backup-all.sh
Complete data backup:
- ✓ PostgreSQL dump
- ✓ Redis backup
- ✓ Qdrant vector data export
- ✓ Application data archival
- ✓ .env backup (with security warning)
- ✓ Timestamped archives
- ✓ Automatic cleanup (7-day retention)
- ✓ Backup verification

**Usage:**
```bash
bash scripts/backup-all.sh
# or
make db-backup
```

**Note:** Backups contain sensitive data including .env secrets. Store securely!

### migrate.sh
Database migration management:
- ✓ Check migration status
- ✓ Run pending migrations
- ✓ Create new migrations
- ✓ Rollback to previous revision
- ✓ View migration history
- ✓ Stamp database

**Usage:**
```bash
# Run migrations
bash scripts/migrate.sh
# or
make migrate

# Create new migration
bash scripts/migrate.sh create add_users_table

# View history
bash scripts/migrate.sh history

# Rollback to specific revision
bash scripts/migrate.sh rollback base

# Downgrade one version
bash scripts/migrate.sh downgrade
```

## Environment Setup

### Required Files

1. **`.env`** - Environment configuration
   - Copy from `.env.example` if missing
   - Contains database credentials, service configuration
   - Keep secure and out of version control

2. **`docker-compose.yml`** - Docker service definitions
   - Must be valid for all scripts to work
   - Should include: PostgreSQL, Redis, Qdrant, Backend, Frontend

3. **`docker-compose.prod.yml`** - Production overrides (optional)

### Required Environment Variables

```bash
# Database
DB_NAME=ghostforge
DB_USER=postgres
DB_PASSWORD=your_secure_password
POSTGRES_DB=ghostforge
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_secure_password

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000

# Frontend Configuration
FRONTEND_PORT=3000

# Redis
REDIS_URL=redis://redis:6379

# Qdrant
QDRANT_URL=http://qdrant:6333
```

## Service Architecture

The automation manages these services:

| Service | Port | Purpose |
|---------|------|---------|
| **PostgreSQL** | 5432 | Main database |
| **Redis** | 6379 | Caching & session store |
| **Qdrant** | 6333 | Vector embeddings database |
| **FastAPI Backend** | 8000 | REST API & AI services |
| **Next.js Frontend** | 3000 | Web UI |

### Access Points

- **API Documentation:** http://localhost:8000/docs
- **Frontend:** http://localhost:3000
- **Database:** `psql postgres://user:pass@localhost:5432/ghostforge`
- **Redis CLI:** `redis-cli -h localhost`
- **Qdrant Web UI:** http://localhost:6333/dashboard (if available)

## Common Workflows

### First Time Setup
```bash
# 1. Initialize project
make setup

# 2. Check everything is healthy
make health

# 3. Run tests
make ci
```

### Daily Development
```bash
# Start day
make up

# Check health
make health

# View logs
make logs

# Make changes...

# Run tests
make backend-test
make frontend-test

# Format code
make format

# Stop for day
make down
```

### Before Commit
```bash
# Run full CI
make ci

# Lint everything
make lint

# Run tests
make backend-test
make frontend-test
```

### Backup Before Major Changes
```bash
# Backup all data
make db-backup

# List backups
ls -lh backups/

# Later, restore if needed
make db-restore  # Will prompt for file
```

### Full Environment Reset
```bash
# WARNING: Destructive operation!
make reset

# Or manually:
make down
make clean
make setup
```

## Troubleshooting

### Services Won't Start
```bash
# Check environment
make verify-env

# Check logs
make logs

# Check disk space
df -h

# Restart Docker daemon and try again
```

### Database Connection Failed
```bash
# Check PostgreSQL health
make health

# Check database logs
make logs-backend | grep -i database

# Try resetting database
make reset
```

### Tests Failing
```bash
# Run with verbose output
docker-compose exec -T backend pytest tests/ -vv

# Run specific test
docker-compose exec -T backend pytest tests/test_api.py -vv

# Check imports and dependencies
docker-compose exec -T backend python -m pip list
```

### High Memory Usage
```bash
# Check resource usage
docker stats

# Stop services
make down

# Clean up dangling containers/images
docker system prune -a

# Restart
make up
```

## Security Considerations

### Sensitive Data Protection
- ✓ .env files are never committed (in .gitignore)
- ✓ Database backups include .env but are marked with security warning
- ✓ Never share .env files or backup archives
- ✓ Rotate passwords regularly
- ✓ Use strong database passwords

### Production Deployment
```bash
# Use production compose file
docker-compose -f docker-compose.prod.yml up -d

# Or with Makefile (customize if needed)
make build
make up
```

## Performance Tips

1. **Docker Resource Allocation**
   - Ensure Docker has sufficient CPU/Memory
   - Recommended: 4+ CPU cores, 8+ GB RAM

2. **Database Performance**
   - Regular backups prevent data loss
   - Clean old backups with `make db-backup`
   - Monitor PostgreSQL logs for issues

3. **Log Management**
   - Logs accumulate over time
   - Use `make logs | tail -100` for recent logs
   - Clean with `make clean`

4. **Cache Invalidation**
   - Run `make clean` periodically
   - Removes Python __pycache__, node_modules, etc.
   - Then rebuild with `make build`

## Advanced Usage

### Custom Migrations
```bash
# Create a new migration
bash scripts/migrate.sh create add_feature_table

# Edit the created file in alembic/versions/
# Then run migrations
make migrate
```

### Manual Docker Commands
```bash
# These can be run without Makefile
docker-compose ps
docker-compose logs backend
docker-compose exec backend python -c "print('hello')"
docker-compose exec postgres psql -U postgres
```

### Extending Scripts
Scripts use modular functions and can be sourced:
```bash
source scripts/health-check.sh
check_postgres    # Run individual checks
check_redis
```

## CI/CD Integration

### GitHub Actions Integration
These scripts are ideal for CI/CD:
```yaml
- name: Verify Environment
  run: bash scripts/verify-env.sh

- name: Run Tests
  run: bash scripts/test-all.sh

- name: Backup
  run: bash scripts/backup-all.sh
```

### Local CI Testing
```bash
# Simulate CI locally
make ci

# This runs: lint + tests
```

## Getting Help

```bash
# Display all commands
make help

# Get script help
bash scripts/migrate.sh help

# View script contents
cat scripts/setup.sh | head -50
```

## Support & Issues

- Check error messages carefully
- Review logs: `make logs`
- Verify environment: `make verify-env`
- Reset if necessary: `make reset`
- Check docker-compose.yml configuration

## License & Attribution

GhostForge AI Automation Suite
Generated with security, reliability, and developer experience in mind.

---

**Last Updated:** 2024
**Status:** Production Ready ✓
