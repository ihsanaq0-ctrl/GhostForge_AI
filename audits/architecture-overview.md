# GhostForge AI — Project Overview & Architecture

> **Generated:** 2026-07-17  
> **Version:** 1.0.0  
> **License:** Apache-2.0 (root `pyproject.toml`) / Proprietary (backend `pyproject.toml`) — **inconsistency to resolve**

---

## 1. What Is GhostForge AI?

GhostForge AI is an **enterprise-grade autonomous purple-team AI cybersecurity operations platform**. It combines defensive security operations (SOC automation, alert triage, DFIR), controlled adversary simulation (reconnaissance, phishing, payload generation, C2 operations), threat hunting, browser automation, and multi-agent AI orchestration into a single secure, auditable, human-governed platform.

**It is NOT** a hacking tool, exploit kit, malware framework, or uncontrolled autonomous red-team agent. It is designed for authorized cybersecurity operations, security validation, SOC augmentation, and detection engineering — with **human approval gates** for high-risk actions.

### Core Purpose

The platform helps security teams **reason, investigate, validate, and respond faster** across the full purple-team lifecycle by providing a structured AI operations layer that can:

- **Triage** alerts and incidents from SIEM/SOAR integrations
- **Enrich** indicators of compromise (IOCs) via threat intel feeds
- **Coordinate** specialized AI agents for different security domains
- **Automate** repeatable SOC workflows (investigations, reporting)
- **Simulate** controlled adversary operations within authorized scope
- **Generate & validate** detection rules (Sigma format)
- **Preserve** institutional memory across incidents
- **Integrate** with SIEM (Wazuh), DFIR (Velociraptor), threat intel (MISP, AbuseIPDB, OTX), and browser-based tools

### Who Is It For?

| Role | Use Case |
|------|----------|
| **SOC Analysts** | Alert triage, IOC enrichment, automated investigation playbooks |
| **DFIR Teams** | Forensic evidence collection, incident response automation |
| **Threat Hunters** | Proactive hunting queries, log analysis, hypothesis testing |
| **Red Teamers** | Controlled adversary simulation, phishing campaigns, C2 operations |
| **Purple Team Coordinators** | Coordinated red-vs-blue exercises with measurement and reporting |
| **Detection Engineers** | Rule validation, detection gap analysis, Sigma rule authoring |

---

## 2. High-Level Architecture

