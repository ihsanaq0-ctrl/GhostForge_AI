<!-- filepath: backend/app/tools/INTEGRATION_GUIDE.md -->

# Tool Manager Framework — Integration Guide

## Quick Start: Implementing a Custom Tool

### 5-Step Process

#### Step 1: Create Tool Subclass

```python
# backend/app/tools/adapters/nmap_adapter.py

from app.tools.base import BaseTool, ToolType, ToolMetadata
from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult

class NmapTool(BaseTool):
    TOOL_TYPE = ToolType.RECON
    SUPPORTED_ACTIONS = ["scan", "ping", "traceroute"]
    TOOL_VERSION = "7.92.0"

    def __init__(self):
        metadata = ToolMetadata(
            name="nmap-scanner",
            description="Network reconnaissance and scanning",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            supported_actions=self.SUPPORTED_ACTIONS,
            timeout_seconds=600,
            tags=["red-team", "external", "required"]
        )
        super().__init__(metadata)

    async def initialize(self) -> None:
        """Verify nmap binary is available."""
        import shutil
        if shutil.which("nmap") is None:
            raise RuntimeError("nmap binary not found in PATH")
        self._logger.info("nmap binary verified")

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute nmap scan."""
        try:
            self._validate_action(request.action)
            self._mark_busy(request.tool_execution_id)

            # Execution logic here
            # ...

            self._mark_ready()
            self._increment_execution_count()

            return self._build_result(
                request,
                status=ExecutionStatus.SUCCESS,
                raw_output={"ports": [22, 80, 443]},
                normalized_output={
                    "findings": [
                        {"port": 22, "state": "open", "service": "ssh"},
                        {"port": 80, "state": "open", "service": "http"},
                        {"port": 443, "state": "open", "service": "https"}
                    ],
                    "summary": "Found 3 open ports",
                    "severity": "high",
                    "metadata": {"scan_type": "syn", "timing_template": "T4"}
                }
            )
        except Exception as e:
            self._mark_error(str(e))
            return self._build_result(
                request,
                status=ExecutionStatus.FAILED,
                error=str(e)
            )

    async def health_check(self) -> ToolHealthReport:
        """Check if nmap is available."""
        try:
            import shutil
            binary_available = shutil.which("nmap") is not None
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=binary_available,
                status=ToolStatus.READY if binary_available else ToolStatus.ERROR,
                checks={"binary_available": binary_available},
                message="nmap binary available" if binary_available else "nmap binary not found",
                checked_at=datetime.utcnow().replace(tzinfo=None)
            )
        except Exception as e:
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=False,
                status=ToolStatus.ERROR,
                checks={},
                message=f"Health check failed: {str(e)}",
                checked_at=datetime.utcnow().replace(tzinfo=None)
            )
```

#### Step 2: Register During Startup

```python
# backend/app/main.py

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.tools.registry import ToolRegistry
from app.tools.adapters.nmap_adapter import NmapTool

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    tool_registry = await ToolRegistry.get_instance()
    await tool_registry.start()

    nmap_tool = NmapTool()
    try:
        await tool_registry.register_tool(nmap_tool)
        print("✓ nmap-scanner registered")
    except Exception as e:
        print(f"✗ Failed to register nmap: {e}")

    yield

    # Shutdown
    await tool_registry.stop()

app = FastAPI(lifespan=lifespan)
```

#### Step 3: Query Tools from Agent

```python
# backend/app/agents/orchestrator.py

from app.tools.base import ToolType, ToolExecutionRequest, ExecutionStatus
from app.tools.registry import ToolRegistry

class OrchestratorAgent(BaseAgent):
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        # Get tool registry
        tool_registry = await ToolRegistry.get_instance()

        # Find RECON tools
        recon_tools = await tool_registry.find_tools_by_type(
            ToolType.RECON, available_only=True
        )

        if not recon_tools:
            return AgentExecutionResult(
                task_id=context.task_id,
                agent_id=self.tool_id,
                status=ExecutionStatus.FAILED,
                error="No recon tools available"
            )

        # Use first available tool
        tool = recon_tools[0]

        # ...rest of execution
```

#### Step 4: Execute Tool from Agent

