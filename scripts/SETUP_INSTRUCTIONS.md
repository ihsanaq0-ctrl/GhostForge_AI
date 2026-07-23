# GhostForge AI - Configuration Files Setup Guide

This guide explains how to set up the configuration files for GhostForge AI across different environments.

## Quick Start

### Automated Setup (Recommended)
Run the Python setup script to organize all configuration files:

```bash
python scripts/setup_config_files.py
```

This script will:
1. Create the `infra/config/` directory
2. Copy configuration files from temporary locations
3. Create a README in the config directory
4. Display setup completion summary

### Manual Setup
If you prefer manual setup, create the directory and copy files:

```bash
# Create directory
mkdir -p infra/config

# Copy environment files
cp infra/compose/.env.lab infra/config/
cp infra/compose/.env.staging infra/config/
cp infra/monitoring/.env.production infra/config/

# Copy logging configuration
cp infra/kubernetes/logging-config.yaml infra/config/
cp infra/docker/logging-config.json infra/config/

# Copy health check configuration
cp infra/nginx/health-check-config.yaml infra/config/
```

## Configuration Files Overview

### Environment Files

#### `.env.lab`
**Location:** `infra/config/.env.lab`
**Purpose:** Lab environment for integration testing and pre-production validation
**Key Settings:**
- APP_ENV=lab
- LOG_LEVEL=INFO
- Debug mode: OFF
- Reduced resource limits
- Experimental features enabled

**What to Update:**
- CHANGE_ME_LAB_DB_PASS - Lab database password
- CHANGE_ME_REDIS_PASS - Lab Redis password
- CHANGE_ME_LAB_JWT_SECRET - JWT secret for lab
- API keys for external services (Wazuh, Velociraptor)

#### `.env.staging`
**Location:** `infra/config/.env.staging`
**Purpose:** Production-like environment for final validation before production
**Key Settings:**
- APP_ENV=staging
- LOG_LEVEL=WARNING
- Debug mode: OFF
- Sentinel-enabled Redis
- Replicated Qdrant (factor: 3)
- SSL/TLS enabled
- Rate limiting: 5000 req/min

**What to Update:**
- All CHANGE_ME_STAGING_* values
- Database, Redis, and service endpoints
- SSL certificates and keys

#### `.env.production`
**Location:** `infra/config/.env.production`
**⚠️ WARNING:** This is a TEMPLATE only
**Purpose:** Documentation and template for production configuration
**Key Settings:**
- APP_ENV=production
- LOG_LEVEL=ERROR
- Debug mode: OFF
- Kubernetes orchestration
- Blue-green deployments
- HIPAA/GDPR compliance enabled

**Before Production Deployment:**
1. Review all CHANGE_ME_PRODUCTION_* placeholders
2. Use a secrets management system (not environment files)
3. Update database and service endpoints
4. Configure SSL/TLS with real certificates
5. Set up backup destinations (S3, etc.)
6. Configure external services

### Logging Configuration Files

#### `logging-config.yaml`
**Location:** `infra/config/logging-config.yaml`
**Format:** YAML (Python logging.config format)
**Features:**
- Structured JSON logging
- Multiple handlers (console, file, syslog, timed rotation)
- Module-specific log levels
- Separate loggers per component

**Log Output Locations:**
- `/var/log/ghostforge/app.log` - Main application log
- `/var/log/ghostforge/error.log` - Errors only
- `/var/log/ghostforge/app-json.log` - JSON formatted logs (daily rotation)
- Syslog: LOG_LOCAL7 facility

**Python Usage:**
```python
import logging.config
import yaml

with open('infra/config/logging-config.yaml', 'r') as f:
    config = yaml.safe_load(f)
    logging.config.dictConfig(config)

logger = logging.getLogger('ghostforge.api')
```

#### `logging-config.json`
**Location:** `infra/config/logging-config.json`
**Format:** JSON (alternative to YAML)
**Identical to YAML version** - choose based on your preference

**Python Usage:**
```python
import logging.config
import json

with open('infra/config/logging-config.json', 'r') as f:
    config = json.load(f)
    logging.config.dictConfig(config)
```

### Health Check Configuration

#### `health-check-config.yaml`
**Location:** `infra/config/health-check-config.yaml`
**Purpose:** Define health check intervals, thresholds, and recovery strategies
**Monitored Services:**
1. API Service (30s interval, 5s timeout)
2. Database (60s interval, 10s timeout)
3. Redis (30s interval, 5s timeout)
4. Qdrant (45s interval, 10s timeout)
5. Tool Engine (30s interval, 8s timeout)
6. Model Service (60s interval, 15s timeout)
7. Wazuh Integration (300s interval)
8. Velociraptor Integration (300s interval)
9. Metrics Service (30s interval)
10. Logging Service (60s interval)