```
┌────────────────────────────────────────────────────────────────────────┐
│                           FRONTEND (Next.js 14)                        │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────────┐  │
│  │ Dashboard│ │ Alerts   │ │ Cases    │ │ Chat     │ │ Red Team   │  │
│  │          │ │          │ │          │ │ Interface│ │ Campaigns  │  │
│  ├──────────┤ ├──────────┤ ├──────────┤ ├──────────┤ ├────────────┤  │
│  │ Agents   │ │ IOCs     │ │ Memory   │ │ Browser  │ │ Approvals  │  │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘ └────────────┘  │
└──────────────────────────┬────────────────────────────────────────────┘
                           │ HTTPS / WebSocket
                           ▼
┌────────────────────────────────────────────────────────────────────────┐
│                      API GATEWAY (Nginx)                                │
│              Security Headers | Rate Limiting | SSL Termination         │
└──────────────────────────┬────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────────┐
│                      BACKEND (FastAPI + Python 3.12)                   │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    MIDDLEWARE STACK                               │  │
│  │  SecurityHeaders → GZip → TrustedHost → RequestID → Metrics     │  │
│  │  CORS | Rate Limiting (slowapi) | Body Size Limit (10MB)        │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌───────────┐ ┌───────────┐ ┌───────────┐ ┌──────────────────────┐  │
│  │ REST API  │ │ Auth &    │ │ WebSocket │ │ Health / Metrics     │  │
│  │ Endpoints │ │ RBAC      │ │ Chat      │ │ Endpoints            │  │
│  │ (23 mods) │ │ (JWT+MFA) │ │ Stream    │ │ (Prometheus/Grafana) │  │
│  └───────────┘ └───────────┘ └───────────┘ └──────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    SERVICE LAYER                                  │  │
│  │  AuthService | AlertService | CaseService | MFAService           │  │
│  │  PasswordResetService | OrchestrationService | MemoryService     │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    AGENT SYSTEM                                    │  │
│  │  ┌─────────────────────┐  ┌────────────────────────────────────┐ │  │
│  │  │  Agent Registry     │  │  Chat Orchestrator Agent           │ │  │
│  │  │  (Singleton)        │  │  (Intent Parser + Router)          │ │  │
│  │  │  Heartbeat Loop     │  │  Regex/KW → Task routing          │ │  │
│  │  │  Health Checks      │  │  LLM-powered in Phase 4           │ │  │
│  │  └─────────────────────┘  └────────────────────────────────────┘ │  │
│  │                                                                     │
│  │  ┌────────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐  │  │
│  │  │ SOC Agent  │ │ DFIR     │ │ Recon    │ │ Threat Hunter    │  │  │
│  │  │(Blue Team) │ │ Agent    │ │ Agent    │ │ Agent            │  │  │
│  │  └────────────┘ └──────────┘ └──────────┘ └──────────────────┘  │  │
│  │                                                                     │
│  │  ┌────────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────────┐  │  │
│  │  │ Red Team   │ │ Phishing │ │ C2       │ │ Payload Gen      │  │  │
│  │  │ Agent      │ │ Agent    │ │ Agent    │ │ Agent            │  │  │
│  │  └────────────┘ └──────────┘ └──────────┘ └──────────────────┘  │  │
│  │                                                                     │
│  │  ┌──────────────────────────────────────────────────────────────┐ │  │
│  │  │ Purple Team Coordinator                                      │ │  │
│  │  │ (Orchestrates red-vs-blue exercises)                         │ │  │
│  │  └──────────────────────────────────────────────────────────────┘ │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    ORCHESTRATOR                                    │  │
│  │  Planner → Coordinator → Executor (plan/route/run pipeline)      │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    TOOL SYSTEM                                     │  │
│  │  ┌──────────────┐ ┌─────────────┐ ┌────────────────────────┐    │  │
│  │  │ Integration  │ │ Local       │ │ Browser Automation     │    │  │
│  │  │ Tools        │ │ Tools       │ │ (Playwright)           │    │  │
│  │  │ (Wazuh,      │ │ (Nmap,      │ └────────────────────────┘    │  │
│  │  │  Velociraptor│ │  Nuclei,    │ ┌────────────────────────┐    │  │
│  │  │  MISP, etc.) │ │  YARA,      │ │ Red Team Tools         │    │  │
│  │  │              │ │  Volatility)│ │ (Metasploit, Sliver,   │    │  │
│  │  └──────────────┘ └─────────────┘ │  Gophish)              │    │  │
│  │                                   └────────────────────────┘    │  │
│  │  ┌──────────────────────────────────────────────────────────────┐│  │
│  │  │ Deployer Tool (Docker-based service deployment/teardown)     ││  │
│  │  └──────────────────────────────────────────────────────────────┘│  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    MEMORY SYSTEM                                   │  │
│  │  Short-term (chat context) | Long-term (PostgreSQL)              │  │
│  │  Semantic (Qdrant vector store) | Agent Experience Store         │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    RAG SYSTEM                                      │  │
│  │  SentenceTransformer (BAAI/bge-small-en-v1.5) embeddings         │  │
│  │  Qdrant vector database for semantic search                      │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    KNOWLEDGE GRAPH                                 │  │
│  │  Entity-relationship graph for connections between IOCs,         │  │
│  │  alerts, cases, threat actors, attack patterns (MITRE ATT&CK)    │  │
│  └──────────────────────────────────────────────────────────────────┘  │
│                                                                        │
│  ┌──────────────────────────────────────────────────────────────────┐  │
│  │                    REPOSITORY LAYER                                │  │
│  │  UserRepo | AlertRepo | CaseRepo | IOCRepo | TokenBlacklistRepo  │  │
│  │  OrganizationRepo | TeamRepo | ProjectRepo | AuditLogRepo        │  │
│  │  BaseRepository(session, Model) with CRUD + soft-delete          │  │
│  └──────────────────────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌────────────────────────────────────────────────────────────────────────┐
│                       DATA STORES                                       │
│  ┌──────────────┐  ┌──────────┐  ┌──────────┐  ┌───────────────┐    │
│  │  PostgreSQL  │  │  Redis   │  │  Qdrant  │  │  Docker       │    │
│  │  (Main DB)   │  │  (Cache) │  │  (Vector)│  │  (Sandbox)    │    │
│  └──────────────┘  └──────────┘  └──────────┘  └───────────────┘    │
│                                                                        │
│  ┌──────────────┐  ┌──────────┐  ┌──────────┐                          │
│  │  Ollama      │  │  MinIO   │  │  Nginx   │                          │
│  │  (Local LLM) │  │  (Future)│  │  (Proxy) │                          │
│  └──────────────┘  └──────────┘  └──────────┘                          │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Technology Stack

### 3.1 Backend

| Technology | Version | Purpose |
|------------|---------|---------|
| **Python** | 3.12+ | Runtime |
| **FastAPI** | 0.111.1 | REST API framework |
| **Uvicorn** | 0.30.6 | ASGI server (with `--reload` in dev) |
| **SQLAlchemy** | 2.0.23 | ORM with async support (asyncpg driver) |
| **PostgreSQL** | 15 (Docker) | Primary database |
| **Redis** | 7 (Docker) | Cache, session store, rate limiting |
| **Qdrant** | latest (Docker) | Vector database for semantic search |
| **Asyncpg** | 0.29.0 | PostgreSQL async driver |
| **Pydantic** | 2.7.4 | Validation & settings management |
| **python-jose** | 3.3.0 | JWT encoding (⚠️ **unmaintained, CVE**) |
| **Passlib** | 1.7.4 | Password hashing (⚠️ **unmaintained**) |
| **sentence-transformers** | 5.6.0 | Embedding model (BAAI/bge-small-en-v1.5) |
| **Ollama** | latest (Docker) | Local LLM hosting |
| **Playwright** | latest | Browser automation |
| **Docker SDK** | >=7.0.0 | Container orchestration for tool sandbox |
| **slowapi** | >=0.1.9 | Rate limiting |
| **tenacity** | >=8.2.3 | Retry logic |
| **httpx** | 0.27.2 | Async HTTP client |

### 3.2 Frontend

| Technology | Version | Purpose |
|------------|---------|---------|
| **Next.js** | 14 | React framework (App Router) |
| **React** | 18 | UI library |
| **TypeScript** | 5.3 | Type safety |
| **Tailwind CSS** | 3.4 | Styling |
| **Recharts** | 3.9 | Charts (bar, pie) |
| **D3.js** | 7.9 | Knowledge graph visualization |
| **Zod** | 3.22 | Schema validation (defined but not wired to forms) |
| **Jest** | — | Testing framework (no tests written) |
| **ESLint** | 8 | Linting |

### 3.3 Infrastructure

| Technology | Purpose |
|------------|---------|
| **Docker Compose** | Local development orchestration |
| **Nginx** | Reverse proxy, SSL termination |
| **Kubernetes** | Production deployment (manifests in `infra/k8s/`) |
| **Prometheus + Grafana** | Observability and monitoring |
| **GitHub Actions** | CI/CD pipeline |

### 3.4 External Integrations

| Service | Type | Purpose |
|---------|------|---------|
| **Wazuh** | SIEM | Alert ingestion and security monitoring |
| **Velociraptor** | DFIR | Forensic data collection and analysis |
| **MISP** | Threat Intel | Threat intelligence sharing platform |
| **AbuseIPDB** | Threat Intel | IP reputation checking (free tier) |
| **AlienVault OTX** | Threat Intel | Open Threat Exchange |
| **Slack** | Notification | Incoming webhook alerts |
| **SMTP** | Notification | Email alerts |
| **Metasploit** | Red Team | Exploitation framework |
| **Sliver C2** | Red Team | Command & Control framework |
| **Gophish** | Red Team | Phishing campaign management |

---

## 4. Core Subsystems Deep Dive

### 4.1 Agent System

The agent system follows a **Registry pattern** with a singleton `AgentRegistry` that manages the lifecycle of all agents:

**Architecture pattern:** Single-dispatcher → Multi-agent executor
- **Chat Orchestrator Agent** parses natural language intents via regex patterns (`_INTENT_PATTERNS`) and routes to specialized agents or tools
- **10 agent types** registered at startup, split across security domains:
  - **Blue Team:** SOC Agent, DFIR Agent, Recon Agent, Threat Hunter Agent
  - **Red Team:** Red Team Agent, Phishing Simulation Agent, C2 Agent, Payload Generator Agent
  - **Coordination:** Chat Orchestrator Agent, Purple Team Coordinator

Each agent extends `BaseAgent` (ABC) and must implement:
- `initialize()` — setup and validation
- `execute(context: AgentExecutionContext)` — task execution (must never raise)
- `health_check()` — health status reporting

The registry runs a **heartbeat loop** every 30 seconds that checks agent health and auto-recovers ERROR → IDLE when healthy.

### 4.2 Orchestrator

The orchestrator follows a **Planner → Coordinator → Executor** pipeline:

```
User Goal → Planner (decompose into tasks) → Coordinator (route tasks)
  → Executor (dispatch to agents/tools) → Results → Synthesize Response
