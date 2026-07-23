<!-- filepath: backend/app/tools/ARCHITECTURE.md -->

# GhostForge Tool Manager Framework — Architecture

## Overview

The **Tool Manager Framework** is the central system through which agents invoke external capabilities (nmap, Shodan, Wazuh, VirusTotal, etc.). It sits between agents and the outside world, providing:

- **Registry**: Central tracking of all tool adapters
- **Lifecycle Management**: Initialization, health monitoring, graceful shutdown
- **State Management**: Immutable identity + mutable runtime state separation
- **Execution Tracing**: Every tool run produces a `tool_execution_id` for decision linking
- **Health Monitoring**: Automatic heartbeat with ERROR → READY recovery
- **Permission Boundary** (stub): Permission Engine will plug here for agent rights validation

```
┌─────────────────────────────────────────────────────────────┐
│  Agent (RED_TEAM, BLUE_TEAM, ORCHESTRATOR, etc.)           │
│  - Requests tool execution via Tool Manager                 │
│  - Includes: decision_id, organization_id, agent_id         │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       │ ToolExecutionRequest
                       ▼
┌─────────────────────────────────────────────────────────────┐
│  Tool Manager                                               │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Permission Engine (stub)                            │   │
│  │ - Validate agent rights for this tool               │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Tool Executor                                       │   │
│  │ - Dispatch execute() with timeout + error handling  │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Result Normalizer                                   │   │
│  │ - Wrap raw output into ToolExecutionResult          │   │
│  │ - Standardize findings[], summary, severity, meta   │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │ Audit Logger                                        │   │
│  │ - Emit structured log per execution                 │   │
│  │ - tool_execution_id → decision_id → case reports    │   │
│  └─────────────────────────────────────────────────────┘   │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       │ ToolExecutionResult
                       ▼ (tool_execution_id, decision_id, outcome)
┌─────────────────────────────────────────────────────────────┐
│  Tool Registry (Singleton)                                  │
│  - Tracks all registered tool adapters                      │
│  - Heartbeat loop (60s) monitors health                     │
│  - Auto-recovery: ERROR → READY when healthy               │
└──────────────────────┬──────────────────────────────────────┘
                       │
                ┌──────┴──────┬──────────┬─────────┐
                ▼             ▼          ▼         ▼
         ┌───────────┐ ┌────────────┐ ┌──────┐ ┌────────┐
         │  NmapTool │ │ ShodanTool │ │ Yara │ │ Wazuh  │
         └───────────┘ └────────────┘ │ Tool │ │ Adapter│
                                      └──────┘ └────────┘
              Phase 2 Step 3+: Concrete Tool Adapters
```

---

## Module Structure

### `types.py` — Enumerations

Core types used throughout the Tool Manager.

**ToolType(str, Enum)** — Operational categories
```python
RECON         # Asset discovery, DNS enum, subdomain, port scanning
SCANNER       # Vulnerability scanning, fingerprinting
THREAT_INTEL  # CVE, IOC, threat actor intelligence
DFIR          # Digital Forensics & Incident Response
SIEM          # Log ingestion, alert correlation
REPORTING     # Report rendering and export
UTILITY       # Shared helpers (WHOIS, screenshot, encoding)
```

**ToolStatus(str, Enum)** — Runtime lifecycle of a tool
```python
INITIALIZING → READY ↔ BUSY ↔ READY
            ↘ ERROR ↗
DISABLED (admin action)
SHUTDOWN (graceful stop)
```

**ExecutionStatus(str, Enum)** — Terminal states for a single execution
```python
PENDING → RUNNING → SUCCESS
                  → FAILED
                  → TIMEOUT
                  → CANCELLED
```

**CredentialType(str, Enum)** — Future credential requirement types
```python
NONE, API_KEY, USERNAME_PASSWORD, TOKEN, CERTIFICATE
```

---

### `models.py` — Pydantic v2 Schemas

Data schemas with Pydantic v2 patterns (frozen/ConfigDict, field_validator, UTC datetimes).

