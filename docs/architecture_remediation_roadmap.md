# GhostForge AI architecture remediation plan and TODO roadmap

**Status:** Proposed  
**Created:** 2026-09-10  
**Source:** audits/2026-09-10-comprehensive-technical-audit.md  
**Objective:** turn GhostForge from a process-local prototype into a secure,
durable, multi-tenant cybersecurity operations platform.

## 1. Decision summary

GhostForge will remain a **modular monolith** for the API/control plane while
introducing a separate, queue-backed **execution plane** for tools and long-running
agent work. This is the smallest architecture change that closes critical security,
reliability, and scale-out gaps without prematurely splitting every domain into
microservices.

The API is the only public entry point. It owns identity, tenancy, authorization,
approvals, workflow state, and audit records. Agents propose plans; they never become
the authorization authority. Tool executors perform only durable, approved work items.

## 2. Target architecture

    Analyst / UI
        |
        v
    TLS gateway and Next.js UI
        |
        v
    FastAPI control plane
        |- Authentication and tenant context
        |- RBAC and policy decisions
        |- Rules of engagement and approval workflow
        |- Durable workflow and campaign state
        |- Immutable audit-event writer
        |- Job submission API
        |
        +--> PostgreSQL: transactional source of truth
        +--> Redis Streams / queue: durable job delivery
        +--> Object storage: artifacts and large tool output
        |
        v
    Dedicated executor workers
        |- Claim job with lease and idempotency key
        |- Revalidate approval, tenant scope, target scope, and policy
        |- Run constrained tool container
        |- Store attributed result and emit event
        |
        v
    PostgreSQL workflow transition plus audit event
        |
        v
    UI polling or WebSocket event delivery

### Authority boundaries

| Boundary | Authority | Non-negotiable rule |
|---|---|---|
| Identity | Authentication dependency | Every protected request resolves an active user from the database. |
| Tenant | Tenant context dependency | Tenant ID is server-derived, never trusted from request body/path except authorized admin switching. |
| Authorization | RBAC/policy service | Every mutation has an explicit permission. |
| High-risk execution | Approval and RoE policy service | Valid approval and in-scope target are rechecked by executor immediately before action. |
| Workflow state | PostgreSQL transaction | State transitions are durable, tenant-scoped, and auditable. |
| Tool execution | Executor worker | API and agent processes never invoke local scanner/C2 binaries. |
| Audit | Audit writer | Security-sensitive decisions and transitions are append-only events. |

## 3. Core design rules

1. **Fail closed.** Missing tenant, policy, approval, executor, or configuration is a
   denial, not a fallback to success.
2. **Server-derived scope.** Server assigns user ID, organization ID, workflow ID,
   approval ID, and executor identity.
3. **No simulated success.** Unavailable tools/functions return explicit unavailable
   or failed state; never deployed, completed, or findings.
4. **Durability before dispatch.** Persist workflow/job and audit event before queue
   publication. Workers make processing idempotent.
5. **Revalidate at execution.** Workers revalidate approval, expiry, tenant, target,
   and policy before action.
6. **Least privilege.** Red-team, C2, payload, and scan functions stay disabled unless
   an authorized operator has approved scope.
7. **Production configuration contract.** Settings reject unknown critical deployment
   variables and fail startup outside local development when insecure.

## 4. Target domain model

| Entity | Minimum fields | Purpose |
|---|---|---|
| Workflow | id, organization_id, requested_by, type, state, idempotency_key, input, timestamps | User-visible work item. |
| WorkflowStep | workflow_id, sequence, state, policy_snapshot, executor_job_id | Durable plan progression. |
| ExecutionJob | id, workflow_id, organization_id, tool, action, target, state, lease, attempts, approval_id | Executor work item. |
| Approval | org, workflow/job, requester, approver, scope hash, expiry, state | Human authorization. |
| RuleOfEngagement | org, target/CIDR/domain, action class, validity, owner | Machine-enforceable allowed scope. |
| Campaign | org, workflow_id, state, actual tool result references | Truthful red-team lifecycle. |
| Artifact | org, workflow/job, URI, checksum, classification | Sensitive output outside API memory. |
| AuditEvent | org, actor, action, resource, decision, correlation ID, immutable payload, timestamp | Forensic event stream. |

Every tenant-owned table must have a non-null organization foreign key and a leading
organization_id index. Repositories require organization_id rather than an optional
unconstrained filter.

### Workflow state machine

    draft -> submitted -> policy_pending -> approval_pending
      -> queued -> leased -> running -> succeeded
                                  |-> failed
                                  |-> cancelled
                                  |-> timed_out

    approval_pending -> denied or expired
    queued/leased/running -> cancellation_requested -> cancelled