```

- **Planner:** Breaks down complex goals into atomic orchestration tasks
- **Coordinator:** Routes tasks to appropriate agents based on capability matching
- **Executor:** Manages task execution lifecycle, timeout, retry, and error handling

### 4.3 Tool System

The tool system uses a similar Registry pattern with `ToolRegistry` (singleton):

**Tool categories:**
- **Integration Tools:** Wazuh, Velociraptor, MISP, AbuseIPDB, OTX — each wraps an external API
- **Notification Tools:** Slack Notifier, Email Notifier
- **Browser Tool:** Playwright-based browser automation with route interception for safety
- **Local Tools:** Nmap, Nuclei, YARA, Volatility — subprocess-based with parameter validation
- **Red Team Tools:** Metasploit, Sliver C2, Gophish — each wraps external service APIs
- **Deployer Tool:** Docker-based service deployment and teardown

Local tools use `_validate_hostname()`, `_validate_file_path()`, and `_validate_port()` guards before executing subprocess commands.

### 4.4 Memory System

Three-tier memory architecture:

| Tier | Backend | Purpose |
|------|---------|---------|
| **Short-term** | In-memory | Chat conversation context |
| **Long-term** | PostgreSQL | Persistent agent experience storage |
| **Semantic** | Qdrant | Vector similarity search for relevant past experiences |

The memory system supports:
- Chat conversation isolation by `user_id`
- Agent experience learning (captures actions, outcomes, decisions)
- Semantic search over past incidents and findings

### 4.5 RAG System

- **Embeddings:** SentenceTransformer with `BAAI/bge-small-en-v1.5` (384-dimension)
- **Vector Store:** Qdrant for similarity search
- **Lazy loading:** Model loads on first use, not at import time
- **Singleton:** One model per process with thread-safe double-checked locking

### 4.6 Knowledge Graph

Entity-relationship graph connecting:
- **IOCs** (IPs, domains, hashes, URLs)
- **Alerts** (security events)
- **Cases** (incident investigations)
- **Threat Actors** and **Attack Patterns** (MITRE ATT&CK mapping)
- **Relationships** between all of the above (e.g., "IP `10.0.0.1` was observed in Alert `ALT-001` which is linked to Case `CAS-001`")

### 4.7 API Layer

**23 API endpoint modules** organized under `/api/v1/`:

| Module | Purpose |
|--------|---------|
| `auth` | Registration, login, MFA, password reset, token refresh |
| `alerts` | Alert CRUD, ingestion, enrichment |
| `cases` | Security case management |
| `iocs` | Indicator of compromise management |
| `agents` | Agent status and task execution |
| `approvals` | Human approval workflow for high-risk actions |
| `audit_log` | Audit trail queries |
| `browser` | Browser automation session management |
| `chat` | WebSocket-based conversational interface |
| `integrations` | External service connection status |
| `knowledge_graph` | Entity-relationship graph queries |
| `learning` | Agent learning and experience store |
| `memory` | Long-term memory management |
| `orchestration` | Task orchestration pipeline |
| `organizations` | Multi-tenant org management |
| `red_team` | Red team operations (campaigns, findings, C2, payload) |
| `status` | System status and component health |
| `teams` | Team management |
| `projects` | Project management |
| `org_roles` | Organization role management |
| `admin_sessions` | Admin session management |
| `health` | Component health checks |
| `dashboard` | Dashboard metrics and statistics |

### 4.8 Security Architecture

**Authentication:**
- JWT (HS256) with HTTPBearer scheme
- Access + Refresh token pair
- Token blacklisting for logout
- Optional MFA (TOTP) support
- Rate limiting: 60/min global, 3-10/min on auth endpoints

**Authorization:**
- Org-scoped RBAC (Role-Based Access Control) via `RBACManager`
- Superuser verification from database on every request
- Organization-level data isolation (with known gaps on Alert/IOC models)

**Middleware stack (order matters):**
1. SecurityHeadersMiddleware (CSP, HSTS, XFO, X-Content-Type-Options)
2. GZipMiddleware
3. TrustedHostMiddleware (validates Host header)
4. RequestIDMiddleware (X-Request-ID for tracing)
5. Metrics middleware (Prometheus-compatible)
6. CORS middleware
7. Body size limit (10MB max)

**Additional security:**
- Field-level encryption via Fernet (derived from SECRET_KEY)
- Human approval gates for high-risk actions
- Subprocess parameter validation for local tools
- Rate limiting on all endpoints via slowapi

---

## 5. Data Flow — Example User Interaction

```
User: "Investigate IP 185.220.101.45"
       │
       ▼
