# GhostForge AI — Complete Project Overview

> **Generated:** 2026-07-27  
> **Version:** 1.0.0  
> **Status:** Active Development (Phase 0 Verification Complete)

---

## 1. What Is GhostForge AI?

GhostForge AI is an **enterprise-grade autonomous purple-team AI cybersecurity operations platform**. It combines SOC automation, DFIR, controlled adversary simulation, threat hunting, browser automation, and multi-agent AI orchestration into a secure, auditable, human-governed platform.

**It is NOT** a hacking tool, exploit kit, or malware framework. It is designed for authorized cybersecurity operations, security validation, and SOC augmentation — with **human approval gates** for high-risk actions.

### Core Capabilities
- Alert triage and incident response automation
- IOC enrichment via threat intel feeds (MISP, AbuseIPDB, OTX)
- MITRE ATT&CK mapping and detection engineering
- Threat hunting workflow execution
- Controlled adversary simulation (phishing, C2, payload generation)
- DFIR workflow automation
- Browser automation (Playwright)
- Multi-agent AI orchestration with intent-based chat interface
- Short/long-term memory (PostgreSQL + Qdrant vector store)
- Human approval workflow for high-risk actions
- Full audit logging

### Target Users
| Role | Use Case |
|------|----------|
| **SOC Analysts** | Alert triage, enrichment, automated investigation playbooks |
| **DFIR Teams** | Forensic evidence collection, IR automation |
| **Threat Hunters** | Proactive hunting, log analysis, hypothesis testing |
| **Red Teamers** | Controlled adversary simulation, campaigns, C2 ops |
| **Purple Team Coordinators** | Red-vs-blue exercises with measurement |
| **Detection Engineers** | Sigma rule validation, detection gap analysis |

---

## 2. Technology Stack

### Backend
| Technology | Version | Purpose |
|------------|---------|---------|
| **Python** | 3.12+ | Runtime |
| **FastAPI** | 0.111.1 | REST API framework |
| **Uvicorn** | 0.30.6 | ASGI server |
| **SQLAlchemy** | 2.0.23 | ORM (async) |
| **PostgreSQL** | 15 (Docker) | Primary database |
| **Redis** | 7 (Docker) | Cache, session store |
| **Qdrant** | v1.7.4 (Docker) | Vector database |
| **Asyncpg** | 0.29.0 | PostgreSQL async driver |
| **Pydantic** | 2.7.4 | Validation & settings |
| **python-jose** | 3.3.0 | JWT (⚠️ unmaintained, CVE) |
| **Passlib** | 1.7.4 | Password hashing (⚠️ unmaintained) |
| **sentence-transformers** | 5.6.0 | Embedding model |
| **Ollama** | 0.1.32 (Docker) | Local LLM |
| **Playwright** | latest | Browser automation |
| **slowapi** | >=0.1.9 | Rate limiting |

### Frontend
| Technology | Version | Purpose |
|------------|---------|---------|
| **Next.js** | 14 | React framework (App Router) |
| **React** | 18 | UI library |
| **TypeScript** | 5.3 | Type safety |
| **Tailwind CSS** | 3.4 | Styling |
| **Recharts** | 3.9 | Charts |
| **D3.js** | 7.9 | Knowledge graph visualization |
| **Zod** | 3.22 | Schema validation |

### Infrastructure & Integrations
| Service | Type | Purpose |
|---------|------|---------|
| **Docker Compose** | Orchestration | Local dev environment |
| **Nginx** | Proxy | Reverse proxy, SSL |
| **Kubernetes** | Deployment | Production manifests (`infra/k8s/`) |
| **Prometheus/Grafana** | Observability | Monitoring stack |
| **GitHub Actions** | CI/CD | 3 workflows |
| **Wazuh** | SIEM | Alert ingestion |
| **Velociraptor** | DFIR | Forensic collection |
| **MISP** | Threat Intel | Intelligence sharing |
| **AbuseIPDB** | Threat Intel | IP reputation |
| **AlienVault OTX** | Threat Intel | Open Threat Exchange |
| **Metasploit** | Red Team | Exploitation framework |
| **Sliver C2** | Red Team | C2 framework |
| **Gophish** | Red Team | Phishing campaigns |

