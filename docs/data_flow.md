# GhostForge AI Data Flow and Workflow Diagrams

## 1. Core Data Flow

```text
User Action
   |
   v
Frontend UI
   |
   v
API Gateway
   |
   v
Backend API
   |
   +--> Auth / RBAC decision
   |
   +--> Workflow state stored in PostgreSQL
   |
   +--> Event published to Redis Stream
   |
   v
Agent / Worker consumes event
   |
   +--> Memory retrieval from Qdrant + PostgreSQL
   |
   +--> Integration call or tool request
   |
   +--> Audit event written
   |
   v
Result returned to workflow
   |
   v
Frontend receives update by WebSocket
```

## 2. Alert Triage Data Flow

```text
Wazuh Alert
   |
   v
Integration Adapter
   |
   v
Alert Normalizer
   |
   v
PostgreSQL alert record
   |
   v
SOC Agent task
   |
   +--> IOC enrichment
   +--> MITRE mapping
   +--> Memory retrieval
   +--> Severity scoring
   |
   v
Analyst Review
   |
   v
Case update + audit event + memory write
```

## 3. Tool Execution Data Flow

```text
Agent proposes tool action
        |
        v
Tool request schema validation
        |
        v
RBAC and policy check
        |
        +--> denied: audit event + workflow update
        |
        +--> approval required: approval queue
        |
        +--> allowed: queue execution
                              |
                              v
                    Sandbox runner
                              |
                              v
                    Tool container
                              |
                              v
                    Output capture
                              |
                              v
                    Parser / normalizer
                              |
                              v
                    Audit + artifact + memory filter
```

## 4. Human Approval Data Flow

```text
High-risk action request
        |
        v
Approval request persisted
        |
        v
Notification to approver
        |
        v
Approver reviews target, rationale, impact, policy
        |
        +--> Deny
        |      |
        |      v
        |   Workflow records denial
        |
        +--> Approve
               |
               v
            Execution job released
               |
               v
            Result audited
```

## 5. Incident Workflow Diagram

```text
Alert or manual incident
        |
        v
Create incident case
        |
        v
SOC Agent initial triage
        |
        v
DFIR Agent evidence plan
        |
        v
Approval for sensitive collection
        |
        v
Artifact collection through adapters
        |
        v
Timeline and IOC extraction
        |
        v
Threat intelligence enrichment
        |
        v
Containment recommendations
        |
        v
Analyst decision
        |
        v
Report and memory update
```

## 6. Threat Hunting Workflow

```text
Hunt objective
      |
      v
Generate hypothesis
      |
      v
Select telemetry sources
      |
      v
Generate queries
      |
      v
Review and approve sensitive queries
      |
      v
Execute through SIEM/EDR adapter
      |
      v
Analyze result set
      |
      v
Create findings
      |
      v
Recommend detection or closure
      |
      v
Store hunt memory
```

## 7. Red Team Workflow

```text
Authorized engagement scope
        |
        v
Recon plan
        |
        v
Scope validation
        |
        v
Approval checkpoint
        |
        v
Sandboxed recon tools
        |
        v
Findings normalization
        |
        v
Adversary simulation plan
        |
        v
Approval checkpoint
        |
        v
Controlled simulation
        |
        v
Detection validation
```

## 8. Blue Team Workflow

```text
Telemetry / alert
      |
      v
Normalize
      |
      v
Enrich
      |
      v
Correlate with memory
      |
      v
Score severity and confidence
      |
      v
Recommend response
      |
      v
Analyst action
      |
      v
Case closure or escalation
```

## 9. Purple Team Collaboration Workflow

```text
Detection gap or attack technique
        |
        v
Detection Engineering Agent drafts rule
        |
        v
Red Team Agent proposes simulation
        |
        v
Human approval
        |
        v
Controlled execution in sandbox/lab
        |
        v
Blue Team validates telemetry
        |
        v
Rule tuning
        |
        v
Coverage report
        |
        v
Lessons learned memory
```

## 10. AI Memory Lifecycle

```text
Raw input
   |
   v
Classify source and sensitivity
   |
   v
Redact secrets and sensitive values
   |
   v
Attach metadata
   |
   v
Store durable record in PostgreSQL
   |
   v
Generate embedding
   |
   v
Store vector in Qdrant
   |
   v
Retrieve with tenant, RBAC, and environment filters
```

## 11. Data Classification

Recommended classifications:

- Public.
- Internal.
- Confidential.
- Restricted.
- Secret.

Restricted and secret data should not be sent to external AI APIs unless an enterprise policy explicitly allows it.

## 12. Data Retention

Recommended default retention:

- Audit logs: long retention, environment-specific.
- Tool outputs: limited retention unless attached to a case.
- Browser artifacts: short retention unless preserved.
- Memory records: retention by classification.
- Incident reports: long retention.
- Debug logs: short retention.
