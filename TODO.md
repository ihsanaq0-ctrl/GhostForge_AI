# GhostForge AI — Project Completion TODO

> Last updated: 2026-07-12
> Legend: 🔴 Critical · 🟡 Important · 🟠 Enhancement · 🔵 Stretch · 🟣 Red Team

---

## 🔴 CRITICAL — Blocks Running / Breaks Functionality

### 1. Fix `main.py` — Missing `AgentRegistry` Import
- **File:** `backend/app/main.py` (line 217)
- **Issue:** `AgentRegistry.get_instance()` is called without importing `AgentRegistry` at module top level — it's only inside a try block. If that try fails, startup crashes or silently skips agent registration.
- **Fix:** Import at top: `from app.agents.registry.registry import AgentRegistry`

### 2. Fix Frontend `package.json` — Non-Existent Dependency Versions
- **File:** `frontend/package.json`
- **Issues:**
  - `typescript: 6.0.3` — does not exist on npm (latest is 5.x)
  - `@types/jest: ^30.0.0` — does not exist (latest is ~29.x)
- **Impact:** `npm install` will fail
- **Fix:** Correct versions to `typescript: ^5.3.3`, `@types/jest: ^29.5.11`

### 3. Wire `app/core/security.py` — Verify JWT + Password Manager
- **File:** `backend/app/core/security.py`
- **Status:** File exists with `JWTManager`, `PasswordManager`, `jwt_manager` instance — used by `dependencies/auth.py` and `safety_filter.py`
- **Action:** Verify it works end-to-end with auth flow (register → login → token decode)

### 4. Verify ToolRegistry & Tool Module Imports
- **File:** `backend/app/tools/registry/registry.py` (exists)
- **Issue:** `main.py` imports from `app.tools.integrations` (WazuhTool, VelociraptorTool, MISPTool, AbuseIPDBTool, OTXTool) and `app.tools.notifications` (SlackNotifier, EmailNotifier) — confirm all exist and are properly wired
- **Status:** Files exist — verify no broken imports

### 5. Verify Knowledge Graph Module Bootstraps
- **File:** `backend/app/knowledge_graph/api/endpoints.py` (line 49)
- **Issue:** `_graph_store`, `_traversal_engine`, `_graph_rag` initialized as `None` — `init_graph_components()` must wire them before endpoints are called
- **Action:** Verify `init_graph_components()` wires dependencies properly

### 6. Health Check Endpoints — Replace Mock Checks with Real Logic
- **Files:** `backend/app/api/v1/endpoints/health.py`
- **Issue:** `check_database()`, `check_redis()`, `check_qdrant()` are mocked (return static "healthy")
- **Action:** Wire real connection checks against PostgreSQL, Redis, Qdrant

---

## 🟡 IMPORTANT — Incomplete Features (Stubs / TODOs in Code)

### 7. RL Agent — Wire Experience Database Storage
- **Files:** `backend/app/agents/learning/rl_agent.py`
- **TODOs:**
  - Line 263: `# TODO: Create Experience record in database` — after action execution, store experience to PostgreSQL
  - Line 301: `# TODO: Update Experience record with feedback` — when analyst provides feedback
- **Action:** Create the actual database `ExperienceRecord` inserts and updates

### 8. Learning SOC Agent — Replace Simulated Tool Calls
- **File:** `backend/app/agents/learning/soc_agent.py`
- **TODOs:**
  - Line 256: `# TODO: Call actual enrichment tool` — replace mock `enrichment_data`
  - Line 287: `# TODO: Call severity scoring logic` — replace mock severity
  - Line 315: `# TODO: Call memory retrieval service` — replace mock memory lookup
- **Action:** Wire ToolRegistry calls and real severity/memory services

### 9. Offline Learning Pipeline — Wire Database Queries & Persistence
- **File:** `backend/app/agents/learning/training_pipeline.py`
- **TODOs:**
  - Line 134: `# TODO: Load existing policy from agent_model.policy_weights`
  - Line 201: `# TODO: Save policy_weights to agent_model`
  - Line 249: `# TODO: Query experiences table`
- **Action:** Wire real database queries and PyTorch model serialization

### 10. Organizations Endpoint — Implement Rate Limits
- **File:** `backend/app/api/v1/endpoints/organizations.py` (line 45)
- **TODO:** `# TODO: Check org creation limits`
- **Action:** Implement RBAC-based org creation limits

### 11. Alert Service — Wire Real MITRE ATT&CK Database
- **File:** `backend/app/services/alert.py` (line 356)
- **TODO:** `# TODO: Integrate with real MITRE ATT&CK database`
- **Action:** Replace the hardcoded MITRE_MAP in soc_agent.py with real ATT&CK data lookups

