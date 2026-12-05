# GhostForge AI Development Standards

## 1. Engineering Principles

GhostForge AI should be built like a production cybersecurity platform from the first commit.

Core standards:

- Secure by default.
- Modular by domain.
- Typed interfaces where practical.
- Clear API contracts.
- Explicit configuration.
- Auditable workflows.
- Testable policy logic.
- No hidden tool execution paths.
- No hardcoded secrets.

## 2. Initial Tech Stack

| Component | Standard |
| --- | --- |
| Backend | Python 3.12, FastAPI |
| Frontend | Next.js, TypeScript |
| Agent orchestration | Custom (BaseAgent + AgentRegistry) — LangGraph under evaluation for future stateful workflows |
| Agent roles | Custom (BaseAgent + AgentRegistry) — CrewAI under evaluation for future role-based agents |
| Database | PostgreSQL |
| Cache and queue | Redis |
| Vector database | Qdrant |
| Tool sandbox | Docker |
| Browser automation | Playwright |
| Testing | Pytest, Playwright tests |
| Linting | Ruff, ESLint |
| Formatting | Black, Prettier |
| CI/CD | GitHub Actions |

## 3. Development Standards

### Python

- Use Python 3.12.
- Use FastAPI for APIs.
- Use Pydantic for schemas.
- Use SQLAlchemy or SQLModel for database models.
- Use Alembic for migrations.
- Use Ruff for linting.
- Use Black for formatting.
- Use Pytest for tests.

### TypeScript

- Use TypeScript for frontend code.
- Use strict typing.
- Keep API clients generated or centrally defined.
- Use component boundaries that match product domains.
- Use Playwright for end-to-end tests.

### APIs

- Version public APIs.
- Use structured request and response models.
- Return stable error formats.
- Include request IDs.
- Log security-relevant events.
- Never expose secrets in responses.

### Agents

- Agents must use structured inputs and outputs.
- Agents must not execute tools directly.
- Agents must declare risk level for requested actions.
- Agent memory writes must pass filtering.
- Agent decisions must be traceable through workflow state.

## 4. Naming Conventions

### Repositories and Directories

- Use lowercase kebab-case for repository names.
- Use lowercase snake_case for Python packages and directories.
- Use lowercase kebab-case for frontend route directories when appropriate.

Examples:

- `ghostforge-ai`
- `threat_hunting`
- `detection_engineering`
- `tool_runner`

### Python

- Modules: `snake_case`
- Classes: `PascalCase`
- Functions: `snake_case`
- Constants: `UPPER_SNAKE_CASE`

### TypeScript

- Components: `PascalCase`
- Hooks: `useCamelCase`
- Utilities: `camelCase`
- Types and interfaces: `PascalCase`

### Database

- Tables: plural snake_case.
- Columns: snake_case.
- Primary keys: `id`.
- Foreign keys: `{entity}_id`.

Examples:

- `users`
- `agent_tasks`
- `workflow_runs`
- `audit_events`
- `approval_requests`

## 5. Environment Strategy

Required environments:

- `local`
- `lab`
- `staging`
- `production`
- `demo`

Each environment must define:

- Database URL.
- Redis URL.
- Qdrant URL.
- Model provider settings.
- Tool execution policy.
- Approval policy.
- Integration credentials.
- Logging level.
- Secrets provider.

Never share production credentials with local, lab, staging, or demo environments.

## 6. Configuration Standards

- Use `.env.example` for documented local variables.
- Never commit real `.env` files.
- Validate configuration at application startup.
- Fail closed when security settings are missing.
- Keep high-risk actions disabled by default.

## 7. Branch and Commit Standards

Recommended branch naming:

- `feature/backend-auth`
- `feature/agent-orchestrator`
- `fix/audit-log-redaction`
- `docs/security-principles`
- `chore/docker-compose`

Recommended commit style:

- `feat: add workflow API skeleton`
- `fix: prevent secret values in audit logs`
- `docs: add security principles`
- `test: add approval policy tests`
- `chore: configure ruff`

## 8. Testing Standards

Minimum testing expectations:

- Unit tests for business logic.
- Unit tests for policy and approval rules.
- Integration tests for API workflows.
- Security tests for authorization boundaries.
- E2E tests for critical UI workflows.
- Regression tests for tool execution safety.

Testing priorities:

- Approval enforcement.
- RBAC permissions.
- Audit log creation.
- Tool risk classification.
- Memory filtering.
- Integration adapter validation.

## 9. CI/CD Standards

Initial CI checks:

- Backend lint.
- Backend tests.
- Frontend lint.
- Frontend tests.
- Docker build validation.
- Dependency scanning.
- Container scanning.

Deployment should require all checks to pass.

## 10. Common Architecture Mistakes to Avoid

- Letting agents directly execute shell commands.
- Mixing red-team and blue-team logic without policy boundaries.
- Building workflows as unstructured scripts.
- Adding integrations without adapter contracts.
- Treating audit logging as a later feature.
- Storing secrets in memory or prompts.
- Designing only for local use.
- Designing only for SaaS before the core product exists.
- Skipping RBAC until production.
- Making offensive features the product identity.

## 11. Definition of Done

A feature is not done until:

- It has a clear API or interface.
- It follows naming and structure standards.
- It has relevant tests.
- It logs security-relevant actions.
- It respects RBAC and approval policies.
- It has documentation where needed.
- It does not introduce hardcoded secrets.
- It can run in local development.
