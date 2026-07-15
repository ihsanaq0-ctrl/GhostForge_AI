# GhostForge Orchestrator Core — Architecture & Implementation

## Overview

The **Orchestrator Core** is the central decision-making brain of GhostForge AI, managing the full lifecycle of security operations tasks from intake through execution, outcome collection, and memory storage.

Instead of agents independently deciding actions:
```
Agent → Tool
```

The architecture becomes:
```
Task
  ↓
Orchestrator (Context Retrieval → Plan → Execute → Store)
  ↓
Agent
  ↓
Tool Manager
  ↓
Tool
```

---

## Architecture Components

### 1. **Task Intake & Normalization**
- Receives various task types: `ALERT`, `INVESTIGATION`, `THREAT_HUNT`, `INCIDENT_RESPONSE`, `FORENSICS`, `THREAT_INTEL`, `RED_TEAM`, `VULNERABILITY_ASSESSMENT`
- Normalizes into `OrchestrationTask` schema
- Generates unique `task_id` (UUID)

### 2. **Context Retrieval (RAG)**
- **PlanningEngine.retrieve_context()** queries Qdrant vector database
- Retrieves:
  - Similar investigations
  - Relevant skills/playbooks
  - Threat intelligence
  - Organizational knowledge
- Enables "have we seen this before?" decision-making

### 3. **Decision Planning**
- **PlanningEngine.create_plan()** generates execution plan
- **Generates `decision_id` immediately** (before execution begins)
- Selects agents based on task type and capabilities
- Generates plan steps with dependencies
- Determines execution strategy: `SEQUENTIAL` | `PARALLEL` | `HYBRID`
- Scores plan confidence (0.0–1.0)

### 4. **Agent Selection**
- Uses **AgentRegistry** to find agents by capability
- Supports single-agent and multi-agent workflows
- Maps TaskType to required capabilities:
  - `INVESTIGATION` → BlueTeamAgent, DFIRAgent
  - `THREAT_INTEL` → ThreatIntelAgent
  - etc.

### 5. **Tool Execution Coordination**
- **ExecutionEngine** dispatches based on execution strategy
- **SEQUENTIAL**: Steps run in order, stops on failure
- **PARALLEL**: All steps run concurrently via `asyncio.gather()`
- **HYBRID**: Dependency-aware scheduling with parallel groups
- Calls agent via **Agent Registry** (never directly calls tools)
- Agent internally routes through **Tool Manager**

### 6. **Outcome Collection**
- Collects:
  - Tool execution results
  - Agent findings
  - Confidence scores
  - Recommendations
- Aggregates into single `OrchestrationResult`

### 7. **Memory Creation & Storage**
Completed orchestrations create three memory types:

- **Decision Memory** (DECISION)
  - High-confidence decisions (≥0.7)
  - Audit trail for future analysis
  
- **Investigation Memory** (INVESTIGATION)
  - Task findings, recommendations, results
  - Full execution context
  
- **Skill Memory** (SKILL)
  - Successful workflows with confidence ≥0.85
  - Becomes reusable playbook for future tasks

---

## Trace Chain Architecture

Every orchestration task maintains a **complete trace chain** for auditability and learning:

```
task_id
  ↓
decision_id (created at plan time)
  ↓
tool_execution_id (from each tool invocation)
  ↓
memory_id (from outcome storage)
  ↓
embedding_id (from vector storage in Qdrant)
```

This trace chain enables:
- **Decision Memory**: Who made what decision and why
- **Outcome Learning**: What happened after each decision
- **Feedback Engine** (Phase 3): Optimize decisions based on outcomes
- **Skill Memory**: Reuse successful decision paths
- **Autonomous Playbooks** (Phase 4): Auto-execute proven patterns
- **Multi-Agent Learning** (Phase 5): Learn from team interactions

---

## File Structure

```
backend/app/orchestrator/
├── __init__.py                      # Main module exports
├── base/
│   ├── __init__.py
│   ├── types.py                    # TaskType, TaskStatus, ExecutionStrategy enums
│   └── models.py                   # Pydantic v2 schemas (OrchestrationTask, ExecutionPlan, etc.)
├── planner/
│   ├── __init__.py
│   └── planner.py                  # PlanningEngine (context retrieval, planning, scoring)
├── executor/
│   ├── __init__.py
│   └── executor.py                 # ExecutionEngine (SEQUENTIAL/PARALLEL/HYBRID dispatch)
├── coordinator/
│   ├── __init__.py
│   └── coordinator.py              # OrchestrationCoordinator (full 7-stage pipeline)
├── manager/
│   ├── __init__.py
│   └── orchestrator.py             # Orchestrator singleton (public API)
├── schemas/
│   ├── __init__.py
│   └── orchestration.py            # FastAPI request/response schemas
└── api/
    └── orchestration.py            # REST endpoints
```

