# GhostForge AI Agent Orchestration

## 1. Agent Communication Flow

GhostForge AI agents should communicate asynchronously through structured workflow events. The orchestrator is responsible for planning, routing, validation, memory retrieval, and policy-aware coordination.

```text
User / Workflow Trigger
        |
        v
+------------------+
| Workflow Service |
+--------+---------+
         |
         | create agent task
         v
+------------------+       retrieve context       +------------------+
| Orchestrator     |----------------------------->| Memory Service   |
| Custom Agent     |<-----------------------------| Qdrant/Postgres  |
| Registry / Orch. |<-----------------------------|                  |
+--------+---------+                              +------------------+
         |
         | route task events
         v
+--------+---------+     +------------------+     +------------------+
| SOC Agent        |     | DFIR Agent       |     | Threat Hunter   |
+------------------+     +------------------+     +------------------+
         |
         | tool request
         v
+------------------+
| Policy / Safety  |
+--------+---------+
         |
         | approved or denied
         v
+------------------+
| Tool Execution   |
+------------------+
```

## 2. Orchestrator Architecture

Roadmap: LangGraph is under evaluation for future stateful workflow orchestration. The current implementation uses a custom Planner → Coordinator → Executor pipeline.

Responsibilities:

- Interpret workflow goal.
- Retrieve relevant memory.
- Select specialized agents.
- Track agent state.
- Validate structured outputs.
- Classify risk.
- Request human approval when required.
- Dispatch tool requests through the execution bus.
- Summarize results.
- Write approved memory.

The orchestrator must not directly execute tools.

## 3. Agent Types

| Agent | Purpose | Risk Profile |
| --- | --- | --- |
| Orchestrator Agent | Plans and routes workflows | Medium |
| SOC Agent | Alert triage and response guidance | Low to medium |
| DFIR Agent | Investigation and evidence workflow | Medium |
| Recon Agent | Authorized discovery planning | Medium to high |
| Threat Hunting Agent | Hunt hypotheses and queries | Low to medium |
| Detection Engineering Agent | Rules and validation guidance | Low to medium |
| Browser Agent | Dashboard automation | Medium |
| Safety Policy Agent | Reviews risk and policy alignment | Critical control |

## 4. Event-Driven Agent Design

Agent work should move through event streams.

Recommended streams:

- `workflow.events`
- `agent.tasks`
- `agent.results`
- `tool.requests`
- `tool.results`
- `approval.requests`
- `audit.events`
- `memory.write_requests`

Example agent task:

```json
{
  "event_type": "agent.task.created",
  "workflow_id": "wf_123",
  "task_id": "task_456",
  "tenant_id": "tenant_default",
  "agent": "soc_agent",
  "objective": "Triage a suspicious authentication alert",
  "risk_level": "low",
  "inputs": {
    "alert_id": "alert_789"
  },
  "trace_id": "trace_abc"
}
```

## 5. Agent State Management

Agent state should be durable and resumable.

State layers:

- In-memory state for active graph execution.
- Redis for short-lived coordination.
- PostgreSQL for durable task and workflow state.
- Qdrant for semantic context and long-term retrieval.

State transition example:

```text
created -> queued -> running -> waiting_for_approval -> approved -> executing_tool -> completed
created -> queued -> running -> denied_by_policy
created -> queued -> running -> failed -> retrying -> failed_permanent
```

## 6. Human Approval Checkpoints

Approval checkpoints must exist before:

- High-risk tool execution.
- External scanning beyond default scope.
- Exploit validation.
- Payload execution.
- Credential testing.
- Production changes.
- Destructive or disruptive actions.

Approval flow:

```text
Agent proposes action
        |
        v
Safety policy classification
        |
        v
Approval request persisted
        |
        v
Human approves or denies
        |
        +--> denied: workflow records rationale
        |
        +--> approved: tool execution job is released
```

## 7. Tool Execution Architecture

All tool execution must pass through the tool execution service.

```text
Agent
  |
  | structured tool request
  v
Tool Policy Engine
  |
  | allow / deny / approval_required
  v
Approval Gate
  |
  | approved
  v
Tool Execution Queue
  |
  v
Sandbox Runner
  |
  v
Tool Container
  |
  v
Captured Output -> Audit -> Memory Filter -> Workflow Result
```

Tool request fields:

- Tool name.
- Version.
- Inputs.
- Target scope.
- Risk level.
- Requested by.
- Agent rationale.
- Expected impact.
- Timeout.
- Network policy.

## 8. Container Isolation Strategy

Tool containers should run with:

- Non-root users.
- Read-only filesystem where possible.
- Resource limits.
- No privileged mode.
- Restricted capabilities.
- Controlled network access.
- Temporary workspace.
- Explicit artifact export.
- Timeout enforcement.
- Per-tool profiles.

