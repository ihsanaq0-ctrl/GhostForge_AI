# Phase 5 — Local Tool Adapters: Completion Report

> **Duration:** 1 session | **Status:** ✅ Complete | **Next:** Phase 6 — Tool Auto-Deployer

---

## What Was Built

Phase 5 added 4 local security tools that run directly on the platform machine — no external servers needed. These are the first tools that work completely standalone, making them ideal for the "anyone can use it" vision.

---

## Architecture

### LocalTool Base Class

**File:** `backend/app/tools/local/base.py`

New abstract base extending `BaseTool` for all subprocess-based tools.

**Key features:**
- `asyncio.create_subprocess_exec()` — non-blocking subprocess execution
- Configurable timeout (default 300s) with `asyncio.wait_for()`
- Health check via `shutil.which()` — reports unhealthy (not ERROR) if binary not installed, avoids unnecessary retries
- Standardized `_build_command(action, params)` → `List[str]` for subclasses
- Standardized `_parse_output(action, stdout, stderr, returncode)` → `Dict` for subclasses
- Structured `_build_result()` with duration tracking

---

## Tool Adapters

### NmapTool

**File:** `backend/app/tools/local/nmap.py`

| Feature | Detail |
|---------|--------|
| Binary | `nmap` |
| Actions | `quick_scan`, `full_scan`, `os_detection`, `vuln_scan` |
| Output | Parses XML (`-oX -`), extracts hosts, addresses, ports, services, OS fingerprints |
| Example | `quick_scan(target="10.0.0.1")` → `nmap --top-ports 1000 -sV -T4 -oX - 10.0.0.1` |

Returns: `{hosts: [{addresses, ports: [{port, protocol, service, version}], os}], total_hosts, total_ports, summary}`

### NucleiTool

**File:** `backend/app/tools/local/nuclei.py`

| Feature | Detail |
|---------|--------|
| Binary | `nuclei` |
| Actions | `scan_target`, `scan_template`, `list_templates` |
| Output | Parses JSON Lines output, groups findings by severity |
| Example | `scan_target(target="10.0.0.1", severity="medium,high,critical")` |

Returns: `{findings: [{template_id, name, severity, description, matched_at}], total_findings, summary}`

### YaraTool

**File:** `backend/app/tools/local/yara.py`

| Feature | Detail |
|---------|--------|
| Binary | `yara` |
| Actions | `scan_file`, `scan_directory`, `scan_process` |
| Output | Parses `rule_name target` output |
| Example | `scan_file(target="/path/to/file", rules="/path/to/rules.yara")` |

Returns: `{matches: [{rule, target}], total_matches, summary}`

### VolatilityTool

**File:** `backend/app/tools/local/volatility.py`

| Feature | Detail |
|---------|--------|
| Binary | `vol` (Volatility 3) |
| Actions | `image_info`, `list_processes`, `network_connections`, `scan_malware`, `dump_memory` |
| Output | Parses JSON output where available (Volatility 3 `--output json`) |
| Example | `list_processes(dump="/path/to/memory.dmp")` |

Returns action-specific structured data (processes with PIDs, network connections, malware indicators, or dump file paths).

---

## Integration

### Registration

All 4 tools registered in `backend/app/main.py` startup after red team tools:

```python
from app.tools.local import NmapTool, NucleiTool, YaraTool, VolatilityTool

for local_tool in [NmapTool(), NucleiTool(), YaraTool(), VolatilityTool()]:
    await registry.register_tool(local_tool)
```

Each tool's `initialize()` checks `shutil.which()` — if the binary isn't installed, the tool registers as unhealthy but doesn't error.

### Chatbot Integration

Updated `ChatOrchestratorAgent._handle_invoke_tool()` with local tool mappings:

| Intent | Tool | Action |
|--------|------|--------|
| `scan_ip` | NmapTool | `quick_scan` |
| `vuln_scan` | NucleiTool | `scan_target` |
| `os_detection` | NmapTool | `os_detection` |
| `scan_malware` | YaraTool | `scan_file` |
| `memory_forensics` | VolatilityTool | `list_processes` |

Users can now say: "scan IP 10.0.0.1" → NmapTool runs directly.

---

## Files Changed

| Action | Files |
|--------|-------|
| **New** | `tools/local/__init__.py` |
| **New** | `tools/local/base.py` (LocalTool base class) |
| **New** | `tools/local/nmap.py` (NmapTool) |
| **New** | `tools/local/nuclei.py` (NucleiTool) |
| **New** | `tools/local/yara.py` (YaraTool) |
| **New** | `tools/local/volatility.py` (VolatilityTool) |
| **Modified** | `main.py` (tool registration) |
| **Modified** | `agents/chat_orchestrator_agent.py` (tool invocation map) |

---

## Ready for Phase 6

With Phase 5 complete, the platform now has:
- ✅ 4 local tools that run independently (no servers needed)
- ✅ `LocalTool` base for easily adding more local tools
- ✅ All tools invocable through the chatbot
- ✅ Graceful degradation when binaries aren't installed
- ✅ XML/JSON output parsing for structured results

Phase 6 will build the **Tool Auto-Deployer** — the chatbot will be able to deploy Docker containers for Wazuh, Velociraptor, MISP, and other services on demand.
