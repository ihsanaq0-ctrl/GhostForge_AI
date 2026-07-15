# Release Management for GhostForge AI

**Version:** 1.0  
**Last Updated:** 2026-05-26  
**Owner:** Release Manager

---

## Release Process Overview

```
Main Branch (Production)
    ↑
    | Release PR (main ← release/v1.2.0)
    |
Release Branch (release/v1.2.0)
    |
    | Version Bump
    | CHANGELOG Update
    | Final Testing
    |
    ↙       ↘
Develop    (Back-merge)
(Integration Branch)
```

---

## Versioning Strategy

### Semantic Versioning

GhostForge AI uses **MAJOR.MINOR.PATCH**:

- **MAJOR** (v2.0.0): Breaking changes, incompatible API changes
- **MINOR** (v1.1.0): New features, backward compatible
- **PATCH** (v1.0.1): Bug fixes, patches

### Pre-releases

For testing before release:

- `v1.0.0-alpha.1` - Early development, unstable
- `v1.0.0-beta.1` - Feature-complete, testing
- `v1.0.0-rc.1` - Release candidate, minimal changes only
- `v1.0.0` - Stable release

### Version Naming Convention

```
v1.2.0           # Release
v1.2.0-beta.1    # Beta release
v1.2.1           # Patch release (hotfix)
v2.0.0           # Major version with breaking changes
```

---

## Release Checklist

### Pre-Release (1 week before)

- [ ] Create `release/vX.Y.Z` branch from `develop`
- [ ] Update version numbers in:
  - `backend/app/core/config.py` (VERSION = "1.2.0")
  - `frontend/package.json` ("version": "1.2.0")
  - `docs/CHANGELOG.md`
- [ ] Run full test suite
- [ ] Run security scans (SAST, dependency, container)
- [ ] Generate CHANGELOG entries
- [ ] Documentation review
- [ ] Performance baseline testing

### Release Branch (5-3 days before)

- [ ] Create PR `release/vX.Y.Z` → `main`
- [ ] Run CI/CD pipeline (must pass all checks)
- [ ] Security team review
- [ ] Product/Engineering sign-off
- [ ] Prepare release notes

### Release Day

- [ ] Final health checks on develop
- [ ] Merge `release/vX.Y.Z` to `main`
  - Squash commits into single "release: v1.2.0" commit
  - Create tag: `v1.2.0`
- [ ] GitHub Actions auto-deployment
  - Build Docker images
  - Push to registry
  - Deploy to staging (automated)
  - Deploy to production (manual approval)
- [ ] Verify deployment
- [ ] Back-merge `main` to `develop`
- [ ] Announce release

### Post-Release

- [ ] Monitor error rates
- [ ] Review metrics
- [ ] Send release communication
- [ ] Close resolved issues
- [ ] Plan next release

---

## Version Files

### Python Backend

**backend/app/core/config.py:**
```python
class Settings(BaseSettings):
    API_VERSION = "1.2.0"
    API_TITLE = "GhostForge AI"
    API_DESCRIPTION = "Purple-team AI orchestration platform"
    
    # Sent in all API responses
    @property
    def version_header(self) -> str:
        return f"GhostForge/{self.API_VERSION}"
```

**Dockerfile:**
```dockerfile
ARG VERSION=1.2.0
LABEL version=${VERSION}
LABEL description="GhostForge AI - Purple-team AI orchestration platform"
ENV GHOSTFORGE_VERSION=${VERSION}
```

### Frontend

**frontend/package.json:**
```json
{
  "name": "ghostforge-ai-frontend",
  "version": "1.2.0",
  "description": "GhostForge AI web dashboard",
  "engines": {
    "node": ">=20.0.0",
    "npm": ">=10.0.0"
  }
}
```

**frontend/lib/constants.ts:**
```typescript
export const APP_VERSION = '1.2.0';
export const API_VERSION = 'v1';
export const BUILD_DATE = new Date().toISOString();
```

---

## CHANGELOG Management

### Format

```markdown
# Changelog

All notable changes to GhostForge AI are documented in this file.

## [1.2.0] - 2026-05-26

### Added
- Semantic memory search with vector similarity ranking
- Approval workflow for high-risk tool executions
- Integration with Velociraptor DFIR platform
- WebSocket support for real-time workflow updates
- Multi-environment configuration system

### Changed
- Refactored agent orchestrator for improved state management
- Improved error messages in API responses for better UX
- Updated dependencies to latest security patches
- Simplified RBAC permission model
- Optimized Qdrant queries for faster memory retrieval

### Fixed
- Fixed JWT token exposure in error logs (SECURITY)
- Memory leak in background worker processes
- Race condition in approval workflow state transitions
- Database connection pool exhaustion under load
- Incorrect MITRE ATT&CK mapping for some tactics

### Security
- Added input validation for all user-facing APIs
- Implemented rate limiting for tool execution endpoints (100 req/min/user)
- Enhanced secrets scanning in CI/CD pipeline
- Updated cryptographic libraries to latest versions
- Added audit logging for all privileged operations

### Deprecated
- Old approval API v0.1 (will be removed in v2.0.0)
- Environment variable WAZUH_DIRECT_CONNECT (use WAZUH_API_URL)

### Removed
- Removed deprecated alert ingestion webhook (use events API)
- Removed legacy SQLite support

## [1.1.0] - 2026-04-20

### Added
- Basic alert triage with severity scoring
- MISP integration for IOC enrichment
- Command-line tool for local deployment

### Fixed
- Critical bug in approval workflow

...

---

## GitHub Release Notes

Automatically generated from commits and tags:

```markdown
# GhostForge AI v1.2.0

