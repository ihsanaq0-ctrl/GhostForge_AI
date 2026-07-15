# GhostForge AI - Deployment Readiness Guide

**Last Updated:** 2024
**Purpose:** Ensure GhostForge AI is ready for staging and production deployment
**Audience:** DevOps Engineers, Project Managers, Deployment Teams

---

## 📋 Table of Contents

1. [Pre-Deployment Checklist](#pre-deployment-checklist)
2. [Staging Deployment Checklist](#staging-deployment-checklist)
3. [Production Deployment Checklist](#production-deployment-checklist)
4. [Post-Deployment Validation](#post-deployment-validation)
5. [Rollback Procedures](#rollback-procedures)
6. [Deployment Troubleshooting](#deployment-troubleshooting)

---

## 🔧 Pre-Deployment Checklist

### Code Quality & Testing
- [ ] All tests passing locally: `npm test && pytest tests/`
- [ ] Code coverage > 80%: `pytest --cov=backend tests/`
- [ ] No linting errors: `npm run lint && black --check backend/`
- [ ] TypeScript/type checking passes: `npm run type-check`
- [ ] Security audit clean: `npm audit` and `pip audit`
- [ ] No known vulnerabilities in dependencies
- [ ] SAST scan completed and approved (if applicable)
- [ ] Dependency licenses reviewed and approved

### Documentation
- [ ] README updated with latest instructions
- [ ] API documentation generated and current
- [ ] Database schema documented
- [ ] Architecture diagrams up-to-date
- [ ] Deployment instructions clear and tested
- [ ] Runbook for common issues prepared
- [ ] Change log updated
- [ ] Known issues documented

### Code Review & Approval
- [ ] Code reviewed by at least 2 developers
- [ ] Security review completed
- [ ] Architecture review completed (if major changes)
- [ ] Database migration review completed
- [ ] PR/MR approved and merged
- [ ] No blocking comments remaining
- [ ] All requested changes addressed

### Environment Configuration
- [ ] Production `.env` configured and secured
- [ ] All secrets stored in secrets manager
- [ ] Database credentials rotated
- [ ] API keys renewed
- [ ] SSL/TLS certificates valid
- [ ] SSL/TLS certificates expire > 30 days out
- [ ] CORS configuration appropriate
- [ ] CSRF tokens configured
- [ ] Rate limiting configured
- [ ] Log levels appropriate

### Infrastructure Preparation
- [ ] Target environment accessible
- [ ] Deployment credentials obtained
- [ ] DNS records prepared (if domain change)
- [ ] Load balancer configured (if applicable)
- [ ] CDN configured (if applicable)
- [ ] Backup system tested and working
- [ ] Monitoring and alerting configured
- [ ] Log aggregation configured
- [ ] Incident response plan ready

### Database
- [ ] Migration scripts tested locally
- [ ] Migration scripts tested in staging
- [ ] Rollback procedure tested
- [ ] Data backup created and verified
- [ ] Estimated downtime calculated
- [ ] Connection pool settings optimized
- [ ] Query performance verified
- [ ] Indexes created
- [ ] Stored procedures reviewed (if used)

### Build & Artifacts
- [ ] Docker images built: `docker build .`
- [ ] Docker images scanned for vulnerabilities
- [ ] Container registry credentials configured
- [ ] Images tagged with version
- [ ] Images pushed to registry
- [ ] Image signatures verified (if using signing)
- [ ] Docker Compose file updated
- [ ] Docker Compose production file reviewed

---

## 🎯 Staging Deployment Checklist

### Pre-Staging Deployment
- [ ] Deployment window scheduled
- [ ] Stakeholders notified
- [ ] On-call support confirmed available
- [ ] Backup of current staging state taken
- [ ] Rollback plan documented and rehearsed
- [ ] Monitoring dashboards prepared
- [ ] Log queries prepared
- [ ] Communication channels established

### Deployment Steps
- [ ] Verify deployment tool access (Kubernetes, Docker Compose, etc.)
- [ ] Pull latest code: `git pull origin staging`
- [ ] Build artifacts: `docker-compose -f docker-compose.prod.yml build`
- [ ] Tag images appropriately
- [ ] Push images to registry
- [ ] Update deployment manifests (if Kubernetes)
- [ ] Run pre-deployment checks: `./scripts/validate-setup.sh`
- [ ] Deploy to staging: `docker-compose -f docker-compose.prod.yml up -d`
- [ ] Monitor deployment progress
- [ ] Check service health: `./scripts/test-docker-services.sh`

### Post-Staging Deployment
- [ ] All services healthy and running
- [ ] No services in crash loop
- [ ] Health endpoints returning 200
- [ ] Database migrations completed successfully
- [ ] No database errors in logs
- [ ] No connection errors in logs
- [ ] Redis cache working
- [ ] Qdrant vector DB working
- [ ] File permissions correct
- [ ] Logs flowing correctly

### Staging Validation
- [ ] Run integration tests against staging: `pytest tests/integration/`
- [ ] Run smoke tests
- [ ] Test critical user flows manually
- [ ] Load testing if applicable
- [ ] Security validation (OWASP)
- [ ] Performance benchmarks acceptable
- [ ] API endpoints responding correctly
- [ ] Frontend loads and functions correctly
- [ ] Authentication/Authorization working
- [ ] Error handling functioning
- [ ] Rate limiting working
- [ ] Logging working

### Staging Monitoring (24-48 hours)
- [ ] No critical errors in logs
- [ ] Error rate < 1%
- [ ] Response times acceptable (< 500ms p95)
- [ ] CPU usage stable
- [ ] Memory usage stable
- [ ] Disk space not growing unexpectedly
- [ ] Database query performance acceptable
- [ ] Cache hit rate acceptable
- [ ] No memory leaks detected
- [ ] Network connectivity stable

### Staging Sign-Off
- [ ] QA sign-off obtained
- [ ] Product owner sign-off obtained
- [ ] Security team sign-off obtained (if required)
- [ ] Performance acceptable
- [ ] All tests passing
- [ ] Ready for production deployment

---

## 🚀 Production Deployment Checklist

### Pre-Production Deployment (24 hours before)
- [ ] Final code review completed
- [ ] All stakeholders briefed
- [ ] Deployment plan reviewed and approved
- [ ] Rollback plan reviewed and tested
- [ ] On-call schedule confirmed
- [ ] Status page prepared (if applicable)
- [ ] Communication templates prepared
- [ ] Customer communication scheduled (if needed)
- [ ] Monitoring alert thresholds verified
- [ ] Production credentials verified and secured

### Production Deployment Day
- [ ] Deployment window confirmed with all stakeholders
- [ ] War room/chat channel established
- [ ] Monitoring dashboards open and visible
- [ ] Logs aggregation confirmed working
- [ ] Backup systems confirmed working
- [ ] Database backup created and verified
- [ ] Current state documented (versions, commits, etc.)
- [ ] No critical issues in production logs (baseline)
- [ ] No high CPU/memory usage (baseline)
- [ ] Network latency normal (baseline)

### Production Deployment Execution
1. **Pre-deployment verification:**
   - [ ] Verify access to production environment
   - [ ] Verify kubectl/Docker access (as applicable)
   - [ ] Verify database access
   - [ ] Verify log aggregation access

2. **Database migrations (if any):**
   - [ ] Run backward-compatible migrations first
   - [ ] Verify migrations completed successfully
   - [ ] Verify no data loss
   - [ ] Confirm database health

3. **Code deployment:**
   - [ ] Deploy new backend version: `docker-compose -f docker-compose.prod.yml up -d backend`
   - [ ] Deploy new frontend version: `docker-compose -f docker-compose.prod.yml up -d frontend`
   - [ ] Monitor deployment progress
   - [ ] Check service health status

4. **Post-deployment verification:**
   - [ ] Run: `./scripts/validate-setup.sh`
   - [ ] Run: `./scripts/test-docker-services.sh`
   - [ ] Verify all services healthy
   - [ ] Check health endpoints: `curl https://api.example.com/health`
   - [ ] Check frontend loads: `curl https://example.com`
   - [ ] Verify no errors in logs (first 5 minutes)
   - [ ] Monitor error rate (should be normal or lower)
   - [ ] Monitor response times (should be normal)
   - [ ] Monitor resource usage (CPU, memory, disk)

5. **Functional validation:**
   - [ ] Can log in to application
   - [ ] Can perform core operations
   - [ ] Data loads correctly
   - [ ] Search functionality working
   - [ ] API endpoints responding
   - [ ] WebSockets working (if applicable)
   - [ ] File uploads working (if applicable)
   - [ ] Third-party integrations working (if any)

### Post-Production Deployment (First Hour)
- [ ] Error rate normal: < 1%
- [ ] Response times normal: p95 < 500ms
- [ ] CPU usage normal: < 70%
- [ ] Memory usage normal: < 80%
- [ ] Disk usage normal: not growing rapidly
- [ ] No critical errors in logs
- [ ] No connection timeouts
- [ ] No database deadlocks
- [ ] Cache working correctly
- [ ] Queue processing (if applicable)
- [ ] Background jobs running (if applicable)

### Monitoring (First 24 Hours)
- [ ] Hourly check of error rates
- [ ] Hourly check of response times
- [ ] Daily check of resource usage
- [ ] Daily check of database performance
- [ ] Verify user reports of any issues
- [ ] Analyze any anomalies in logs
- [ ] Check for any performance degradation
- [ ] Verify backups created successfully
- [ ] Document any issues for post-mortem

---

## ✅ Post-Deployment Validation

### Immediate Post-Deployment (After 1 hour)
```bash
# Check all services
docker-compose ps

# Check health endpoints
curl https://api.example.com/health
curl https://example.com

# Check logs
docker-compose logs --tail=100 backend
docker-compose logs --tail=100 frontend

# Check database
docker-compose exec postgres pg_isready

# Check redis
docker-compose exec redis redis-cli ping
```

### Health Checks (Every 30 minutes for 2 hours)
- [ ] All services running
- [ ] Health endpoints returning 200
- [ ] Error rates normal
- [ ] Response times acceptable
- [ ] No database connection errors
- [ ] No Redis connection errors
- [ ] No failed background jobs (if applicable)

### Performance Validation (First 24 hours)
- [ ] Response times stable
- [ ] Error rates stable
- [ ] Resource usage stable
- [ ] Database performance stable
- [ ] Cache hit rates acceptable
- [ ] No memory leaks
- [ ] No connection pool exhaustion

### Functionality Validation (After 24 hours)
- [ ] Run integration test suite
- [ ] Run smoke test suite
- [ ] Test critical user journeys
- [ ] Verify all features working
- [ ] Check data integrity

### Production Sign-Off (After 24-48 hours)
- [ ] Product owner approves
- [ ] QA approves
- [ ] All metrics nominal
- [ ] No critical issues
- [ ] Ready for normal operations

---

## 🔄 Rollback Procedures

### Quick Rollback (Immediate issues)
If deployment introduces critical issues, use quick rollback:

```bash
# Stop new services
docker-compose down

# Deploy previous version
git checkout previous-commit
docker-compose -f docker-compose.prod.yml build
docker-compose -f docker-compose.prod.yml up -d

# Verify rollback
./scripts/test-docker-services.sh
```

### Database Rollback (if migrations failed)
```bash
# Verify database backup exists
ls -lh backups/

# Restore from backup
docker-compose exec postgres psql -U postgres < backups/database_backup.sql

# Verify database
docker-compose exec postgres pg_isready
```

### Staged Rollback (issues after 1 hour+)
```bash
# Backend only
docker-compose -f docker-compose.prod.yml up -d backend --force-recreate

# Frontend only
docker-compose -f docker-compose.prod.yml up -d frontend --force-recreate

# Full rollback to previous release
git checkout tags/v1.2.3
docker-compose -f docker-compose.prod.yml up -d --build
```

### Verification After Rollback
- [ ] All services healthy
- [ ] Health endpoints responding
- [ ] No errors in logs
- [ ] Database accessible
- [ ] Users can login
- [ ] Core functionality working
- [ ] Previous version stable

### Rollback Communication
- [ ] Notify all stakeholders
- [ ] Update status page (if applicable)
- [ ] Post-mortem scheduled
- [ ] Root cause analysis performed
- [ ] Lessons learned documented

---

## 🛠️ Deployment Troubleshooting

### Services Won't Start
```bash
# Check docker-compose syntax
docker-compose config

# Check logs
docker-compose logs

# Verify environment variables
cat .env | grep -E 'DATABASE|REDIS|QDRANT'

# Verify ports available
netstat -tuln | grep -E '3000|5432|6379|6333|8000'

# Retry with verbose output
docker-compose -f docker-compose.prod.yml up --verbose
```

### Database Connection Errors
```bash
# Check PostgreSQL is running
docker-compose ps postgres

# Test connection
docker-compose exec postgres pg_isready -U postgres

# Check logs
docker-compose logs postgres

# Verify DATABASE_URL
echo $DATABASE_URL

# Try manual connection
psql "$DATABASE_URL"
```

### High Error Rate After Deployment
```bash
# Check recent logs
docker-compose logs --since 5m backend

# Check for memory issues
docker stats

# Check database performance
docker-compose exec postgres psql -U postgres -c "SELECT * FROM pg_stat_statements LIMIT 10;"

# Consider rollback
```

### Performance Degradation
```bash
# Check resource usage
docker stats

# Check database query performance
docker-compose logs backend | grep "slow query"

# Check API response times
curl -w "@curl_timing.txt" https://api.example.com/health

# Check cache hit rates (if applicable)
redis-cli info stats
```

### Certificate Issues
```bash
# Check certificate expiration
openssl x509 -in /path/to/cert.pem -noout -dates

# Verify certificate validity
openssl verify /path/to/cert.pem

# Check HTTPS endpoint
curl -v https://api.example.com/health
```

---

## 📞 Support & Escalation

### During Deployment
- **Level 1 Issue:** Try automatic fix, monitor closely
- **Level 2 Issue:** Notify team lead, consider rollback
- **Level 3 Issue:** Escalate to deployment lead, execute rollback immediately

### Critical Issues
- Immediate rollback triggered by: data loss, security breach, complete service unavailability
- Notify: CTO, Tech Lead, Product Manager
- Post-mortem within 24 hours

### Communication
- Slack: #deployments
- War Room: [Video conference link]
- Status Page: https://status.example.com

---

## 📚 Additional Resources

- [Infrastructure Guide](./docs/infrastructure.md)
- [Docker Guide](./README_DOCKER.md)
- [API Documentation](./docs/api.md)
- [Database Guide](./docs/database.md)
- [Monitoring Guide](./docs/monitoring.md)

---

**Last reviewed:** 2024
**Next review date:** Quarterly or after major deployment

**For questions, contact:** devops@example.com
