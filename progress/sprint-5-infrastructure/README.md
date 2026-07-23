# Sprint 5 — Infrastructure (🟠 Items 19-20, 24-26)

> **Completed:** 2026-07-13
> **Covers:** TODO Items 19, 20, 24, 25, 26

---

## 🔧 Item 19 — Enable Qdrant Vector Search & Wire RAG

**Status:** The RAG code was already production-ready (SentenceTransformer, Qdrant client, hybrid search, ranking engine) — just needed to be wired in.

**Changes:**
| File | Change |
|------|--------|
| `backend/app/core/config.py` | `QDRANT_ENABLED` default changed from `False` → `True` |
| `backend/app/main.py` | Added RAG initialization block in startup event: loads SentenceTransformer provider, pre-warms Qdrant connection |

**Startup flow when QDRANT_ENABLED=True:**
1. Loads embedding provider (`BAAI/bge-small-en-v1.5` via SentenceTransformers)
2. Health-checks the provider
3. Creates QdrantBackend and verifies connection
4. All failures are caught and logged as warnings — non-fatal

---

## 🔧 Item 20 — Persistent Knowledge Graph Backend

**File:** `backend/app/knowledge_graph/base/store.py`

**Added persistence layer to GraphStore:**

| Method | Purpose |
|--------|---------|
| `save_to_disk(path?)` | Serializes all nodes + relationships to JSON checkpoint file |
| `load_from_disk(path?)` | Deserializes and merges into store |
| `_default_persist_path()` | `data/knowledge_graph_checkpoint.json` |

**Features:**
- Uses atomic write (temp file → rename) to prevent corruption
- Pydantic `model_dump(mode="json")` for clean serialization
- UUIDs serialized as strings
- Default path respects `GHOSTFORGE_DATA_DIR` env var

**Wired in `init_graph_components()`** — loads checkpoint on startup automatically.

---

## 🔧 Item 24 — Verify Docker Compose

**File:** `docker-compose.yml`

**Issues found and fixed:**

| Issue | Fix |
|-------|-----|
| Qdrant had `condition: service_started` (no health check) | Added `healthcheck` block with curl + changed to `service_healthy` |
| Env var `JWT_SECRET` didn't match config `SECRET_KEY` | Changed to `SECRET_KEY: ${SECRET_KEY:-...}` |
| Env var `JWT_ALGORITHM` didn't match config `ALGORITHM` | Changed to `ALGORITHM: ${ALGORITHM:-HS256}` |

**Service matrix verified:**
| Service | Image | Health Check | Dependencies |
|---------|-------|-------------|--------------|
| postgres | postgres:15-alpine | pg_isready | — |
| redis | redis:7-alpine | redis-cli ping | — |
| qdrant | qdrant/qdrant:latest | curl /health | — |
| backend | ./backend/Dockerfile | — | postgres, redis, qdrant |
| frontend | ./frontend/Dockerfile | — | backend |

---

## 🔧 Item 25 — CI/CD Workflow Verification

**6 workflow files audited:**

| Workflow | Issues Found | Fixes |
|----------|-------------|-------|
| `ci-backend.yml` | `pip install -e ".[dev]"` would fail (no pyproject.toml/setup.py at root) | Replaced with explicit dependency list |
| `ci-frontend.yml` | `npm run test:coverage --if-present` doesn't match package.json scripts | Changed to `npm test -- --coverage` with fallback |
| `cd-staging.yml` | Backend Docker build context was `.` (root) instead of `./backend` | Fixed to `context: ./backend` |
| `cd-production.yml` | Same context issue for backend build | Fixed in the matrix expression |
| `ci-security.yml` | No issues | ✅ |
| `infrastructure-validation.yml` | No issues | ✅ |

**All workflows checked for:**
- Python version compatibility (3.11, 3.12)
- Node.js version (20)
- Docker build contexts matching actual Dockerfile locations
- npm/package.json script existence
- Action version consistency (checkout@v4, setup-python@v4, etc.)
- Secret references
- Concurrency groups

---

## 🔧 Item 26 — Expand Backend Test Coverage

**New test files:**

| File | Tests | Coverage |
|------|-------|----------|
| `tests/test_red_team.py` | 22 tests across 5 agent classes | RedTeamAgent (6), PhishingSimulationAgent (4), C2Agent (7), PayloadGeneratorAgent (6), PurpleTeamCoordinator (5) |
| `tests/test_mitre.py` | 10 tests | Technique lookup (4), search (3), data integrity (3) |

**Test coverage by domain after additions:**

| Domain | Tests | Status |
|--------|-------|--------|
| Agents (base) | ~20 in test_agents.py | ✅ |
| Agent collaboration | ~10 in test_agents_collaboration.py | ✅ |
| Red team agents | 22 in test_red_team.py | ✅ **NEW** |
| Integration tools | ~30 in test_integrations.py | ✅ |
| Tools + Browser | ~20 combined | ✅ |
| RAG | ~15 in test_rag.py | ✅ |
| Memory | ~10 in test_memory.py | ✅ |
| Orchestrator | ~15 in test_orchestrator.py | ✅ |
| Learning | ~10 in test_learning.py | ✅ |
| MITRE ATT&CK | 10 in test_mitre.py | ✅ **NEW** |
| Integration (E2E) | ~60 across 4 e2e test files | ✅ |

---

## Sprint 5 Summary

| # | Item | Status | Files Touched |
|---|------|--------|---------------|
| 19 | Enable Qdrant + wire RAG | **✅ Done** | 2 |
| 20 | Persistent knowledge graph | **✅ Done** | 2 |
| 24 | Verify Docker Compose | **✅ Done** | 1 |
| 25 | CI/CD workflows — verify & fix | **✅ Done** | 4 |
| 26 | Expand backend test coverage | **✅ Done** | 2 new |

**New files:** 2 (test_red_team.py, test_mitre.py)
**Modified files:** 8