## 🎉 New Features

- **Semantic Memory Search** - Vector-based similarity search across incident history
- **Approval Workflow** - Multi-level approval gates for high-risk operations
- **Velociraptor Integration** - DFIR platform integration for remote response
- **Real-time Updates** - WebSocket support for live workflow status

## 🔒 Security

- 🛡️ Fixed JWT token exposure in error responses
- 🛡️ Added comprehensive input validation across APIs
- 🛡️ Implemented rate limiting (100 req/min/user)
- 🛡️ Enhanced audit logging for privileged operations

## 🐛 Bug Fixes

- Fixed memory leak in background workers
- Fixed race condition in approval state transitions
- Fixed database connection pool exhaustion
- Fixed MITRE ATT&CK mapping accuracy

## 📊 Performance

- 2.3x faster vector similarity search (Qdrant optimization)
- 40% reduction in database queries (caching improvements)
- Memory usage down 15% in agent runtime

## 📦 Dependencies

- Updated Python dependencies (see requirements.txt)
- Updated Node.js dependencies (see package-lock.json)
- All dependencies scanned for vulnerabilities

## 🙏 Contributors

@alice-dev @bob-security @carol-devops

**Full Changelog:** [v1.1.0...v1.2.0](https://github.com/ghostforge-ai/ghostforge-ai/compare/v1.1.0...v1.2.0)
**Documentation:** [v1.2.0 Docs](https://docs.ghostforge-ai.com)
```

---

## Deployment Process

### Docker Image Versioning

```bash
# Tag images with version
docker build -t ghostforge-ai:1.2.0 .
docker tag ghostforge-ai:1.2.0 ghostforge-ai:latest

# Push to registry
docker push ghostforge-ai:1.2.0
docker push ghostforge-ai:latest

# Pull and deploy
docker pull ghostforge-ai:1.2.0
docker run -d --name ghostforge ghostforge-ai:1.2.0
```

### Helm Chart Versioning

```yaml
# helm/Chart.yaml
apiVersion: v2
name: ghostforge-ai
description: GhostForge AI purple-team orchestration platform
type: application
version: 1.2.0          # Chart version
appVersion: 1.2.0       # Application version
```

### Kubernetes Deployment

```yaml
# helm/values.yaml
image:
  repository: ghostforge-ai
  tag: 1.2.0
  pullPolicy: IfNotPresent

app:
  version: 1.2.0
```

---

## Rollback Procedures

### If Release Has Critical Issues

**Within 1 hour:**
```bash
# Immediate rollback to previous version
git checkout v1.1.0
git tag -d v1.2.0
git push origin --delete v1.2.0

# Deploy previous version
kubectl rollout undo deployment/ghostforge-api
kubectl rollout status deployment/ghostforge-api

# Audit and postmortem
```

**Steps:**
1. Immediately rollback to v1.1.0
2. Create incident report
3. Root cause analysis
4. Fix and test thoroughly
5. Re-release as v1.2.1 (patch)

---

## Release Communication

### Release Announcement

Sent to:
- Engineering team (Slack #engineering)
- Security team (Slack #security-team)
- Operations team (Slack #ops)
- Customers (if enterprise)

Template:
```
🚀 GhostForge AI v1.2.0 Released

Availability: Staging (deployed), Production (available for deployment)
Status: Stable - All tests passing, security scans clear

Key Features:
- Semantic memory search
- Approval workflows
- Velociraptor integration

Performance: 2.3x faster, 15% lower memory usage

Security: 3 security issues fixed, 0 critical findings

Deployment: Rolling update in progress
- Staging: ✅ Complete
- Production: Ready for manual deployment

Support: For issues, contact #support channel

Release notes: https://github.com/ghostforge-ai/ghostforge-ai/releases/tag/v1.2.0
```

---

## Emergency Hotfix Release

For critical production issues:

### Hotfix Branch
```bash
git checkout main
git pull origin main
git checkout -b hotfix/v1.2.1

# Make minimal fix
# Commit with specific message: "hotfix: description"

git push origin hotfix/v1.2.1
# Create PR to main
# Expedited review (1 approval min)
# Merge to main
# Tag v1.2.1 created automatically

# Back-merge to develop
git checkout develop
git pull origin develop
git merge hotfix/v1.2.1
git push origin develop
```

### Hotfix Release Checklist
- [ ] Critical issue confirmed in production
- [ ] Fix identified and minimal
- [ ] Unit tests pass
- [ ] Security checks pass
- [ ] Approval from senior engineer
- [ ] Deployed to staging first
- [ ] Deployed to production
- [ ] Verified fix resolves issue
- [ ] Back-merged to develop
- [ ] Announcement sent

---

## Release Calendar

### Quarterly Releases

- **Q1:** v1.1.0 (January - March)
- **Q2:** v1.2.0 (April - June) ← Current
- **Q3:** v1.3.0 (July - September)
- **Q4:** v2.0.0 (October - December, major version)

### Schedule

- **Minor release:** Every 6 weeks
- **Patch release:** As needed (for fixes)
- **Major release:** Annually

---

**Last Reviewed:** 2026-05-26
