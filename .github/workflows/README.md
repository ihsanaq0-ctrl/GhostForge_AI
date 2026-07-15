# GitHub Actions Workflows - GhostForge AI

This directory contains production-grade CI/CD workflows for the GhostForge AI project. All workflows follow best practices for security, reliability, and observability.

## 📋 Workflows Overview

### CI Workflows

#### 1. **ci-backend.yml** - Backend Continuous Integration
- **Trigger:** Push/PR to `main`, `develop`, `feature/*` branches (when backend files change)
- **Jobs:**
  - **Lint & Format:** Ruff, Black, MyPy checks
  - **Tests & Coverage:** pytest with coverage reports (Python 3.11, 3.12)
  - **Security Scanning:** Bandit, Semgrep SAST
  - **Docker Build:** Build and push backend image to registry
  - **Notifications:** Slack alerts on completion

**Key Features:**
- Multi-version Python testing for compatibility
- Code coverage tracking with Codecov
- Security scanning with industry-standard tools
- Docker image caching for faster builds
- Automated artifact upload for reports

#### 2. **ci-frontend.yml** - Frontend Continuous Integration
- **Trigger:** Push/PR to `main`, `develop` branches (when frontend files change)
- **Jobs:**
  - **Lint & Format:** ESLint, Prettier
  - **Tests & Build:** Jest with coverage, Next.js build
  - **Security Scan:** npm audit, license compliance
  - **Docker Build:** Build and push frontend image
  - **Notifications:** Slack alerts

**Key Features:**
- Comprehensive JavaScript testing
- Build verification for production readiness
- Dependency vulnerability scanning
- Coverage reporting to Codecov
- Fast build caching

### CD Workflows

#### 3. **cd-staging.yml** - Staging Deployment
- **Trigger:** Push to `develop` branch
- **Jobs:**
  - **Build Backend:** Docker image creation and push
  - **Build Frontend:** Docker image creation and push
  - **Deploy:** SSH deployment to staging server
  - **Smoke Tests:** Health check verification
  - **Integration Tests:** Basic API testing
  - **Notifications:** Deployment status updates

**Key Features:**
- Automated deployment on develop branch changes
- Blue-green deployment strategy ready
- Smoke tests to verify deployment success
- SSH key-based secure authentication
- Deployment summary reporting

#### 4. **cd-production.yml** - Production Deployment
- **Trigger:** Git tags (`v*.*.*`) or manual dispatch
- **Jobs:**
  - **Validate:** Version validation and prerequisites check
  - **Build & Push:** Docker image building with semantic versioning
  - **Deploy:** Production blue-green deployment
  - **Smoke Tests:** Production health verification
  - **Release:** GitHub release creation with changelog
  - **Notifications:** Team alerts and email notifications

**Key Features:**
- Semantic versioning support
- Automated changelog generation
- Blue-green deployment with health checks
- GitHub releases with automated notes
- Critical failure notifications to security channel
- Rollback capability

### Security & Infrastructure Workflows

#### 5. **ci-security.yml** - Security Scanning
- **Trigger:** Daily schedule (2 AM UTC), manual dispatch, on dependency changes
- **Jobs:**
  - **Dependency Scan:** pip-audit, npm audit for vulnerabilities
  - **Container Scan:** Trivy for container image scanning
  - **SAST:** Semgrep security scanning
  - **Secret Scan:** gitleaks for secret detection
  - **License Check:** pip-licenses and license-checker
  - **Notifications:** Security team alerts

**Key Features:**
- Comprehensive dependency vulnerability scanning
- Container image security analysis
- Source code static analysis
- Secret detection in commits
- License compliance checking
- Multiple notification channels for security issues

#### 6. **infrastructure-validation.yml** - Infrastructure Validation
- **Trigger:** Push to branches (on infrastructure files), daily schedule (3 AM UTC), manual
- **Jobs:**
  - **Docker Compose Validation:** Syntax and configuration checks
  - **Environment Files:** .env validation and required variables check
  - **Dockerfiles:** Hadolint linting and best practices
  - **Health Checks:** Endpoint validation
  - **Network Config:** Port and network mapping validation
  - **Volumes:** Storage configuration validation

**Key Features:**
- Automated Docker Compose validation
- Environment file consistency checks
- Dockerfile best practices enforcement
- Health endpoint discovery
- Network configuration verification
- Storage path validation

## 🔐 Security Best Practices

### Secrets Management
All workflows use GitHub Secrets for sensitive data:

```bash
# Required secrets to configure:
SLACK_WEBHOOK              # Slack notifications
SLACK_WEBHOOK_SECURITY     # Security alerts channel
SLACK_WEBHOOK_CRITICAL     # Critical failures channel
GITHUB_TOKEN               # Automatically provided
STAGING_SSH_KEY            # Private SSH key for staging
STAGING_USER               # SSH username for staging
STAGING_HOST               # Staging server hostname
PROD_SSH_KEY               # Private SSH key for production
PROD_USER                  # SSH username for production
PROD_HOST                  # Production server hostname
EMAIL_SERVER               # SMTP server
EMAIL_PORT                 # SMTP port
EMAIL_USERNAME             # SMTP username
EMAIL_PASSWORD             # SMTP password
SECURITY_EMAIL             # Security team email
DEPLOYMENT_EMAIL           # Deployment notifications email
```

### Setup Secrets
1. Navigate to **Settings** > **Secrets and variables** > **Actions**
2. Click **New repository secret**
3. Add each required secret with its value

### SSH Key Setup
For secure deployments:
1. Generate SSH key pairs on staging/production servers
2. Store private key as `STAGING_SSH_KEY` / `PROD_SSH_KEY`
3. Add public key to server's `.ssh/authorized_keys`
4. Ensure proper SSH host keys in `known_hosts`

## 📊 Monitoring & Observability

### Codecov Integration
Coverage reports are automatically sent to Codecov:
- Backend coverage tracked by Python version
- Frontend coverage tracked separately
- Coverage badges available for README

### Slack Notifications
Each workflow sends notifications:
- **Success:** Green checkmark with details
- **Failure:** Red X with error information
- **Fields:** Repository, commit, author, branch, workflow name

### Email Notifications
Production deployments send emails to:
- Deployment team (on success)
- Security team (on security issues)
- Critical alerts on failures

## 🚀 Triggering Workflows

### Automatic Triggers
| Workflow | Trigger |
|----------|---------|
| ci-backend | Push/PR to main, develop, feature/* |
| ci-frontend | Push/PR to main, develop |
| cd-staging | Push to develop |
| cd-production | Git tag v*.*.* |
| ci-security | Daily 2 AM UTC, manual |
| infrastructure-validation | Infrastructure files change, daily 3 AM UTC |

### Manual Triggers
Use GitHub Actions UI or CLI:
```bash
# Trigger production deployment
gh workflow run cd-production.yml \
  --ref main \
  -f environment=production

# Trigger security scan
gh workflow run ci-security.yml --ref main

# Trigger infrastructure validation
gh workflow run infrastructure-validation.yml --ref develop
```

## 📦 Environment Variables

### Build Configuration
```yaml
PYTHON_VERSION: '3.12'
NODE_VERSION: '20'
REGISTRY: ghcr.io
```

### Service Configuration
Docker images are published to:
- Backend: `ghcr.io/your-org/ghostforge-backend`
- Frontend: `ghcr.io/your-org/ghostforge-frontend`

## 🔄 Concurrency & Cancellation

Workflows use concurrency groups to prevent overlapping runs:
- **CI workflows:** Cancel in-progress runs on new push
- **Deployments:** Serialize (no cancellation) to prevent conflicts

## ✅ Health Checks

### Backend Health
- Endpoint: `/health` and `/api/health`
- Timeout: 30 seconds
- Retry: Every 2 seconds

### Frontend Health
- Endpoint: `http://hostname/health`
- Verifies Next.js server responsiveness

### Docker Compose Health
- Services use healthcheck directives
- 10-second startup grace period
- 5-second check interval

## 🐛 Troubleshooting

### Workflow Failures
1. Check **Actions** tab for workflow runs
2. Click failed job to see logs
3. Look for specific error messages
4. Check secrets are configured correctly

### Common Issues

**Docker Login Failed**
- Verify `GITHUB_TOKEN` is configured
- Ensure token has `packages:write` permission

**SSH Deployment Failed**
- Check SSH keys are configured correctly
- Verify host keys with `ssh-keyscan`
- Ensure firewall allows SSH access

**Tests Failing**
- Check Python/Node version compatibility
- Verify all dependencies installed
- Review recent code changes

**Security Scan Issues**
- Update vulnerable dependencies
- Review Semgrep rules for false positives
- Check for secrets in code

## 📚 Additional Resources

- [GitHub Actions Documentation](https://docs.github.com/en/actions)
- [Docker Build Action](https://github.com/docker/build-push-action)
- [Semantic Versioning](https://semver.org/)
- [Blue-Green Deployments](https://martinfowler.com/bliki/BlueGreenDeployment.html)

## 🤝 Contributing

When adding new workflows:
1. Follow naming convention: `purpose-target.yml`
2. Add comprehensive comments
3. Use official actions (docker/*, github/*)
4. Include error handling and notifications
5. Update this README
6. Test in dry-run mode first

## 📞 Support

For workflow issues:
1. Check workflow logs in Actions tab
2. Review secrets configuration
3. Consult GitHub Actions documentation
4. Contact DevOps team