---

## 3. Complete Project Architecture

```
┌───────────────────────────────────────────────────────────────────────────┐
│                          FRONTEND (Next.js 14 App Router)                  │
│  ┌─────────┐ ┌─────────┐ ┌──────┐ ┌──────┐ ┌──────────┐ ┌────────────┐  │
│  │Dashboard│ │Alerts   │ │Cases │ │IOCs  │ │Chat      │ │ Red Team   │  │
│  │(Protected)│(Protected)│ │(Prot)│ │(Prot)│ │(Protected)│ │ Campaigns │  │
│  ├─────────┤ ├─────────┤ ├──────┤ ├──────┤ ├──────────┤ ├────────────┤  │
│  │Agents   │ │Approvals│ │Audit │ │Memory│ │Browser   │ │Knowledge   │  │
│  │(Prot)   │ │(Prot)   │ │(Prot)│ │(Prot)│ │(Prot)    │ │Graph (Prot)│  │
│  └─────────┘ └─────────┘ └──────┘ └──────┘ └──────────┘ └────────────┘  │
│  ┌────────────────────────────────────────────────────────────────────┐  │
│  │ AuthGuard (client-side) | No middleware.ts (server-side)           │  │
│  └────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────┬───────────────────────────────────────────────┘
                           │ HTTPS (Nginx:80/443)
                           ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                     BACKEND (FastAPI + Python 3.12)                       │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │                     MIDDLEWARE STACK                                  │  │
│  │ SecurityHeaders → GZip → TrustedHost → RequestID → CORS → Metrics   │  │
│  │ Rate Limiting (slowapi: 60/min global) | Body Size (10MB max)       │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  REST API ENDPOINTS (23 modules under /api/v1/)                     │  │
│  │  auth | alerts | cases | iocs | agents | approvals | audit_log     │  │
│  │  browser | chat(WS) | integrations | knowledge_graph | learning     │  │
│  │  memory | orchestration | organizations | red_team | status | teams │  │
│  │  projects | org_roles | admin_sessions | health | dashboard         │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  AUTH & RBAC                                                         │  │
│  │  JWT (HS256) + HTTPBearer | Token Blacklist | MFA (TOTP)            │  │
│  │  Org-scoped RBAC | Superuser verify from DB on every request        │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │                     SERVICE LAYER                                     │  │
│  │  Auth | Alert | Case | IOC | MFA | PasswordReset                     │  │
│  │  Orchestration | Memory | Email | Deployer                           │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  AGENT SYSTEM (Registry Pattern — Singleton)                        │  │
│  │                                                                     │  │
│  │  ┌─────────────────────┐  ┌─────────────────────────────────────┐  │  │
│  │  │ AgentRegistry       │  │ ChatOrchestratorAgent               │  │  │
│  │  │ • Heartbeat loop    │  │ • Regex intent parsing → routing    │  │  │
│  │  │ • Health checks     │  │ • Decompose goals via LLM (phase 4) │  │  │
│  │  │ • Auto-recovery     │  │ • Dispatch to agents/tools          │  │  │
│  │  └─────────────────────┘  └─────────────────────────────────────┘  │  │
│  │                                                                     │  │
│  │  ┌──────────┐ ┌──────┐ ┌──────┐ ┌──────────┐ ┌──────────┐       │  │
│  │  │SOC Agent │ │DFIR  │ │Recon │ │Threat    │ │Red Team  │       │  │
│  │  │(BlueTeam)│ │Agent │ │Agent │ │Hunter    │ │Agent     │       │  │
│  │  └──────────┘ └──────┘ └──────┘ └──────────┘ └──────────┘       │  │
│  │  ┌──────────┐ ┌──────┐ ┌──────┐ ┌──────────┐ ┌──────────┐       │  │
│  │  │Phishing  │ │C2    │ │Payload│ │Purple    │ │(10 agents│       │  │
│  │  │Agent     │ │Agent │ │Gen    │ │Coordinator│ │total)    │       │  │
│  │  └──────────┘ └──────┘ └──────┘ └──────────┘ └──────────┘       │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  ORCHESTRATOR (Planner → Coordinator → Executor)                    │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  TOOL SYSTEM (Registry Pattern — Singleton)                        │  │
│  │  Integration: Wazuh | Velociraptor | MISP | AbuseIPDB | OTX        │  │
│  │  Local: Nmap | Nuclei | YARA | Volatility                          │  │
│  │  Red Team: Metasploit | Sliver C2 | Gophish                        │  │
│  │  Browser: Playwright | Notifications: Slack | Email | Deployer     │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  MEMORY SYSTEM  │  RAG SYSTEM     │  KNOWLEDGE GRAPH               │  │
│  │  Short-term     │  SentenceTransf.│  Entity-relationship           │  │
│  │  (in-memory)    │  BAAI/bge-small │  IOCs → Alerts → Cases        │  │
│  │  Long-term (PG) │  Qdrant vector  │  Threat Actors → MITRE ATT&CK  │  │
│  │  Semantic (Qdr.)│                 │                                │  │
│  └─────────────────┴─────────────────┴────────────────────────────────┘  │
│                                                                           │
│  ┌─────────────────────────────────────────────────────────────────────┐  │
│  │  REPOSITORY LAYER (BaseRepository → CRUD + soft-delete)            │  │
│  │  UserRepo | AlertRepo | CaseRepo | IOCRepo                         │  │
│  │  TokenBlacklistRepo | OrgRepo | TeamRepo | AuditRepo              │  │
│  └─────────────────────────────────────────────────────────────────────┘  │
└──────────────────────────┬────────────────────────────────────────────────┘
                           │
                           ▼
┌───────────────────────────────────────────────────────────────────────────┐
│                       DATA STORES                                         │
│  ┌──────────────┐  ┌──────────┐  ┌──────────┐  ┌───────────────────┐   │
│  │  PostgreSQL  │  │  Redis   │  │  Qdrant  │  │  Docker (sandbox) │   │
│  │  (main DB)   │  │  (cache) │  │  (vector)│  │                   │   │
│  └──────────────┘  └──────────┘  └──────────┘  └───────────────────┘   │
└───────────────────────────────────────────────────────────────────────────┘
```

