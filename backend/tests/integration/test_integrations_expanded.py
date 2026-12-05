"""Expanded integration tests for Integration endpoints.

Covers: GET /integrations, GET /{name}/health, POST /{name}/execute,
POST /notify, and error paths with mocked ToolRegistry.
"""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import User
from app.core.security import jwt_manager
from app.dependencies.auth import get_auth_context

def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(autouse=True)
async def _seed_integration_rbac(db: AsyncSession):
    """Ensure mocked integration caller (user_id=1, org_id=1) holds Organization Admin RBAC."""
    from sqlalchemy import select
    from app.models import Organization, OrganizationMember, OrganizationRole, Role

    org = (await db.execute(select(Organization).where(Organization.id == 1))).scalar_one_or_none()
    if org is None:
        org = Organization(id=1, name="Integration Test Org", slug="integration-test-org")
        db.add(org)
        await db.flush()

    user = (await db.execute(select(User).where(User.id == 1))).scalar_one_or_none()
    if user is None:
        user = User(
            id=1,
            email="integ-admin@example.com",
            username="integadmin",
            full_name="Integ Admin",
            password_hash="x",
            is_active=True,
            is_verified=True,
            is_superuser=False,
        )
        db.add(user)
        await db.flush()

    role = (await db.execute(select(Role).where(Role.name == "Organization Admin"))).scalar_one_or_none()
    if role is None:
        role = Role(name="Organization Admin", description="Admin", is_system=True)
        db.add(role)
        await db.flush()

    org_role = (await db.execute(
        select(OrganizationRole).where(
            OrganizationRole.organization_id == org.id,
            OrganizationRole.role_id == role.id,
        )
    )).scalar_one_or_none()
    if org_role is None:
        org_role = OrganizationRole(name="Organization Admin", organization_id=org.id, role_id=role.id)
        db.add(org_role)
        await db.flush()

    member = (await db.execute(
        select(OrganizationMember).where(
            OrganizationMember.user_id == user.id,
            OrganizationMember.organization_id == org.id,
        )
    )).scalar_one_or_none()
    if member is None:
        db.add(OrganizationMember(user_id=user.id, organization_id=org.id, role_id=org_role.id))
    elif member.role_id is None:
        member.role_id = org_role.id
        db.add(member)

    await db.commit()
    yield

# ToolRegistry is imported inside function bodies, patch at source:
_REGISTRY_PATH = "app.tools.registry.registry.ToolRegistry"


# ======================================================================
# Integration Fixtures
# ======================================================================

def _make_mock_tool(name: str, tool_type: str = "integration",
                    enabled: bool = True, healthy: bool = True,
                    actions: list = None, tags: list = None):
    """Create a realistic mock integration tool."""
    tool = MagicMock()
    tool.name = name
    tool.metadata = MagicMock()
    tool.metadata.name = name
    tool.metadata.version = "1.0.0"
    tool.metadata.enabled = enabled
    tool.metadata.tags = tags or []

    type_mock = MagicMock()
    type_mock.value = tool_type
    tool.metadata.tool_type = type_mock
    tool.metadata.supported_actions = actions or [f"{name}_action_1", f"{name}_action_2"]

    tool.runtime = MagicMock()
    status_mock = MagicMock()
    status_mock.value = "active"
    tool.runtime.status = status_mock

    health = MagicMock()
    health.healthy = healthy
    health.status = status_mock
    health.checks = {f"{name}_check": healthy}
    health.message = "OK" if healthy else "Connection refused"
    health.checked_at = datetime.now(timezone.utc)
    tool.health_check = AsyncMock(return_value=health)

    result = MagicMock()
    result.status = MagicMock()
    result.status.value = "success"
    result.normalized_output = {"data": f"{name}_result"}
    result.error = None
    result.execution_time_ms = 42.0
    tool.execute = AsyncMock(return_value=result)

    return tool


# ======================================================================
# List Integrations
# ======================================================================

