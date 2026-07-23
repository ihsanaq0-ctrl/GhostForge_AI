# GitHub Actions Workflows - Quick Reference

## 📁 File Structure
```
.github/
├── workflows/
│   ├── ci-backend.yml                    ✅ Backend CI Pipeline
│   ├── ci-frontend.yml                   ✅ Frontend CI Pipeline
│   ├── ci-security.yml                   ✅ Security Scanning
│   ├── cd-staging.yml                    ✅ Staging Deployment
│   ├── cd-production.yml                 ✅ Production Deployment
│   ├── infrastructure-validation.yml     ✅ Infrastructure Checks
│   └── README.md                         ✅ Detailed Documentation
├── WORKFLOWS_SETUP.md                    ✅ Setup Guide
└── WORKFLOWS_QUICK_REFERENCE.md         ✅ This File
```

## 🚀 Quick Commands

### Trigger Production Deployment
```bash
# Create release tag
git tag v1.0.0 -m "Release version 1.0.0"
git push origin v1.0.0

# Or manually via GitHub UI:
# Actions → cd-production → Run workflow
```

### Trigger Security Scan
```bash
# Via GitHub CLI
gh workflow run ci-security.yml --ref main

# Or via GitHub UI:
# Actions → Security Scanning → Run workflow
```

### Trigger Infrastructure Validation
```bash
# Push changes to infrastructure files
echo "# test" >> docker-compose.yml
git add docker-compose.yml
git commit -m "Update docker-compose"
git push origin main
```

## 🔐 Secrets Checklist

**⚠️ Must configure before workflows run:**

```bash
# Communication
☐ SLACK_WEBHOOK
☐ SLACK_WEBHOOK_SECURITY
☐ SLACK_WEBHOOK_CRITICAL

# Staging Environment
☐ STAGING_SSH_KEY
☐ STAGING_USER
☐ STAGING_HOST

# Production Environment
☐ PROD_SSH_KEY
☐ PROD_USER
☐ PROD_HOST

# Email
☐ EMAIL_SERVER
☐ EMAIL_PORT
☐ EMAIL_USERNAME
☐ EMAIL_PASSWORD
☐ SECURITY_EMAIL
☐ DEPLOYMENT_EMAIL
```

## 📊 Workflow Triggers

| Workflow | Push | PR | Tags | Schedule | Manual |
|----------|------|-------|------|----------|--------|
| ci-backend | ✅ | ✅ | - | - | - |
| ci-frontend | ✅ | ✅ | - | - | - |
| ci-security | - | - | - | Daily 2 AM | ✅ |
| cd-staging | ✅ (develop) | - | - | - | - |
| cd-production | - | - | v*.*.* | - | ✅ |
| infrastructure-validation | ✅ | ✅ | - | Daily 3 AM | ✅ |

## 🎯 Workflow Status

| Status | Workflow | Expected Duration |
|--------|----------|-------------------|
| ✅ Complete | ci-backend | 8-10 minutes |
| ✅ Complete | ci-frontend | 5-7 minutes |
| ✅ Complete | ci-security | 15-20 minutes |
| ✅ Complete | cd-staging | 12-15 minutes |
| ✅ Complete | cd-production | 20-25 minutes |
| ✅ Complete | infrastructure-validation | 3-5 minutes |

## 💾 File Sizes

| File | Size | Lines |
|------|------|-------|
| ci-backend.yml | 6.1 KB | ~195 |
| ci-frontend.yml | 5.3 KB | ~165 |
| ci-security.yml | 6.4 KB | ~200 |
| cd-staging.yml | 8.2 KB | ~255 |
| cd-production.yml | 11.2 KB | ~350 |
| infrastructure-validation.yml | 10.7 KB | ~335 |
| README.md | 9.7 KB | ~300 |
| WORKFLOWS_SETUP.md | 9.3 KB | ~290 |

## 🔍 Troubleshooting Quick Fixes

### Workflow Not Running
```bash
# Check if file path is correct
ls -la .github/workflows/

# Verify workflow syntax
git ls-files .github/workflows/
```

### SSH Deployment Failed
```bash
# Verify SSH key
ssh-keyscan -H staging.example.com

# Test connection
ssh -i key.pem user@staging.example.com "echo OK"
```

