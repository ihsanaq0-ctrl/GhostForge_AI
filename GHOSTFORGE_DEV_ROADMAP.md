# GhostForge AI — Development Roadmap (Option 2: True Auto-Deploy)

> The chatbot is the primary interface. Every capability built in every phase is automatically accessible through conversation.
> **Rule: One phase at a time. Complete one phase fully before starting the next.**

---

## Phase 0: Security Hotfixes 🔴 (~28h)

**Goal:** Fix every critical security issue that would get the platform hacked immediately.

| # | Task | Files |
|---|------|-------|
| 0.1 | Replace hardcoded JWT secret — validate on startup, refuse to start if default | `backend/app/core/config.py:54` |
| 0.2 | Add rate limiting to auth endpoints (register 3/min, login 10/min, refresh 10/min) | `backend/app/api/v1/endpoints/auth.py` |
| 0.3 | Add `Depends(get_current_user)` to memory, orchestration, knowledge-graph, learning endpoints | `endpoints/memory.py`, `orchestration.py`, `knowledge_graph/*.py`, `learning.py` |
| 0.4 | Fix token blacklist hash inconsistency — standardize to full raw token hash | `dependencies/auth.py:60`, `endpoints/auth.py:227-228` |
| 0.5 | Fix permanent account lockout — use `locked_until` with 15-min auto-unlock | `services/auth.py:87-91`, `models/user.py` |
| 0.6 | Fix startup failure swallowing — critical services cause "unhealthy" status | `backend/app/main.py:138-303` |
| 0.7 | Make `cancel_task` actually cancel running asyncio tasks | `orchestrator/manager/orchestrator.py:221-245` |
| 0.8 | Fix singleton race conditions — remove broken `__new__`, add locks | `orchestrator/manager/orchestrator.py:34-38`, `dependencies.py` |
| 0.9 | Verify `is_superuser` from DB on each request, not from JWT claim | `dependencies/auth.py` |
| 0.10 | Bound `_tasks`/`_results` dictionaries (max 10k, LRU eviction) | `orchestrator/manager/orchestrator.py:69-70` |
| 0.11 | Standardize env var names across all files | `.env.*`, `scripts/*.sh`, `docker-compose.yml`, `Makefile` |
| 0.12 | Add ErrorBoundary to frontend root layout | `frontend/app/layout.tsx` |
| 0.13 | Add auth guards to protected frontend pages | All protected pages + new `lib/auth-guard.tsx` |
| 0.14 | Add `zod` to `package.json` | `frontend/package.json` |
| 0.15 | Fix orchestrator singleton double-init bug — `_initialized` check runs after `__new__` | `orchestrator/manager/orchestrator.py` |

---

## Phase 1: Infrastructure Fixes 🟠 (~18h)

**Goal:** Make the platform deployable, consistent, and stable across environments.

| # | Task | Files |
|---|------|-------|
| 1.1 | Fix Docker Compose for production — separate dev/prod, add healthchecks + restart policies | `docker-compose.yml`, `docker-compose.prod.yml` |
| 1.2 | Fix K8s manifests — probes, resource limits, secret encoding | `infra/k8s/*.yaml` |
| 1.3 | Fix CI/CD pipelines — DB services in test runners, fix deprecated actions, fix staging config | `.github/workflows/*.yml` |
| 1.4 | Env var consistency audit — one `.env.template` as source of truth | All env + compose + k8s files |
| 1.5 | Fix Alembic migrations — add Phase 0 schema changes, fix async URL | `backend/alembic/`, `alembic_config.py` |
| 1.6 | Add resource limits to all Docker Compose services | `docker-compose.yml`, `docker-compose.prod.yml` |
| 1.7 | Fix frontend build pipeline — deps, TypeScript config, Tailwind paths | `frontend/package.json`, `next.config.js` |
| 1.8 | Fix shell syntax error | `scripts/stop.sh:110` |
| 1.9 | Fix `make seed` and `make db-restore` | `Makefile:148,158-159` |
| 1.10 | Update Makefile to `docker compose` (v2) instead of deprecated v1 | `Makefile` |

---

## Phase 2: Fix Tool Stubs 🟠 (~22h)

**Goal:** Replace 3 stub tools with real working adapters.

| # | Task | Files |
|---|------|-------|
| 2.1 | Fix Metasploit stub — msfrpc client (msgpack protocol). Actions: exploit, sessions, workspace | `backend/app/tools/integrations/red_team.py` |
| 2.2 | Fix Sliver C2 stub — gRPC client with protobuf stubs + mTLS. Actions: generate implant, list beacons | `backend/app/tools/integrations/red_team.py` |
| 2.3 | Fix Gophish stub — REST client. Actions: create/launch campaign, results, templates | `backend/app/tools/integrations/red_team.py` |
| 2.4 | Register all 3 tools in startup — conditional on config | `backend/app/main.py` |
| 2.5 | Add config values for all 3 tools | `backend/app/core/config.py` |
| 2.6 | Remove old simulated adapters (`integrations/wazuh.py`, `integrations/velociraptor.py`) | `backend/app/integrations/` |
| 2.7 | Write integration guide — what each tool needs (server, credentials, firewall) | New `docs/INTEGRATIONS_GUIDE.md` |

