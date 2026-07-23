# GhostForge AI — Security Hardening Guide

> **Before deploying to any production or internet-facing environment, review and apply the settings in this document.**

---

## 1. Secrets & Authentication

### SECRET_KEY (REQUIRED)
```bash
# Generate a strong 64-character random key
python -c "import secrets; print(secrets.token_hex(32))"
```
**Set it** as `SECRET_KEY` in your environment or `.env` file. The platform will refuse to start in `staging` or `production` environments without a valid key.

### JWT Configuration
- **Algorithm**: HS256 (default, change to RS256 for multi-service deployments)
- **Access token TTL**: 30 minutes (configurable via `ACCESS_TOKEN_EXPIRE_MINUTES`)
- **Refresh token TTL**: 7 days (configurable in `core/security.py`)
- **Blacklist**: Tokens are blacklisted on logout and refresh rotation — checked on every request

### Database Credentials
- All passwords and API keys stored in the `threat_feeds` table are encrypted at rest using Fernet (key derived from SECRET_KEY)
- The `User` model uses Argon2id for password hashing (64MB memory, 3 iterations)
- Account lockout after 5 failed attempts (15-minute timeout)

### MFA (coming in Phase 2.2)
- TOTP endpoints exist at `/auth/mfa/setup`, `/auth/mfa/verify`, `/auth/mfa/disable`
- MFA challenge endpoint (`/auth/mfa/challenge`) is stubbed — needs temporary-token mechanism

---

## 2. Network & TLS

### TLS/HTTPS (REQUIRED for production)
> **All traffic, including JWT tokens, passwords, and API keys, travels in cleartext without TLS.**

```bash
# Using Let's Encrypt with the nginx config in infra/nginx/
# 1. Set up certbot
sudo apt install certbot python3-certbot-nginx

# 2. Get certificates
sudo certbot --nginx -d your-domain.ghostforge.io

# 3. Enable the SSL config in infra/nginx/default.conf
```

### CORS Configuration
In `backend/app/core/config.py` or environment:
```env
CORS_ORIGINS=["https://your-domain.ghostforge.io"]
```
The current default allows `http://localhost:3000` — **change this for production**.

### Allowed Hosts
```env
ALLOWED_HOSTS=["your-domain.ghostforge.io", "api.ghostforge.io"]
```
The `TrustedHostMiddleware` rejects requests with mismatched `Host` headers.

---

## 3. API Security

### Rate Limiting
| Endpoint Group | Rate Limit | Notes |
|----------------|------------|-------|
| `POST /auth/register` | 3/minute | Prevents account creation spam |
| `POST /auth/login` | 10/minute | Brute force protection |
| `POST /auth/refresh` | 10/minute | Token abuse prevention |
| `POST /auth/password-reset/*` | 3-5/minute | Reset abuse prevention |
| `POST /auth/mfa/*` | 5-10/minute | MFA bypass prevention |
| **All other endpoints** | 60/minute | Global fallback via slowapi |

### Request Size Limit
- Maximum request body: **10 MB** (configurable via `MAX_REQUEST_BODY_SIZE`)
- Larger requests receive `413 Payload Too Large`

### Security Headers
Every API response includes:
| Header | Value | Purpose |
|--------|-------|---------|
| `X-Content-Type-Options` | `nosniff` | Prevents MIME sniffing |
| `X-Frame-Options` | `DENY` | Prevents clickjacking |
| `X-XSS-Protection` | `1; mode=block` | Legacy XSS filter |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Referrer leakage prevention |
| `Content-Security-Policy` | *(see middleware.py)* | Script/style/source restrictions |
| `Strict-Transport-Security` | HSTS (prod only) | Enforces HTTPS |
| `Cache-Control` | `no-store` | Prevents cached page after logout |
| `Permissions-Policy` | Feature restrictions | Disables camera/mic/geolocation |

---

## 4. WebSocket Security

- **Authentication**: JWT passed via `Sec-WebSocket-Protocol` header (NOT query string — prevents log leakage)
- **Rate limiting**:
  - Max 10 connections per IP per minute
  - Max 10 concurrent connections per IP
  - Max 30 messages per connection per minute
  - Max 100 concurrent connections globally
