"""Unit tests for Tool Manager (Phase 2 Step 2)."""

import pytest
from uuid import UUID, uuid4
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.tools.base.models import (
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolHealthReport,
    ToolMetadata,
    ToolRuntimeState,
)
from app.tools.base.tool import BaseTool
from app.tools.base.types import (
    CredentialType,
    ExecutionStatus,
    ToolStatus,
    ToolType,
)
from app.tools.registry.registry import (
    ToolAlreadyRegisteredError,
    ToolNotFoundError,
    ToolRegistry,
    ToolRegistryError,
)


# ====== Mock Tool for Testing ======


class MockTool(BaseTool):
    """Concrete tool implementation for testing."""

    TOOL_TYPE = ToolType.UTILITY
    SUPPORTED_ACTIONS = ["scan", "analyze", "report"]
    TOOL_VERSION = "2.0.0"
    REQUIRES_CREDENTIALS = False

    def __init__(self, metadata: ToolMetadata, fail_init: bool = False):
        super().__init__(metadata)
        self._fail_init = fail_init
        self._healthy = True

    async def initialize(self) -> None:
        if self._fail_init:
            raise RuntimeError("Tool init failed")

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        self._mark_busy(request.tool_execution_id)
        try:
            if request.action not in self.SUPPORTED_ACTIONS:
                return self._build_result(
                    request=request,
                    status=ExecutionStatus.FAILED,
                    error=f"Action '{request.action}' not supported",
                )

            return self._build_result(
                request=request,
                status=ExecutionStatus.SUCCESS,
                raw_output={"data": f"executed {request.action}"},
                normalized_output={"findings": [{"action": request.action}]},
                started_at=datetime.utcnow(),
            )
        finally:
            self._mark_ready()

    async def health_check(self) -> ToolHealthReport:
        return ToolHealthReport(
            tool_id=self.tool_id,
            healthy=self._healthy,
            status=self.runtime.status,
            checks={"disk": True},
            message="OK" if self._healthy else "Not OK",
            checked_at=datetime.utcnow(),
        )


# ====== Enum Tests ======


class TestToolTypes:
    """Test ToolType enum values."""

    def test_tool_type_values(self):
        assert ToolType.RECON == "recon"
        assert ToolType.SCANNER == "scanner"
        assert ToolType.THREAT_INTEL == "threat_intel"
        assert ToolType.DFIR == "dfir"
        assert ToolType.SIEM == "siem"
        assert ToolType.REPORTING == "reporting"
        assert ToolType.UTILITY == "utility"

    def test_tool_status_values(self):
        assert ToolStatus.INITIALIZING == "initializing"
        assert ToolStatus.READY == "ready"
        assert ToolStatus.BUSY == "busy"
        assert ToolStatus.ERROR == "error"
        assert ToolStatus.DISABLED == "disabled"
        assert ToolStatus.SHUTDOWN == "shutdown"

    def test_execution_status_values(self):
        assert ExecutionStatus.SUCCESS == "success"
        assert ExecutionStatus.FAILED == "failed"
        assert ExecutionStatus.TIMEOUT == "timeout"
        assert ExecutionStatus.CANCELLED == "cancelled"

    def test_credential_type_values(self):
        assert CredentialType.NONE == "none"
        assert CredentialType.API_KEY == "api_key"
        assert CredentialType.USERNAME_PASSWORD == "username_password"
        assert CredentialType.TOKEN == "token"
        assert CredentialType.CERTIFICATE == "certificate"


# ====== Pydantic Model Tests ======


class TestToolMetadata:
    """Test ToolMetadata Pydantic model."""

    def test_create_metadata_defaults(self):
        meta = ToolMetadata(
            name="test-tool",
            description="A test tool",
            version="1.0.0",
            tool_type=ToolType.UTILITY,
        )
        assert meta.name == "test-tool"
        assert isinstance(meta.tool_id, UUID)
        assert meta.enabled is True
        assert meta.requires_credentials is False
        assert meta.credential_type == CredentialType.NONE
        assert meta.supported_actions == []
        assert meta.timeout_seconds == 300

    def test_metadata_frozen(self):
        meta = ToolMetadata(
            name="test-tool",
            description="Test",
            version="1.0.0",
            tool_type=ToolType.RECON,
        )
        with pytest.raises(Exception):
            meta.name = "new-name"

    def test_metadata_actions_deduplication(self):
        meta = ToolMetadata(
            name="test-tool",
            description="Test",
            version="1.0.0",
            tool_type=ToolType.UTILITY,
            supported_actions=["scan", "scan", "report"],
        )
        assert len(meta.supported_actions) == 2
        assert "scan" in meta.supported_actions
        assert "report" in meta.supported_actions

    def test_metadata_name_too_short(self):
        with pytest.raises(Exception):
            ToolMetadata(
                name="ab",
                description="Test",
                version="1.0.0",
                tool_type=ToolType.SCANNER,
            )

    def test_metadata_bad_version(self):
        with pytest.raises(Exception):
            ToolMetadata(
                name="test-tool",
                description="Test",
                version="bad",
                tool_type=ToolType.DFIR,
            )


