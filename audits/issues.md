# GhostForge AI — All Issues Found

> Generated: 2026-07-17  
> Total: **140 issues** (9 Critical, 38 High, 57 Medium, 36 Low)

---

## 🔴 Critical (9)

### C1 — python-jose has unmaintained CVE (CVE-2024-33663)
- **File:** `backend/requirements.txt` line 14
- **Area:** Dependencies
- **Detail:** `python-jose[cryptography]==3.3.0` is unmaintained since 2021 with known algorithm-confusion vulnerability. Replace with `PyJWT>=2.9.0`.
- **Fix:** Migrate `app/core/security.py` to use `PyJWT` library.

### C2 — JWT tokens have no `jti` (JWT ID) claim
- **File:** `backend/app/core/security.py` lines 63-132
- **Area:** Security
- **Detail:** Neither `create_access_token` nor `create_refresh_token` adds a `jti` (unique token ID). Tokens created in the same second are identical, breaking token revocation granularity and enabling replay attacks.
- **Fix:** Add `jti=str(uuid4())` to every token's payload.

### C3 — Password reset token stored in plaintext
- **File:** `backend/app/models/user.py` line 40, `backend/app/services/password_reset.py` lines 45-48
- **Area:** Security
- **Detail:** `password_reset_token` is stored as plaintext in the database. A database breach allows resetting any user's password.
- **Fix:** Store `hashlib.sha256(token.encode()).hexdigest()` instead of the raw token.

### C4 — Fernet encryption key derived with weak SHA-256 (no KDF, no salt)
- **File:** `backend/app/core/field_encryption.py` lines 19-34
- **Area:** Security
- **Detail:** Single SHA-256 of SECRET_KEY with no salt or KDF. Brute-forceable if SECRET_KEY is weak. Same key always produces same Fernet key.
- **Fix:** Use `hashlib.pbkdf2_hmac` with a random salt stored with ciphertext.

### C5 — `DeployerTool._build_result` passes wrong field name to `ToolExecutionResult`
- **File:** `backend/app/tools/deployer/deployer_tool.py` line 168
- **Area:** Code Quality
- **Detail:** Passes `duration_ms=duration` but the model expects `execution_time_ms`. The field is silently ignored by Pydantic v2, making `execution_time_ms` always `None`.
- **Fix:** Change `duration_ms` → `execution_time_ms`.

### C6 — Dual pytest configurations with conflicting thresholds (20% vs 80%)
- **Files:** `backend/pytest.ini`, `root/pyproject.toml`
- **Area:** Testing
- **Detail:** `backend/pytest.ini` sets `--cov-fail-under=20`, root `pyproject.toml` sets `--cov-fail-under=80`. Different testpaths too. When running from `backend/`, pytest.ini wins; from root, pyproject.toml wins.
- **Fix:** Consolidate to one location. Remove `backend/pytest.ini`.

### C7 — Qdrant and Ollama use `:latest` tag
- **File:** `docker-compose.yml` lines 43, 79
- **Area:** Infrastructure
- **Detail:** `qdrant/qdrant:latest` and `ollama/ollama:latest` cause non-reproducible deployments. Breaking changes can occur silently on fresh pulls.
- **Fix:** Pin to specific versions: `qdrant/qdrant:v1.7.3`, `ollama/ollama:0.4.7`.

### C8 — Qdrant API key empty by default
- **File:** `docker-compose.yml` line 57
- **Area:** Security
- **Detail:** `QDRANT_API_KEY: ${QDRANT_API_KEY:-}` defaults to empty string, meaning no auth on vector database.
- **Fix:** Generate a random default key or require one via `.env`.

### C9 — Hardcoded fallback SECRET_KEY in source code
- **File:** `backend/app/core/config.py` line 155
- **Area:** Security
- **Detail:** When `ENVIRONMENT` is `local`/`development`/`test` and `SECRET_KEY` is weak, the app falls back to `"dev-local-insecure-key-do-not-use-in-production-12345"` — a constant, guessable string hardcoded in source.
- **Fix:** Generate truly random key at runtime or fail hard in all environments.

---

## 🟠 High (38)

### H1 — No Redis authentication
- **File:** `docker-compose.yml` lines 25-40
- **Area:** Infrastructure
- **Detail:** Redis started with no password and exposed on `6379:6379`. Anyone with network access to the port can read/write cached data.
- **Fix:** Add `--requirepass ${REDIS_PASSWORD}` and use a `.env` variable.

### H2 — Hardcoded weak PostgreSQL credentials in compose file
- **File:** `docker-compose.yml` lines 6-8
- **Area:** Security
- **Detail:** `POSTGRES_USER: ghostforge` and `POSTGRES_PASSWORD: ghostforge` with no requirement to override.
- **Fix:** Require credentials from `.env` with no defaults.

### H3 — `passlib[bcrypt]==1.7.4` is unmaintained
- **File:** `backend/requirements.txt` line 13
- **Area:** Dependencies
- **Detail:** Passlib has been unmaintained since 2022. No security patches, no async support.
- **Fix:** Migrate to `bcrypt>=4.1.0` directly or use `argon2-cffi` directly.