┌───────────────────┐     WebSocket      ┌──────────────────────────┐
│  Chat UI          │ ──────────────────→│  Chat WebSocket Endpoint │
│  (frontend)       │                    │                          │
└───────────────────┘                    └──────────┬───────────────┘
                                                    │
                                                    ▼
                                         ┌─────────────────────┐
                                         │ Chat Orchestrator   │
                                         │ Agent (intent parse)│
                                         │ Pattern:            │
                                         │ r"investigate IP    │
                                         │   (\d{1,3}\.){3}    │
                                         │   \d{1,3}"          │
                                         │ → "investigate_ip"  │
                                         │ → TaskType.THREAT   │
                                         │   _INTEL            │
                                         └──────┬──────────────┘
                                                │
                                                ▼
                                    ┌─────────────────────┐
                                    │ Orchestrator Planner│
                                    │ Decompose goal into │
                                    │ subtasks:           │
                                    │ 1. Enrich IP via    │
                                    │    AbuseIPDB/OTX    │
                                    │ 2. Check MISP for   │
                                    │    related IOCs     │
                                    │ 3. Scan for open    │
                                    │    ports (Nmap)     │
                                    └──────┬──────────────┘
                                           │
                              ┌────────────┼────────────┐
                              ▼            ▼            ▼
                     ┌────────────┐ ┌──────────┐ ┌──────────┐
                     │ AbuseIPDB  │ │  MISP    │ │  Nmap    │
                     │ Tool       │ │  Tool    │ │  Tool    │
                     └──────┬─────┘ └────┬─────┘ └────┬─────┘
                            │            │            │
                            ▼            ▼            ▼
                     ┌──────────────────────────────────────┐
                     │ Orchestrator Executor                │
                     │ Aggregate results, handle errors     │
                     └──────────────┬───────────────────────┘
                                    │
                                    ▼
                     ┌──────────────────────────────────────┐
                     │ Chat Orchestrator Agent              │
                     │ Synthesize response for user         │
                     └──────────────┬───────────────────────┘
                                    │
                                    ▼
                     ┌──────────────────────────────────────┐
                     │ Chat UI renders:                     │
                     │ "IP 185.220.101.45 —                 │
                     │  Reputation: malicious (AbuseIPDB)   │
                     │  Related IOC: evil.com (MISP)        │
                     │  Open ports: 22, 80, 443 (Nmap)      │
                     │  Stored to case CAS-042 for tracking"│
                     └──────────────────────────────────────┘
