# GhostForge AI - Configuration Quick Reference

## 🚀 Quick Start

```bash
# 1. Run setup script (creates infra/config/ directory)
python scripts/setup_config_files.py

# 2. Review files
ls -la infra/config/

# 3. Update secrets (replace CHANGE_ME_* values)
# Edit .env files with actual configuration

# 4. Test with Docker Compose
docker-compose --env-file infra/config/.env.lab up
```

## 📁 File Locations

After running setup script, files will be organized in `infra/config/`:

```
infra/config/
├── .env.lab                    # Lab environment
├── .env.staging                # Staging environment
├── .env.production             # Production template
├── logging-config.yaml         # YAML logging config
├── logging-config.json         # JSON logging config
├── health-check-config.yaml    # Health check config
└── README.md                   # Configuration documentation
```

## 🔧 Environment Selection

### Development/Local
```bash
# Use .env.example (included in repo)
docker-compose up
```

### Lab Testing
```bash
docker-compose --env-file infra/config/.env.lab -f docker-compose.yml up
```

### Staging
```bash
docker-compose --env-file infra/config/.env.staging -f docker-compose.prod.yml up
```

### Production
```bash
# Use Kubernetes + Secrets Manager (not environment files)
kubectl apply -f deployments/production/
```

## 📋 Environment Configuration Checklist

### Before Lab Deployment
- [ ] Update `CHANGE_ME_LAB_*` database password
- [ ] Update `CHANGE_ME_*` Redis password
- [ ] Update `CHANGE_ME_*` JWT secret
- [ ] Verify API endpoints for external services
- [ ] Review LOG_LEVEL (set to INFO)

### Before Staging Deployment
- [ ] Update all `CHANGE_ME_STAGING_*` values
- [ ] Configure database endpoints
- [ ] Setup Redis Sentinel hosts
- [ ] Configure SSL/TLS certificates
- [ ] Update external service endpoints
- [ ] Review LOG_LEVEL (set to WARNING)

### Before Production Deployment
- [ ] DO NOT use .env file - use Secrets Manager
- [ ] Update all `CHANGE_ME_PRODUCTION_*` values in Secrets Manager
- [ ] Configure Kubernetes resources
- [ ] Setup blue-green deployment strategy
- [ ] Configure backup destinations (S3)
- [ ] Enable monitoring (Prometheus, ELK)
- [ ] Setup alerts (PagerDuty, Slack)
- [ ] Review LOG_LEVEL (set to ERROR)

## 🔒 Security Checklist

### Local Development
- [ ] Use `.env.example` or `.env.lab`
- [ ] Never commit `.env*` files with secrets
- [ ] Use local-only passwords

### Staging
- [ ] Update all secrets from .env.staging
- [ ] Enable SSL/TLS
- [ ] Setup audit logging
- [ ] Enable rate limiting
- [ ] Configure monitoring

### Production
- [ ] Use AWS Secrets Manager (or similar)
- [ ] Enable HIPAA/GDPR compliance modes
- [ ] Configure multi-region backup
- [ ] Enable all monitoring and alerting
- [ ] Implement blue-green deployments
- [ ] Setup disaster recovery procedures

## 📝 Common Tasks

### Change Log Level
```bash
# Lab: Edit .env.lab
LOG_LEVEL=DEBUG  # More verbose

# Staging: Edit .env.staging
LOG_LEVEL=INFO   # Standard

# Production: Edit secrets
LOG_LEVEL=ERROR  # Less verbose
```

### Update Database Connection
```bash
# Lab environment
DATABASE_URL=postgresql://user:pass@host:5432/db

# Staging environment (with SSL)
DATABASE_URL=postgresql://user:pass@host:5432/db?sslmode=require

# Production (multi-host for HA)
DATABASE_URL=postgresql://user:pass@host1,host2,host3:5432/db?sslmode=require
```

### Update Model Provider
```bash
# Local (Ollama)
MODEL_PROVIDER=local
OLLAMA_BASE_URL=http://localhost:11434

# Remote API
MODEL_PROVIDER=remote
MODEL_ENDPOINT=https://api.provider.com
MODEL_API_KEY=your_api_key
```

## 🐛 Troubleshooting

### Configuration not loading
```bash
# Check file exists
ls -la infra/config/.env.lab

# Validate syntax
python -c "from dotenv import load_dotenv; load_dotenv('infra/config/.env.lab')"
```

### Logging not working
```bash
# Check permissions
mkdir -p /var/log/ghostforge
chmod 755 /var/log/ghostforge

# Test logging config
python -m yaml infra/config/logging-config.yaml
```

### Services not starting
```bash
# Check health endpoint
curl http://localhost:8000/health

# Review logs
docker-compose logs -f app

# Check database connection
curl postgresql://user:pass@host:5432/db
```

## 📚 Documentation

| Document | Location | Purpose |
|----------|----------|---------|
| Full Setup Guide | `scripts/SETUP_INSTRUCTIONS.md` | Complete setup instructions |
| Config Details | `infra/config/README.md` | Configuration file documentation |
| Summary Report | `CONFIG_SETUP_SUMMARY.md` | Setup summary and overview |
| Main README | `README.md` | Project overview |
| Docker Guide | `README_DOCKER.md` | Docker setup and usage |

## 🔄 Workflow

### Development → Lab → Staging → Production

```
Development
    ↓
   (test locally with .env.example)
    ↓
Lab Testing
    ↓
   (docker-compose --env-file .env.lab)
    ↓
Staging Validation
    ↓
   (docker-compose --env-file .env.staging)
    ↓
Production Deployment
    ↓
   (kubectl apply with Secrets Manager)
```

## 💡 Best Practices

1. **Always use setup script** - Ensures proper file organization
2. **Never commit secrets** - Use .gitignore for .env files
3. **Use secrets manager** - AWS, Vault, or Azure for production
4. **Test locally first** - Always test .env.lab before staging
5. **Review changes** - Always review configuration updates
6. **Keep backups** - Backup configuration files safely
7. **Rotate secrets** - Update passwords/keys regularly
8. **Monitor logs** - Monitor health-check and application logs

## 📞 Support

### Resources
- Detailed setup guide: `scripts/SETUP_INSTRUCTIONS.md`
- Configuration documentation: `infra/config/README.md`
- Project README: `README.md`

### Common Commands
```bash
# View setup script
cat scripts/setup_config_files.py

# Test Docker Compose
docker-compose config

# Check logging config
python -m yaml infra/config/logging-config.yaml

# List all configs
ls -la infra/config/
```

---

**For complete details, see `scripts/SETUP_INSTRUCTIONS.md`**