### H4 — Two `pyproject.toml` files with conflicting formatter/linter settings
- **Files:** `root/pyproject.toml`, `backend/pyproject.toml`
- **Area:** Code Quality
- **Detail:** Root uses `line-length=100` for Black/ruff, backend uses `line-length=88`. Different mypy strictness. Running `cd backend && ruff check` uses backend's config; running from root uses root's.
- **Fix:** Consolidate tool configs into root `pyproject.toml`. Remove tool configs from `backend/pyproject.toml`.

### H5 — Three duplicate CI workflows
- **Files:** `.github/workflows/ci.yml`, `ci-backend.yml`, `ci-frontend.yml`
- **Area:** CI/CD
- **Detail:** All three workflows overlap substantially. On a push to `develop` modifying both backend and frontend, all three fire — backend lint runs in both `ci.yml` and `ci-backend.yml`.
- **Fix:** Consolidate into one unified `ci.yml`. Delete `ci-backend.yml` and `ci-frontend.yml`.

### H6 — Frontend has no test files found
- **Area:** Testing
- **Detail:** Jest config exists but no test files. CI step uses `2>/dev/null` to hide test failures.
- **Fix:** Set up basic component smoke tests. Remove `2>/dev/null` suppression.

### H7 — `@app.on_event("startup")` is deprecated
- **File:** `backend/app/main.py` lines 151, 388
- **Area:** Code Quality
- **Detail:** FastAPI 0.93+ deprecated `on_event`. Should use `lifespan` context manager pattern.
- **Fix:** Replace with `@asynccontextmanager async def lifespan(app): ...` pattern.

### H8 — `datetime.utcnow()` used inconsistently throughout codebase
- **Files:** Multiple (main.py, agent.py, tool.py, manager.py, etc.)
- **Area:** Code Quality
- **Detail:** Some files use `datetime.now(timezone.utc)` (correct), others use `datetime.utcnow()` (deprecated in Python 3.12). Naive vs aware datetime comparison issues.
- **Fix:** Systematic replace of `datetime.utcnow()` with `datetime.now(timezone.utc)` everywhere.

### H9 — `ChatOrchestratorAgent._handle_list_agents` missing `await`
- **File:** `backend/app/agents/chat_orchestrator_agent.py` line 427
- **Area:** Bug
- **Detail:** `agent_registry.list_agents()` is async but called without `await`. Returns a coroutine instead of the actual list — will `TypeError` at runtime.
- **Fix:** Add `await` — `agents = await agent_registry.list_agents()`.

### H10 — RBACManager query uses wrong SQLAlchemy operator
- **File:** `backend/app/core/rbac.py` lines 43-52
- **Area:** Bug
- **Detail:** `Role.permissions.contains(Permission)` uses ARRAY.contains() which is wrong for a many-to-many relationship. Returns no permissions or incorrect permissions.
- **Fix:** Use proper join through association table.

### H11 — TokenBlacklist stores datetime as String(255)
- **File:** `backend/app/repositories/token_blacklist.py` lines 43-44, `backend/app/models/token_blacklist.py` lines 27-30
- **Area:** Bug
- **Detail:** `expires_at` and `revoked_at` are `String(255)` columns containing ISO strings. SQL comparisons on strings are fragile and `cleanup_expired_blacklist` comparisons may be incorrect.
- **Fix:** Change to `DateTime(timezone=True)` columns.

### H12 — 7+ environment files with placeholder secrets committed to git
- **Files:** `.env.example`, `.env.production`, `.env.staging`, `.env.lab`, `.env.docker`, etc.
- **Area:** Security
- **Detail:** 12 environment config files across the project. `backend/.env` is gitignored but others are tracked. Placeholder secrets create risk of accidental production use.
- **Fix:** Add `.env.*` to `.gitignore`. Keep only `.env.example` as template.

### H13 — `backend/.env` committed with weak SECRET_KEY
- **File:** `backend/.env` line 18
- **Area:** Security
- **Detail:** `SECRET_KEY=dev-local-insecure-key-do-not-use-in-production-12345` — verify `.env` is truly in `.gitignore`.
- **Fix:** Confirmed gitignored, but ensure it's never deployed.

### H14 — JWT token in localStorage (XSS vulnerability)
- **File:** `frontend/lib/api.ts` line 19
- **Area:** Security
- **Detail:** JWT tokens stored in `localStorage` — readable by any JavaScript on the origin. An XSS vulnerability exposes all tokens.
- **Fix:** Use httpOnly cookies for token storage, or bind tokens to origin+session.

### H15 — No `middleware.ts` (server-side auth protection missing)
- **File:** `frontend/middleware.ts` does not exist
- **Area:** Security
- **Detail:** All auth protection is client-side via AuthGuard component. Users see a flash of unauthenticated content before redirect. No server-side route protection.
- **Fix:** Create `frontend/middleware.ts` with Next.js `Middleware` for route protection.

### H16 — No `error.tsx` or `loading.tsx` across 28 route directories
- **Area:** UX/Code Quality
- **Detail:** Zero error boundary shell files. Every page must hand-roll its own error/loading/empty state, leading to duplicated boilerplate (18+ copies).
- **Fix:** Add root `error.tsx`, `loading.tsx` and route-specific where needed.

