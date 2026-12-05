# GhostForge AI - Configuration Files

This directory contains environment and configuration files for different deployment stages.

## Environment Files

- `.env.lab.example` - Lab environment template (copy to `.env.lab`)
- `.env.staging.example` - Staging environment template (copy to `.env.staging`)
- `.env.production.example` - Production template (TEMPLATE ONLY - copy to `.env.production` and update all CHANGE_ME values)

## Logging Configuration

- `logging-config.yaml` - YAML format logging configuration
- `logging-config.json` - JSON format logging configuration (alternative)

## Health Check Configuration

- `health-check-config.yaml` - Service health check intervals and thresholds

## Setup Instructions

### Using Environment Variables
```bash
export $(cat .env.lab | xargs)
source .env.staging
```

### With Docker Compose
```bash
docker-compose --env-file .env.staging up
```

### With Python
```python
from dotenv import load_dotenv
load_dotenv('.env.staging')

import logging.config
import yaml
with open('logging-config.yaml', 'r') as f:
    logging.config.dictConfig(yaml.safe_load(f))
```

## Security Notes

⚠️ **IMPORTANT:** 
- Never commit files with actual secrets
- Use a secrets management system for production
- All CHANGE_ME values must be updated before deployment
- Keep these files out of version control if they contain real secrets

For more details, see the main README.md in the project root.
