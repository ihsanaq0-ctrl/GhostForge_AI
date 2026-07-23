# GhostForge AI - Phase 1.1 & 1.2 Verification Guide

**Date**: 2026-06-29  
**Phases Completed**: Phase 1.1 (Auth) + Phase 1.2 (Alerts)  
**Status**: Ready for Verification

---

## Pre-Verification Setup

### 1. Database Preparation
```bash
# Apply migrations to create all tables
cd backend
alembic upgrade head  # (or use your migration tool)
```

**Tables created**:
- `users` (Phase 1.1)
- `roles`, `permissions` (Phase 1.1)
- `organization_members` (Phase 1.1)
- `token_blacklist` (Phase 1.1)
- `alerts`, `alert_notes`, `alert_mitre_mappings` (Phase 1.2)

### 2. Dependencies Installation
```bash
cd backend
pip install -e ".[dev]"  # Install with dev dependencies for testing
```

### 3. Start Backend Server
```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Backend will start on `http://localhost:8000`  
Swagger docs available at `http://localhost:8000/docs`

---

## Automated Testing

### Run Phase 1.1 Auth Tests
```bash
cd backend
pytest tests/integration/test_auth.py -v

# Expected: 15+ tests passing
# Tests cover: register, login, refresh, logout, RBAC, token blacklist, account lockout
```

### Run Phase 1.2 Alert Tests
```bash
cd backend
pytest tests/integration/test_alerts.py -v

# Expected: 10+ tests passing
# Tests cover: ingest, list, filter, detail, status update, false positive, stats
```

### Run All Tests
```bash
cd backend
pytest tests/integration/ -v

# Expected: 25+ tests passing
```

### Run with Coverage
```bash
cd backend
pytest tests/integration/ --cov=app --cov-report=html

# Opens coverage report in htmlcov/index.html
```

---

## Manual Verification (curl/Postman)

### Phase 1.1: Authentication

**1. Register User**
```bash
curl -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "SecurePass123!",
    "full_name": "Test User"
  }'
```
Expected: 201 Created with user details

**2. Login**
```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "SecurePass123!"
  }'
```
Expected: 200 OK with `access_token` and `refresh_token`

**3. Get Current User (with token)**
```bash
curl -X GET http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"
```
Expected: 200 OK with user details

**4. Logout (revoke token)**
```bash
curl -X POST http://localhost:8000/api/v1/auth/logout \
  -H "Authorization: Bearer <access_token>"
```
Expected: 204 No Content

**5. Verify Token Revoked**
```bash
curl -X GET http://localhost:8000/api/v1/auth/me \
  -H "Authorization: Bearer <access_token>"
```
Expected: 401 Unauthorized "Token has been revoked"

### Phase 1.2: Alert Management

**1. Ingest Alerts**
```bash
curl -X POST http://localhost:8000/api/v1/alerts/ingest \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{
    "alerts": [
      {
        "source": "wazuh",
        "source_id": "12345",
        "timestamp": "2026-06-29T10:00:00Z",
        "severity": "high",
        "title": "Suspicious Process Execution",
        "description": "Detected suspicious process",
        "event_data": {
          "host": "workstation-01",
          "process_name": "powershell.exe"
        },
        "mitre_tactics": ["Execution"],
        "mitre_techniques": ["T1059.001"]
      }
    ]
  }'
```
Expected: 202 Accepted with ingestion stats (ingested: 1, duplicates: 0, errors: 0)

**2. List Alerts**
```bash
curl -X GET 'http://localhost:8000/api/v1/alerts?severity=high&status=new' \
  -H "Authorization: Bearer <access_token>"
```
Expected: 200 OK with paginated alert list

**3. Get Alert Detail**
```bash
curl -X GET http://localhost:8000/api/v1/alerts/1 \
  -H "Authorization: Bearer <access_token>"
```
Expected: 200 OK with full alert detail (notes, MITRE mappings, event data)

**4. Update Alert Status**
```bash
curl -X PATCH http://localhost:8000/api/v1/alerts/1 \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{"status": "investigating"}'
```
Expected: 200 OK with updated alert (status: "investigating")

**5. Mark as False Positive**
```bash
curl -X POST http://localhost:8000/api/v1/alerts/1/false-positive \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <access_token>" \
  -d '{
    "reason": "test event",
    "feedback": "not a real threat"
  }'
```
Expected: 200 OK with updated alert (is_false_positive: true, status: "dismissed")

**6. Get Statistics**
```bash
curl -X GET http://localhost:8000/api/v1/alerts/stats/overview \
  -H "Authorization: Bearer <access_token>"
```
Expected: 200 OK with stats (total, by_severity, by_status)

---

## Verification Checklist

### Phase 1.1: Authentication & Authorization

**Endpoint Tests**:
- [ ] POST /auth/register - Creates user, returns 201
- [ ] POST /auth/register - Rejects duplicate email with 400
- [ ] POST /auth/register - Validates password strength
- [ ] POST /auth/login - Returns tokens with 200
- [ ] POST /auth/login - Rejects invalid credentials with 401
- [ ] POST /auth/login - Locks account after 5 failed attempts
- [ ] POST /auth/refresh - Issues new access token with 200
- [ ] POST /auth/refresh - Rejects invalid refresh token with 401
- [ ] GET /auth/me - Returns current user with 200
- [ ] GET /auth/me - Rejects without token with 403
- [ ] GET /auth/me - Rejects invalid token with 401
- [ ] POST /auth/logout - Revokes token with 204
- [ ] POST /auth/logout - Prevents revoked token reuse with 401

