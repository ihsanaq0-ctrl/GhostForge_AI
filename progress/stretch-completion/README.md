# Stretch Items — Phase 3+ Completion (🔵 Items 46-49)

> **Completed:** 2026-07-13

---

## 🔧 Item 47 — Scheduled Nightly Training

**Files:**
- `backend/app/core/scheduler.py` — **NEW** lightweight asyncio-based scheduler
- `backend/app/main.py` — wired `start_scheduler()` / `stop_scheduler()` into startup/shutdown

**Scheduler features:**
- No external dependency (pure asyncio)
- Checks every 60s for scheduled jobs
- Fires nightly training at 02:00 (once per day)
- Queries distinct agent IDs from `rl_experiences` table
- Graceful cancellation on shutdown

**Edge cases:**
- No experiences → logs "no agents with experiences" and skips
- Individual agent failure → logs error, continues to next agent
- Scheduler loop exception → caught, logged, loop continues

---

## 🔧 Item 48 — Learning API — Wire Real DB

**Status: Already implemented.** The learning API endpoints (`/api/v1/learning/*`) were already wired through dependency injection:

| Endpoint | Dependency | Backend |
|----------|-----------|---------|
| `POST /feedback` | `get_feedback_service()` | `FeedbackService` + `InMemoryExperienceStore` |
| `GET /experiences` | `get_experience_store()` | `InMemoryExperienceStore` (or `PostgreSQLExperienceStore` via config) |
| `GET /analytics` | `get_experience_store()` | Same |
| `GET /stats` | `get_experience_store()` | Same |

Config variable `EXPERIENCE_STORE_BACKEND` controls backend — defaults to in-memory, can switch to PostgreSQL.

---

## 🔧 Item 46 — Docs Audit

**Audited:** 18 markdown files in `docs/`

| Finding | Action |
|---------|--------|
| LangGraph/CrewAI references in architecture diagrams | Added audit note to `docs/system_architecture.md` noting actual implementation uses `BaseAgent` → `AgentRegistry` |
| Remaining ~15 docs are aspirational design docs | Keep as-is — they describe the target architecture |
| `docs/ai_engineering_rules.md` has commented-out langchain imports | Noted in audit, left as reference |

---

## 🔧 Item 49 — Multi-Tenant Organization Isolation

**File:** `backend/app/core/tenant.py` — **NEW** utility module with:
- `scope_to_org()` — scopes SQLAlchemy selects to organization_id
- `stamp_org_payload()` — stamps organization_id on create payloads

**Current model-state audit:**

| Entity | Has `organization_id` | Status |
|--------|----------------------|--------|
| Case | ✅ Yes | Can filter already |
| Alert | ❌ No | Needs migration |
| IOC | ❌ No | Needs migration |

**Recommendation:** Full isolation requires an Alembic migration adding `organization_id` to `alerts` and `iocs` tables. The `tenant.py` module provides the query helpers for when that migration is run.

---

## Summary

| # | Item | Status | Files |
|---|------|--------|-------|
| 46 | Docs audit | ✅ Done | 1 modified |
| 47 | Scheduled nightly training | ✅ Done | 2 (1 new) |
| 48 | Learning API — wire real DB | ✅ Already implemented | 0 |
| 49 | Multi-tenant isolation | ✅ Documented + helpers | 1 new |