---

## Data Models (Pydantic v2)

### OrchestrationTask
```python
OrchestrationTask(
    task_id: UUID              # Unique task identifier
    task_type: TaskType        # ALERT, INVESTIGATION, etc.
    title: str                 # Task title
    description: str           # Task description
    organization_id: UUID      # Optional org context
    priority: int              # 0-100 priority level
    context: Dict              # Task-specific context
    status: TaskStatus         # PENDING, PLANNED, RUNNING, COMPLETED, FAILED
    created_at: datetime
    updated_at: datetime
)
```

### ExecutionPlan
```python
ExecutionPlan(
    plan_id: UUID                    # Unique plan identifier
    decision_id: UUID                # Links to decision
    task_id: UUID                    # Links to task
    selected_agents: List[UUID]      # Selected agent IDs
    execution_strategy: ExecutionStrategy  # SEQUENTIAL/PARALLEL/HYBRID
    steps: List[PlanStep]           # Execution steps
    estimated_duration_seconds: int
    confidence: float               # 0.0–1.0 plan confidence
)
```

### PlanStep
```python
PlanStep(
    step_id: UUID
    agent_id: UUID                  # Agent to execute this step
    agent_type: AgentType
    description: str
    required_tools: List[str]       # Tools this step needs
    depends_on: List[UUID]          # Step dependencies
    parameters: Dict
    timeout: int                    # Timeout in seconds
)
```

### OrchestrationResult
```python
OrchestrationResult(
    task_id: UUID
    decision_id: UUID               # From ExecutionPlan
    status: TaskStatus
    success: bool
    summary: str
    findings: Dict
    recommendations: List[str]
    confidence_score: float
    tool_execution_ids: List[UUID]  # From each tool invocation
    memory_ids: List[UUID]          # From memory storage
    started_at: datetime
    completed_at: datetime
)
```

---

## Execution Strategies

### SEQUENTIAL Execution
- Steps execute in order
- Stops on first failure
- Use case: Linear investigation workflows, dependency chains

### PARALLEL Execution
- All steps run concurrently
- Via `asyncio.gather(*tasks, return_exceptions=True)`
- Use case: Independent threat intel collection, artifact gathering

### HYBRID Execution
- Dependency-aware scheduling
- Steps grouped by dependencies
- Ready groups execute in parallel
- Use case: Complex workflows with mixed dependencies

---

## REST API Endpoints

### Submit Task
```
POST /api/v1/orchestration/tasks
Request: SubmitTaskRequest
Response: { task_id, decision_id, status, created_at }
```

### Get Task Status
```
GET /api/v1/orchestration/tasks/{task_id}
Response: TaskStatusResponse
```

### Get Task Result
```
GET /api/v1/orchestration/tasks/{task_id}/result
Response: TaskResultResponse
```

### Cancel Task
```
POST /api/v1/orchestration/tasks/{task_id}/cancel
Response: { task_id, cancelled, timestamp }
```

### Orchestrator Statistics
```
GET /api/v1/orchestration/stats
Response: OrchestratorStatsResponse
```

### Health Check
```
GET /api/v1/orchestration/health
Response: OrchestratorHealthResponse
```

---

## Integration Points

### Phase 1 Components (Used)
- ✅ PostgreSQL — Decision/Investigation/Skill storage
- ✅ Redis — Task queue, result caching
- ✅ Qdrant — Context retrieval (RAG)

### Phase 2 Components (Used)
- ✅ AgentRegistry (Step 1) — Agent discovery and selection
- ✅ ToolRegistry (Step 2) — Tool execution coordination
- ✅ MemoryManager (Step 3) — Memory storage with trace chain
- ✅ RAG Layer (Step 4) — Context retrieval and ranking

### Phase 3 Integration (Planned)
- Outcome Learning — Analyze execution results
- Feedback Engine — Optimize decisions based on outcomes
- Enhanced Planning — Use feedback to improve future plans

### Phase 4 Integration (Planned)
- Autonomous Playbooks — Auto-execute high-confidence skills
- Skill Reuse — Apply proven workflows to similar tasks

