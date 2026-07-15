# GitHub Actions Workflows - Setup & Configuration Guide

## ✅ Workflows Created Successfully

All 6 production-grade CI/CD workflows have been created in `.github/workflows/`:

### 📝 Files Created

1. ✅ **ci-backend.yml** (6.1 KB)
   - Backend CI pipeline with linting, testing, security scanning, and Docker build

2. ✅ **ci-frontend.yml** (5.3 KB)
   - Frontend CI pipeline with ESLint, Jest, Next.js build, and security scanning

3. ✅ **ci-security.yml** (6.4 KB)
   - Comprehensive security scanning: dependencies, containers, SAST, secrets, licenses

4. ✅ **cd-staging.yml** (8.2 KB)
   - Staging deployment with health checks, smoke tests, and integration tests

5. ✅ **cd-production.yml** (11.2 KB)
   - Production deployment with blue-green strategy, releases, and team notifications

6. ✅ **infrastructure-validation.yml** (10.7 KB)
   - Infrastructure validation: Docker Compose, env files, Dockerfiles, health checks

7. ✅ **README.md** (9.7 KB)
   - Comprehensive workflow documentation and setup guide

---

## 🔧 Required Configuration

### 1. GitHub Secrets (CRITICAL - Must Configure)

Navigate to **Settings → Secrets and variables → Actions** and add:

#### Slack Notifications
```
SLACK_WEBHOOK                # Main notifications channel
SLACK_WEBHOOK_SECURITY       # Security alerts channel
SLACK_WEBHOOK_CRITICAL       # Critical failures (production)
```

#### Staging Environment
```
STAGING_SSH_KEY              # Private SSH key (-----BEGIN...) 
STAGING_USER                 # SSH username (e.g., deploy)
STAGING_HOST                 # Server hostname/IP
```

#### Production Environment
```
PROD_SSH_KEY                 # Private SSH key (-----BEGIN...)
PROD_USER                    # SSH username
PROD_HOST                    # Server hostname/IP
```

#### Email Notifications
```
EMAIL_SERVER                 # SMTP server (e.g., smtp.gmail.com)
EMAIL_PORT                   # SMTP port (e.g., 587)
EMAIL_USERNAME               # SMTP username
EMAIL_PASSWORD               # SMTP password or app password
SECURITY_EMAIL               # Security team email
DEPLOYMENT_EMAIL             # Deployment team email
```

### 2. GitHub Environments (Production)

1. Go to **Settings → Environments**
2. Create environment named **production**
3. Configure deployment branch rules:
   - ✅ Allow deployments from tags: `v*.*.*`

### 3. SSH Key Setup (For Deployments)

#### Generate SSH Keys
```bash
# On your local machine
ssh-keygen -t rsa -b 4096 -f ghostforge-deploy -N ""
```

#### Configure Servers

**Staging Server:**
```bash
# Copy public key to server
cat ~/.ssh/ghostforge-deploy.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

**Production Server:**
```bash
# Same process for production
cat ~/.ssh/ghostforge-deploy.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
```

#### Add to GitHub Secrets
```bash
# Copy private key to clipboard
cat ~/.ssh/ghostforge-deploy

# Paste into STAGING_SSH_KEY and PROD_SSH_KEY secrets
```

### 4. Docker Registry Configuration

Workflows push to `ghcr.io` (GitHub Container Registry):

1. **Authentication:** Uses `GITHUB_TOKEN` (automatic)
2. **Images published:**
   - `ghcr.io/<owner>/ghostforge-backend`
   - `ghcr.io/<owner>/ghostforge-frontend`

### 5. Codecov Integration (Optional)

For coverage reporting:
1. Visit [codecov.io](https://codecov.io)
2. Link GitHub account
3. Enable repository
4. Workflows automatically upload coverage

---

## 🚀 Quick Start

### 1. Initial Setup (One-time)
```bash
# 1. Configure all secrets (see above)
# 2. Test a CI workflow
git push develop