```python
class OrchestratorAgent(BaseAgent):
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        tool_registry = await ToolRegistry.get_instance()
        tool = await tool_registry.get_tool_by_name("nmap-scanner")

        # Build execution request
        tool_request = ToolExecutionRequest(
            tool_name="nmap-scanner",
            action="scan",
            parameters={
                "target": "192.168.1.1",
                "scan_type": "syn"
            },
            decision_id=f"decision-{context.task_id}",  # CRITICAL
            agent_id=self.tool_id,
            organization_id=context.organization_id,
            user_id=context.user_id,
            timeout_seconds=600
        )

        # Execute
        result = await tool.execute(tool_request)

        # Process result
        if result.status == ExecutionStatus.SUCCESS:
            findings = result.normalized_output["findings"]
            severity = result.normalized_output["severity"]
            # Process findings...
        else:
            self._logger.error(
                "Tool execution failed",
                extra={
                    "tool_name": "nmap-scanner",
                    "error": result.error,
                    "tool_execution_id": result.tool_execution_id
                }
            )

        return AgentExecutionResult(
            task_id=context.task_id,
            agent_id=self.tool_id,
            status=ExecutionStatus.SUCCESS,
            output={
                "tool_results": {
                    result.tool_execution_id: result.normalized_output
                }
            }
        )
```

#### Step 5: Verify Registration

```python
# Test endpoint or healthcheck

async def verify_tools():
    registry = await ToolRegistry.get_instance()

    # List all tools
    tools = await registry.list_tools(enabled_only=True)
    print(f"Registered tools: {len(tools)}")
    for tool in tools:
        print(f"  - {tool.name} ({tool.tool_type.value})")

    # Get stats
    stats = await registry.get_registry_stats()
    print(f"Registry stats: {stats}")

    # Check specific tool health
    recon_tools = await registry.find_tools_by_type(ToolType.RECON)
    for tool in recon_tools:
        health = await registry.get_tool_health(tool.tool_id)
        print(f"  {tool.metadata.name}: {'✓' if health.healthy else '✗'}")
```

---

## API Reference

### ToolRegistry.get_instance()

```python
registry = await ToolRegistry.get_instance()
```

Get singleton Tool Registry instance (lazy initialization, idempotent).

**Returns**: ToolRegistry singleton

**Example**:
```python
tool_registry = await ToolRegistry.get_instance()
```

---

### ToolRegistry.start()

```python
await registry.start()
```

Start registry and launch heartbeat loop. Call once in FastAPI lifespan startup.

**Raises**: `ToolRegistryError` if already running

**Example**:
```python
registry = await ToolRegistry.get_instance()
await registry.start()  # Starts 60s heartbeat
```

---

### ToolRegistry.stop()

```python
await registry.stop()
```

Stop registry, stop heartbeat, shutdown all tools gracefully. Call in lifespan shutdown.

**Example**:
```python
await registry.stop()  # Graceful shutdown of all tools
```

---

### ToolRegistry.register_tool()

```python
await registry.register_tool(tool: BaseTool) -> None
```

Register tool in registry.

**Process**:
1. Call `tool.initialize()` (may raise)
2. Set status to READY
3. Add to _tools and _tools_by_name

**Args**:
- `tool` (BaseTool): Tool instance to register

**Raises**:
- `ToolRegistryError`: Tool already registered with different name
- Any exception from `tool.initialize()`

**Example**:
```python
nmap_tool = NmapTool()
await registry.register_tool(nmap_tool)
```

---

### ToolRegistry.unregister_tool()

```python
await registry.unregister_tool(tool_id: UUID) -> None
```

Unregister tool and shutdown gracefully.

**Args**:
- `tool_id` (UUID): Tool ID to unregister

**Raises**:
- `ToolNotFoundError`: Tool not found

**Example**:
```python
await registry.unregister_tool(tool_id)
```

---

### ToolRegistry.get_tool()

```python
tool = await registry.get_tool(tool_id: UUID) -> BaseTool
```

Get tool by ID.

**Args**:
- `tool_id` (UUID): Tool ID

**Returns**: BaseTool instance

**Raises**:
- `ToolNotFoundError`: Tool not found

**Example**:
```python
tool = await registry.get_tool(UUID("12345..."))
```

---

### ToolRegistry.get_tool_by_name()

```python
tool = await registry.get_tool_by_name(name: str) -> BaseTool
```

Get tool by name (convenience lookup).

**Args**:
- `name` (str): Tool name (e.g., "nmap-scanner")

**Returns**: BaseTool instance

**Raises**:
- `ToolNotFoundError`: Tool not found

**Example**:
```python
tool = await registry.get_tool_by_name("nmap-scanner")
```

---

### ToolRegistry.list_tools()

```python
tools = await registry.list_tools(
    enabled_only: bool = False,
    status_filter: Optional[ToolStatus] = None
) -> List[ToolMetadata]
```

List registered tools with optional filtering.

**Args**:
- `enabled_only` (bool): Filter to enabled tools only
- `status_filter` (ToolStatus): Filter to specific status

