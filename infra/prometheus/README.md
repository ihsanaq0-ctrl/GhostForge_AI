# Prometheus Configuration Directory

Prometheus metrics collection and time-series database for GhostForge AI monitoring.

## Structure

- `prometheus.yml` - Prometheus configuration (scrape targets, retention)
- `alerts.yml` - Alert rules (alerts for infrastructure issues)
- `recording-rules.yml` - Recording rules (pre-computed metrics for efficiency)
- `dashboards/` - Custom Prometheus dashboards

## Key Metrics

- API request latency
- Database connection pool usage
- Redis connection pool usage
- Vector database (Qdrant) performance
- Docker container resource usage
- System metrics (CPU, memory, disk)

## Configuration

See [infra README](../README-INFRASTRUCTURE.md) for complete setup guide.

## Integration

- Connected to Grafana for visualization
- Alert routing to notification channels
- Data retention: 15 days (configurable)