class TestToolRuntimeState:
    """Test ToolRuntimeState model."""

    def test_defaults(self):
        state = ToolRuntimeState(tool_id=uuid4())
        assert state.status == ToolStatus.INITIALIZING
        assert state.execution_count == 0
        assert state.error_count == 0
        assert state.active_execution_id is None


class TestToolExecutionRequest:
    """Test ToolExecutionRequest model."""

    def test_create_request(self):
        req = ToolExecutionRequest(
            tool_name="nmap",
            action="scan",
            parameters={"target": "10.0.0.1"},
        )
        assert req.tool_name == "nmap"
        assert req.action == "scan"
        assert req.parameters == {"target": "10.0.0.1"}
        assert isinstance(req.tool_execution_id, str)
        assert len(req.tool_execution_id) > 0

    def test_timeout_bounds(self):
        with pytest.raises(Exception):
            ToolExecutionRequest(
                tool_name="test",
                action="run",
                parameters={},
                timeout_seconds=0,
            )


class TestToolExecutionResult:
    """Test ToolExecutionResult model."""

    def test_success_result(self):
        result = ToolExecutionResult(
            tool_execution_id="exec-1",
            tool_name="nmap",
            action="scan",
            status=ExecutionStatus.SUCCESS,
            raw_output={"ports": [22, 80]},
        )
        assert result.status == ExecutionStatus.SUCCESS
        assert result.raw_output["ports"] == [22, 80]

    def test_failed_result(self):
        result = ToolExecutionResult(
            tool_execution_id="exec-2",
            tool_name="test",
            action="run",
            status=ExecutionStatus.FAILED,
            error="Connection refused",
        )
        assert result.status == ExecutionStatus.FAILED
        assert result.error == "Connection refused"

    def test_with_trace_chain(self):
        decision_id = str(uuid4())
        agent_id = uuid4()
        result = ToolExecutionResult(
            tool_execution_id="exec-3",
            decision_id=decision_id,
            tool_name="test",
            action="run",
            status=ExecutionStatus.SUCCESS,
            agent_id=agent_id,
            organization_id="org-1",
        )
        assert result.decision_id == decision_id
        assert result.agent_id == agent_id
        assert result.organization_id == "org-1"


# ====== BaseTool Tests ======


