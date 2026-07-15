# GhostForge AI - Troubleshooting Guide

## Common Issues and Solutions

### PostgreSQL Issues

#### Issue: Connection refused
**Error:** `psql: could not translate host name "localhost" to address: Name or service not known`

**Solutions:**
1. Verify PostgreSQL is running:
   ```bash
   docker ps | grep postgres
   ```

2. Check container logs:
   ```bash
   docker logs postgres-container
   ```

3. Restart PostgreSQL:
   ```bash
   docker-compose restart postgres
   ```

4. Check port binding:
   ```bash
   netstat -tulpn | grep 5432
   ```

#### Issue: Authentication failed
**Error:** `FATAL: Ident authentication failed for user "postgres"`

**Solutions:**
1. Check PostgreSQL configuration:
   ```bash
   docker exec postgres-container psql -U postgres -c "SHOW hba_file;"
   ```

2. Use password authentication:
   ```bash
   PGPASSWORD=password psql -h localhost -U postgres
   ```

3. Verify credentials in docker-compose.yml

#### Issue: Database locked
**Error:** `ERROR: database is locked`

**Solutions:**
1. List active connections:
   ```bash
   psql -h localhost -U postgres -c "SELECT * FROM pg_stat_activity;"
   ```

2. Kill blocking connections:
   ```bash
   psql -h localhost -U postgres -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename != 'postgres';"
   ```

3. Check for long-running transactions:
   ```bash
   psql -h localhost -U postgres -c "SELECT pid, duration, query FROM pg_stat_statements ORDER BY duration DESC;"
   ```

#### Issue: Out of disk space
**Error:** `ERROR: could not extend file`

**Solutions:**
1. Check disk usage:
   ```bash
   df -h /data
   ```

2. Find large objects:
   ```bash
   psql -h localhost -U postgres -c "SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) FROM pg_tables ORDER BY pg_total_relation_size DESC;"
   ```

3. Vacuum and analyze:
   ```bash
   psql -h localhost -U postgres -c "VACUUM ANALYZE;"
   ```

#### Issue: Slow queries
**Error:** Queries taking longer than expected

**Solutions:**
1. Enable slow query logging:
   ```bash
   psql -h localhost -U postgres -c "ALTER SYSTEM SET log_min_duration_statement = 1000;"
   ```

2. Check query plan:
   ```bash
   psql -h localhost -U postgres -c "EXPLAIN ANALYZE SELECT ...;"
   ```

3. Create missing indexes:
   ```bash
   psql -h localhost -U postgres -c "CREATE INDEX idx_name ON table(column);"
   ```

4. Update statistics:
   ```bash
   psql -h localhost -U postgres -c "ANALYZE table_name;"
   ```

### Redis Issues

#### Issue: Connection refused
**Error:** `Error: connect ECONNREFUSED 127.0.0.1:6379`

**Solutions:**
1. Check if Redis is running:
   ```bash
   docker ps | grep redis
   ```

2. Verify port binding:
   ```bash
   redis-cli -p 6379 PING
   ```

3. Check Redis configuration:
   ```bash
   docker logs redis-container
   ```

4. Restart Redis:
   ```bash
   docker-compose restart redis
   ```

#### Issue: Memory usage too high
**Error:** `OOM command not allowed when used memory > 'maxmemory'`

**Solutions:**
1. Check current memory:
   ```bash
   redis-cli INFO memory
   ```

2. Increase maxmemory:
   ```bash
   redis-cli CONFIG SET maxmemory 1gb
   ```

3. Change eviction policy:
   ```bash
   redis-cli CONFIG SET maxmemory-policy allkeys-lru
   ```

4. Monitor keys:
   ```bash
   redis-cli KEYS *
   redis-cli SCAN 0
   ```

5. Clear specific keys:
   ```bash
   redis-cli DEL key1 key2 key3
   ```

#### Issue: Persistence not working
**Error:** Dump file not being created

**Solutions:**
1. Check RDB settings:
   ```bash
   redis-cli CONFIG GET save
   redis-cli CONFIG GET appendonly
   ```

2. Trigger manual save:
   ```bash
   redis-cli BGSAVE
   ```

3. Check file permissions:
   ```bash
   ls -la /data/dump.rdb
   ```

4. Verify storage path:
   ```bash
   redis-cli CONFIG GET dir
   ```

#### Issue: Replication lag
**Error:** Replica not catching up with master

**Solutions:**
1. Check replication status:
   ```bash
   redis-cli INFO replication
   ```

2. Check network connectivity:
   ```bash
   redis-cli -h replica-host PING
   ```

3. Monitor sync progress:
   ```bash
   redis-cli LATENCY LATEST
   ```

### Qdrant Issues

#### Issue: Connection refused
**Error:** `curl: (7) Failed to connect to localhost port 6333`

**Solutions:**
1. Check if Qdrant is running:
   ```bash
   docker ps | grep qdrant
   ```

2. Verify health endpoint:
   ```bash
   curl http://localhost:6333/health
   ```

3. Check logs:
   ```bash
   docker logs qdrant-container
   ```

4. Restart Qdrant:
   ```bash
   docker-compose restart qdrant
   ```

#### Issue: Cannot create collection
**Error:** `{"error":"Cannot create collection: ...}`

**Solutions:**
1. Check disk space:
   ```bash
   df -h /data
   ```

2. Verify API key:
   ```bash
   curl -H "api-key: your-api-key" http://localhost:6333/collections
   ```