### H17 — `useSearchParams()` without Suspense boundary
- **File:** `frontend/app/login|register|forgot-password|reset-password/page.tsx`
- **Area:** React/Next.js
- **Detail:** `useSearchParams()` requires a Suspense boundary in Next.js 14+. Will cause build warnings and potential breakage.
- **Fix:** Wrap components using `useSearchParams()` in `<Suspense>`.

### H18 — `DeployerTool._build_result` doesn't call `super()._build_result`
- **File:** `backend/app/tools/deployer/deployer_tool.py` lines 152-171
- **Area:** Code Quality
- **Detail:** Duplicates logic from BaseTool instead of extending it. Missing `decision_id`, `agent_id`, `organization_id` fields.
- **Fix:** Call `super()._build_result(...)` and override only what's needed.

### H19 — `LocalTool._build_result` passes `duration_ms` instead of `execution_time_ms`
- **File:** `backend/app/tools/local/base.py` lines 222-245
- **Area:** Bug
- **Detail:** Same issue as C5 — `duration_ms` passed to `ToolExecutionResult` which expects `execution_time_ms`.
- **Fix:** Change `duration_ms` → `execution_time_ms`.

### H20 — `CollaborationPipeline._run_chain` uses hardcoded `organization_id=1, user_id=1`
- **File:** `backend/app/agents/collaboration/pipeline.py` lines 110-111
- **Area:** Security
- **Detail:** All collaboration tasks attributed to org/user ID 1 regardless of who initiated them.
- **Fix:** Propagate authenticated user's identity through the pipeline context.

### H21 — Slide-out panels inaccessible (alerts, cases, iocs, approvals)
- **Area:** Accessibility
- **Detail:** No focus trapping, no Escape key handler, no `aria-modal`, background scroll not prevented.
- **Fix:** Add focus trapping, keyboard navigation, and ARIA attributes.

### H22 — Widespread `any` usage across 7+ pages
- **Files:** `frontend/app/admin/`, `campaigns/`, `c2/`, `findings/`, `payload/`, `purple/`, `knowledge-graph/page.tsx`
- **Area:** TypeScript
- **Detail:** Large portions of pages use `any` types defeating TypeScript strict mode.
- **Fix:** Add proper interfaces for all data shapes.

### H23 — No `credentials: 'include'` on API fetch calls
- **File:** `frontend/lib/api.ts`
- **Area:** Security
- **Detail:** `credentials` option not set on fetch calls. If httpOnly cookies are used for auth, they won't be sent.
- **Fix:** Add `credentials: 'include'` to all fetch calls.

### H24 — No automatic token refresh on 401 responses
- **File:** `frontend/lib/api.ts`
- **Area:** Code Quality
- **Detail:** API client has no interceptors or logic to refresh expired tokens and retry requests.
- **Fix:** Add response interceptor that catches 401, refreshes token, retries request.

### H25 — Backend Dockerfile copies entire project including tests
- **File:** `backend/Dockerfile` line 39
- **Area:** Infrastructure
- **Detail:** `COPY --chown=appuser:appuser . /app` copies everything. Partially mitigated by `.dockerignore`.
- **Fix:** Use targeted copy: `COPY --from=builder /app/app /app/app`.

### H26 — Frontend Dockerfile uses `--legacy-peer-deps`
- **File:** `frontend/Dockerfile` line 8
- **Area:** Build
- **Detail:** Masks genuine peer dependency conflicts that should be resolved.
- **Fix:** Resolve underlying peer dependency issues and remove flag.

### H27 — Two nearly identical nginx configs in same directory
- **Files:** `infra/nginx/default.conf`, `infra/nginx/nginx.conf`
- **Area:** Infrastructure
- **Detail:** `nginx.conf` is dead code with different SSL settings. Likely to confuse maintainers.
- **Fix:** Remove `infra/nginx/nginx.conf` or document it clearly.

### H28 — `server_name _;` catches all hostnames
- **File:** `infra/nginx/default.conf` line 64
- **Area:** Security
- **Detail:** Catch-all server block means any hostname pointing at the IP gets served.
- **Fix:** Replace with explicit domain names matching ingress config.

### H29 — CI backend test step uses ad-hoc pip install list instead of requirements file
- **File:** `.github/workflows/ci-backend.yml` lines 99-101
- **Area:** CI/CD
- **Detail:** Manually lists packages that may not match `requirements.txt`. Includes `torch` and `sentence-transformers` for every run.
- **Fix:** Use `pip install -r requirements-dev.txt` instead.

### H30 — Security scan steps use `continue-on-error: true` universally
- **File:** `.github/workflows/ci-security.yml`
- **Area:** CI/CD
- **Detail:** No step ever fails, so vulnerabilities are silently ignored. Slack notification never fires.
- **Fix:** Add a summary step that checks for findings and flags critical vulnerabilities.

### H31 — Kubernetes ConfigMap embeds database connection details
- **File:** `infra/k8s/01-configmap.yaml` line 16
- **Area:** Security
- **Detail:** `DATABASE_URL` in ConfigMap mixes with env-var injection for password. Fragile credential handling.
- **Fix:** Construct full DATABASE_URL using a Secret, not a ConfigMap.