### 12. SOC Agent — Replace Mocked Alert Triage Logic
- **File:** `backend/app/agents/soc_agent.py`
- **Issue:** `_triage_alert()`, `_extract_iocs()`, `_map_mitre()`, `_score_severity()` all return hardcoded sample data
- **Action:** Wire real analysis via ToolRegistry (Wazuh, MISP, AbuseIPDB, OTX)

### 13. DFIR Agent — Replace Mocked Evidence Collection
- **File:** `backend/app/agents/dfir_agent.py`
- **Issue:** `_collect_evidence()` returns hardcoded evidence items (processes, connections, registry, files)
- **Action:** Wire real Velociraptor artifact collection via ToolRegistry

### 14. Recon Agent — Replace Mocked Asset Discovery
- **File:** `backend/app/agents/recon_agent.py`
- **Issue:** `_discover_assets()` returns hardcoded IPs and services
- **Action:** Wire real network scanning (nmap integration, DNS enumeration, certificate transparency)

### 15. Threat Hunter Agent — Replace Mocked IOC Enrichment
- **File:** `backend/app/agents/threat_hunter.py`
- **Issue:** Returns hardcoded enrichment results, doesn't actually call AbuseIPDB/OTX/MISP tools
- **Action:** Wire ToolRegistry lookups for real threat intel enrichment

### 16. Wazuh/Velociraptor/MISP/AbuseIPDB/OTX Adapters — Test Real API Calls
- **Files:** `backend/app/tools/integrations/{wazuh,velociraptor,misp,abuseipdb,otx}.py`
- **Issue:** Code is written to make real HTTP calls but never been tested against live APIs
- **Action:** Integration-test each adapter against its API (with proper credentials)

### 17. Frontend Auth — Implement Refresh Token Rotation
- **File:** `frontend/lib/api.ts`
- **Issue:** Stores only `access_token` in localStorage, no refresh token handling
- **Action:** Implement automatic refresh when 401 received, store refresh token securely

### 18. Frontend — Add Loading Skeletons & Error Boundaries
- **Files:** All `frontend/app/*/page.tsx`
- **Issue:** Only Dashboard has a spinner; Alerts, Cases, IOCs, Approvals, Browser pages lack loading states and error boundaries
- **Action:** Add consistent loading skeletons and error boundary components

---

## 🟠 ENHANCEMENT — Core Platform Gaps

### 19. Qdrant Vector Search — Enable & Wire RAG
- **Files:** `backend/app/rag/`
- **Issue:** `QDRANT_ENABLED: bool = False` in settings; `SEMANTIC`, `KEYWORD`, `HYBRID` search strategies declared but may use mock backends
- **Action:** Enable Qdrant, wire real embedding generation, connect to retriever

### 20. Knowledge Graph — Replace In-Memory Store with Persistent Backend
- **Files:** `backend/app/knowledge_graph/base/store.py`
- **Issue:** Uses in-memory dict with no persistence
- **Action:** Implement Neo4j/ArangoDB backend, or add periodic serialization

### 21. Frontend — Missing Pages (Orchestration, Agents, Memory, Knowledge Graph, Integration Management, Red Team Operations)
- **Current pages:** Landing, Login, Dashboard, Alerts, Cases, IOCs, Approvals, Browser (8 total)
- **Missing pages:**
  - Agents management (/agents)
  - Orchestration tasks (/orchestration)
  - Memory explorer (/memory)
  - Knowledge graph viewer (/knowledge-graph)
  - Integration configuration (/integrations)
  - Red team operations (/red-team)
  - User/organization management (/admin)
  - Audit log viewer (/audit)
  - Reports & analytics (/reports)

### 22. Frontend Form Validation — No Client-Side Validation
- **Issue:** Forms lack proper validation beyond HTML5 built-in
- **Action:** Add form validation library (Zod / React Hook Form) to all data entry forms

### 23. Frontend — Jest Configuration & Tests Missing
- **Files:** `frontend/tests/__init__.test.ts` (empty), no `jest.config.ts`
- **Action:** Set up Jest configuration, write component/integration tests

### 24. Docker Compose — Verify All 5 Services Start
- **File:** `docker-compose.yml`
- **Issue:** Services (postgres, redis, qdrant, backend, frontend) declared but startup interdependencies may have issues
- **Action:** Test full `docker compose up` flow

### 25. CI/CD Workflows — Verify They Pass
- **Files:** `.github/workflows/*.yml` (8 workflows)
- **Issue:** Reference code paths and Docker images that may not exist in registry
- **Action:** Test each workflow against the actual repo

