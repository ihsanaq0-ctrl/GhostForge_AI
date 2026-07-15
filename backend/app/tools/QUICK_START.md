<!-- filepath: backend/app/tools/QUICK_START.md -->

# Tool Manager Framework — Quick Start

## 5-Minute Overview

### What Is It?
Central system for managing external tools (nmap, Shodan, Wazuh, etc.). Agents don't call tools directly—they request tool execution through this framework.

### Why?
- **Centralized**: Single registry for all tools
- **Traceable**: Every execution linked to agent decision (decision_id → tool_execution_id)
- **Resilient**: Health monitoring with auto-recovery
- **Standardized**: All tools output same normalized schema

### Architecture
```
Agent (RED_TEAM, BLUE_TEAM, etc.)
  ↓
Tool Manager (ToolRegistry singleton)
  ├─ Registration (register_tool, unregister_tool)
  ├─ Discovery (find_tools_by_type, get_tool_by_name)
  ├─ Execution (tool.execute)
  ├─ Health (heartbeat loop, get_tool_health)
  └─ Observability (get_registry_stats)
  ↓
Tool Adapters (Phase 2 Step 3+)
  ├─ NmapAdapter
  ├─ ShodanAdapter
  ├─ WazuhAdapter
  └─ ... 12 more adapters
```

---

## 30-Second Integration

### 1. Get Registry Singleton
```python
from app.tools.registry import ToolRegistry

registry = await ToolRegistry.get_instance()
```

### 2. Start Registry (in FastAPI lifespan)
```python
@app.lifespan
async def lifespan(app: FastAPI):
    await registry.start()  # Start heartbeat (60s)
    yield
    await registry.stop()   # Graceful shutdown
```

### 3. Find Tools by Type
```python
recon_tools = await registry.find_tools_by_type(ToolType.RECON)
```

### 4. Execute Tool
```python
request = ToolExecutionRequest(
    tool_name="nmap-scanner",
    action="scan",
    parameters={"target": "192.168.1.1"},
    decision_id="decide-123",  # CRITICAL: Links to agent decision
    agent_id=agent_id
)
result = await tool.execute(request)
```

### 5. Process Result
```python
if result.status == ExecutionStatus.SUCCESS:
    findings = result.normalized_output["findings"]
    severity = result.normalized_output["severity"]
```

---

## Key Concepts

### tool_execution_id
**Primary trace key** — Links tool execution back to agent decision:
```
decision_id = "decide-Y"
  └── tool_execution_id = "uuid-X"
      └── normalized_output: {findings, summary, severity}
```
Use for Phase 3+ learning.

### ToolMetadata (Frozen)
Immutable after registration:
```python
{
    "tool_id": "uuid-...",
    "name": "nmap-scanner",
    "tool_type": "recon",
    "supported_actions": ["scan", "ping"],
    "timeout_seconds": 600
}
```

### ToolRuntimeState (Mutable)
Changes at runtime:
```python
{
    "status": "ready",           # READY, BUSY, ERROR, INITIALIZING, DISABLED, SHUTDOWN
    "last_heartbeat": "2026-06-09T10:30:00",
    "active_execution_id": None,
    "execution_count": 42,
    "error_count": 1
}
```

### Normalized Output (Required)
Every tool result must have:
```python
{
    "findings": [                # List of findings
        {"port": 22, "service": "ssh", "state": "open"}
    ],
    "summary": "Found 3 open ports",
    "severity": "high",          # critical / high / medium / low / info
    "metadata": {                # Tool-specific context
        "tool_version": "7.92",
        "scan_time": "2.3s"
    }
}
```

---

## Common Tasks

### List All Tools
```python
tools = await registry.list_tools(enabled_only=True)
for tool in tools:
    print(f"{tool.name}: {tool.tool_type.value}")
```

### Get Tool Health
```python
health = await registry.get_tool_health(tool_id)
if health.healthy:
    print("✓ Tool ready")
else:
    print(f"✗ Tool down: {health.message}")
```

### Get Registry Stats
```python
stats = await registry.get_registry_stats()
print(f"Total tools: {stats['total_tools']}")
print(f"By type: {stats['tools_by_type']}")
```

### Register Custom Tool
```python
class MyTool(BaseTool):
    TOOL_TYPE = ToolType.UTILITY
    SUPPORTED_ACTIONS = ["action1", "action2"]

    async def initialize(self) -> None:
        # Validate setup
        pass

    async def execute(self, request) -> ToolExecutionResult:
        # Never raise — catch all exceptions
        try:
            # ... execution logic
            return self._build_result(request, ExecutionStatus.SUCCESS, ...)
        except Exception as e:
            return self._build_result(request, ExecutionStatus.FAILED, error=str(e))

    async def health_check(self) -> ToolHealthReport:
        # Return health status
        pass

# Register
tool = MyTool()
await registry.register_tool(tool)
```

---

## Enumerations

