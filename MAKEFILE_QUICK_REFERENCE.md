# GhostForge AI - Makefile Quick Reference

## 🚀 Most Used Commands

### Getting Started
```bash
make help              # Show all available commands
make setup             # Complete initial setup (takes 2-5 minutes)
make verify-env        # Verify your environment is configured correctly
```

### Daily Development
```bash
make up                # Start all services
make down              # Stop all services
make health            # Check service health
make ps                # Show running services
make logs              # View all service logs
```

### Testing & Quality
```bash
make ci                # Run EVERYTHING (lint + tests) - CI pipeline
make lint              # Run linters only
make format            # Format all code
make backend-test      # Test backend only
make frontend-test     # Test frontend only
```

### Backend Development
```bash
make backend-lint      # Lint Python code
make backend-format    # Format Python code
make shell-backend     # Open Python REPL in backend container
make logs-backend      # View backend logs
```

### Frontend Development
```bash
make frontend-lint     # Lint JavaScript code
make frontend-format   # Format JavaScript code
make logs-frontend     # View frontend logs
```

### Database & Data
```bash
make migrate           # Run database migrations
make seed              # Seed database with test data
make db-backup         # Backup all databases (timestamped)
make shell-db          # Connect to PostgreSQL shell
```

### System Maintenance
```bash
make build             # Build/rebuild Docker images
make clean             # Clean temp files, caches, volumes
make reset             # ⚠️  DESTRUCTIVE - full environment reset
```

---

## 📊 Service Access

| Service | URL | Purpose |
|---------|-----|---------|
| Frontend | http://localhost:3000 | Web UI |
| API Docs | http://localhost:8000/docs | Interactive API documentation |
| Database | localhost:5432 | PostgreSQL |
| Cache | localhost:6379 | Redis |
| Vectors | http://localhost:6333 | Qdrant |

---

## 🔧 Scripts Reference

### Standalone Script Usage

```bash
# Setup (comprehensive)
bash scripts/setup.sh

# Start services
bash scripts/start.sh

# Stop services
bash scripts/stop.sh

# Health check
bash scripts/health-check.sh

# Environment verification
bash scripts/verify-env.sh

# Reset environment (destructive)
bash scripts/reset.sh

# Run all tests
bash scripts/test-all.sh

# Backup all data
bash scripts/backup-all.sh

# Database migrations
bash scripts/migrate.sh              # Run migrations
bash scripts/migrate.sh status       # Show status
bash scripts/migrate.sh create <name>  # Create new migration
bash scripts/migrate.sh history      # Show history
bash scripts/migrate.sh help         # Show migration help
```

---

## ⏱️ Common Workflows

### First Time Setup (15-30 minutes)
```bash
# 1. Verify environment
make verify-env

# 2. Complete setup
make setup

# 3. Check everything
make health

# 4. Run tests
make ci

# You're ready to develop!
```

### Morning Routine (5 minutes)
```bash
make up                # Start services
make health            # Verify everything is healthy
make logs              # Check for any overnight errors
```

### Before Committing (5 minutes)
```bash
make ci                # Run full CI pipeline (lint + tests)
make format            # Format code
# Then commit
```

### Evening Routine (1 minute)
```bash
make down              # Stop services
# Optional: make db-backup  # Backup data before major changes
```

### Weekly Maintenance
```bash
make clean             # Clean caches and temp files
make build             # Rebuild images
make db-backup         # Create full backup
```

### Emergency Reset
```bash
make reset             # ⚠️  Full reset (use only if needed)
# Then:
make setup             # Complete setup again
```

---

## 🆘 Troubleshooting Quick Fixes

### Services won't start
```bash
make verify-env        # Check environment
make health            # Check service status
docker system prune    # Clean up Docker
make up                # Try again
```

### Tests failing
```bash
make logs              # Check error logs
make logs-backend      # Specific backend logs
make backend-test      # Run tests with verbose output
```

