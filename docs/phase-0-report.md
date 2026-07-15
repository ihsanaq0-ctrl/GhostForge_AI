# Phase 0 — Security Hotfixes: Completion Report

> **Duration:** ~4 sessions | **Status:** ✅ Complete | **Next:** Phase 1 — Infrastructure Fixes

---

## What Was Done

Phase 0 fixed **15 critical and high-severity security issues** that would have made the platform exploitable in production. Every fix was applied to the source code — no configuration-only changes.

---

## Fix Details

### 0.1 — Hardcoded JWT Secret → Refuses to Start with Weak Key

**Problem:** `SECRET_KEY` defaulted to `"change-me-in-production"`. Anyone who knew the codebase could forge admin tokens if the default wasn't overridden.

**Fix:**
- Changed default to `""` (empty string)
- Added `model_validator` that checks the key at startup
- **Dev mode** (`ENVIRONMENT=local/test`): warns and uses a fallback key
- **Staging/Production**: raises `ValueError` and **refuses to start** if key is empty, <32 chars, or a known-bad value
- Updated `backend/.env.example` with documentation and a random key generation command

**Files:** `backend/app/core/config.py`, `backend/.env.example`

### 0.2 — Rate Limiting on Auth Endpoints

**Problem:** Docstrings on register/login/refresh claimed rate limits (3/min, 10/min), but the `@limiter.limit(...)` decorators were never applied. Brute-force attacks worked freely.

**Fix:**
- Extracted shared `Limiter` instance into `backend/app/core/limiter.py` so both `main.py` and endpoint files share the same limiter
- Added `@limiter.limit("3/minute")` to register
- Added `@limiter.limit("10/minute")` to login and refresh
- Removed dead `_get_limiter()` helper that was never called

**Files:** `backend/app/core/limiter.py` (new), `backend/app/main.py`, `backend/app/api/v1/endpoints/auth.py`

### 0.3 — Authentication on All Endpoints

**Problem:** Memory, orchestration, learning, and knowledge-graph endpoints had **no authentication** — any unauthenticated user could read/write memories, submit tasks, modify the knowledge graph, and record feedback.

**Fix:** Added `Depends(get_current_user)` to **25 endpoints** across 4 files:

| File | Endpoints Protected |
|------|-------------------|
| `memory.py` | 5 (store, get, delete, search, stats) |
| `orchestration.py` | 6 (submit, status, result, cancel, stats, health) |
| `learning.py` | 4 (feedback, experiences, analytics, stats) |
| `knowledge_graph/endpoints.py` | 10 (entities CRUD, relationships CRUD, neighbors, traverse, shortest-path, enrich) |

### 0.4 — Token Blacklist Hash Inconsistency

**Problem:** Three places hashed tokens differently for the blacklist:
- **Auth check** (`dependencies/auth.py`): hashed the **full raw token** ✅
- **Logout** (`endpoints/auth.py`): hashed `user_id:exp` ❌
- **/me endpoint** (`endpoints/auth.py`): hashed `user_id:exp` ❌

The logout stored hashes that the auth check could never match — **revoked tokens kept working forever**.

**Fix:**
- Logout now extracts the raw token from the `Authorization` header and hashes the full token (same as auth check)
- `/me` endpoint removed its duplicate blacklist check (already handled by `get_current_user`)
- Changed auth dependency from **fail-open** (silently allowed revoked tokens on DB errors) to **fail-closed** (rejects the request)

**Files:** `backend/app/dependencies/auth.py`, `backend/app/api/v1/endpoints/auth.py`

### 0.5 — Permanent Account Lockout → Timed Lockout

**Problem:** After 5 failed login attempts, `user.is_active = False` permanently disabled the account. No unlock mechanism existed. The `locked_until` column in the database was never used.

**Fix:**
- After 5 failures: sets `locked_until = now + 15 minutes` instead of `is_active = False`
- Before each login: checks if `locked_until` is in the future → returns time remaining in minutes
- Expired lockouts auto-clear on next login attempt
- Successful login resets `locked_until` and `failed_login_attempts`
- Added missing `commit()` after successful login (state was being lost)

