# Phase 2 Step 1: Agent Registry — Integration Guide

## Quick Start

### 1. Import the Agent Registry

```python
from app.agents import (
    AgentRegistry,
    BaseAgent,
    AgentMetadata,
    AgentType,
    AgentCapability,
    ExecutionStatus,
)
```

### 2. Initialize in FastAPI Lifespan

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    registry = AgentRegistry.get_instance()
    await registry.start()
    
    yield
    
    # Shutdown
    await registry.stop()

app = FastAPI(lifespan=lifespan)
```

### 3. Implement a Concrete Agent

```python
from app.agents import BaseAgent, AgentMetadata, AgentType, AgentCapability

class MyCustomAgent(BaseAgent):
    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [AgentCapability.RECON]
    AGENT_VERSION = "1.0.0"

    async def initialize(self):
        """Validate dependencies on startup."""
        # Example: Check API keys
        if not os.getenv("MY_API_KEY"):
            raise ValueError("MY_API_KEY not set")

    async def execute(self, context):
        """Execute task - MUST NEVER RAISE."""
        try:
            self._mark_busy(context.task_id)
            
            # Your task logic here
            result_data = await self._do_something(context.payload)
            
            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context,
                ExecutionStatus.SUCCESS,
                output=result_data
            )
        except Exception as e:
            self._mark_error(str(e))
            return self._build_result(
                context,
                ExecutionStatus.FAILED,
                error=str(e)
            )

    async def health_check(self):
        """Periodic health check."""
        try:
            # Example: Test API connectivity
            await self._test_connectivity()
            return AgentHealthReport(
                agent_id=self.agent_id,
                healthy=True,
                status=self.runtime.status,
                checks={"api": True, "network": True},
                message="All systems operational",
                checked_at=datetime.utcnow().replace(tzinfo=None),
            )
        except Exception as e:
            return AgentHealthReport(
                agent_id=self.agent_id,
                healthy=False,
                status=self.runtime.status,
                checks={"api": False},
                message=f"Health check failed: {str(e)}",
                checked_at=datetime.utcnow().replace(tzinfo=None),
            )
```

### 4. Register Agent on Startup

```python
# In lifespan startup
registry = AgentRegistry.get_instance()

agent = MyCustomAgent(
    metadata=AgentMetadata(
        name="My Custom Agent",
        description="Does amazing things",
        version="1.0.0",
        agent_type=AgentType.RED_TEAM,
        capabilities=[AgentCapability.RECON],
        config={"timeout": 300},
        tags=["prod", "v1"],
    )
)

await registry.register_agent(agent)
```

### 5. Use Agent for Task Execution

```python
from app.agents import AgentCapability, AgentExecutionContext, ExecutionStatus

# Find agents with specific capability
agents = await registry.find_agents_by_capability(
    AgentCapability.RECON,
    available_only=True  # Only IDLE agents
)

if agents:
    agent = agents[0]
    
    # Create task context
    context = AgentExecutionContext(
        task_id="scan_001",
        capability=AgentCapability.RECON,
        payload={"target": "example.com", "options": {}},
        organization_id=1,
        user_id=100,
        correlation_id="trace_xyz_123",
        timeout_seconds=600,
    )
    
    # Execute task (never raises)
    result = await agent.execute(context)
    
    if result.status == ExecutionStatus.SUCCESS:
        output = result.output
        print(f"Task completed in {result.duration_ms}ms")
    else:
        error = result.error
        print(f"Task failed: {error}")