### Data Flow — Example: Investigate IP
```
User: "investigate IP 185.220.101.45"
  → Chat UI (WebSocket)
  → ChatOrchestratorAgent (regex intent parse)
  → Orchestrator (Planner → Coordinator → Executor)
  → AbuseIPDB Tool + MISP Tool + Nmap Tool (parallel)
  → Results aggregated → Response synthesized → Chat UI
```

---

## 4. Complete File Architecture

```
G:\IK\GhostForge_AI-main\
├── backend/
│   ├── app/
│   │   ├── main.py                        # FastAPI factory + middleware + lifecycle
│   │   ├── api/v1/endpoints/              # 23 REST endpoint modules
│   │   │   ├── auth.py                    # Registration, login, MFA, password reset, logout
│   │   │   ├── alerts.py                  # Alert CRUD, ingestion, enrichment
│   │   │   ├── cases.py                   # Case management
│   │   │   ├── iocs.py                    # IOC management
│   │   │   ├── agents.py                  # Agent status & execution
│   │   │   ├── approvals.py              # Human approval workflow
│   │   │   ├── audit_log.py              # Audit trail
│   │   │   ├── browser.py                # Browser automation
│   │   │   ├── chat.py                   # WebSocket chat
│   │   │   ├── integrations.py           # Integration status
│   │   │   ├── knowledge_graph.py        # Entity graph
│   │   │   ├── learning.py               # Agent learning
│   │   │   ├── memory.py                 # Long-term memory
│   │   │   ├── orchestration.py          # Task orchestration
│   │   │   ├── organizations.py          # Multi-tenant orgs
│   │   │   ├── red_team.py               # Campaigns, findings, C2, payload
│   │   │   ├── status.py                 # System status
│   │   │   ├── teams.py                  # Team management
│   │   │   ├── projects.py               # Projects
│   │   │   ├── org_roles.py              # Org role management
│   │   │   ├── admin_sessions.py         # Admin sessions
│   │   │   ├── health.py                 # Component health
│   │   │   └── dashboard.py              # Dashboard metrics
│   │   ├── core/
│   │   │   ├── config.py                 # Pydantic settings (env vars)
│   │   │   ├── security.py               # JWT, password hashing
│   │   │   ├── field_encryption.py       # Fernet field-level encryption
│   │   │   ├── middleware.py             # SecurityHeaders, RequestID
│   │   │   ├── rbac.py                   # Role-based access control
│   │   │   ├── audit.py                  # Audit logging decorator
│   │   │   ├── limiter.py               # Rate limiting (slowapi)
│   │   │   ├── metrics.py               # Prometheus metrics
│   │   │   ├── logging.py               # Structured logging
│   │   │   ├── exceptions.py            # Custom exceptions
│   │   │   └── tenant.py                # Tenant isolation helpers
│   │   ├── models/                       # SQLAlchemy ORM models
│   │   │   ├── base.py                  # BaseModel (id, timestamps, soft-delete)
│   │   │   ├── user.py                  # User model
│   │   │   ├── alert.py                 # Alert, AlertNote, AlertMitreMapping
│   │   │   ├── case.py                  # Case model
│   │   │   ├── ioc.py                   # IOC, IOCRelationship, ThreatFeed
│   │   │   ├── organization.py          # Organization, OrgMember
│   │   │   ├── token_blacklist.py       # Blacklisted JWT tokens
│   │   │   ├── approval.py              # ApprovalRequest
│   │   │   └── learning.py              # Agent experiences
│   │   ├── schemas/                      # Pydantic schemas
│   │   │   ├── auth.py                  # Login, register, token pair
│   │   │   ├── alert.py                 # Alert ingestion, list, detail
│   │   │   ├── case.py                  # Case CRUD
│   │   │   ├── ioc.py                   # IOC CRUD
│   │   │   ├── browser.py               # Browser action request/result
│   │   │   └── user.py                  # User response
│   │   ├── services/                     # Business logic
│   │   │   ├── auth.py                  # Login, register, token generation
│   │   │   ├── alert.py                 # Alert ingestion, status, stats
│   │   │   ├── case.py                  # Case management
│   │   │   ├── ioc.py                   # IOC ingestion
│   │   │   ├── mfa.py                   # TOTP MFA
│   │   │   ├── password_reset.py        # Password reset tokens
│   │   │   ├── email.py                 # Email sending
│   │   │   ├── deployer.py              # Docker service deployer
│   │   │   └── mitre_attack.py          # MITRE ATT&CK catalog
│   │   ├── repositories/                 # Data access layer
│   │   │   ├── base.py                  # BaseRepository (CRUD + soft-delete)
│   │   │   ├── user.py                  # User queries
│   │   │   ├── alert.py                 # AlertRepository, AlertNoteRepo
│   │   │   ├── case.py                  # CaseRepository
│   │   │   ├── ioc.py                   # IOCRepository, ThreatFeedRepo
│   │   │   └── token_blacklist.py       # Blacklist queries
│   │   ├── agents/                       # AI agent system
│   │   │   ├── base/                    # BaseAgent, AgentMetadata, types
│   │   │   ├── registry/               # AgentRegistry (singleton)
│   │   │   ├── collaboration/           # Collaboration pipeline
│   │   │   ├── soc_agent.py            # Blue team SOC agent
│   │   │   ├── dfir_agent.py           # DFIR agent
│   │   │   ├── recon_agent.py          # Reconnaissance agent
│   │   │   ├── threat_hunter.py        # Threat hunting agent
│   │   │   ├── chat_orchestrator_agent.py # NL interface agent
│   │   │   ├── red_team_agent.py       # Red team operations
│   │   │   ├── phishing_simulation_agent.py
│   │   │   ├── c2_agent.py             # C2 infrastructure
│   │   │   ├── payload_generator_agent.py
│   │   │   └── purple_team_coordinator.py
│   │   ├── orchestrator/                # Task planning pipeline
│   │   │   ├── planner/                 # Goal decomposition
│   │   │   ├── coordinator/             # Task routing
│   │   │   └── executor/               # Task execution
│   │   ├── tools/                       # Tool framework
│   │   │   ├── base/                    # BaseTool, ToolMetadata
│   │   │   ├── registry/               # ToolRegistry (singleton)
│   │   │   ├── integrations/           # Wazuh, Velociraptor, MISP, etc.
│   │   │   ├── local/                  # Nmap, Nuclei, YARA, Volatility
│   │   │   ├── browser/                # Playwright
│   │   │   ├── notifications/          # Slack, Email
│   │   │   └── deployer/               # Docker service management
│   │   ├── memory/                      # Memory system
│   │   │   ├── storage/                # PostgreSQL, in-memory backends
│   │   │   ├── manager/                # MemoryManager
│   │   │   └── chat_store.py           # Chat isolation
│   │   ├── rag/                         # RAG system
│   │   │   ├── embeddings/             # SentenceTransformer
│   │   │   └── vectorstore/            # Qdrant backend
│   │   ├── knowledge_graph/            # Entity-relationship graph
│   │   ├── db/                          # Database management
│   │   │   ├── base.py                 # Declarative base
│   │   │   ├── session.py              # Async/sync engines
│   │   │   ├── init_db.py              # Table creation
│   │   │   └── migrations.py           # Lightweight migration runner
│   │   └── dependencies/               # FastAPI DI
│   │       ├── __init__.py              # Re-exports
│   │       ├── auth.py                 # get_current_user, RBAC deps
│   │       └── database.py             # get_db (async session)
│   ├── tests/                           # Pytest suite (~437 tests)
│   │   ├── conftest.py                 # Fixtures, SQLite compilation
│   │   ├── test_auth.py                # Auth integration tests
│   │   ├── test_tools.py               # Tool registry + Nmap parser
│   │   ├── test_agents.py              # Agent tests
│   │   └── fixtures/                   # Test data
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── pyproject.toml
│   └── .env                             # Local dev config (gitignored)
├── frontend/
│   ├── app/                             # Next.js 14 App Router
│   │   ├── login/page.tsx
│   │   ├── register/page.tsx
│   │   ├── forgot-password/page.tsx
│   │   ├── reset-password/page.tsx
│   │   ├── chat/page.tsx
│   │   ├── (protected)/                # AuthGuard-wrapped pages
│   │   │   ├── dashboard/page.tsx
│   │   │   ├── alerts/page.tsx
│   │   │   ├── cases/page.tsx
│   │   │   ├── iocs/page.tsx
│   │   │   ├── agents/page.tsx
│   │   │   ├── approvals/page.tsx
│   │   │   ├── audit/page.tsx
│   │   │   ├── browser/page.tsx
│   │   │   ├── memory/page.tsx
│   │   │   ├── integrations/page.tsx
│   │   │   ├── orchestration/page.tsx
│   │   │   ├── reports/page.tsx
│   │   │   ├── admin/page.tsx
│   │   │   ├── knowledge-graph/page.tsx
│   │   │   ├── red-team/
│   │   │   │   ├── campaigns/page.tsx
│   │   │   │   ├── campaigns/[id]/page.tsx
│   │   │   │   ├── findings/page.tsx
│   │   │   │   ├── c2/page.tsx
│   │   │   │   ├── payload/page.tsx
│   │   │   │   └── purple/page.tsx
│   │   │   └── layout.tsx
│   │   └── page.tsx                     # Landing page
│   ├── components/                      # Shared UI
│   │   ├── AuthGuard.tsx
│   │   ├── ErrorBoundary.tsx
│   │   ├── Button.tsx
│   │   ├── Badge.tsx
│   │   ├── Card.tsx
│   │   ├── Skeleton.tsx
│   │   └── Header.tsx
│   ├── lib/                             # Core utilities
│   │   ├── api.ts                      # Fetch wrapper (JWT in localStorage)
│   │   ├── types.ts                    # TypeScript interfaces
│   │   ├── validation.ts              # Zod schemas (unused)
│   │   └── constants.ts               # Env constants
│   └── styles/
│       ├── globals.css
│       └── variables.css
├── infra/
│   ├── nginx/                           # default.conf, nginx.conf (duplicates)
│   ├── k8s/                             # K8s manifests (10 files)
│   └── monitoring/                      # Prometheus + Grafana stack
├── .github/workflows/                  # CI/CD (3 overlapping workflows)
├── docker-compose.yml                  # Local orchestration
├── pyproject.toml                      # Root config (formatters, linters)
├── CLAUDE.md                           # AI assistant project context
└── audits/                             # Audit artifacts
    ├── issues.md                       # 140 issues catalog
    ├── audit-report.md                 # Full audit report
    ├── architecture-overview.md        # Architecture documentation
    ├── tenant-isolation-scope.md       # Multi-tenant leak investigation
    └── complete-project-overview.md    # This file
```

