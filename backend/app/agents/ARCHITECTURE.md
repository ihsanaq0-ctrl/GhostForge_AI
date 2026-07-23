## Phase 2 Step 1: Agent Registry — Implementation Summary

### Architecture Overview

The Agent Registry system is a foundational layer that manages the lifecycle of all GhostForge AI agents. It consists of four core modules:

```
app/agents/
├── base/
│   ├── types.py        # Enumerations (AgentType, AgentCapability, Status)
│   ├── models.py       # Pydantic v2 data schemas (metadata, context, results)
│   ├── agent.py        # Abstract BaseAgent class with lifecycle hooks
│   └── __init__.py     # Module exports
│
└── registry/
    ├── registry.py     # AgentRegistry singleton + exceptions
    └── __init__.py     # Module exports
```

---

### Module Relationships

#### 1. **types.py** — Enumerations
Defines the core vocabulary for the entire agent system:
- **AgentType**: 6 high-level agent roles (Orchestrator, Red Team, Blue Team, DFIR, Threat Intel, Reporting)
- **AgentCapability**: 10 fine-grained skills (Recon, Vulnerability Scan, Threat Hunting, etc.)
- **AgentStatus**: Agent runtime states (Initializing, Idle, Busy, Error, Disabled, Shutdown)
- **ExecutionStatus**: Task execution outcomes (Pending, Running, Success, Failed, Timeout, Cancelled)

These are used throughout the codebase for type safety and enumeration-based routing.

#### 2. **models.py** — Pydantic v2 Schemas
Immutable and mutable data structures for agent operations:

**AgentMetadata** (frozen/immutable):
- Contains: agent_id, name, description, version, type, capabilities, enabled flag, creation time, config, tags
- Uniquely identifies an agent; never changes after creation
- Used for registration and capability-based routing

**AgentRuntimeState** (mutable):
- Contains: agent_id, status, last_heartbeat, active_task_id, error_message, task_count, error_count
- Held in-memory only (not persisted)
- Updated by registry heartbeat and agent methods (_mark_busy, _mark_idle, _mark_error)

**AgentExecutionContext** (task input):
- Contains: task_id, capability, payload, organization_id, user_id, correlation_id, timeout, metadata
- Passed to agent.execute() for task execution
- Includes RBAC info (org_id, user_id) for multi-tenant audit trails

**AgentExecutionResult** (task output):
- Contains: task_id, agent_id, status, output, error, started_at, completed_at, duration_ms
- Returned from agent.execute() — must never raise
- Used to log execution outcome to audit trail / workflow engine

**AgentHealthReport**:
- Contains: agent_id, healthy flag, status, checks dict, message, checked_at
- Returned from agent.health_check()
- Used by registry heartbeat to monitor and recover agents

#### 3. **agent.py** — Abstract BaseAgent
Template for all concrete agent implementations:

**Lifecycle**:
1. `__init__(metadata)` → Agent created with identity + config
2. `initialize()` → Validation and dependency setup (called by registry during registration; may raise)
3. `execute(context)` → Main task execution loop (must never raise; returns Result)
4. `health_check()` → Periodic health monitoring (called by heartbeat)
5. `shutdown()` → Graceful cleanup

**Properties**:
- `agent_id`: UUID unique identifier
- `metadata`: Immutable agent identity
- `runtime`: Mutable runtime state
- `is_healthy`: False if ERROR or SHUTDOWN
- `is_available`: True if IDLE + enabled + healthy (used for routing)

**Helpers** (for concrete agents to use):
- `_mark_busy(task_id)` → Set BUSY state, update heartbeat
- `_mark_idle()` → Set IDLE state
- `_mark_error(message)` → Set ERROR state, increment error counter
- `_increment_task_count()` → Increment successful task counter
- `_build_result(...)` → Build AgentExecutionResult from context

**Rules**:
- `execute()` must NEVER raise; catch all exceptions, return FAILED status
- `initialize()` MAY raise to prevent broken agents from registering
- Each agent gets namespaced logger: `ghostforge.agents.{type}.{name}`

#### 4. **registry.py** — AgentRegistry Singleton
Manages agent lifecycle and provides queries/routing:

**Singleton Pattern**:
- `AgentRegistry.get_instance()` returns the singleton instance
- Private `__init__` prevents direct instantiation
- Lazily created on first access

**Core Operations**:
- `start()` → Start heartbeat loop (called in FastAPI lifespan startup)
- `stop()` → Shutdown all agents gracefully (called in FastAPI lifespan shutdown)
- `register_agent(agent)` → Initialize agent and add to registry
- `unregister_agent(agent_id)` → Remove agent from registry
- `get_agent(agent_id)` → Retrieve agent by ID
- `list_agents(enabled_only, status_filter)` → List agents with filters
- `find_agents_by_capability(capability, available_only)` → Capability-based routing
- `get_agent_health(agent_id)` → Get health report for an agent
- `get_registry_stats()` → Registry statistics (agent counts, task counts, etc.)

**Heartbeat Loop** (`_heartbeat_loop()`):
- Runs every 30 seconds
- Calls `health_check()` on all agents
- Auto-recovers ERROR → IDLE when health improves
- Logs status transitions (especially error recovery)
- Thread-safe: protected by asyncio.Lock

**Thread Safety**:
- All mutations protected by `asyncio.Lock`
- Double-checked locking on `register_agent()` to prevent race conditions
- Safe for concurrent registration/unregistration/queries

**Custom Exceptions**:
- `AgentRegistryError`: Base exception
- `AgentNotFoundError`: Agent not found in registry
- `AgentAlreadyRegisteredError`: Duplicate registration attempt