3. Check collection configuration:
   ```bash
   # Verify vector dimensions match
   # Verify distance metric is supported
   ```

4. Review Qdrant logs:
   ```bash
   docker logs qdrant-container | tail -100
   ```

#### Issue: Search performance degradation
**Error:** Slow similarity search results

**Solutions:**
1. Check collection stats:
   ```bash
   curl -H "api-key: your-api-key" \
     http://localhost:6333/collections/collection-name
   ```

2. Optimize HNSW settings:
   ```bash
   # Edit qdrant-config.yaml
   hnsw_ef: 400        # Increase for better recall
   hnsw_m: 16          # Increase for better quality
   ```

3. Monitor indexing:
   ```bash
   curl -s -H "api-key: your-api-key" \
     http://localhost:6333/telemetry | jq .
   ```

#### Issue: Out of memory
**Error:** `Fatal error: Capacity overflow`

**Solutions:**
1. Check memory usage:
   ```bash
   docker stats qdrant-container
   ```

2. Reduce vector dimensions (if applicable)

3. Use vector quantization:
   ```yaml
   vectors:
     quantization:
       scalar:
         type: "int8"
   ```

4. Increase container memory limits

### Docker Issues

#### Issue: Container won't start
**Error:** Container exits immediately

**Solutions:**
1. Check container logs:
   ```bash
   docker logs container-name
   docker logs container-name --tail 50
   ```

2. Inspect container:
   ```bash
   docker inspect container-name
   ```

3. Check port conflicts:
   ```bash
   netstat -tulpn | grep port-number
   ```

4. Verify volume mounts:
   ```bash
   docker volume ls
   docker volume inspect volume-name
   ```

#### Issue: Out of disk space
**Error:** `no space left on device`

**Solutions:**
1. Check Docker disk usage:
   ```bash
   docker system df
   ```

2. Clean up unused images:
   ```bash
   docker image prune -a
   ```

3. Remove unused volumes:
   ```bash
   docker volume prune
   ```

4. Clear Docker cache:
   ```bash
   docker builder prune
   ```

#### Issue: Network issues between containers
**Error:** Container cannot reach other container

**Solutions:**
1. Check network configuration:
   ```bash
   docker network ls
   docker network inspect network-name
   ```

2. Verify DNS resolution:
   ```bash
   docker exec container-name ping other-container
   ```

3. Check firewall rules:
   ```bash
   iptables -L
   ```

### Monitoring Issues

#### Issue: Prometheus not scraping targets
**Error:** Targets showing as "DOWN"

**Solutions:**
1. Check Prometheus config:
   ```
   http://localhost:9090/config
   ```

2. Verify target endpoint:
   ```bash
   curl http://localhost:9090/metrics
   ```

3. Check service connectivity:
   ```bash
   docker exec prometheus-container \
     curl http://postgres-exporter:9187/metrics
   ```

4. Review Prometheus logs:
   ```bash
   docker logs prometheus-container
   ```

#### Issue: Grafana cannot connect to datasource
**Error:** `Error: Bad Gateway`

**Solutions:**
1. Verify datasource URL:
   ```bash
   curl http://prometheus:9090/api/v1/query?query=up
   ```

2. Check network connectivity:
   ```bash
   docker network inspect monitoring
   ```

3. Restart Grafana:
   ```bash
   docker-compose -f monitoring-docker-compose.yml restart grafana
   ```

### Script Issues

#### Issue: Permission denied when running scripts
**Error:** `permission denied: ./script.sh`

**Solutions:**
1. Make script executable:
   ```bash
   chmod +x script.sh
   ```

2. Check file permissions:
   ```bash
   ls -la script.sh
   ```

3. Run with bash explicitly:
   ```bash
   bash script.sh
   ```

#### Issue: Script not finding commands
**Error:** `command not found`

**Solutions:**
1. Check PATH:
   ```bash
   echo $PATH
   ```

2. Install missing tools:
   ```bash
   sudo apt-get install tool-name
   ```

3. Use full path:
   ```bash
   /usr/bin/command arg1 arg2
   ```

### Network Issues

#### Issue: Cannot reach services from outside
**Error:** Connection timeout or refused

**Solutions:**
1. Check firewall:
   ```bash
   sudo ufw status
   sudo ufw allow 5432/tcp
   ```

2. Verify port binding:
   ```bash
   netstat -tulpn | grep LISTEN
   ```

3. Check Docker network mode:
   ```bash
   # Use host network for external access
   network_mode: "host"
   ```

## Performance Optimization

### PostgreSQL
```sql
-- Analyze query performance
EXPLAIN ANALYZE SELECT * FROM large_table WHERE condition;

-- Create indexes
CREATE INDEX idx_column ON table(column);

-- Vacuum and analyze
VACUUM ANALYZE;
```

### Redis
```bash
# Check slow log
redis-cli SLOWLOG GET 10

# Optimize memory
redis-cli DEBUG OBJECT key
redis-cli MEMORY STATS
```

### General
- Monitor resource usage regularly
- Archive old logs
- Implement retention policies
- Use connection pooling
- Enable compression where applicable

## Health Check Quick Commands

```bash
# PostgreSQL
psql -h localhost -U postgres -c "SELECT 1"

# Redis
redis-cli PING

# Qdrant
curl http://localhost:6333/health

# Docker
docker ps

# System
free -h
df -h
top -bn1 | head
```

## Related Documentation
- See `SETUP_GUIDE.md` for setup instructions
- See `ARCHITECTURE.md` for system architecture overview
