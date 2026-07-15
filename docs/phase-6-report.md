# Phase 6 — Tool Auto-Deployer: Completion Report

> **Duration:** 1 session | **Status:** ✅ Complete | **Next:** Phase 7 — Frontend API Integration

---

## What Was Built

Phase 6 enables the chatbot to deploy, monitor, and tear down Docker containers for security tools on demand — no manual setup required.

---

## Components

### DockerDeployer Service

**File:** `backend/app/services/deployer.py`

| Feature | Detail |
|---------|--------|
| Docker SDK | Uses `docker-py` (`docker.from_env()`) — async-safe via `asyncio.Lock` |
| Concurrent limit | Max 5 deployments at a time |
| TTL auto-cleanup | Periodic cleanup loop (every 10 min). 7 days for persistent services (Wazuh, Velociraptor, MISP), 24h for red-team tools, 1h for scanners |
| Graceful shutdown | Stops all containers on `stop()` |
| Singleton | `get_deployer()` with module-level singleton |

**Predefined services (6):**

| Service | Image | Ports | Memory |
|---------|-------|-------|--------|
| Wazuh | `wazuh/wazuh-manager:4.7` | 55000, 1514-1516 | 2G |
| Velociraptor | `ghcr.io/velociraptor/velociraptor:latest` | 8001 | 1G |
| MISP | `harvarditsecurity/misp:latest` | 443, 80 | 4G |
| Metasploit | `metasploitframework/metasploit-framework:latest` | 55553 | 2G |
| Gophish | `gophish/gophish:latest` | 3333, 80, 443 | 512M |
| Ollama | `ollama/ollama:latest` | 11434 | 8G |

### DeployerTool

**File:** `backend/app/tools/deployer/deployer_tool.py`

Wraps `DockerDeployer` as a `BaseTool`, making it invocable through the standard tool interface.

| Action | Parameters | Returns |
|--------|-----------|---------|
| `deploy` | `service`, `config` (optional overrides) | Success/failure with container ID |
| `teardown` | `service` | Confirmation |
| `status` | `service` (or omit for all) | Health, uptime, recent logs |
| `list` | — | All active deployments |
| `logs` | `service` | Recent container logs (tail 20) |

### Chatbot Integration

Updated `_handle_deployment()` in `ChatOrchestratorAgent`:

> "deploy wazuh" → DeployerTool.deploy(service="wazuh") → container starts → "Wazuh deployed (container: a1b2c3d4e5f6)"
>
> "what's deployed?" → DeployerTool.list() → "🟢 wazuh — running (up: 2.5h)\n🟢 misp — running (up: 0.5h)"
>
> "deploy everything" → deploys all 6 services sequentially with 2s pause between each
>
> "tear down misp" → DeployerTool.teardown(service="misp") → container stopped & removed

---

## Files Changed

| Action | Files |
|--------|-------|
| **New** | `services/deployer.py` (DockerDeployer + service definitions) |
| **New** | `tools/deployer/__init__.py` |
| **New** | `tools/deployer/deployer_tool.py` (DeployerTool) |
| **Modified** | `main.py` (tool registration) |
| **Modified** | `agents/chat_orchestrator_agent.py` (deployment handler) |
| **Modified** | `requirements.txt` (added `docker>=7.0.0`) |

---

## Ready for Phase 7

With Phase 6 complete:
- ✅ DockerDeployer manages container lifecycle
- ✅ DeployerTool registered as standard BaseTool
- ✅ Chatbot can deploy/teardown/monitor services
- ✅ TTL-based auto-cleanup prevents resource leaks
- ✅ 6 pre-defined security services ready to deploy