---

### Registration Flow

Step-by-step from `register_agent()` call to IDLE status:

```
1. Agent instance created with AgentMetadata
   - Caller: Orchestrator or main.py lifespan handler
   - State: agent.runtime.status = None (not set yet)

2. registry.register_agent(agent) called
   - Acquire asyncio.Lock
   - Check: agent not already registered (double-check)
   - Call: agent.initialize() [MAY RAISE]
     - Agent validates dependencies, connects to resources
     - If fails → exception raised, agent not added to registry
   
3. Initialization succeeds
   - Update: agent.runtime.status = IDLE
   - Update: agent.runtime.last_heartbeat = now
   - Add to: registry._agents[agent_id] = agent
   - Log: "Agent registered successfully" with metadata

4. Registry returns, registration complete
   - Agent is now IDLE and available for task execution
   - Orchestrator can now discover it via find_agents_by_capability()

5. Heartbeat loop (periodic, every 30s)
   - Call: agent.health_check()
   - If healthy + status=ERROR → set status to IDLE, log recovery
   - If unhealthy + status!=ERROR → set status to ERROR, log failure
   - Update: agent.runtime.last_heartbeat = now

6. Agent executes a task
   - Orchestrator calls: result = await agent.execute(context)
   - Agent internally:
     - Call: self._mark_busy(task_id)
     - Try: execute task payload
     - Catch: any exception
     - Call: self._mark_idle() or self._mark_error(msg)
     - Return: AgentExecutionResult with status + output/error
   - Result contains full audit trail (timings, outcome, etc.)

7. Agent shutdown (during registry.stop())
   - Call: agent.shutdown()
   - Agent cleans up resources (connections, threads, etc.)
   - Update: agent.runtime.status = SHUTDOWN
   - Registry removes from _agents dict
```

---

### Future Integration Points (Phase 2 Step 2)

Concrete agents inherit from `BaseAgent` and implement three methods:

```python
class ReconAgent(BaseAgent):
    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [AgentCapability.RECON, AgentCapability.ATTACK_SURFACE]
    AGENT_VERSION = "2.1.0"

    async def initialize(self):
        # Validate API keys, test DNS/network access
        # Connect to external services if needed
        pass

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        try:
            self._mark_busy(context.task_id)
            # Run nmap, amass, Shodan queries, etc.
            output = await self._scan_targets(context.payload)
            self._increment_task_count()
            self._mark_idle()
            return self._build_result(context, ExecutionStatus.SUCCESS, output=output)
        except Exception as e:
            self._mark_error(str(e))
            return self._build_result(context, ExecutionStatus.FAILED, error=str(e))

    async def health_check(self) -> AgentHealthReport:
        # Check API connectivity, rate limits, etc.
        return AgentHealthReport(...)
```

**Where concrete agents plug in**:

1. **Import BaseAgent** from `app.agents.base`
2. **Implement three abstract methods** (initialize, execute, health_check)
3. **Set class variables** (AGENT_TYPE, AGENT_CAPABILITIES, AGENT_VERSION)
4. **Create instance** with AgentMetadata
5. **Call registry.register_agent(agent)** during app startup
6. **Orchestrator discovers** via `find_agents_by_capability()`

Example startup in `main.py`:

```python
from app.agents import AgentRegistry, AgentMetadata, AgentType, AgentCapability
from my_agents import ReconAgent, ThreatHuntingAgent

async def lifespan(app: FastAPI):
    registry = AgentRegistry.get_instance()
    await registry.start()

    # Register concrete agents
    recon = ReconAgent(AgentMetadata(
        name="Recon Agent",
        agent_type=AgentType.RED_TEAM,
        capabilities=[AgentCapability.RECON],
        ...
    ))
    await registry.register_agent(recon)

    threat_hunter = ThreatHuntingAgent(...)
    await registry.register_agent(threat_hunter)

    yield

    await registry.stop()

app = FastAPI(lifespan=lifespan)
```

---

### Code Structure & Conventions

**Imports** (absolute):
```python
from app.agents.base import BaseAgent, AgentMetadata, AgentType, ...
from app.agents.registry import AgentRegistry, AgentRegistryError
```

**Logging** (structured JSON compatible):
```python
self._logger.info("Event description", extra={
    "agent_id": str(self.agent_id),
    "task_id": context.task_id,
    "status": self.runtime.status.value,
    ...
})
```

**Async / await**:
- All I/O is `async def`
- No threading (`threading.Lock` forbidden)
- Use `asyncio.Lock` for concurrency control

**Type Hints**:
- Full annotations on all public methods
- `Optional[X]` not `X | None` (Python 3.12+ compatible)
- `ClassVar[X]` for class variables

**Docstrings**:
- Google-style
- Every class and public method documented
- Include Args, Returns, Raises sections

---

### Key Design Decisions

1. **Frozen AgentMetadata**: Identity never changes after creation; enables caching and immutability guarantees
2. **Mutable RuntimeState**: Separated from metadata; only runtime state changes during heartbeat/execution
3. **Never-raise execute()**: Agents must always return a Result, never raise; keeps Orchestrator resilient
4. **May-raise initialize()**: Validation errors during init prevent broken agents from registering
5. **Heartbeat-driven health**: No explicit agent pinging; passive health checks on a schedule
6. **Auto-recovery**: Agents in ERROR state auto-recover to IDLE when health improves
7. **Double-checked locking**: Prevents race condition in concurrent registrations
8. **Singleton Registry**: Single source of truth; accessed globally but thread-safe

