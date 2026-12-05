# GhostForge AI Security Architecture

## 1. Security Architecture Overview

GhostForge AI must treat security controls as product architecture, not implementation details. The platform coordinates AI, security tools, browser automation, and sensitive operational data, so every path must be authenticated, authorized, isolated, logged, and observable.

```text
User / Analyst
     |
     v
TLS + API Gateway + Rate Limits
     |
     v
Authentication
     |
     v
RBAC + Policy Engine
     |
     v
Workflow / Agent Control Plane
     |
     v
Approval Gate for risky actions
     |
     v
Sandboxed Execution Plane
     |
     v
Audit + Observability + Memory Filtering
```

## 2. Zero-Trust Architecture Principles

Mandatory principles:

- Verify every user, service, agent, and worker.
- Authorize every action at the backend.
- Treat AI agents as untrusted planners, not trusted executors.
- Treat browser page content as untrusted input.
- Treat tool output as untrusted until parsed and validated.
- Restrict network access by service and execution profile.
- Use least privilege credentials.
- Log security-relevant activity.
- Fail closed when policy is missing.

## 3. Security Boundary Diagram

```text
+--------------------------------------------------------------------------------+
|                              Tenant / Organization                              |
|                                                                                |
|  +---------------------+        +---------------------+                         |
|  | User Boundary       |        | Admin Boundary      |                         |
|  | Analysts, Operators |        | Config, RBAC, Keys  |                         |
|  +----------+----------+        +----------+----------+                         |
|             |                              |                                    |
|             v                              v                                    |
|  +--------------------------------------------------------------------------+  |
|  | API Boundary: Gateway, auth, rate limits, request validation              |  |
|  +-----------------------------------+--------------------------------------+  |
|                                      |                                         |
|                                      v                                         |
|  +--------------------------------------------------------------------------+  |
|  | Control Plane Boundary: workflows, approvals, audit, policy, RBAC         |  |
|  +----------------------+-----------------------+---------------------------+  |
|                         |                       |                              |
|                         v                       v                              |
|  +-----------------------------+     +--------------------------------------+  |
|  | AI Orchestration Boundary   |     | Data Boundary                         |  |
|  | agents, graph state         |     | PostgreSQL, Redis, Qdrant, artifacts  |  |
|  +-------------+---------------+     +--------------------------------------+  |
|                |                                                               |
|                v                                                               |
|  +--------------------------------------------------------------------------+  |
|  | Execution Boundary: isolated workers, browser containers, tool sandboxes  |  |
|  +--------------------------------------------------------------------------+  |
|                                                                                |
+--------------------------------------------------------------------------------+
```

## 4. Authentication Architecture

MVP:

- Local user accounts.
- Hashed passwords with Argon2id or bcrypt.
- JWT access tokens.
- Refresh tokens.
- API keys for service and integration access.

Enterprise:

- OIDC.
- OAuth2.
- SSO.
- MFA.
- SCIM user provisioning.

Authentication must be separate from authorization. A valid token does not imply permission to execute a workflow or tool.

## 5. Authorization and RBAC Design

RBAC roles:

- Admin.
- SOC Lead.
- Analyst.
- Red Team Operator.
- DFIR Analyst.
- Detection Engineer.
- Viewer.

Access decisions should evaluate:

- User role.
- Tenant.
- Environment.
- Workflow type.
- Tool risk.
- Target scope.
- Approval state.
- Time and rate limits.

Example policy:

```text
IF action = run_external_scan
AND environment = production
THEN require role = Red Team Operator
AND require approval from SOC Lead or Admin
AND require target in approved scope
```

## 6. Human Approval Safety Model

High-risk actions require explicit approval.

Approval object:

```text
approval_id
tenant_id
workflow_id
requested_by_user_id
requested_by_agent_id
action_type
tool_name
target_scope
risk_level
rationale
expected_impact
expires_at
decision
approved_by
decision_reason
created_at
decided_at
```

Approval states:

```text
requested -> approved -> executed
requested -> denied
requested -> expired
requested -> cancelled
```

## 7. Audit Logging Architecture

Audit logging must be append-only and queryable.

Required audit categories:

- Authentication events.
- Authorization decisions.
- Approval requests and decisions.
- Agent task creation and completion.
- Tool execution requests and results.
- Browser automation sessions.
- Integration calls.
- Secret access.
- Admin configuration changes.
- Policy denials.

Production hardening:

- Append-only storage.
- Hash chaining or external log sink later.
- Retention policy.
- Export to SIEM.
- Tamper alerts.

## 8. Secrets Management Strategy

Local:

- `.env` files not committed.
- `.env.example` committed.

Lab and production:

- Docker secrets.
- Vault.
- Cloud secret managers.
- Kubernetes Secrets encrypted at rest.

Rules:

- Never store secrets in prompts.
- Never write secrets into vector memory.
- Redact secrets from logs.
- Scope credentials by integration and tenant.
- Rotate credentials.
- Separate local, lab, staging, and production credentials.

## 9. Rate Limiting and Abuse Prevention

Rate limiting should exist at several layers:

- API Gateway per user, token, IP, and tenant.
- Auth endpoint brute-force protection.
- Workflow creation limits.
- Agent task concurrency limits.
- Tool execution concurrency limits.
- Browser session limits.
- External API quota controls.

Abuse prevention:

- Deny suspicious tool targets.
- Enforce approved scan scopes.
- Timeout long-running jobs.
- Limit output size.
- Detect prompt injection attempts.
- Alert on repeated policy denials.

## 10. Container Isolation Strategy

Sandboxed execution requirements:

- Non-root containers.
- No privileged containers.
- Dropped Linux capabilities.
- Read-only root filesystem where possible.
- Resource quotas.
- Temporary volumes.
- Explicit output artifacts.
- Network deny by default for high-risk tools.
- Allowlist network destinations when needed.
- Per-tool security profile.

Roadmap (not yet implemented):

- Firecracker microVMs.
- gVisor.
- Kata Containers.

## 11. Browser Automation Security

Browser automation is high risk because web pages can contain hostile content and prompt injection attempts.

Controls:

- Run Playwright in isolated containers.
- Use ephemeral browser profiles.
- Restrict network access.
- Separate page text from system instructions.
- Sanitize extracted content.
- Avoid storing raw cookies.
- Capture artifacts for audit.
- Require approval for sensitive dashboard actions.

## 12. Secure Service Communication

Local:

- Docker network segmentation.
- Service names on private Docker networks.
- No public database ports unless needed for development.

Production:

- TLS everywhere.
- mTLS for internal services where practical.
- Network policies.
- Short-lived service credentials.
- Service-to-service authorization.
- Centralized certificate management.

## 13. Security Testing Requirements

Required tests:

- RBAC permission tests.
- Approval gate tests.
- Tool sandbox policy tests.
- Audit log creation tests.
- Secret redaction tests.
- Prompt injection regression tests.
- Browser isolation tests.
- API authorization tests.
- Container scanning.
- Dependency scanning.

## 14. Threat Model Summary

Primary risks:

- AI agent requests unsafe action.
- User abuses tool execution.
- Prompt injection through browser or documents.
- Secret leakage into logs or memory.
- Sandbox escape.
- Integration credential compromise.
- Multi-tenant data leakage in future SaaS.
- Audit log tampering.

Primary controls:

- Human approval.
- RBAC and policy engine.
- Sandboxed execution.
- Memory filtering.
- Secret redaction.
- Network restrictions.
- Audit immutability.
- Tenant scoping.
