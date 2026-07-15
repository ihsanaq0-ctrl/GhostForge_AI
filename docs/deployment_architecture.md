# GhostForge AI Deployment Architecture

## 1. Deployment Topology

GhostForge AI must support local, hybrid, enterprise, and future SaaS deployments.

```text
Local Developer
  Docker Compose
  Single workstation

Security Lab
  Docker Compose
  Isolated network
  Local SIEM / test targets

Hybrid Enterprise
  Core services in cloud or data center
  Tool runners near customer networks
  Secure tunnels or private networking

SaaS Future
  Multi-tenant control plane
  Tenant-isolated data
  Regional execution workers
  Enterprise connectors
```

## 2. Docker Architecture

Initial Docker services:

```text
docker-compose.yml
  frontend
  backend-api
  worker-agent
  worker-tool
  worker-browser
  postgres
  redis
  qdrant
  nginx-or-traefik
  prometheus
  grafana
```

Recommended Docker networks:

```text
public_net
  reverse proxy
  frontend

app_net
  backend
  workers
  redis

data_net
  postgres
  qdrant

sandbox_net
  tool runners
  browser runners
```

Databases should not be exposed publicly in production.

## 3. Container Isolation Strategy

Execution containers should be separated from core application containers.

```text
Core Services Network
        |
        v
Tool Worker
        |
        v
Sandbox Controller
        |
        v
Ephemeral Tool Container
        |
        v
Output artifact only
```

Sandbox containers:

- Run as non-root.
- Have CPU and memory limits.
- Use ephemeral filesystems.
- Have restricted network access.
- Export artifacts through controlled volumes.
- Are destroyed after execution.

## 4. Kubernetes Future Strategy

Kubernetes should be introduced after the Docker Compose architecture is stable.

Recommended namespaces:

```text
ghostforge-system
ghostforge-data
ghostforge-execution
ghostforge-monitoring
ghostforge-ingress
```

Recommended Kubernetes objects:

```text
k8s/
  base/
    namespaces.yaml
    configmaps.yaml
    secrets.example.yaml
  apps/
    backend-api/
    frontend/
    worker-agent/
    worker-tool/
    worker-browser/
  data/
    postgres/
    redis/
    qdrant/
  ingress/
    ingress.yaml
    certificates.yaml
  policies/
    network-policies.yaml
    pod-security.yaml
    resource-quotas.yaml
  monitoring/
    prometheus/
    grafana/
```

Kubernetes security:

- Network policies.
- Pod security standards.
- Non-root containers.
- Resource quotas.
- Separate execution namespace.
- Secrets encrypted at rest.
- Service accounts with least privilege.
- Admission policies later.

## 5. Infrastructure Folder Structure

```text
infra/
  docker/
    backend.Dockerfile
    frontend.Dockerfile
    worker.Dockerfile
    browser-worker.Dockerfile
  compose/
    docker-compose.local.yml
    docker-compose.lab.yml
    docker-compose.prod.yml
  nginx/
    nginx.conf
  monitoring/
    prometheus.yml
    grafana/
  kubernetes/
    base/
    apps/
    data/
    ingress/
    policies/
    monitoring/
```

## 6. Deployment Folder Structure

```text
deployments/
  local/
    README.md
    .env.example
  lab/
    README.md
    network-policy.md
  production/
    README.md
    hardening-checklist.md
  saas/
    README.md
    tenancy-model.md
```

## 7. CI/CD Architecture

```text
Developer push
     |
     v
GitHub Actions
     |
     +--> Lint backend
     +--> Test backend
     +--> Lint frontend
     +--> Test frontend
     +--> Build containers
     +--> Run security scans
     +--> Publish artifacts
     +--> Deploy to staging
     +--> Manual approval
     +--> Deploy to production
```

Required CI checks:

- Python lint with Ruff.
- Python formatting with Black.
- Backend tests with Pytest.
- TypeScript lint.
- Frontend tests.
- Docker image builds.
- Trivy container scanning.
- Semgrep static analysis.
- Dependency vulnerability scan.

## 8. Monitoring and Observability Design

Telemetry types:

- Metrics.
- Logs.
- Traces.
- Audit events.
- Security alerts.

Recommended stack:

- Prometheus for metrics.
- Grafana for dashboards.
- OpenTelemetry for traces.
- Loki or similar later for logs.
- SIEM export for audit events.

Important metrics:

- API latency.
- Error rates.
- Workflow duration.
- Agent task duration.
- Queue depth.
- Tool execution count.
- Tool failure count.
- Approval wait time.
- Browser job failures.
- Memory query latency.
- PostgreSQL and Redis health.

## 9. Disaster Recovery Strategy

MVP DR:

- PostgreSQL backups.
- Qdrant snapshots.
- Configuration backups.
- Documented restore process.
- Environment recreation through Docker Compose.

Enterprise DR:

- Scheduled encrypted backups.
- Tested restore drills.
- Multi-region object storage for artifacts.
- Infrastructure as code.
- Recovery time objective and recovery point objective.
- Separate backup credentials.

Critical backup targets:

- PostgreSQL.
- Qdrant.
- Audit logs.
- Integration configuration.
- Secrets metadata, not raw secrets where avoidable.
- Case reports and artifacts.

## 10. Secrets Management Strategy

Local:

- `.env` loaded by Docker Compose.

Production:

- Vault, Docker secrets, or cloud secret manager.
- Kubernetes external secrets later.

Rules:

- No secrets in Git.
- No secrets in images.
- No secrets in prompts.
- No secrets in audit logs.
- Rotate integration tokens.
- Use per-environment credentials.

## 11. SaaS Multi-Tenant Design

Future SaaS architecture:

```text
SaaS Control Plane
      |
      +--> Tenant A data partition
      +--> Tenant B data partition
      +--> Tenant C data partition
      |
      +--> Regional execution workers
      |
      +--> Enterprise connector agents
```

Tenancy controls:

- `tenant_id` on tenant-scoped records.
- Tenant-aware RBAC.
- Tenant-specific integrations.
- Tenant-scoped vector collections or strict metadata filters.
- Tenant-scoped encryption keys later.
- Tenant-specific audit exports.

## 12. Local vs Hybrid vs SaaS

| Mode | Best For | Key Design |
| --- | --- | --- |
| Local | Development and labs | Docker Compose |
| Hybrid | Enterprise networks | Cloud control plane with local runners |
| SaaS | Managed product | Multi-tenant control plane |
| Kubernetes | Enterprise scale | Namespaces and network policies |

## 13. Deployment Security Checklist

- TLS enabled.
- Default admin password disabled.
- Secrets externalized.
- Database not public.
- Redis not public.
- Qdrant not public.
- Tool runners isolated.
- Browser workers isolated.
- Audit logging enabled.
- Backups configured.
- Rate limits configured.
- Approval gates enabled.