---

## 5. Where We Are: Current Status & Progress

### Completed Phases

| Phase | Status | Items |
|-------|--------|-------|
| **Phase 0 — Verification** | ✅ Complete | DB connection fixed, C2 agent name fixed, sentence-transformers upgraded |
| **Phase 0.5 — Fix Pass** | ✅ Complete | 8 security/stability fixes applied (code only) |
| **Phase 0.5 — Verification** | ✅ Complete | All 3 steps verified with real evidence (cold-start concurrency PASS) |
| **Phase 0.5.1 — Investigation** | ✅ Complete | Tenant isolation leak scope confirmed (no code changes) |

### What's Fixed (Code Changes Applied, Need Migration + Testing)

| # | Item | Status | Notes |
|---|------|--------|-------|
| 1 | JWT `jti` claim added | ✅ Applied | Needs Alembic migration for `token_blacklist` schema |
| 2 | Password reset tokens hashed | ✅ Applied | No migration needed (tokens are ephemeral) |
| 3 | Fernet key derivation (KDF+salt) | ✅ Applied | Needs data migration for existing encrypted fields |
| 4 | Missing `await` in chat orchestrator | ✅ Applied | Regression test written |
| 5 | `DeployerTool`/`LocalTool` field name | ✅ Applied | Regression test written |
| 6 | Nmap XML parser fixed | ✅ Applied | Regression test written + fixture |
| 7 | Hardcoded DB credentials removed | ✅ Applied | `.env.example` updated |
| 8 | Docker images pinned | ✅ Applied | qdrant:v1.7.4, ollama:0.1.32 |

