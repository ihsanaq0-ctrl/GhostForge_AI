# GhostForge AI Microservices Design

## 1. Microservices Architecture

GhostForge AI should begin as a modular monolith and evolve toward microservices by extracting the highest-risk and highest-scale components first.

The target microservice-friendly architecture is:

```text
                              +-------------------+
                              |    API Gateway    |
                              +---------+---------+
                                        |
        +-------------------------------+-------------------------------+
        |                               |                               |
+-------v-------+              +--------v--------+              +-------v--------+
| Auth Service  |              | Workflow Service|              | Audit Service |
+-------+-------+              +--------+--------+              +-------+--------+
        |                               |                               |
+-------v-------+              +--------v--------+              +-------v--------+
| RBAC Service  |              | Agent Service   |              | Memory Service|
+---------------+              +--------+--------+              +-------+--------+
                                        |                               |
                              +---------v---------+                     |
                              | Tool Exec Service |                     |
                              +---------+---------+                     |
                                        |                               |
                 +----------------------+----------------------+        |
                 |                      |                      |        |
        +--------v--------+    +--------v--------+    +--------v--------+
        | Browser Service |    | Integration Svc |    | Reporting Svc  |
        +-----------------+    +-----------------+    +----------------+
```

## 2. Service Catalog

| Service | MVP Form | Future Form | Primary Data |
| --- | --- | --- | --- |
| API Gateway | Reverse proxy plus backend routing | Dedicated gateway | Routes, limits |
| Auth Service | Backend module | Independent service | Users, tokens, API keys |
| RBAC Service | Backend module | Independent service | Roles, permissions |
| Workflow Service | Backend module | Independent service | Workflow runs, states |
| Agent Service | Backend module plus workers | Independent service | Agent tasks, messages |
| Memory Service | Backend module | Independent service | Memory records, vectors |
| Tool Execution Service | Backend module plus workers | Independent service | Tool registry, runs |
| Audit Service | Backend module | Append-only service | Audit events |
| Integration Service | Backend adapters | Adapter services | Integration configs |
| Browser Service | Isolated worker | Dedicated service | Browser jobs, artifacts |
| Reporting Service | Backend module | Independent service | Reports, exports |

## 3. Monolith vs Microservices Justification

### Start with Modular Monolith

The first version should keep services in one deployable backend while maintaining strict package boundaries. This keeps local development realistic and avoids distributed-system overhead before product-market and workflow boundaries stabilize.

### Extract First

The first services to extract should be:

1. Browser automation service, because it has a different runtime and higher isolation needs.
2. Tool execution service, because it runs dangerous commands and needs strong sandbox boundaries.
3. Agent orchestration service, because it may need independent scaling.
4. Audit service, because it becomes a security-critical append-only system.

### Keep Together Longer

Keep auth, RBAC, workflow, and core API together until the data model stabilizes.

## 4. Service Communication Matrix

| Source | Target | Best Protocol | Notes |
| --- | --- | --- | --- |
| Frontend | API Gateway | HTTPS REST | Primary product API |
| Frontend | API Gateway | WebSocket | Live workflow and tool output |
| API Gateway | Auth | REST now, gRPC later | Token verification |
| API Gateway | Workflow | REST now | User-driven operations |
| Workflow | Agent Service | Redis Streams | Async agent tasks |
| Agent Service | Memory Service | REST now, gRPC later | Retrieval and writes |
| Agent Service | Tool Execution | Redis Streams | Async, auditable, backpressure |
| Tool Execution | Sandbox Runner | Internal queue command | Avoid direct public API |
| Browser Service | Backend | Redis Streams and WebSocket output | Isolated browser jobs |
| Integration Service | External APIs | HTTPS REST | Security tool APIs |
| Workers | Audit Service | Async event plus DB fallback | Do not lose audit events |
| Services | Observability | OTLP / Prometheus | Metrics and traces |

## 5. Microservice Folder Structure

Recommended future structure:

