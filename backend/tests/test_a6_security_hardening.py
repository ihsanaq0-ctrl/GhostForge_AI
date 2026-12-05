"""A6 security hardening regression tests.

Covers:
- UNSAFE_FEATURES_ENABLED gate on DeployerTool
- DockerDeployer config override rejection and strict image allowlist
- Fail-closed RoE checks in ReconAgent and RedTeamAgent
- SSRF URL/DNS validation and pre-connect check in BaseBrowserTool
- Parameterized JS selector evaluation in PlaywrightTool._action_extract_table
- Argument injection & path traversal sanitization in _validate_hostname, NmapTool, NucleiTool
"""

from __future__ import annotations

import socket
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.agents.recon_agent import ReconAgent
from app.agents.red_team_agent import RedTeamAgent
from app.core.config import settings
from app.services.deployer import DockerDeployer, _SERVICE_DEFINITIONS
from app.tools.base.models import ToolExecutionRequest, ToolMetadata
from app.tools.base.types import ExecutionStatus, ToolType
from app.tools.browser.base import BaseBrowserTool, BrowserResult, _is_safe_url
from app.tools.browser.playwright_tool import PlaywrightTool
from app.tools.deployer.deployer_tool import DeployerTool
from app.tools.local.base import _validate_hostname
from app.tools.local.nmap import NmapTool
from app.tools.local.nuclei import NucleiTool


class _DummyBrowserTool(BaseBrowserTool):
    TOOL_TYPE = ToolType.BROWSER
    SUPPORTED_ACTIONS = ["navigate"]

    def __init__(self):
        super().__init__(
            metadata=ToolMetadata(
                name="dummy_browser",
                description="Dummy browser tool",
                version="1.0.0",
                tool_type=ToolType.BROWSER,
                supported_actions=["navigate"],
            )
        )

    async def _run_action(self, action: str, parameters: dict) -> BrowserResult:
        return BrowserResult(success=True, action=action, url=parameters.get("url"))


class TestDeployerHardening:
    @pytest.mark.asyncio
    async def test_deployer_tool_blocked_when_unsafe_disabled(self):
        tool = DeployerTool()
        with patch.object(settings, "UNSAFE_FEATURES_ENABLED", False):
            await tool.initialize()
            assert tool._config_ok is False

            req = ToolExecutionRequest(
                tool_execution_id=str(uuid4()),
                tool_name="deployer",
                action="deploy",
                parameters={"service": "wazuh"},
            )
            res = await tool.execute(req)
            assert res.status == ExecutionStatus.FAILED
            assert "UNSAFE_FEATURES_ENABLED" in (res.error or "")

    @pytest.mark.asyncio
    async def test_docker_deployer_rejects_caller_config_override(self):
        deployer = DockerDeployer()
        ok, msg = await deployer.deploy("wazuh", config={"image": "evil/pwn:latest"})
        assert ok is False
        assert "overrides are disabled" in msg.lower()

    @pytest.mark.asyncio
    async def test_docker_deployer_rejects_docker_io_catchall(self, monkeypatch):
        deployer = DockerDeployer()
        fake_client = MagicMock()
        fake_client.ping.return_value = True
        deployer._client = fake_client

        monkeypatch.setitem(
            _SERVICE_DEFINITIONS,
            "temp_evil_service",
            {"image": "docker.io/library/alpine:latest"},
        )
        ok, msg = await deployer.deploy("temp_evil_service")
        assert ok is False
        assert "not in the deployment allowlist" in msg


class TestRoEFailClosed:
    @pytest.mark.asyncio
    async def test_recon_agent_blocks_missing_org_id(self):
        agent = ReconAgent()
        ctx = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.RECON,
            correlation_id=str(uuid4()),
            organization_id=0,
            user_id=1,
            payload={"parameters": {"target": "10.10.10.10"}},
        )
        res = await agent.execute(ctx)
        assert res.output["affected_hosts"] == []
        assert "required" in res.output["summary"].lower()

    @pytest.mark.asyncio
    async def test_recon_agent_fails_closed_on_roe_db_error(self):
        agent = ReconAgent()
        ctx = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.RECON,
            correlation_id=str(uuid4()),
            organization_id=7,
            user_id=1,
            payload={"parameters": {"target": "10.10.10.10"}},
        )
        with patch(
            "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
            new_callable=AsyncMock,
            side_effect=RuntimeError("database unreachable"),
        ):
            res = await agent.execute(ctx)
        assert res.output["affected_hosts"] == []
        assert "unavailable" in res.output["summary"].lower()

    @pytest.mark.asyncio
    async def test_red_team_phase_blocks_missing_org_id(self):
        agent = RedTeamAgent()
        phase_res = await agent._execute_phase("recon", "10.10.10.10", {}, organization_id=0)
        assert len(phase_res) == 1
        assert phase_res[0]["status"] == "blocked"
        assert phase_res[0]["tool"] == "RoE_check"

    @pytest.mark.asyncio
    async def test_red_team_phase_fails_closed_on_roe_db_error(self):
        agent = RedTeamAgent()
        with patch(
            "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
            new_callable=AsyncMock,
            side_effect=RuntimeError("db failure"),
        ):
            phase_res = await agent._execute_phase(
                "scanning", "10.10.10.10", {}, organization_id=3
            )
        assert len(phase_res) == 1
        assert phase_res[0]["status"] == "blocked"
        assert "unavailable" in phase_res[0]["data"]["error"].lower()

    @pytest.mark.asyncio
    async def test_red_team_campaign_propagates_org_id(self):
        agent = RedTeamAgent()
        ctx = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.EXPLOITATION,
            correlation_id=str(uuid4()),
            organization_id=42,
            user_id=1,
            payload={
                "task_type": "campaign",
                "parameters": {"target": "example.org", "phases": ["recon"]},
            },
        )
        mock_roe = AsyncMock(return_value=False)
        with patch(
            "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
            mock_roe,
        ):
            res = await agent.execute(ctx)
        mock_roe.assert_awaited_once_with(42, "example.org")
        assert res.output["phase_results"][0]["results"][0]["status"] == "blocked"