### H32 — CSP allows `'unsafe-eval'` and `'unsafe-inline'`
- **File:** `frontend/next.config.js`
- **Area:** Security
- **Detail:** Content Security Policy allows unsafe-eval and unsafe-inline, significantly reducing XSS protection.
- **Fix:** Remove unsafe-* directives; use nonces or hashes for inline scripts.

### H33 — No CSRF protection
- **Area:** Security
- **Detail:** No anti-CSRF tokens, same-site cookie attributes, or origin checking on state-changing requests.
- **Fix:** Add double-submit cookie pattern or `SameSite=Strict` on cookies.

### H34 — No route-level `error.tsx` / `loading.tsx`
- **Area:** React/Next.js
- **Detail:** Zero error boundary or loading shell files across 28 route directories. Each page duplicates loading/error/empty state handling.
- **Fix:** Add root-level `error.tsx` and `loading.tsx`, plus route-specific where beneficial.

### H35 — `init_graph_components()` called synchronously inside async startup
- **File:** `backend/app/main.py` line 338
- **Area:** Bug
- **Detail:** Calls `loop.run_until_complete()` internally. If no event loop is running (e.g. in tests), this crashes.
- **Fix:** Make it async or ensure it runs on the existing loop.

### H36 — Hardcoded demo credentials visible via `NEXT_PUBLIC_*` env vars
- **Area:** Security
- **Detail:** `NEXT_PUBLIC_*` env vars are inlined into the client bundle at build time, exposing demo credentials to all users.
- **Fix:** Remove credentials from NEXT_PUBLIC_ vars; use server-only env vars.

### H37 — Agent `execute()` endpoint uses `UUID(int=0)` as task_id
- **File:** `backend/app/api/v1/endpoints/agents.py` line 158
- **Area:** Code Quality
- **Detail:** Creates AgentExecutionContext with `UUID(int=0)` — a valid but meaningless UUID, making execution untraceable.
- **Fix:** Use `uuid4()` for task IDs.

### H38 — No `.eslintrc.*` config file for frontend
- **Area:** Build/Config
- **Detail:** ESLint configured only via `next lint` defaults with no custom rules. Inconsistent code style enforcement.
- **Fix:** Create `.eslintrc.json` with project-specific rules.

---

## 🟡 Medium (57)

### M1 — `sqlalchemy==2.0.23` outdated
- **File:** `backend/requirements.txt` line 4
- **Detail:** Many patch releases behind (latest 2.0.36+). Bug fixes and security patches available.
- **Fix:** Upgrade to `sqlalchemy>=2.0.36`.

### M2 — `pydantic==2.7.4` outdated
- **File:** `backend/requirements.txt` line 10
- **Detail:** Latest is 2.10.x. CLAUDE.md notes "deprecation warnings from Pydantic 2.x migration".
- **Fix:** Upgrade to `pydantic>=2.10.0` and audit `class Config` patterns.

### M3 — `package-lock.json` gitignored (non-reproducible builds)
- **File:** `.gitignore` line 65
- **Detail:** Lockfile exists on disk but is not committed. Different developers/CI may install different transitive versions.
- **Fix:** Remove `package-lock.json` from `.gitignore` and commit it.

### M4 — `psycopg2-binary` and `psycopg` v3 both included (redundant)
- **File:** `backend/requirements.txt` lines 7-8
- **Detail:** `psycopg2-binary` shouldn't be used in production (bypasses system libpq). Project already uses `psycopg[asyncio]`.
- **Fix:** Remove `psycopg2-binary`.

### M5 — `sentence-transformers==2.2.2` pulls 800MB+ torch dependency
- **File:** `backend/requirements.txt` line 22
- **Detail:** Massive dependency for a simple embedding model. Missing from CI pip install list. Already upgraded to 5.6.0 but should be documented.
- **Fix:** Keep at 5.6.0+ (was already fixed during initial triage).

### M6 — `docker>=7.0.0` has no upper bound
- **File:** `backend/requirements.txt` line 25
- **Detail:** Docker SDK v8 has breaking changes.
- **Fix:** Pin to `docker>=7.0.0,<8.0.0`.

### M7 — `pytest==7.4.3` and `pytest-asyncio==0.21.1` outdated
- **File:** `backend/requirements-dev.txt` lines 4-5
- **Detail:** pytest 8.x is latest; pytest-asyncio 0.21.1 has known issues.
- **Fix:** Upgrade `pytest>=8.3.0`, `pytest-asyncio>=0.24.0`.

### M8 — Version conflicts between requirements-dev.txt and pyproject.toml
- **Files:** `backend/requirements-dev.txt`, `backend/pyproject.toml`
- **Detail:** pyproject.toml has `pytest-asyncio>=0.23.0` but requirements-dev.txt has `==0.21.1`.
- **Fix:** Consolidate to one source of truth (pyproject.toml).

### M9 — `eslint` and `eslint-config-next` versions likely outdated
- **File:** `frontend/package.json` lines 30-31
- **Detail:** `eslint@^8.54.0` and `eslint-config-next@^14.0.0` behind latest.
- **Fix:** Update to latest compatible versions.

