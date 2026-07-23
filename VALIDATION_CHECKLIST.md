# GhostForge AI - Complete Validation Checklist

**Last Updated:** 2024
**Status:** Ready for Deployment

This comprehensive checklist ensures GhostForge AI is properly configured and validated before deployment to staging or production environments.

---

## 🔍 Pre-Setup Validation

### Environment Check
- [ ] Operating system verified (Linux, macOS, or Windows with WSL2)
- [ ] User has sudo/admin access if required
- [ ] System clock is synchronized (NTP)
- [ ] System locale is UTF-8
- [ ] Sufficient disk space available (minimum 20GB)
- [ ] System RAM meets requirements (minimum 8GB)

### Git & Code
- [ ] Git is installed and configured
- [ ] Repository cloned successfully
- [ ] Git credentials configured (`git config user.name` and `user.email`)
- [ ] On correct branch (develop/staging/main as appropriate)
- [ ] No uncommitted changes in critical files
- [ ] SSH keys configured if using private repos

### Network
- [ ] Internet connectivity verified
- [ ] Firewall allows required ports (3000, 5432, 6379, 6333, 8000)
- [ ] DNS resolution working
- [ ] No proxy/VPN restrictions interfering with service access

---

## 📋 Installation Validation

### Docker Installation
- [ ] Docker installed (`docker --version`)
- [ ] Docker daemon running (`docker ps`)
- [ ] Docker has sufficient disk space
- [ ] User added to docker group (Linux) or has permission (Windows/Mac)
- [ ] Docker version >= 20.10

### Docker Compose
- [ ] Docker Compose installed (`docker-compose --version`)
- [ ] Docker Compose version >= 1.29
- [ ] Docker Compose can connect to Docker daemon
- [ ] COMPOSE_PROJECT_NAME set (if custom naming needed)

### Node.js & npm (for frontend)
- [ ] Node.js installed (`node --version`)
- [ ] Node.js version >= 16.0
- [ ] npm installed (`npm --version`)
- [ ] npm version >= 8.0
- [ ] npm cache clean and working

### Python & pip (for backend)
- [ ] Python installed (`python --version`)
- [ ] Python version >= 3.9
- [ ] pip installed (`pip --version`)
- [ ] Virtual environment creation works
- [ ] Poetry installed (if using Poetry)

---

## ⚙️ Configuration Validation

### Environment Files
- [ ] `.env` exists in project root
- [ ] `.env` has all required variables:
  - `DATABASE_URL=`
  - `REDIS_URL=`
  - `QDRANT_URL=`
  - `JWT_SECRET=` (non-empty, unique)
  - `API_KEY=` (if required)
  - `ENVIRONMENT=` (development/staging/production)
  - `LOG_LEVEL=`
  - `DEBUG=false` (for production)
- [ ] `.env` file permissions are restrictive (600)
- [ ] `.env` is in `.gitignore`
- [ ] `.env.example` exists as template
- [ ] No sensitive data in `.env.example`

### Docker Compose
- [ ] `docker-compose.yml` exists and is valid YAML
- [ ] `docker-compose.prod.yml` exists (for production)
- [ ] `docker-compose.override.yml` exists (for development)
- [ ] All services defined: postgres, redis, qdrant, backend, frontend
- [ ] Volume mappings correct
- [ ] Network configuration allows service communication
- [ ] Port bindings do not conflict
- [ ] Health checks defined for all services
- [ ] Resource limits set appropriately
- [ ] Restart policies configured

### Application Configuration
- [ ] Database connection string valid
- [ ] Redis connection string valid
- [ ] Qdrant connection string valid
- [ ] API base URL configured correctly
- [ ] Frontend base URL configured correctly
- [ ] CORS settings appropriate for environment
- [ ] Secret keys are strong and unique
- [ ] SSL/TLS certificates configured (production)

---

## 🔧 Folder Structure Validation

### Required Directories
- [ ] `backend/` exists with application code
- [ ] `frontend/` exists with React/Vue code
- [ ] `scripts/` exists with setup and utility scripts
- [ ] `tests/` exists with test suites
- [ ] `deployments/` exists with deployment configs
- [ ] `docs/` exists with documentation
- [ ] `services/` exists with service definitions
- [ ] `infra/` exists with infrastructure configs

### Backend Structure
- [ ] `backend/app/` exists
- [ ] `backend/app/main.py` exists (FastAPI app)
- [ ] `backend/models/` exists for database models
- [ ] `backend/routers/` exists for API routes
- [ ] `backend/schemas/` exists for Pydantic models
- [ ] `backend/services/` exists for business logic
- [ ] `backend/tests/` exists for backend tests
- [ ] `backend/requirements.txt` or `pyproject.toml` exists

### Frontend Structure
- [ ] `frontend/package.json` exists
- [ ] `frontend/src/` exists with source code
- [ ] `frontend/public/` exists for static assets
- [ ] `frontend/tests/` exists for frontend tests
- [ ] `frontend/.env.example` exists
- [ ] Build configuration (Vite/Webpack) configured