@pytest.mark.asyncio
class TestListIntegrations:
    """Tests for GET /api/v1/integrations"""

    async def test_list_empty(self, client: AsyncClient, access_token: str):
        """Listing integrations with empty registry should return empty list."""
        mock_registry = MagicMock()
        mock_registry.list_tools = AsyncMock(return_value=[])
        mock_registry.get_tool_by_name = AsyncMock(return_value=None)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 0

    async def test_list_with_tools(self, client: AsyncClient, access_token: str):
        """Listing integrations with registered tools should return them."""
        wazuh = _make_mock_tool("wazuh", healthy=True)
        slack = _make_mock_tool("slack", tool_type="notification", healthy=True)

        mock_registry = MagicMock()
        wazuh_info = MagicMock()
        wazuh_info.name = "wazuh"
        slack_info = MagicMock()
        slack_info.name = "slack"
        mock_registry.list_tools = AsyncMock(return_value=[wazuh_info, slack_info])

        async def _get_tool(name):
            if name == "wazuh":
                return wazuh
            if name == "slack":
                return slack
            return None
        mock_registry.get_tool_by_name = _get_tool

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 2
            assert len(data["integrations"]) == 2

    async def test_list_unauthenticated(self, client: AsyncClient):
        """Listing integrations without auth should fail."""
        app.dependency_overrides.pop(get_auth_context, None)
        response = await client.get("/api/v1/integrations")
        assert response.status_code in (401, 403)

    async def test_list_invalid_token(self, client: AsyncClient):
        """Listing integrations with invalid token should fail."""
        app.dependency_overrides.pop(get_auth_context, None)
        response = await client.get(
            "/api/v1/integrations",
            headers=_auth_header("bad_token"),
        )
        assert response.status_code == 401

    async def test_list_with_unhealthy_tool(self, client: AsyncClient, access_token: str):
        """Unhealthy tools should show healthy=false."""
        unhealthy = _make_mock_tool("wazuh", healthy=False)

        mock_registry = MagicMock()
        info = MagicMock()
        info.name = "wazuh"
        mock_registry.list_tools = AsyncMock(return_value=[info])

        async def _get_tool(name):
            return unhealthy
        mock_registry.get_tool_by_name = _get_tool

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["integrations"][0]["healthy"] is False


# ======================================================================
# Integration Health
# ======================================================================