### What's Investigated But Not Fixed

| Finding | Severity | What's Needed |
|---------|----------|---------------|
| Tenant isolation leak — 6 tables lack `org_id` | CRITICAL | Schema migration + repo + API changes |
| No frontend `error.tsx`/`loading.tsx` | HIGH | Add route shells |
| JWT in localStorage (XSS) | HIGH | Move to httpOnly cookies |
| No `middleware.ts` | HIGH | Create server-side auth |
| `python-jose` CVE | CRITICAL | Replace with PyJWT |
| `passlib` unmaintained | HIGH | Migrate to bcrypt directly |
| Config drift (2 pyproject.toml, 2 pytest.ini) | HIGH | Consolidate |
| 3 overlapping CI workflows | HIGH | Consolidate |
| CSP allows unsafe-eval/unsafe-inline | HIGH | Harden CSP |
| Playwright singleton (multi-tenant concern) | MEDIUM | Per-user isolation in Phase 3 |

---

## 6. Audit Report Results Summary

### Total Findings: 140

| Severity | Count | Key Examples |
|----------|-------|-------------|
| 🔴 **Critical** | **9** | JWT no jti, plaintext reset tokens, weak Fernet KDF, python-jose CVE, hardcoded SECRET_KEY, Qdrant:latest, dual pytest configs, wrong field names |
| 🟠 **High** | **38** | Missing await, RBAC broken, no middleware.ts, localStorage JWT, no CSP, 3 duplicate CI, passlib unmaintained, no frontend tests, 12 env files committed |
| 🟡 **Medium** | **57** | Outdated deps, race conditions, accessibility gaps, stale README, config drift, no ARIA, 2 health endpoints |
| 🔵 **Low** | **36** | Missing 'use client', default any types, silent error swallowing, minor gitignore patterns |