```

---

## 6. Frontend Routes & Pages

| Route | Page | Type |
|-------|------|------|
| `/` | Landing | Public |
| `/login` | Login | Public |
| `/register` | Registration | Public |
| `/forgot-password` | Password Reset Request | Public |
| `/reset-password` | Password Reset Confirm | Public |
| `/chat` | AI Chat Interface | Protected |
| `/dashboard` | Main Dashboard | Protected |
| `/alerts` | Alert Management | Protected |
| `/cases` | Case Management | Protected |
| `/iocs` | IOC Management | Protected |
| `/agents` | Agent Status & Control | Protected |
| `/approvals` | Human Approval Queue | Protected |
| `/audit` | Audit Log Viewer | Protected |
| `/browser` | Browser Automation | Protected |
| `/integrations` | Integration Status | Protected |
| `/memory` | Memory Browser | Protected |
| `/orchestration` | Task Orchestration | Protected |
| `/reports` | Report Generation | Protected |
| `/admin` | Admin Panel | Protected |
| `/knowledge-graph` | Entity Relationship Graph | Protected |
| `/red-team/campaigns` | Campaign List | Protected |
| `/red-team/campaigns/[id]` | Campaign Detail | Protected |
| `/red-team/findings` | Red Team Findings | Protected |
| `/red-team/c2` | C2 Infrastructure | Protected |
| `/red-team/payload` | Payload Generator | Protected |
| `/red-team/purple` | Purple Team Dashboard | Protected |

---

## 7. Project Structure

```
G:\IK\GhostForge_AI-main\
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory + middleware + lifecycle
│   │   ├── api/v1/endpoints/          # 23 REST endpoint modules
│   │   ├── core/                      # Config, security, RBAC, middleware, audit
│   │   ├── models/                    # SQLAlchemy ORM models
│   │   ├── schemas/                   # Pydantic request/response schemas
│   │   ├── services/                  # Business logic layer
│   │   ├── repositories/              # Data access layer (CRUD + soft-delete)
│   │   ├── agents/                    # AI agent framework + 10 agent implementations
│   │   │   ├── base/                  # BaseAgent, AgentMetadata, types
│   │   │   ├── registry/             # AgentRegistry singleton
│   │   │   └── collaboration/        # Collaboration pipeline
│   │   ├── orchestrator/             # Planner → Coordinator → Executor
│   │   ├── tools/                     # Tool framework + implementations
│   │   │   ├── base/                  # BaseTool, ToolMetadata, types
│   │   │   ├── registry/             # ToolRegistry singleton
│   │   │   ├── integrations/         # Wazuh, Velociraptor, MISP, etc.
│   │   │   ├── local/                # Nmap, Nuclei, YARA, Volatility
│   │   │   ├── browser/              # Playwright automation
│   │   │   └── deployer/             # Docker-based service deployment
│   │   ├── memory/                    # Short/long-term + semantic memory
│   │   ├── rag/                       # SentenceTransformer + Qdrant RAG
│   │   ├── knowledge_graph/          # Entity-relationship graph
│   │   ├── db/                        # Session management, migrations, init
│   │   └── dependencies/             # FastAPI dependency injection
│   ├── tests/                         # Pytest test suite (437 tests)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── pyproject.toml
│   └── .env                           # Local dev config (gitignored)
├── frontend/
│   ├── app/                           # Next.js 14 App Router (26 pages)
│   ├── components/                    # Shared UI components
│   ├── lib/                           # API client, types, validation, constants
│   ├── styles/                        # Global CSS + CSS variables
│   ├── public/                        # Static assets
│   ├── Dockerfile
│   └── package.json
├── infra/
│   ├── nginx/                         # Nginx configs
│   ├── k8s/                           # Kubernetes manifests
│   ├── compose/                       # Environment-specific compose files
│   └── monitoring/                    # Prometheus + Grafana stack
├── .github/workflows/                 # CI/CD pipelines
├── docker-compose.yml                 # Local dev orchestration
├── pyproject.toml                     # Root project config (formatters, linters)
├── CLAUDE.md                          # AI assistant project context
└── audits/                            # Audit artifacts (generated)
```

---

## 8. Request Flow — Full Lifecycle

```
User Request
    │
    ▼
