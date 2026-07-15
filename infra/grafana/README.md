# Grafana Configuration Directory

Grafana visualization and dashboard platform for GhostForge AI monitoring.

## Structure

- `provisioning/` - Grafana provisioning configuration
  - `dashboards/` - Dashboard definitions
  - `datasources/` - Data source configurations (Prometheus, etc.)
  - `notifiers/` - Notification channel configurations
- `dashboards/` - Custom dashboard JSON files
- `plugins/` - Grafana plugin configurations

## Key Dashboards (To be created)

- **System Overview** - CPU, memory, disk, network
- **API Performance** - Request rates, latency, error rates
- **Database Health** - Connection pools, query performance, table sizes
- **Cache Performance** - Redis hit rates, eviction rates
- **Vector Database** - Qdrant collection sizes, query performance
- **Agent Execution** - Task completion rates, execution times
- **Security Events** - Audit log entries, policy violations
- **Infrastructure Health** - Service availability, uptime

## Configuration

See [infra README](../README-INFRASTRUCTURE.md) for complete setup guide.

## Access

- Local: http://localhost:3001
- Default user: admin
- Default password: admin (CHANGE IN PRODUCTION)

## Features

- Role-based access control (RBAC)
- Templated dashboards
- Alert notification integration
- Multi-datasource support