### By Area

| Area | Issues | Key Theme |
|------|--------|-----------|
| **Security** | 25 | Token handling, secrets management, encryption |
| **Code Quality** | 31 | Missing awaits, wrong fields, deprecated patterns |
| **Infrastructure** | 18 | Docker tags, nginx config, K8s |
| **Frontend** | 25 | No tests, no error boundaries, localStorage JWT |
| **CI/CD** | 9 | Duplicate workflows, secret scanning missing |
| **Testing** | 8 | Coverage thresholds, no frontend tests |
| **Dependencies** | 12 | Outdated libs with CVEs |
| **Config** | 10 | pyproject.toml drift, env files |
| **Accessibility** | 3 | No keyboard nav, no ARIA |
| **Performance** | 4 | No streaming, D3 recreation |

### Recent Additions (Phase 0.5.1)

| Finding | Severity | Scope |
|---------|----------|-------|
| Multi-tenant data leak (alerts, iocs, cases) | CRITICAL | 6 tables missing `organization_id`, 3 API layers have no org filtering |
| Playwright singleton contention (multi-tenant) | MEDIUM | Future concern for Phase 3 |

---

## 7. What's Next: Plan Forward

### Immediate (Current Sprint)

| Priority | Task | Effort | Dependencies |
|----------|------|--------|-------------|
| **P1** | Write Alembic migration for `token_blacklist` `token_hash` → `jti` | 1 hr | Code from Item 1 |
| **P1** | Write data-migration script for Fernet `salt.ciphertext` format | 1 hr | Code from Item 3 |
| **P1** | Run full test suite and verify all 8 fixes | 2 hrs | Tests written in Phase 0.5 |
| **P1** | Fix tenant isolation (alerts, iocs, cases) | 4-6 hrs | Investigation from Phase 0.5.1 |
| **P2** | Replace `python-jose` with `PyJWT` | 2 hrs | — |
| **P2** | Add `middleware.ts` for server-side auth | 2 hrs | — |

