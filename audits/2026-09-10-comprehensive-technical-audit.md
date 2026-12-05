# GhostForge AI technical audit

Audit date: 2026-09-10

Scope: backend, frontend, containers, migrations, CI, architecture documents, and
the present working tree. This was a read-only audit; no application code or
configuration was changed.

## Executive assessment

GhostForge has a credible target architecture and useful foundations, including JWT
revocation checks, superuser revalidation from the database, browser SSRF defenses,
and local-tool parameter validation. It is not ready for production multi-tenant
cybersecurity operations. Its promised durable, tenant-isolated, approval-gated
control plane is not implemented on the main execution paths.

Do not deploy to untrusted or multi-tenant environments until P0 and P1 findings are
resolved and retested.

## Validation summary

| Check | Outcome |
|---|---|
| Frontend TypeScript | Passed |
| Frontend production build | Failed on reset-password |
| Frontend lint | Interactive ESLint configuration prompt, not CI-safe |
| Frontend production dependency audit | 1 critical and 2 high findings |
| Backend tests and Ruff | Not run: stale virtual environment points to a missing interpreter and the host has no Python |

## P0 findings

### Production deployment runs in the local security mode

docker-compose.yml sets APP_ENV, but application Settings only reads ENVIRONMENT.
The production override does not set ENVIRONMENT to production. The application thus
defaults to local: it selects relaxed CSP, skips HTTPS redirect and HSTS, and permits
local secret fallback. Compose also declares tool execution, approval, and network
policy variables that are not fields in Settings. Pydantic ignores them, so they are
not runtime controls.

Evidence: docker-compose.yml lines 112 and 126 through 133; backend/app/core/config.py
lines 19 and 122 through 160; backend/app/main.py lines 330 through 342;
backend/app/core/middleware.py lines 59 through 82.

Required fix: define every operational security setting in Settings, set
ENVIRONMENT=production in production, fail closed outside local development, and add
a Compose integration test for HTTPS, HSTS, CSP, secrets, and tool policy.

### Cross-tenant access and deletion in memory and orchestration

Authenticated callers provide organization_id in both memory and orchestration
requests. The handler does not derive it from or compare it with the authenticated
organization. Task read, task result, and task cancellation look up only a UUID.
Memory read and delete also use only record ID, and any caller can request hard delete.
This enables cross-tenant IDOR and destructive writes.

Evidence: backend/app/api/v1/endpoints/orchestration.py lines 27 through 55 and
87 through 181; backend/app/api/v1/endpoints/memory.py lines 61 through 165. A
verified organization dependency already exists in backend/app/dependencies/auth.py.

Required fix: derive tenant scope only from authenticated context, filter every
repository lookup by organization, deny hard delete to normal users, and add negative
cross-tenant tests to every route.

### Basic organization members can request high-risk red-team operations

Red-team endpoints use get_auth_context rather than require_org_admin or a
capability-specific permission. Any organization member can request campaigns, payload
generation, C2 deployment, and purple-team exercises. No durable approval check occurs
at the endpoint or inside the C2 agent. The C2 agent catches missing executor tools
and still reports a successful deployment.

Evidence: backend/app/api/v1/endpoints/red_team.py lines 19, 32 through 73, 145 through
213, and 250 through 281; backend/app/agents/c2_agent.py lines 106 through 135 and
149 through 202.

Required fix: require least-privilege authorization, approved rules-of-engagement
scope, and a durable approval token verified immediately before dispatch. Never return
success without a verified executor result.

### Process-local orchestration conflicts with multi-worker and replica configuration

The orchestrator stores tasks, results, and running jobs in OrderedDict and asyncio
objects. Development Compose starts four Uvicorn workers and production configures
three backend replicas. Each process has separate task results, agent/tool registries,
and scheduler. Follow-up calls may return not found, restarts lose work, and nightly
training runs once per process.

Evidence: backend/app/orchestrator/manager/orchestrator.py lines 66 through 109 and
149 through 268; docker-compose.yml line 165; docker-compose.prod.yml lines 63 through
92; backend/app/core/scheduler.py lines 19 through 84.

Required fix: persist jobs, results, leases, and idempotency keys; use a durable queue
and distributed lock or single leader scheduler; do not horizontally scale first.

## P1 findings

### Frontend release build fails

The reset-password page calls useSearchParams outside a Suspense boundary. Direct
npm run build fails while prerendering this route.

Evidence: frontend/app/reset-password/page.tsx lines 11 through 13.

Required fix: isolate the hook in a component below Suspense and require a passing
production build before release.

### Critical and high frontend dependency advisories

The installed tree is next 14.2.35, postcss 8.4.31, and nanoid 3.3.16. npm audit for
production dependencies reports one critical and two high findings. The Next advisory
set includes unauthenticated RCE on Windows-hosted servers plus SSRF, cache poisoning,
and denial-of-service issues for the installed range. PostCSS has source-map file
disclosure/path traversal advisories; NanoID has an infinite-loop denial-of-service.

Evidence: direct npm audit --omit=dev and npm ls next postcss nanoid.

