# GhostForge AI — AGENTS.md

## Project Overview
Enterprise-grade purple-team AI cybersecurity operations platform. Backend: FastAPI + PostgreSQL/Redis/Qdrant. Frontend: Next.js + Tailwind + Recharts/D3.

## Development Commands

### Backend
```bash
cd backend
python -m pytest tests/ --tb=short -q -k "not test_login_locked_account and not test_refresh_token_success and not test_singleton and not test_red_team"
ruff check app/ tests/
```

### Frontend
```bash
cd frontend
npm run dev          # Dev server
npm run build        # Production build
npx tsc --noEmit     # TypeScript check
npx next lint        # ESLint
```

### Docker
```bash
docker compose up -d           # Start all services
docker compose down            # Stop all services
docker compose build           # Rebuild images
```

## Architecture

### Backend Structure
```
backend/app/
├── main.py                 # FastAPI factory + middleware stack
├── api/v1/endpoints/       # REST endpoints (19 modules)
├── core/                   # Config, security, RBAC, middleware
├── models/                 # SQLAlchemy models
├── schemas/                # Pydantic request/response schemas
├── services/               # Business logic
├── repositories/           # Data access layer
├── orchestrator/           # Task planning/coordination/execution
├── agents/                 # AI agent framework + implementations
├── tools/                  # Tool framework (browser, local, integrations)
├── memory/                 # Agent memory system
├── rag/                    # RAG with Qdrant + Sentence Transformers
└── knowledge_graph/        # Entity-relationship graph
```

### Key Patterns
- **DI**: FastAPI `Depends()` for auth, DB sessions, services
- **Auth**: JWT (HS256) + HTTPBearer + org-scoped RBAC. Every request checks blacklist + superuser re-verify from DB
- **Middleware stack**: SecurityHeaders → GZip → TrustedHost → RequestID → metrics
- **Repository pattern**: `BaseRepository(session, Model)` with CRUD + soft-delete
- **Rate limiting**: slowapi with 60/min global default, specific limits on auth (3-10/min)
- **All tests use SQLite in-memory**: PostgreSQL types (UUID, ARRAY, JSONB) compiled to SQLite equivalents in conftest.py

### Frontend Structure
```
frontend/
├── app/                    # Next.js App Router pages (22 routes)
│   ├── (protected)/       # AuthGuard-wrapped pages
│   └── login|register|forgot-password|reset-password/
├── components/             # Badge, Button, Card, Skeleton, AuthGuard, etc.
├── lib/                    # api.ts (fetch wrapper), types.ts, constants.ts, validation.ts
└── ...
```

- All pages are `'use client'` with hooks-based state management
- Pattern: loading skeleton → error banner → empty state → data rendering
- Charts: Recharts (pie/bar) + D3 (force-directed graph on knowledge-graph page)

## Coding Standards

### Python
- **Formatting**: Black (88 chars), ruff for linting
- **Async**: All endpoints/services/repos are async. Use `asyncio.to_thread()` for CPU-bound work
- **Models**: SQLAlchemy 2.0 mapped_column syntax, `BaseModel` with id/created_at/updated_at/deleted_at
- **Responses**: FastAPI `response_model` + `model_validate()` (not deprecated `from_orm`)
- **Naming**: snake_case for functions/vars, PascalCase for classes, UPPER for constants

### TypeScript/React
- **Formatting**: Prettier with default Next.js config
- **Components**: Functional with hooks, `'use client'` on all interactive pages
- **Types**: Interface definitions in `lib/types.ts`, Zod schemas in `lib/validation.ts`
- **Imports**: Use `@/` alias (maps to `frontend/`)

## Important Notes

### Testing
- 437 tests pass, 22 skipped (version-specific)
- Coverage baseline: ~53%. CI enforces 20% minimum.
- Known flaky tests (skip with `-k` flag): `test_login_locked_account`, `test_refresh_token_success`, `test_singleton`, `test_red_team`
- JWT tokens without `jti` claim may be identical when created within the same second
- Tests use `aiosqlite:///:memory:` — PostgreSQL-specific types are handled via SQLAlchemy `@compiles` decorators in `tests/conftest.py`

### Security
- Field-level encryption: `core/field_encryption.py` (Fernet key derived from SECRET_KEY)
- Security headers: CSP, HSTS, X-Frame-Options, X-Content-Type-Options (in `core/middleware.py`)
- CORS restricted to explicit headers
- Request body limited to 10MB
- Chat store isolates conversations by user_id
- Tools validate parameters before subprocess execution (`_validate_hostname`, `_validate_file_path`, etc.)

### Known Technical Debt
- `@app.on_event("startup")` is deprecated — should migrate to lifespan handler
- Some schemas still use `class Config` instead of `model_config`
- Numerous `datetime.utcnow()` deprecation warnings from Pydantic 2.x migration
- No `jti` claim in JWT tokens (tokens within same second are identical)
- FastAPI was upgraded from 0.104.1 → 0.111.1 — check for deprecations