#### **ToolMetadata** (Immutable)
- **Purpose**: Frozen identity descriptor of a tool
- **Lifecycle**: Assigned at registration, never changes
- **Use Cases**: Agent queries "what tools are available?", displays tool catalog
- **Key Fields**:
  - `tool_id: UUID` — Unique identifier (uuid4 default)
  - `name: str` — 3–128 chars (kebab-case: "nmap-scanner")
  - `version: str` — Semantic version pattern `^\d+\.\d+\.\d+$`
  - `tool_type: ToolType` — Operational category
  - `supported_actions: List[str]` — E.g., `["scan", "ping", "traceroute"]`
  - `timeout_seconds: int` — Default timeout (1–3600s)
  - `requires_credentials: bool`, `credential_type: CredentialType` — Future auth
  - `config: Dict[str, Any]` — Tool-specific overrides
  - `tags: List[str]` — Categorization (e.g., `["red-team", "external"]`)

#### **ToolRuntimeState** (Mutable, In-Memory Only)
- **Purpose**: Mutable runtime state of a tool instance
- **Lifecycle**: Created at registration, updated during heartbeat and execution
- **Persistence**: **Never persisted to database** — ephemeral in-memory state
- **Key Fields**:
  - `status: ToolStatus` — Current state (READY, BUSY, ERROR, etc.)
  - `last_heartbeat: datetime` — Last heartbeat timestamp
  - `active_execution_id: Optional[str]` — Currently executing task (if BUSY)
  - `execution_count: int` — Total successful executions
  - `error_count: int` — Total errors encountered

#### **ToolExecutionRequest** (Input Envelope)
- **Purpose**: Input passed to tool.execute()
- **Tracing**:
  - `tool_execution_id: str` — **Primary trace key** (uuid4 default)
  - `decision_id: Optional[str]` — Links back to agent decision
  - Critical for decision → outcome linking and feedback
- **Key Fields**:
  - `tool_name, action, parameters` — What to execute
  - `agent_id, organization_id, user_id` — Multi-tenant audit
  - `timeout_seconds` — Per-request override
  - `metadata: Dict[str, Any]` — Additional context

#### **ToolExecutionResult** (Output Envelope)
- **Purpose**: Output from tool.execute() back to agent
- **Tracing**: Mirrors request ID for correlation
  - `tool_execution_id` — Matches request ID
  - `decision_id` — Passed through from request
- **Normalization Contract** (every tool must provide):
  ```python
  normalized_output = {
      "findings": [],           # List of structured findings
      "summary": "",            # One-line human-readable summary
      "severity": None,         # "critical" / "high" / "medium" / "low" / "info"
      "metadata": {}            # Tool version, scan config, timestamps
  }
  ```
- **Key Fields**:
  - `status: ExecutionStatus` — SUCCESS, FAILED, TIMEOUT, CANCELLED
  - `raw_output: Dict` — Unmodified tool output
  - `normalized_output: Dict` — Standardized schema
  - `error: Optional[str]` — Error message if failed
  - `execution_time_ms: float` — Duration in milliseconds

#### **ToolHealthReport**
- **Purpose**: Health check result from a tool
- **Use Cases**: Heartbeat loop decides ERROR → READY recovery
- **Key Fields**:
  - `healthy: bool` — Overall health status
  - `checks: Dict[str, bool]` — E.g., `{"binary_available": True, "api_reachable": False}`
  - `message: str` — Human-readable health message

---

### `tool.py` — Abstract BaseTool

Base class for all tool adapters. Provides lifecycle hooks, state management, and result building.

```python
class BaseTool(ABC):
    TOOL_TYPE: ClassVar[ToolType]              # Must set
    SUPPORTED_ACTIONS: ClassVar[List[str]] = []  # Actions tool supports
    TOOL_VERSION: ClassVar[str] = "1.0.0"
    REQUIRES_CREDENTIALS: ClassVar[bool] = False

    # Lifecycle (must implement)
    @abstractmethod
    async def initialize(self) -> None: ...     # May raise to block registration

    @abstractmethod
    async def execute(request) -> ToolExecutionResult: ...  # Never raise

    @abstractmethod
    async def health_check() -> ToolHealthReport: ...  # For heartbeat

    # Concrete helpers (use in subclasses)
    async def shutdown(self) -> None: ...
    def _build_result(...) -> ToolExecutionResult: ...
    def _validate_action(action: str) -> None: ...
    def _mark_busy(execution_id) / _mark_ready() / _mark_error(message): ...
```

#### **Lifecycle Rules**

1. **initialize()** — Setup and validation
   - Called once during registration
   - May raise to prevent broken tools from registering
   - Examples: verify binary available, test API key, load config