---

## Phase 3: Chatbot Foundation 🤖 (~36h)

**Goal:** Build the core chatbot agent, WebSocket endpoint, and chat UI.

| # | Task | Files |
|---|------|-------|
| 3.1 | Create `ChatOrchestratorAgent` — extends BaseAgent. Regex intent parser (~20 patterns). Maps NL → TaskType | New `backend/app/agents/chat_orchestrator_agent.py` |
| 3.2 | Create WebSocket endpoint — `/api/v1/chat/ws`. Token auth, message/response JSON, interim updates | New `backend/app/api/v1/endpoints/chat.py` |
| 3.3 | Create conversation memory — in-memory dict with TTL (1h), 50 msg limit per conversation | New `backend/app/memory/chat_store.py` |
| 3.4 | Wire ChatOrchestratorAgent to WebSocket — receive → parse → execute → stream → store | `chat.py` + `chat_orchestrator_agent.py` |
| 3.5 | Build Chat UI — message bubbles, typing indicator, WebSocket reconnect, markdown, auto-scroll | New `frontend/app/chat/page.tsx` |
| 3.6 | Add REST fallback — `POST /api/v1/chat/message` | `chat.py` |
| 3.7 | Register chat router | `backend/app/api/v1/routers.py` |
| 3.8 | Add `/chat` to header navigation | `frontend/components/Header.tsx` |
| 3.9 | Write tests — intent parsing, task submission, error handling | New `backend/tests/test_chat_orchestrator.py` |

---

## Phase 4: Chatbot Capabilities 🧠 (~32h)

**Goal:** Chatbot can invoke any tool or agent through natural language. LLM-powered intent parsing.

| # | Task | Files |
|---|------|-------|
| 4.1 | Create LLM service — `LLMProvider` interface, `OllamaProvider`, `MockProvider` | New `backend/app/services/llm.py` |
| 4.2 | Upgrade intent parser to LLM — fallback to regex on failure/timeout | `chat_orchestrator_agent.py` |
| 4.3 | Tool invocation — detect `invoke_tool`, lookup in ToolRegistry, execute, format results | `chat_orchestrator_agent.py` |
| 4.4 | Agent invocation — detect `invoke_agent`, lookup in AgentRegistry, execute, format results | `chat_orchestrator_agent.py` |
| 4.5 | Multi-step decomposition — break goals into sub-tasks, submit to Orchestrator | `chat_orchestrator_agent.py` |
| 4.6 | Proactive suggestions — post-execution follow-up recommendations | `chat_orchestrator_agent.py` |
| 4.7 | Stream interim results via WebSocket for multi-step ops | `chat.py` |
| 4.8 | `query_memory` intent — search past findings via MemoryManager | `chat_orchestrator_agent.py` |
| 4.9 | `status` intent — platform health (agents, tools, deployments) | `chat_orchestrator_agent.py` |
| 4.10 | Integration tests — tool/agent invocation, multi-step, LLM fallback | New `backend/tests/test_chat_integration.py` |

---

## Phase 5: Local Tool Adapters 🛠️ (~30h)

**Goal:** Add 4 local security tools that run directly on the platform machine.

| # | Task | Files |
|---|------|-------|
| 5.1 | Create `LocalTool` base class — subprocess mgmt, timeout, health check, sandbox | New `backend/app/tools/local/base.py` |
| 5.2 | Build NmapTool — `quick_scan`, `full_scan`, `os_detection`, `vuln_scan`. XML parsing | New `backend/app/tools/local/nmap.py` |
| 5.3 | Build NucleiTool — `scan_target`, `scan_template`, `list_templates`. JSON parsing | New `backend/app/tools/local/nuclei.py` |
| 5.4 | Build YARATool — `scan_file`, `scan_process`, `scan_directory`. Bundle default rules | New `backend/app/tools/local/yara.py` |
| 5.5 | Build VolatilityTool — `image_info`, `list_processes`, `network_connections`, `scan_malware` | New `backend/app/tools/local/volatility.py` |
| 5.6 | Register all 4 tools — graceful skip if executables not installed | `backend/app/main.py` |
| 5.7 | Build sandbox runner — resource limits, timeout, temp isolation | `tools/local/sandbox.py` |
| 5.8 | Add config values — `LOCAL_TOOLS_ENABLED`, timeout, sandbox toggle | `backend/app/core/config.py` |
| 5.9 | Write tests — command construction, output parsing, sandbox enforcement | `backend/tests/test_tools_local.py` |

---

## Phase 6: Tool Auto-Deployer 🐳 (~40h)

**Goal:** Chatbot deploys/tears down Wazuh, Velociraptor, MISP, and other containers on demand.