Nginx (reverse proxy, SSL, security headers)
    │
    ▼
FastAPI Middleware Stack:
  ├── SecurityHeadersMiddleware (CSP, HSTS, XFO, XCTO)
  ├── GZipMiddleware
  ├── TrustedHostMiddleware
  ├── RequestIDMiddleware
  ├── MetricsMiddleware (Prometheus)
  ├── CORS Middleware
  ├── Body Size Limit (10MB)
  ├── Rate Limiter (slowapi)
  └── Exception Handler (GhostForgeException → JSON)
        │
        ▼
FastAPI Routing → Depends():
  ├── get_db() → AsyncSession (SQLAlchemy async)
  ├── get_current_user() → JWT validation → RBAC check
  └── Rate limit key extraction
        │
        ▼
Endpoint Handler (e.g., auth/login)
        │
        ▼
Service Layer (e.g., AuthService.login_user)
        │
        ▼
Repository Layer (e.g., UserRepository.get_by_email)
        │
        ▼
PostgreSQL (via asyncpg + SQLAlchemy async)
        │
        ▼
Response ← JSON serialization (Pydantic model_validate)
```

---

## 9. Key Design Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Async-first** | FastAPI + asyncpg + asyncio | Handle concurrent agent operations without blocking |
| **Repository pattern** | `BaseRepository` with CRUD | Isolate data access, make testing easier |
| **Registry pattern** | Singleton registries for agents & tools | Centralized lifecycle management, health monitoring |
| **Regex intent parsing** | Regex + keyword matching (Phase 3) | Deterministic, testable, no LLM dependency for routing |
| **Lazy model loading** | SentenceTransformer loaded on first use | Avoid 800MB+ torch import at startup |
| **Human approval gates** | Approval queue for high-risk actions | Safety-critical for red team operations |
| **Field-level encryption** | Fernet from SECRET_KEY | Protection for sensitive stored data |
| **Soft-delete pattern** | `deleted_at` timestamp on all models | Audit trail for data deletion |

---

## 10. Current Completion Estimate

**My independent estimate: ~65% complete** (this challenges your 90% figure)

### What's Solid (Done Well)
- ✅ Backend architecture is clean — DI, repository pattern, async-first, well-layered
- ✅ Agent system framework is solid — registry, heartbeat, health checks, capability routing
- ✅ 23 API endpoints covering most planned functionality
- ✅ 437 passing tests with good patterns (though low coverage)
- ✅ Docker/Compose setup for all services
- ✅ K8s manifests for production deployment
- ✅ CI/CD pipelines configured

### What's Missing or Broken

**Security (critical gaps):**
- ❌ JWT tokens have no `jti` claim — replay attacks possible
- ❌ Password reset tokens stored in plaintext
- ❌ Encryption key derivation is weak (no KDF, no salt)
- ❌ JWT stored in localStorage on frontend (XSS-vulnerable)
- ❌ No server-side auth middleware (`middleware.ts` doesn't exist)

**Frontend (significant gaps):**
- ❌ Zero error boundary or loading shell files across 28 routes
- ❌ No test files exist
- ❌ No server-side route protection
- ❌ Accessibility not addressed (no ARIA, no keyboard nav)
- ❌ Zod validation schemas defined but never wired to forms

**Agent implementations (stubs, not real):**
- ❌ Most agents have mock/stub implementations (simulated outputs)
- ❌ C2 Agent returns hardcoded sample data, doesn't connect to real C2 frameworks
- ❌ Payload Generator returns example hashes, doesn't generate actual payloads
- ❌ Red Team agent operations are simulated

**Infrastructure fragility:**
- ❌ Dual pyproject.toml files with conflicting settings
- ❌ Dual pytest configurations with different coverage thresholds
- ❌ Triple CI workflows that overlap and duplicate runs
- ❌ All Docker images pinned to `:latest`
- ❌ No lockfile committed for frontend (non-reproducible builds)

**Testing gaps:**
- ❌ No security edge-case tests (rate limiting, RBAC, MFA, token refresh, SQL injection)
- ❌ Frontend has no tests
- ❌ Coverage threshold only 20% (backend) / 0% (frontend)

### Completion by Area

| Area | % Complete | Notes |
|------|-----------|-------|
| Backend API endpoints | 85% | 23/23 endpoints exist, but some have shallow implementations |
| Agent framework | 80% | Solid framework, but 8/10 agents are stub implementations |
| Tool integrations | 70% | Framework solid, but many tools return mock data |
| Security architecture | 50% | Framework exists, but critical gaps in token handling, encryption, auth |
| Frontend pages | 60% | All routes exist but no error handling, no tests, no accessibility |
| Infrastructure | 70% | Docker/K8s ready but pinning, config conflicts, CI duplication |
| Testing | 40% | 437 tests exist but critical coverage gaps |
| Documentation | 50% | README exists but stale; missing setup guide, architecture doc |
| **Overall** | **~65%** | Core architecture is strong, but details and hardening are incomplete |

---

## 11. Architecture Diagram (Component View)

```
                         ┌──────────────────────┐
                         │    User (Operator)    │
                         └──────────┬───────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │           Browser              │
                    │  ┌─────────────────────────┐   │
                    │  │  Next.js 14 App Router   │   │
                    │  │  • 26 pages              │   │
                    │  │  • AuthGuard (client)    │   │
                    │  │  • Recharts/D3 charts    │   │
                    │  │  • Tailwind CSS          │   │
                    │  └─────────────────────────┘   │
                    └───────────────┬───────────────┘
                                    │ HTTPS / WSS
                                    ▼
