# GhostForge AI System Architecture

## 1. High-Level System Architecture

GhostForge AI is an autonomous purple-team AI operations platform built around secure workflow orchestration, asynchronous agent collaboration, isolated tool execution, memory systems, and audit-first cybersecurity operations.

> **Audit note (2026-07-27):** This document previously referenced LangGraph, CrewAI, Kafka, and Firecracker as currently implemented features. The architecture diagram and tables below have been corrected to mark these as roadmap/under-evaluation items. The current implementation uses a custom `BaseAgent` → `AgentRegistry` → `Orchestrator` pattern. The design notes remain valid as future migration targets. See `README.md` for the actual technology stack.

The platform should start as a modular monolith with service boundaries that can evolve into microservices. This gives the project startup-speed development while preserving enterprise-grade architecture.

```text
                              +-----------------------------+
                              |        Frontend UI           |
                              | Next.js SOC / DFIR / PT Ops  |
                              +--------------+--------------+
                                             |
                                      HTTPS / WebSocket
                                             |
+-----------------------------+--------------v--------------+-----------------------------+
|                             |        API Gateway           |                             |
|                             | Rate limits / auth edge      |                             |
|                             +--------------+--------------+                             |
|                                            |                                            |
|                                  Internal HTTPS / gRPC                                  |
|                                            |                                            |
|        +-----------------------------------v-----------------------------------+        |
|        |                            Backend Core                               |        |
|        | Auth | RBAC | Workflows | Approvals | Audit | Integrations | APIs     |        |
|        +------+-----+------------+-----------+-------+--------------+----------+        |
|               |     |            |           |       |              |                   |
|               |     |            |           |       |              |                   |
|        +------v-----v------------v-----------v-------v--------------v----------+        |
|        |                         Event and Task Layer                          |        |
|        | Redis Streams / RabbitMQ now, Kafka optional at high scale (roadmap) |        |
|        +------+------------------+-------------------+-------------------------+        |
|               |                  |                   |                                  |
|       +-------v--------+ +-------v--------+ +--------v---------+                        |
|       | Agent Runtime  | | Worker Runtime | | Browser Runtime  |                        |
|       | Custom Agent  | | Tool dispatch  | | Playwright       |                        |
|       | (AgentRegistry)| | async jobs     | | isolated         |                        |
|       | LangGraph/Crew | |                | |                  |                        |
|       | AI under eval  | |                | |                  |                        |
|       | (not yet impl) | |                | |                  |                        |
|       +-------+--------+ +-------+--------+ +--------+---------+                        |
|               |                  |                   |                                  |
|               |                  |                   |                                  |
|       +-------v------------------v-------------------v---------+                        |
|       |                    Sandbox Execution Plane              |                        |
|       | Docker containers / Firecracker (roadmap) / network policy |                    |
|       +--------------------------+------------------------------+                        |
|                                  |                                                       |
|              +-------------------v---------------------+                                 |
|              |        Cybersecurity Tool Adapters       |                                 |
|              | Wazuh | Velociraptor | Nmap | Nuclei     |                                 |
|              | Sigma | MISP | OTX | AbuseIPDB           |                                 |
|              +------------------------------------------+                                 |
|                                                                                          |
| +----------------+ +----------------+ +----------------+ +----------------+              |
| | PostgreSQL     | | Redis          | | Qdrant         | | Object Storage |              |
| | durable state  | | cache / queues | | vector memory  | | artifacts      |              |
| +----------------+ +----------------+ +----------------+ +----------------+              |
+------------------------------------------------------------------------------------------+
```

## 2. Architecture Goals

- Separate reasoning from execution.
- Keep policy enforcement outside AI model control.
- Make every security-relevant action auditable.
- Execute dangerous tools only in isolated sandboxes.
- Support asynchronous workflows and long-running jobs.
- Support local, hybrid, enterprise, and future SaaS deployments.
- Keep integrations modular and replaceable.
- Preserve security memory across workflows.
- Prepare for Kubernetes without requiring Kubernetes for the MVP.

## 3. Recommended Communication Technologies

| Communication Path | Recommended Technology | Reason |
| --- | --- | --- |
| Frontend to API Gateway | REST over HTTPS | Stable, simple, compatible with enterprise proxies |
| Frontend live updates | WebSockets | Real-time job progress, agent events, alerts |
| API Gateway to backend services | REST now, gRPC later | REST improves early iteration; gRPC fits mature service mesh |
| Backend to workflow queue | Redis Streams initially | Simple local deployment and strong async pattern |
| High-volume event streaming | Kafka later | Better for enterprise event retention and scale |
| Task dispatch to workers | Redis Queue or Celery over Redis | Practical MVP worker model |
| Agent event communication | Redis Streams initially | Ordered workflow events with consumer groups |
| Tool execution request | Queue message plus backend policy record | Keeps tool execution asynchronous and auditable |
| Internal service-to-service at scale | gRPC with mTLS | Strong contracts and efficient internal traffic |
| Integration callbacks | REST webhooks | Common pattern for security tools |
| Browser automation control | Queue commands, WebSocket output stream | Keeps browser runtime isolated from core services |

