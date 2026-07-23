# DevSecOps Policy for GhostForge AI

**Version:** 1.0  
**Classification:** Internal  
**Last Updated:** 2026-05-26

---

## Infrastructure Security

### Principle: Zero-Trust Network

- Never trust network boundaries
- Every service verifies identity and authorization
- Encrypt all inter-service communication with mTLS
- Network policies restrict traffic between services

### Container Security

**Image Scanning:**
```bash
# Before deployment, scan for vulnerabilities
trivy image ghostforge-ai:v1.2.0 --severity HIGH,CRITICAL --exit-code 1

# Check base image
trivy image python:3.12-slim --severity HIGH,CRITICAL

# Generate SBOM (Software Bill of Materials)
trivy image ghostforge-ai:v1.2.0 --format cyclonedx > sbom.xml
```

**Image Best Practices:**
```dockerfile
# Dockerfile

# Use specific base image version, never 'latest'
FROM python:3.12-slim-bullseye

# Install only necessary packages
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN useradd -m -u 1000 ghostforge
USER ghostforge

# Copy application
COPY --chown=ghostforge:ghostforge backend/ /app/

# Set security headers
ENV PYTHONFAULTHANDLER=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Health check
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/health')"

WORKDIR /app
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Secrets Management

**Production (Never Commit Secrets):**

1. **Use environment secrets manager:**
   - AWS Secrets Manager
   - HashiCorp Vault
   - Azure Key Vault
   - Google Secret Manager

2. **Local development (.env, not committed):**
   ```
   DATABASE_URL=postgresql://localhost/ghostforge_dev
   SECRET_KEY=dev-only-key-not-for-production
   REDIS_URL=redis://localhost:6379
   ```

3. **CI/CD secrets in GitHub:**
   - Never print secrets in logs
   - Use masked values in output
   - Rotate regularly

4. **Secret Scanning:**
   ```bash
   # TruffleHog - scan for secrets in repo
   trufflehog filesystem . --only-verified
   
   # Detect-secrets
   detect-secrets scan --baseline .secrets.baseline
   ```

### Database Security

**Connection:**
- ✅ PostgreSQL over TLS only
- ❌ No unencrypted connections
- Minimum TLS 1.2

**Configuration:**
```python
# sqlalchemy connection
DATABASE_URL = "postgresql+asyncpg://user:password@host:5432/db?ssl=require"

# Required environment
- POSTGRES_USER=<secure-random>
- POSTGRES_PASSWORD=<secure-random>
- POSTGRES_DB=ghostforge
- POSTGRES_SSL_MODE=require
```

**Backups:**
- Encrypted at rest
- Tested recovery procedures
- Stored securely (separate from production)
- Retention: 30 days

### Access Control

**SSH:**
- Public key authentication only
- No password authentication
- No root login
- Audit logging of all access

**Database:**
- Minimal privileges per service
- Read-only role for audit logs
- No direct write access except migrations
- Connection pooling with limits

---

## CI/CD Security

### Workflow Requirements

**GitHub Actions Security:**

```yaml
name: Secure CI/CD Pipeline

on: [push, pull_request]

jobs:
  security-scan:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
      
    steps:
      - uses: actions/checkout@v3
        with:
          fetch-depth: 0  # Full history for scanning
      
      - name: Run Secret Scan
        uses: gitleaks/gitleaks-action@v2
        with:
          notify: true
          verbose: true
      
      - name: Run Dependency Scan
        run: |
          pip install pip-audit safety
          pip-audit --desc --exit-code 1
          safety check --json
      
      - name: Run SAST Scan
        uses: returntocorp/semgrep-action@v1
        with:
          config: p/security-audit
          generateSarif: true
      
      - name: Upload SARIF
        uses: github/codeql-action/upload-sarif@v2
        with:
          sarif_file: semgrep.sarif
  
  build:
    needs: security-scan
    runs-on: ubuntu-latest
    permissions:
      contents: read
      packages: write
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Build Docker Image
        run: docker build -t ghostforge-ai:${{ github.sha }} .
      
      - name: Scan Docker Image
        run: |
          trivy image ghostforge-ai:${{ github.sha }} \
            --severity HIGH,CRITICAL \
            --exit-code 1
      
      - name: Push to Registry (if main)
        if: github.ref == 'refs/heads/main'
        run: |
          echo ${{ secrets.DOCKER_TOKEN }} | docker login -u ${{ secrets.DOCKER_USER }} --password-stdin
          docker tag ghostforge-ai:${{ github.sha }} ghostforge-ai:latest
          docker push ghostforge-ai:${{ github.sha }}
          docker push ghostforge-ai:latest
  
  test:
    needs: build
    runs-on: ubuntu-latest
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Run Tests
        run: pytest backend/tests --cov=app --cov-fail-under=80
      
      - name: Upload Coverage
        uses: codecov/codecov-action@v3
      
  deploy:
    needs: [test, security-scan]
    runs-on: ubuntu-latest
    if: github.ref == 'refs/heads/main'
    environment:
      name: production
      url: https://ghostforge-ai.com
    
    permissions:
      contents: read
      id-token: write  # For OIDC
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Deploy to Production
        run: |
          # Use OIDC for authentication instead of static secrets
          curl -H "Authorization: Bearer ${{ env.ACTIONS_ID_TOKEN_REQUEST_TOKEN }}" \
               ${{ env.ACTIONS_ID_TOKEN_REQUEST_URL }} > token.jwt
          
          # Deploy using secure tokens
          ./scripts/deploy.sh