2. **execute()** — Task execution
   - Must **NEVER raise** — catch all exceptions internally
   - Return FAILED ToolExecutionResult on error
   - Always fill normalized_output skeleton (findings[], summary, severity, metadata)
   - Call `_validate_action()` before dispatching

3. **health_check()** — Health status
   - Called periodically by registry heartbeat (60s interval)
   - Return healthy=True if OK, False if issues
   - Used for auto-recovery: ERROR → READY when healthy

4. **shutdown()** — Graceful stop
   - Called by registry at stop time
   - Close connections, flush caches, cleanup temp files

#### **Helper Methods**

- `_build_result(request, status, raw_output, normalized_output, error, started_at)` — Build execution result
- `_build_normalized_skeleton()` — Empty normalization schema
- `_validate_action(action)` — Raise ValueError if action not supported
- `_mark_busy(execution_id)` / `_mark_ready()` / `_mark_error(message)` — Update runtime state
- `_increment_execution_count()` — Track successful executions

#### **Logging**
Each tool gets namespaced logger: `ghostforge.tools.{tool_type}.{name}`
```python
self._logger.info("Action executed", extra={
    "tool_id": str(self.tool_id),
    "action": "scan",
    "execution_time_ms": 1234
})
```

---

### `registry/registry.py` — ToolRegistry Singleton

Central registry managing all tool lifecycle, state, routing, and heartbeat.

```python
class ToolRegistry:
    HEARTBEAT_INTERVAL: int = 60  # Health check every 60s

    @classmethod
    async def get_instance(cls) -> "ToolRegistry": ...  # Singleton access

    # Lifecycle
    async def start(self) -> None: ...  # Call in FastAPI lifespan startup
    async def stop(self) -> None: ...   # Call in FastAPI lifespan shutdown

    # Registration
    async def register_tool(self, tool: BaseTool) -> None: ...
    async def unregister_tool(self, tool_id: UUID) -> None: ...

    # Retrieval
    async def get_tool(self, tool_id: UUID) -> BaseTool: ...
    async def get_tool_by_name(self, name: str) -> BaseTool: ...
    async def list_tools(enabled_only=False, status_filter=None) -> List[ToolMetadata]: ...
    async def find_tools_by_type(tool_type, available_only=True) -> List[BaseTool]: ...

    # Observability
    async def get_tool_health(self, tool_id: UUID) -> ToolHealthReport: ...
    async def get_registry_stats(self) -> dict: ...

    # Background
    async def _heartbeat_loop(self) -> None: ...
```

#### **Singleton Pattern**
```python
# Get or create instance (double-checked locking)
registry = await ToolRegistry.get_instance()
```

#### **Registration Flow**
```
1. Call register_tool(nmap_tool)
2. Initialize tool (may raise)
3. Set status → READY
4. Add to _tools dict
5. Return successfully
```

#### **Idempotency**
Multiple `register_tool()` calls for the same tool (same tool_id + name) are safe:
- Second call detects already-registered, returns early
- If tool_id exists but name differs: ToolAlreadyRegisteredError

#### **Heartbeat Loop** (60s interval)
```
Every 60s:
  For each tool:
    1. Call tool.health_check()
    2. If healthy and status=ERROR: ERROR → READY (recovery)
    3. If unhealthy and status≠ERROR: READY/BUSY → ERROR
    4. Update last_heartbeat
    5. Catch exceptions, log, continue
  Sleep 60s, repeat
```

#### **State Transitions**
```
Registration:       INITIALIZING → READY
Execution:          READY → BUSY → READY (success) or → ERROR (failure)
Health Failure:     READY → ERROR or BUSY → ERROR
Health Recovery:    ERROR → READY (when healthy again)
Shutdown:           Any → SHUTDOWN
Admin:              (enabled=False) → DISABLED
```

#### **Thread Safety**
- All mutations protected by `asyncio.Lock` (`_mutation_lock`)
- Double-checked locking after `await initialize()` prevents races
- Safe for concurrent `register_tool()` calls

#### **Custom Exceptions**
```python
class ToolRegistryError(Exception): ...         # Base
class ToolNotFoundError(ToolRegistryError): ...
class ToolAlreadyRegisteredError(ToolRegistryError): ...
```

---

