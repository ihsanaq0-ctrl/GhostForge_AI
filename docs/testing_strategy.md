# Testing Strategy for GhostForge AI

**Version:** 1.0  
**Last Updated:** 2026-05-26  
**Owner:** QA Lead

---

## Table of Contents

1. [Testing Pyramid](#testing-pyramid)
2. [Unit Testing Standards](#unit-testing-standards)
3. [Integration Testing](#integration-testing)
4. [Security Testing](#security-testing)
5. [Performance Testing](#performance-testing)
6. [End-to-End Testing](#end-to-end-testing)
7. [Test Coverage Requirements](#test-coverage-requirements)
8. [Continuous Testing in CI/CD](#continuous-testing-in-cicd)

---

## Testing Pyramid

```
        ╱╲
       ╱  ╲         E2E / Manual (10%)
      ╱    ╲
     ╱──────╲
    ╱        ╲       Integration Tests (30%)
   ╱          ╲
  ╱────────────╲
 ╱              ╲   Unit Tests (60%)
╱________________╲
```

### Distribution

- **60% Unit Tests** - Fast, isolated, deterministic
- **30% Integration Tests** - Service interactions, external dependencies
- **10% E2E Tests** - Critical user flows, UI interactions

### Quality Gates

```
All unit tests must pass
All integration tests must pass
Security tests must pass (no HIGH/CRITICAL)
Coverage ≥ 80% for modified code
No test flakiness (must be deterministic)
```

---

## Unit Testing Standards

### Test Organization

```
backend/
├── app/
│   ├── services/
│   │   ├── approval_service.py
│   │   ├── tests/
│   │   │   ├── __init__.py
│   │   │   ├── test_approval_service.py
│   │   │   ├── test_approval_service_security.py
│   │   │   └── fixtures.py
│   │   └── ...
```

**Rule:** Keep tests in same directory structure as code, under `tests/` subdirectory

### Test File Naming

- `test_<module_name>.py` - Standard tests
- `test_<module_name>_security.py` - Security-specific tests
- `test_<module_name>_performance.py` - Performance tests (if needed)

### Test Function Naming

```python
# Naming: test_<function_under_test>_<scenario>_<expected_result>

# Good
def test_approve_workflow_with_valid_user_succeeds():
    pass

def test_approve_workflow_with_insufficient_permissions_raises_forbidden():
    pass

def test_execute_tool_with_timeout_returns_timeout_error():
    pass

def test_enrich_ioc_with_multiple_providers_merges_results():
    pass

# Bad
def test_approval():  # Too vague
    pass

def test_should_work():  # Not descriptive
    pass
```

### Test Structure (Arrange-Act-Assert)

```python
import pytest
from app.services import ApprovalService
from app.models import User, Workflow
from app.core.exceptions import AuthorizationError, ApprovalError

@pytest.fixture
def approval_service(db_session):
    """Fixture for approval service with mock database"""
    return ApprovalService(db=db_session)

@pytest.fixture
def admin_user():
    return User(id="admin_1", email="admin@ghostforge.ai", roles=["admin"])

@pytest.fixture
def analyst_user():
    return User(id="analyst_1", email="analyst@ghostforge.ai", roles=["analyst"])

def test_approve_high_risk_workflow_with_admin_succeeds(
    approval_service,
    admin_user,
    db_session
):
    # ARRANGE - Set up test data
    workflow = Workflow(
        id="wf_1",
        risk_level="high",
        status="pending_approval",
        requested_by="analyst_1"
    )
    db_session.add(workflow)
    db_session.commit()
    
    # ACT - Execute the function under test
    result = approval_service.approve_workflow(
        workflow_id="wf_1",
        approved_by=admin_user.id,
        reason="Approved for testing"
    )
    
    # ASSERT - Verify results
    assert result.status == "approved"
    assert result.approved_by == admin_user.id
    assert result.approved_at is not None
    assert workflow.status == "approved"

def test_approve_high_risk_workflow_with_analyst_raises_forbidden(
    approval_service,
    analyst_user,
    db_session
):
    # ARRANGE
    workflow = Workflow(
        id="wf_2",
        risk_level="high",
        status="pending_approval",
        requested_by="analyst_1"
    )
    db_session.add(workflow)
    db_session.commit()
    
    # ACT & ASSERT
    with pytest.raises(AuthorizationError):
        approval_service.approve_workflow(
            workflow_id="wf_2",
            approved_by=analyst_user.id,
            reason="Not allowed"
        )
```

### Mocking and Fixtures

```python
from unittest.mock import Mock, patch, AsyncMock
import pytest

@pytest.fixture
def mock_wazuh_client():
    """Mock Wazuh integration client"""
    mock = Mock()
    mock.get_alerts.return_value = [
        {"alert_id": "1", "severity": "high", "status": "active"}
    ]
    mock.enrich_alert = AsyncMock(return_value={"enriched": True})
    return mock

@pytest.fixture
def mock_vector_db():
    """Mock Qdrant vector database"""
    mock = Mock()
    mock.search = AsyncMock(return_value=[
        {"id": "mem_1", "score": 0.95, "data": "similar_incident"}
    ])
    return mock

def test_soc_agent_enriches_alerts_from_multiple_sources(
    mock_wazuh_client,
    mock_vector_db
):
    # ARRANGE
    from app.agents import SOCAgent
    agent = SOCAgent(
        wazuh_client=mock_wazuh_client,
        vector_db=mock_vector_db
    )
    
    # ACT
    result = agent.enrich_alert(alert_id="1")
    
    # ASSERT
    mock_wazuh_client.get_alerts.assert_called_once()
    mock_vector_db.search.assert_called_once()
    assert result["enriched"] is True

# Using patch decorator
@patch('app.integrations.wazuh.WazuhClient')
def test_integration_with_patch(mock_wazuh_class):
    mock_wazuh_class.return_value.get_data.return_value = {"data": "value"}
    # Test code using patched dependency
    pass
```

### Parametrized Tests

```python
import pytest

@pytest.mark.parametrize("risk_level,requires_approval", [
    ("low", False),
    ("medium", False),
    ("high", True),
    ("critical", True),
])
def test_tool_execution_requires_approval_based_on_risk(
    risk_level,
    requires_approval
):
    tool_exec = ToolExecution(tool_name="nmap", risk_level=risk_level)
    assert tool_exec.requires_approval == requires_approval

@pytest.mark.parametrize("input_data,expected_output", [
    ({"ioc": "192.168.1.1", "type": "ip"}, {"is_malicious": True, "sources": 3}),
    ({"ioc": "example.com", "type": "domain"}, {"is_malicious": False, "sources": 1}),
    ({"ioc": "abc123def", "type": "hash"}, {"is_malicious": False, "sources": 0}),
])
def test_ioc_enrichment_with_various_inputs(input_data, expected_output):
    result = enrich_ioc(**input_data)
    assert result == expected_output
```

### Test Coverage

```python
# Run with coverage reporting
# pytest --cov=app --cov-report=html --cov-report=term-missing

# Minimum coverage requirements:
# - Backend: 80% overall
# - Security-critical modules: 90%
# - Authentication/Authorization: 95%
# - Agent logic: 85%
# - Frontend: 70%

# Exclude from coverage:
# - __pycache__
# - migrations
# - config loading
# - CLI entry points
# - Type stubs (.pyi files)
```

### Pytest Configuration

`pyproject.toml`:
```toml
[tool.pytest.ini_options]
testpaths = ["backend/tests", "frontend/tests"]
python_files = ["test_*.py"]
python_classes = ["Test*"]
python_functions = ["test_*"]
addopts = [
    "--strict-markers",
    "--tb=short",
    "--cov=app",
    "--cov-report=term-missing",
    "--cov-report=html",
    "--cov-fail-under=80",
]
markers = [
    "slow: marks tests as slow",
    "security: marks tests as security-specific",
    "integration: marks tests as integration tests",
    "e2e: marks tests as end-to-end tests",
]
```

---

## Integration Testing

### Database Integration Tests

```python
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

@pytest.fixture(scope="session")
def test_db():
    """Create test database"""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine

@pytest.fixture
def db_session(test_db):
    """Provide isolated database session per test"""
    connection = test_db.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()

def test_workflow_creation_persists_to_database(db_session):
    # Create workflow
    workflow = Workflow(
        id="wf_123",
        name="Test Workflow",
        risk_level="medium"
    )
    db_session.add(workflow)
    db_session.commit()
    
    # Verify persistence
    retrieved = db_session.query(Workflow).filter(Workflow.id == "wf_123").first()
    assert retrieved is not None
    assert retrieved.name == "Test Workflow"
```

### API Integration Tests

```python
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def api_client(db_session):
    """FastAPI test client with mocked database"""
    def get_db_override():
        return db_session
    
    app.dependency_overrides[get_db] = get_db_override
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()

def test_create_workflow_via_api_returns_201(api_client, admin_user):
    # ACT
    response = api_client.post(
        "/api/v1/workflows",
        json={
            "name": "Test Workflow",
            "risk_level": "medium",
            "agent_type": "soc"
        },
        headers={"Authorization": f"Bearer {admin_user.token}"}
    )
    
    # ASSERT
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Test Workflow"
    assert data["id"] is not None

def test_execute_unauthorized_request_returns_403(api_client):
    response = api_client.post(
        "/api/v1/workflows",
        json={"name": "Test"},
        headers={"Authorization": "Bearer invalid_token"}
    )
    assert response.status_code == 401
```

### External Service Integration Tests

```python
import responses
import pytest

@responses.activate
def test_wazuh_integration_success():
    # Mock Wazuh API
    responses.add(
        responses.GET,
        "https://wazuh-api:55000/api/index",
        json={"data": {"api_version": "4.7.0"}},
        status=200
    )
    
    # Test code
    wazuh_client = WazuhClient(base_url="https://wazuh-api:55000")
    result = wazuh_client.get_version()
    
    assert result["data"]["api_version"] == "4.7.0"
```

---

## Security Testing

### SAST (Static Application Security Testing)

```bash
# Semgrep - Pattern-based security scanning
semgrep --config=p/security-audit --config=p/owasp-top-ten backend/app

# Bandit - Python security checker
bandit -r backend/app -f json -o bandit-report.json

# Trivy - Container/dependency scanning
trivy image ghostforge-ai:latest
trivy fs --severity HIGH,CRITICAL .
```

### Dependency Scanning

```bash
# Check for known vulnerabilities
pip-audit --desc
safety check --json

# In CI/CD, fail if vulnerabilities found
pip-audit --exit-code 1
```

### Authorization & RBAC Tests

```python
@pytest.mark.security
class TestAuthorizationBoundaries:
    
    def test_analyst_cannot_approve_critical_workflow(self, db_session):
        analyst = create_user(role="analyst")
        workflow = create_workflow(risk_level="critical")
        
        with pytest.raises(AuthorizationError):
            ApprovalService(db=db_session).approve_workflow(
                workflow_id=workflow.id,
                approved_by=analyst.id
            )
    
    def test_user_can_only_see_own_workflows(self, db_session):
        user1 = create_user(id="user1")
        user2 = create_user(id="user2")
        
        wf1 = create_workflow(owner_id=user1.id)
        wf2 = create_workflow(owner_id=user2.id)
        
        service = WorkflowService(db=db_session)
        user1_workflows = service.get_user_workflows(user_id=user1.id)
        
        assert wf1 in user1_workflows
        assert wf2 not in user1_workflows
    
    def test_sensitive_fields_redacted_for_unauthorized_users(self, db_session):
        analyst = create_user(role="analyst")
        admin = create_user(role="admin")
        
        incident = create_incident(
            owner_id=admin.id,
            sensitive_data="CONFIDENTIAL"
        )
        
        # Analyst sees redacted version
        service = IncidentService(db=db_session)
        incident_data = service.get_incident(
            incident_id=incident.id,
            requested_by=analyst.id
        )
        assert incident_data.sensitive_data is None
        
        # Admin sees full data
        incident_data = service.get_incident(
            incident_id=incident.id,
            requested_by=admin.id
        )
        assert incident_data.sensitive_data == "CONFIDENTIAL"
```

### Input Validation Tests

```python
@pytest.mark.security
class TestInputValidation:
    
    @pytest.mark.parametrize("malicious_input", [
        "'; DROP TABLE users; --",
        "<script>alert('xss')</script>",
        "../../../etc/passwd",
        "very_long_" * 1000,
    ])
    def test_api_rejects_malicious_inputs(self, api_client, malicious_input):
        response = api_client.post(
            "/api/v1/workflows",
            json={"name": malicious_input}
        )
        assert response.status_code in [400, 422]
    
    def test_oversized_request_rejected(self, api_client):
        huge_payload = "x" * (10 * 1024 * 1024)  # 10MB
        response = api_client.post(
            "/api/v1/workflows",
            json={"data": huge_payload}
        )
        assert response.status_code == 413  # Payload Too Large
```

### Audit Logging Tests

```python
@pytest.mark.security
def test_sensitive_action_creates_audit_log(db_session):
    approval_service = ApprovalService(db=db_session)
    
    workflow = create_workflow(risk_level="critical")
    user = create_admin_user()
    
    # Execute sensitive action
    approval_service.approve_workflow(
        workflow_id=workflow.id,
        approved_by=user.id,
        reason="Testing"
    )
    
    # Verify audit log created
    audit_log = db_session.query(AuditLog).filter(
        AuditLog.action == "workflow_approved",
        AuditLog.resource_id == workflow.id
    ).first()
    
    assert audit_log is not None
    assert audit_log.user_id == user.id
    assert audit_log.timestamp is not None
```

---

## Performance Testing

### Load Testing

```python
# Using Locust for performance testing
# locustfile.py

from locust import HttpUser, task, between

class GhostForgeUser(HttpUser):
    wait_time = between(1, 3)
    
    @task(3)
    def list_workflows(self):
        self.client.get("/api/v1/workflows", headers=self.auth_headers)
    
    @task(1)
    def create_workflow(self):
        self.client.post(
            "/api/v1/workflows",
            json={"name": "test", "risk_level": "low"},
            headers=self.auth_headers
        )
    
    def on_start(self):
        # Login
        resp = self.client.post("/api/v1/auth/login", 
            json={"email": "user@example.com", "password": "password"}
        )
        self.auth_headers = {"Authorization": f"Bearer {resp.json()['token']}"}

# Run: locust -f locustfile.py -u 100 -r 10 --run-time 1h
```

### Database Query Performance

```python
@pytest.mark.performance
def test_list_workflows_performance(db_session):
    # Setup: Create 1000 workflows
    for i in range(1000):
        workflow = Workflow(id=f"wf_{i}", name=f"Workflow {i}")
        db_session.add(workflow)
    db_session.commit()
    
    # Measure query time
    import time
    start = time.time()
    
    workflows = db_session.query(Workflow).all()
    
    elapsed = time.time() - start
    
    # Assert performance threshold
    assert elapsed < 0.5, f"Query took {elapsed}s, expected < 0.5s"
```

---

## End-to-End Testing

### Critical User Flows

```python
# tests/e2e/test_alert_triage_flow.py

@pytest.mark.e2e
class TestAlertTriageFlow:
    """Test complete flow from alert ingestion to remediation"""
    
    async def test_complete_alert_triage_workflow(self, api_client, wazuh_mock):
        # 1. Ingest alert
        alert = create_mock_alert(
            severity="high",
            title="Suspicious process execution"
        )
        
        response = api_client.post(
            "/api/v1/alerts/ingest",
            json=alert
        )
        assert response.status_code == 201
        alert_id = response.json()["id"]
        
        # 2. SOC agent triages alert
        response = api_client.post(
            f"/api/v1/alerts/{alert_id}/triage",
            headers=analyst_auth_headers
        )
        assert response.status_code == 202  # Async
        
        # Wait for agent processing
        workflow_id = response.json()["workflow_id"]
        await wait_for_workflow_completion(api_client, workflow_id)
        
        # 3. Verify triage result
        response = api_client.get(
            f"/api/v1/alerts/{alert_id}",
            headers=analyst_auth_headers
        )
        assert response.status_code == 200
        alert_data = response.json()
        assert alert_data["triage_status"] == "completed"
        assert alert_data["severity"] == "high"
        
        # 4. Analyst creates incident
        response = api_client.post(
            "/api/v1/incidents",
            json={
                "alert_id": alert_id,
                "title": alert_data["title"],
                "severity": alert_data["severity"]
            },
            headers=analyst_auth_headers
        )
        assert response.status_code == 201
        incident_id = response.json()["id"]
        
        # 5. Request approval for remediation
        response = api_client.post(
            f"/api/v1/incidents/{incident_id}/request-approval",
            json={"action": "isolate_host"},
            headers=analyst_auth_headers
        )
        assert response.status_code == 202
        approval_id = response.json()["approval_request_id"]
        
        # 6. Manager approves action
        response = api_client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            json={"reason": "Approved for remediation"},
            headers=manager_auth_headers
        )
        assert response.status_code == 200
        
        # 7. Verify remediation executed
        await wait_for_workflow_completion(api_client, response.json()["workflow_id"])
        
        response = api_client.get(
            f"/api/v1/incidents/{incident_id}",
            headers=analyst_auth_headers
        )
        assert response.json()["status"] == "remediated"
```

### Frontend E2E Tests

```typescript
// tests/e2e/alert-triage.spec.ts
import { test, expect } from '@playwright/test';

test.describe('Alert Triage Workflow', () => {
  test('analyst can triage alert and create incident', async ({ page }) => {
    // 1. Login
    await page.goto('http://localhost:3000/login');
    await page.fill('[name="email"]', 'analyst@example.com');
    await page.fill('[name="password"]', 'password123');
    await page.click('button:has-text("Sign In")');
    
    // 2. Navigate to alerts
    await page.goto('http://localhost:3000/soc/alerts');
    await expect(page).toHaveTitle('Alerts - GhostForge AI');
    
    // 3. Find and click alert
    const alertRow = page.locator('tr:has-text("Suspicious process")');
    await alertRow.click();
    
    // 4. Verify triage details
    await expect(page.locator('h1')).toContainText('Alert Details');
    await expect(page.locator('[data-testid="severity"]')).toHaveText('HIGH');
    
    // 5. Click triage button
    await page.click('button:has-text("Triage Alert")');
    
    // 6. Wait for triage to complete
    await expect(page.locator('[data-testid="triage-status"]')).toHaveText('Completed');
    
    // 7. Create incident
    await page.click('button:has-text("Create Incident")');
    await page.fill('[name="incident-title"]', 'Suspicious Process Execution');
    await page.click('button:has-text("Create")');
    
    // 8. Verify incident created
    await expect(page).toHaveURL(/\/incidents\/\d+/);
    await expect(page.locator('h1')).toContainText('Suspicious Process Execution');
  });
});
```

---

## Test Coverage Requirements

### Minimum Coverage by Module

| Module | Minimum Coverage | Notes |
|--------|------------------|-------|
| Authentication | 95% | Critical security path |
| Authorization/RBAC | 95% | Every permission must be tested |
| Approval System | 90% | Gating critical actions |
| Audit Logging | 85% | Compliance requirement |
| API Endpoints | 85% | All paths and error cases |
| Agent Logic | 85% | Core orchestration |
| Memory System | 80% | Including vector operations |
| Tool Execution | 85% | Sandbox isolation critical |
| Integration Adapters | 80% | External dependencies |
| Utils/Helpers | 75% | Non-critical utilities |
| **Overall Backend** | **80%** | Enforced in CI |
| **Overall Frontend** | **70%** | Where practical |

### Coverage Commands

```bash
# Generate coverage report
pytest --cov=app --cov-report=html --cov-report=term-missing

# Check coverage for specific file
pytest --cov=app.services.approval_service --cov-report=term-missing backend/tests/test_approval.py

# View coverage in browser
open htmlcov/index.html

# Fail if below threshold
pytest --cov=app --cov-fail-under=80
```

---

## Continuous Testing in CI/CD

### Pre-Commit

```bash
# Run locally before committing
pre-commit run --all-files

# Or manually:
black backend/ frontend/
ruff check backend/ --fix
mypy backend/
pytest backend/ --cov=app --cov-fail-under=80
```

### GitHub Actions Pipeline

```yaml
name: Test Suite
on: [push, pull_request]

jobs:
  backend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      
      - name: Set up Python
        uses: actions/setup-python@v4
        with:
          python-version: '3.12'
      
      - name: Install dependencies
        run: |
          pip install -r backend/requirements.txt
          pip install -r backend/requirements-dev.txt
      
      - name: Lint with Ruff
        run: ruff check backend/
      
      - name: Format check with Black
        run: black --check backend/
      
      - name: Type check with MyPy
        run: mypy backend/app
      
      - name: Security check with Bandit
        run: bandit -r backend/app -f json
      
      - name: Run tests with coverage
        run: pytest backend/tests --cov=app --cov-fail-under=80 --junitxml=test-results.xml
      
      - name: Upload coverage
        uses: codecov/codecov-action@v3
        with:
          files: ./coverage.xml
  
  frontend-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - uses: actions/setup-node@v3
        with:
          node-version: '20'
      
      - run: npm ci
      - run: npm run lint
      - run: npm run type-check
      - run: npm test -- --coverage
      - run: npm run e2e
```

---

**Last Reviewed:** 2026-05-26  
**Next Review:** 2026-11-26