### ToolType
```python
RECON           # Port scanning, DNS, subdomain discovery
SCANNER         # Vulnerability scanning
THREAT_INTEL    # CVE, IOC, threat actor data
DFIR            # Forensics, memory analysis
SIEM            # Log ingestion, alerts
REPORTING       # Report generation
UTILITY         # WHOIS, screenshots, encoding
```

### ToolStatus
```python
INITIALIZING    # Tool starting up
READY           # Ready to execute
BUSY            # Currently executing
ERROR           # Health check failed
DISABLED        # Admin disabled
SHUTDOWN        # Graceful stop
```

### ExecutionStatus
```python
PENDING         # Waiting to start
RUNNING         # Currently executing
SUCCESS         # Completed successfully
FAILED          # Execution failed
TIMEOUT         # Execution timed out
CANCELLED       # Execution cancelled
```

---

## Best Practices

1. **Always Set decision_id**
   ```python
   tool_request = ToolExecutionRequest(
       ...
       decision_id=f"decision-{task_id}"  # ✓ CRITICAL
   )
   ```

2. **Use Type-Based Discovery**
   ```python
   # ✓ Good: Flexible
   tools = await registry.find_tools_by_type(ToolType.RECON)
   
   # ✗ Bad: Hard-coded
   tool = await registry.get_tool_by_name("nmap-scanner")
   ```

3. **Handle Timeouts**
   ```python
   if result.status == ExecutionStatus.TIMEOUT:
       # Fallback behavior
   ```

4. **Use Normalized Output**
   ```python
   # ✓ Good: Standardized
   findings = result.normalized_output["findings"]
   
   # ✗ Bad: Tool-specific
   findings = result.raw_output["nmap"]["host"]
   ```

5. **Never Rely on execute() Raising**
   ```python
   result = await tool.execute(request)
   # Always check result.status
   # Never expect exceptions
   ```

---

## Files & Documentation

| File | Purpose |
|------|---------|
| `ARCHITECTURE.md` | Full system design (read first) |
| `INTEGRATION_GUIDE.md` | Complete API reference (code examples) |
| `QUICK_START.md` | This file (5-minute overview) |
| `DELIVERABLES.md` | Feature checklist (what's included) |
| `CHECKPOINT.md` | Phase summary (context) |

---

## Next: Phase 2 Step 3

Concrete tool adapters are implemented in Phase 2 Step 3:
- NmapAdapter (port scanning)
- ShodanAdapter (device search)
- WazuhAdapter (SIEM)
- VirusTotalAdapter (threat intel)
- YaraAdapter (malware detection)
- VolatilityAdapter (memory forensics)
- + 8 more adapters

Each adapter extends `BaseTool` and implements:
- `async initialize()` — Validate dependencies
- `async execute(request)` — Run tool (never raise)
- `async health_check()` — Report health

---

## FAQ

**Q: Can agents call tools directly?**
A: No. Always go through ToolRegistry:
```python
registry = await ToolRegistry.get_instance()
tool = await registry.get_tool_by_name("...")
result = await tool.execute(request)
```

**Q: What if a tool hangs?**
A: Set timeout in request:
```python
request = ToolExecutionRequest(..., timeout_seconds=60)
```
Tool adapter is responsible for timeout enforcement.

**Q: How do I trace decisions → outcomes?**
A: Use decision_id + tool_execution_id:
```
Agent Decision: decision_id = "decide-Y"
  └── Tool Execution: tool_execution_id = "uuid-X", decision_id = "decide-Y"
      └── Phase 3+ Learning: Query by decision_id for feedback
```

**Q: Can I modify tool config after registration?**
A: No. ToolMetadata is frozen. Unregister and re-register:
```python
await registry.unregister_tool(tool_id)
new_tool = NewTool(new_config)
await registry.register_tool(new_tool)
```

**Q: How often does heartbeat run?**
A: Every 60 seconds. Tools failing health check → ERROR. Tools recovering → READY (auto).

**Q: What if tool.execute() raises an exception?**
A: It shouldn't. BaseTool rule: never raise. If it does anyway, catch it:
```python
try:
    result = await tool.execute(request)
except Exception as e:
    # Tool broken; report error
```

---

## Cheat Sheet

```python
# Get registry
registry = await ToolRegistry.get_instance()

# Start/stop (lifespan)
await registry.start()   # Launches 60s heartbeat
await registry.stop()    # Graceful shutdown

# Register
await registry.register_tool(my_tool)

# Find tools
by_id = await registry.get_tool(tool_id)
by_name = await registry.get_tool_by_name("nmap-scanner")
by_type = await registry.find_tools_by_type(ToolType.RECON)
all_tools = await registry.list_tools()

# Health
health = await registry.get_tool_health(tool_id)
stats = await registry.get_registry_stats()

# Execute
request = ToolExecutionRequest(
    tool_name="...",
    action="...",
    parameters={...},
    decision_id="decide-...",
    agent_id=agent_id
)
result = await tool.execute(request)
```

---

Start with `ARCHITECTURE.md` for full context, then refer to `INTEGRATION_GUIDE.md` for detailed examples.