### M10 — No lockfile reproducibility (npm)
- **Detail:** Combined with gitignored lockfile, CI uses non-reproducible dependency installs.
- **Fix:** Commit lockfile after resolving (same as M3).

### M11 — Ports exposed to host that don't need to be
- **File:** `docker-compose.yml` lines 11, 28, 46-47, 82-83
- **Detail:** PostgreSQL (5432), Redis (6379), Qdrant (6333/6334), Ollama (11434) all exposed to Docker host.
- **Fix:** In `docker-compose.prod.yml`, explicitly set `ports: []` for data stores.

### M12 — Grafana admin credentials hardcoded in monitoring compose
- **File:** `infra/monitoring-docker-compose.yml` lines 32-33
- **Detail:** `GF_SECURITY_ADMIN_PASSWORD=admin` — well-known default credentials.
- **Fix:** Use environment variables from `.env`.

### M13 — `.env.*` not ignored globally in gitignore
- **File:** `.gitignore`
- **Detail:** `.env.production`, `.env.staging`, `.env.lab` are tracked by git. Real secrets could be committed.
- **Fix:** Add `.env.*` to `.gitignore`.

### M14 — Frontend `jest.config.ts` has invalid `setupFilesAfterSetup` key
- **File:** `frontend/jest.config.ts` line 5
- **Detail:** This property doesn't exist in Jest's config. Silently ignored.
- **Fix:** Remove or use `setupFiles` if needed.

### M15 — Coverage threshold only 20% (pytest.ini) / 0% (jest)
- **Files:** `backend/pytest.ini`, `frontend/jest.config.ts`
- **Detail:** Backend threshold 20% is meaningless as a quality gate. Frontend thresholds all at 0%.
- **Fix:** Raise to match actual coverage (~50% backend, 30% frontend minimums).

### M16 — test_alerts fixture creates all alerts with `is_false_positive: False`
- **File:** `backend/tests/conftest.py`
- **Detail:** No test coverage for false-positive handling logic.
- **Fix:** Add at least one alert with `is_false_positive: True`.

### M17 — LoginRequest password field exposes length via error messages
- **File:** `backend/app/schemas/auth.py` line 27
- **Detail:** `min_length=8, max_length=255` revealed in validation error responses.
- **Fix:** Use custom validation that doesn't expose constraints in error messages.

### M18 — Audit log decorator silently swallows audit failures
- **File:** `backend/app/core/audit.py` lines 74-128
- **Detail:** Errors in audit logging are caught and logged but not surfaced to operators.
- **Fix:** Add a metric counter for audit failures; consider re-raising in development.

### M19 — Redis health check creates new connection instead of using shared pool
- **File:** `backend/app/api/health.py` lines 56-71
- **Detail:** Bypasses the shared connection pool from `core/redis.py`, wasting resources.
- **Fix:** Use `get_redis_client()` instead of `from_url()` directly.

### M20 — `rate_limit_connect` has race condition on global counters
- **File:** `backend/app/api/v1/endpoints/chat.py` lines 45-109
- **Detail:** Plain module-level dicts modified without synchronization in async context.
- **Fix:** Use `asyncio.Lock` or `threading.Lock` around counter mutations.

### M21 — Hardcoded integration names in `_get_integration_tools()`
- **File:** `backend/app/api/v1/endpoints/integrations.py` lines 45-49
- **Detail:** Fragile coupling between startup registration and endpoint lookup.
- **Fix:** Use registry lookup patterns instead of hardcoded names.

### M22 — LocalTool subprocess logs full command including sensitive args
- **File:** `backend/app/tools/local/base.py` line 155
- **Detail:** `logger.info(f"Running: {' '.join(cmd)}")` may expose internal IPs or sensitive parameters in logs.
- **Fix:** Redact or mask sensitive arguments.

### M23 — Collaboration pipeline uses non-typed `agent_lookup: Dict[str, Any]`
- **File:** `backend/app/agents/collaboration/pipeline.py`
- **Detail:** Bypasses type safety. Hardcoded all-zeros UUID for task_id.
- **Fix:** Type the lookup properly and use real UUIDs.

### M24 — Alert ingestion endpoint may fail on extra service-layer fields
- **File:** `backend/app/api/v1/endpoints/alerts.py` line 72
- **Detail:** `AlertIngestResponse(**result)` will raise ValidationError if service returns unexpected fields.
- **Fix:** Use `model_validate(result)` with explicit field mapping.

### M25 — `validate_hostname` accepts URLs as valid hostnames
- **File:** `backend/app/tools/local/base.py` lines 63-65
- **Detail:** Accepts `http://` / `https://` URLs. Forward slash not escaped for subprocess — potential injection vector.
- **Fix:** Validate strictly for hostname patterns only.

### M26 — Nmap XML parsing uses invalid XPath
- **File:** `backend/app/tools/local/nmap.py` line 97
- **Detail:** `port.findtext("state/@state", "unknown")` — `@state` attribute access doesn't work with ElementTree's limited XPath. Always returns "unknown".
- **Fix:** Use `port.find("state").get("state", "unknown")`.

### M27 — Gophish tool uses HTTPS with no SSL verification override
- **File:** `backend/app/tools/integrations/red_team.py` line 380
- **Detail:** Self-signed certs (typical for local Gophish) will cause SSL errors with no bypass option.
- **Fix:** Add `verify=False` parameter or cert path configuration.