Required fix: upgrade Next to a maintained patched release, update the lockfile to
patched transitive dependencies, pin tested versions, and block release on high/critical
findings.

### Security CI cannot enforce security findings

The security workflow uses continue-on-error or shell success overrides around
dependency, image, Semgrep, and secret scans. npm audit runs at repository root rather
than the frontend workspace. Primary CI invokes a lint script that opens an interactive
setup prompt.

Evidence: .github/workflows/ci-security.yml lines 43 through 66, 74 through 99, and
110 through 148; .github/workflows/ci.yml lines 79 through 89.

Required fix: commit a non-interactive ESLint configuration, scan from frontend, give
security gates explicit blocking thresholds, and pin action versions.

### Tools execute on the API host, not an isolated execution plane

LocalTool calls asyncio.create_subprocess_exec directly in the API process. This
boundary has no approval, tenant, target-scope, network-policy, resource-limit, or
sandbox enforcement. Validation of command arguments is not authorization.

Evidence: backend/app/tools/local/base.py lines 107 through 197;
backend/app/tools/local/nmap.py lines 34 through 62.

Required fix: enqueue to a non-root executor with egress policy, resource limits,
target allowlists, approval tokens, quotas, and immutable audit events.

### Learning runtime failures are deliberately skipped

Ten learning tests are skipped because standard Logger methods are called with
unsupported fields such as decision_id and severity. These calls raise TypeError.
The scheduler creates a synthetic AgentModel instead of loading and durably updating
a real agent policy.

Evidence: backend/tests/test_learning_modules.py lines 1529 through 2268;
backend/app/agents/learning/rl_agent.py lines 120 through 124, 147 through 151,
169 through 173, 284 through 287, and 324 through 328; backend/app/core/scheduler.py
lines 113 through 130.

Required fix: use logger extra fields or a structured logger, repair and unskip tests,
and persist policy updates transactionally.

### Red-team and C2 endpoints report fabricated operational state

Several endpoints return fixed campaign phase, finding, beacon, deployment, and
teardown data without durable persistence or verified executor results. A SOC operator
could act on operations that never happened.

Evidence: backend/app/api/v1/endpoints/red_team.py lines 76 through 139 and 216 through
244; backend/app/agents/c2_agent.py lines 106 through 135 and 157 through 250.

Required fix: disable these simulations outside test mode or implement durable state,
provenance, artifacts, audit events, and truthful status transitions.

## P2 findings

### Default Compose exposes development infrastructure

The base stack publishes PostgreSQL, Redis, Qdrant, Ollama, backend, and frontend to
the host. Redis has no configured authentication; Qdrant authentication is optional.
The proxy mounts development-named certificate material. The production override
removes only backend/frontend ports.

Evidence: docker-compose.yml lines 10 through 11, 27 through 28, 45 through 47,
57, 65 through 71, 82 through 83, and 95 through 96; docker-compose.prod.yml lines
63 through 107.

Required fix: have separate development/production stacks, expose only a TLS gateway,
require internal-store auth, segment service networks, and use managed secret TLS.

### Alembic model discovery and tenant migration strategy are incomplete

Alembic environment imports omit RlExperience, RuleOfEngagement, and AfterActionReport,
even though the application imports those models. Autogeneration can miss schema
changes. Migration 006 adds tenant identifiers as nullable with no backfill or
constraint plan.

Evidence: backend/alembic/env.py lines 16 through 35; backend/app/models/__init__.py
lines 22 through 24; migration 006.

Required fix: import central app.models in Alembic setup, backfill existing data, and
apply non-null foreign keys where tenant scope is mandatory.

## Architecture diagnosis

| Layer | Intended design | Actual state | Result |
|---|---|---|---|
| Control plane | Durable workflow, approval, audit, policy | Process-local jobs and inconsistent tenancy | No recovery or defensible ownership |
| Execution | Isolated sandbox workers | API launches local binaries | Platform host/network exposure |
| Eventing | Redis Streams or durable queues | No durable queue in orchestration path | Work tied to web process |
| Multi-tenancy | Tenant ID throughout | Caller-selected IDs and nullable data | Cross-tenant access risk |
| High-risk actions | RoE and human approval | Route-level gaps and inert flags | Unsafe operations are not controlled |

The project is a feature-rich modular-monolith prototype, while its documents and
operating model assume a distributed policy/control platform. The missing component is
a single durable authorization decision that accompanies a job to a constrained
executor and returns an immutable, attributable result.

## Remediation order

1. Stop production deployment and fix environment handling, secrets, frontend build,
   dependency upgrades, and non-interactive CI.
2. Enforce tenant context and authorization uniformly; add cross-tenant negative tests.
3. Disable or strictly gate C2, payload, red-team, and local-tool execution.
4. Persist workflows, approvals, campaign state, and audit events; introduce a durable
   queue, executor, idempotency, leases, and scheduler leadership.
5. Split development and production infrastructure and enforce network/secrets policy.
6. Repair skipped learning tests and eliminate fabricated-result routes.

## Limitations

No intrusive scanning, live red-team action, secret-value inspection, or integration
call was performed. Backend test and lint execution needs a clean Python environment
because the local virtual environment is stale and the host does not have Python.
