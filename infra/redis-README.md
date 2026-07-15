# Redis Infrastructure Setup

## Overview
Redis caching and session storage for GhostForge AI with production-ready configurations.

## Files

### redis.conf
Main Redis configuration file with:
- Network binding and security settings
- Memory management and eviction policies
- RDB snapshot persistence
- AOF (Append-Only File) persistence
- Replication configuration
- I/O threading for performance
- Slow log monitoring
- Default configurations for production

### init-redis.sh
Redis initialization script that:
- Waits for Redis to become available
- Configures runtime parameters
- Initializes data structures
- Performs health checks
- Tests persistence
- Measures latency
- Sets up monitoring

### sentinel.conf
Redis Sentinel configuration for high availability:
- Master monitoring
- Automatic failover
- Replica reconfiguration
- Notification scripts
- Security settings

## Setup Instructions

### Quick Start
```bash
# 1. Start Redis container
docker-compose up -d redis

# 2. Initialize Redis
chmod +x init-redis.sh
./init-redis.sh 6379

# 3. Verify connection
redis-cli -p 6379 PING
```

### Production Setup

#### 1. Configure Redis
```bash
# Copy redis.conf to Redis container/host
docker cp redis.conf redis-container:/etc/redis/

# Restart Redis with new config
docker restart redis-container
```

#### 2. Enable Persistence
```bash
# RDB snapshots
redis-cli CONFIG SET save "900 1 300 10 60 10000"

# AOF persistence
redis-cli CONFIG SET appendonly yes
redis-cli CONFIG SET appendfsync everysec
```

#### 3. Set Memory Limits
```bash
# Set maximum memory
redis-cli CONFIG SET maxmemory 512mb

# Set eviction policy (LRU recommended)
redis-cli CONFIG SET maxmemory-policy allkeys-lru
```

### Replication Setup

#### Master Configuration
```bash
# On master server
redis-cli CONFIG SET port 6379
```

#### Replica Configuration
```bash
# On replica server
redis-cli REPLICAOF master-host 6379

# Verify replication
redis-cli INFO replication
```

### Sentinel Setup (High Availability)

```bash
# 1. Copy sentinel configuration
docker cp sentinel.conf redis-sentinel:/etc/sentinel/

# 2. Start Sentinel
redis-sentinel /etc/sentinel/sentinel.conf

# 3. Verify Sentinel status
redis-cli -p 26379 SENTINEL masters
```

## Data Structures Used

### Session Storage
```redis
SET user:session:{user_id} {session_data}
EXPIRE user:session:{user_id} 3600
```

### Conversation Cache
```redis
HSET conversation:{conv_id} messages {message_json}
HSET conversation:{conv_id} metadata {metadata_json}
```

### Agent Configuration Cache
```redis
HSET agent:config:{agent_id} config {config_json}
EXPIRE agent:config:{agent_id} 86400
```

### Rate Limiting
```redis
INCR user:requests:{user_id}:{hour}
EXPIRE user:requests:{user_id}:{hour} 3600
```

### Queue Management
```redis
LPUSH task:queue {task_json}
RPOP task:queue
```

## Monitoring

### Health Check
```bash
redis-cli PING
redis-cli INFO server
redis-cli INFO stats
redis-cli INFO memory
```

### Performance Monitoring
```bash
# Check slow queries
redis-cli SLOWLOG GET 10

# Check client connections
redis-cli CLIENT LIST

# Check memory usage
redis-cli INFO memory
```

### Key Management
```bash
# Count total keys
redis-cli DBSIZE

# Scan keys
redis-cli SCAN 0

# Get key size
redis-cli DEBUG OBJECT {key}
```

## Backup and Recovery

### Backup Strategy
```bash
# Create RDB snapshot
redis-cli BGSAVE

# Copy backup file
docker cp redis-container:/data/dump.rdb ./redis-backup.rdb
```

### Recovery
```bash
# Copy backup file
docker cp ./redis-backup.rdb redis-container:/data/dump.rdb

# Restart Redis (it will load the dump file)
docker restart redis-container
```

## Security Best Practices

1. **Change Default Password**
   ```bash
   redis-cli CONFIG SET requirepass your-secure-password
   ```

2. **Use ACLs (Redis 6+)**
   ```
   ACL SETUSER app-user on >app-password ~* &* +get +set +del
   ```

3. **Disable Dangerous Commands**
   ```bash
   redis-cli CONFIG SET rename-command FLUSHDB ""
   redis-cli CONFIG SET rename-command FLUSHALL ""
   ```

4. **Network Security**
   - Bind to localhost only if on same server
   - Use firewall rules to restrict access
   - Enable TLS/SSL for production

5. **Regular Backups**
   - Automated RDB snapshots
   - Offsite backup copies
   - Test recovery procedures

## Troubleshooting

### High Memory Usage
```sql
MEMORY DOCTOR
MEMORY STATS
```

### Slow Queries
```bash
redis-cli SLOWLOG GET
redis-cli --latency-history
```

### Connection Issues
```bash
# Check if Redis is running
docker ps | grep redis

# Check Redis logs
docker logs redis-container

# Test connection
redis-cli -h localhost -p 6379 PING
```

### Persistence Issues
```bash
# Check AOF status
redis-cli INFO persistence

# Rewrite AOF if large
redis-cli BGREWRITEAOF
```

## Performance Tuning

### Recommended Settings
```
maxmemory 512mb
maxmemory-policy allkeys-lru
io-threads 4
slowlog-max-len 128
slowlog-log-slower-than 10000
```

### TCP Settings
```bash
# Increase backlog
redis-cli CONFIG SET tcp-backlog 511

# Keepalive settings
redis-cli CONFIG SET tcp-keepalive 300
```

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `SETUP_GUIDE.md` for complete infrastructure setup
- See `ARCHITECTURE.md` for system architecture overview