### M28 — `Async` over sync calls on startup blocks the event loop
- **File:** `backend/app/main.py` startup handler
- **Detail:** Sequential `await` calls for 20-30 tool/agent registrations add startup latency.
- **Fix:** Use `asyncio.gather()` for independent registrations.

### M29 — `sentence-transformers==2.2.2` incompatible with `huggingface_hub>0.25`
- **Detail:** `cached_download` was removed from huggingface_hub in v0.26+. Already fixed by upgrading to 5.6.0.
- **Fix:** Already resolved — keep version >= 3.0.0.

### M30 — No secret scanning in PR CI
- **Detail:** gitleaks only runs in daily security workflow, not on PRs.
- **Fix:** Add gitleaks step to `ci.yml`.

### M31 — `@types/d3` in dependencies instead of devDependencies
- **File:** `frontend/package.json`
- **Detail:** Type packages should be in devDependencies, not dependencies.
- **Fix:** Move `@types/d3` to devDependencies.

### M32 — Zod validation schemas defined but never used in forms
- **File:** `frontend/lib/validation.ts`
- **Detail:** Schemas exist but are not imported by any page form component.
- **Fix:** Wire Zod schemas into form components for client-side validation.

### M33 — Duplicate identical layout files
- **Files:** `frontend/app/(authenticated)/layout.tsx` and `frontend/app/(protected)/layout.tsx`
- **Detail:** Two directories with identical layout code — confusion about which is canonical.
- **Fix:** Remove one and consolidate routes.

### M34 — Async/await mixed with promise chains (.then/.catch)
- **Area:** Code Quality
- **Detail:** Some functions use try/await, others use `.then().catch()`. Inconsistent patterns.
- **Fix:** Standardize on async/await everywhere.

### M35 — Retry uses `window.location.reload()` instead of re-fetching
- **Detail:** ErrorBoundary "Try again" reloads the entire page instead of re-attempting the failed operation.
- **Fix:** Make ErrorBoundary re-mount children on retry.

### M36 — D3 graph recreates entire SVG on every change
- **File:** `frontend/app/knowledge-graph/page.tsx`
- **Detail:** No incremental update pattern, meaning full DOM replacement on each data change.
- **Fix:** Use D3 enter/update/exit pattern for incremental SVG updates.

### M37 — No React.memo on list rows / Inline arrow functions in JSX props
- **Area:** Performance
- **Detail:** Re-renders on every parent render. Inline functions break PureComponent/memo optimization.
- **Fix:** Use `React.memo` and stable function references.

### M38 — No success feedback after UI mutations
- **Detail:** Create case, cast vote, deploy actions have no toast/snackbar on success.
- **Fix:** Add a notification system for mutation results.

### M39 — Slide-out panels not URL-addressable
- **Detail:** Panels for alerts, cases, iocs, approvals don't update URL, so state is lost on refresh.
- **Fix:** Use URL search params or hash fragments for panel state.

### M40 — No keyboard navigation / ARIA on tables, filters, pagination
- **Area:** Accessibility
- **Detail:** Interactive data tables lack keyboard support and ARIA labels.
- **Fix:** Add `role="grid"`, keyboard event handlers, and ARIA attributes.

### M41 — No `role="log"` or `aria-live` on chat messages
- **File:** `frontend/app/chat/page.tsx`
- **Detail:** Screen readers won't announce new messages.
- **Fix:** Add `role="log"` and `aria-live="polite"` to chat message container.

### M42 — WebSocket protocol header auth leakage
- **File:** `frontend/lib/api.ts`
- **Detail:** Auth tokens may be sent in WebSocket connection headers that are logged by proxies.
- **Fix:** Use token query parameter (secure) or auth message after connection.

### M43 — `cleanup_expired_blacklist` uses string comparison on ISO datetimes
- **File:** `backend/app/repositories/token_blacklist.py` line 81
- **Detail:** `<` comparison on String columns works for ISO formats but is fragile with timezone variations.
- **Fix:** Change column types to DateTime (see H11).

### M44 — `is_blacklisted` in `refresh_access_token` checks twice per refresh
- **File:** `backend/app/services/auth.py` lines 206-223
- **Detail:** Two DB round-trips for check-then-insert pattern. Redundant.
- **Fix:** Rely on DB unique constraint or merge with upsert.

### M45 — Many files import inside function bodies
- **Files:** Multiple across agents directory
- **Detail:** Excessive inline imports for circular-dependency avoidance. Should be top-level.
- **Fix:** Refactor to eliminate circular dependencies and move imports to top.

### M46 — `BaseModel` soft-delete not consistently filtered
- **File:** `backend/app/models/base.py`
- **Detail:** `TokenBlacklistRepository.is_token_blacklisted` doesn't filter out soft-deleted entries.
- **Fix:** Add `deleted_at IS NULL` filter to all repository queries.

### M47 — `_get_all_registered_agents` silently fails on agent lookup errors
- **File:** `backend/app/api/v1/endpoints/agents.py` lines 51-55
- **Detail:** `except Exception: pass` means missing agents are invisible.
- **Fix:** Log the error and include agent_id in response.

