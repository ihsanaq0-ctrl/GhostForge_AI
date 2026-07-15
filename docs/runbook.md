# GhostForge AI — Production Runbook

> **Purpose:** Operational procedures for running GhostForge AI in production.

---

## 1. Architecture Overview

```
                         Internet
                            |
                       [Ingress (K8s) / Nginx (Docker)]
                        /           \
               [Frontend]        [Backend (x3 replicas)]
                  :3000              :8000
                  |                    |
              [Static Files]    [Tool Registry]
                                [Agent Registry]
                                [Orchestrator]
                     |            |           |
                 [PostgreSQL]  [Redis]    [Qdrant]
```

---

## 2. Startup Sequence

### Docker Compose
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

Order is automatic via `depends_on`:
1. PostgreSQL → Redis → Qdrant (databases)
2. Backend (waits for all databases via healthchecks)
3. Frontend (waits for backend)

### Verify Startup
```bash
# Health check (returns JSON with per-component status)
curl http://localhost:8000/health

# Expected: {"status": "healthy", "healthy_components": <total>, "total_components": <total>}
# If status is "degraded", check which components failed in the response.
```

---

## 3. Common Failures & Fixes

### Backend won't start — "SECRET_KEY not configured"
- Set a strong SECRET_KEY (min 32 chars) in your `.env` file
- Generate one: `python3 -c "import secrets; print(secrets.token_hex(32))"`

### PostgreSQL connection refused
```bash
# Check if postgres is running
docker compose ps postgres

# Check logs
docker compose logs postgres

# Common cause: volume permissions. Fix:
docker compose down -v  # WARNING: deletes data!
docker compose up -d
```

### Qdrant connection failed
- Verify Qdrant is running: `curl http://localhost:6333/health`
- Check resource limits: Qdrant needs at least 2GB RAM
- If OOM-killed, increase memory limit in `docker-compose.prod.yml`

### Redis not responding
```bash
docker compose exec redis redis-cli ping
# Should return: PONG
```

### Agent reports unhealthy
- Check the agent heartbeat in the `/health` endpoint
- Agents auto-recover (heartbeat loop runs every 30s)
- If stuck in ERROR, restart the backend

### Token issues — "Token has been revoked"
- User was logged out or session expired
- Have them re-login to get a new token

---

## 4. Backup & Restore

### Automated Backups
Backups are in `scripts/backup-all.sh`. Run manually or via cron:
```bash
# Full backup (database + volumes)
bash scripts/backup-all.sh

# Database-only backup
docker compose exec -T postgres pg_dump -U ghostforge ghostforge > backup_$(date +%Y%m%d).sql
```

### Restore
```bash
# Stop the stack (keep volumes)
docker compose down

# Restore database
docker compose up -d postgres
sleep 5
cat backup_20260714.sql | docker compose exec -T postgres psql -U ghostforge -d ghostforge

# Start everything
docker compose up -d
```

### Backup Schedule (recommended)
| Data | Frequency | Retention |
|------|-----------|-----------|
| PostgreSQL | Daily | 30 days |
| Qdrant vectors | Weekly | 90 days |
| Config (.env) | On change | Git + vault |

---

## 5. Scaling Guidelines

| Component | Scale | Notes |
|-----------|-------|-------|
| Backend | 3-10 replicas | Stateless, scales horizontally. HPA at 70% CPU |
| Frontend | 2-6 replicas | Stateless, scales horizontally. HPA at 70% CPU |
| PostgreSQL | 1 primary + read replicas | Requires application-level read/write splitting |
| Redis | 1 primary + replicas | Cache-only, can tolerate data loss |
| Qdrant | 1 node per collection | Needs 2-4 CPU, 4-8GB RAM |

### Resource Estimates
| Users | Backend RAM | PostgreSQL | Qdrant |
|-------|------------|------------|--------|
| 10 | 1 GB | 2 GB | 2 GB |
| 100 | 2 GB | 4 GB | 4 GB |
| 1000 | 8 GB | 16 GB | 16 GB |

---

## 6. Monitoring