Only explicit state-transition methods may modify status. Each transition writes an
AuditEvent in the same database transaction.

## 5. Phased delivery roadmap

## Phase 0 — Freeze unsafe behavior and establish a clean baseline

**Goal:** prevent accidental production exposure while preparing reproducible checks.

### TODO

- [ ] Mark red-team, C2, payload-generation, and local executor endpoints unavailable
  outside dedicated local/test feature flags until Phase 2 is complete.
- [ ] Replace fabricated status/output with HTTP 501 or explicit unavailable state.
- [ ] Fix environment contract: use ENVIRONMENT, remove APP_ENV, set
  ENVIRONMENT=production in production configuration.
- [ ] Define tool execution, approval, and network policy settings in Settings and
  validate their allowed values.
- [ ] Fail startup for weak secrets, wildcard CORS, development TLS, missing store
  credentials, or disabled approval policy in production.
- [ ] Fix reset-password Suspense build failure.
- [ ] Commit non-interactive ESLint configuration and deterministic lint/build.
- [ ] Upgrade vulnerable frontend dependencies and lockfile.
- [ ] Create clean backend Python 3.12 environment and reproducible tests/lint.

### Exit criteria

- Production configuration fails closed and selects production middleware.
- Frontend type-check, lint, and production build pass.
- Dependency audit has no unaccepted critical/high findings.
- Unsafe endpoints cannot claim success.
- Backend tests and Ruff run from a clean environment.

## Phase 1 — Tenant isolation and authorization foundation

**Goal:** no request reads, mutates, or executes outside its organization.

### TODO

- [ ] Create one AuthContext tenant dependency: user, organization, membership,
  permissions, correlation ID.
- [ ] Remove organization ID from ordinary create/search schemas; derive it only from
  AuthContext.
- [ ] Add explicit permissions for workflows, memory, approvals, red-team, C2,
  payload, and audit access.
- [ ] Apply permission dependencies to each mutation and admin checks only where needed.
- [ ] Refactor repositories to require organization_id for tenant get/list/update/delete.
- [ ] Tenant-filter memory, workflows, alerts, cases, IOCs, approvals, campaigns,
  artifacts, and audit logs.
- [ ] Restrict hard delete to internal/admin maintenance processes.
- [ ] Backfill nullable tenant columns and then enforce non-null foreign keys.
- [ ] Add two-organization negative test matrix for every protected resource/action.

### Exit criteria

- Tenant A cannot discover, retrieve, update, cancel, delete, or execute tenant B
  resources by identifier manipulation.
- All protected mutations have explicit permission checks.
- Tenant-owned tables and repositories enforce scope.
- Cross-tenant tests are mandatory CI checks.

## Phase 2 — Policy, RoE, approvals, and truthful high-risk operations

**Goal:** build a defensible gate before enabling offensive capabilities.

### TODO

- [ ] Define policy action classes and risk levels: recon, scan, exploit, payload, C2,
  collection, and teardown.
- [ ] Require active RoE covering exact target, target type, action class,
  organization, and time window.
- [ ] Bind approvals to requester, scope hash, tool/action, target, risk, expiry,
  approver, and workflow/job.
- [ ] Require approval for all configured high-risk actions.
- [ ] Persist approval decisions and write immutable audit events.
- [ ] Add durable Campaign and Deployment models.
- [ ] Return unavailable/failed result if integrations do not run; never fabricate.
- [ ] Test expiry, revocation, mismatch, tenant mismatch, and approval replay.

### Exit criteria

- High-risk work cannot be queued without matching RoE and approval.
- Changed, revoked, expired, or mismatched approval blocks execution.
- Every red-team/C2 response is traceable to durable state and executor evidence.

## Phase 3 — Durable workflow control plane

**Goal:** replace in-memory orchestration with restart-safe, scalable work.

### TODO

- [ ] Add Workflow, WorkflowStep, ExecutionJob, Artifact, and AuditEvent migrations.
- [ ] Implement transactionally created workflows and tenant-scoped idempotency keys.
- [ ] Add transactional outbox records before queue publication.
- [ ] Publish pending jobs to Redis Streams or selected durable queue.
- [ ] Implement leases, attempts, retry classes, cancellation, timeout, and dead letter.
- [ ] Store summaries in PostgreSQL and large output in object storage.
- [ ] Update status/result/cancel endpoints to load durable tenant-scoped state.
- [ ] Elect one scheduler leader by distributed lock or dedicated service.
- [ ] Test restart, duplicate delivery, concurrent cancel, and multiple workers.