### Protocol Decision Guide

| Technology | Best Use in GhostForge AI | Recommendation |
| --- | --- | --- |
| REST | User-facing APIs, integrations, admin actions | Primary external API style |
| WebSockets | Live workflow status, agent activity, tool output streaming | Use for real-time UI updates |
| gRPC | Mature internal service-to-service communication | Add after service boundaries stabilize |
| Redis Pub/Sub | Lightweight local broadcast events | Use sparingly; prefer Redis Streams for durable workflow events |
| Redis Streams | Agent tasks, workflow events, tool queues in MVP | Best initial event backbone |
| RabbitMQ | Reliable task queues and routing when Redis is not enough | Strong option for production queueing |
| Kafka | High-volume enterprise event streaming and long retention | Future enterprise scale option |

## 4. Event-Driven Architecture Design

GhostForge AI should use event-driven workflows for long-running, multi-agent, and tool-heavy operations. User requests create durable workflow records first, then publish events for asynchronous workers.

```text
API Request
    |
    v
Create durable workflow/task state in PostgreSQL
    |
    v
Publish event to stream or queue
    |
    +--> Agent worker
    +--> Tool worker
    +--> Browser worker
    +--> Integration worker
    +--> Reporting worker
    |
    v
Workers emit result events
    |
    v
Workflow service updates state
    |
    v
Frontend receives WebSocket update
```

Core event topics or streams:

- `workflow.events`
- `agent.tasks`
- `agent.results`
- `tool.requests`
- `tool.results`
- `approval.requests`
- `approval.decisions`
- `browser.jobs`
- `integration.jobs`
- `audit.events`
- `memory.write_requests`

Event rules:

- Persist important state before publishing events.
- Include `tenant_id`, `workflow_id`, `trace_id`, and `risk_level`.
- Make workers idempotent where practical.
- Never treat an event as authorization by itself.
- Send audit events for security-sensitive transitions.

## 5. Monolith vs Microservices Justification

### Recommended Starting Pattern

Start with a modular monolith backed by shared infrastructure and strict internal module boundaries.

### Why Not Full Microservices First

Full microservices too early would add operational complexity before the platform has stable domain boundaries. It would require service discovery, distributed tracing, network policy, independent deployments, contract testing, and more complicated local development.

### Why Not a Simple Monolith

A simple monolith would make it too easy to mix concerns such as agents, audit, tool execution, RBAC, and integrations. That would create security and scaling problems later.

### Best Path

Build a modular monolith with microservice-ready boundaries:

- `auth`
- `rbac`
- `audit`
- `workflow`
- `agent_runtime`
- `memory`
- `tool_execution`
- `integrations`
- `browser_automation`
- `reporting`

Split modules into services only when scale, security isolation, or team ownership demands it.

## 6. Recommended Architecture Pattern

GhostForge AI should use a layered, event-driven, policy-enforced architecture.

```text
Presentation Layer
  Next.js UI, dashboards, chat, workflow consoles

API Layer
  API gateway, REST APIs, WebSocket event streaming

Control Plane
  Auth, RBAC, approvals, workflow state, audit, policies

AI Orchestration Plane
  Orchestrator, specialized agents, state graphs, memory retrieval

Execution Plane
  Workers, tool runners, browser automation, sandbox containers

Data Plane
  PostgreSQL, Redis, Qdrant, object/artifact storage

Integration Plane
  Wazuh, Velociraptor, Sigma, MISP, OTX, AbuseIPDB, Nmap, Nuclei
```

## 7. Service Responsibility Map

| Domain | Responsibility | Split Later? |
| --- | --- | --- |
| API Gateway | Routing, rate limiting, auth edge | Yes |
| Auth Service | Login, tokens, API keys, MFA later | Yes |
| RBAC Service | Roles, permissions, policy checks | Yes |
| Workflow Service | Workflow lifecycle and state | Yes |
| Agent Orchestrator | Custom (BaseAgent + AgentRegistry) — LangGraph under evaluation | Yes (custom impl) |
| Memory Service | Retrieval, writes, memory policy | Yes |
| Tool Execution Service | Tool queueing, approvals, sandbox dispatch | Yes |
| Audit Service | Immutable security event logging | Yes |
| Integration Services | Wazuh, DFIR, TI, scanning adapters | Yes |
| Browser Automation Service | Playwright runtime isolation | Yes |
| Reporting Service | Case reports and executive summaries | Later |

## 8. Frontend Architecture

The frontend should be a domain-oriented Next.js application.