```

---

## Registry API Reference

### Core Methods

#### `AgentRegistry.get_instance() -> AgentRegistry`
Get the singleton registry instance.

#### `async start() -> None`
Start the registry and heartbeat loop. Call in FastAPI lifespan startup.

#### `async stop() -> None`
Stop registry and gracefully shutdown all agents. Call in FastAPI lifespan shutdown.

#### `async register_agent(agent: BaseAgent) -> None`
Register a new agent.
- Calls `agent.initialize()` (may raise)
- Sets status to IDLE
- Raises `AgentAlreadyRegisteredError` if duplicate

#### `async unregister_agent(agent_id: UUID) -> None`
Unregister and shutdown an agent.
- Raises `AgentNotFoundError` if not found

#### `async get_agent(agent_id: UUID) -> BaseAgent`
Get agent by ID.
- Raises `AgentNotFoundError` if not found

#### `async list_agents(enabled_only=False, status_filter=None) -> List[AgentMetadata]`
List all agents (metadata only).
- `enabled_only=True`: Only enabled agents
- `status_filter=AgentStatus.IDLE`: Filter by status

#### `async find_agents_by_capability(capability, available_only=True) -> List[BaseAgent]`
Find agents supporting a capability.
- `available_only=True`: Only IDLE + enabled agents
- `available_only=False`: All agents with capability

#### `async get_agent_health(agent_id: UUID) -> AgentHealthReport`
Get health report for an agent.
- Raises `AgentNotFoundError` if not found

#### `async get_registry_stats() -> dict`
Get registry statistics:
```json
{
  "total_agents": 3,
  "by_type": {"red_team": 2, "blue_team": 1},
  "by_status": {"idle": 2, "busy": 1},
  "by_health": {"healthy": 3, "unhealthy": 0},
  "total_tasks": 150,
  "total_errors": 3
}
```

---

## BaseAgent Helper Methods

### State Management

#### `_mark_busy(task_id: str) -> None`
Mark agent as busy executing a task.
- Sets status to BUSY
- Records active_task_id
- Updates last_heartbeat

#### `_mark_idle() -> None`
Mark agent as idle.
- Sets status to IDLE
- Clears active_task_id
- Updates last_heartbeat

#### `_mark_error(error_message: str) -> None`
Mark agent as in error state.
- Sets status to ERROR
- Records error_message
- Increments error_count
- Updates last_heartbeat

### Task Execution

#### `_increment_task_count() -> None`
Increment successful task counter.

#### `_build_result(context, status, output=None, error=None) -> AgentExecutionResult`
Build execution result from task context.
- Automatically calculates duration_ms
- Sets started_at and completed_at timestamps

---

## Properties

### `agent_id: UUID`
Unique agent identifier (immutable).

### `metadata: AgentMetadata`
Immutable agent identity (frozen Pydantic model).

### `runtime: AgentRuntimeState`
Mutable runtime state.

### `is_healthy: bool`
True if status is not ERROR or SHUTDOWN.

### `is_available: bool`
True if IDLE + enabled + healthy (suitable for task routing).

---

## Exception Handling

### `AgentRegistryError`
Base exception for registry errors.

### `AgentNotFoundError`
Raised when agent not found in registry.

### `AgentAlreadyRegisteredError`
Raised when attempting to register duplicate agent ID.

---

## Logging

All components use structured JSON logging with `extra={}` dicts:

```python
self._logger.info("Agent registered", extra={
    "agent_id": str(self.agent_id),
    "name": self.metadata.name,
    "type": self.metadata.agent_type.value,
    "capabilities": [c.value for c in self.metadata.capabilities],
})
```

Logs include:
- `agent_id`: Agent UUID
- `name`: Agent name
- `type`: Agent type (red_team, blue_team, etc.)
- `status`: Current status
- `task_id`: Task being executed
- `error`: Error message (if failed)
- `duration_ms`: Task duration

---

## Type Enumerations

### AgentType
- `ORCHESTRATOR` - Master coordinator
- `RED_TEAM` - Offensive security
- `BLUE_TEAM` - Defensive security
- `DFIR` - Digital forensics
- `THREAT_INTEL` - Threat intelligence
- `REPORTING` - Report generation

### AgentCapability
- `RECON` - Reconnaissance
- `VULNERABILITY_SCAN` - Vulnerability scanning
- `THREAT_HUNTING` - Threat hunting
- `INCIDENT_RESPONSE` - Incident response
- `IOC_ENRICHMENT` - IOC enrichment
- `REPORT_GENERATION` - Report generation
- `LOG_ANALYSIS` - Log analysis
- `FORENSICS` - Forensic analysis
- `ATTACK_SURFACE` - Attack surface monitoring
- `ORCHESTRATION` - Task orchestration

### AgentStatus
- `INITIALIZING` - Being initialized
- `IDLE` - Ready for tasks
- `BUSY` - Executing task
- `ERROR` - In error state
- `DISABLED` - Disabled
- `SHUTDOWN` - Shutting down

### ExecutionStatus
- `PENDING` - Waiting to start
- `RUNNING` - Currently executing
- `SUCCESS` - Completed successfully
- `FAILED` - Execution failed
- `TIMEOUT` - Timed out
- `CANCELLED` - Cancelled

---

## Best Practices

### 1. Never Let execute() Raise

```python
# ❌ BAD - execute() raises
async def execute(self, context):
    result = await self._dangerous_operation(context.payload)
    return self._build_result(context, ExecutionStatus.SUCCESS, output=result)

