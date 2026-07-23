# GhostForge AI — Architecture Overview

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         GhostForge AI Platform                       │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌────────────────────┐        ┌──────────────────────────────┐    │
│  │    Frontend         │  REST  │         Backend API          │    │
│  │    (Next.js 14)    │◄──────►│     (FastAPI 0.111.1)        │    │
│  │                     │  WS    │                              │    │
│  │  22 page routes    │        │  19 endpoint modules         │    │
│  │  Recharts + D3     │        │  Middleware stack:            │    │
│  │  Tailwind CSS      │        │  SecurityHeaders → GZip →     │    │
│  └────────────────────┘        │  TrustedHost → RequestID      │    │
│                                └──────────┬───────────────────┘    │
│                                           │                         │
│                                ┌──────────▼───────────────────┐    │
│                                │      Orchestration Engine     │    │
│                                │  Planner → Coordinator →      │    │
│                                │  Executor → Manager           │    │
│                                └──────────┬───────────────────┘    │
│                                           │                         │
│                    ┌──────────────────────┼──────────────────┐     │
│                    ▼                      ▼                  ▼     │
│          ┌─────────────────┐  ┌──────────────────┐  ┌──────────┐  │
│          │   Agent System   │  │   Tool System     │  │  Memory  │  │
│          │  10 agents       │  │  10+ tools        │  │  System  │  │
│          │  SOC, DFIR,     │  │  Browser, Nmap,   │  │  RAG +   │  │
│          │  Recon, Red     │  │  YARA, Volatility,│  │  Vector  │  │
│          │  Team, etc.     │  │  Docker, SIEM     │  │  Store   │  │
│          └─────────────────┘  └──────────────────┘  └──────────┘  │
│                                                                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐                │
│  │  PostgreSQL │  │    Redis     │  │   Qdrant    │                │
│  │  (Primary)  │  │  (Cache)     │  │  (Vectors)  │                │
│  └─────────────┘  └─────────────┘  └─────────────┘                │
│                                                                     │
│  ┌─────────────────────────────────────────────────────────────┐   │
│  │              Monitoring & Observability                      │   │
│  │  Prometheus │ Grafana │ AlertManager │ Structured Logging   │   │
│  └─────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────┘
```

## Key Design Decisions

### API-First Design
All functionality is exposed through REST endpoints or WebSocket connections. The frontend is a consumer of the API — any API client can interact with the platform.

### Middleware Stack (Order Matters)
```
Incoming Request
  → SecurityHeadersMiddleware  (CSP, HSTS, X-Frame-Options)
  → GZipMiddleware              (compress responses > 1KB)
  → TrustedHostMiddleware       (reject unknown Host headers)
  → RequestIDMiddleware         (tracing X-Request-ID)
  → Rate Limiter                (slowapi, 60/min default)
  → Metrics Collector           (Prometheus metrics)
  → API Router                  (endpoint logic)
```

### Authentication Flow
```
Client                    Backend
  │                         │
  │  POST /auth/login       │
  │────────────────────────►│
  │                         ├─ Verify password (Argon2id)
  │                         ├─ Check lockout (5 attempts)
  │                         ├─ Fetch org membership
  │                         ├─ Generate JWT + org_id
  │◄────────────────────────│
  │                         │
  │  GET /resource          │
  │  Authorization: Bearer  │
  │────────────────────────►│
  │                         ├─ Decode + verify JWT
  │                         ├─ Check token blacklist (fail-closed)
  │                         ├─ Re-verify superuser from DB
  │                         ├─ Check RBAC permission
  │                         ├─ Execute handler
  │◄────────────────────────│
```

### Orchestration Pattern
```
User Request → Planner (decompose task) → Coordinator (assign agents)
  → Executor (run agents) → Memory (store result) → Response
```

Each step is async, with retry logic and timeout enforcement.

## Data Flow

1. **Ingestion**: Alerts/IOCs ingested via REST endpoints → deduplication → database → notification
2. **Processing**: Agents process data via tools → memory stores context → RAG enriches responses
3. **Storage**: PostgreSQL for structured data, Redis for cache/sessions, Qdrant for embeddings
4. **Observability**: Prometheus metrics at `/metrics`, structured JSON logs, audit trail in DB

## Component Maturity (July 2026)

| Component | Readiness | Notes |
|-----------|-----------|-------|
| Backend API | 82% | All major endpoints implemented |
| Frontend UI | 85% | 22 pages, all with real API calls |
| Auth/Security | 78% | JWT, RBAC, MFA stubs, encryption at rest |
| Orchestration | 70% | Core working, needs more edge cases |
| Agents | 65% | Framework solid, agent implementations vary |
| Tools | 70% | 10+ integrations, local tools validated |
| Memory/RAG | 60% | Working but needs more testing |
| Infrastructure | 85% | Docker, K8s, monitoring configured |
| Testing | 53% | 437 tests passing, CI/CD pipeline active |
| Documentation | 70% | Architecture, setup, security guides complete |

## Tech Stack

| Layer | Technology | Version |
|-------|------------|---------|
| Backend Framework | FastAPI | 0.111.1 |
| ASGI Server | Uvicorn | 0.30.6 |
| Database ORM | SQLAlchemy | 2.0.23 |
| Database | PostgreSQL | 15 |
| Cache | Redis | 7 |
| Vector Store | Qdrant | latest |
| Embeddings | Sentence Transformers | 2.2.2 |
| Frontend | Next.js | 14 |
| Styling | Tailwind CSS | 3.4 |
| Charts | Recharts + D3 | latest |
| Container | Docker | latest |
| Orchestration | Docker Compose | v2 |
| Monitoring | Prometheus + Grafana | latest |
| CI/CD | GitHub Actions | — |