### 26. Backend Tests — Expand Coverage
- **Files:** `backend/tests/` (19 files)
- **Issue:** Good foundation but low coverage — missing tests for services, endpoints, knowledge graph, learning agents
- **Action:** Add tests to reach >80% coverage

### 27. Demo Credentials — Remove Hardcoded Values
- **File:** `frontend/app/login/page.tsx`
- **Issue:** Demo credentials `admin@ghostforge.io / admin123!` hardcoded in page
- **Action:** Move to environment variables or remove for production

---

## 🟣 RED TEAM — Missing Red / Purple Team Capabilities

The project labels itself "purple-team" but **only has blue-team agents**. The only red-team-labeled component is `ReconAgent` (typed `RED_TEAM`) which only does passive asset discovery with mock data. There is no actual offensive security capability.

### 28. Create RedTeamAgent — Penetration Testing Orchestrator
- **Goal:** Plan and execute multi-phase penetration tests against authorized targets
- **Actions:**
  - Scan phase coordination (nmap, nuclei, masscan)
  - Vulnerability verification
  - Exploitation workflow management
  - Reporting (findings + evidence + remediation)
- **Status:** NOT STARTED
- **Required type additions:** `AgentCapability.VULNERABILITY_VERIFICATION`, `AgentCapability.EXPLOITATION`

### 29. Create PhishingSimulationAgent — Campaign Management
- **Goal:** Design, launch, and track simulated phishing campaigns
- **Actions:**
  - Campaign configuration (targets, template, landing page)
  - Email delivery tracking
  - Click/open rate analytics
  - User awareness reporting
- **Status:** NOT STARTED

### 30. Create Command & Control (C2) Integration Agent
- **Goal:** Integrate with open-source C2 frameworks (Sliver, Covenant, Mythic)
- **Actions:**
  - Deploy/teardown C2 infrastructure in sandbox
  - Payload generation (exe, dll, shellcode, macro)
  - Beacon callback monitoring
  - Operational security checks
- **Status:** NOT STARTED

### 31. Create PayloadGenerator Agent
- **Goal:** Generate security assessment payloads for authorized testing
- **Actions:**
  - Generate obfuscated PowerShell, VBA, HTA payloads
  - Payload encoding (base64, XOR, AES)
  - AMSI/EDR evasion research
  - Sandbox detection checks
- **Status:** NOT STARTED

### 32. Create Purple Team Coordination Engine
- **Goal:** Coordinate simultaneous red-team attack and blue-team detection
- **Actions:**
  - Schedule attack-detection cycles
  - Cross-reference red actions with blue detections
  - Measure detection coverage gaps
  - Generate purple team exercise reports
- **Status:** NOT STARTED

### 33. Red Team API Endpoints
- **Files needed:** `backend/app/api/v1/endpoints/red_team.py`
- **Endpoints needed:**
  - `POST /api/v1/red-team/campaigns` — Launch campaign
  - `GET /api/v1/red-team/campaigns/{id}` — Campaign status
  - `POST /api/v1/red-team/campaigns/{id}/execute-phase` — Execute next phase
  - `GET /api/v1/red-team/campaigns/{id}/findings` — Findings from campaign
  - `POST /api/v1/red-team/tools/payload` — Generate payload
  - `POST /api/v1/red-team/c2/deploy` — Deploy C2 infrastructure
  - `GET /api/v1/red-team/purple/report` — Purple team exercise report
- **Status:** NOT STARTED

### 34. Red Team Frontend Pages
- **Pages needed:**
  - Campaign management (`/red-team/campaigns`)
  - Campaign detail with timeline (`/red-team/campaigns/[id]`)
  - Red team findings dashboard (`/red-team/findings`)
  - Payload generator (`/red-team/payload`)
  - C2 infrastructure dashboard (`/red-team/c2`)
  - Purple team exercise cockpit (`/red-team/purple`)
- **Status:** NOT STARTED

### 35. Red Team Agent Capabilities — Expand Type System
- **File:** `backend/app/agents/base/types.py`
- **Add AgentCapability:**
  - `VULNERABILITY_VERIFICATION`
  - `EXPLOITATION`
  - `PHISHING`
  - `PAYLOAD_GENERATION`
  - `C2_OPERATIONS`
  - `PURPLE_COORDINATION`
  - `SOCIAL_ENGINEERING`
- **Add AgentType.RED_TEAM use cases:** Active exploitation, not just recon