Primary views:

- SOC dashboard.
- Alert triage queue.
- Incident workspace.
- Agent activity console.
- Workflow builder.
- Approval queue.
- Tool execution monitor.
- Threat hunting workspace.
- Detection engineering workspace.
- Red-team simulation workspace.
- DFIR investigation workspace.
- Audit log explorer.
- Administration and RBAC.

Frontend communication:

- REST for data fetches and mutations.
- WebSockets for workflow events, tool output, and agent status.
- Strict role-aware route guards.
- No secrets stored in browser storage except short-lived tokens if unavoidable.

## 9. Backend Architecture

The backend should be FastAPI-based and domain modular.

Core backend modules:

- `api`: route definitions.
- `core`: configuration, dependency injection, service bootstrap.
- `security`: auth, RBAC, policy checks.
- `audit`: append-only audit events.
- `workflows`: workflow models and state transitions.
- `agents`: agent task request interfaces.
- `memory`: memory read/write APIs.
- `tools`: tool registry and execution requests.
- `integrations`: external adapters.
- `workers`: async task consumers.

Backend principles:

- All high-risk actions pass through policy checks.
- All tool executions create audit events.
- Agent requests are structured and validated.
- Workflow state is durable.
- Long-running work is asynchronous.

## 10. Database Architecture

PostgreSQL should store durable operational state.

Recommended core tables:

- `users`
- `roles`
- `permissions`
- `user_roles`
- `api_keys`
- `tenants` for future SaaS readiness
- `environments`
- `workflows`
- `workflow_runs`
- `workflow_events`
- `agent_tasks`
- `agent_messages`
- `approval_requests`
- `tool_registry`
- `tool_executions`
- `integration_configs`
- `memory_records`
- `audit_events`
- `incidents`
- `alerts`
- `cases`
- `reports`

Use migrations from the beginning. Add `tenant_id` where future multi-tenancy will matter, even if MVP uses a single default tenant.

## 11. Vector Database Design

Qdrant should store semantic cybersecurity memory.

Recommended collections:

- `incident_memory`
- `threat_intel_memory`
- `workflow_memory`
- `detection_memory`
- `tool_output_memory`
- `knowledge_base`

Recommended metadata:

- `tenant_id`
- `environment`
- `source_type`
- `source_id`
- `classification`
- `created_by`
- `created_at`
- `tags`
- `mitre_techniques`
- `confidence`
- `retention_policy`

Never store raw secrets, credentials, or unfiltered sensitive payloads in vector memory.

## 12. Redis Usage Design

Redis should support fast operational coordination.

Recommended uses:

- Cache common API lookups.
- Session and token denylist cache.
- Rate limiting counters.
- Agent task streams.
- Workflow event streams.
- Worker queues.
- Temporary tool output buffering.
- Distributed locks for workflow transitions.

Use Redis Streams for ordered workflow and agent events. Use separate logical streams for security domains.

## 13. Queue and Task Processing Architecture

```text
Backend API
  |
  | creates durable task row
  v
PostgreSQL
  |
  | publishes task event
  v
Redis Stream / RabbitMQ
  |
  +--> Agent Worker
  +--> Tool Worker
  +--> Integration Worker
  +--> Browser Worker
  +--> Reporting Worker
```

Workers should be idempotent where practical. Every job should include:

- `job_id`
- `workflow_id`
- `tenant_id`
- `requested_by`
- `risk_level`
- `policy_context`
- `trace_id`

## 14. Security Boundary Diagram

```text
Internet / User Network
        |
        v
+-------------------+
| Public Edge       |
| TLS / WAF / Rate  |
+---------+---------+
          |
          v
+-------------------+        +----------------------+
| API Gateway       |        | Frontend Static App  |
| Auth edge         |        | No privileged access |
+---------+---------+        +----------------------+
          |
          v
+-------------------+
| Control Plane     |
| Auth/RBAC/Audit   |
| Approvals/Policy  |
+---------+---------+
          |
          v
+-------------------+
| Orchestration     |
| Agents/Workflows  |
+---------+---------+
          |
          v
+-------------------+      Network-restricted boundary
| Execution Plane   |--------------------------------+
| Workers/Sandboxes |                                |
+---------+---------+                                |
          |                                          |
          v                                          v
+-------------------+                    +----------------------+
| Security Tools    |                    | External Integrations|
| Isolated runners  |                    | Scoped credentials   |
+-------------------+                    +----------------------+
```

## 15. Enterprise Readiness Checklist

- RBAC from MVP.
- Human approval gates from MVP.
- Audit logging from MVP.
- Tool sandboxing from MVP.
- Environment separation from MVP.
- Containerized services from MVP.
- Health checks and metrics from MVP.
- Secrets externalized from MVP.
- Tenant-aware data model where practical.
- OpenAPI contracts generated from backend APIs.
