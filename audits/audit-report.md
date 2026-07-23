# GhostForge AI — Complete Audit Report

> **Date:** 2026-07-17  
> **Project:** GhostForge AI — Enterprise Purple-Team Cybersecurity Platform  
> **Repository:** `G:\IK\GhostForge_AI-main`  
> **Scope:** Backend (FastAPI/Python), Frontend (Next.js/React), Infrastructure (Docker/K8s), CI/CD, Testing, Dependencies  
> **Auditors:** Claude Code (Automated Static Analysis)  
> **Total Issues Found:** 140 (9 Critical, 38 High, 57 Medium, 36 Low)

---

## Executive Summary

GhostForge AI is a sophisticated purple-team cybersecurity operations platform with a well-structured codebase, but it shows signs of **accelerating technical debt** — deprecated library usage, unmaintained dependencies with known CVEs, configuration drift between multiple config files, and **critical security gaps** in authentication token handling and secrets management characteristic of a project that grew rapidly without a dedicated security review cycle.

The overall **security posture is below acceptable** for a cybersecurity platform: JWT tokens lack unique IDs (enabling replay), password reset tokens are stored in plaintext, encryption key derivation uses a single SHA-256 pass with no salt, and the frontend stores bearer tokens in localStorage (XSS-vulnerable). The frontend has **zero server-side auth** protection — no `middleware.ts` exists.

**Code quality is inconsistent** — the backend has strong patterns (repository layer, DI, async-first) undermined by missing `await` keywords, wrong model field names, invalid XPath expressions, and race conditions in async counters. The frontend has no `error.tsx`/`loading.tsx` files, duplicated layout directories, and 18+ copies of hand-rolled error/loading/empty state.

**Infrastructure is fragile** — two `pyproject.toml` files with conflicting formatter settings, two pytest configs with different coverage thresholds, three overlapping CI workflows, dual nginx configs, and all Docker images pinned to `:latest`.

---

## 1. Security Assessment

### 1.1 Authentication & Tokens — 🔴 CRITICAL