- **Chat isolation**: Conversations are namespaced by `user_id` — User A cannot access User B's conversations

---

## 5. Tool Execution Security

### Local Tool Parameter Validation
All local tools validate user-supplied parameters before subprocess execution:

| Tool | Validators Used |
|------|----------------|
| Nmap | `_validate_hostname()` — IP/CIDR/hostname only |
| Nuclei | `_validate_hostname()` — target must be valid hostname/IP |
| YARA | `_validate_file_path()` + `_validate_pid()` — filesystem paths only |
| Volatility | `_validate_file_path()` + `_validate_pid()` — valid paths/PIDs only |

### Docker Deployer
- Uses `docker.from_env()` for Docker daemon access — **restrict via RBAC**
- Only users with appropriate permissions can deploy/teardown services
- All actions are logged to the audit trail

### Playwright Browser Tool
- Browsers run isolated in containers
- `execute_js` allows arbitrary JS execution — **restrict to trusted users** via RBAC
- All navigation is logged

---

## 6. Infrastructure Security

### Docker Compose

The `docker-compose.yml` includes security best practices:
- **Non-root users**: Backend runs as `appuser`, not root
- **Health checks**: Every service has health check probes
- **No published ports**: Internal services (Redis, Qdrant) are not exposed to the host
- **Volume isolation**: Named volumes for persistent data
- **Restart policies**: `unless-stopped` for core services

### Kubernetes (`infra/k8s/`)

⚠️ **Before deploying to production**:
1. Replace all "changeme" values in `02-secret.yaml` with proper secrets
2. Enable TLS in `40-ingress.yaml`
3. Review `41-network-policy.yaml` — adjust CIDR ranges for your cluster
4. Set resource limits for all deployments

---

## 7. Monitoring & Incident Response

### Audit Logging
- All authentication events are logged
- All state-changing API operations are logged
- Tool executions are recorded with user context
- Logs are structured JSON with rotation

### Prometheus / Grafana
- Metrics endpoint at `/metrics` (Prometheus text format)
- Pre-configured dashboards for request rates, error rates, latency
- Alert rules in `infra/alert_rules.yaml`
- AlertManager configured in `infra/alertmanager.yaml`

---

## 8. Dependency Vulnerability Management

### Known Upgraded Packages (June 2026)

| Package | Old Version | New Version | CVE Fixed |
|---------|------------|-------------|-----------|
| fastapi | 0.104.1 | 0.111.1 | General security fixes |
| httpx | 0.25.2 | 0.27.2 | CVE-2024-12647 |
| python-multipart | 0.0.6 | 0.0.12 | CVE-2024-47534 |
| pydantic | 2.5.0 | 2.7.4 | General security fixes |
| uvicorn | 0.24.0 | 0.30.6 | General security fixes |

### Regular Audits
```bash
# Check for known vulnerabilities
pip-audit -r backend/requirements.txt
npm audit --prefix frontend
```

---

## 9. Production Deployment Checklist

- [ ] Generate and set a strong `SECRET_KEY`
- [ ] Enable TLS/HTTPS with valid certificates
- [ ] Set `ENVIRONMENT=production` and `DEBUG=false`
- [ ] Review and restrict `CORS_ORIGINS`
- [ ] Review and restrict `ALLOWED_HOSTS`
- [ ] Set `QDRANT_ENABLED=true` or `false` as appropriate
- [ ] Set `OLLAMA_ALLOW_AUTO_INSTALL=false`
- [ ] Configure SMTP for password reset emails
- [ ] Replace all "changeme" values in K8s secrets
- [ ] Enable database backups (cron + infra/scripts-backup-all.sh)
- [ ] Set up monitoring alerts (Prometheus + AlertManager)
- [ ] Run security scanning: `pip-audit`, `npm audit`, `npx snyk test`
- [ ] Apply database migrations: `alembic upgrade head`
- [ ] Verify health endpoint returns healthy for all services
- [ ] Run full test suite: `python -m pytest tests/`
- [ ] Review audit logs for unexpected activity after first deployment