### Test Structure
- [ ] `tests/integration/` exists for integration tests
- [ ] `tests/unit/` exists for unit tests
- [ ] `tests/e2e/` exists for end-to-end tests
- [ ] `tests/fixtures/` exists for test data
- [ ] `conftest.py` exists (pytest config)

---

## 🚀 Docker Services Validation

### Service Startup
- [ ] All services start without errors: `docker-compose up -d`
- [ ] No port conflicts on startup
- [ ] Services reach healthy state within timeout (120s)
- [ ] No restart loops detected in logs

### PostgreSQL
- [ ] Container running: `docker-compose ps | grep postgres`
- [ ] Port 5432 listening: `nc -z localhost 5432`
- [ ] Can connect: `docker-compose exec postgres pg_isready`
- [ ] Database initialized
- [ ] Required extensions installed (uuid-ossp, pgcrypto)
- [ ] Migrations applied successfully
- [ ] Test data loaded (if applicable)

### Redis
- [ ] Container running
- [ ] Port 6379 listening: `nc -z localhost 6379`
- [ ] Can connect: `docker-compose exec redis redis-cli ping`
- [ ] Returns PONG
- [ ] Can SET/GET values
- [ ] Persistence configured (if needed)

### Qdrant
- [ ] Container running
- [ ] Port 6333 listening: `nc -z localhost 6333`
- [ ] Health check passes: `curl http://localhost:6333/health`
- [ ] API responding to requests
- [ ] Collections can be created/queried

### Backend API
- [ ] Container running: `docker-compose ps | grep backend`
- [ ] Port 8000 listening: `nc -z localhost 8000`
- [ ] Health endpoint responds: `curl http://localhost:8000/health`
- [ ] Returns 200 status code
- [ ] Health response includes all services
- [ ] API documentation accessible: `curl http://localhost:8000/docs`
- [ ] OpenAPI schema valid
- [ ] Can execute sample requests

### Frontend
- [ ] Container running: `docker-compose ps | grep frontend`
- [ ] Port 3000 listening: `nc -z localhost 3000`
- [ ] Index page loads: `curl http://localhost:3000`
- [ ] Assets loading correctly
- [ ] No 404 errors for assets
- [ ] Can make API calls to backend
- [ ] WebSocket connections working (if applicable)

---

## 🔌 Port Availability

All required ports must be available:

- [ ] 3000 - Frontend (React/Vue)
- [ ] 5173 - Vite dev server
- [ ] 5432 - PostgreSQL
- [ ] 6379 - Redis
- [ ] 6333 - Qdrant
- [ ] 8000 - Backend API
- [ ] 8080 - Alternative backend port (if needed)

Check with: `netstat -tuln | grep LISTEN` or `lsof -i -P -n`

---

## 🧪 Integration Testing

### Database Integration
- [ ] Can create test database: `pytest tests/integration/test_database.py`
- [ ] Database connection tests pass
- [ ] Migration tests pass
- [ ] CRUD operations work
- [ ] Transaction handling works
- [ ] Connection pooling works
- [ ] Query performance acceptable

### Health Check Integration
- [ ] Health endpoint tests pass: `pytest tests/integration/test_health.py`
- [ ] Returns all required fields
- [ ] All services show healthy status
- [ ] Response time < 1000ms
- [ ] Consistent response structure

### API Integration
- [ ] API tests pass: `pytest tests/integration/test_api.py`
- [ ] CORS headers present
- [ ] Authentication works
- [ ] Authorization works
- [ ] Error handling correct
- [ ] Response formats valid

### Redis Integration
- [ ] Redis connection tests pass
- [ ] Can SET/GET values
- [ ] Cache invalidation works
- [ ] Session storage works (if used)
- [ ] Rate limiting works (if used)

### Qdrant Integration
- [ ] Vector database tests pass
- [ ] Can create collections
- [ ] Can insert vectors
- [ ] Can query vectors
- [ ] Semantic search works
- [ ] Filters work correctly

---

## 🔐 Security Validation

### Secrets Management
- [ ] All secrets loaded from environment
- [ ] No secrets in version control
- [ ] No secrets in logs
- [ ] Secret rotation mechanism in place
- [ ] JWT secrets are strong (>32 characters)
- [ ] API keys are complex and unique
- [ ] Database passwords are strong

### Access Control
- [ ] Authentication enforced on protected endpoints
- [ ] Authorization checks implemented
- [ ] CORS properly configured (not `*` in production)
- [ ] CSRF protection enabled
- [ ] Rate limiting implemented
- [ ] Input validation on all endpoints

### Database Security
- [ ] Database runs in restricted network
- [ ] No public internet access
- [ ] SSL/TLS used for database connections (production)
- [ ] Database user has minimal required privileges
- [ ] Backups encrypted
- [ ] Sensitive columns encrypted (if needed)

