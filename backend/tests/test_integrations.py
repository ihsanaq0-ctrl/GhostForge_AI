"""Unit tests for Phase 4.1: Free Security Integration Adapters.

Tests cover:
- BaseIntegrationTool: execute, health_check, error handling
- Each integration tool: Wazuh, Velociraptor, MISP, AbuseIPDB, OTX
- Each notification tool: Slack, Email
- Graceful fallback when tools are unconfigured
- Real HTTP client mocking via httpx transport
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.tools.base.models import ToolExecutionRequest, ToolMetadata
from app.tools.base.types import ExecutionStatus, ToolType

from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult
from app.tools.integrations.wazuh import WazuhTool
from app.tools.integrations.velociraptor import VelociraptorTool
from app.tools.integrations.misp import MISPTool
from app.tools.integrations.abuseipdb import AbuseIPDBTool
from app.tools.integrations.otx import OTXTool
from app.tools.notifications.slack import SlackNotifier
from app.tools.notifications.email import EmailNotifier
from app.tools.notifications.base import NotificationMessage


# ====== Fixtures ======


@pytest.fixture
def exec_request():
    """Base ToolExecutionRequest for tests."""
    return ToolExecutionRequest(
        tool_name="test",
        action="test_action",
        parameters={},
    )


# ====== IntegrationAlert / IntegrationResult ======


class TestIntegrationModels:
    """Test Pydantic models for integration data."""

    def test_integration_alert_defaults(self):
        alert = IntegrationAlert(source="test", source_id="123", title="Test Alert")
        assert alert.severity == "medium"
        assert alert.description is None
        assert alert.mitre_tactics is None

    def test_integration_alert_full(self):
        alert = IntegrationAlert(
            source="wazuh",
            source_id="wazuh-001",
            title="Suspicious Process",
            description="Process with suspicious params",
            severity="high",
            event_timestamp="2026-07-01T00:00:00Z",
            event_data={"key": "value"},
            mitre_tactics=["Execution"],
            mitre_techniques=["T1059.001"],
        )
        assert alert.severity == "high"
        assert alert.mitre_tactics == ["Execution"]

    def test_integration_result_defaults(self):
        result = IntegrationResult(success=True)
        assert result.alerts == []
        assert result.errors == []
        assert result.message == ""

    def test_integration_result_with_alerts(self):
        alert = IntegrationAlert(source="test", source_id="1", title="A")
        result = IntegrationResult(success=True, alerts=[alert], message="Fetched 1 alert")
        assert len(result.alerts) == 1
        assert result.message == "Fetched 1 alert"


# ====== BaseIntegrationTool Tests ======


class TestBaseIntegrationTool:
    """Test base integration tool functionality."""

    @pytest.mark.asyncio
    async def test_execute_rejects_unknown_action(self):
        """Unsupported action should return FAILED without calling _fetch_impl."""
        tool = WazuhTool()
        request = ToolExecutionRequest(tool_name="wazuh", action="invalid_action", parameters={})
        result = await tool.execute(request)
        assert result.status == ExecutionStatus.FAILED
        assert "not supported" in (result.error or "")

    @pytest.mark.asyncio
    async def test_execute_returns_failed_when_not_configured(self):
        """Unconfigured tool should return FAILED with config message."""
        tool = WazuhTool()
        request = ToolExecutionRequest(tool_name="wazuh", action="fetch_alerts", parameters={})
        result = await tool.execute(request)
        assert result.status == ExecutionStatus.FAILED
        assert "not configured" in (result.error or "").lower()

    @pytest.mark.asyncio
    async def test_health_check_returns_unconfigured(self):
        """Health check on unconfigured tool should show as unconfigured, not ERROR."""
        tool = WazuhTool()
        health = await tool.health_check()
        assert health.healthy is False
        assert "not configured" in health.message.lower()

    @pytest.mark.asyncio
    async def test_health_check_returns_ready_status_unconfigured(self):
        """Unconfigured tools should show READY status, not ERROR."""
        tool = WazuhTool()
        health = await tool.health_check()
        assert health.status.value == "ready"


# ====== WazuhTool Tests ======


class TestWazuhTool:
    """Test Wazuh SIEM integration tool."""

    def test_init_unconfigured(self):
        tool = WazuhTool()
        assert tool._config_ok is False
        assert tool.metadata.name == "wazuh"

    def test_init_configured(self):
        tool = WazuhTool(base_url="https://wazuh:55000", api_token="test-token")
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_fetch_alerts_mocked(self):
        """Test fetch_alerts with mocked HTTP response."""
        tool = WazuhTool(base_url="https://wazuh:55000", api_token="test-token")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "items": [
                    {
                        "id": "alert-001",
                        "rule": {
                            "description": "Test alert",
                            "level": 10,
                        },
                        "timestamp": "2026-07-01T00:00:00Z",
                        "mitre": {
                            "tactic": "Execution",
                            "technique": "T1059.001",
                        },
                    }
                ]
            }
        }
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="wazuh",
                    action="fetch_alerts",
                    parameters={"limit": 10},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert result.normalized_output.get("alerts_count", 0) > 0

    @pytest.mark.asyncio
    async def test_health_check_configured(self):
        """Health check with configured tool should attempt API call."""
        tool = WazuhTool(base_url="https://wazuh:55000", api_token="test-token")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            health = await tool.health_check()

        assert health.checks.get("api_reachable") is True


# ====== VelociraptorTool Tests ======


class TestVelociraptorTool:
    """Test Velociraptor DFIR integration tool."""

    def test_init_unconfigured(self):
        tool = VelociraptorTool()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = VelociraptorTool(base_url="https://velociraptor:8000", api_key="test-key")
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_collect_artifact_mocked(self):
        """Test collect_artifact action."""
        tool = VelociraptorTool(base_url="https://velociraptor:8000", api_key="test-key")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"flow_id": "flow-001"}
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="velociraptor",
                    action="collect_artifact",
                    parameters={"artifact": "Windows.Persistence.*", "host": "workstation-01"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert result.normalized_output.get("alerts_count", 0) >= 0


# ====== MISPTool Tests ======


class TestMISPTool:
    """Test MISP threat intelligence tool."""

    def test_init_unconfigured(self):
        tool = MISPTool()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = MISPTool(base_url="https://misp.local", api_key="test-key")
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_lookup_ioc_mocked(self):
        """Test IOC lookup action."""
        tool = MISPTool(base_url="https://misp.local", api_key="test-key")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "response": [
                {
                    "Event": {
                        "id": "100",
                        "info": "Suspicious IP activity",
                        "threat_level_id": "1",
                        "timestamp": "2026-07-01T00:00:00Z",
                    }
                }
            ]
        }
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="misp",
                    action="lookup_ioc",
                    parameters={"value": "8.8.8.8", "type": "ip"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS


# ====== AbuseIPDBTool Tests ======


class TestAbuseIPDBTool:
    """Test AbuseIPDB integration tool."""

    def test_init_unconfigured(self):
        tool = AbuseIPDBTool()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = AbuseIPDBTool(api_key="test-key")
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_check_ip_mocked(self):
        """Test IP reputation check."""
        tool = AbuseIPDBTool(api_key="test-key")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "data": {
                "ipAddress": "8.8.8.8",
                "isPublic": True,
                "abuseConfidenceScore": 85,
                "totalReports": 42,
                "isWhitelisted": False,
                "countryCode": "US",
                "domain": "dns.google",
                "lastReportedAt": "2026-07-01T00:00:00Z",
            }
        }
        mock_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="abuseipdb",
                    action="check_ip",
                    parameters={"ip": "8.8.8.8"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        # High confidence should create a critical severity alert
        assert result.normalized_output.get("alerts_count", 0) > 0


# ====== OTXTool Tests ======


class TestOTXTool:
    """Test AlienVault OTX integration tool."""

    def test_init_unconfigured(self):
        tool = OTXTool()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = OTXTool(api_key="test-key")
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_lookup_ioc_mocked(self):
        """Test IOC lookup."""
        tool = OTXTool(api_key="test-key")

        mock_gen_response = MagicMock()
        mock_gen_response.status_code = 200
        mock_gen_response.json.return_value = {
            "pulse_info": {
                "count": 3,
                "pulses": [
                    {"name": "Malicious IPs", "adversary": "APT-42"},
                    {"name": "C2 Servers", "adversary": "Unknown"},
                ],
            }
        }
        mock_gen_response.raise_for_status = MagicMock()

        mock_rep_response = MagicMock()
        mock_rep_response.status_code = 200
        mock_rep_response.json.return_value = {
            "reputation": {"reputation_score": 5},
            "geo": {"country_code": "US"},
        }
        mock_rep_response.raise_for_status = MagicMock()

        mock_dns_response = MagicMock()
        mock_dns_response.status_code = 200
        mock_dns_response.json.return_value = {"passive_dns": []}
        mock_dns_response.raise_for_status = MagicMock()

        mock_client = AsyncMock()
        mock_client.get.side_effect = [mock_gen_response, mock_rep_response, mock_dns_response]
        mock_client.is_closed = False

        with patch.object(tool, "_get_client", return_value=mock_client):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="otx",
                    action="lookup_ioc",
                    parameters={"value": "8.8.8.8", "type": "ip"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS


# ====== SlackNotifier Tests ======


class TestSlackNotifier:
    """Test Slack webhook notification tool."""

    def test_init_unconfigured(self):
        tool = SlackNotifier()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = SlackNotifier(webhook_url="https://hooks.slack.com/services/T00/B00/xxx")
        assert tool._config_ok is True

    def test_init_invalid_webhook(self):
        tool = SlackNotifier(webhook_url="https://example.com/not-slack")
        assert tool._config_ok is False

    @pytest.mark.asyncio
    async def test_execute_send_message_mocked(self):
        """Test sending a Slack message via webhook."""
        tool = SlackNotifier(webhook_url="https://hooks.slack.com/services/T00/B00/xxx")

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.raise_for_status = MagicMock()

        with patch("httpx.AsyncClient.post", return_value=mock_response):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="slack",
                    action="send_message",
                    parameters={
                        "to": "#alerts",
                        "subject": "Test Alert",
                        "body": "This is a test notification",
                        "severity": "high",
                    },
                )
            )

        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_health_check_unconfigured(self):
        tool = SlackNotifier()
        health = await tool.health_check()
        assert health.healthy is False

    @pytest.mark.asyncio
    async def test_health_check_configured(self):
        tool = SlackNotifier(webhook_url="https://hooks.slack.com/services/T00/B00/xxx")
        health = await tool.health_check()
        assert health.healthy is True


# ====== EmailNotifier Tests ======


class TestEmailNotifier:
    """Test SMTP email notification tool."""

    def test_init_unconfigured(self):
        tool = EmailNotifier()
        assert tool._config_ok is False

    def test_init_configured(self):
        tool = EmailNotifier(host="smtp.example.com", port=587)
        assert tool._config_ok is True

    @pytest.mark.asyncio
    async def test_execute_send_email_mocked(self):
        """Test sending an email via SMTP."""
        tool = EmailNotifier(
            host="smtp.example.com",
            port=587,
            user="user",
            password="pass",
            from_addr="ghostforge@example.com",
        )

        # Patch _send_impl directly since asyncio.to_thread
        # doesn't propagate smtplib mocks across threads
        with patch.object(
            tool, "_send_impl",
            return_value={"success": True, "to": "analyst@example.com", "subject": "Test Email"},
        ):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="email",
                    action="send_email",
                    parameters={
                        "to": "analyst@example.com",
                        "subject": "Test Email",
                        "body": "This is a test email",
                        "severity": "critical",
                    },
                )
            )

        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_health_check_configured_mocked(self):
        """Health check should attempt SMTP connection."""
        tool = EmailNotifier(host="smtp.example.com", port=587)

        with patch("smtplib.SMTP") as mock_smtp:
            mock_instance = MagicMock()
            mock_smtp.return_value.__enter__.return_value = mock_instance

            health = await tool.health_check()
            assert health.healthy is True


# ====== NotificationMessage ======


class TestNotificationMessage:
    """Test notification message model."""

    def test_defaults(self):
        msg = NotificationMessage(to="#alerts", body="test")
        assert msg.subject == ""
        assert msg.severity == "info"

    def test_full(self):
        msg = NotificationMessage(
            to="analyst@example.com",
            subject="Critical Alert",
            body="Immediate attention required",
            severity="critical",
        )
        assert msg.severity == "critical"
        assert msg.subject == "Critical Alert"