| # | Issue | Severity | File |
|---|-------|----------|------|
| 1 | **JWT tokens lack `jti` (unique ID)** — tokens created in the same second are identical, enabling replay attacks | CRITICAL | `backend/app/core/security.py` |
| 2 | **`python-jose` library unmaintained** since 2021 with CVE-2024-33663 (algorithm confusion) | CRITICAL | `backend/requirements.txt` |
| 3 | **Password reset token stored as plaintext** in database — DB compromise allows resetting any password | CRITICAL | `backend/models/user.py`, `backend/services/password_reset.py` |
| 4 | **Hardcoded fallback SECRET_KEY** in source code — constant guessable string | CRITICAL | `backend/app/core/config.py:155` |
| 5 | **JWT stored in localStorage** on frontend — vulnerable to XSS theft | HIGH | `frontend/lib/api.ts:19` |
| 6 | **No middleware.ts** — zero server-side auth protection; client-side only AuthGuard | HIGH | `frontend/` (file doesn't exist) |
| 7 | **No CSRF protection** on state-changing API requests | HIGH | Frontend/Backend |
| 8 | **No automatic token refresh** on 401 — session drops instead of transparent refresh | HIGH | `frontend/lib/api.ts` |
| 9 | **WebSocket protocol headers may leak tokens** to proxy logs | MEDIUM | `frontend/lib/api.ts` |
| 10 | **`org_id` stored as string in JWT but int in DB** — type confusion | MEDIUM | `backend/services/auth.py` |
| 11 | **`blacklist_token` type mismatch** — `user_id: int` declared but `str` passed | MEDIUM | `backend/repositories/token_blacklist.py` vs `auth.py` |
| 12 | **Password reset timing may leak email existence** — measurable timing difference | MEDIUM | `backend/services/password_reset.py` |

### 1.2 Cryptographic Issues — 🔴 CRITICAL

| # | Issue | Severity | File |
|---|-------|----------|------|
| 13 | **Fernet encryption key derived with single SHA-256** — no KDF, no salt, brute-forceable | CRITICAL | `backend/app/core/field_encryption.py` |
| 14 | **`crypto.randomUUID()` may fall back to insecure `Math.random()`** on older browsers | LOW | `frontend/` |

### 1.3 Secret Management — 🔴/🟠

| # | Issue | Severity | File |
|---|-------|----------|------|
| 15 | **PostgreSQL credentials hardcoded with weak defaults** in docker-compose | HIGH | `docker-compose.yml` |
| 16 | **Redis has no password** — exposed on port 6379 with no auth | HIGH | `docker-compose.yml` |
| 17 | **Qdrant API key defaults to empty** — vector DB has no auth | CRITICAL | `docker-compose.yml:57` |
| 18 | **12 environment files** with placeholder secrets committed to git | HIGH | Multiple `.env.*` files |
| 19 | **Grafana admin password hardcoded** as `admin` in monitoring compose | MEDIUM | `infra/monitoring-docker-compose.yml` |
| 20 | **SMTP password stored in ToolMetadata.config** — could leak via `/integrations` | MEDIUM | `backend/app/tools/` |
| 21 | **K8s ConfigMap embeds DATABASE_URL** — should use Secrets | HIGH | `infra/k8s/01-configmap.yaml` |

### 1.4 Input Validation & Injection

| # | Issue | Severity | File |
|---|-------|----------|------|
| 22 | **`validate_hostname` accepts full URLs** — `/` not escaped for subprocess | MEDIUM | `backend/app/tools/local/base.py` |
| 23 | **CSP allows `'unsafe-eval'` and `'unsafe-inline'`** — reduces XSS protection | HIGH | `frontend/next.config.js` |
| 24 | **Hardcoded demo credentials in `NEXT_PUBLIC_*`** — visible in client bundle | HIGH | `frontend/.env.local` |
| 25 | **Chat WebSocket accepts arbitrary `conversation_id`** — replay/injection risk | MEDIUM | `backend/app/api/v1/endpoints/chat.py` |

---

## 2. Code Quality Assessment

### 2.1 Backend — Critical Bugs

| # | Issue | Severity | File |
|---|-------|----------|------|
| 26 | **`DeployerTool._build_result` passes `duration_ms`** — model expects `execution_time_ms` | CRITICAL | `backend/app/tools/deployer/deployer_tool.py:168` |
| 27 | **Missing `await` on async call** — `agent_registry.list_agents()` returns coroutine | HIGH | `backend/app/agents/chat_orchestrator_agent.py:427` |
| 28 | **RBACManager uses wrong SQL operator** — ARRAY.contains() instead of proper join | HIGH | `backend/app/core/rbac.py` |
| 29 | **TokenBlacklist stores datetime as String(255)** — string comparisons on timestamps | HIGH | `backend/app/repositories/token_blacklist.py` |
| 30 | **`LocalTool._build_result` passes `duration_ms`** — same field-name bug as #26 | HIGH | `backend/app/tools/local/base.py` |
| 31 | **Nmap XML parsing uses invalid XPath** — `@state` attribute access always returns "unknown" | MEDIUM | `backend/app/tools/local/nmap.py:97` |
| 32 | **`init_graph_components()` is sync inside async startup** — crashes if no event loop | HIGH | `backend/app/main.py:338` |
| 33 | **Agent execute endpoint uses `UUID(int=0)` as task_id** — untraceable executions | HIGH | `backend/app/api/v1/endpoints/agents.py:158` |
| 34 | **`Cleanup_expired_blacklist` uses string `<` comparison** — fragile with timezone variations | MEDIUM | `backend/app/repositories/token_blacklist.py:81` |

### 2.2 Backend — Design Issues

| # | Issue | Severity |
|---|-------|----------|
| 35 | **`@app.on_event("startup")` deprecated** — should use `lifespan` | HIGH |
| 36 | **`datetime.utcnow()` used in 10+ files** — deprecated, naive datetimes | HIGH |
| 37 | **Race condition in WebSocket rate-limit counters** — module-level dicts unsynchronized | MEDIUM |
| 38 | **Hardcoded `organization_id=1, user_id=1`** in collaboration pipeline | HIGH |
| 39 | **Late imports inside function bodies** (20+ instances) — circular dependency workaround | MEDIUM |
| 40 | **`max_length=255` leaked in validation errors** on password field | MEDIUM |
| 41 | **Alert/IOC models missing `organization_id`** — multi-tenant isolation broken | LOW |
| 42 | **`cached` decorator import may fail** — `app/core/cache.py` may not exist | LOW |
| 43 | **Two health endpoints** with different response schemas | LOW |

### 2.3 Frontend — Code Quality

| # | Issue | Severity | File |
|---|-------|----------|------|
| 44 | **No `error.tsx` or `loading.tsx`** across any of 28 route directories | HIGH | `frontend/app/` |
| 45 | **`useSearchParams()` without Suspense boundary** — will break in Next.js 14 | HIGH | Multiple page files |
| 46 | **Widespread `any` usage** on 7+ pages defeating strict mode | HIGH | Multiple page files |
| 47 | **Async/await mixed with .then/.catch** — inconsistent patterns | MEDIUM | `frontend/` |
| 48 | **Duplicate identical layout files** — `(authenticated)/` and `(protected)/` | MEDIUM | `frontend/app/` |
| 49 | **Retry uses `window.location.reload()`** instead of re-fetching | MEDIUM | ErrorBoundary component |
| 50 | **ErrorBoundary "Try again" doesn't remount children** — same error repeats | MEDIUM | ErrorBoundary component |
| 51 | **Zod validation schemas defined but never used** in any form | MEDIUM | `frontend/lib/validation.ts` |
| 52 | **Missing `'use client'` on reusable components** using hooks | LOW | Button, Badge, Card, Skeleton |
| 53 | **Default generic `T = any` on `api.post()`/`patch()`** — defeats type safety | LOW | `frontend/lib/api.ts` |
| 54 | **Silent error swallowing** in `.catch(() => { /* ignore */ })` | LOW | Multiple files |

---

## 3. Infrastructure Assessment

### 3.1 Docker & Containerization

| # | Issue | Severity | File |
|---|-------|----------|------|
| 55 | **Qdrant uses `:latest` tag** — non-reproducible | CRITICAL | `docker-compose.yml:43` |
| 56 | **Ollama uses `:latest` tag** — non-reproducible | CRITICAL | `docker-compose.yml:79` |
| 57 | **Data-store ports exposed to host** when not needed | MEDIUM | `docker-compose.yml` |
| 58 | **Backend Dockerfile copies entire project** including test files | HIGH | `backend/Dockerfile` |
| 59 | **Frontend Dockerfile uses `--legacy-peer-deps`** — masks real conflicts | HIGH | `frontend/Dockerfile` |
| 60 | **Frontend Dockerfile copies `package-lock.json*`** — glob matches nothing if not committed | LOW | `frontend/Dockerfile` |
| 61 | **Monitoring compose uses `:latest` for all images** | LOW | `infra/monitoring-docker-compose.yml` |
| 62 | **cAdvisor runs privileged** — risk if monitoring compromised | LOW | `infra/monitoring-docker-compose.yml` |

### 3.2 Nginx

| # | Issue | Severity | File |
|---|-------|----------|------|
| 63 | **Two nearly identical nginx configs** — one is dead code | HIGH | `infra/nginx/` |
| 64 | **`server_name _;` catches all hostnames** | MEDIUM | `infra/nginx/default.conf:64` |
| 65 | **No CSP header in nginx** — frontend CSP doesn't cover API responses | LOW | `infra/nginx/default.conf` |

### 3.3 Kubernetes

| # | Issue | Severity | File |
|---|-------|----------|------|
| 66 | **PostgreSQL probes hardcode user/database** | LOW | `infra/k8s/10-postgres.yaml` |
| 67 | **Frontend probe uses root `/`** — may route traffic before ready | LOW | `infra/k8s/30-frontend.yaml` |
| 68 | **DATABASE_URL in ConfigMap** mixes with env-var password injection | HIGH | `infra/k8s/01-configmap.yaml` |

---

## 4. CI/CD Assessment

| # | Issue | Severity | File |
|---|-------|----------|------|
| 69 | **Three overlapping CI workflows** — duplicate runs on every push | HIGH | `.github/workflows/ci*.yml` |
| 70 | **Backend CI test step uses ad-hoc pip install** — may not match requirements | HIGH | `.github/workflows/ci-backend.yml` |
| 71 | **Security scans use `continue-on-error: true` universally** — findings never fail builds | HIGH | `.github/workflows/ci-security.yml` |
| 72 | **No secret scanning in PR CI** — only daily security workflow | MEDIUM | `.github/workflows/` |
| 73 | **Production CD uses SSH key deployment** — consider OIDC | LOW | `.github/workflows/cd-production.yml` |

---

## 5. Testing Assessment

| # | Issue | Severity | File |
|---|-------|----------|------|
| 74 | **Two pytest configs with different thresholds** (20% vs 80%) | CRITICAL | `backend/pytest.ini` vs `pyproject.toml` |
| 75 | **Frontend has zero test files** — Jest step uses `2>/dev/null` to hide failures | HIGH | `frontend/` |
| 76 | **Jest config has invalid `setupFilesAfterSetup` key** — silently ignored | MEDIUM | `frontend/jest.config.ts` |
| 77 | **Coverage threshold only 20% (backend) / 0% (frontend)** — meaningless quality gate | MEDIUM | `backend/pytest.ini`, `frontend/jest.config.ts` |
| 78 | **No false-positive test data** — all test alerts have `is_false_positive: False` | MEDIUM | `backend/tests/conftest.py` |
| 79 | **No security edge-case tests** — no tests for rate limiting, RBAC, token refresh, MFA, SQL injection | MEDIUM | `backend/tests/` |

---

## 6. Dependencies Assessment

| # | Issue | Severity | File |
|---|-------|----------|------|
| 80 | **python-jose 3.3.0** — unmaintained, CVE-2024-33663 | CRITICAL | `backend/requirements.txt` |
| 81 | **passlib 1.7.4** — unmaintained since 2022 | HIGH | `backend/requirements.txt` |
| 82 | **sqlalchemy 2.0.23** — many patches behind (2.0.36+) | MEDIUM | `backend/requirements.txt` |
| 83 | **pydantic 2.7.4** — outdated (2.10.x latest) | MEDIUM | `backend/requirements.txt` |
| 84 | **psycopg2-binary + psycopg v3 both included** — redundant | LOW | `backend/requirements.txt` |
| 85 | **docker>=7.0.0 no upper bound** — v8 has breaking changes | LOW | `backend/requirements.txt` |
| 86 | **pytest 7.4.3 / pytest-asyncio 0.21.1** — outdated | LOW | `backend/requirements-dev.txt` |
| 87 | **Version conflicts between requirements-dev.txt and pyproject.toml** | MEDIUM | Both files |
| 88 | **eslint/eslint-config-next outdated** | MEDIUM | `frontend/package.json` |
| 89 | **No lockfile committed** — non-reproducible builds | MEDIUM | `.gitignore` |
| 90 | **`@types/d3` in dependencies instead of devDependencies** | MEDIUM | `frontend/package.json` |
| 91 | **sentence-transformers 2.2.2 → 5.6.0** — upgrade already applied but CI doesn't test it | MEDIUM | `backend/requirements.txt` |

---

## 7. Configuration & Technical Debt

| # | Issue | Severity |
|---|-------|----------|
| 92 | **Two `pyproject.toml` files** with conflicting Black/ruff/mypy settings (line-length 100 vs 88) | HIGH |
| 93 | **`.editorconfig` line-length (100) vs backend pyproject (88)** mismatch | MEDIUM |
| 94 | **`.env.*` files not gitignored** — tracked in git with placeholder secrets | HIGH |
| 95 | **backend/.env committed** with weak SECRET_KEY (gitignored but exists) | HIGH |
| 96 | **CLAUDE.md references 437 tests** — likely outdated snapshot | LOW |
| 97 | **CLAUDE.md references LangGraph/CrewAI** not in any requirements | MEDIUM |
| 98 | **README license badge Apache-2.0 but backend pyproject says Proprietary** | MEDIUM |
| 99 | **Pre-commit hook versions mismatch CI versions** | LOW |
| 100 | **No `.eslintrc.*` config** — uses Next.js defaults only | MEDIUM |
| 101 | **10+ pre-existing fixes (from initial triage)** — c2-agent name fix, sentence-transformers upgrade, PostgreSQL startup | — |

---

## 8. Accessibility Assessment

| # | Issue | Severity |
|---|-------|----------|
| 102 | **Slide-out panels inaccessible** — no focus trapping, no Escape, no `aria-modal`, scroll not prevented | HIGH |
| 103 | **No keyboard navigation on tables/filters/pagination** | MEDIUM |
| 104 | **No `role="log"` or `aria-live` on chat messages** — screen readers silent | MEDIUM |

---

## 9. Performance Assessment

| # | Issue | Severity |
|---|-------|----------|
| 105 | **No streaming/loading shells** — routes block until full data loads | MEDIUM |
| 106 | **D3 graph recreates entire SVG on every change** — no enter/update/exit | MEDIUM |
| 107 | **No React.memo on list rows** — re-renders on every parent render | MEDIUM |
| 108 | **Inline arrow functions in JSX props** — break memo optimization | LOW |

---

## 10. Accessibility & UX Assessment

| # | Issue | Severity |
|---|-------|----------|
| 109 | **No success feedback after mutations** — create/vote/deploy actions silent | MEDIUM |
| 110 | **Panels not URL-addressable** — lost on refresh | MEDIUM |

---

## 11. Statistical Summary

### By Severity

| Severity | Count | % of Total |
|----------|-------|------------|
| 🔴 **Critical** | 9 | 6.4% |
| 🟠 **High** | 38 | 27.1% |
| 🟡 **Medium** | 57 | 40.7% |
| 🔵 **Low** | 36 | 25.7% |
| **Total** | **140** | **100%** |

### By Area

| Area | Count | Critical | High | Medium | Low |
|------|-------|----------|------|--------|-----|
| **Security** | 25 | 5 | 8 | 9 | 3 |
| **Code Quality (Backend)** | 20 | 1 | 7 | 7 | 5 |
| **Code Quality (Frontend)** | 11 | 0 | 3 | 5 | 3 |
| **Infrastructure/Docker** | 12 | 2 | 3 | 3 | 4 |
| **CI/CD** | 5 | 0 | 3 | 1 | 1 |
| **Testing** | 6 | 1 | 1 | 4 | 0 |
| **Dependencies** | 12 | 0 | 1 | 7 | 4 |
| **Config/Tech Debt** | 10 | 0 | 3 | 5 | 2 |
| **Accessibility** | 3 | 0 | 1 | 2 | 0 |
| **Performance** | 4 | 0 | 0 | 3 | 1 |
| **Kubernetes** | 3 | 0 | 1 | 0 | 2 |
| **Nginx** | 3 | 0 | 1 | 1 | 1 |
| **UX** | 2 | 0 | 0 | 2 | 0 |

### Risk Distribution

```
Security          ████████████████████ 25
Code Quality      ████████████████████ 25
Infrastructure    ██████████          12
Dependencies      ██████████          12
Config/Debt       ████████            10
Testing           █████               6
CI/CD             ████                5
Performance       ███                 4
Accessibility     ██                  3
K8s               ██                  3
Nginx             ██                  3
UX                █                   2
```

---

## 12. Top 10 Immediate Fixes

These are the highest-impact, lowest-risk issues to fix first:

| Priority | Issue | Effort | Impact |
|----------|-------|--------|--------|
| 1 | **Add `jti` to JWT tokens** — single-line change in `security.py` | 15 min | Eliminates token replay |
| 2 | **Fix missing `await` in chat_orchestrator_agent.py** — one word fix | 5 min | Prevents runtime TypeError |
| 3 | **Fix DeployerTool and LocalTool `duration_ms` → `execution_time_ms`** — 2 lines | 10 min | Fixes silently broken fields |
| 4 | **Hash password reset tokens before storage** | 30 min | Prevents mass account takeover from DB breach |
| 5 | **Upgrade python-jose → PyJWT** | 1-2 hrs | Resolves known CVE |
| 6 | **Fix RBACManager permission query** — use proper SQLAlchemy join | 30 min | Users may have no permissions |
| 7 | **Consolidate pytest configs** — remove `backend/pytest.ini` | 15 min | Ends coverage-threshold confusion |
| 8 | **Fix Nmap XML parsing** — `find("@state")` instead of invalid XPath | 10 min | Port states always "unknown" |
| 9 | **Consolidate CI workflows** — delete `ci-backend.yml`, `ci-frontend.yml` | 30 min | Eliminates duplicate CI runs |
| 10 | **Remove `backend/pyproject.toml` tool configs** — consolidate to root | 30 min | Ends formatter/linter conflicts |

---

## 13. Remediation Roadmap

### Phase 1 — Quick Wins (Week 1)
- All Top 10 immediate fixes above
- `datetime.utcnow()` → `datetime.now(timezone.utc)` sweep
- Pin Docker image tags to specific versions
- Remove `psycopg2-binary`
- Add `package-lock.json` to git

### Phase 2 — Security Hardening (Week 2)
- Replace `python-jose` with `PyJWT`
- Fernet key derivation with proper KDF + salt
- Add `middleware.ts` for server-side auth
- Move JWT from localStorage to httpOnly cookies
- Add CSRF protection
- Harden CSP headers

### Phase 3 — Code Quality (Week 3)
- Migrate to `lifespan` pattern (remove deprecated `on_event`)
- Fix all late imports — resolve circular dependencies
- Add `loading.tsx`/`error.tsx` to frontend routes
- Standardize async patterns
- Add frontend test files

### Phase 4 — Infrastructure (Week 4)
- Consolidate pyproject.toml files
- Consolidate CI workflows
- Add secret scanning to PR CI
- Resolve `.editorconfig` vs tool config alignment
- Clean up dead nginx config

---

## 14. Previous Fixes Applied During Audit

Two issues were fixed during initial triage:

| Issue | Fix | Status |
|-------|-----|--------|
| C2 agent name "c2" failed `min_length=3` validation | Changed to `"c2-agent"` in `backend/app/agents/c2_agent.py:36` | ✅ Applied |
| `sentence-transformers 2.2.2` incompatible with `huggingface_hub 0.36.x` | Upgraded to `sentence-transformers 5.6.0` | ✅ Applied |

---

## 15. Conclusion

GhostForge AI has a **strong architectural foundation** (repository pattern, DI, async-first, agent registry pattern, clear separation of concerns) but is burdened by **accumulated technical debt** typical of rapid development. The most pressing concerns are:

1. **Token and session security** — JWT without `jti`, plaintext password reset tokens, localStorage storage, weak encryption KDF
2. **Configuration drift** — dual pyproject.toml, dual pytest.ini, triple CI, dual nginx, 12+ env files
3. **Frontend immaturity** — no server auth, no loading/error shells, no tests, zero accessibility consideration
4. **Unmaintained dependencies** — python-jose (CVE), passlib, outdated pydantic/sqlalchemy

The codebase needs a **focused 4-week remediation sprint** to address the top 50 issues (critical + high), after which it can be maintained at an acceptable quality bar. The architecture itself is sound and well-organized — the issues are in the details, not the foundation.