class TestBaseTool:
    """Test BaseTool abstract class via MockTool."""

    @pytest.fixture
    def tool(self):
        meta = ToolMetadata(
            name="test-utility",
            description="Test utility tool",
            version="2.0.0",
            tool_type=ToolType.UTILITY,
            supported_actions=["scan", "analyze", "report"],
        )
        return MockTool(meta)

    @pytest.mark.asyncio
    async def test_tool_properties(self, tool):
        assert isinstance(tool.tool_id, UUID)
        assert tool.is_ready is False  # INITIALIZING by default, not READY
        assert tool.metadata.name == "test-utility"
        assert tool.metadata.tool_type == ToolType.UTILITY

    @pytest.mark.asyncio
    async def test_tool_ready_after_init(self, tool):
        """Tool is ready when status is set to READY."""
        tool._runtime.status = ToolStatus.READY
        assert tool.is_ready is True

    @pytest.mark.asyncio
    async def test_tool_availability(self, tool):
        # After initialization, should be READY + enabled -> available
        # But MockTool starts as INITIALIZING, need to register to set READY
        assert tool.is_available is False  # status is INITIALIZING

    @pytest.mark.asyncio
    async def test_tool_state_transitions(self, tool):
        # INITIALIZING -> READY -> BUSY -> READY
        tool._runtime.status = ToolStatus.READY
        assert tool.is_ready is True
        assert tool.is_available is True

        tool._mark_busy("exec-1")
        assert tool.runtime.status == ToolStatus.BUSY
        assert tool.runtime.active_execution_id == "exec-1"
        assert tool.is_ready is False

        tool._mark_ready()
        assert tool.runtime.status == ToolStatus.READY
        assert tool.runtime.active_execution_id is None

    @pytest.mark.asyncio
    async def test_tool_error_state(self, tool):
        tool._mark_error("Disk full")
        assert tool.runtime.status == ToolStatus.ERROR
        assert tool.runtime.error_message == "Disk full"
        assert tool.runtime.error_count == 1
        assert tool.is_ready is False

    @pytest.mark.asyncio
    async def test_validate_action_supported(self, tool):
        # Should not raise
        tool._validate_action("scan")
        tool._validate_action("report")

    @pytest.mark.asyncio
    async def test_validate_action_unsupported(self, tool):
        with pytest.raises(ValueError, match="not supported"):
            tool._validate_action("delete")

    @pytest.mark.asyncio
    async def test_execute_success(self, tool):
        req = ToolExecutionRequest(
            tool_name="test-utility",
            action="scan",
            parameters={"target": "10.0.0.1"},
        )
        result = await tool.execute(req)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.raw_output == {"data": "executed scan"}

    @pytest.mark.asyncio
    async def test_execute_unsupported_action(self, tool):
        req = ToolExecutionRequest(
            tool_name="test-utility",
            action="destroy",
            parameters={},
        )
        result = await tool.execute(req)
        assert result.status == ExecutionStatus.FAILED
        assert "not supported" in result.error

    @pytest.mark.asyncio
    async def test_health_check(self, tool):
        report = await tool.health_check()
        assert report.healthy is True
        assert "disk" in report.checks

    @pytest.mark.asyncio
    async def test_shutdown(self, tool):
        await tool.shutdown()
        assert tool.runtime.status == ToolStatus.SHUTDOWN

    @pytest.mark.asyncio
    async def test_execution_count(self, tool):
        assert tool.runtime.execution_count == 0
        tool._increment_execution_count()
        assert tool.runtime.execution_count == 1

    @pytest.mark.asyncio
    async def test_disabled_not_available(self, tool):
        tool._runtime.status = ToolStatus.READY
        object.__setattr__(tool.metadata, "enabled", False)
        assert tool.is_available is False



# ====== DeployerTool Tests ======


@pytest.mark.asyncio
async def test_deployer_tool_build_result_populates_execution_time():
    """Regression test for execution_time_ms field."""
    from app.tools.deployer.deployer_tool import DeployerTool
    from app.services.deployer import DockerDeployer

    # Mock the underlying deployer service
    mock_deployer_service = AsyncMock(spec=DockerDeployer)
    mock_deployer_service.deploy.return_value = (True, "Deployed wazuh")

    # Patch get_deployer and enable the UNSAFE_FEATURES_ENABLED gate for unit verification
    import app.tools.deployer.deployer_tool

    with (
        patch.object(app.tools.deployer.deployer_tool, "get_deployer", return_value=mock_deployer_service),
        patch.object(app.tools.deployer.deployer_tool.settings, "UNSAFE_FEATURES_ENABLED", True),
    ):
        tool = DeployerTool()
        await tool.initialize()

        req = ToolExecutionRequest(
            tool_name="deployer",
            action="deploy",
            parameters={"service": "wazuh"},
        )

        result = await tool.execute(req)

    assert result.status == ExecutionStatus.SUCCESS
    assert result.execution_time_ms >= 0
    assert isinstance(result.execution_time_ms, float)



@pytest.mark.asyncio
async def test_nmap_parser_correctly_parses_state():
    """Regression test for Nmap XML parsing of port state."""
    from app.tools.local.nmap import NmapTool

    tool = NmapTool()

    # Read the fixture file
    with open("tests/fixtures/nmap_output.xml", "r") as f:
        xml_content = f.read()

    parsed = await tool._parse_output("quick_scan", xml_content, "", 0)

    assert len(parsed["hosts"]) == 1
    host = parsed["hosts"][0]
    assert len(host["ports"]) == 3

    ports = {p["port"]: p for p in host["ports"]}
    assert ports["22"]["state"] == "open"
    assert ports["80"]["state"] == "open"
    assert ports["443"]["state"] == "closed"


# ====== ToolRegistry Tests ======