@pytest.mark.asyncio
class TestIntegrationHealth:
    """Tests for GET /api/v1/integrations/{name}/health"""

    async def test_health_success(self, client: AsyncClient, access_token: str):
        """Health check for a valid tool should return status."""
        tool = _make_mock_tool("wazuh", healthy=True)

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations/wazuh/health",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["name"] == "wazuh"
            assert data["healthy"] is True

    async def test_health_not_found(self, client: AsyncClient, access_token: str):
        """Health check for nonexistent tool should return 404."""
        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(side_effect=Exception("Not found"))

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations/nonexistent/health",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 404

    async def test_health_unauthenticated(self, client: AsyncClient):
        """Health check without auth should fail."""
        app.dependency_overrides.pop(get_auth_context, None)
        response = await client.get("/api/v1/integrations/wazuh/health")
        assert response.status_code in (401, 403)

    async def test_health_unhealthy_tool(self, client: AsyncClient, access_token: str):
        """Unhealthy tool should report healthy=false."""
        tool = _make_mock_tool("misp", healthy=False)

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.get(
                "/api/v1/integrations/misp/health",
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["healthy"] is False


# ======================================================================
# Execute Integration
# ======================================================================

@pytest.mark.asyncio
class TestExecuteIntegration:
    """Tests for POST /api/v1/integrations/{name}/execute"""

    async def test_execute_success(self, client: AsyncClient, access_token: str):
        """Executing an action on a valid tool should return results."""
        tool = _make_mock_tool("abuseipdb")

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/abuseipdb/execute",
                json={
                    "action": "check_ip",
                    "parameters": {"ip": "8.8.8.8"},
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["action"] == "check_ip"
            assert data["tool_name"] == "abuseipdb"

    async def test_execute_not_found(self, client: AsyncClient, access_token: str):
        """Executing on nonexistent tool should return 404."""
        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(side_effect=Exception("Not found"))

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/nonexistent/execute",
                json={"action": "test", "parameters": {}},
                headers=_auth_header(access_token),
            )
            assert response.status_code == 404

    async def test_execute_unauthenticated(self, client: AsyncClient):
        """Executing without auth should fail."""
        app.dependency_overrides.pop(get_auth_context, None)
        response = await client.post(
            "/api/v1/integrations/wazuh/execute",
            json={"action": "test", "parameters": {}},
        )
        assert response.status_code in (401, 403)

    async def test_execute_with_error_result(self, client: AsyncClient, access_token: str):
        """When tool returns error, it should be reflected in response."""
        tool = _make_mock_tool("velociraptor")
        tool.execute = AsyncMock(return_value=MagicMock(
            status=MagicMock(value="error"),
            normalized_output={},
            error="Connection timed out",
            execution_time_ms=5000.0,
        ))

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/velociraptor/execute",
                json={"action": "fetch_alerts", "parameters": {}},
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is False
            assert data["error"] == "Connection timed out"

    async def test_execute_missing_action_field(self, client: AsyncClient, access_token: str):
        """Executing without action field should fail validation."""
        response = await client.post(
            "/api/v1/integrations/wazuh/execute",
            json={"parameters": {}},
            headers=_auth_header(access_token),
        )
        assert response.status_code == 422


# ======================================================================
# Notifications
# ======================================================================

@pytest.mark.asyncio
class TestNotifications:
    """Tests for POST /api/v1/integrations/notify"""

    async def test_notify_slack_success(self, client: AsyncClient, access_token: str):
        """Sending notification via Slack should succeed."""
        tool = _make_mock_tool("slack", tool_type="notification")

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/notify",
                json={
                    "channel": "slack",
                    "to": "#alerts",
                    "subject": "Test Alert",
                    "body": "This is a test notification",
                    "severity": "high",
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["channel"] == "slack"

    async def test_notify_email_success(self, client: AsyncClient, access_token: str):
        """Sending notification via email should succeed."""
        tool = _make_mock_tool("email", tool_type="notification")

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/notify",
                json={
                    "channel": "email",
                    "to": "admin@example.com",
                    "subject": "Security Alert",
                    "body": "Alert details...",
                    "severity": "critical",
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert data["channel"] == "email"

    async def test_notify_unsupported_channel(self, client: AsyncClient, access_token: str):
        """Unsupported channel should return 400."""
        response = await client.post(
            "/api/v1/integrations/notify",
            json={
                "channel": "sms",
                "to": "+1234567890",
                "body": "Test",
            },
            headers=_auth_header(access_token),
        )
        assert response.status_code == 400
        assert "Unsupported notification channel" in response.json()["detail"]

    async def test_notify_unauthenticated(self, client: AsyncClient):
        """Notify without auth should fail."""
        app.dependency_overrides.pop(get_auth_context, None)
        response = await client.post(
            "/api/v1/integrations/notify",
            json={
                "channel": "slack",
                "to": "#general",
                "body": "Test",
            },
        )
        assert response.status_code in (401, 403)

    async def test_notify_missing_fields(self, client: AsyncClient, access_token: str):
        """Notify with missing required fields should fail validation."""
        response = await client.post(
            "/api/v1/integrations/notify",
            json={"channel": "slack"},
            headers=_auth_header(access_token),
        )
        assert response.status_code == 422

    async def test_notify_tool_not_available(self, client: AsyncClient, access_token: str):
        """If notification tool is not registered, should return 404."""
        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(side_effect=Exception("Not found"))

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/notify",
                json={
                    "channel": "slack",
                    "to": "#general",
                    "body": "Test message",
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 404

    async def test_notify_with_default_severity(self, client: AsyncClient, access_token: str):
        """Notification without explicit severity should default to info."""
        tool = _make_mock_tool("slack", tool_type="notification")

        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(return_value=tool)

        with patch(_REGISTRY_PATH) as mock_tr_cls:
            mock_tr_cls.get_instance = AsyncMock(return_value=mock_registry)

            response = await client.post(
                "/api/v1/integrations/notify",
                json={
                    "channel": "slack",
                    "to": "#general",
                    "body": "Info message",
                },
                headers=_auth_header(access_token),
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True


# ======================================================================
# Auth requirement across all integration endpoints
# ======================================================================

@pytest.mark.asyncio
class TestIntegrationAuth:
    """Verify all integration endpoints require authentication."""

    async def test_list_requires_auth(self, client: AsyncClient):
        app.dependency_overrides.pop(get_auth_context, None)
        resp = await client.get("/api/v1/integrations")
        assert resp.status_code in (401, 403)

    async def test_health_requires_auth(self, client: AsyncClient):
        app.dependency_overrides.pop(get_auth_context, None)
        resp = await client.get("/api/v1/integrations/wazuh/health")
        assert resp.status_code in (401, 403)

    async def test_execute_requires_auth(self, client: AsyncClient):
        app.dependency_overrides.pop(get_auth_context, None)
        resp = await client.post(
            "/api/v1/integrations/wazuh/execute",
            json={"action": "test", "parameters": {}},
        )
        assert resp.status_code in (401, 403)

    async def test_notify_requires_auth(self, client: AsyncClient):
        app.dependency_overrides.pop(get_auth_context, None)
        resp = await client.post(
            "/api/v1/integrations/notify",
            json={"channel": "slack", "to": "#test", "body": "test"},
        )
        assert resp.status_code in (401, 403)
