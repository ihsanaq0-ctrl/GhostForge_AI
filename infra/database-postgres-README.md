# PostgreSQL Infrastructure Setup

## Overview
Complete PostgreSQL database setup for GhostForge AI with production-ready configurations.

## Files

### init-db.sql
- Creates database extensions (uuid-ossp, pg_stat_statements, pgcrypto)
- Initializes core schemas: ghostforge, auth, agents, memory, orchestration
- Creates authentication tables (users, sessions)
- Creates agent management tables
- Creates memory/conversation storage
- Creates task orchestration tables
- Sets up audit logging
- Includes health check views

### schema-init.sql
- Additional schema setup for application-specific tables
- User profile management
- API key management
- Vector embeddings for RAG systems
- Agent version control
- Task dependency tracking
- Performance monitoring views

### backup.sh
- Creates timestamped database backups with compression
- Verifies backup integrity
- Automatic cleanup of old backups (30+ days)
- Generates backup metadata and restore instructions

### restore.sh
- Safely restores databases from backups
- Validates backup integrity before restore
- Verifies restored data after completion
- Includes comprehensive error handling

## Setup Instructions

### Initial Setup
```bash
# 1. Start PostgreSQL container (if using Docker)
docker-compose up -d postgres

# 2. Wait for PostgreSQL to be ready
sleep 5

# 3. Run initialization script
PGPASSWORD=postgres psql -h localhost -U postgres < init-db.sql

# 4. Run schema initialization
PGPASSWORD=postgres psql -h localhost -U postgres postgres < schema-init.sql
```

### Create Backup
```bash
chmod +x backup.sh
./backup.sh postgres ./backups
```

### Restore from Backup
```bash
chmod +x restore.sh
./restore.sh ./backups/backup_postgres_20240101_120000.sql.gz postgres
```

## Default Credentials
⚠️ **SECURITY WARNING**: Default admin credentials are:
- Username: admin
- Email: admin@ghostforge.local
- Password: change-me-immediately

**CHANGE THESE IMMEDIATELY IN PRODUCTION**

## Database Schema

### Authentication (auth schema)
- `users`: User account information
- `sessions`: Active user sessions
- `user_profiles`: Extended user profile data
- `api_keys`: API authentication keys

### Agents (agents schema)
- `agents`: Agent definitions and configuration
- `agent_logs`: Agent activity logging
- `agent_versions`: Version control for agent configurations

### Memory (memory schema)
- `conversations`: Conversation history storage
- `messages`: Individual messages in conversations
- `embeddings`: Vector embeddings for RAG

### Orchestration (orchestration schema)
- `tasks`: Task queue and scheduling
- `task_dependencies`: Task dependency management

### Core (ghostforge schema)
- `audit_log`: Comprehensive audit trail
- `health_check`: System health status view
- `db_stats`: Database statistics view

## Performance Tuning

### Recommended PostgreSQL Configuration
```ini
shared_buffers = 256MB
effective_cache_size = 1GB
work_mem = 16MB
max_connections = 200
```

### Index Maintenance
```sql
-- Analyze query performance
ANALYZE;

-- Rebuild indexes if needed
REINDEX DATABASE postgres;
```

## Monitoring

### Check Database Health
```sql
SELECT * FROM ghostforge.health_check;
SELECT * FROM ghostforge.db_stats;
```

### Monitor Query Performance
```sql
SELECT query, calls, mean_exec_time FROM pg_stat_statements
ORDER BY mean_exec_time DESC LIMIT 10;
```

### Monitor Active Connections
```sql
SELECT * FROM pg_stat_activity WHERE state = 'active';
```

## Backup Strategy

- **Daily backups**: Automated nightly backups
- **Retention**: 30-day rolling retention
- **Verification**: Automatic integrity checks
- **Location**: Separate backup storage
- **Encryption**: Optional backup encryption recommended for production

## Troubleshooting

### Connection Issues
```bash
# Test connection
psql -h localhost -U postgres -d postgres -c "SELECT 1"

# Check PostgreSQL logs
docker logs postgres-container
```

### Performance Issues
```sql
-- Check table sizes
SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) 
FROM pg_tables ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;
```

### Disk Space Issues
```sql
-- Check database size
SELECT pg_database.datname, pg_size_pretty(pg_database_size(pg_database.datname)) 
FROM pg_database WHERE datname NOT IN ('template0', 'template1');
```

## Security Best Practices

1. **Use strong passwords** for all database users
2. **Implement SSL/TLS** for production connections
3. **Regular backups** with secure storage
4. **Audit logging** enabled for compliance
5. **Access control** with proper role permissions
6. **Parameter binding** in all queries to prevent SQL injection

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `SETUP_GUIDE.md` for complete infrastructure setup
- See `ARCHITECTURE.md` for system architecture overview
