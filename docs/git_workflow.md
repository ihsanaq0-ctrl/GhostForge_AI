# Git Workflow Standards for GhostForge AI

**Version:** 1.0  
**Last Updated:** 2026-05-26  
**Owner:** Engineering Lead

---

## Table of Contents

1. [Branching Strategy](#branching-strategy)
2. [Commit Message Standards](#commit-message-standards)
3. [Pull Request Process](#pull-request-process)
4. [Code Review Guidelines](#code-review-guidelines)
5. [Merge Strategy](#merge-strategy)
6. [Tag and Release](#tag-and-release)

---

## Branching Strategy

GhostForge AI uses **Git Flow** with slight modifications for security and CI/CD integration.

### Branch Types

#### `main` - Production-Ready Code
- **Protection Level:** Maximum
- **Deployment:** Production environments
- **Merge Source:** Only from `release/*` and hotfix branches
- **Requirements:**
  - All checks passing (tests, security scans, linting)
  - Minimum 2 approvals for release branches, 1 for hotfixes
  - CODEOWNERS approval required
  - No direct commits allowed
  - Automatic deployment to production after merge

#### `develop` - Integration Branch
- **Protection Level:** High
- **Deployment:** Staging/lab environments
- **Merge Source:** From feature branches, release branches (back-merge)
- **Requirements:**
  - All automated checks passing
  - Minimum 1 approval
  - No critical security findings
  - No hardcoded secrets

#### `feature/*` - Feature Development
- **Naming:** `feature/agent-safety-approval` or `feature/PROJ-123-auth-migration`
- **Source:** Branch from `develop`
- **Merge Back:** To `develop` via PR
- **Deletion:** After merge
- **Naming Convention:**
  - Descriptive, lowercase, kebab-case
  - Include ticket ID if applicable
  - Max 60 characters
  - Examples:
    - `feature/workflow-approval-gates`
    - `feature/PROJ-456-soc-agent-enhancements`
    - `feature/memory-semantic-search`

```bash
# Create feature branch
git checkout develop
git pull origin develop
git checkout -b feature/my-feature-name

# Keep updated with develop
git fetch origin
git rebase origin/develop

# Push to create PR
git push origin feature/my-feature-name
```

#### `fix/*` - Bug Fixes
- **Naming:** `fix/auth-token-validation` or `fix/PROJ-789-memory-leak`
- **Source:** Branch from `develop`
- **Merge Back:** To `develop` via PR
- **Same workflow as feature branches**

```bash
git checkout develop
git pull origin develop
git checkout -b fix/critical-security-issue
# Make changes
git push origin fix/critical-security-issue
```

#### `hotfix/*` - Production Hotfixes
- **Naming:** `hotfix/PROJ-999-production-patch`
- **Source:** Branch from `main`
- **Merge:** To both `main` and `develop`
- **Requirements:** Express review (1 approval), immediate test validation
- **Use Only For:** Critical production issues

```bash
# ONLY for production issues
git checkout main
git pull origin main
git checkout -b hotfix/critical-prod-issue

# After merge to main (auto-deploy to prod)
# Then merge back to develop to prevent regression
git checkout develop
git pull origin develop
git merge hotfix/critical-prod-issue
git push origin develop
```

#### `release/*` - Release Preparation
- **Naming:** `release/v1.2.0` or `release/1.2.0-beta.1`
- **Source:** Branch from `develop`
- **Merge:** To `main` (triggers deployment), back-merge to `develop`
- **Activities:**
  - Bump version numbers
  - Update CHANGELOG
  - Security audit
  - Final testing
  - Merge to main creates tag
  - Workflow auto-tags and deploys

```bash
git checkout develop
git pull origin develop
git checkout -b release/v1.2.0

# Bump versions, update docs
# Commit changes with message "chore: prepare release v1.2.0"

git push origin release/v1.2.0
# Create PR to main
# After merge, tag is created automatically
```

#### `docs/*` - Documentation
- **Naming:** `docs/security-architecture` or `docs/deployment-guide`
- **Source:** Can branch from `main` or `develop`
- **Review:** 1 approval
- **Examples:**
  - `docs/api-reference`
  - `docs/architecture-decision-record-001`
  - `docs/threat-modeling-guide`

### Branch Protection Rules

**For `main` branch:**
```
- Require pull request reviews before merging: YES
  - Number of required reviewers: 2
  - Require review from code owners: YES
  - Dismiss stale reviews: YES
  
- Require status checks to pass: YES
  - Require branches to be up to date: YES
  - Required checks:
    - Backend Lint (Ruff)
    - Backend Format (Black)
    - Backend Type Check (MyPy)
    - Backend Tests (Pytest)
    - Backend Security (Semgrep, Bandit)
    - Frontend Lint (ESLint)
    - Frontend Type Check (TypeScript)
    - Frontend Tests (Jest)
    - Docker Build (validate no secrets)
    - SAST Scan
    - Dependency Check
    - Secret Scan
    - Container Scan
    
- Restrict who can push: YES
  - Allow only admin enforcement
  
- Include administrators: YES
  - Admins must also pass checks
  
- Allow auto-merge: NO
  - Manual merge required for audit trail
  
- Allow deletion: NO
```

**For `develop` branch:**
```
- Require pull request reviews: YES
  - Number of required reviewers: 1
  - Require CODEOWNERS: NO
  - Dismiss stale reviews: YES
  
- Require status checks: YES
  - Require branches up to date: YES
  - Required checks: Same as main
  
- Restrict who can push: NO
  - Direct push disabled
  
- Allow auto-merge: NO
```

---

## Commit Message Standards

### Format

GhostForge AI uses **Conventional Commits** with required trailers for security and collaboration.

```
<type>(<scope>): <subject>

<body>

<footer>
```

### Type

Required. Must be one of:

- **feat** - New feature
- **fix** - Bug fix
- **docs** - Documentation changes
- **style** - Code style (formatting, semicolons, etc.)
- **refactor** - Code refactoring without feature/fix
- **perf** - Performance improvements
- **test** - Test additions/modifications
- **chore** - Build, CI/CD, dependency updates
- **security** - Security fix or hardening
- **audit** - Audit logging additions

### Scope

Optional but recommended. Narrow scope to a specific area:

- `auth`
- `workflow`
- `agent:soc`
- `agent:dfir`
- `agent:safety`
- `approval`
- `memory`
- `memory:vector`
- `memory:semantic`
- `tool:execution`
- `sandbox`
- `integration:wazuh`
- `integration:velociraptor`
- `api`
- `api:auth`
- `ui:dashboard`
- `ui:workflow`
- `logging`
- `db:migration`
- `infra:docker`
- `ci`

### Subject

- Imperative, present tense ("add" not "added" or "adds")
- Don't capitalize first letter
- No period (.) at the end
- Maximum 50 characters
- Describe what the commit does, not what you did

### Body

- Wrap at 72 characters
- Explain **what** and **why**, not how
- Separate from subject with blank line
- Reference related issues: `Fixes #123` or `Relates to #456`

### Footer

**Mandatory footers:**

```
Signed-off-by: Name <email@example.com>
Co-authored-by: Colleague Name <colleague@example.com>
```

**For security changes:**
```
Security-Impact: <description>
Reviewed-By: <security-reviewer>
```

**For breaking changes:**
```
BREAKING CHANGE: <description>
```

### Examples

**Good commits:**

```
feat(agent:soc): implement alert enrichment with IOC lookup

Add IOC enrichment to SOC agent for automatic threat intelligence
lookup during alert triage. Integrates with MISP and OTX APIs with
fallback handling.

Fixes #234
Signed-off-by: John Doe <john@example.com>
Co-authored-by: Jane Smith <jane@example.com>
```

```
security(auth): prevent JWT token leakage in error responses

Audit logs showed tokens appearing in error messages during auth
failures. Implement secure error response that doesn't expose JWT
payload or signature.

Security-Impact: HIGH
Reviewed-By: Security Lead <security@example.com>
Signed-off-by: John Doe <john@example.com>
```

```
fix(memory:vector): correct embedding distance calculation

Vector similarity was using L2 distance instead of cosine similarity,
causing incorrect memory retrieval ranking. Update Qdrant query config.

Fixes #567
Signed-off-by: John Doe <john@example.com>
```

```
chore(ci): add SAST scanning to GitHub Actions workflow

Configure Semgrep to run on all PRs for Python and TypeScript code.
Fail pipeline if critical security issues detected.

Signed-off-by: DevOps Team <devops@example.com>
```

```
docs: update security architecture threat model

Add new threat model documentation covering AI model injection
attacks and memory poisoning scenarios with mitigation strategies.

Signed-off-by: Security Architect <architect@example.com>
```

```
test(approval): add tests for risk-level authorization gates

Add comprehensive test suite for approval system testing all
permission combinations for low/medium/high/critical risk levels.

Signed-off-by: John Doe <john@example.com>
```

### Git Commit Template

Create `.gitmessage` in repository root:

```
# <type>(<scope>): <subject>
#
# <body>
#
# <footer>
#
# Type: feat, fix, docs, style, refactor, perf, test, chore, security, audit
# Scope: auth, workflow, agent:*, approval, memory, tool, etc.
# Subject: Imperative, present tense, <50 characters, no period
# Body: Explain what and why (not how), wrap at 72 characters
# Footer: Include Signed-off-by, Co-authored-by, Security-Impact if needed

```

Configure Git to use template:
```bash
git config commit.template .gitmessage
```

---

## Pull Request Process

### PR Naming

Follow format: `[type/scope] Description`

- `[feature/auth] Implement API key authentication`
- `[fix/memory] Correct vector similarity calculation`
- `[security/sandbox] Add container escape prevention`
- `[docs/release] Update deployment guide for v1.2.0`

### PR Template

`.github/pull_request_template.md`:

```markdown
## Description
Brief description of changes

## Type
- [ ] Feature
- [ ] Bug fix
- [ ] Security enhancement
- [ ] Documentation
- [ ] Refactoring
- [ ] Performance improvement

## Related Issue
Fixes #(issue number) or Relates to #(issue number)

## Changes Made
- Change 1
- Change 2
- Change 3

## Security Considerations
- [ ] No hardcoded secrets
- [ ] Input validation added
- [ ] RBAC checks enforced
- [ ] Audit logging implemented
- [ ] No sensitive data in logs

## Testing
- [ ] Unit tests added/updated
- [ ] Integration tests added
- [ ] Tests pass locally
- [ ] Security tests passing

## Documentation
- [ ] README updated
- [ ] API docs updated
- [ ] Architecture ADR updated (if major change)
- [ ] CHANGELOG updated

## Checklist
- [ ] Code follows development standards
- [ ] Code is well commented
- [ ] Tests added/updated
- [ ] Documentation updated
- [ ] No breaking changes (or BREAKING CHANGE documented)
- [ ] Reviewed security checklist

## Screenshots (if applicable)
For UI changes, include before/after screenshots
```

### PR Requirements

**Before requesting review:**
- [ ] Branch is up to date with develop
- [ ] All local tests pass
- [ ] All linting checks pass
- [ ] No hardcoded secrets
- [ ] Commits are clean and descriptive
- [ ] PR description is complete

**For all PRs:**
1. Assign yourself as assignee
2. Add appropriate labels:
   - `type/feature`, `type/fix`, `type/security`, `type/docs`
   - `priority/low`, `priority/medium`, `priority/high`
   - `area/backend`, `area/frontend`, `area/agents`, `area/security`
   - `security/review-required` (for security changes)

**For security-related PRs:**
- [ ] Include threat model analysis
- [ ] Document security impact
- [ ] Request security team review
- [ ] Include audit logging verification
- [ ] Link to security issue tracker if applicable

---

## Code Review Guidelines

### Reviewer Responsibilities

**As a reviewer, check:**

1. **Correctness**
   - Does the code do what it claims?
   - Are there logical errors?
   - Are edge cases handled?
   - Are error conditions managed?

2. **Security** (See Code Review Checklist)
   - No hardcoded secrets
   - Input validation present
   - RBAC checks enforced
   - No SQL injection risks
   - Audit logging implemented
   - No sensitive data leaks

3. **Standards Compliance**
   - Follows naming conventions
   - Type hints present and correct
   - Code style consistent
   - Documentation adequate
   - Tests sufficient

4. **Performance**
   - No N+1 queries
   - Appropriate caching
   - No memory leaks
   - Scalability concerns addressed

5. **Maintainability**
   - Code is readable
   - Comments explain "why", not "what"
   - Complexity is reasonable
   - No duplication

### Review Comments

**Use suggestions, not demands:**

```markdown
# Good - Educational, constructive
Consider using `asyncio.gather()` here instead of sequential awaits
for better performance. This would parallelize the requests to
Wazuh and MISP APIs.

# Good - Clear concern with reason
I'm concerned about the database query here. This could cause N+1
queries if multiple agents call it. Consider eager loading related
data or using a different approach.

# Poor - Demanding without reason
Change this to use async/await
```

**Be encouraging:**
```markdown
Love the comprehensive error handling here! Really thorough work
managing all the edge cases around token expiration.
```

### Response to Feedback

- Acknowledge feedback even if you disagree
- Ask for clarification if unclear
- Explain your reasoning if keeping original approach
- Follow up with changes

```markdown
@reviewer Great catch! I didn't consider that race condition.
I've updated the code to use a database transaction to ensure
atomicity. Check the new version at lines 45-67.
```

---

## Merge Strategy

### Squash vs. Merge vs. Rebase

**GhostForge AI uses: SQUASH for feature/fix branches, MERGE for release branches**

#### Squash Merge (Feature → Develop)
```bash
# Combine all commits into one
git checkout develop
git pull origin develop
git merge --squash feature/my-feature
git commit -m "feat(scope): feature description"
git push origin develop
```

**Advantages:**
- Clean git history
- Single commit per feature (easy to revert)
- Commit message becomes PR summary

#### Merge (Release → Main)
```bash
# Preserve commit history
git checkout main
git pull origin main
git merge --no-ff release/v1.2.0
git push origin main
```

**Advantages:**
- Preserves development history
- Clear merge commits
- Release history is traceable

#### Never Rebase
- ❌ Don't rebase on develop
- ❌ Don't rebase shared branches
- ❌ Rebase can cause issues with CI/CD
- ✅ Local rebasing is okay (before PR)

### Pre-Merge Checklist

Before merging ANY PR:

- [ ] All CI checks passing
- [ ] Minimum required approvals obtained
- [ ] No merge conflicts
- [ ] Commits are squashed (if feature/fix)
- [ ] Commit message follows standards
- [ ] Branch is up to date
- [ ] No duplicate PRs
- [ ] All conversations resolved

### Merge Process

**Via GitHub (Recommended):**

1. Click "Squash and Merge" button
2. Verify commit message
3. Include PR number in description: `Merge PR #234`
4. Confirm merge
5. Delete branch when prompted

**Via CLI:**

```bash
# Feature branch to develop (squash)
git checkout develop
git pull origin develop
git merge --squash feature/my-feature
git commit -m "feat(scope): description (#234)"
git push origin develop

# Clean up
git branch -d feature/my-feature
git push origin --delete feature/my-feature
```

---

## Tag and Release

### Semantic Versioning

GhostForge AI uses **Semantic Versioning**: `MAJOR.MINOR.PATCH`

- **MAJOR**: Breaking changes, incompatible API changes
- **MINOR**: New features, backward compatible
- **PATCH**: Bug fixes, patches

Examples:
- `v1.0.0` - First release
- `v1.1.0` - New features added
- `v1.1.1` - Bug fixes
- `v2.0.0` - Breaking changes (major version bump)

Pre-releases: `v1.0.0-beta.1`, `v1.0.0-rc.1`

### Creating Releases

**Automatic (Recommended):**
1. Create PR for release branch (`release/v1.2.0`)
2. Update version numbers and CHANGELOG
3. Merge to main
4. GitHub Actions automatically:
   - Creates tag `v1.2.0`
   - Creates release notes
   - Builds and pushes Docker images
   - Deploys to production
   - Back-merges to develop

**Manual:**
```bash
# Create release commit
git checkout main
git pull origin main
git tag -a v1.2.0 -m "Release version 1.2.0"
git push origin v1.2.0

# GitHub Actions deployment triggered automatically
```

### CHANGELOG Standards

`CHANGELOG.md`:

```markdown
# Changelog

All notable changes to GhostForge AI are documented in this file.

## [1.2.0] - 2026-05-26

### Added
- Semantic memory search with vector similarity
- Approval workflow for high-risk tools
- Integration with Velociraptor DFIR platform

### Changed
- Refactored agent orchestrator for better state management
- Improved error messages in API responses

### Fixed
- Security issue with JWT token exposure in logs (#234)
- Memory leak in background workers

### Security
- Added input validation for all user-facing APIs
- Implemented rate limiting for tool execution

## [1.1.0] - 2026-04-20

...
```

---

## Git Configuration

### Global Config

```bash
# Set identity
git config --global user.name "Your Name"
git config --global user.email "your.email@company.com"

# Set default branch
git config --global init.defaultBranch main

# Use https
git config --global url."https://github.com/".insteadOf git://github.com/

# Better diffs
git config --global diff.colorMoved zebra

# Require signatures (optional but recommended)
git config --global commit.gpgsign true
git config --global user.signingkey <YOUR_KEY_ID>
```

### Repository Config

`.gitignore` - Already configured, but includes:
- `.env` files
- `*.pem`, `*.key` files
- `venv/`, `node_modules/`
- Build artifacts
- IDE files

`.gitattributes`:
```
* text=auto
*.py text eol=lf
*.js text eol=lf
*.ts text eol=lf
*.md text eol=lf

# Binary files
*.png binary
*.jpg binary
*.pdf binary
*.zip binary
```

---

## References

- [Commit Standards Detailed](./git_workflow.md)
- [Development Standards](./development_standards.md)
- [Conventional Commits](https://www.conventionalcommits.org/)
- [Git Flow](https://nvie.com/posts/a-successful-git-branching-model/)

---

**Last Reviewed:** 2026-05-26  
**Next Review:** 2026-11-26