## Execution Trace Flow

### Decision → Tool → Result → Case Report

```
┌─────────────────────────────────────────────────────────────┐
│ Agent (e.g., RED_TEAM)                                      │
│ - Decides to run nmap scan on target                        │
│ - Generates decision_id (UUID or semantic ID)               │
│ - Stores decision in Decision Memory (Phase 3+)             │
└──────────────┬──────────────────────────────────────────────┘
               │
               │ ToolExecutionRequest(
               │   tool_execution_id="uuid-X",
               │   tool_name="nmap-scanner",
               │   decision_id="decide-Y",
               │   parameters={"target": "192.168.1.1"}
               │ )
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│ ToolRegistry.execute(request)                               │
│ 1. Look up nmap-scanner tool                                │
│ 2. Check permissions (Permission Engine stub)               │
│ 3. Call tool.execute(request)                               │
└──────────────┬──────────────────────────────────────────────┘
               │
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│ NmapTool.execute(request)                                   │
│ 1. Mark BUSY                                                │
│ 2. Run nmap subprocess                                      │
│ 3. Normalize findings to standardized schema                │
│ 4. Mark READY, return ToolExecutionResult                   │
└──────────────┬──────────────────────────────────────────────┘
               │
               │ ToolExecutionResult(
               │   tool_execution_id="uuid-X",     ← matches request
               │   decision_id="decide-Y",         ← linked to agent decision
               │   status=SUCCESS,
               │   normalized_output={
               │     "findings": [{"port": 22, "service": "ssh"}],
               │     "summary": "Found 3 open ports",
               │     "severity": "high",
               │     "metadata": {"scan_time": "2.3s"}
               │   }
               │ )
               │
               ▼
┌─────────────────────────────────────────────────────────────┐
│ Agent receives result                                       │
│ - Stores in Decision Memory: decision_id → result           │
│ - Uses findings in downstream analysis                      │
│ - Feeds back to learning engine (Phase 3+)                  │
└──────────────────────────────────────────────────────────────┘
```

### Trace Keys Mapping
```
Agent Decision
  └── decision_id="decide-Y"
      └── Tool Execution
          └── tool_execution_id="uuid-X"  (primary key for tool outcome)
              └── Findings
              └── Verdict: "open port on 22"
```

---

## Design Decisions

### 1. ToolMetadata Frozen, ToolRuntimeState Mutable

Separation of concerns:
- **ToolMetadata** (frozen): Identity, version, config — never changes after registration
- **ToolRuntimeState** (mutable): Status, health, execution count — changes at runtime

Benefit: Clear API contract; metadata always safe to read without locks.

### 2. ToolExecutionRequest vs. Implicit Execution

Request envelope (not implicit method signature) allows:
- Future versioning without breaking existing tools
- Audit trail: correlation_id, user_id, organization_id captured
- Timeout per-request override

### 3. Normalization Contract

Every tool must populate `normalized_output` with:
```python
{
    "findings": [],           # List[Dict] with standardized keys
    "summary": "",            # One-liner human-readable
    "severity": None,         # "critical" / "high" / "medium" / "low" / "info"
    "metadata": {}            # Tool version, timestamps, raw_output size
}
```

Benefit: Orchestrator and reporting can process heterogeneous tool outputs uniformly.

### 4. Never-Raise execute()

If execute() raises, registry crashes → full outage.

Rule: Catch **all** exceptions, return `ToolExecutionResult(status=FAILED, error=str(e))`.

### 5. May-Raise initialize()

If initialize() raises, tool doesn't register → agent can't use it.

Benefit: Fail fast on misconfiguration (missing binary, bad API key, etc.); don't silently fail at runtime.

### 6. 60s Heartbeat Interval

Agents check health every 30s; tools every 60s (half as frequent).

Rationale:
- Agents are lightweight (async, in-process)
- Tools may be heavy (subprocess, network, filesystem)
- 60s is reasonable for detecting failures without excessive overhead

### 7. tool_execution_id as Primary Trace Key

Like `decision_id` for agent decisions, `tool_execution_id` is the join key:
```
ToolExecutionResult.tool_execution_id
  → ToolExecutionResult.decision_id
    → Agent Decision
      → Case Report
```

Future Phase 3+: This enables decision → outcome feedback for agent learning.

---

## Integration with Agent Registry