Future isolation options:

- Roadmap: Firecracker microVMs for high-risk tools (not yet implemented).
- gVisor or Kata Containers for stronger container isolation.
- Kubernetes network policies for service isolation.

## 9. Memory Architecture

Memory should be policy-controlled.

```text
Agent needs context
        |
        v
Memory query request
        |
        v
RBAC and tenant filter
        |
        v
Qdrant semantic search + PostgreSQL metadata
        |
        v
Context returned with classification labels
```

Memory types:

- Short-term memory: active workflow context.
- Long-term memory: incidents, cases, decisions, playbooks.
- Vector memory: embeddings for semantic retrieval.
- Tool memory: sanitized outputs from previous executions.
- Policy memory: environment rules and safety constraints.

## 10. AI Memory Lifecycle

```text
Input / Tool Output / Analyst Note
        |
        v
Classification
        |
        v
Secret and sensitive data filtering
        |
        v
Approval if required
        |
        v
Metadata enrichment
        |
        v
PostgreSQL record
        |
        v
Embedding generation
        |
        v
Qdrant vector storage
        |
        v
Retrieval with RBAC, tenant, and environment filters
```

Memory write rules:

- Do not store secrets.
- Do not store raw credentials.
- Do not store unnecessary personal data.
- Store provenance and confidence.
- Store tenant and environment scope.
- Support retention policies.

## 11. Browser Automation Isolation Model

Browser automation must run outside core backend services.

```text
Backend Workflow
      |
      | browser job request
      v
Browser Automation Queue
      |
      v
Isolated Browser Worker
      |
      v
Ephemeral Playwright Container
      |
      +--> Screenshots / HAR / extracted data
      |
      v
Artifact Store + Audit Log
```

Browser controls:

- Per-job container.
- Restricted network destinations.
- No shared browser profile by default.
- Secrets injected only for approved jobs.
- Screenshot and artifact capture.
- Prompt injection detection for page content.
- Strict separation between page content and model instructions.

## 12. DFIR Processing Pipeline

```text
Incident Trigger
      |
      v
DFIR Agent
      |
      v
Evidence Collection Plan
      |
      v
Approval Gate if sensitive
      |
      v
Velociraptor / Forensic Tool Adapter
      |
      v
Artifact Collection
      |
      v
Parsing and Normalization
      |
      v
Timeline Construction
      |
      v
IOC Extraction
      |
      v
Case Notes + Memory Write
      |
      v
Report Generation
```

## 13. Threat Hunting Workflow

```text
Hunt Objective
      |
      v
Threat Hunting Agent
      |
      v
Hypothesis Generation
      |
      v
Telemetry Source Selection
      |
      v
Query Generation
      |
      v
Human Review for sensitive queries
      |
      v
Execute query through integration adapter
      |
      v
Analyze results
      |
      v
Detection recommendations
      |
      v
Memory and report update
```

## 14. Red Team Workflow

```text
Authorized Scope
      |
      v
Recon Agent
      |
      v
Plan discovery actions
      |
      v
Scope and risk validation
      |
      v
Approval if medium or high risk
      |
      v
Sandboxed tool execution
      |
      v
Findings normalization
      |
      v
Detection validation request
      |
      v
Purple-team report
```

## 15. Blue Team Workflow

```text
SIEM Alert
   |
   v
SOC Agent
   |
   v
Alert normalization
   |
   v
IOC enrichment
   |
   v
MITRE mapping
   |
   v
Severity and confidence scoring
   |
   v
Recommended response
   |
   v
Analyst decision
   |
   v
Case update and memory write
```

## 16. Purple Team Collaboration Workflow

```text
Detection Gap
      |
      v
Detection Engineering Agent
      |
      v
Proposed rule / analytic
      |
      v
Red Team simulation plan
      |
      v
Approval and sandbox execution
      |
      v
Blue Team detection validation
      |
      v
Rule tuning
      |
      v
Coverage report
      |
      v
Lessons learned stored in memory
```

## 17. Orchestration Folder Structure

```text
orchestration/
  graphs/
    soc_triage_graph.py
    threat_hunt_graph.py
    red_team_validation_graph.py
    dfir_graph.py
  nodes/
    retrieve_memory.py
    classify_risk.py
    request_approval.py
    dispatch_tool.py
    summarize_result.py
  policies/
    action_risk_matrix.yaml
    approval_rules.yaml
  contracts/
    agent_task.schema.json
    agent_result.schema.json
```

## 18. Agents Folder Structure

```text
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
    prompts/
    schemas/
    tools/
    evaluators/
```
