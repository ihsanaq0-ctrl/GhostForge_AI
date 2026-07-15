# Sprint 1 — Stability (🔴 Critical Items)

> **Completed:** 2026-07-13
> **Legend:** 🟢 Done · 🔧 Fixed · ✅ Verified · 🟡 Already done

## Items

### 🔧 Item 1 — Fix `main.py` Missing `AgentRegistry` Import
- **File:** `backend/app/main.py` (line 217)
- **Fix:** Added `from app.agents.registry.registry import AgentRegistry` inside the agent registration try block
- **Why it broke:** `AgentRegistry.get_instance()` was called without the class being in scope — the import only existed in the shutdown handler
- **Diff:** Added 1 import line

### 🔧 Item 2 — Fix `frontend/package.json` Bad Dependency Versions
- **File:** `frontend/package.json`
- **Fixes:**
  - `typescript: 6.0.3` → `^5.3.3` (6.x doesn't exist on npm)
  - `@types/jest: ^30.0.0` → `^29.5.11` (30.x doesn't exist)
  - `@types/node: 25.9.3` → `^20.10.0` (version mismatch)
  - `@types/react: 19.2.17` → `^18.2.45` (didn't match React 18)

### ✅ Item 3 — Verify `security.py` JWT + Password Manager
- **File:** `backend/app/core/security.py`
- **Status:** Fully wired — `PasswordManager` (argon2+bcrypt) and `JWTManager` (create/decode) with proper error handling
- **Callers:** `services/auth.py` (register/login/refresh), `dependencies/auth.py` (token validation + blacklist), tests
- **Config:** `SECRET_KEY`, `ALGORITHM` (HS256), `ACCESS_TOKEN_EXPIRE_MINUTES` all set in `config.py`
- **Tests:** 16 integration tests in `tests/integration/test_auth.py`

### ✅ Item 4 — Verify ToolRegistry & Tool Module Imports
- **Verified imports from main.py:**
  - `app.tools.integrations` → WazuhTool, VelociraptorTool, MISPTool, AbuseIPDBTool, OTXTool ✅
  - `app.tools.notifications` → SlackNotifier, EmailNotifier ✅
  - `app.tools.browser` → PlaywrightTool ✅
  - `app.tools.registry.registry` → ToolRegistry ✅

### ✅ Item 5 — Verify Knowledge Graph Bootstraps
- **File:** `backend/app/knowledge_graph/api/endpoints.py`
- **`init_graph_components()` wires:**
  - `GraphStore()` → `_graph_store` ✅
  - `GraphTraversalEngine(store)` → `_traversal_engine` ✅
  - `GraphRAGEnhancer(store, engine)` → `_graph_rag` ✅
- **Fallback:** Endpoints return 503 if accessed before init — safe behavior

### 🟡 Item 6 — Health Check Endpoints (Already Real)
- **File:** `backend/app/api/v1/endpoints/health.py`
- **Status:** Already using real connection checks, not mocks:
  - `check_database()` → `SELECT 1` via async engine
  - `check_redis()` → `PING` via `AsyncRedis.from_url()`
  - `check_qdrant()` → `GET /health` via httpx
  - Concurrent checks with 5s timeout, K8s liveness/readiness probes
- **TODO was outdated** — this was already implemented correctly
