# Monitoring Infrastructure Setup

## Overview
Complete monitoring stack for GhostForge AI using Prometheus, Grafana, AlertManager, and exporters.

## Components

### docker-compose.monitoring.yml
Monitoring infrastructure includes:
- **Prometheus**: Metrics collection and storage
- **Grafana**: Visualization and dashboards
- **AlertManager**: Alert routing and management
- **Node Exporter**: Host system metrics
- **cAdvisor**: Docker container metrics

### prometheus.yaml
Prometheus scrape configuration:
- Self-monitoring
- Host metrics (Node Exporter)
- Docker metrics (cAdvisor)
- PostgreSQL metrics
- Redis metrics
- API and agent metrics
- Nginx metrics

### grafana-datasources.yaml
Grafana datasource configuration:
- Prometheus (default)
- AlertManager
- Loki (optional log aggregation)
- Jaeger (optional distributed tracing)

## Quick Start

### 1. Start Monitoring Stack
```bash
docker-compose -f monitoring-docker-compose.yml up -d
```

### 2. Access Services
- **Grafana**: http://localhost:3000 (admin/admin)
- **Prometheus**: http://localhost:9090
- **AlertManager**: http://localhost:9093
- **cAdvisor**: http://localhost:8080

### 3. Add Exporters
Additional exporters needed:

#### PostgreSQL Exporter
```bash
docker run -d \
  --name postgres-exporter \
  -e DATA_SOURCE_NAME="postgresql://user:password@postgres:5432/postgres?sslmode=disable" \
  -p 9187:9187 \
  prometheuscommunity/postgres-exporter
```

#### Redis Exporter
```bash
docker run -d \
  --name redis-exporter \
  -p 9121:9121 \
  oliver006/redis_exporter -redis-addr=redis:6379
```

#### Nginx Exporter
```bash
docker run -d \
  --name nginx-exporter \
  -p 9113:9113 \
  nginx-prometheus-exporter:latest -nginx.scrape-uri=http://nginx/nginx_status
```

## Metrics Collected

### System Metrics
- CPU usage
- Memory usage
- Disk I/O
- Network I/O
- Load average
- Process count

### Docker Metrics
- Container CPU usage
- Container memory usage
- Container network I/O
- Container disk I/O
- Container uptime

### PostgreSQL Metrics
- Connections count
- Slow queries
- Cache hit ratio
- Transaction rate
- Replication lag

### Redis Metrics
- Commands processed
- Memory usage
- Connected clients
- Keys by database
- Replication info

### Application Metrics
- Request rate
- Request latency
- Error rate
- Task queue depth
- Agent status

## Dashboard Setup

### Import Community Dashboards
Recommended Grafana dashboards:
1. Node Exporter Full (1860)
2. Docker Container & Host Monitoring (10619)
3. PostgreSQL (9628)
4. Redis (763)
5. Prometheus Stats (3662)

### Create Custom Dashboards
1. Go to Grafana
2. Click "+" → Dashboard → New
3. Add panels with metrics:
   - `rate(http_requests_total[5m])`
   - `container_memory_usage_bytes`
   - `pg_stat_activity_max`
   - `redis_memory_used_bytes`

## Alerting

### Configure Alerts
Edit `alert_rules.yaml`:
```yaml
groups:
  - name: "GhostForge Alerts"
    interval: 30s
    rules:
      - alert: HighCPUUsage
        expr: node_cpu_usage_percent > 80
        for: 5m
        annotations:
          summary: "High CPU usage detected"

      - alert: HighMemoryUsage
        expr: node_memory_MemAvailable_bytes / 1e9 < 2
        for: 5m
        annotations:
          summary: "Low available memory"

      - alert: PostgreSQLDown
        expr: up{job="postgres"} == 0
        for: 1m
        annotations:
          summary: "PostgreSQL is down"
```

### Notification Channels
Configure in AlertManager:
- Email
- Slack
- PagerDuty
- Webhook

## Retention Policies

### Prometheus
- Default retention: 30 days
- Storage: 50GB
- Configure in docker-compose.yml:
  ```
  --storage.tsdb.retention.time=30d
  ```

### Grafana
- Database: SQLite (embedded)
- Backup: Regular database snapshots

## Performance Tuning

### Prometheus
```yaml
global:
  scrape_interval: 15s    # Reduce for less frequent collection
  evaluation_interval: 15s
storage:
  tsdb:
    retention: 30d        # Adjust retention period
    max_block_duration: 2h # Optimize compaction
```

### Grafana
```
max_open_connections = 100
connection_max_idle_time = 900s
```

## Backup Strategy

### Prometheus Data
```bash
# Create snapshot
curl -X POST http://localhost:9090/api/v1/admin/tsdb/snapshot

# Backup directory
tar -czf prometheus-backup.tar.gz /data/prometheus/snapshots/
```

### Grafana Configuration
```bash
# Backup Grafana home directory
tar -czf grafana-backup.tar.gz /var/lib/grafana/
```

## Troubleshooting

### Prometheus Not Scraping
```bash
# Check targets
curl http://localhost:9090/api/v1/targets

# Check service availability
curl -s http://localhost:9090/graph
```

### Grafana Connection Issues
```bash
# Check datasource
curl -H "Authorization: Bearer TOKEN" \
  http://localhost:3000/api/datasources

# Verify Prometheus
curl http://prometheus:9090/api/v1/query?query=up
```

### High Disk Usage
```bash
# Check storage
du -sh /data/prometheus/

# Reduce retention
# Lower retention_time in prometheus.yaml
```

### Missing Metrics
```bash
# Check exporter connectivity
curl http://NODE_EXPORTER:9100/metrics

# Verify scrape config in Prometheus UI
# Go to Status → Configuration
```

## Security

1. **Enable Authentication**
   ```yaml
   auth:
     enabled: true
     admin_user: admin
     admin_password: strong-password
   ```

2. **Use Reverse Proxy**
   - Set up nginx with authentication
   - Enable TLS/SSL
   - Rate limiting

3. **API Key Management**
   - Generate API keys in Grafana
   - Rotate regularly

4. **Network Isolation**
   - Use internal Docker network
   - Firewall rules for external access

## Related Documentation
- See `TROUBLESHOOTING.md` for common issues
- See `SETUP_GUIDE.md` for complete infrastructure setup
- See `ARCHITECTURE.md` for system architecture overview

## Resources
- [Prometheus Documentation](https://prometheus.io/docs/)
- [Grafana Documentation](https://grafana.com/docs/grafana/latest/)
- [AlertManager Documentation](https://prometheus.io/docs/alerting/latest/alertmanager/)
