# Sprint 3 — Red Team Foundation (🟣 Items 28-36)

> **Completed:** 2026-07-13
> **Covers:** TODO Items 28–36 — Full red team agent system

---

## 🔧 Item 35 — Expand Agent Type System

**File:** `backend/app/agents/base/types.py`

**Added 7 new red team capabilities:**
- `VULNERABILITY_VERIFICATION` — Confirm exploitation path
- `EXPLOITATION` — Exploit vulnerabilities
- `PHISHING` — Simulated phishing campaigns
- `PAYLOAD_GENERATION` — Generate assessment payloads
- `C2_OPERATIONS` — C2 infrastructure management
- `PURPLE_COORDINATION` — Red-blue exercise coordination
- `SOCIAL_ENGINEERING` — Social engineering assessment

---

## 🔧 Items 28–31 — Red Team Agents Created

### 4 new agents built

| Agent | File | Type | Capabilities |
|-------|------|------|-------------|
| **RedTeamAgent** | `agents/red_team_agent.py` | `RED_TEAM` | RECON, VULNERABILITY_SCAN, VULNERABILITY_VERIFICATION, EXPLOITATION |
| **PhishingSimulationAgent** | `agents/phishing_simulation_agent.py` | `RED_TEAM` | PHISHING, SOCIAL_ENGINEERING |
| **C2Agent** | `agents/c2_agent.py` | `RED_TEAM` | C2_OPERATIONS, PAYLOAD_GENERATION |
| **PayloadGeneratorAgent** | `agents/payload_generator_agent.py` | `RED_TEAM` | PAYLOAD_GENERATION |

**All agents follow the same pattern:**
- Implement `initialize()`, `execute()`, `health_check()`
- Use `ToolRegistry` for real tool calls with graceful fallback
- Handle handoff-based collaboration (other agent → this agent)
- Handle all 4 task types via `execute()`

**Red team operations supported per agent:**

| Agent | Operations |
|-------|-----------|
| RedTeamAgent | Multi-phase campaign execution (recon→scan→verify→exploit→report), vulnerability verification with per-type steps (sqli, xss, rce, auth_bypass, misconfig), exploitation workflows |
| PhishingSimulationAgent | Campaign launch with Gophish integration, delivery tracking, awareness reporting |
| C2Agent | Deploy/teardown (Sliver/Covenant/Mythic), payload generation (exe/dll/shellcode/macro), beacon monitoring, OPSEC checks |
| PayloadGeneratorAgent | 7 format templates (powershell, vba, hta, shellcode, exe, dll, macro), encoding (base64/xor/aes), evasion checks, sandbox detection |

**Registered in `main.py`** — all 5 (including purple team) register during startup after security agents

---

## 🔧 Items 32, 36 — Purple Team Engine & Tool Integrations

### PurpleTeamCoordinator
**File:** `agents/purple_team_coordinator.py`

- Runs coordinated red-blue exercises with 3 built-in scenarios:
  - `phishing_to_beacon` — Phishing → C2 beacon detection
  - `lateral_movement` — WMI + PSRemoting + PtH
  - `credential_access` — LSASS dump + SAM copy + browser creds
- Measures detection coverage rates per technique
- Generates exercise reports with gap analysis and recommendations

### Red Team Tool Integration Stubs
**File:** `tools/integrations/red_team.py`

- `MetasploitTool` — msfrpc integration (stub)
- `SliverC2Tool` — Sliver C2 framework (stub)
- `GophishTool` — Phishing campaign management (stub)
- All follow `BaseIntegrationTool` pattern with `_config_ok` / `_fetch_impl`

---

## 🔧 Item 33 — Red Team API Endpoints

**File:** `api/v1/endpoints/red_team.py`

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/api/v1/red-team/campaigns` | Launch campaign |
| GET | `/api/v1/red-team/campaigns/{id}` | Campaign status |
| POST | `/api/v1/red-team/campaigns/{id}/execute-phase` | Execute next phase |
| GET | `/api/v1/red-team/campaigns/{id}/findings` | Campaign findings |
| POST | `/api/v1/red-team/tools/payload` | Generate payload |
| POST | `/api/v1/red-team/c2/deploy` | Deploy C2 infrastructure |
| POST | `/api/v1/red-team/c2/teardown` | Teardown C2 |
| GET | `/api/v1/red-team/c2/beacons` | List active beacons |
| POST | `/api/v1/red-team/purple/exercise` | Run purple team exercise |
| GET | `/api/v1/red-team/purple/report` | Generate exercise report |

**Registered in `routers.py`**

---

## 🔧 Item 34 — Red Team Frontend Pages

**6 pages created in `frontend/app/red-team/`:**

| Page | Route | Features |
|------|-------|----------|
| Campaign List | `/red-team/campaigns` | Campaign list, new campaign form (target + phase selection) |
| Campaign Detail | `/red-team/campaigns/[id]` | Phase timeline, summary stats |
| Findings | `/red-team/findings` | All findings with severity/status badges |
| Payload Generator | `/red-team/payload` | Format config, evasion toggle, lhost/lport, output preview with copy |
| C2 Dashboard | `/red-team/c2` | Framework selector, beacon list, OPSEC checks, deploy/teardown |
| Purple Cockpit | `/red-team/purple` | Scenario selection, exercise runner, detection coverage results |

**All use consistent components:** Card, Badge, Button with Tailwind CSS
**Both light and CB/PR-themed styling used** (cyberred accents for red team)

---

## Sprint 3 Summary

| # | Item | Status | Files Created |
|---|------|--------|---------------|
| 28 | RedTeamAgent | **✅ Done** | 1 |
| 29 | PhishingSimulationAgent | **✅ Done** | 1 |
| 30 | C2 Integration Agent | **✅ Done** | 1 |
| 31 | PayloadGenerator Agent | **✅ Done** | 1 |
| 32 | Purple Team Coordinator | **✅ Done** | 1 |
| 33 | Red Team API Endpoints | **✅ Done** | 1 (+ 2 modified) |
| 34 | Red Team Frontend Pages | **✅ Done** | 6 |
| 35 | Expand Agent Type System | **✅ Done** | 1 modified |
| 36 | Red Team Tool Integrations | **✅ Done** | 1 |

**New files created:** 13
**Files modified:** 3 (`types.py`, `main.py`, `routers.py`)