**Files:** `backend/app/services/auth.py`

### 0.6 — Startup Failure Swallowing

**Problem:** Every startup component was wrapped in `try/except Exception` that logged a warning and continued. The `/health` endpoint returned `{"status": "healthy"}` unconditionally — even if database, Redis, agents, and tools all failed.

**Fix:**
- Replaced nested try/except pyramid with a `_record()` helper that tracks **per-component health**
- All component statuses stored in `app.state.startup_health`
- `/health` endpoint now returns `"healthy"` vs `"degraded"` with per-component breakdown and counts
- Returns `"starting"` if called before startup completes

**Now `GET /health` returns:**
```json
{
  "status": "degraded",
  "healthy_components": 8,
  "total_components": 10,
  "components": {
    "tool:wazuh": {"ok": false, "detail": "Connection refused"},
    "rag:qdrant": {"ok": true, "detail": ""}
  }
}
```

**Files:** `backend/app/main.py`

### 0.7 — `cancel_task` Now Actually Cancels

**Problem:** `cancel_task()` added the task ID to a `_cancelled` set and decremented a counter — but **never stopped the running orchestration**. Cancel was a placebo.

**Fix:**
- `submit_task()` now executes orchestration in a background `asyncio.create_task()`
- Running tasks tracked in `_running_tasks: Dict[UUID, asyncio.Task]`
- `cancel_task()` calls `.cancel()` on the running task
- The background task catches `CancelledError` and returns a proper result with `status=CANCELLED`
- Added `_build_cancelled_result()` helper

**Files:** `backend/app/orchestrator/manager/orchestrator.py`

### 0.8 — Singleton Race Conditions

**Problem:** Orchestrator `__new__` had a double-checked locking bug (two threads could both see `None` and create instances). AgentRegistry `get_instance()` had **no lock at all**. Old `dependencies.py` file conflicted with `dependencies/` package.

**Fix:**
- Removed broken `__new__` override from Orchestrator (the `get_instance()` classmethod already handles singleton creation correctly)
- Added double-checked locking with `threading.Lock` to `AgentRegistry.get_instance()`
- Deleted the dead root `backend/app/dependencies.py` — all 31 import sites already used the `dependencies/` package

**Files:** `backend/app/orchestrator/manager/orchestrator.py`, `backend/app/agents/registry/registry.py`, `backend/app/dependencies.py` (deleted)

### 0.9 — `is_superuser` Verified from Database

**Problem:** `is_superuser: True` was baked into JWT tokens at login time. If an admin was demoted, the old token still granted superuser privileges for up to 30 minutes.

**Fix:** In `get_current_user()`, after decoding the JWT and checking the blacklist, the code now:
1. Fetches the user from the database
2. Overwrites `is_superuser` with the real DB value
3. Rejects the request with 401 if the user was deleted
4. Fails closed if the database is unreachable

**Files:** `backend/app/dependencies/auth.py`

### 0.10 — Bounded Task Dictionaries

**Problem:** `_tasks` and `_results` dictionaries grew without limit — a memory leak in production.

**Fix:** Changed from `Dict` to `OrderedDict` with `_MAX_TRACKED = 10,000`. Added `_evict_oldest()` that removes the oldest completed/cancelled entries when the limit is exceeded. Called after every task completion.

**Files:** `backend/app/orchestrator/manager/orchestrator.py`

### 0.11 — Standardized Env Variable Names

**Problem:** Two naming conventions fought across the project:
- Docker Compose: `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `SECRET_KEY`
- Scripts: `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `JWT_SECRET`, `JWT_ALGORITHM`

The scripts always reported missing variables because they checked for the wrong names.

**Fix:** Updated all scripts and the Makefile to use the Docker Compose convention (`POSTGRES_*`, `SECRET_KEY`). Removed duplicate `JWT_SECRET`/`JWT_ALGORITHM` from all 7 env files (the backend only reads `SECRET_KEY`/`ALGORITHM`).