class TestToolRegistry:
    """Test ToolRegistry singleton."""

    @pytest.fixture
    async def registry(self):
        reg = ToolRegistry()
        # Reset internal state for clean test
        reg._tools = {}
        reg._tools_by_name = {}
        reg._running = False
        return reg

    @pytest.fixture
    def tool_a(self):
        meta = ToolMetadata(
            name="nmap-scanner",
            description="Network port scanner",
            version="1.0.0",
            tool_type=ToolType.RECON,
            supported_actions=["scan", "discover"],
            enabled=True,
        )
        return MockTool(meta)

    @pytest.fixture
    def tool_b(self):
        meta = ToolMetadata(
            name="log-analyzer",
            description="Log analysis tool",
            version="1.0.0",
            tool_type=ToolType.DFIR,
            supported_actions=["analyze", "parse"],
            enabled=True,
        )
        return MockTool(meta)

    @pytest.mark.asyncio
    async def test_singleton(self):
        reg1 = await ToolRegistry.get_instance()
        reg2 = await ToolRegistry.get_instance()
        assert reg1 is reg2

    @pytest.mark.asyncio
    async def test_register_tool(self, registry, tool_a):
        await registry.register_tool(tool_a)
        assert tool_a.tool_id in registry._tools
        assert tool_a.metadata.name in registry._tools_by_name
        assert tool_a.runtime.status == ToolStatus.READY

    @pytest.mark.asyncio
    async def test_register_tool_idempotent(self, registry, tool_a):
        """Registering same tool twice should not raise."""
        await registry.register_tool(tool_a)
        await registry.register_tool(tool_a)  # Should not raise
        assert len(registry._tools) == 1

    @pytest.mark.asyncio
    async def test_register_failing_tool(self, registry):
        meta = ToolMetadata(
            name="broken-tool",
            description="Tool that fails init",
            version="1.0.0",
            tool_type=ToolType.UTILITY,
        )
        tool = MockTool(meta, fail_init=True)
        with pytest.raises(RuntimeError, match="Tool init failed"):
            await registry.register_tool(tool)
        assert tool.tool_id not in registry._tools

    @pytest.mark.asyncio
    async def test_get_tool_by_id(self, registry, tool_a):
        await registry.register_tool(tool_a)
        got = await registry.get_tool(tool_a.tool_id)
        assert got is tool_a

    @pytest.mark.asyncio
    async def test_get_tool_by_name(self, registry, tool_a):
        await registry.register_tool(tool_a)
        got = await registry.get_tool_by_name("nmap-scanner")
        assert got is tool_a

    @pytest.mark.asyncio
    async def test_get_tool_not_found(self, registry):
        with pytest.raises(ToolNotFoundError):
            await registry.get_tool(uuid4())

    @pytest.mark.asyncio
    async def test_get_tool_by_name_not_found(self, registry):
        with pytest.raises(ToolNotFoundError):
            await registry.get_tool_by_name("nonexistent")

    @pytest.mark.asyncio
    async def test_unregister_tool(self, registry, tool_a):
        await registry.register_tool(tool_a)
        await registry.unregister_tool(tool_a.tool_id)
        assert tool_a.tool_id not in registry._tools
        assert tool_a.metadata.name not in registry._tools_by_name

    @pytest.mark.asyncio
    async def test_unregister_not_found(self, registry):
        with pytest.raises(ToolNotFoundError):
            await registry.unregister_tool(uuid4())

    @pytest.mark.asyncio
    async def test_list_tools(self, registry, tool_a, tool_b):
        await registry.register_tool(tool_a)
        await registry.register_tool(tool_b)
        tools = await registry.list_tools()
        assert len(tools) == 2

    @pytest.mark.asyncio
    async def test_list_tools_enabled_only(self, registry, tool_a, tool_b):
        await registry.register_tool(tool_a)
        await registry.register_tool(tool_b)
        # Disable tool_a
        object.__setattr__(tool_a.metadata, "enabled", False)
        tools = await registry.list_tools(enabled_only=True)
        assert len(tools) == 1
        assert tools[0].name == "log-analyzer"

    @pytest.mark.asyncio
    async def test_find_tools_by_type(self, registry, tool_a, tool_b):
        await registry.register_tool(tool_a)
        await registry.register_tool(tool_b)
        recon_tools = await registry.find_tools_by_type(ToolType.RECON)
        assert len(recon_tools) == 1
        assert recon_tools[0].metadata.name == "nmap-scanner"

    @pytest.mark.asyncio
    async def test_find_tools_by_type_no_match(self, registry, tool_a):
        await registry.register_tool(tool_a)
        siem_tools = await registry.find_tools_by_type(ToolType.SIEM)
        assert len(siem_tools) == 0

    @pytest.mark.asyncio
    async def test_get_tool_health(self, registry, tool_a):
        await registry.register_tool(tool_a)
        report = await registry.get_tool_health(tool_a.tool_id)
        assert report.healthy is True

    @pytest.mark.asyncio
    async def test_get_registry_stats(self, registry, tool_a, tool_b):
        await registry.register_tool(tool_a)
        await registry.register_tool(tool_b)
        stats = await registry.get_registry_stats()
        assert stats["total_tools"] == 2
        assert stats["enabled_tools"] == 2
        assert stats["status_distribution"].get("ready") == 2

    @pytest.mark.asyncio
    async def test_start_stop(self, registry):
        await registry.start()
        assert registry._running is True
        await registry.stop()
        assert registry._running is False

    @pytest.mark.asyncio
    async def test_start_already_running(self, registry):
        await registry.start()
        with pytest.raises(ToolRegistryError, match="already running"):
            await registry.start()
        await registry.stop()

    @pytest.mark.asyncio
    async def test_empty_registry_stats(self, registry):
        stats = await registry.get_registry_stats()
        assert stats["total_tools"] == 0
        assert stats["enabled_tools"] == 0

    @pytest.mark.asyncio
    async def test_tool_unavailable_when_busy(self, registry, tool_a):
        await registry.register_tool(tool_a)
        tool_a._mark_busy("exec-1")
        available = await registry.find_tools_by_type(ToolType.RECON, available_only=True)
        assert len(available) == 0

        all_type = await registry.find_tools_by_type(ToolType.RECON, available_only=False)
        assert len(all_type) == 1


