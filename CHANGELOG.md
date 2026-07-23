# Changelog

All notable changes to GhostForge AI are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] — 2026-07-16

### Added
- **Frontend**: Registration page, forgot/reset password flow, knowledge graph D3 visualization, dashboard Recharts (pie + bar), C2 deploy/teardown UI
- **Error handling**: Error states on 6 pages (dashboard, reports, admin, findings, C2, knowledge-graph) with retry buttons
- **Backend endpoints**: Teams CRUD + members, Projects CRUD + environments, Org roles + permissions, auth/me/permissions, session management (list/revoke)
- **Security**: SecurityHeadersMiddleware (CSP, HSTS, X-Frame-Options), field-level encryption for secrets, request body size limits (10MB), restricted CORS
- **CI/CD**: GitHub Actions pipeline (backend lint + test + coverage, frontend type-check + lint + build, Docker build verification)
- **Caching**: Redis cache-aside with `@cached` decorator on stats endpoints
- **Documentation**: CLAUDE.md, architecture overview, security hardening guide, developer setup guide
- **Dark mode**: Theme toggle with Tailwind dark mode, ThemeProvider, dark CSS overrides
- **Email templates**: Password reset and notification HTML templates
- **SLA dashboard**: Grafana dashboard with 9 enterprise monitoring panels
- **Backup automation**: Cron-ready backup scheduler script

### Changed
- **Upgraded packages**: fastapi 0.104.1→0.111.1, httpx 0.25.2→0.27.2, python-multipart 0.0.6→0.0.12, pydantic 2.5.0→2.7.4, uvicorn 0.24.0→0.30.6
- **JWT tokens**: Added org_id claim from user's org membership
- **README**: Updated with badges, fixed broken links, reorganized docs section
- **Middleware stack**: Reordered for SecurityHeaders → GZip → TrustedHost → RequestID → metrics

### Fixed
- Missing `asyncio` import in chat_orchestrator_agent.py (would crash on deploy intent)
- Hardcoded `organization_id=0` in WebSocket and REST chat handlers
- Undefined `user_id` variable in REST chat message handler (NameError)
- PasswordManager docstring (claimed "bcrypt" but used Argon2id)
- test infrastructure: SQLAlchemy `@compiles` handlers for PostgreSQL types in SQLite
- pytest-asyncio version compat for pytest 9.x

### Security
- All threat feed passwords/API keys encrypted at rest via Fernet
- CORS restricted to explicit header allowlist
- Request body limited to 10MB
- Security headers: CSP, HSTS, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, Permissions-Policy
- WebSocket rate limiting (connection + message level)
- Chat store isolation by user_id (no cross-user access)

## [0.9.0] — 2026-06-18

### Added
- Initial backend architecture (FastAPI, SQLAlchemy, async/await)
- Core models: User, Organization, Role, Permission, Team, Project, IOC, Alert, Case
- JWT authentication with RBAC (30+ permissions, 7 roles)
- Orchestration engine (Planner, Coordinator, Executor, Manager)
- Agent framework with 10+ specialized agents
- Tool framework with 10+ integrations (browser, local, deployer)
- Memory system with RAG pipeline (Qdrant + Sentence Transformers)
- Knowledge graph entity-relationship store
- Frontend scaffold with Next.js 14, Tailwind CSS
- Docker Compose with PostgreSQL, Redis, Qdrant
- Prometheus/Grafana monitoring stack
- K8s deployment manifests