```

### Deployment Approval

For production deployments:

```yaml
environment:
  name: production
  url: https://ghostforge-ai.com
  reviewers:
    - devops-team
    - security-team
  deployment-branch-policy:
    protected-branches: true
    custom-branches: false
```

---

## Container Security

### Runtime Security

```yaml
# docker-compose.prod.yml

version: '3.9'

services:
  api:
    image: ghostforge-ai:v1.2.0
    container_name: ghostforge-api
    
    # Security context
    security_opt:
      - no-new-privileges:true
    
    read_only_rootfs: true
    
    # Resource limits
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G
        reservations:
          cpus: '1'
          memory: 1G
    
    # Drop unnecessary capabilities
    cap_drop:
      - ALL
    cap_add:
      - NET_BIND_SERVICE
    
    # Health check
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 3s
      retries: 3
    
    # Environment (from secrets manager)
    environment:
      ENVIRONMENT: production
      LOG_LEVEL: INFO
      # Secrets injected at runtime, not in compose file
    
    volumes:
      # Minimal mounts, prefer emptyDir-like ephemeral storage
      - /tmp  # Temporary files only
    
    networks:
      - ghostforge-network
    
    restart_policy:
      condition: on-failure
      delay: 5s
      max_attempts: 3

networks:
  ghostforge-network:
    driver: bridge
    ipam:
      config:
        - subnet: 10.0.0.0/24
```

### Network Policy

```yaml
# kubernetes/network-policy.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ghostforge-deny-all
spec:
  podSelector: {}
  policyTypes:
  - Ingress
  - Egress
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ghostforge-api-ingress
spec:
  podSelector:
    matchLabels:
      app: ghostforge-api
  policyTypes:
  - Ingress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: ghostforge-nginx
    ports:
    - protocol: TCP
      port: 8000
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: ghostforge-api-egress
spec:
  podSelector:
    matchLabels:
      app: ghostforge-api
  policyTypes:
  - Egress
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: ghostforge-db
    ports:
    - protocol: TCP
      port: 5432
  - to:
    - podSelector:
        matchLabels:
          app: ghostforge-redis
    ports:
    - protocol: TCP
      port: 6379
  # Allow DNS
  - to:
    - namespaceSelector: {}
    ports:
    - protocol: UDP
      port: 53
```

---

## Logging & Monitoring

### Audit Logging Requirements

Every security-relevant action must be logged:

```python
SECURITY_AUDIT_EVENTS = [
    "user_login",
    "user_logout",
    "user_created",
    "user_role_changed",
    "api_key_created",
    "api_key_revoked",
    "workflow_created",
    "workflow_approved",
    "tool_execution_requested",
    "tool_execution_completed",
    "approval_requested",
    "approval_granted",
    "approval_denied",
    "policy_violation_detected",
    "access_denied",
    "authentication_failed",
    "secret_accessed",
    "configuration_changed",
]

async def audit_log(
    event: str,
    user_id: str,
    resource: str,
    action: str,
    result: str,
    details: Dict = None,
    risk_level: str = "info"
):
    """Log to immutable audit trail"""
    
    log_entry = {
        "timestamp": datetime.utcnow().isoformat(),
        "event": event,
        "user_id": user_id,
        "resource": resource,
        "action": action,
        "result": result,
        "risk_level": risk_level,
        "details": sanitize_details(details),
        "source_ip": get_client_ip(),
        "user_agent": get_user_agent(),
    }
    
    # 1. Store in database (immutable)
    db.add(AuditLog(**log_entry))
    db.commit()
    
    # 2. Forward to SIEM (if configured)
    if settings.SIEM_ENABLED:
        await siem_client.send_event(log_entry)
    
    # 3. Log to structured logging (JSON for parsing)
    logger.info(json.dumps(log_entry))
```

### Monitoring Alerts

**Critical alerts to configure:**

- 🚨 Failed authentication attempts (> 5 in 5 min)
- 🚨 Privilege escalation attempts
- 🚨 API key creation/revocation
- 🚨 High-risk tool executions
- 🚨 Unauthorized access attempts
- 🚨 Policy violations
- 🚨 Service health degradation
- 🚨 Unusual traffic patterns

---

## Vulnerability Management

### Workflow

```
1. Discovery (Automated Scans)
   └─> Dependency check, SAST, container scan

2. Assessment
   └─> Severity, exploitability, business impact

3. Notification
   └─> Team alerts, GitHub issues

4. Remediation
   └─> Patch, update, mitigate

5. Verification
   └─> Re-scan, confirm fix

6. Documentation
   └─> Incident report, postmortem
```

### Dependency Updates

```bash
# Monthly security updates
pip list --outdated
npm outdated

# Check for vulnerabilities
pip-audit --desc
safety check --json

# Update with pinned versions
pip install --upgrade package_name==new_version
```

### Patch Management

- **Critical:** 24 hours
- **High:** 1 week
- **Medium:** 2 weeks
- **Low:** 1 month

---

## References

- [Secure Coding Standards](./secure_coding.md)
- [Development Standards](./development_standards.md)
- [OWASP Application Security Verification Standard](https://owasp.org/www-project-application-security-verification-standard/)

---

**Last Reviewed:** 2026-05-26
