# GhostForge AI — API Reference

> **Audience:** Developers integrating with the GhostForge AI API.
> **Last updated:** July 2026

---

## Base URL

All API endpoints are prefixed with `/api/v1`:

```
https://your-server/api/v1/
```

## Authentication

Most endpoints require a JWT Bearer token in the `Authorization` header:

```
Authorization: Bearer <your-jwt-token>
```

### Obtaining a token

```bash
curl -X POST https://localhost/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "admin@ghostforge.io", "password": "admin123!"}'
```

Response:

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer"
}
```

### Using the token

```bash
curl https://localhost/api/v1/alerts \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIs..."
```

### Refreshing a token

```bash
curl -X POST https://localhost/api/v1/auth/refresh \
  -H "Content-Type: application/json" \
  -d '{"refresh_token": "eyJhbGciOiJIUzI1NiIs..."}'
```

---

## Authentication

### POST /auth/register

Create a new user account.

```bash
curl -X POST https://localhost/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "analyst@example.com",
    "password": "secure-password-123",
    "username": "analyst1",
    "full_name": "Jane Analyst"
  }'
```

Rate-limited: 3 requests per IP per minute.

### POST /auth/login

Authenticate and receive JWT tokens.

```bash
curl -X POST https://localhost/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com", "password": "your-password"}'
```

Rate-limited: 10 requests per IP per minute. Account locks after 5 failed
attempts for 15 minutes.

### POST /auth/logout

Revoke the current access token.

```bash
curl -X POST https://localhost/api/v1/auth/logout \
  -H "Authorization: Bearer <token>"
```

### GET /auth/me

Get current user information.

```bash
curl https://localhost/api/v1/auth/me \
  -H "Authorization: Bearer <token>"
```

---

## Alerts

### GET /alerts

List alerts with optional pagination and status filter.

```bash
curl "https://localhost/api/v1/alerts?limit=20&page=1&status=open" \
  -H "Authorization: Bearer <token>"
```

Response:

```json
{
  "alerts": [
    {
      "id": 1,
      "severity": "high",
      "title": "Suspicious outbound connection",
      "source": "Wazuh",
      "status": "open",
      "created_at": "2026-07-15T10:00:00Z"
    }
  ],
  "pages": 3,
  "page": 1
}
```

### GET /alerts/stats/overview

Get alert statistics.

```bash
curl https://localhost/api/v1/alerts/stats/overview \
  -H "Authorization: Bearer <token>"
```

Response:

```json
{
  "total": 150,
  "by_severity": {"critical": 5, "high": 23, "medium": 67, "low": 55},
  "by_status": {"open": 42, "investigating": 18, "resolved": 90}
}
```

### GET /alerts/{id}

Get full alert details including MITRE ATT&CK mappings.

```bash
curl https://localhost/api/v1/alerts/1 \
  -H "Authorization: Bearer <token>"
```

---

## Cases

### GET /cases

List cases with pagination.

```bash
curl "https://localhost/api/v1/cases?limit=20&page=1" \
  -H "Authorization: Bearer <token>"
```

### POST /cases

Create a new investigation case.

```bash
curl -X POST https://localhost/api/v1/cases \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"title": "Suspicious Activity", "severity": "high"}'
```

### PATCH /cases/{id}

Update case status.

```bash
curl -X PATCH https://localhost/api/v1/cases/1 \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"status": "investigating"}'
```

---

## IOCs

### GET /iocs

List indicators of compromise.

```bash
curl "https://localhost/api/v1/iocs?limit=20&page=1&type=ip" \
  -H "Authorization: Bearer <token>"
```

### GET /iocs/{id}

Get IOC details including relationships.

---

## Approvals

### GET /approvals

List approval requests.

```bash
curl "https://localhost/api/v1/approvals?limit=20&page=1" \
  -H "Authorization: Bearer <token>"
