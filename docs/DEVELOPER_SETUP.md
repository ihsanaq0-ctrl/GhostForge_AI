# GhostForge AI — Developer Setup Guide

## Prerequisites

- **Python 3.12+** — with `pip`, `venv` or `uv`
- **Node.js 20+** — with `npm`
- **Docker Desktop** — for PostgreSQL, Redis, Qdrant services
- **Git** — for version control

## Quick Start (5 minutes)

### 1. Clone and enter the repo

```bash
git clone <repo-url> ghostforge
cd ghostforge
```

### 2. Start infrastructure services

```bash
docker compose up -d postgres redis qdrant
```

This starts the required backing services while keeping app containers (backend, frontend, ollama) optional for development.

### 3. Set up backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install pytest pytest-asyncio pytest-cov ruff aiosqlite  # Dev-only

# Create .env file (copy the defaults)
cp .env.example .env 2>/dev/null || echo "APP_NAME=GhostForge AI
ENVIRONMENT=development
DEBUG=true
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ghostforge
REDIS_URL=redis://localhost:6379/0
QDRANT_URL=http://localhost:6333
SECRET_KEY=dev-local-insecure-key-do-not-use-in-production-12345" > .env

# Run database migrations (REQUIRED after any schema change — alembic version is
# stored in the database itself, so if you switch databases or reset, re-run this)
alembic upgrade head

# Start the backend
uvicorn app.main:app --reload --port 8000
```

### 4. Set up frontend

```bash
# New terminal
cd frontend
npm install
npm run dev
```

### ⚠️ Migration discipline
Every new Alembic migration must be applied to the **actual development database**
as part of the same work session that writes it — not just tested against SQLite.
A migration that passes `alembic upgrade head` against SQLite but has never been
applied to PostgreSQL is not done. The session that wrote migrations 004 and 005
tested them against SQLite but never applied them to the real database, which left
the running application broken for weeks across all authenticated endpoints (the
`token_blacklist` model referenced a `jti` column that didn't exist in PostgreSQL).
Don't repeat this pattern: if you add a migration, apply it to the dev DB and
confirm the schema before moving on.

### 5. Verify everything works

```bash
# Backend health check
curl http://localhost:8000/health

# Frontend
open http://localhost:3000

# Run backend tests
cd backend && python -m pytest tests/ --tb=short -q
```

## Running Tests

### Backend (437 tests)

```bash
cd backend
# All tests (skipping known flaky ones)
python -m pytest tests/ --tb=short -q -k "not test_login_locked_account and not test_refresh_token_success and not test_singleton and not test_red_team"

# With coverage
python -m pytest tests/ --cov=app --cov-report=term-missing

# Single test file
python -m pytest tests/integration/test_alerts.py -x --tb=short -v

# Run a specific test class
python -m pytest tests/test_orchestrator.py -x --tb=short -v
```

### Frontend

```bash
cd frontend
npx tsc --noEmit      # TypeScript check
npm run lint           # ESLint
npm run build          # Production build
npm test               # Jest tests
```

## Project Structure

```
ghostforge-ai/
├── backend/               # FastAPI application
│   ├── app/               # Application code
│   │   ├── api/v1/        # 19 endpoint modules
│   │   ├── core/          # Config, security, RBAC, middleware
│   │   ├── models/        # 20+ SQLAlchemy models
│   │   ├── schemas/       # Pydantic request/response schemas
│   │   ├── services/      # Business logic layer
│   │   ├── repositories/  # Data access layer
│   │   ├── orchestrator/  # Task planning/coordination/execution
│   │   ├── agents/        # 10+ specialized AI agents
│   │   ├── tools/         # 10+ tool integrations
│   │   ├── memory/        # Agent memory system
│   │   ├── rag/           # RAG with Qdrant
│   │   └── knowledge_graph/ # Entity relationship graph
│   └── tests/             # 437 tests
├── frontend/              # Next.js application
│   ├── app/               # 22 page routes
│   ├── components/        # Shared UI components
│   └── lib/               # API client, types, constants
├── infra/                 # Docker, K8s, monitoring configs
│   ├── k8s/               # Kubernetes manifests
│   ├── nginx/             # Reverse proxy config
│   ├── monitoring/        # Prometheus + Grafana
│   └── docs-*.md          # Infrastructure docs
└── .github/workflows/     # CI/CD pipelines
```

## API Design Conventions

- **Base URL**: `http://localhost:8000/api/v1`
- **Auth**: Bearer JWT in `Authorization` header
- **Paginated responses**: `{ items: [...], page: N, pages: N, total: N }`
- **Error responses**: `{ detail: "message" }`
- **WebSocket**: `/api/v1/chat/ws` with `Sec-WebSocket-Protocol: auth,<jwt>`

## Common Development Tasks

### Adding a new API endpoint

1. Create schema in `backend/app/schemas/`
2. Create endpoint router in `backend/app/api/v1/endpoints/`
3. Register in `backend/app/api/v1/routers.py`
4. Write tests in `backend/tests/`

### Adding a new frontend page

1. Create `frontend/app/<route>/page.tsx` with `'use client'`
2. Import `api` from `@/lib/api` for API calls
3. Follow the pattern: loading → error → empty → data
4. Wrap protected pages in `(protected)/` layout (has AuthGuard)

### Adding a new database model

1. Create model in `backend/app/models/` extending `BaseModel`
2. Create schema in `backend/app/schemas/`
3. Create repository in `backend/app/repositories/`
4. Run `alembic revision --autogenerate -m "description"`
5. Apply migration: `alembic upgrade head`

## Docker Development

```bash
# Full stack
docker compose up -d

# Just the backing services (faster for development)
docker compose up -d postgres redis qdrant

# Rebuild a specific service
docker compose build backend

# View logs
docker compose logs -f backend

# Run tests in container
docker compose exec backend python -m pytest tests/
```

## Environment Variables (key ones)

| Variable | Default | Description |
|----------|---------|-------------|
| `ENVIRONMENT` | `local` | local, development, staging, production |
| `DEBUG` | `false` | Enable debug mode + Swagger docs |
| `SECRET_KEY` | *(required)* | 32+ char random string for JWT + encryption |
| `DATABASE_URL` | `postgresql+asyncpg://...` | PostgreSQL connection string |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection string |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant connection string |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | Frontend → backend URL |

## Troubleshooting

### Backend won't start
- Check Docker is running: `docker ps`
- Check Postgres is up: `docker compose ps postgres`
- Check `.env` file exists with correct DATABASE_URL
- Run `alembic upgrade head` to apply migrations

### Frontend build fails
- Run `npm ci` instead of `npm install` for clean install
- Check `npx tsc --noEmit` for type errors
- Make sure `lib/` files exist (api.ts, types.ts, constants.ts, validation.ts)

### Tests fail
- Install test deps: `pip install aiosqlite`
- Run with `-k "not test_login_locked_account"` to skip flaky tests
- SQLite doesn't support PostgreSQL UUID/ARRAY/JSONB — handled by `@compiles` in conftest.py