# 3. Watch workflow run
# Go to Actions tab in GitHub
```

### 2. Create a Release/Deploy
```bash
# Create git tag to trigger production deployment
git tag v1.0.0
git push origin v1.0.0
```

### 3. Manual Deployment
```bash
# Go to Actions → cd-production → Run workflow
# Select branch and environment
```

### 4. Monitor Workflows
- **Main:** https://github.com/your-org/your-repo/actions
- **Specific workflow:** Click on workflow name to see run history
- **Pull requests:** Checks appear in PR interface

---

## 📊 Workflow Matrix

| Workflow | Trigger | Files Watched | Platforms |
|----------|---------|---|---|
| **ci-backend** | Push/PR to main, develop, feature/* | backend/**, pyproject.toml, requirements*.txt | Python 3.11, 3.12 |
| **ci-frontend** | Push/PR to main, develop | frontend/**, package*.json | Node 20 |
| **cd-staging** | Push to develop | backend/**, frontend/**, docker-compose.yml | Ubuntu |
| **cd-production** | Git tags v*.*.* or manual | All | Ubuntu |
| **ci-security** | Daily 2 AM UTC or manual | requirements, package, docker-compose | Ubuntu |
| **infrastructure-validation** | Daily 3 AM UTC or on infra changes | docker-compose*.yml, .env*, Dockerfile* | Ubuntu |

---

## 🔒 Security Features

### Built-in Security

✅ **Dependency Scanning**
- Python: pip-audit
- Node: npm audit
- License compliance checking

✅ **Container Security**
- Trivy image scanning
- Hadolint Dockerfile linting
- Image vulnerability reports

✅ **Code Security**
- Semgrep SAST scanning
- gitleaks secret detection
- Bandit Python security analysis

✅ **Secret Management**
- No secrets in code
- SSH key-based deployments
- GitHub Secrets for credentials

### Best Practices Enforced

✅ Artifact signing (ready for implementation)
✅ Dependency pinning in Dockerfiles
✅ Health checks on deployments
✅ Blue-green deployment strategy
✅ Failure notifications

---

## 📈 Monitoring & Alerts

### Slack Notifications
- ✅ Sent on workflow completion
- ✅ Color-coded (green=success, red=failure)
- ✅ Includes commit info, author, branch
- ✅ Critical failures to dedicated channel

### Email Notifications
- ✅ Production deployment success
- ✅ Security findings
- ✅ Critical failures

### Coverage Reports
- ✅ Sent to Codecov
- ✅ Per-component tracking
- ✅ Historical trend analysis

---

## 🧪 Testing Workflows Before Production

### Dry-Run on Feature Branch
```bash
git checkout -b test-workflow
# Modify .github/workflows/test-workflow.yml
git push origin test-workflow
# Workflows run but don't deploy
```

### Manual Workflow Run
```bash
# Via GitHub UI
# Actions → Workflow → Run workflow
```

### Debug Mode
Add to workflow step:
```yaml
- name: Enable debug logging
  run: echo "ACTIONS_STEP_DEBUG=true" >> $GITHUB_ENV
```

---

## 🔄 Common Maintenance Tasks

### Update Python/Node Versions
Edit workflow files:
```yaml
# ci-backend.yml
PYTHON_VERSION: '3.12'

# ci-frontend.yml
NODE_VERSION: '20'
```

### Add New Security Checks
Edit `ci-security.yml` and add steps to relevant job.

### Modify Deployment Steps
Edit `cd-staging.yml` or `cd-production.yml` deploy jobs.

### Change Notification Channels
Update Slack webhook secrets with new URLs.

---

## 🐛 Troubleshooting

### Workflow Not Running
1. ✅ Check branch/tag name matches trigger
2. ✅ Verify file paths in `paths:` filters
3. ✅ Ensure push includes watched files
4. ✅ Check `.github/workflows/` folder exists

### Deployment Failing
1. ✅ Verify SSH keys are correct
2. ✅ Check target server is reachable
3. ✅ Review SSH host key issues
4. ✅ Check firewall rules

### Tests Failing
1. ✅ Run tests locally first
2. ✅ Check Python/Node versions
3. ✅ Review recent dependency changes
4. ✅ Check environment variables

### Secrets Not Working
1. ✅ Verify secret name exactly matches workflow
2. ✅ Check secret value is not empty
3. ✅ Ensure secret is in correct repository
4. ✅ Try regenerating secret

### Docker Build Failures
1. ✅ Check Dockerfile syntax
2. ✅ Verify base images are available
3. ✅ Review Docker build logs
4. ✅ Check registry authentication

---

## 📚 Additional Documentation

- [Workflow Documentation](./README.md) - Detailed workflow descriptions
- [GitHub Actions Docs](https://docs.github.com/en/actions) - Official documentation
- [Docker Build Action](https://github.com/docker/build-push-action) - Docker push reference
- [SSH Deploy Action](https://github.com/appleboy/ssh-action) - SSH deployment details

---

## ✨ Next Steps

1. **✅ Configure Secrets** (15 min)
   - Add all secrets to GitHub
   - Set up SSH keys

2. **✅ Test CI Workflows** (10 min)
   - Push to develop branch
   - Verify backend/frontend CI runs

3. **✅ Test Staging Deployment** (20 min)
   - Configure staging server SSH access
   - Push to develop to trigger deployment

4. **✅ Test Production Deployment** (20 min)
   - Create git tag v0.1.0
   - Monitor production deployment

5. **✅ Set Up Monitoring** (15 min)
   - Configure Slack webhooks
   - Add email notifications

---

## 🎯 Success Checklist

- [ ] All secrets configured
- [ ] CI workflows run on push
- [ ] Security scanning passes
- [ ] Staging deployment works
- [ ] Production deployment ready
- [ ] Team notifications configured
- [ ] Rollback procedure tested
- [ ] Documentation reviewed

---

**Status:** ✅ All workflows ready for use

**Last Updated:** 2024
**Version:** 1.0