### Database issues
```bash
make health            # Check if DB is running
make shell-db          # Connect to PostgreSQL directly
make migrate           # Run migrations
make db-backup         # Backup before reset
make reset             # Full reset if corrupted
```

### High memory usage
```bash
docker stats           # Check resource usage
make clean             # Clean caches
docker system prune    # Clean Docker
```

### Stuck services
```bash
make down              # Stop services
docker-compose ps     # Check container status
docker-compose rm -f  # Force remove (careful!)
make up                # Start again
```

---

## 📋 Command Cheat Sheet

| Task | Command |
|------|---------|
| Show help | `make help` |
| Verify setup | `make verify-env` |
| Start services | `make up` |
| Stop services | `make down` |
| Check health | `make health` |
| View logs | `make logs` |
| Run all tests | `make ci` |
| Lint code | `make lint` |
| Format code | `make format` |
| Test backend | `make backend-test` |
| Test frontend | `make frontend-test` |
| Run migrations | `make migrate` |
| Backup data | `make db-backup` |
| Connect to DB | `make shell-db` |
| Python REPL | `make shell-backend` |
| Build images | `make build` |
| Clean caches | `make clean` |
| Full reset | `make reset` |

---

## 💡 Pro Tips

1. **Use `make help`** - Shows ALL available commands with descriptions
2. **Check `make ps`** - Quick way to see what's running
3. **Use `make logs -f`** for real-time viewing (Ctrl+C to exit)
4. **Run `make ci`** before every commit to catch issues early
5. **Backup before `make reset`** - It's destructive!
6. **Use `make health`** to troubleshoot service issues
7. **Read `AUTOMATION_GUIDE.md`** for detailed documentation
8. **Environment matters** - `make verify-env` catches config issues early

---

## ⚠️ Important Notes

### Destructive Operations
- `make reset` - Removes volumes, data, and rebuilds everything
- `make clean` - Removes temporary files and caches
- **Always backup first** with `make db-backup`

### Sensitive Data
- `.env` file contains database passwords - keep it secure
- Backups include `.env` - store backups securely
- Never commit `.env` to version control
- Rotate passwords regularly in production

### Development vs Production
- Development: Use default settings, local backups OK
- Production: Use `docker-compose.prod.yml`, remote backups required
- Always test changes locally first
- Use health checks before deploying

---

## 🎯 Target Categories

### Infrastructure (7)
help, setup, up, down, ps, health, reset

### Backend (4)
backend-test, backend-lint, backend-format, shell-backend

### Frontend (3)
frontend-test, frontend-lint, frontend-format

### Quality (3)
lint, format, ci

### Database (6)
migrate, seed, db-backup, db-restore, shell-db, verify-env

### Logging (3)
logs, logs-backend, logs-frontend

### Build (2)
build, clean

**Total: 31 targets**

---

## 📚 Documentation

- **AUTOMATION_GUIDE.md** - Complete detailed guide with workflows, troubleshooting, and advanced usage
- **MAKEFILE_SCRIPTS_SUMMARY.md** - Detailed summary of all files created
- **This file** - Quick reference for common tasks

---

## 🔗 Service URLs

```
Frontend:     http://localhost:3000
API Docs:     http://localhost:8000/docs
API Health:   http://localhost:8000/health
Qdrant UI:    http://localhost:6333/dashboard (if available)
```

---

## 🏃 Quick Start Command

```bash
# This one command sets everything up!
make setup
```

Then immediately use:
```bash
make health    # Verify it worked
make logs      # See what's happening
```

---

## 📞 Need Help?

```bash
# Show all commands and descriptions
make help

# Verify your environment
make verify-env

# Check service status
make health

# View logs for errors
make logs

# Read detailed guide
cat AUTOMATION_GUIDE.md
```

---

**Remember:** Start with `make help` and `make setup` - everything else flows from there! 🚀