@pytest.mark.asyncio
async def test_nmap_build_command_default_port():
    """Default quick_scan uses --top-ports 1000 when no ports specified."""
    from app.tools.local.nmap import NmapTool
    tool = NmapTool()
    tool._executable_path = "/usr/bin/nmap"

    cmd = tool._build_command("quick_scan", {"target": "10.0.0.1"})
    assert "--top-ports" in cmd, f"Expected --top-ports, got: {cmd}"
    assert "1000" in cmd, f"Expected 1000, got: {cmd}"
    assert "-p" not in cmd, f"-p should not be present without ports arg, got: {cmd}"


@pytest.mark.asyncio
async def test_nmap_build_command_custom_port():
    """Custom port parameter uses -p flag instead of --top-ports."""
    from app.tools.local.nmap import NmapTool
    tool = NmapTool()
    tool._executable_path = "/usr/bin/nmap"

    cmd = tool._build_command("quick_scan", {"target": "10.0.0.1", "ports": "22"})
    assert "-p" in cmd, f"Expected -p 22, got: {cmd}"
    idx_p = cmd.index("-p")
    assert cmd[idx_p + 1] == "22", f"Expected 22 after -p, got: {cmd}"
    assert "--top-ports" not in cmd, f"--top-ports should not be present with custom ports, got: {cmd}"


@pytest.mark.asyncio
async def test_nmap_build_command_port_range():
    """Port range parameter uses -p with the range."""
    from app.tools.local.nmap import NmapTool
    tool = NmapTool()
    tool._executable_path = "/usr/bin/nmap"

    cmd = tool._build_command("quick_scan", {"target": "10.0.0.1", "ports": "1-1000"})
    assert "-p" in cmd, f"Expected -p with range, got: {cmd}"
    idx_p = cmd.index("-p")
    assert cmd[idx_p + 1] == "1-1000", f"Expected 1-1000 after -p, got: {cmd}"
    assert "--top-ports" not in cmd, f"--top-ports should not be present with port range, got: {cmd}"


@pytest.mark.asyncio
async def test_nmap_build_command_multiple_ports():
    """Multiple port parameter uses -p with comma-separated list."""
    from app.tools.local.nmap import NmapTool
    tool = NmapTool()
    tool._executable_path = "/usr/bin/nmap"

    cmd = tool._build_command("quick_scan", {"target": "10.0.0.1", "ports": "22,80,443"})
    assert "-p" in cmd, f"Expected -p with comma list, got: {cmd}"
    idx_p = cmd.index("-p")
    assert cmd[idx_p + 1] == "22,80,443", f"Expected 22,80,443, got: {cmd}"
    assert "--top-ports" not in cmd
