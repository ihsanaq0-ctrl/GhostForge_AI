# GhostForge AI - Complete Infrastructure Setup Guide

## Table of Contents
1. [Prerequisites](#prerequisites)
2. [Quick Start](#quick-start)
3. [Component Setup](#component-setup)
4. [Verification](#verification)
5. [Production Configuration](#production-configuration)
6. [Troubleshooting](#troubleshooting)

## Prerequisites

### System Requirements
- Docker & Docker Compose (latest version)
- Linux/macOS (Windows requires WSL2)
- Minimum 4GB RAM
- 20GB disk space
- Bash shell

### Required Tools
```bash
# Check prerequisites
which docker docker-compose curl jq postgresql-client redis-tools

# Verify versions
docker --version
docker-compose --version
curl --version
```

## Quick Start

### 1. Initialize Infrastructure

```bash
# Navigate to infra directory
cd infra

# Verify setup
./scripts-verify-setup.sh

# Start all services
docker-compose up -d

# Wait for services
sleep 10

# Check health
./scripts-health-check.sh
```

### 2. Initialize Databases

```bash
# Initialize PostgreSQL
psql -h localhost -U postgres < database-postgres-init-db.sql
psql -h localhost -U postgres < database-postgres-schema-init.sql

# Run migrations
./scripts-migrate-db.sh

# Seed database
./scripts-seed-db.sh
```

### 3. Initialize Qdrant

```bash
# Initialize Qdrant collections
./qdrant-init-qdrant.sh http://localhost:6333 your-api-key
```

### 4. Initialize Redis

```bash
# Initialize Redis
./redis-init-redis.sh 6379
```

### 5. Start Monitoring

```bash
# Start monitoring stack
docker-compose -f monitoring-docker-compose.yml up -d

# Access Grafana
# URL: http://localhost:3000
# Credentials: admin/admin
```

## Component Setup

### PostgreSQL Setup

**Configuration:**
```bash
# Edit docker-compose.yml
# Set POSTGRES_PASSWORD, POSTGRES_DB

# Start PostgreSQL
docker-compose up -d postgres

# Wait for startup
pg_isready -h localhost -p 5432

# Initialize
psql -h localhost -U postgres < database-postgres-init-db.sql
```

**Verify:**
```bash
# Connect to database
psql -h localhost -U postgres postgres

# List tables
\dt auth.users

# Check schemas
\dn
```

**Backup:**
```bash
# Create backup
./database-postgres-backup.sh postgres ./backups

# Restore from backup
./database-postgres-restore.sh ./backups/backup_postgres_*.sql.gz
```

### Redis Setup

**Configuration:**
```bash
# Start Redis with config
docker-compose up -d redis

# Verify connection
redis-cli -p 6379 PING

# Initialize
./redis-init-redis.sh 6379
```

**Verify:**
```bash
# Check status
redis-cli -p 6379 INFO server

# Check memory
redis-cli -p 6379 INFO memory

# Test operations
redis-cli -p 6379 SET test-key "test-value"
redis-cli -p 6379 GET test-key
```

**Configuration:**
```bash
# Apply config changes
redis-cli CONFIG SET maxmemory 512mb
redis-cli CONFIG SET maxmemory-policy allkeys-lru

# Persist config
redis-cli CONFIG REWRITE
```

### Qdrant Setup

**Configuration:**
```bash
# Start Qdrant
docker-compose up -d qdrant

# Verify connection
curl http://localhost:6333/health

# Initialize collections
./qdrant-init-qdrant.sh http://localhost:6333 qdrant-api-key-change-me
```

**Verify:**
```bash
# List collections
curl -H "api-key: qdrant-api-key-change-me" \
  http://localhost:6333/collections

# Check collection info
curl -H "api-key: qdrant-api-key-change-me" \
  http://localhost:6333/collections/conversation_embeddings
```

### Monitoring Setup

**Start Monitoring:**
```bash
# Start stack
docker-compose -f monitoring-docker-compose.yml up -d

# Verify services
docker ps | grep -E "prometheus|grafana|alertmanager"
```

**Access Services:**
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin/admin)
- AlertManager: http://localhost:9093

**Configure Datasources:**
1. Log into Grafana
2. Go to Configuration → Data Sources
3. Add Prometheus: http://prometheus:9090
4. Save and test

## Verification

### Complete Health Check
```bash
# Run comprehensive health check
./scripts-health-check.sh --verbose

# Expected output:
# ✓ PostgreSQL is accessible
# ✓ Redis is accessible
# ✓ Qdrant is accessible
# ✓ Docker is accessible
# All checks passed!
```

### Verify Setup
```bash
# Verify infrastructure setup
./scripts-verify-setup.sh

# Expected output:
# ✓ All verification checks passed!
```

### Verify Services

```bash
# PostgreSQL
psql -h localhost -U postgres -c "SELECT 1"

# Redis
redis-cli PING

# Qdrant
curl -s http://localhost:6333/health | jq .

# Prometheus
curl -s http://localhost:9090/api/v1/targets | jq .

# Grafana
curl -s http://localhost:3000/api/health | jq .
```

## Production Configuration

### Security Hardening

**PostgreSQL:**
```bash
# Change admin password
psql -h localhost -U postgres -c "ALTER USER postgres PASSWORD 'strong-password';"

# Enable SSL
# Edit postgresql.conf: ssl = on

# Create restricted user
psql -h localhost -U postgres <<EOF
CREATE USER app_user WITH PASSWORD 'strong-password';
GRANT CONNECT ON DATABASE postgres TO app_user;
GRANT USAGE ON SCHEMA public TO app_user;
EOF
```

**Redis:**
```bash
# Set strong password
redis-cli CONFIG SET requirepass 'strong-password'

# Save config
redis-cli CONFIG REWRITE

# Disable dangerous commands
redis-cli CONFIG SET rename-command FLUSHDB ""
redis-cli CONFIG SET rename-command FLUSHALL ""
```

**Qdrant:**
```bash
# Change API key
# Edit qdrant-config.yaml: api_key: "strong-key"

# Enable TLS
# Add to qdrant-config.yaml:
# tls:
#   enabled: true
#   cert_path: "/etc/qdrant/certs/server.crt"
#   key_path: "/etc/qdrant/certs/server.key"
```

### Resource Limits

**PostgreSQL:**
```yaml
# docker-compose.yml
services:
  postgres:
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
```

**Redis:**
```yaml
services:
  redis:
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 512M
```

### Networking

```yaml
# Create custom network
networks:
  ghostforge:
    driver: bridge
    ipam:
      config:
        - subnet: 172.20.0.0/16

# Use in services
services:
  postgres:
    networks:
      - ghostforge
```

### Backups

**Automated Backups:**
```bash
# Create backup script
cat > backup-cron.sh << 'EOF'
#!/bin/bash
cd /path/to/infra
./scripts-backup-all.sh ./backups
EOF

# Add to crontab (daily at 2 AM)
crontab -e
# 0 2 * * * /path/to/backup-cron.sh >> /var/log/backup.log 2>&1
```

**Backup Retention:**
```bash
# Keep only last 30 days
find ./backups -name "backup_*" -mtime +30 -delete
```

## Monitoring & Alerting

### Key Metrics

**PostgreSQL:**
- Connection count
- Query performance
- Transaction rate
- Disk usage

**Redis:**
- Memory usage
- Command rate
- Hit ratio
- Connected clients

**System:**
- CPU usage
- Memory usage
- Disk I/O
- Network bandwidth

### Grafana Dashboards

Recommended dashboards to import:
1. PostgreSQL (ID: 9628)
2. Redis (ID: 763)
3. Node Exporter (ID: 1860)
4. Docker (ID: 10619)

### Alerting

**Configure Alert Rules:**
```yaml
# alerts.yaml
groups:
  - name: ghostforge
    rules:
      - alert: HighCPUUsage
        expr: node_cpu_usage_percent > 80
        for: 5m
      - alert: PostgreSQLDown
        expr: up{job="postgres"} == 0
        for: 1m
```

## Troubleshooting

### PostgreSQL Issues

**Connection refused:**
```bash
# Check if running
docker ps | grep postgres

# Check logs
docker logs postgres-container

# Restart
docker-compose restart postgres
```

**Slow queries:**
```bash
# Enable slow query log
psql -h localhost -U postgres -c \
  "ALTER SYSTEM SET log_min_duration_statement = 1000;"

# Reload config
psql -h localhost -U postgres -c "SELECT pg_reload_conf();"
```

### Redis Issues

**High memory:**
```bash
# Check memory stats
redis-cli INFO memory

# Evict old keys
redis-cli CONFIG SET maxmemory-policy allkeys-lru

# Monitor evictions
redis-cli INFO stats
```

### Qdrant Issues

**Cannot create collection:**
```bash
# Check disk space
df -h

# Check API key
curl -H "api-key: wrong-key" http://localhost:6333/health

# Check logs
docker logs qdrant-container
```

### Docker Issues

**Container won't start:**
```bash
# Check logs
docker logs container-name

# Inspect container
docker inspect container-name

# Remove and restart
docker-compose down
docker-compose up -d
```

## Performance Tuning

### PostgreSQL Tuning

```yaml
# docker-compose.yml environment variables
POSTGRES_INITDB_ARGS: |
  -c max_connections=200
  -c shared_buffers=256MB
  -c effective_cache_size=1GB
  -c work_mem=16MB
```

### Redis Tuning

```bash
# In redis.conf
maxmemory 512mb
maxmemory-policy allkeys-lru
io-threads 4
```

## Next Steps

1. **Set up monitoring**: Configure Grafana dashboards
2. **Enable backups**: Set up automated backup schedule
3. **Security hardening**: Change all default credentials
4. **Load testing**: Test performance with expected load
5. **Documentation**: Document your customizations

## Support & Resources

- PostgreSQL: https://www.postgresql.org/docs/
- Redis: https://redis.io/documentation
- Qdrant: https://qdrant.tech/documentation/
- Prometheus: https://prometheus.io/docs/
- Grafana: https://grafana.com/docs/

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `ARCHITECTURE.md` for system architecture overview