### Prometheus Metrics
Available at `http://localhost:8000/metrics` (Prometheus text format).

Key metrics:
- `ghostforge_http_requests_total` — per-status-code request count
- `ghostforge_http_latency_ms` — p95/avg latency
- `ghostforge_http_errors_total` — 5xx errors
- `ghostforge_tool_executions_total` — per-tool execution count
- `ghostforge_agent_tasks_total` — per-agent task count
- `ghostforge_uptime_seconds` — application uptime

### Grafana
Pre-configured dashboards in `infra/monitoring-docker-compose.yml`.
Default login: `admin / admin` (change immediately in production).

### Logs
```bash
# All services
docker compose logs -f

# Specific service
docker compose logs -f backend
docker compose logs -f frontend

# Tail last 100 lines
docker compose logs --tail=100 backend
```

---

## 7. Incident Response

### Severity Levels
| Level | Definition | Response Time |
|-------|-----------|---------------|
| SEV1 | Platform down / data loss | 15 min |
| SEV2 | Feature degraded | 1 hour |
| SEV3 | Minor issue | 24 hours |

### Response Steps

**SEV1 — Platform Unreachable**
1. Check if the process is running: `docker compose ps`
2. Check logs: `docker compose logs backend --tail=50`
3. Restart: `docker compose restart backend`
4. If still down, rollback to last known-good version

**SEV1 — Data Loss**
1. Stop the stack: `docker compose down`
2. Restore from latest backup (see Section 4)
3. Verify data integrity
4. Root cause analysis

**SEV2 — High Latency**
1. Check resource usage: `docker stats`
2. Check if hitting rate limits
3. Scale backend replicas: `docker compose up -d --scale backend=5`
4. Check for slow queries in PostgreSQL logs

**SEV3 — Single Agent Error**
1. Check `/health` endpoint for component status
2. Restart is usually not needed — agent heartbeat auto-recovers
3. If stuck, restart backend

---

## 8. Rollback Procedure

### Docker Compose Rollback
```bash
# Stop current version
docker compose down

# Revert to previous image tag
export BACKEND_IMAGE_TAG=ghcr.io/ghostforge/ghostforge-backend:previous-version
export FRONTEND_IMAGE_TAG=ghcr.io/ghostforge/ghostforge-frontend:previous-version

# Start old version
docker compose -f docker-compose.prod.yml up -d
```

### Database Rollback
```bash
# Revert to migration before the faulty one
docker compose exec -T backend alembic downgrade -1

# Or restore from backup
docker compose down
docker compose up -d postgres
cat backup_before_migration.sql | docker compose exec -T postgres psql -U ghostforge -d ghostforge
docker compose up -d
```

---

## 9. Security

### Credential Rotation
| Secret | Rotation | Where to Update |
|--------|----------|----------------|
| SECRET_KEY | Every 90 days | .env → restart backend |
| PostgreSQL password | Every 90 days | .env + K8s secret → restart |
| API keys (Wazuh, MISP, etc.) | Per provider policy | .env → restart backend |
| TLS certificates | Annual | K8s secret / nginx config |

### Firewall Rules
| Source | Destination | Port | Purpose |
|--------|-------------|------|---------|
| Internet | Frontend | 443 | HTTPS |
| Internet | Backend API | 443 | API (via ingress) |
| Backend | PostgreSQL | 5432 | Database |
| Backend | Redis | 6379 | Cache |
| Backend | Qdrant | 6333, 6334 | Vector DB |
| Backend | External APIs | 443 | Integrations |

### Security Contacts
- **Security team:** security@ghostforge.ai
- **Incident response:** incidents@ghostforge.ai

---

## 10. Deployment Checklist

Before each production deployment:

- [ ] Backend CI passes (lint, test, security scan)
- [ ] Frontend CI passes (lint, build, audit)
- [ ] Changelog updated
- [ ] Database migrations tested against staging
- [ ] Smoke tests pass on staging
- [ ] SECRET_KEY rotated (if due)
- [ ] Backup taken before deployment
- [ ] Monitoring dashboards checked
- [ ] Rollback plan confirmed