```text
services/
  api-gateway/
  auth-service/
  rbac-service/
  workflow-service/
  agent-service/
  memory-service/
  tool-execution-service/
  audit-service/
  integration-service/
  browser-automation-service/
  reporting-service/
  shared/
    contracts/
    schemas/
    telemetry/
```

## 6. Backend Module Structure

MVP modular monolith structure:

```text
backend/
  app/
    api/
      routes/
      dependencies/
    core/
      config.py
      logging.py
      telemetry.py
    security/
      auth/
      rbac/
      policies/
      approvals/
    audit/
      models.py
      service.py
    workflows/
      models.py
      state_machine.py
      service.py
    agents/
      dispatcher.py
      contracts.py
    memory/
      service.py
      filters.py
    tools/
      registry.py
      risk.py
      dispatcher.py
    integrations/
      wazuh/
      velociraptor/
      threat_intel/
    workers/
      agent_worker.py
      tool_worker.py
      integration_worker.py
```

## 7. API Gateway Design

API gateway responsibilities:

- TLS termination in production.
- Request routing.
- Authentication edge checks.
- Rate limiting.
- Request ID creation.
- WebSocket routing.
- Basic abuse prevention.
- Optional WAF integration.

Recommended options:

- Local: Traefik or Nginx.
- Enterprise: Kong, Envoy, or cloud-native gateway.
- Kubernetes: Ingress Nginx, Traefik, or Gateway API.

## 8. Authentication Architecture

MVP authentication:

- Email/password or admin-created local users.
- JWT access tokens.
- Refresh token support.
- API keys for integrations.
- Password hashing with Argon2id or bcrypt.

Enterprise authentication:

- OAuth2/OIDC.
- SAML later if needed.
- MFA.
- SSO.
- SCIM provisioning.

Authentication flow:

```text
User Login
   |
   v
Auth Service validates credentials
   |
   v
JWT access token + refresh token issued
   |
   v
API Gateway validates token
   |
   v
Backend performs RBAC and policy checks
```

## 9. Authorization and RBAC Design

RBAC should be enforced at the backend service layer, not only in the UI.

Initial roles:

- Admin.
- SOC Lead.
- Analyst.
- Red Team Operator.
- DFIR Analyst.
- Detection Engineer.
- Viewer.

Permission model:

```text
subject: user or service account
action: read_alert, approve_tool, run_scan, view_audit
resource: incident, workflow, tool, integration, tenant
context: environment, risk_level, scope, time, approval_state
```

Use RBAC for broad permissions and policy checks for contextual decisions.

## 10. Audit Logging Architecture

Audit events should be append-only.

Sources:

- API gateway.
- Auth service.
- RBAC checks.
- Workflow state changes.
- Agent decisions.
- Tool execution requests.
- Approval decisions.
- Integration calls.
- Browser automation activity.
- Admin configuration changes.

Audit event shape:

```json
{
  "event_id": "evt_01",
  "timestamp": "2026-05-26T00:00:00Z",
  "tenant_id": "tenant_default",
  "actor_type": "user",
  "actor_id": "user_01",
  "action": "tool.execution.requested",
  "resource_type": "tool",
  "resource_id": "nmap",
  "risk_level": "medium",
  "decision": "approval_required",
  "trace_id": "trace_01"
}
```

## 11. Plugin and Extension Architecture

Plugins should be adapter-based.

Each plugin should define:

- Manifest.
- Permissions.
- Tool schemas.
- Risk classification.
- Secrets required.
- Execution mode.
- Output schema.
- Audit events.
- Health check.

Recommended plugin layout:

```text
plugins/
  wazuh/
    plugin.yaml
    adapter.py
    schemas.py
    tests/
  nuclei/
    plugin.yaml
    adapter.py
    schemas.py
    tests/
```

Plugin execution must never bypass RBAC, approval, audit, or sandbox controls.

## 12. Frontend Micro-Frontend Strategy

Do not start with micro-frontends. Use a modular Next.js frontend organized by product domain.

Future split points:

- SOC console.
- DFIR console.
- Admin console.
- Reporting console.
- Marketplace console.

Only split when team ownership or deployment needs justify the overhead.