### Startup Order (FastAPI Lifespan)

```python
@app.lifespan
async def lifespan(app: FastAPI):
    # Startup
    agent_registry = await AgentRegistry.get_instance()
    await agent_registry.start()

    tool_registry = await ToolRegistry.get_instance()
    await tool_registry.start()

    # Register concrete agents (Phase 2 Step 2)
    await agent_registry.register_agent(orchestrator_agent)

    # Register concrete tools (Phase 2 Step 3+)
    await tool_registry.register_tool(nmap_tool)

    yield

    # Shutdown
    await tool_registry.stop()
    await agent_registry.stop()
```

### Agent → Tool Execution Flow

```python
class OrchestratorAgent(BaseAgent):
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        # 1. Get tool registry
        tool_registry = await ToolRegistry.get_instance()

        # 2. Find tool by type
        nmap_tools = await tool_registry.find_tools_by_type(ToolType.RECON)

        # 3. Build tool request
        tool_request = ToolExecutionRequest(
            tool_name="nmap-scanner",
            action="scan",
            parameters={"target": "192.168.1.1"},
            decision_id=f"decision-{context.task_id}",  # CRITICAL: link to decision
            agent_id=self.tool_id,
            organization_id=context.organization_id,
        )

        # 4. Execute tool
        tool = nmap_tools[0]
        result = await tool.execute(tool_request)

        # 5. Use result
        if result.status == ExecutionStatus.SUCCESS:
            findings = result.normalized_output["findings"]
            # Process findings...

        return AgentExecutionResult(...)
```

---

## Future Integration Points

### Phase 2 Step 3: Concrete Tool Adapters
- Implement NmapAdapter, ShodanAdapter, etc.
- Each extends BaseTool, implements initialize(), execute(), health_check()
- Register during startup

### Phase 3: Permission Engine
```python
class PermissionEngine:
    async def validate_tool_execution(
        self, agent_id: UUID, tool: BaseTool, action: str
    ) -> bool:
        """Check if agent is authorized to run this tool.action."""
        # Query RBAC: agent capabilities vs. tool requirements
        # Return bool or raise PermissionDenied
```

Integrated into Tool Manager:
```python
async def execute_tool(registry, agent, request):
    tool = registry.get_tool_by_name(request.tool_name)
    # Permission check BEFORE execution
    if not await permission_engine.validate_tool_execution(
        agent.agent_id, tool, request.action
    ):
        raise PermissionDenied(...)
    return await tool.execute(request)
```

### Phase 3+: Credential Management
```python
class CredentialStore:
    async def get_credentials(self, org_id: str, tool_name: str) -> dict:
        """Retrieve tool credentials from secure vault (Phase 3+)."""
        # Decrypt from database, return dict with API key, token, etc.
```

Tool initialization can fetch credentials:
```python
class ShodanAdapter(BaseTool):
    async def initialize(self) -> None:
        creds = await credential_store.get_credentials(self.org_id, "shodan")
        self.api_key = creds["api_key"]
```

### Phase 3+: Tool Executor Middleware
```python
class ToolExecutor:
    async def execute_with_timeout(self, tool, request):
        try:
            return await asyncio.wait_for(
                tool.execute(request),
                timeout=request.timeout_seconds
            )
        except asyncio.TimeoutError:
            return ToolExecutionResult(..., status=TIMEOUT)
```

### Phase 3+: Audit Logger
```python
class AuditLogger:
    async def log_tool_execution(self, result: ToolExecutionResult) -> None:
        # Write structured log to database
        # decision_id → tool_execution_id → outcome
        # Feeds decision trace and feedback engine
```

---

## Summary

The Tool Manager Framework mirrors Agent Registry design but orchestrates external capabilities:

1. **Registry**: Single source of truth for all tools
2. **Lifecycle**: initialize() → register → READY → heartbeat → ERROR recovery → shutdown
3. **State**: Immutable metadata + mutable runtime state
4. **Execution**: Request → execute() → Result with full traceability
5. **Tracing**: tool_execution_id joins tool outcomes to agent decisions
6. **Health**: 60s heartbeat auto-recovers ERROR → READY when healthy
7. **Scalability**: Extensible for 50+ adapters (nmap, Shodan, Wazuh, VirusTotal, etc.)

Ready for Phase 2 Step 3: Implement concrete tool adapters.