### 36. Red Team Tool Integrations
- **Open-source tools to integrate:**
  - **Nmap** — Network scanning (root `agents/recon/nmap/` exists as stub)
  - **Nuclei** — Vulnerability scanning (root `agents/recon/nuclei/` exists as stub)
  - **Metasploit** — Exploitation framework (`msfrpc` integration)
  - **Sliver/Covenant** — C2 frameworks
  - **Gophish** — Phishing campaign management
  - **BloodHound** — Active Directory attack path mapping
  - **Havoc/Cobalt Strike** (authorized only) — Post-exploitation
- **Status:** NOT STARTED

---

## 🔵 STRETCH — Phase 3+ Features (Root-Level Stubs)

### 37. Root-Level `agents/` Directory — Implement Specialized Agents
- **Location:** `E:\...\GhostForge_AI_C-main\agents\`
- **Stub subdirectories:** browser/, detection_engineering/, dfir/, orchestrator/, recon/, safety/, shared/, soc/, threat_hunting/
- **Action:** Populate with agent configuration, Dockerfiles, and deployment specs

### 38. Root-Level `memory/` Directory — Standalone Memory Subsystem
- **Location:** `E:\...\GhostForge_AI_C-main\memory\` (stubs only)
- **Action:** Implement vector-store-as-a-service for cross-agent memory sharing

### 39. Root-Level `integrations/` Directory — Adapter SDK
- **Location:** `E:\...\GhostForge_AI_C-main\integrations\`
- **Stub subdirectories:** abuseipdb/, misp/, nmap/, nuclei/, otx/, playwright/, sigma/, velociraptor/, wazuh/
- **Action:** Package each integration as standalone adapter with SDK

### 40. Root-Level `sandbox/` Directory — Safe Tool Execution
- **Location:** `E:\...\GhostForge_AI_C-main\sandbox\` (stubs)
- **Subdirectories:** docker/, profiles/, tool_runner/
- **Action:** Implement containerized tool execution with resource limits

### 41. Root-Level `security/` Directory — Security Modules
- **Location:** `E:\...\GhostForge_AI_C-main\security\`
- **Stub subdirectories:** approvals/, policies/, rbac/, sandbox_profiles/, threat_models/
- **Action:** Implement governance and policy engine

### 42. Root-Level `services/` Directory — Microservice Templates
- **Location:** `E:\...\GhostForge_AI_C-main\services\`
- **Stub subdirectories:** agent-service/, api-gateway/, audit-service/, auth-service/, browser-automation-service/, integration-service/, memory-service/, rbac-service/, reporting-service/, shared/, tool-execution-service/, workflow-service/
- **Action:** Implement each microservice or document the service mesh architecture

### 43. Root-Level `orchestrator/` Directory — Workflow Engine
- **Location:** `E:\...\GhostForge_AI_C-main\orchestrator\` (stubs)
- **Action:** Implement standalone workflow engine for multi-step purple team exercises

### 44. Root-Level `infra/` Directory — Infrastructure Configs
- **Location:** `E:\...\GhostForge_AI_C-main\infra\`
- **Stub subdirectories:** compose/, docker/, grafana/, k8s/, kubernetes/, monitoring/, nginx/, prometheus/
- **Action:** Implement Kubernetes Helm charts, monitoring stack configs

### 45. Root-Level `deployments/` Directory — Environment Manifests
- **Location:** `E:\...\GhostForge_AI_C-main\deployments\` (stubs)
- **Subdirectories:** lab/, local/, production/, saas/
- **Action:** Create full deployment manifests per environment

### 46. Root-Level `docs/` Directory — Comprehensive Documentation
- **Location:** `E:\...\GhostForge_AI_C-main\docs\` (exists with markdown files)
- **Status:** Has 20+ markdown files — good start
- **Action:** Audit for accuracy, fill any gaps

### 47. Scheduled Nightly Training — Implement Cron Job
- **File:** `backend/app/agents/learning/training_pipeline.py` (line 314)
- **Issue:** `schedule_nightly_training()` function exists but no scheduler wires it
- **Action:** Add APScheduler or Celery beat task to run nightly training

### 48. Learning API Endpoints — Wire Real Database
- **File:** `backend/app/api/v1/endpoints/learning.py`
- **Issue:** Endpoints for feedback, experiences, analytics exist but plug into TODO stubs
- **Action:** Wire real database queries once experience storage is implemented

### 49. Multi-Tenant SaaS Boundaries — Organization Isolation
- **Issue:** Organization model exists but multi-tenant data isolation not fully enforced
- **Action:** Audit all endpoints for organization-scoped queries

---

## 📋 Complete File Manifest — All 48 Items

| Priority | # | Item | Area |
|----------|---|------|------|
| 🔴 | 1 | Fix `main.py` missing AgentRegistry import | Backend core |
| 🔴 | 2 | Fix frontend package.json versions | Frontend build |
| 🔴 | 3 | Verify `security.py` JWT flow | Backend auth |
| 🔴 | 4 | Verify ToolRegistry imports | Backend tools |
| 🔴 | 5 | Verify KG bootstraps | Knowledge graph |
| 🔴 | 6 | Wire real health checks | Backend ops |
| 🟡 | 7 | RL agent experience DB storage | RL pipeline |
| 🟡 | 8 | Learning SOC agent real tool calls | RL pipeline |
| 🟡 | 9 | Offline training pipeline DB wiring | RL pipeline |
| 🟡 | 10 | Org creation rate limits | API |
| 🟡 | 11 | Real MITRE ATT&CK integration | Alert service |
| 🟡 | 12 | SOC agent — replace mocks | Agent |
| 🟡 | 13 | DFIR agent — replace mocks | Agent |
| 🟡 | 14 | Recon agent — replace mocks | Agent |
| 🟡 | 15 | Threat hunter — replace mocks | Agent |
| 🟡 | 16 | Integration adapters — test live | Tools |
| 🟡 | 17 | Refresh token rotation | Frontend auth |
| 🟡 | 18 | Loading skeletons & error boundaries | Frontend UX |
| 🟠 | 19 | Enable Qdrant vector search | RAG |
| 🟠 | 20 | Persistent knowledge graph | Knowledge graph |
| 🟠 | 21 | Missing frontend pages | Frontend |
| 🟠 | 22 | Client-side form validation | Frontend UX |
| 🟠 | 23 | Jest config & frontend tests | Frontend QA |
| 🟠 | 24 | Verify Docker Compose | DevOps |
| 🟠 | 25 | CI/CD workflow testing | DevOps |
| 🟠 | 26 | Expand backend test coverage | Backend QA |
| 🟠 | 27 | Remove hardcoded demo creds | Frontend security |
| 🟣 | 28 | **Create RedTeamAgent** | **Red team** |
| 🟣 | 29 | **Create PhishingSimulationAgent** | **Red team** |
| 🟣 | 30 | **Create C2 Integration** | **Red team** |
| 🟣 | 31 | **Create PayloadGenerator** | **Red team** |
| 🟣 | 32 | **Create Purple Team Engine** | **Red team** |
| 🟣 | 33 | **Red team API endpoints** | **Red team** |
| 🟣 | 34 | **Red team frontend pages** | **Red team** |
| 🟣 | 35 | **Expand agent type system for red team** | **Red team** |
| 🟣 | 36 | **Red team tool integrations** | **Red team** |
| 🔵 | 37 | Root `agents/` directory | Infrastructure |
| 🔵 | 38 | Root `memory/` directory | Infrastructure |
| 🔵 | 39 | Root `integrations/` directory | Infrastructure |
| 🔵 | 40 | Root `sandbox/` directory | Infrastructure |
| 🔵 | 41 | Root `security/` directory | Infrastructure |
| 🔵 | 42 | Root `services/` directory | Infrastructure |
| 🔵 | 43 | Root `orchestrator/` directory | Infrastructure |
| 🔵 | 44 | Root `infra/` directory | Infrastructure |
| 🔵 | 45 | Root `deployments/` directory | Infrastructure |
| 🔵 | 46 | Root `docs/` — audit for accuracy | Documentation |
| 🔵 | 47 | Scheduled nightly training | RL pipeline |
| 🔵 | 48 | Learning API — wire real DB | API |
| 🔵 | 49 | Multi-tenant org isolation | Backend core |

---

## Suggested Order of Work

### Sprint 1: Stability (🔴 items 1–6)
Fix what breaks the app from starting or running.

### Sprint 2: Core Agent & Pipeline (🟡 items 7–15)
Wire the learning pipeline, replace agent mocks with real tool calls.

### Sprint 3: Red Team Foundation (🟣 items 28–36)
Build the red team agent system — this is the biggest missing capability for a "purple team" platform.

### Sprint 4: Frontend Polish (🟡 items 17–18, 🟠 items 21–23)
Complete the UI, fix auth, add missing pages.

### Sprint 5: Infrastructure (🟠 items 19–20, 24–27)
RAG, persistent KG, DevOps, tests.

### Sprint 6: Phase 3+ (🔵 items 37–49)
Root-level stubs, multi-tenant, scheduled jobs, full documentation.