┌───────────────────────────────────────────────────────────────────────┐
│                          Nginx                                         │
│              TLS → Security Headers → Proxy Pass                      │
└───────────────────────────────┬───────────────────────────────────────┘
                                │
                                ▼
┌───────────────────────────────────────────────────────────────────────┐
│                    FastAPI Application                                 │
│                                                                       │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────────────┐    │
│  │ Middleware   │  │ 23 API       │  │ WebSocket Chat Endpoint   │    │
│  │ Stack       │─→│ Endpoints    │  │ (bi-directional stream)   │    │
│  └─────────────┘  └──────┬───────┘  └───────────────────────────┘    │
│                          │                                            │
│           ┌──────────────┼──────────────┐                            │
│           ▼              ▼              ▼                             │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐                       │
│  │ Services   │  │ Agents     │  │ Tools      │                       │
│  │ (Business  │  │ (AI Agent  │  │ (Security  │                       │
│  │  Logic)    │  │  Registry) │  │  Tool Reg) │                       │
│  └──────┬─────┘  └──────┬─────┘  └──────┬─────┘                       │
│         │               │               │                             │
│         ▼               ▼               ▼                             │
│  ┌───────────────────────────────────────────────────────┐            │
│  │              Repository Layer                          │            │
│  │   UserRepo │ AlertRepo │ CaseRepo │ IOCRepo │ ...     │            │
│  └──────────────────────┬────────────────────────────────┘            │
│                         │                                              │
└─────────────────────────┼──────────────────────────────────────────────┘
                          │
                          ▼