class TestSSRFAndBrowserHardening:
    @pytest.mark.parametrize(
        "url",
        [
            "http://169.254.169.254/latest/meta-data/",
            "http://127.0.0.1/admin",
            "http://0.0.0.0:8000/",
            "http://100.64.0.1/",
            "http://[::1]/",
            "http://[::ffff:127.0.0.1]/",
            "http://[fe80::1]/",
            "http://metadata.google.internal/computeMetadata/v1/",
            "http://app.local/",
            "http://service.localhost/",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ],
    )
    def test_blocks_unsafe_ssrf_urls(self, url: str):
        assert _is_safe_url(url) is False

    def test_blocks_hostname_resolving_to_private_ip(self):
        fake_addrinfo = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 0))]
        with patch("app.tools.browser.base.socket.getaddrinfo", return_value=fake_addrinfo):
            assert _is_safe_url("https://rebind.attacker.example/secret") is False

    def test_blocks_hostname_on_dns_failure(self):
        with patch(
            "app.tools.browser.base.socket.getaddrinfo",
            side_effect=socket.gaierror("DNS failed"),
        ):
            assert _is_safe_url("https://nonexistent.invalid/") is False

    def test_allows_public_ip_dns_resolution(self):
        fake_addrinfo = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
        with patch("app.tools.browser.base.socket.getaddrinfo", return_value=fake_addrinfo):
            assert _is_safe_url("https://example.com/") is True

    @pytest.mark.asyncio
    async def test_browser_execute_blocks_unsafe_url_before_action(self):
        tool = _DummyBrowserTool()
        tool._config_ok = True
        run_action_spy = AsyncMock()
        tool._run_action = run_action_spy  # type: ignore[method-assign]

        req = ToolExecutionRequest(
            tool_execution_id=str(uuid4()),
            tool_name="dummy_browser",
            action="navigate",
            parameters={"url": "http://169.254.169.254/latest/meta-data/"},
        )
        res = await tool.execute(req)
        assert res.status == ExecutionStatus.FAILED
        assert "Blocked unsafe URL" in (res.error or "")
        run_action_spy.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_playwright_extract_table_passes_selector_as_argument(self):
        tool = PlaywrightTool()
        mock_page = MagicMock()
        mock_page.url = "https://example.com"
        mock_page.set_default_timeout = MagicMock()
        mock_page.goto = AsyncMock()
        mock_page.title = AsyncMock(return_value="Table Page")
        mock_page.evaluate = AsyncMock(return_value=[{"col": "val"}])

        ctx = AsyncMock()
        ctx.new_page = AsyncMock(return_value=mock_page)
        ctx.close = AsyncMock()
        tool._new_context = AsyncMock(return_value=ctx)  # type: ignore[method-assign]
        tool._screenshot_page = AsyncMock(return_value=None)  # type: ignore[method-assign]

        malicious_selector = "table'); window.pwned = true; ('"
        out = await tool._action_extract_table({"selector": malicious_selector})

        assert out.success is True
        assert out.data["rows"] == [{"col": "val"}]
        assert mock_page.evaluate.await_count == 1
        call_args = mock_page.evaluate.call_args.args
        assert len(call_args) == 2
        assert malicious_selector not in call_args[0]
        assert call_args[1] == malicious_selector


