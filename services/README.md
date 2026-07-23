# Services

This directory will contain standalone microservice implementations.
These were architecturally planned but not yet implemented. All services
currently live in the monolith `backend/app/` directory.

Planned microservices:
- `agent-service/` — Agent orchestration and lifecycle
- `api-gateway/` — API routing and rate limiting
- `audit-service/` — Audit log aggregation
- `auth-service/` — Authentication and authorization
- `browser-automation-service/` — Headless browser management
- `integration-service/` — External tool connectors
- `memory-service/` — Long-term memory and vector search
- `rbac-service/` — Role-based access control
- `reporting-service/` — Report generation
- `tool-execution-service/` — Sandboxed tool execution
- `workflow-service/` — Multi-step workflow orchestration

These will be split out from the monorepo when scaling, security boundaries,
or independent release cadences require it.