### API Security
- [ ] HTTPS enforced in production
- [ ] Security headers set:
  - `Content-Security-Policy`
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Strict-Transport-Security` (HTTPS only)
- [ ] SQL injection prevention (parameterized queries)
- [ ] XSS protection (output encoding)
- [ ] Dependency vulnerabilities scanned

### Container Security
- [ ] Base images from trusted registries
- [ ] Non-root user in containers
- [ ] Read-only filesystems where possible
- [ ] No privileged containers
- [ ] Resource limits enforced
- [ ] Network policies configured

---

## 📊 Performance Validation

### Response Times
- [ ] API endpoints respond < 500ms
- [ ] Health check < 100ms
- [ ] Database queries < 1000ms
- [ ] Frontend pages load < 3s
- [ ] Static assets load < 1s

### Resource Usage
- [ ] CPU usage < 50% under normal load
- [ ] Memory usage < 80% of available
- [ ] Disk I/O not saturated
- [ ] No memory leaks detected
- [ ] Connection pool not exhausted

### Database Performance
- [ ] Query plans optimized
- [ ] Indexes created on foreign keys
- [ ] No N+1 queries
- [ ] Pagination implemented
- [ ] Bulk operations optimized

### Frontend Performance
- [ ] Bundle size < 500KB
- [ ] First Contentful Paint < 2s
- [ ] Time to Interactive < 3s
- [ ] Lighthouse score > 80
- [ ] Core Web Vitals pass

---

## 📝 Logging Validation

### Logging Configuration
- [ ] Log level set appropriately
- [ ] Logs written to files
- [ ] Log rotation configured
- [ ] Logs are searchable/structured
- [ ] No sensitive data in logs
- [ ] Timestamps in all log entries

### Log Aggregation
- [ ] Logs collected centrally (if applicable)
- [ ] Can search logs by service
- [ ] Can filter logs by level
- [ ] Error logs identified
- [ ] Access logs recorded

---

## 🔄 Deployment Readiness

### Pre-Deployment
- [ ] All tests passing locally
- [ ] All linting/formatting checks pass
- [ ] Build succeeds without warnings
- [ ] No uncommitted changes
- [ ] Git history clean and clear
- [ ] README updated with current info
- [ ] CHANGELOG updated

### Staging Deployment
- [ ] Can deploy to staging environment
- [ ] All services healthy after deployment
- [ ] Health checks pass in staging
- [ ] Smoke tests pass in staging
- [ ] Performance metrics acceptable
- [ ] No errors in staging logs

### Production Deployment
- [ ] Backup taken before deployment
- [ ] Rollback plan documented
- [ ] Deployment window scheduled
- [ ] On-call support available
- [ ] Monitoring alerts configured
- [ ] Deployment checklist reviewed
- [ ] Approval obtained

---

## ✅ Post-Deployment Validation

### Service Health
- [ ] All services running
- [ ] No error rates above threshold
- [ ] Response times normal
- [ ] Database healthy
- [ ] Caches working
- [ ] Queues processing

### Monitoring
- [ ] Monitoring active
- [ ] Alerts configured
- [ ] Dashboard showing healthy status
- [ ] No critical alerts
- [ ] Logs ingesting correctly

### User Functionality
- [ ] Users can login
- [ ] Users can perform key operations
- [ ] Data persisting correctly
- [ ] Search/query working
- [ ] Export/import working (if applicable)

---

## 📞 Quick Validation Commands

```bash
# Check all services running
docker-compose ps

# Test PostgreSQL
docker-compose exec postgres pg_isready

# Test Redis
docker-compose exec redis redis-cli ping

# Test Qdrant
curl http://localhost:6333/health

# Test Backend health
curl http://localhost:8000/health

# Check Frontend
curl http://localhost:3000

# Run integration tests
pytest tests/integration/ -v

# Run all tests
pytest tests/ -v

# Check logs
docker-compose logs -f

# Validate docker-compose.yml
docker-compose config

# Stop all services
docker-compose down

# Stop and remove volumes
docker-compose down -v
```

---

## 🚨 Troubleshooting

### Services won't start
- Check `.env` file exists and is valid
- Run: `docker-compose config`
- Check ports not in use: `netstat -tuln`
- Check disk space: `df -h`

### Database connection fails
- Verify DATABASE_URL in `.env`
- Check PostgreSQL container: `docker-compose ps postgres`
- Check logs: `docker-compose logs postgres`

### Tests failing
- Ensure all services running
- Check test .env configured
- Run with verbose: `pytest -vv`
- Check database migrations: `alembic current`

### Performance issues
- Monitor resources: `docker stats`
- Check database queries: Enable slow query log
- Check API response times: Review server logs

---

**Ready for deployment? Run:** `./scripts/validate-setup.sh` and `./scripts/test-docker-services.sh`