**Files:** `scripts/verify-env.sh`, `scripts/start.sh`, `scripts/migrate.sh`, `scripts/health-check.sh`, `scripts/backup-all.sh`, `Makefile`, `.env.example`, `.env.docker`, `.env.lab`, `.env.staging`, `.env.production`, `infra/compose/.env.lab`, `infra/compose/.env.staging`, `infra/monitoring/.env.production`

### 0.12 — ErrorBoundary in Root Layout

**Problem:** No error boundary at the app level. Any runtime error on any page caused a white-screen crash for the entire app.

**Fix:** Added the existing `ErrorBoundary` component (which was in the codebase but never used) as a wrapper around `<main>` in the root layout. It now shows "Something went wrong" with a retry button instead of crashing silently.

**Files:** `frontend/app/layout.tsx`

### 0.13 — Auth Guards on Protected Pages

**Problem:** Navigating to `/dashboard`, `/alerts`, etc. while logged out showed a forever-spinning page with no useful feedback — no redirect to login.

**Fix:**
- Created `frontend/components/AuthGuard.tsx` — checks `api.getToken()` on mount, redirects to `/login` if missing, shows spinner while checking
- Created `frontend/app/(protected)/layout.tsx` — route group layout wrapping all protected pages
- Moved all 20 protected page directories into the `(protected)` group

**Routing structure:**
- `/`, `/login` → **public** (no auth required)
- Everything else → **protected** (redirects to `/login`)

**Files:** `frontend/components/AuthGuard.tsx` (new), `frontend/app/(protected)/layout.tsx` (new), 20 page directories moved

### 0.14 — `zod` Added to Package.json

**Problem:** `frontend/lib/validation.ts` imported from `zod`, but it wasn't in `package.json`. The build would fail the moment any page imported the validation module.

**Fix:** Added `"zod": "^3.22.4"` to `dependencies`.

**Files:** `frontend/package.json`

### 0.15 — Orchestrator Double-Init (Covered by 0.8)

Already resolved by removing the `__new__` override — the `_initialized` check in `__init__` now works correctly.

---

## Files Changed (Summary)

| Category | Count | Key Files |
|----------|-------|-----------|
| **Backend Python** | 12 files | config.py, main.py, auth.py, memory.py, orchestration.py, learning.py, dependencies/auth.py, services/auth.py, orchestrator/manager/orchestrator.py, agents/registry/registry.py, knowledge_graph/endpoints.py, core/limiter.py (new) |
| **Deleted** | 1 file | backend/app/dependencies.py |
| **Frontend** | 4 files | layout.tsx, package.json, AuthGuard.tsx (new), (protected)/layout.tsx (new), 20 pages moved |
| **Scripts** | 6 files | verify-env.sh, start.sh, migrate.sh, health-check.sh, backup-all.sh, Makefile |
| **Configuration** | 7 files | .env.example, .env.docker, .env.lab, .env.staging, .env.production, infra/compose/.env.*, infra/monitoring/.env.production |

---

## Ready for Phase 1

With Phase 0 complete, the platform is now:
- ✅ No hardcoded secrets — refuses to start in production with weak keys
- ✅ Rate limited — brute-force attacks blocked
- ✅ All endpoints authenticated — no unauthenticated access to data
- ✅ Revoked tokens stay revoked — blacklist hashing is consistent
- ✅ Account lockout is timed — auto-unlocks after 15 min
- ✅ Startup status is honest — reports degraded components
- ✅ Cancellation works — `cancel_task` actually stops work
- ✅ Singletons are thread-safe — no race conditions under concurrent load
- ✅ Superuser status is real-time — demotions take effect immediately
- ✅ Memory-bounded — no OOM from unbounded dictionaries
- ✅ Auth guards everywhere — frontend redirects to login
- ✅ Error handling — white-screen crashes prevented
- ✅ Environment variables consistent — no mismatched names
- ✅ Dependencies complete — `zod` installed