### Tests Failing
```bash
# Run locally first
pytest backend/
npm test  # frontend

# Check Python/Node versions match workflow
python --version
node --version
```

### Secrets Not Working
1. Verify secret name in workflow matches GitHub
2. Check secret value is not empty
3. Test secret in workflow by echoing partial value

## 📞 Key Contacts

| Issue | Who |
|-------|-----|
| Workflow execution | GitHub Actions docs |
| SSH keys | DevOps/Infrastructure team |
| Slack webhooks | Ops team |
| Docker registry | Container team |

## ✨ Next Actions (Priority Order)

1. **🔴 Urgent**
   - [ ] Add all 15 secrets to GitHub
   - [ ] Set up SSH key pairs
   - [ ] Test SSH connections

2. **🟡 High**
   - [ ] Run CI workflows on develop
   - [ ] Test staging deployment
   - [ ] Configure Slack webhooks

3. **🟢 Medium**
   - [ ] Set up email notifications
   - [ ] Enable Codecov integration
   - [ ] Document team procedures

## 🎓 Team Training Topics

**5-minute overview:**
- Where workflows run
- How to trigger them
- Where to find logs

**15-minute deep dive:**
- Each workflow's job
- How to read logs
- Basic troubleshooting

**30-minute hands-on:**
- Create test PR
- Watch CI run
- Review deployment logs

## 📖 Documentation Links

| Document | Purpose |
|----------|---------|
| README.md | Workflow details & usage |
| WORKFLOWS_SETUP.md | Configuration procedures |
| GITHUB_ACTIONS_DELIVERY.md | Complete delivery report |
| Individual workflow files | Detailed step descriptions |

## ⚙️ Configuration Quick Links

**GitHub Settings:**
- Settings → Secrets and variables → Actions
- Settings → Environments → production
- Settings → Branch protection rules
- Settings → Actions → Workflow permissions

**External Services:**
- [Codecov.io](https://codecov.io) - Coverage tracking
- [Docker Hub](https://hub.docker.com) - Container registry
- Slack workspace - Notifications
- SMTP server - Email

## 🎯 Success Criteria

Once workflows are running smoothly:
- ✅ All CI checks pass on pull requests
- ✅ Staging deploys automatically on develop push
- ✅ Production deploys on git tags
- ✅ Security scans run daily
- ✅ Team gets Slack notifications
- ✅ Email alerts on failures
- ✅ Coverage tracked in Codecov
- ✅ GitHub releases created automatically

## 🚨 Emergency Procedures

### Disable Workflows Temporarily
```bash
# Rename workflow file
mv .github/workflows/cd-production.yml .github/workflows/cd-production.yml.disabled
git push origin main
```

### Emergency Deployment (Manual)
```bash
# SSH to production server directly
ssh user@prod.example.com
cd /opt/ghostforge
docker compose pull
docker compose up -d
```

### Rollback to Previous Version
```bash
# Get previous version
git log --oneline | head -5

# Tag previous commit
git tag v1.0.0-rollback COMMIT_SHA
git push origin v1.0.0-rollback

# Or manually deploy previous image
docker pull ghcr.io/org/ghostforge-backend:previous-tag
```

## 📋 Maintenance Checklist (Monthly)

- [ ] Review workflow execution times
- [ ] Check for failed builds
- [ ] Update action versions
- [ ] Review security scan results
- [ ] Verify all notifications working
- [ ] Check log retention settings

## ✅ Deployment Checklist

**Before Production Release:**
1. [ ] All CI checks pass
2. [ ] Security scans complete
3. [ ] Code review approved
4. [ ] Tests passing on all Python/Node versions
5. [ ] Staging deployment successful
6. [ ] Smoke tests passed

**During Production Deployment:**
1. [ ] Monitor Slack notifications
2. [ ] Watch workflow logs
3. [ ] Health checks passing
4. [ ] No error rate spikes
5. [ ] Performance acceptable

**After Production Deployment:**
1. [ ] Confirm release created
2. [ ] Team notified
3. [ ] Close related issues
4. [ ] Update changelog

---

**Last Updated:** 2024
**Version:** 1.0
**Status:** Ready for use