### M48 — Alert and IOC models missing `organization_id`
- **File:** `backend/app/core/tenant.py` lines 9-11 (documented)
- **Detail:** Multi-tenant data isolation is broken for two core security models.
- **Fix:** Add `organization_id` columns to Alert and IOC models.

### M49 — `cached` decorator import may fail
- **File:** `backend/app/api/v1/endpoints/alerts.py` line 14
- **Detail:** `from app.core.cache import cached` — cache.py file may not exist in core.
- **Fix:** Create the cache module or remove the import.

### M50 — `org_id` stored as string in JWT but integer in database
- **File:** `backend/app/services/auth.py` lines 146, 157
- **Detail:** Type confusion between `str` and `int` for organization IDs.
- **Fix:** Keep consistent type (prefer int).

### M51 — `blacklist_token` method signature has wrong `user_id` types
- **File:** `backend/app/repositories/token_blacklist.py` line 41 vs caller line in `auth.py` line 219
- **Detail:** Declares `user_id: int` but caller passes `str(user.id)` as string.
- **Fix:** Make both sides consistent.

### M52 — Password reset timing may leak email existence
- **File:** `backend/app/services/password_reset.py` lines 39-78
- **Detail:** Fast path (no email) vs slow path (generate token, commit, send email) creates measurable timing difference.
- **Fix:** Add artificial delay on the non-existence path.

### M53 — Engine.dispose() called on sync engine that may not be initialized
- **File:** `backend/app/main.py` line 419
- **Detail:** Harmless but could log unnecessary errors if sync engine was never used.
- **Fix:** Add a guard or remove if sync engine is unused at shutdown.

### M54 — Chat WebSocket accepts arbitrary `conversation_id` from client
- **File:** `backend/app/api/v1/endpoints/chat.py` line 214
- **Detail:** User can inject crafted conversation IDs or replay old conversations.
- **Fix:** Server-generate conversation IDs or validate against user's sessions.

### M55 — EmailNotifier SMTP password stored in ToolMetadata.config
- **Detail:** Credentials in config dict can be leaked via `/integrations` endpoint.
- **Fix:** Mask password in `config_message` output.

### M56 — Two health endpoints with different response schemas
- **Files:** `backend/app/api/health.py`, `backend/app/main.py` line 467
- **Detail:** `/health` and `/api/v1/health` return different formats. Confusing for monitoring.
- **Fix:** Consolidate to one health endpoint.

### M57 — `.editorconfig` line-length (100) vs backend pyproject.toml (88) mismatch
- **File:** `.editorconfig` line 17
- **Detail:** IDE formatting behavior conflicts with formatter behavior when working in backend directory.
- **Fix:** Align all line-length settings to a single value.

---

## 🔵 Low (36)

### L1 — `psycopg2-binary` in requirements (redundant)
- Covered by M4.

### L2 — Monitoring compose uses `:latest` for all images
- **File:** `infra/monitoring-docker-compose.yml`
- **Detail:** prometheus, grafana, alertmanager, node-exporter, cadvisor all use `:latest`.
- **Fix:** Pin to specific versions.

### L3 — cAdvisor runs privileged in monitoring compose
- **File:** `infra/monitoring-docker-compose.yml` line 96
- **Detail:** Necessary for function but a security concern if monitoring stack is compromised.
- **Fix:** Document why privileged mode is needed.

### L4 — Frontend Dockerfile copies `package-lock.json*` (glob) but lockfile is gitignored
- **File:** `frontend/Dockerfile` lines 7, 22
- **Detail:** Glob matches nothing if lockfile isn't committed, breaking Docker layer caching.
- **Fix:** Commit lockfile and use exact filename.

### L5 — Backend .dockerignore includes unnecessary exclusions
- **File:** `frontend/.dockerignore`
- **Detail:** `.env.example` ignored — could be needed at build time.
- **Fix:** Audit .dockerignore exclusions.

### L6 — Frontend `.dockerignore` too aggressive
- **Detail:** Ignores `*.md`, `.github/`, Dockerfiles that could be useful.
- **Fix:** Audit exclusions.

### L7 — PostgreSQL K8s probes hardcode user/database
- **File:** `infra/k8s/10-postgres.yaml` lines 60-62
- **Detail:** `pg_isready -U ghostforge -d ghostforge` hardcoded instead of reading from Secret.
- **Fix:** Reference Secret values or use `pg_isready` without args.

### L8 — Frontend K8s readinessProbe uses root `/`
- **File:** `infra/k8s/30-frontend.yaml` line 53
- **Detail:** May return 200 before Next.js is fully ready.
- **Fix:** Use a dedicated health endpoint.

### L9 — ~$*.md and ~$*.docx gitignore patterns unusual
- **File:** `.gitignore` lines 164-165
- **Detail:** `~$*.md` — no standard Office lock file for .md files. Doesn't cause harm.
- **Fix:** Consider removing if not needed.

### L10 — `poetry.lock` gitignored (not used, but pattern of ignoring lockfiles)
- **File:** `.gitignore` line 59
- **Detail:** Combined with `package-lock.json` being ignored, shows pattern of not tracking lockfiles.
- **Fix:** Keep since Poetry isn't used.