**Returns**: List of ToolMetadata

**Example**:
```python
# All enabled tools
enabled = await registry.list_tools(enabled_only=True)

# Tools in READY status
ready = await registry.list_tools(status_filter=ToolStatus.READY)
```

---

### ToolRegistry.find_tools_by_type()

```python
tools = await registry.find_tools_by_type(
    tool_type: ToolType,
    available_only: bool = True
) -> List[BaseTool]
```

Find tools by operational type.

**Args**:
- `tool_type` (ToolType): Tool type to match
- `available_only` (bool): Filter to available (READY + enabled) only

**Returns**: List of BaseTool instances

**Example**:
```python
# All RECON tools that are available
recon = await registry.find_tools_by_type(ToolType.RECON, available_only=True)

# All THREAT_INTEL tools including disabled
threat_intel = await registry.find_tools_by_type(
    ToolType.THREAT_INTEL, available_only=False
)
```

---

### ToolRegistry.get_tool_health()

```python
report = await registry.get_tool_health(tool_id: UUID) -> ToolHealthReport
```

Get health report for specific tool.

**Args**:
- `tool_id` (UUID): Tool ID to check

**Returns**: ToolHealthReport

**Raises**:
- `ToolNotFoundError`: Tool not found

**Example**:
```python
health = await registry.get_tool_health(tool_id)
if health.healthy:
    print(f"✓ Tool healthy")
else:
    print(f"✗ Tool unhealthy: {health.message}")
```

---

### ToolRegistry.get_registry_stats()

```python
stats = await registry.get_registry_stats() -> dict
```

Get registry statistics and overview.

**Returns**:
```python
{
    "total_tools": 5,
    "enabled_tools": 4,
    "status_distribution": {
        "ready": 3,
        "busy": 1,
        "error": 0,
        "disabled": 1
    },
    "tools_by_type": {
        "recon": 2,
        "scanner": 1,
        "threat_intel": 1,
        "dfir": 1,
        "siem": 0,
        "reporting": 0,
        "utility": 0
    },
    "heartbeat_interval": 60
}
```

**Example**:
```python
stats = await registry.get_registry_stats()
print(f"Tools registered: {stats['total_tools']}")
print(f"Status distribution: {stats['status_distribution']}")
```

---

## Best Practices

### 1. Always Set decision_id

Link tool execution back to agent decision:

```python
tool_request = ToolExecutionRequest(
    tool_name="nmap-scanner",
    action="scan",
    parameters={"target": "..."},
    decision_id=f"decision-{task_id}",  # ✓ CRITICAL
    agent_id=self.agent_id,
    organization_id=context.organization_id
)
```

Not setting decision_id loses traceability for learning in Phase 3+.

### 2. Use find_tools_by_type() for Agent Routing

Agents should query for tools by type, not by name:

```python
# ✓ Good: Flexible routing
recon_tools = await registry.find_tools_by_type(ToolType.RECON, available_only=True)
if recon_tools:
    tool = recon_tools[0]  # Use first available
    await tool.execute(request)

# ✗ Bad: Hard-coded tool name
tool = await registry.get_tool_by_name("nmap-scanner")
```

### 3. Handle Tool Timeout

Tools may timeout; handle gracefully:

```python
result = await tool.execute(request)
if result.status == ExecutionStatus.TIMEOUT:
    self._logger.warning(
        "Tool execution timed out",
        extra={
            "tool_name": request.tool_name,
            "timeout_seconds": request.timeout_seconds
        }
    )
    # Fallback behavior: retry, use cached result, skip analysis
```

### 4. Always Check normalized_output

Never rely on raw_output; always use normalized schema:

```python
# ✓ Good: Standardized schema
findings = result.normalized_output["findings"]
severity = result.normalized_output["severity"]

# ✗ Bad: Tool-specific output
findings = result.raw_output["nmap"]["host"]["hostnames"]
```

### 5. Implement initialize() Rigorously

Catch misconfigurations early:

```python
async def initialize(self) -> None:
    # Check binary
    if not shutil.which("nmap"):
        raise RuntimeError("nmap binary not found")

    # Check API key (future)
    # if not self.api_key:
    #     raise RuntimeError("API key not configured")

    # Test connectivity
    # try:
    #     await self._test_connection()
    # except Exception as e:
    #     raise RuntimeError(f"Cannot connect to service: {e}")

    self._logger.info("Initialization complete")
```

### 6. Log Structured Data

Include tool_id, action, execution_time for observability:

```python
self._logger.info(
    "Tool execution completed",
    extra={
        "tool_id": str(self.tool_id),
        "tool_name": self.metadata.name,
        "action": request.action,
        "status": result.status.value,
        "execution_time_ms": result.execution_time_ms,
        "tool_execution_id": result.tool_execution_id,
        "decision_id": result.decision_id
    }
)
```

### 7. Never Raise in execute()

Catch **all** exceptions:

```python
async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
    try:
        # ... execution logic
        return self._build_result(request, status=ExecutionStatus.SUCCESS, ...)
    except TimeoutError:
        return self._build_result(request, status=ExecutionStatus.TIMEOUT, error="...")
    except Exception as e:
        self._mark_error(str(e))
        return self._build_result(request, status=ExecutionStatus.FAILED, error=str(e))
```

### 8. Validate Actions Early

Call `_validate_action()` before dispatching:

```python
async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
    try:
        self._validate_action(request.action)  # Raises ValueError
        # ... proceed
    except ValueError as e:
        return self._build_result(request, status=ExecutionStatus.FAILED, error=str(e))
```

### 9. Monitor Tool Health Proactively

Use get_registry_stats() in diagnostics:

```python
# Health check endpoint
@app.get("/health/tools")
async def tools_health():
    registry = await ToolRegistry.get_instance()
    stats = await registry.get_registry_stats()

    return {
        "status": "healthy" if stats["enabled_tools"] > 0 else "degraded",
        "stats": stats
    }
```

### 10. Fill Normalization Schema Completely

Always populate findings[], summary, severity, metadata:

```python
normalized_output = {
    "findings": [
        {
            "finding_id": "f1",
            "finding_type": "open_port",
            "port": 22,
            "service": "ssh",
            "confidence": "high"
        }
    ],
    "summary": f"Found {len(findings)} open ports on target",
    "severity": "high",  # critical / high / medium / low / info
    "metadata": {
        "tool_version": "7.92",
        "scan_type": "syn",
        "scan_time_seconds": 2.3
    }
}
```

---

## FAQ

### Q: Can I use blocking I/O in tool.execute()?

**A**: Yes, but it blocks the event loop. For long-running operations (30+ seconds), use:

```python
import asyncio

async def execute(self, request):
    # Run blocking I/O in thread pool
    result = await asyncio.to_thread(subprocess.run, ["nmap", ...])
    # Continue...
```

### Q: How do I test a tool before registering?

**A**: Instantiate and call initialize(), health_check():

```python
nmap = NmapTool()
try:
    await nmap.initialize()
    health = await nmap.health_check()
    assert health.healthy
    print("✓ Tool ready")
except Exception as e:
    print(f"✗ Tool broken: {e}")
```

### Q: Can I modify tool metadata after registration?

**A**: No. ToolMetadata is frozen (immutable). To change config, unregister and re-register:

```python
await registry.unregister_tool(tool.tool_id)
tool = NewTool(new_config)
await registry.register_tool(tool)
```

### Q: How do I disable a tool without unregistering?

**A**: Set `enabled=False` at registration time, then toggle:

```python
# At registration
metadata = ToolMetadata(..., enabled=False)

# Later, enable it (requires unregister + re-register for now)
```

Future: Add `registry.enable_tool(tool_id)` / `disable_tool(tool_id)` methods.

### Q: What if a tool hangs?

**A**: Implement timeout in execute():

```python
async def execute(self, request):
    try:
        result = await asyncio.wait_for(
            self._run_subprocess(request),
            timeout=request.timeout_seconds
        )
    except asyncio.TimeoutError:
        return self._build_result(request, status=ExecutionStatus.TIMEOUT)
```

### Q: How do I track decision → tool → outcome?

**A**: Use decision_id and tool_execution_id:

```
Agent Decision
  ├── decision_id = "decide-12345"
  └── Tool Execution
      ├── tool_execution_id = "uuid-xxx"
      ├── decision_id = "decide-12345"  # Linked
      └── Result: {"findings": [...]}

Future (Phase 3+):
  Query: SELECT * FROM decisions
         WHERE decision_id = "decide-12345"
         JOIN tool_executions USING (decision_id)
         WHERE tool_execution_id = "uuid-xxx"
```

---

## Summary

Tool Manager Framework provides:
- ✓ Singleton registry for all tools
- ✓ Lifecycle management: initialize → register → ready → heartbeat → shutdown
- ✓ Health monitoring with auto-recovery (ERROR → READY)
- ✓ Standardized execution + normalization contract
- ✓ Full traceability: decision_id → tool_execution_id → outcome
- ✓ Type-based routing for agent discovery

Ready to implement concrete tool adapters in Phase 2 Step 3.