```

### POST /approvals/{id}/{vote}

Cast a vote (approve or deny).

```bash
curl -X POST https://localhost/api/v1/approvals/1/approve \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"vote": "approve", "reason": "Authorized for scope"}'
```

---

## Chat

### WebSocket /chat/ws

Connect to the streaming chat endpoint.

```javascript
const ws = new WebSocket('wss://localhost/api/v1/chat/ws', ['auth', '<jwt>']);

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  if (msg.type === 'response') console.log(msg.content);
  if (msg.type === 'error') console.error(msg.content);
};

ws.send(JSON.stringify({
  message: "investigate IP 8.8.8.8",
  conversation_id: "conv-123"
}));
```

The token is sent as the `Sec-WebSocket-Protocol` header (`auth,<jwt>`),
not in the URL query string.

### POST /chat/message

REST fallback for chat (non-streaming).

```bash
curl -X POST https://localhost/api/v1/chat/message \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"message": "show platform status"}'
```

Response:

```json
{
  "response": "**🤖 Platform Status**\n\n**Tools:** 15 registered...",
  "conversation_id": "conv-123",
  "intent": "status"
}
```

---

## Agents

### GET /agents

List all registered agents.

```bash
curl https://localhost/api/v1/agents \
  -H "Authorization: Bearer <token>"
```

---

## Integrations

### GET /integrations

List all configured tool integrations.

```bash
curl https://localhost/api/v1/integrations \
  -H "Authorization: Bearer <token>"
```

---

## Orchestration

### POST /orchestration/tasks

Submit a task for orchestration.

```bash
curl -X POST https://localhost/api/v1/orchestration/tasks \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"task_type": "vulnerability_assessment", "parameters": {"target": "10.0.0.1"}}'
```

### GET /orchestration/stats

Get orchestrator statistics.

```bash
curl https://localhost/api/v1/orchestration/stats \
  -H "Authorization: Bearer <token>"
```

---

## Red Team

### POST /red-team/campaigns

Launch a red team campaign.

```bash
curl -X POST https://localhost/api/v1/red-team/campaigns \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "target": "10.0.1.0/24",
    "phases": ["recon", "scanning", "verification"]
  }'
```

### GET /red-team/campaigns/{id}

Get campaign status and progress.

### POST /red-team/tools/payload

Generate a payload for authorized assessments.

```bash
curl -X POST https://localhost/api/v1/red-team/tools/payload \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "lhost": "192.168.1.100",
    "lport": "4444",
    "type": "windows_exe"
  }'
```

### POST /red-team/purple/exercise

Run a purple team coordination exercise.

```bash
curl -X POST https://localhost/api/v1/red-team/purple/exercise \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"target": "10.0.1.0/24"}'
```

---

## Knowledge Graph

### GET /knowledge-graph/stats

Get entity and relationship statistics.

### GET /knowledge-graph/entities

List all entities in the knowledge graph.

---

## Memory

### POST /memory/search

Search agent memory records.

```bash
curl -X POST https://localhost/api/v1/memory/search \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "phishing campaign"}'
```

---

## Browser Automation

### GET /browser/tools

List available browser automation tools.

### POST /browser/execute

Execute a browser action.

```bash
curl -X POST https://localhost/api/v1/browser/execute \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "tool": "playwright",
    "action": "navigate",
    "params": {"url": "https://example.com"}
  }'
```

---

## Audit Log

### GET /audit/logs

List audit log entries.

```bash
curl https://localhost/api/v1/audit/logs \
  -H "Authorization: Bearer <token>"
```

---

## System

### GET /health

Health check — returns status of all services.

```bash
curl https://localhost/api/v1/health
```

Response:

```json
{
  "status": "healthy",
  "version": "1.0.0",
  "services": {
    "database": {"status": "healthy"},
    "redis": {"status": "healthy"},
    "qdrant": {"status": "healthy"}
  }
}
```

### GET /metrics

Prometheus-formatted metrics endpoint.

```bash
curl https://localhost/metrics
```
