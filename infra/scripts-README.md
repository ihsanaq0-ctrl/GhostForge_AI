# Infrastructure Scripts Documentation

## Overview
Production-ready shell scripts for managing GhostForge AI infrastructure services.

## Scripts

### health-check.sh
Comprehensive health check for all infrastructure services.

**Usage:**
```bash
./health-check.sh [verbose]
```

**Checks:**
- PostgreSQL connectivity and performance
- Redis availability and memory usage
- Qdrant vector database status
- Docker daemon and containers
- System resources (CPU, memory, disk)
- Network connectivity
- DNS resolution

**Output:**
- Colored pass/fail indicators
- Detailed health report log
- Exit code reflects overall status

### verify-setup.sh
Verifies infrastructure setup completeness.

**Usage:**
```bash
./verify-setup.sh [--fix] [--verbose]
```

**Verifies:**
- Required files present
- Executable permissions
- Configuration validity
- Dependencies installed
- Docker images available
- Documentation completeness
- Security settings
- Network port availability

**Flags:**
- `--fix`: Automatically fix permissions and issues
- `--verbose`: Display detailed verification output

### reset-dev.sh
Resets development environment to clean state (WARNING: Destructive).

**Usage:**
```bash
./reset-dev.sh [--force] [--keep-volumes]
```

**Actions:**
- Stops all services
- Removes containers
- Cleans volumes (optional)
- Clears caches and temp files
- Reinitializes directory structure

**Flags:**
- `--force`: Skip confirmation prompt
- `--keep-volumes`: Preserve data volumes

### backup-all.sh
Creates comprehensive backups of all services.

**Usage:**
```bash
./backup-all.sh [backup-dir]
```

**Backs up:**
- PostgreSQL database (compressed)
- Redis RDB snapshot
- Qdrant collection snapshots
- Configuration files
- Docker volumes
- Backup manifest and metadata

**Output:**
- Timestamped backup directory
- Backup log with integrity checks
- Manifest file with file list

### migrate-db.sh
Runs database migrations and schema updates.

**Usage:**
```bash
./migrate-db.sh [migration-dir] [--rollback]
```

**Features:**
- Tracks migration history
- Prevents duplicate migrations
- Records execution time
- Verifies schema integrity
- Rollback support (optional)

**Migration Table:**
```sql
ghostforge.migrations
├── id
├── migration_name
├── executed_at
└── execution_time_ms
```

### seed-db.sh
Seeds database with initial test data.

**Usage:**
```bash
./seed-db.sh [--verbose]
```

**Seeds:**
- Test users (admin, demo, user1, user2)
- Sample agents (5 types)
- Conversations and messages
- Task queue entries
- API keys

**Test Credentials:**
- Username: admin, demo, user1, user2
- Default password: password

## Quick Start

### Initial Setup
```bash
# Verify environment
./verify-setup.sh

# Check service health
./health-check.sh

# Seed database
./seed-db.sh
```

### Daily Operations
```bash
# Morning health check
./health-check.sh

# Regular backups (daily)
./backup-all.sh ./backups

# Monitor services
./health-check.sh --verbose
```

### Maintenance
```bash
# Run migrations
./migrate-db.sh ./migrations

# Reset development (careful!)
./reset-dev.sh

# Verify after changes
./verify-setup.sh --fix
```

## Best Practices

### Health Checks
- Run hourly during development
- Run daily in production
- Use results for alerting
- Archive reports for compliance

### Backups
- Automated daily backups
- Retain 30 days minimum
- Test recovery procedures
- Store offsite
- Encrypt sensitive data

### Migrations
- Version control all migrations
- Name by timestamp: 20240101_120000_description.sql
- Test in staging first
- Document breaking changes
- Keep migrations idempotent

### Seeding
- Development only
- Use for testing workflows
- Reset between test runs
- Keep test data minimal
- Never in production

## Error Handling

### Common Issues

**PostgreSQL Connection Refused**
```bash
# Check if running
docker ps | grep postgres

# Restart service
docker-compose restart postgres

# Run health check
./health-check.sh
```

**Redis Memory Issues**
```bash
# Check memory
redis-cli INFO memory

# Adjust maxmemory
redis-cli CONFIG SET maxmemory 512mb
```

**Qdrant Snapshot Failures**
```bash
# Verify API key
curl -H "api-key: your-key" http://localhost:6333/health

# Check disk space
df -h
```

## Logging

All scripts maintain detailed logs:
```bash
# View health check logs
cat health-check-*.log

# View backup logs
cat backup_*/backup_*.log

# View seed logs
cat seed-db-*.log
```

## Security Considerations

1. **Backup Security**
   - Store backups securely
   - Encrypt sensitive backups
   - Limit access permissions
   - Test recovery procedures

2. **Test Data**
   - Use realistic test data
   - Don't include production data
   - Change default credentials
   - Clean test data regularly

3. **Log Files**
   - Contain operational data
   - May include sensitive info
   - Rotate and archive
   - Implement access controls

## Performance Tips

1. **Batch Operations**
   - Use bulk insert for seeding
   - Optimize backup compression
   - Parallel processing where possible

2. **Resource Management**
   - Monitor disk space
   - Clean old logs regularly
   - Archive historical backups
   - Implement retention policies

3. **Monitoring**
   - Regular health checks
   - Set up alerts
   - Track metrics over time
   - Plan capacity

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `SETUP_GUIDE.md` for complete infrastructure setup
- See `ARCHITECTURE.md` for system architecture overview