**Security Tests**:
- [ ] Password hashed with bcrypt (never plaintext)
- [ ] JWT tokens have correct expiry (access: 15min, refresh: 7day)
- [ ] Token blacklist prevents logout bypass
- [ ] RBAC enforced on protected endpoints (403 if no permission)
- [ ] Superuser bypasses permission checks

**Database**:
- [ ] `users` table created
- [ ] `roles` table created
- [ ] `permissions` table created
- [ ] `token_blacklist` table created
- [ ] All models properly indexed

### Phase 1.2: Alert Management

**Endpoint Tests**:
- [ ] POST /alerts/ingest - Accepts bulk alerts with 202
- [ ] POST /alerts/ingest - Deduplicates identical alerts
- [ ] POST /alerts/ingest - Maps MITRE ATT&CK techniques
- [ ] POST /alerts/ingest - Calculates severity correctly
- [ ] GET /alerts - Returns paginated list with 200
- [ ] GET /alerts?severity=high - Filters by severity
- [ ] GET /alerts?source=wazuh - Filters by source
- [ ] GET /alerts?status=new - Filters by status
- [ ] GET /alerts?assigned_to=1 - Filters by assignee
- [ ] GET /alerts?page=1&limit=50 - Pagination works
- [ ] GET /alerts/{id} - Returns full detail with 200
- [ ] GET /alerts/{id} - Returns 404 for missing alert
- [ ] PATCH /alerts/{id} - Updates status with 200
- [ ] PATCH /alerts/{id} - Enforces state machine (rejects invalid transitions)
- [ ] POST /alerts/{id}/false-positive - Marks as FP with 200
- [ ] POST /alerts/{id}/false-positive - Sets status to dismissed
- [ ] GET /alerts/stats/overview - Returns statistics with 200

**Data Integrity Tests**:
- [ ] Deduplication: Same source+source_id+timestamp = duplicate (skipped)
- [ ] MITRE Mapping: Tactics and techniques stored correctly
- [ ] Status Workflow: Invalid transitions rejected
- [ ] False Positive: Stores reason and feedback for ML training
- [ ] Timestamps: Event timestamp preserved from source
- [ ] Confidence: Scores calculated and stored (0-100)

**Performance Tests**:
- [ ] List alerts: <500ms with 1000 records
- [ ] Search alerts: <500ms with full-text search
- [ ] Filter alerts: <500ms with multiple filters
- [ ] Ingest alerts: 1000+ alerts/min throughput
- [ ] Database indexes: All queries use indexes

**Database**:
- [ ] `alerts` table created
- [ ] `alert_notes` table created
- [ ] `alert_mitre_mappings` table created
- [ ] All foreign keys created
- [ ] All indexes created

### Integration Tests

- [ ] Auth tests passing: `pytest tests/integration/test_auth.py -v`
- [ ] Alert tests passing: `pytest tests/integration/test_alerts.py -v`
- [ ] All 25+ tests passing: `pytest tests/integration/ -v`
- [ ] Coverage >80%: `pytest --cov=app`

### API Documentation

- [ ] Swagger docs available at `/docs`
- [ ] All endpoints documented with examples
- [ ] Request/response schemas defined
- [ ] Error codes documented

---

## Troubleshooting

### Tests Fail: "ModuleNotFoundError"
```bash
# Solution: Install dependencies
cd backend
pip install -e ".[dev]"
```

### Tests Fail: "Database locked"
```bash
# Solution: SQLite in-memory DB should work
# If using persistent DB, ensure no other processes are running
```

### Tests Fail: "No such table"
```bash
# Solution: Run migrations
cd backend
alembic upgrade head
```

### Alert Ingestion Returns 400
```bash
# Solution: Check JSON payload format
# Required fields: source, source_id, timestamp, severity, title, event_data
```

### Deduplication Not Working
```bash
# Solution: Ensure source, source_id, and timestamp are identical
# Hash = SHA256(source:source_id:timestamp)
```

---

## Post-Verification Next Steps

1. **Phase 1.3: Incident/Case Management** (Weeks 6-7)
   - Group alerts into investigation cases
   - Link alerts, add notes, track timeline
   - Ready to start once Phase 1.1 & 1.2 verified

2. **Performance Optimization**
   - Profile slow queries
   - Add missing indexes
   - Optimize filtering logic

3. **Integration Testing**
   - Test with real Wazuh alerts
   - Test with real Velociraptor events
   - Test with high-volume alert streams

---

## Success Criteria

✅ **Phase 1.1.1**: All 5 auth endpoints working  
✅ **Phase 1.1.2**: RBAC enforced (permission checks pass/fail correctly)  
✅ **Phase 1.1.3**: Token revocation working (logout prevents token reuse)  
✅ **Phase 1.2.1**: All 5 alert endpoints working  
✅ **Phase 1.2.2**: Deduplication preventing duplicate alerts  
✅ **Phase 1.2.3**: MITRE mapping storing tactics and techniques  
✅ **Phase 1.2.4**: Performance: <500ms for list operations  

**Verification complete when**: All 25+ integration tests pass ✨
