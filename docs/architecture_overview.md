# GhostForge AI Architecture Overview

## 1. Recommended Architecture Pattern

GhostForge AI should use a modular monorepo with domain-oriented services and clear internal boundaries.

Recommended pattern:

- API-first backend.
- Event-driven workflow execution.
- Policy-controlled tool execution bus.
- Multi-agent orchestration layer.
- Isolated integration adapters.
- Central audit and memory services.
- Container-first infrastructure.

The backend should be the authority for identity, authorization, workflow state, policy, approvals, audit logging, and tool execution. Agents should reason and plan, but they should not bypass platform controls.

## 2. High-Level Components

```text
User Interface
  |
  v
Backend API
  |
  |-- Auth and RBAC
  |-- Workflow API
  |-- Agent API
  |-- Memory API
  |-- Integration API
  |-- Approval API
  |-- Audit API
  |
  v
Agent Orchestration Layer
  |
  |-- Orchestrator Agent
  |-- SOC Agent
  |-- DFIR Agent
  |-- Recon Agent
  |-- Threat Hunting Agent
  |-- Detection Engineering Agent
  |-- Browser Agent
  |-- Safety Policy Agent
  |
  v
Tool Execution Bus
  |
  |-- Policy validation
  |-- Human approval checks
  |-- Job queue
  |-- Container sandbox
  |-- Output streaming
  |-- Audit logging
```

## 3. Repository Structure

```text
ghostforge-ai/
  README.md
  backend/
    app/
      api/
      core/
      db/
      models/
      schemas/
      services/
      workers/
      security/
      audit/
      workflows/
      integrations/
      main.py
    tests/
  frontend/
    app/
    components/
    lib/
    styles/
    tests/
  agents/
    orchestrator/
    soc/
    dfir/
    recon/
    threat_hunting/
    detection_engineering/
    browser/
    safety/
    shared/
  memory/
    embeddings/
    vector_store/
    retrieval/
    policies/
  integrations/
    wazuh/
    velociraptor/
    misp/
    otx/
    abuseipdb/
    sigma/
    nuclei/
    nmap/
    playwright/
  security/
    policies/
    rbac/
    approvals/
    sandbox_profiles/
    threat_models/
  sandbox/
    docker/
    tool_runner/
    profiles/
  infra/
    docker/
    compose/
    kubernetes/
    nginx/
    monitoring/
  tests/
    integration/
    security/
    e2e/
    fixtures/
  docs/
    project_vision.md
    security_principles.md
    architecture_overview.md
    development_standards.md
  scripts/
  .github/
    workflows/
```

## 4. Backend APIs

The backend should be built with FastAPI.

Initial API domains:

- `/auth`
- `/users`
- `/roles`
- `/agents`
- `/workflows`
- `/tools`
- `/memory`
- `/integrations`
- `/approvals`
- `/audit`
- `/health`

Backend responsibilities:

- Authentication and authorization.
- Agent task lifecycle.
- Workflow orchestration state.
- Approval enforcement.
- Tool execution dispatch.
- Memory read/write policy.
- Integration credential control.
- Audit logging.

## 5. AI Agent Layer

Roadmap: LangGraph is under evaluation for future stateful workflow coordination. CrewAI is under evaluation for future specialized role-based agents. The current implementation uses a custom BaseAgent → AgentRegistry → Orchestrator pattern.

Initial agents:

- Orchestrator Agent: plans tasks and routes work.
- SOC Agent: triages alerts and recommends response.
- DFIR Agent: supports investigation and timelines.
- Recon Agent: plans authorized reconnaissance.
- Threat Hunting Agent: generates hunt hypotheses.
- Detection Engineering Agent: recommends and validates detections.
- Browser Agent: automates approved web workflows.
- Safety Policy Agent: reviews proposed actions against policy.

Agents communicate through structured messages, not free-form hidden behavior.

Example message:

```json
{
  "task_id": "task_01",
  "workflow_id": "wf_01",
  "assigned_agent": "soc_agent",
  "risk_level": "low",
  "objective": "Analyze Wazuh alert and enrich indicators",
  "inputs": {
    "alert_id": "12345"
  }
}
```

## 6. Memory Architecture

Memory layers:

- Session memory: current workflow context.
- Operational memory: incidents, cases, decisions, tool results.
- Semantic memory: embeddings and retrieval using Qdrant.
- Policy memory: safety rules and environment constraints.

Memory writes must be filtered for secrets and sensitive data.

## 7. Tool Integration Architecture

Every external tool should be wrapped as an adapter.

Adapter requirements:

- Structured input schema.
- Structured output schema.
- Risk classification.
- Required permissions.
- Execution environment.
- Timeout and resource limits.
- Audit events.

No agent should call tools directly without backend policy enforcement.

## 8. Monorepo vs Multi-Repo Analysis

### Monorepo Advantages

- Faster early development.
- Easier shared contracts.
- Unified local development.
- One documentation source.
- Easier Docker Compose orchestration.
- Consistent standards across backend, agents, frontend, and infra.

### Monorepo Disadvantages

- Can become large.
- Requires clear ownership boundaries.
- CI can become slower without proper path filters.

### Multi-Repo Advantages

- Stronger separation for mature teams.
- Independent release cycles.
- Clearer security boundaries for sensitive components.

### Multi-Repo Disadvantages

- Slower early iteration.
- More dependency coordination.
- More operational overhead.
- Harder local onboarding.

### Recommendation

Start with a monorepo. Split later only when a component has independent ownership, release cadence, or security requirements.

## 9. Deployment Architecture

Initial services:

- Backend API.
- Frontend UI.
- PostgreSQL.
- Redis.
- Qdrant.
- Worker process.
- Tool sandbox runner.
- Optional Wazuh and Velociraptor integrations.
- Monitoring stack.

Deployment stages:

- Local Docker Compose.
- Lab Docker Compose.
- Cloud VM with reverse proxy.
- Kubernetes for enterprise.
- SaaS control plane later.

## 10. Scalability Model

Scalability should come from:

- Stateless backend API instances.
- Worker queues for long-running jobs.
- Redis-backed task coordination.
- PostgreSQL for durable state.
- Qdrant for semantic memory.
- Horizontally scalable tool runners.
- Separate integration workers for heavy tools.

## 11. Future SaaS Readiness

Design for future SaaS by keeping:

- Tenant IDs in core data models when practical.
- Environment-specific secrets.
- RBAC and audit logs as first-class systems.
- Integration credentials isolated by organization.
- Workflow state scoped by tenant.
- Tool execution scoped by policy and environment.
