# GhostForge AI — Deployment Guide

> **Audience:** System administrators and DevOps engineers.
> **Last updated:** July 2026

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Quick Start (Docker Compose)](#2-quick-start-docker-compose)
3. [Configuration](#3-configuration)
4. [Production Deployment](#4-production-deployment)
5. [Kubernetes Deployment](#5-kubernetes-deployment)
6. [Local Tools](#6-local-tools)
7. [Ollama Setup](#7-ollama-setup)
8. [Backup & Restore](#8-backup--restore)
9. [Monitoring](#9-monitoring)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. Prerequisites

### Minimum Requirements

| Resource | Minimum | Recommended |
|----------|---------|-------------|
| CPU | 2 cores | 4+ cores |
| RAM | 4 GB | 8+ GB (16 GB with Ollama) |
| Disk | 20 GB free | 50+ GB |
| Docker | 24+ | Latest |
| Docker Compose | v2.20+ | Latest |

### Required Software

- **Docker** — [Install Docker](https://docs.docker.com/engine/install/)
- **Docker Compose** — included with Docker Desktop, or install separately
- **Git** — to clone the repository
- **Python 3.12** — for local tool execution and the backend (if not using Docker)

### Optional Software

- **Ollama** — local LLM for natural language understanding
- **Nmap** — network scanning (local tool)
- **Nuclei** — vulnerability scanning (local tool)
- **YARA** — malware pattern matching (local tool)
- **Volatility 3** — memory forensics (local tool)

---

## 2. Quick Start (Docker Compose)

The fastest way to get GhostForge AI running is with Docker Compose.
This starts all core services: PostgreSQL, Redis, Qdrant, backend API,
frontend UI, and optionally Ollama.

### Step 1: Clone the repository

```bash
git clone https://github.com/ghostforge-ai/ghostforge-ai.git
cd ghostforge-ai
```

### Step 2: Configure environment

```bash
cp .env.docker .env
# Edit .env to set your SECRET_KEY (min 32 characters):
#   SECRET_KEY="your-random-secret-key-at-least-32-chars-long"
```

### Step 3: Start the stack

```bash
docker compose up -d
```

This starts:
- `postgres` — main database (port 5432)
- `redis` — cache and queue (port 6379)
- `qdrant` — vector database (ports 6333, 6334)
- `backend` — FastAPI server (port 8000)
- `frontend` — Next.js UI (port 3000)
- `nginx` — reverse proxy with TLS (ports 80, 443)
- `ollama` — local LLM (port 11434, if configured)

### Step 4: Verify everything is running

```bash
docker compose ps
make health
```

### Step 5: Access the platform

Open your browser to `https://localhost` (the nginx proxy terminates TLS
with self-signed dev certificates — expect a browser warning).

Log in with the default admin credentials:
- **Email:** `admin@ghostforge.io`
- **Password:** `admin123!`

---

## 3. Configuration

### Environment Variables

All configuration is done through environment variables in your `.env` file.
The key settings:

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | *(required)* | JWT signing key — **must be 32+ chars** |
| `ENVIRONMENT` | `local` | `local`, `lab`, `staging`, or `production` |
| `DEBUG` | `false` | Enable debug mode (exposes /docs, stack traces) |
| `DATABASE_URL` | *(auto)* | PostgreSQL connection string |
| `REDIS_URL` | *(auto)* | Redis connection string |
| `QDRANT_URL` | *(auto)* | Qdrant connection string |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Ollama server URL |
| `OLLAMA_ENABLED` | `true` | Enable LLM-powered chatbot |
| `MODEL_PROVIDER` | `local` | `local` (Ollama) or `mock` (regex-only) |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed CORS origins |
| `LOG_LEVEL` | `INFO` | Logging verbosity |

### TLS Certificates

For development, self-signed certificates are provided in `infra/certs/`:

```bash
# To regenerate (if needed):
bash infra/certs/generate-dev-certs.sh
```

For production, replace with Let's Encrypt or CA-signed certificates:

```bash
# Using certbot:
certbot --nginx -d your-domain.com

# Or mount your own certs as volumes in docker-compose.yml:
#   - /path/to/your-cert.crt:/etc/nginx/certs/ghostforge-dev.crt:ro
#   - /path/to/your-key.key:/etc/nginx/certs/ghostforge-dev.key:ro
```

---

## 4. Production Deployment

### Docker Swarm / Compose (single-node)

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d
```

The production override:
- Removes source code volume mounts
- Removes direct port bindings (expects nginx reverse proxy)
- Sets replicas: backend=3, frontend=2
- Enables resource limits and reservations
- Configures JSON-file logging with rotation (10 MB, 3 files)

### Required production overrides

| Setting | Production Value | Why |
|---------|-----------------|-----|
| `SECRET_KEY` | Random 64+ chars | JWT security |
| `ENVIRONMENT` | `production` | Disables debug endpoints |
| `DEBUG` | `false` | Prevents information leaks |
| `MEMORY_BACKEND` | `postgresql` | Persistent memory storage |
| `EXPERIENCE_STORE_BACKEND` | `postgresql` | Persistent RL learning data |
| `NODE_ENV` | `production` | Optimized frontend builds |

### Before going live

1. [ ] Generate a strong SECRET_KEY (use `openssl rand -hex 64`)
2. [ ] Replace self-signed TLS certs with CA-signed certificates
3. [ ] Set strong database passwords
4. [ ] Configure `ALLOWED_HOSTS` with your domain
5. [ ] Set `CORS_ORIGINS` to your frontend domain
6. [ ] Configure monitoring alerts (see Section 9)
7. [ ] Set up automated backups (see Section 8)
8. [ ] Disable demo credentials (`NEXT_PUBLIC_SHOW_DEMO_CREDENTIALS=false`)

---

## 5. Kubernetes Deployment

Kubernetes manifests are in `infra/k8s/`:

```bash
kubectl apply -f infra/k8s/
```

### Important: Pre-generate secrets

Before deploying to K8s, replace the placeholder values in `02-secret.yaml`:

```bash
# Generate secrets:
POSTGRES_PASSWORD=$(openssl rand -base64 32)
SECRET_KEY=$(openssl rand -hex 64)

# Edit 02-secret.yaml with your values, then apply:
kubectl apply -f infra/k8s/02-secret.yaml
```

### Components

- **PostgreSQL** — StatefulSet with PVC (20 GiB)
- **Redis** — Deployment with PVC (5 GiB)
- **Qdrant** — StatefulSet with PVC (10 GiB)
- **Backend** — Deployment (3 replicas) with HPA
- **Frontend** — Deployment (2 replicas) with HPA
- **Ingress** — nginx ingress with TLS
- **Network policies** — Pod-level isolation
- **PodDisruptionBudget** — Ensures availability during updates

---

## 6. Local Tools

GhostForge AI can run security tools directly on the host machine for
performance-sensitive operations.

### Installing tools

```bash
# Nmap
sudo apt-get install nmap        # Debian/Ubuntu
brew install nmap                # macOS

# Nuclei
go install github.com/projectdiscovery/nuclei/v3/cmd/nuclei@latest

# YARA
sudo apt-get install yara        # Debian/Ubuntu
brew install yara                # macOS

# Volatility 3
pip install volatility3
```

### Verification

Once installed, the backend will auto-detect them on startup. Check status
via the Integrations page or the AI Chat:

```
"show platform status"
```

---

## 7. Ollama Setup

Ollama provides local LLM capabilities for natural language understanding.
Without it, the chatbot uses regex-only matching (~20 patterns).

### Option A: Via Docker Compose (recommended)

The Ollama service is included in `docker-compose.yml`. Just start it:

```bash
docker compose up -d ollama
```

Then pull a model:

```bash
docker compose exec ollama ollama pull llama3.2
```

### Option B: Native installation

```bash
# Linux / macOS
curl -fsSL https://ollama.ai/install.sh | sh

# Windows
# Download from https://ollama.ai/download

# Start the server
ollama serve

# Pull a model (in another terminal)
ollama pull llama3.2
```

### Verify

```bash
curl http://localhost:11434/api/tags
```

### Model recommendations

| Model | Size | Quality | Notes |
|-------|------|---------|-------|
| `llama3.2` | 3.8B | Good | Fast, good default |
| `llama3.2:8b` | 8B | Better | More accurate intent parsing |
| `mistral` | 7B | Good | Alternative option |

---

## 8. Backup & Restore

### Automated backup

```bash
make db-backup
# or directly:
bash scripts/backup-all.sh
```

This creates a timestamped archive in `backups/` containing:
- PostgreSQL dump (`database.sql`)
- Redis dump (`redis-dump.rdb`)
- Qdrant vector index
- Application data (uploads, config, .env)

Backups older than 7 days are automatically cleaned up.

### Manual backup

```bash
# PostgreSQL
docker compose exec postgres pg_dump -U ghostforge ghostforge > backup.sql

# Full archive
tar -czf ghostforge-backup.tar.gz backups/
```

### Restore

```bash
# List available backups
ls backups/

# Restore PostgreSQL from a backup
docker compose exec -T postgres psql -U ghostforge -d ghostforge < backups/backup_20240101_120000/database.sql
```

---

## 9. Monitoring

### Prometheus + Grafana stack

```bash
docker compose -f infra/monitoring-docker-compose.yml up -d
```

This starts:
- **Prometheus** (port 9090) — metrics collection
- **Grafana** (port 3000) — dashboards (admin/admin — change immediately)
- **AlertManager** (port 9093) — alert routing
- **Node Exporter** (port 9100) — host metrics
- **cAdvisor** (port 8080) — container metrics

### Alert rules

Pre-configured alerts in `infra/alert_rules.yaml`:

| Alert | Condition | Severity |
|-------|-----------|----------|
| BackendDown | Service unreachable >1m | Critical |
| DatabaseDown | PostgreSQL unreachable >1m | Critical |
| RedisDown | Redis unreachable >1m | High |
| HighErrorRate | 5xx errors >5% over 5m | High |
| HighCPUUsage | CPU >80% for 10m | Warning |
| HighMemoryUsage | Memory >85% for 10m | Warning |
| DiskSpaceLow | Free space <10% | High |

### Metrics endpoint

The backend exposes a `/metrics` endpoint in Prometheus text format,
scraped automatically by the Prometheus instance.

---

## 10. Troubleshooting

### Backend won't start

```bash
# Check logs
docker compose logs backend

# Common issues:
# 1. Database not ready — PostgreSQL takes a few seconds to initialize
# 2. SECRET_KEY not set — must be at least 32 characters
# 3. Docker not available (for deployer) — the backend still works, but
#    deployment features will be unavailable
```

### Frontend shows blank page

```bash
# Check frontend logs
docker compose logs frontend

# Common issues:
# 1. NEXT_PUBLIC_API_BASE_URL doesn't match backend URL
# 2. CORS mismatch — check CORS_ORIGINS in backend config
# 3. Browser caching — clear cache and reload
```

### WebSocket connection fails

```bash
# Check nginx logs
docker compose logs nginx

# Common issues:
# 1. WebSocket upgrade headers not forwarded — check nginx config
# 2. TLS certificate issues in browser — self-signed certs show a warning
# 3. The chat falls back to REST automatically if WebSocket fails
```

### Docker permission issues

If you see permission errors:

```bash
# Add your user to the docker group
sudo usermod -aG docker $USER
# Log out and back in, or restart the Docker daemon
```

### Database connection errors

```bash
# Verify PostgreSQL is healthy
docker compose ps postgres

# Check PostgreSQL logs
docker compose logs postgres

# Reset database (WARNING: destroys all data)
docker compose down -v
docker compose up -d
```