### Next Sprint

| Priority | Task | Effort |
|----------|------|--------|
| P2 | Move JWT from localStorage to httpOnly cookies | 4 hrs |
| P2 | Consolidate pyproject.toml files | 1 hr |
| P2 | Consolidate pytest config (remove `backend/pytest.ini`) | 30 min |
| P2 | Consolidate CI workflows | 1 hr |
| P3 | Add `loading.tsx`/`error.tsx` to frontend routes | 2 hrs |
| P3 | Harden CSP headers | 1 hr |

### Phase 3 (Future)

- Replace `passlib` with direct `bcrypt`
- Migrate `@app.on_event("startup")` to `lifespan` pattern
- `datetime.utcnow()` sweep
- Add frontend test suite
- Playwright per-user isolation for multi-tenant
- Accessibility pass (ARIA, keyboard nav)
- Performance optimization (streaming, D3 enter/update/exit)

---

## 8. Key Architecture Decisions

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Async-first** | FastAPI + asyncpg + asyncio | Non-blocking agent/tool operations |
| **Repository pattern** | `BaseRepository` with CRUD | Data access isolation, testability |
| **Registry pattern** | Singleton registries for agents & tools | Centralized lifecycle, health monitoring |
| **Regex intent parsing** | Regex + keyword matching (Phase 3) | Deterministic, testable, no LLM dependency |
| **Lazy model loading** | SentenceTransformer on first use | Avoid 800MB+ torch import at startup |
| **Human approval gates** | Approval queue for high-risk actions | Safety for red team operations |
| **Field-level encryption** | Fernet from SECRET_KEY | Sensitive data protection at rest |
| **Soft-delete pattern** | `deleted_at` on all models | Audit trail for data deletion |
| **Lightweight migrations** | Custom runner (no Alembic) | Simplicity (but missing for recent changes) |

---

## 9. Security Posture Assessment

**Overall:** Below acceptable for a cybersecurity platform. Core architecture is sound, but critical gaps exist in:

1. **Token security:** JWT without `jti` (now fixed), localStorage storage, weak encryption KDF (now fixed)
2. **Secrets management:** Hardcoded defaults, 12+ env files committed, no Redis/Qdrant auth
3. **Multi-tenant isolation:** Alerts, IOCs, and cases all leak across organizations (confirmed at code level, waiting migration)
4. **Server-side auth:** No `middleware.ts` — all protection is client-side
5. **Dependencies:** `python-jose` (CVE-2024-33663) and `passlib` are unmaintained
6. **Frontend:** No error boundaries, no tests, JWT in localStorage, CSP allows unsafe-eval/inline
7. **CI/CD:** Duplicate workflows waste CI minutes, no secret scanning on PRs
8. **Testing:** 20% coverage threshold is meaningless, frontend has zero tests