### Exit criteria

- Restart does not lose submitted jobs.
- Multiple workers do not duplicate unsafe work.
- Status/result works identically from every API process.

## Phase 4 — Isolated execution plane

**Goal:** prevent tools and agents from gaining API-host or broad-network power.

### TODO

- [ ] Remove direct subprocess execution from API-facing paths.
- [ ] Create executor adapter that invokes constrained job/container per tool action.
- [ ] Run non-root, read-only root, dropped capabilities, no-new-privileges, with CPU,
  memory, PID, and time limits.
- [ ] Default-deny egress; allow only approved target networks and integrations.
- [ ] Pass immutable job, approval, target scope, and policy snapshot; revalidate all.
- [ ] Redact secrets; persist artifact checksum, classification, retention, and tenant ACL.
- [ ] Add cancellation that terminates executor resources and writes audit event.
- [ ] Test injection, DNS rebinding/SSRF, private network, output overflow, timeouts,
  and containment.

### Exit criteria

- API container cannot execute Nmap, Nuclei, or C2 binaries.
- Executor cannot reach undeclared networks, host Docker socket, or other tenants.
- Every execution has attributable request, approval, policy, result, and artifact.

## Phase 5 — Reliability, observability, and production operations

**Goal:** make secure architecture verifiable and operable.

### TODO

- [ ] Repair learning logging with structured extra fields; unskip affected tests.
- [ ] Persist real policy versions/weights with optimistic concurrency.
- [ ] Import central models in Alembic environment and validate migrations in CI.
- [ ] Separate development and production Compose. Expose only TLS gateway in production.
- [ ] Move secrets and TLS to secret manager or managed ingress.
- [ ] Make dependency, SAST, secret, image, and IaC scans blocking at defined levels.
- [ ] Pin CI actions and production image versions/digests.
- [ ] Add metrics for policy denials, approval, job latency/retry, executor failure,
  tenant denial, and audit write failure.
- [ ] Send append-only audit events to protected external sink/SIEM.

### Exit criteria

- CI is non-interactive and blocks unsafe changes.
- Production has no publicly exposed internal data stores.
- Operators trace every action from request through executor result.

## 6. Dependencies

    Phase 0
      -> Phase 1 tenant and authorization
          -> Phase 2 policy, RoE, approval, truthful domain state
              -> Phase 3 durable workflow and queue
                  -> Phase 4 isolated executor
                      -> Phase 5 operations and hardening

Do not scale web workers or enable autonomous high-risk tools before their upstream
controls are complete.

## 7. Evidence and test requirements

Every phase must add:

- Unit tests for policy and state transitions.
- API integration tests for auth, permissions, tenant isolation, and error handling.
- Migration tests from previous schema revision.
- Queue/executor tests using isolated fake tools.
- Negative tests for missing tenant, cross-tenant ID, stale/revoked approval, expired
  RoE, replayed job, unavailable tool, failed audit write, and restart during execution.
- Completion report: changed models/migrations/routes, commands/results, rollout, risks.

Required baseline commands:

    cd backend
    python -m pytest tests/ --tb=short -q
    ruff check app/ tests/

    cd ../frontend
    npm run type-check
    npm run lint
    npm run build
    npm audit --omit=dev

CI must run equivalent non-interactive commands and fail on regression.

## 8. Rollout and migration strategy

1. Add new nullable workflow/tenant columns and tables without changing behavior.
2. Backfill organization ownership from verified relationships; quarantine unknown data.
3. Deploy tenant-scoped reads with compatibility only for migrated records.
4. Enforce non-null tenant foreign keys and remove fallback paths.
5. Enable durable workflow creation and shadow-publish jobs before changing execution.
6. Enable allowlisted low-risk tools first.
7. Enable high-risk tools only after approval/RoE/evidence tests pass in staging.
8. Remove in-memory orchestration and direct subprocess paths last.

Every migration requires backup, rollback, row-count reconciliation, and tenant
isolation verification before production promotion.

## 9. Definition of done

Remediation is complete only when:

- All P0 audit findings have automated evidence of closure.
- High-risk work requires permission, active RoE, and valid approval at request and
  execution time.
- Workflows/jobs/results survive restart and operate across multiple workers.
- No protected route permits cross-tenant access through identifier manipulation.
- API processes cannot invoke offensive/security tools directly.
- No endpoint reports a fabricated operation as successful.
- Production starts only with secure settings and exposes only intended public services.
- Tests, Ruff, frontend checks, migrations, and blocking security scans pass in CI.
- Audit report contains a final disposition and evidence for every finding.