# ✅ GOOD - execute() catches all exceptions
async def execute(self, context):
    try:
        self._mark_busy(context.task_id)
        result = await self._dangerous_operation(context.payload)
        self._increment_task_count()
        self._mark_idle()
        return self._build_result(context, ExecutionStatus.SUCCESS, output=result)
    except Exception as e:
        self._mark_error(str(e))
        return self._build_result(context, ExecutionStatus.FAILED, error=str(e))
```

### 2. Allow initialize() to Raise

```python
# ✅ GOOD - initialize() raises on validation failure
async def initialize(self):
    api_key = os.getenv("API_KEY")
    if not api_key:
        raise ValueError("API_KEY environment variable not set")
    
    # Test connectivity
    response = await self._test_api(api_key)
    if response.status_code != 200:
        raise ConnectionError(f"API test failed: {response.status_code}")
```

### 3. Always Use State Helpers

```python
# ✅ GOOD - Use _mark_busy, _mark_idle, _mark_error
async def execute(self, context):
    try:
        self._mark_busy(context.task_id)
        # ... execute logic ...
        self._increment_task_count()
        self._mark_idle()
    except Exception as e:
        self._mark_error(str(e))
```

### 4. Use _build_result() Helper

```python
# ✅ GOOD - Use helper to build result
return self._build_result(
    context,
    ExecutionStatus.SUCCESS,
    output={"data": "result"}
)

# ❌ BAD - Manual result building (error-prone)
return AgentExecutionResult(
    task_id=context.task_id,
    agent_id=self.agent_id,
    status=ExecutionStatus.SUCCESS,
    # ... manually calculate timestamps ...
)
```

### 5. Use Structured Logging

```python
# ✅ GOOD - Structured logging with extra dict
self._logger.info("Task started", extra={
    "agent_id": str(self.agent_id),
    "task_id": context.task_id,
    "capability": context.capability.value,
})

# ❌ BAD - String formatting (loses structure)
self._logger.info(f"Task {context.task_id} started on {self.agent_id}")
```

---

## FAQ

**Q: Can multiple agents support the same capability?**  
A: Yes! `find_agents_by_capability()` returns a list. Use for load balancing or redundancy.

**Q: What happens if an agent fails health check?**  
A: Status changes to ERROR. If it passes next check, it auto-recovers to IDLE.

**Q: Can I register agents dynamically during runtime?**  
A: Yes, but ensure `initialize()` succeeds. Registration is thread-safe.

**Q: What's the difference between enabled_only and available_only?**  
A: `enabled_only`: AgentMetadata.enabled flag. `available_only`: IDLE + enabled + healthy.

**Q: Can execute() be called on non-IDLE agents?**  
A: Yes, but Orchestrator should use `available_only=True` for best results.

**Q: How do I monitor registry health?**  
A: Call `get_registry_stats()` periodically; check by_health counts.

