# GhostForge AI - Configuration Files

This directory contains environment and configuration files for different deployment stages of GhostForge AI.

## Environment Configuration Files

### .env.lab
**Purpose:** Lab environment configuration for integration testing and pre-production validation.

**Use Cases:**
- Testing new features before staging
- Integration testing with staging-like infrastructure
- Performance and load testing

**Key Features:**
- Debug mode: **OFF**
- Log level: **INFO**
- Database connection to lab database
- Reduced resource limits compared to production
- Experimental features enabled

**Secrets Required:**
- Database passwords
- Redis passwords
- JWT secrets
- API keys for external services

---

### .env.staging
**Purpose:** Production-like environment for final validation before production deployment.

**Use Cases:**
- Pre-deployment validation
- Feature flag testing
- Performance testing under production-like load
- Backup and recovery testing

**Key Features:**
- Debug mode: **OFF**
- Log level: **WARNING**
- Sentinel-enabled Redis with clustering
- Replicated Qdrant setup (factor: 3)
- Enhanced monitoring and audit logging
- SSL/TLS enabled
- Rate limiting configured

---

### .env.production
**Purpose:** Template and documentation for production environment configuration.

⚠️ **WARNING:** This is a template only. Do NOT use directly in production without updating all CHANGE_ME values.

**Key Features:**
- All secrets marked with `CHANGE_ME_PRODUCTION_*`
- Kubernetes orchestration support
- Blue-green deployment strategy
- Canary deployment support
- Multi-region backup
- High availability configuration
- Compliance modes enabled (HIPAA, GDPR)

---

## Logging Configuration Files

### logging-config.yaml
**Format:** YAML format for Python logging configuration.

**Features:**
- Structured logging with JSON formatter
- Multiple handlers: console, file, error file, syslog, timed rotation
- Module-specific log levels
- Separate loggers for different components

**Usage:**
```python
import logging.config
import yaml

with open('infra/config/logging-config.yaml', 'r') as f:
    config = yaml.safe_load(f)
    logging.config.dictConfig(config)
```

---

### logging-config.json
**Format:** JSON format for Python logging configuration (compatible with `logging.config.dictConfig`).

**Identical to YAML version but in JSON format for environments that prefer JSON over YAML.**

---

## Health Check Configuration

### health-check-config.yaml
**Purpose:** Defines health check intervals, thresholds, and timeouts for all services.

**Monitored Services:**
1. API Service - Main application endpoint
2. Database - PostgreSQL database
3. Redis - Caching layer
4. Qdrant - Vector database
5. Tool Engine - Tool execution engine
6. Model Service - Model provider integration
7. Wazuh - Security monitoring integration
8. Velociraptor - Endpoint response platform integration
9. Metrics Service - Prometheus metrics collection
10. Logging Service - Log aggregation service

---

## Setup Instructions

### Option 1: Using Python Setup Script (Recommended)
```bash
python scripts/setup_config_files.py
```

This script creates all configuration files in `infra/config/` with proper structure.

### Option 2: Manual Setup
1. Create the directory:
   ```bash
   mkdir -p infra/config
   ```

2. Copy example templates from `infra/compose/` and `infra/monitoring/` to `infra/config/` without the `.example` suffix:
   ```bash
   cp infra/compose/.env.lab.example infra/config/.env.lab
   cp infra/compose/.env.staging.example infra/config/.env.staging
   cp infra/monitoring/.env.production.example infra/config/.env.production
   cp infra/kubernetes/logging-config.yaml infra/config/
   cp infra/docker/logging-config.json infra/config/
   cp infra/nginx/health-check-config.yaml infra/config/
   ```

### Integration Guide

#### Docker Compose Usage
```bash
# Development
docker-compose up -f docker-compose.yml

# Lab Testing
docker-compose --env-file infra/config/.env.lab -f docker-compose.yml up

# Staging
docker-compose --env-file infra/config/.env.staging -f docker-compose.prod.yml up
```

#### Kubernetes Deployment
```bash
# Create ConfigMaps from logging configuration
kubectl create configmap logging-config \
  --from-file=infra/config/logging-config.yaml

kubectl create configmap health-check-config \
  --from-file=infra/config/health-check-config.yaml

# Load environment variables from ConfigMap
kubectl create configmap env-staging \
  --from-env-file=infra/config/.env.staging
```

#### Python Application Setup
```python
import os
from dotenv import load_dotenv

# Load environment configuration
env_file = os.getenv('ENV_CONFIG_PATH', '.env.example')
load_dotenv(env_file)

# Configure logging
import logging.config
import yaml

logging_config_path = 'infra/config/logging-config.yaml'
with open(logging_config_path, 'r') as f:
    config = yaml.safe_load(f)
    logging.config.dictConfig(config)
```

---

## Security Best Practices

### Secrets Management
1. **Never commit secrets** - Use `.gitignore` for environment files with secrets
2. **Use external secrets manager** - AWS Secrets Manager, HashiCorp Vault, Azure Key Vault
3. **Rotate secrets regularly** - Implement automated rotation policies
4. **Separate per environment** - Each environment has unique secrets

### Access Control
- Restrict read access to environment files containing secrets
- Use RBAC for accessing ConfigMaps in Kubernetes
- Audit all secret access

---

## Troubleshooting

### Configuration Load Failures
```bash
# Validate YAML syntax
python -m yaml infra/config/logging-config.yaml

# Check environment variables
env | grep APP_ENV

# Verify file permissions
ls -la infra/config/
```

### Health Check Issues
- Check service endpoint accessibility
- Verify network policies and firewall rules
- Review health check logs in `/var/log/ghostforge/health-checks.log`

---

## Contributing

When modifying configuration files:
1. Update corresponding documentation
2. Test in development environment first
3. Validate with lab environment
4. Create PR for review
5. Deploy to staging for validation
6. Schedule production rollout