**Auto-Recovery Actions:**
- Service restart with configurable delays
- Database failover to replica
- Operator notification (Syslog, Email, PagerDuty)

**Alert Thresholds:**
- WARNING: 25% failure rate
- CRITICAL: 50% failure rate

**Environment-Specific Settings:**
- Development: Auto-recovery disabled
- Staging: Extended intervals
- Production: Aggressive monitoring with multiple alert channels

## Usage Examples

### Docker Compose

```bash
# Lab environment
docker-compose --env-file infra/config/.env.lab -f docker-compose.yml up

# Staging environment
docker-compose --env-file infra/config/.env.staging -f docker-compose.prod.yml up
```

### Kubernetes

```bash
# Create ConfigMaps from configuration files
kubectl create configmap ghostforge-logging \
  --from-file=infra/config/logging-config.yaml

kubectl create configmap ghostforge-health-checks \
  --from-file=infra/config/health-check-config.yaml

# Create secret for environment variables
kubectl create secret generic ghostforge-env-staging \
  --from-env-file=infra/config/.env.staging
```

### Python Application

```python
from dotenv import load_dotenv
import logging.config
import yaml
import os

# Load environment configuration
env_file = os.getenv('ENV_CONFIG_PATH', 'infra/config/.env.lab')
load_dotenv(env_file)

# Configure logging
with open('infra/config/logging-config.yaml', 'r') as f:
    config = yaml.safe_load(f)
    logging.config.dictConfig(config)

# Now your app can use environment variables and logging
logger = logging.getLogger('ghostforge')
logger.info('Application started')
```

## Security Considerations

### Never Commit Secrets
1. Add to `.gitignore`:
   ```
   infra/config/.env.*
   infra/config/.env.*.local
   ```

2. Use `.gitignore` to exclude environment files:
   ```bash
   echo "infra/config/.env.*" >> .gitignore
   ```

### Use Secrets Management
For production, use one of these systems:
- **AWS Secrets Manager** - AWS native solution
- **HashiCorp Vault** - Enterprise secret management
- **Azure Key Vault** - Azure native solution
- **Google Secret Manager** - GCP native solution

Example with Vault:
```python
import hvac
client = hvac.Client(url='https://vault.example.com')
secret = client.secrets.kv.read_secret_version(path='ghostforge/production')
db_password = secret['data']['data']['db_password']
```

### Access Control
- Restrict file permissions: `chmod 600 infra/config/.env.*`
- Use RBAC for Kubernetes secrets
- Audit all secret access
- Rotate secrets regularly

## Troubleshooting

### Configuration Not Loading
```bash
# Check if files exist
ls -la infra/config/

# Validate YAML syntax
python -m yaml infra/config/logging-config.yaml

# Check environment variables
env | grep APP_ENV
```

### Logging Issues
```bash
# Verify log directory
sudo ls -la /var/log/ghostforge/

# Check permissions
sudo chmod 755 /var/log/ghostforge/
sudo chmod 644 /var/log/ghostforge/*.log

# Review recent logs
tail -f /var/log/ghostforge/app.log
```

### Health Check Failures
1. Verify service endpoints are accessible
2. Check network policies and firewall rules
3. Review health check logs:
   ```bash
   tail -f /var/log/ghostforge/health-checks.log
   ```
4. Check service health manually:
   ```bash
   curl -v http://localhost:8000/health
   ```

## Next Steps

1. **Run the setup script:**
   ```bash
   python scripts/setup_config_files.py
   ```

2. **Review configuration files:**
   ```bash
   cat infra/config/.env.lab
   cat infra/config/logging-config.yaml
   cat infra/config/health-check-config.yaml
   ```

3. **Update secrets:**
   - Replace all `CHANGE_ME_*` values
   - Use proper secrets management for production

4. **Test configuration:**
   ```bash
   docker-compose --env-file infra/config/.env.lab up
   ```

5. **Monitor logs:**
   ```bash
   docker-compose logs -f
   ```

## Additional Resources

- [Main README](../../README.md)
- [Docker Setup Guide](../../README_DOCKER.md)
- [Engineering Standards](../../ENGINEERING_STANDARDS_DELIVERY.md)
- [Infrastructure Documentation](../../DOCKER_INFRASTRUCTURE.md)

## Support

For issues or questions:
1. Check the troubleshooting section above
2. Review log files for error messages
3. Consult the main project README
4. Create an issue in the repository

---

Last updated: 2024
Configuration version: 1.0