┌───────────────────────────────────────────────────────────────────────┐
│                         PostgreSQL                                    │
│   Users │ Alerts │ Cases │ IOCs │ Orgs │ Teams │ Audit Log │ Memory  │
└───────────────────────────────────────────────────────────────────────┘
```

---

## 12. Key Strengths (Accidental or Intentional)

1. **Clean layering** — API → Services → Repositories → DB is well-separated
2. **DI via `Depends()`** — Makes testing and swapping implementations clean
3. **Async-first design** — All endpoints/services/repos are async, appropriate for I/O-bound security operations
4. **Agent registry pattern** — Centralized health monitoring, heartbeat, auto-recovery
5. **Soft-delete on all models** — Audit trail built into the data layer
6. **Comprehensive middleware stack** — Security headers, CORS, rate limiting, request IDs
7. **Approval workflow** — Human-in-the-loop for high-risk actions
8. **MITRE ATT&CK awareness** — Knowledge graph and agent capabilities align with industry framework

---

## 13. Key Weaknesses

1. **Security debt** — JWT without `jti`, plaintext reset tokens, weak KDF, localStorage tokens — dangerous for a cybersecurity tool
2. **Config drift** — 2 pyproject.toml, 2 pytest.ini, 3 CI workflows, 2 nginx configs, 12+ env files — maintenance burden
3. **Stub agents** — Most agents return hardcoded data rather than performing real operations
4. **Frontend fragility** — No server auth, no error boundaries, no tests, no accessibility
5. **Vendor lock-in to `:latest`** — Every Docker image uses `latest` tag — builds will break unexpectedly
6. **Missing tenant isolation** — Alert/IOC models lack `organization_id` despite multi-tenant RBAC
7. **Unmaintained crypto libs** — `python-jose` (unmaintained since 2021) and `passlib` (unmaintained since 2022)

---

## 14. Recommendations

### Immediate (Week 1)
1. Add `jti` to JWT tokens
2. Hash password reset tokens before storage
3. Fix the missing `await` and wrong field names
4. Pin Docker image versions

### Short-term (Weeks 2-4)
5. Replace `python-jose` with `PyJWT`
6. Fix Fernet key derivation (add KDF + salt)
7. Migrate JWT from localStorage to httpOnly cookies
8. Add `middleware.ts` for server-side auth
9. Consolidate pyproject.toml and pytest configs
10. Add `error.tsx`/`loading.tsx` to frontend routes

### Medium-term (Months 2-3)
11. Replace mock agent implementations with real integrations
12. Add frontend test suite
13. Accessibility pass on all UI components
14. Add real RAG with document ingestion pipeline
15. Implement comprehensive audit dashboards