### L11 — `.claude/` directory in `.gitignore` means CLAUDE.md doesn't propagate to clones
- **File:** `.gitignore` line 162
- **Detail:** Project instructions won't be available to new clones.
- **Fix:** May be intentional — consider documenting setup instructions in README.

### L12 — README references LangGraph and CrewAI but neither is installed
- **File:** `README.md` lines 75-76
- **Detail:** README is aspirational/outdated. Neither package appears in any requirements file.
- **Fix:** Either install or update README.

### L13 — README license badge says Apache-2.0, root pyproject says Apache-2.0, backend pyproject says Proprietary
- **Files:** `README.md`, `pyproject.toml`, `backend/pyproject.toml`
- **Detail:** Three different license declarations. README text says "License selection is pending."
- **Fix:** Choose one license and make consistent.

### L14 — Pre-commit hook version mismatches with CI
- **File:** `.pre-commit-config.yaml`
- **Detail:** gitleaks `v8.18.2` vs CI `v8.18.0`. ESLint `v8.55.0` vs package.json `^8.54.0`.
- **Fix:** Align versions across all configs.

### L15 — `datetime.utcnow()` → `datetime.now(timezone.utc)` migration
- Covered by H8.

### L16 — `Engine.dispose()` on possibly uninitialized sync engine
- Covered by M53.

### L17 — Missing `'use client'` directive on components using hooks
- **Files:** `frontend/components/Button.tsx`, `Badge.tsx`, `Card.tsx`, `Skeleton.tsx`
- **Detail:** Components that may use state/effects need `'use client'` in Next.js 14 app router.
- **Fix:** Add `'use client'` directive.

### L18 — `crypto.randomUUID()` unsupported in older browsers
- **Detail:** Falls back to `Math.random()` which is not cryptographically secure.
- **Fix:** Use a proper UUID v4 polyfill.

### L19 — Default generic `T = any` on `api.post()`/`patch()`
- **File:** `frontend/lib/api.ts`
- **Detail:** Defaulting to `any` defeats type safety on all API calls.
- **Fix:** Require explicit type parameter.

### L20 — Silent error swallowing in `.catch(() => { /* ignore */ })`
- **Area:** Code Quality
- **Detail:** Caught errors are ignored without logging.
- **Fix:** At minimum log errors to console.

### L21 — ErrorBoundary "Try again" doesn't remount children
- **Detail:** Same error re-triggers because children aren't reset.
- **Fix:** Add a key or state to force remount on retry.

### L22 — No streaming/loading shells
- **Detail:** Routes block until full data loads, then render.
- **Fix:** Use Next.js streaming with `loading.tsx`.

### L23 — Inline arrow functions in JSX (re-render optimization)
- **Area:** Performance
- **Detail:** `onClick={() => ...}` creates new function on every render.
- **Fix:** Extract handlers to stable callbacks.

### L24 — Zod schemas defined but not wired into forms
- Covered by M32.

### L25 — Duplicate layout files
- Covered by M33.

### L26 — Pre-commit gitleaks version vs CI mismatch
- Covered by L14.

### L27 — Production CD workflow uses SSH key in GitHub secrets
- **File:** `.github/workflows/cd-production.yml`
- **Detail:** Writes SSH key to disk and connects directly. Common but consider OIDC.
- **Fix:** Consider using OpenID Connect for deployment auth.

### L28 — Frontend cleanup of old files not done
- **Detail:** Mix of app router and possible pages router artifacts.
- **Fix:** Ensure only app router structure.

### L29 — `Engine` import in `app/main.py` at shutdown
- **Detail:** `from app.db.session import async_engine, engine` at top would be cleaner.
- **Fix:** Move imports to top of file.

### L30 — Agents.py endpoint file imports inside function bodies
- **File:** `backend/app/api/v1/endpoints/agents.py`
- **Detail:** Late imports for registry, types, models inside route functions.
- **Fix:** Move to top-level imports where possible.

### L31 — `PurpleTeamCoordinator` import error caught by broad except
- **File:** `backend/app/main.py` line 322
- **Detail:** If import fails, entire agent system is marked degraded instead of just that agent.
- **Fix:** Catch individual agent registration failures.

### L32 — No `organization_id` on Alert and IOC models
- Covered by M48.

### L33 — SMTP credentials in config dict could leak
- Covered by M55.

### L34 — Two health endpoints
- Covered by M56.

### L35 — `.editorconfig` vs tool config mismatch
- Covered by M57.

### L36 — README outdated tech stack references
- Covered by L12-L13.

---

## 📊 Summary by Severity

| Severity | Count |
|----------|-------|
| 🔴 Critical | 9 |
| 🟠 High | 38 |
| 🟡 Medium | 57 |
| 🔵 Low | 36 |
| **Total** | **140** |

## 📊 Summary by Area

| Area | Count |
|------|-------|
| Security | 25 |
| Code Quality / Bugs | 35 |
| Infrastructure / Docker | 18 |
| Frontend / TypeScript | 25 |
| CI/CD | 9 |
| Testing | 8 |
| Dependencies | 12 |
| Documentation / Config | 8 |