| # | Task | Files |
|---|------|-------|
| 6.1 | Create `DockerDeployer` — deploy/teardown/status/logs via Docker SDK. 5 concurrent max | New `backend/app/services/deployer.py` |
| 6.2 | Define deployable services — Wazuh, Velociraptor, MISP, Metasploit, Gophish, single-use Nmap/Nuclei | New `backend/app/services/deployer_configs.py` |
| 6.3 | Create `DeployerTool` — wraps DockeDeployer as a BaseTool. Actions: deploy, teardown, status, list, logs | New `backend/app/tools/deployer/deployer_tool.py` |
| 6.4 | Wire DeployerTool into chatbot — "deploy wazuh" → tool invocation; "deploy everything" → multi-step | `chat_orchestrator_agent.py` |
| 6.5 | Build "Secure my company network" plan — deploy Wazuh → Velociraptor → Nmap → Nuclei → report | New `backend/app/agents/plans/network_secure_plan.py` |
| 6.6 | Post-deployment health monitoring — poll service health for 5 min after deploy | `deployer.py` |
| 6.7 | Resource tracking — container CPU/memory, uptime, port assignments, history | `deployer.py` |
| 6.8 | TTL-based cleanup — 24h scanning tools, 7d persistent services. Graceful SIGTERM → SIGKILL | `deployer.py` |
| 6.9 | "What's deployed?" intent — list active deployments with health | `chat_orchestrator_agent.py` |
| 6.10 | Write tests — mocked Docker SDK, lifecycle, TTL, concurrent caps | `backend/tests/test_deployer.py` |

---

## Phase 7: Frontend API Integration 🖥️ (~36h)

**Goal:** All pages show live data. Chatbot remains primary, UI is the window.

| # | Task | Files |
|---|------|-------|
| 7.1 | Connect Agents page | `frontend/app/agents/page.tsx` |
| 7.2 | Connect Orchestration page | `frontend/app/orchestration/page.tsx` |
| 7.3 | Connect Memory page | `frontend/app/memory/page.tsx` |
| 7.4 | Connect Knowledge-Graph page | `frontend/app/knowledge-graph/page.tsx` |
| 7.5 | Connect Integrations page | `frontend/app/integrations/page.tsx` |
| 7.6 | Connect Admin page | `frontend/app/admin/page.tsx` |
| 7.7 | Connect Audit page + add audit log API endpoint | `frontend/app/audit/page.tsx` + `endpoints/audit_log.py` |
| 7.8 | Connect Red-Team pages (campaigns, C2, payload, findings, purple) | `frontend/app/red-team/*/page.tsx` |
| 7.9 | Add loading/error/empty states to all newly connected pages | Various |
| 7.10 | Create Settings page + fix footer links + remove dead code | Various |

---

## Phase 8: Operations & Monitoring 📊 (~27h)

**Goal:** Production readiness — monitoring, alerting, runbooks, compliance.

| # | Task | Files |
|---|------|-------|
| 8.1 | Fix CD production pipeline — approval gate, health gate, rollback | `.github/workflows/cd-production.yml` |
| 8.2 | Add Prometheus metrics — tool/agent/task counters, HTTP latency, deployment gauge | `backend/app/core/metrics.py` |
| 8.3 | Add Grafana dashboards — backend health, tools, agents, infrastructure | `infra/monitoring-docker-compose.yml` |
| 8.4 | Write production runbook — startup, failures, backup/restore, incident response | New `docs/runbook.md` |
| 8.5 | Add structured logging — JSON format, correlation IDs, rotation | `backend/app/core/logging.py` |
| 8.6 | Chatbot conversation analytics — per-conversation stats, success rate | New `backend/app/services/chat_analytics.py` |
| 8.7 | Add legal/compliance docs — data handling, encryption, RBAC, audit, licenses | `docs/compliance.md`, `docs/security-architecture.md` |
| 8.8 | Add license file | Root `LICENSE` |
| 8.9 | End-to-end test — full flow: "secure my network" → deploy → scan → report → teardown | Manual + script |

---

## Summary

| Phase | Time | Theme |
|-------|------|-------|
| **Phase 0** 🔴 | ~28h | Security Hotfixes — do first, non-negotiable |
| **Phase 1** 🟠 | ~18h | Infrastructure Fixes — deployable platform |
| **Phase 2** 🟠 | ~22h | Fix Tool Stubs — Metasploit, Sliver, Gophish |
| **Phase 3** 🤖 | ~36h | Chatbot Foundation — agent + WebSocket + UI |
| **Phase 4** 🧠 | ~32h | Chatbot Capabilities — LLM, tool/agent routing |
| **Phase 5** 🛠️ | ~30h | Local Tools — Nmap, Nuclei, YARA, Volatility |
| **Phase 6** 🐳 | ~40h | Tool Auto-Deployer — deploy Wazuh/Velociraptor/etc on demand |
| **Phase 7** 🖥️ | ~36h | Frontend API Integration — all pages show live data |
| **Phase 8** 📊 | ~27h | Operations & Monitoring — runbook, metrics, compliance |
| **Total** | **~270h** | **~6-7 weeks full-time** |

> **Rule: One phase at a time.** No skipping. Each phase must be complete and verified before the next starts.