### Phase 5+ (Future)
- Multi-Agent Learning — Coordinate learning across agents
- Knowledge Graph — Build connected decision/outcome knowledge
- Reinforcement Learning — Optimize task workflows

---

## Performance Considerations

### Scalability (1000+ concurrent tasks)

1. **Task Queuing**
   - Use Redis for task queue (not in-memory dict)
   - Enable work distribution across multiple workers

2. **Async/Await Throughout**
   - All I/O is non-blocking
   - Orchestrator handles 1000+ tasks via `asyncio`

3. **Parallel Execution**
   - `asyncio.gather()` with `return_exceptions=True`
   - Maximize parallelism within PARALLEL/HYBRID strategies

4. **Memory Management**
   - Move completed tasks from memory to Redis/PostgreSQL
   - Use in-memory cache only for active tasks

5. **Memory Retrieval Caching**
   - Cache RAG results in Redis
   - Reduce Qdrant queries for similar tasks

### Future Optimizations

- **Batch Processing** — Group similar tasks for efficiency
- **Load Balancing** — Distribute tasks across agent pool
- **Circuit Breaker** — Handle cascading agent failures
- **Rate Limiting** — Cap concurrent tasks per agent type

---

## Coding Standards

### Async/Await
```python
async def orchestrate(self, task: OrchestrationTask) -> OrchestrationResult:
    """All I/O is async."""
    results = await asyncio.gather(*tasks, return_exceptions=True)
```

### Pydantic v2
```python
from pydantic import BaseModel, Field

class MyModel(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    status: str = Field(min_length=1, max_length=50)
    
    model_config = ConfigDict(use_enum_values=False)
```

### Structured Logging
```python
logger.info(
    "Task submitted",
    extra={
        "task_id": str(task.task_id),
        "priority": task.priority,
        "component": "orchestrator.manager",
    },
)
```

### Type Hints
```python
async def submit_task(
    self, task: OrchestrationTask
) -> OrchestrationResult:
    """Full type hints on all methods."""
```

---

## NOT Implemented (Phases 3+)

❌ LLM reasoning
❌ Reinforcement learning
❌ Outcome learning
❌ Feedback loops
❌ Knowledge graph traversal
❌ Autonomous agent creation

These belong to Phases 3–10 and will integrate cleanly with the Orchestrator's output.

---

## Testing Strategy

### Unit Tests
- Test each engine independently
- Mock AgentRegistry, MemoryRetriever, MemoryManager
- Test all execution strategies
- Test error handling and timeouts

### Integration Tests
- Test full pipeline with real components
- Verify trace chain integrity
- Test memory storage with traces
- Verify task submission → execution → result retrieval

### Load Tests
- Simulate 1000+ concurrent tasks
- Verify orchestrator throughput
- Monitor memory and CPU usage
- Verify asyncio.gather() performance

### End-to-End Tests
- Full workflow from task submission to memory storage
- Verify RAG context retrieval
- Verify agent selection logic
- Verify all three execution strategies

---

## Future Enhancements

### Phase 3: Outcome Learning
- Analyze execution results
- Identify success patterns
- Optimize agent selection
- Improve confidence scoring

### Phase 4: Autonomous Playbooks
- Store high-confidence workflows as skills
- Auto-execute for similar future tasks
- Reduce human intervention

### Phase 5: Multi-Agent Learning
- Coordinate learning across agent pool
- Share decision insights
- Optimize team workflows

### Phase 6: Knowledge Graph
- Build connected decision/outcome knowledge
- Enable semantic search across decisions
- Support complex reasoning chains

### Phase 7: Reinforcement Learning
- Learn optimal agent/tool selection
- Optimize execution strategies
- Minimize task duration and cost

---

## Summary

The **Orchestrator Core** provides:

✅ **Centralized decision-making** — All tasks flow through orchestrator
✅ **Complete auditability** — Trace chain from decision to outcome
✅ **Context-aware planning** — RAG integration before execution
✅ **Flexible execution** — SEQUENTIAL/PARALLEL/HYBRID strategies
✅ **Learning foundation** — Memory storage enables future optimization
✅ **Scalable architecture** — Async/await for 1000+ concurrent tasks
✅ **Clean integration** — REST API for external task submission
✅ **Future-proof design** — Extensible for Phases 3–10

This component is the foundation upon which all future GhostForge learning layers will be built.
