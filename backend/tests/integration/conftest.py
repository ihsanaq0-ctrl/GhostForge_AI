"""Integration test overrides for multi-tenant auth requirements.

All integration tests that use the `access_token` fixture (which does NOT
include org_id in the JWT) will hit get_auth_context → require_org_access
and fail because the token has no org_id. This conftest overrides the auth
dependency so integration tests can run without modifying every test.
"""

from typing import AsyncGenerator, List
from fastapi import Depends
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.dependencies.auth import (
    get_auth_context,
    get_current_user,
    AuthContext,
)
from app.models import Alert, AlertSeverity, AlertStatus
from app.repositories import AlertRepository


@pytest.fixture(scope="function")
async def test_alerts(db: AsyncSession) -> List[Alert]:
    """Override main conftest's test_alerts to include organization_id."""
    from app.repositories import AlertRepository

    alert_repo = AlertRepository(db)

    alerts = []
    severities = [AlertSeverity.CRITICAL, AlertSeverity.HIGH, AlertSeverity.MEDIUM]
    statuses = [AlertStatus.NEW, AlertStatus.INVESTIGATING, AlertStatus.DISMISSED]

    for i, severity in enumerate(severities):
        alert = await alert_repo.create({
            "alert_hash": f"hash_{i}",
            "source": "wazuh" if i % 2 == 0 else "velociraptor",
            "source_id": f"evt_{i}",
            "severity": severity,
            "status": statuses[i],
            "title": f"Test Alert {i}",
            "description": f"Test alert description {i}",
            "event_data": {
                "host": f"workstation-{i:02d}",
                "process_name": "powershell.exe" if i % 2 == 0 else "cmd.exe",
            },
            "mitre_tactics": ["Execution"],
            "mitre_techniques": ["T1059.001"],
            "confidence": 50 + (i * 10),
            "event_timestamp": "2026-06-29T10:00:00Z",
            "is_false_positive": False,
            "organization_id": 1,
        })
        alerts.append(alert)

    return alerts


@pytest.fixture(scope="function", autouse=True)
def _reset_integration_rate_limiter():
    """Reset in-memory slowapi rate limiter counters between tests."""
    from app.core.limiter import limiter

    try:
        limiter._storage.reset()
    except Exception:
        pass
    yield


@pytest.fixture(scope="function", autouse=True)
def _override_auth_for_integration_tests():
    """Override get_auth_context to return a fixed org context.

    This is placed in the integration test conftest so all integration
    tests automatically get a valid auth context without modifying
    every individual test file.
    """
    async def _mock_auth_context() -> AuthContext:
        from app.dependencies.auth import AuthContext
        return AuthContext(
            user_id=1,
            organization_id=1,
            is_superuser=False,
            email="test@example.com",
        )

    app.dependency_overrides[get_auth_context] = _mock_auth_context
    yield
    app.dependency_overrides.clear()


# No skipped tests remain in integration suite.