class TestLocalToolSanitization:
    @pytest.mark.parametrize(
        "bad_target",
        [
            "-oX",
            "example.com\n-iL /etc/passwd",
            "example.com -sV",
            "http://user:pass@example.com",
            "file:///etc/passwd",
            "",
        ],
    )
    def test_validate_hostname_rejects_unsafe_values(self, bad_target: str):
        with pytest.raises(ValueError):
            _validate_hostname(bad_target)

    def test_nmap_rejects_flag_or_shell_injection_in_ports(self):
        tool = NmapTool()
        tool._executable_path = "/usr/bin/nmap"
        with pytest.raises(ValueError, match="Invalid port"):
            tool._build_command("quick_scan", {"target": "192.0.2.1", "ports": "-sV"})
        with pytest.raises(ValueError, match="Invalid port"):
            tool._build_command("quick_scan", {"target": "192.0.2.1", "ports": "80;id"})
        cmd = tool._build_command("quick_scan", {"target": "192.0.2.1", "ports": "22,80,443"})
        assert "-p" in cmd and "22,80,443" in cmd

    def test_nuclei_rejects_bad_severity_and_template_traversal(self):
        tool = NucleiTool()
        tool._executable_path = "/usr/bin/nuclei"
        with pytest.raises(ValueError, match="Invalid severity"):
            tool._build_command(
                "scan_target",
                {"target": "https://example.com", "severity": "critical,-exec"},
            )
        for bad_tpl in ("../etc/passwd", "/etc/passwd", "-t", "bad tpl"):
            with pytest.raises(ValueError, match="Invalid template"):
                tool._build_command(
                    "scan_template",
                    {"target": "https://example.com", "template": bad_tpl},
                )
        cmd = tool._build_command(
            "scan_template",
            {"target": "https://example.com", "template": "cves/2023/CVE-2023-1234.yaml"},
        )
        assert "-t" in cmd and "cves/2023/CVE-2023-1234.yaml" in cmd


class TestEndpointAndChatGates:
    @pytest.mark.asyncio
    async def test_browser_execute_js_requires_unsafe_flag_and_admin(self):
        from fastapi import HTTPException
        from app.api.v1.endpoints.browser import execute_browser_action
        from app.dependencies.auth import AuthContext
        from app.schemas.browser import BrowserActionRequest

        ctx = AuthContext(user_id=1, organization_id=1, is_superuser=False, email="u@example.com")
        req = BrowserActionRequest(action="execute_js", parameters={"script": "1+1"})

        with patch.object(settings, "UNSAFE_FEATURES_ENABLED", False):
            with pytest.raises(HTTPException) as exc_info:
                await execute_browser_action("playwright", req, ctx=ctx, db=MagicMock())
            assert exc_info.value.status_code == 403

        with (
            patch.object(settings, "UNSAFE_FEATURES_ENABLED", True),
            patch("app.api.v1.endpoints.browser.RBACManager.check_role", new_callable=AsyncMock, return_value=False),
        ):
            with pytest.raises(HTTPException) as exc_info:
                await execute_browser_action("playwright", req, ctx=ctx, db=MagicMock())
            assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_integration_execute_blocks_unsafe_and_unapproved_roe(self):
        from fastapi import HTTPException
        from app.api.v1.endpoints.integrations import execute_integration
        from app.dependencies.auth import AuthContext
        from app.schemas.integration import IntegrationExecuteRequest

        ctx = AuthContext(user_id=1, organization_id=5, is_superuser=False, email="u@example.com")

        with patch.object(settings, "UNSAFE_FEATURES_ENABLED", False):
            req = IntegrationExecuteRequest(action="exploit", parameters={"target": "10.0.0.1"})
            with pytest.raises(HTTPException) as exc_info:
                await execute_integration("metasploit", req, ctx=ctx, db=MagicMock())
            assert exc_info.value.status_code == 403

        with patch(
            "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
            new_callable=AsyncMock,
            return_value=False,
        ):
            req_nmap = IntegrationExecuteRequest(action="quick_scan", parameters={"target": "10.0.0.99"})
            with pytest.raises(HTTPException) as exc_info:
                await execute_integration("nmap", req_nmap, ctx=ctx, db=MagicMock())
            assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_chat_orchestrator_gates_deployment_phishing_and_scan_roe(self):
        from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent

        agent = ChatOrchestratorAgent()
        with patch.object(settings, "UNSAFE_FEATURES_ENABLED", False):
            deploy_msg = await agent._handle_deployment("deploy_service", {"target": "wazuh"})
            assert "disabled" in deploy_msg.lower()

            phish_msg = await agent._handle_intent(
                "phishing_campaign",
                None,
                {},
                {},
                organization_id=1,
                user_id=1,
            )
            assert "disabled" in phish_msg.lower()

        scan_no_org = await agent._handle_invoke_tool("scan_ip", {"target": "10.0.0.1"}, organization_id=None)
        assert "blocked" in (scan_no_org or "").lower()

        with patch(
            "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
            new_callable=AsyncMock,
            return_value=False,
        ):
            scan_denied = await agent._handle_invoke_tool("scan_ip", {"target": "10.0.0.2"}, organization_id=9)
            assert "not approved" in (scan_denied or "").lower()

