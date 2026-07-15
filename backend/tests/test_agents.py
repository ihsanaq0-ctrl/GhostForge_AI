"""Unit tests for Agent Registry (Phase 2 Step 1)."""

import pytest
from uuid import UUID, uuid4
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, PropertyMock

from app.agents.base.agent import BaseAgent
from app.agents.base.models import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentHealthReport,
    AgentMetadata,
    AgentRuntimeState,
)
from app.agents.base.types import AgentCapability, AgentStatus, AgentType, ExecutionStatus
from app.agents.registry.registry import (
    AgentAlreadyRegisteredError,
    AgentNotFoundError,
    AgentRegistry,
    AgentRegistryError,
)


# ====== Mock Agent for Testing ======


class MockAgent(BaseAgent):
    """Concrete agent implementation for testing."""

    AGENT_TYPE = AgentType.BLUE_TEAM
    AGENT_CAPABILITIES = [AgentCapability.THREAT_HUNTING, AgentCapability.LOG_ANALYSIS]
    AGENT_VERSION = "1.0.0"

    def __init__(self, metadata: AgentMetadata, fail_init: bool = False):
        super().__init__(metadata)
        self._fail_init = fail_init
        self._healthy = True
        self._health_check_count = 0

    async def initialize(self) -> None:
        if self._fail_init:
            raise RuntimeError("Init failed")

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        if context.capability not in self.metadata.capabilities:
            return AgentExecutionResult(
                task_id=context.task_id,
                agent_id=self.agent_id,
                status=ExecutionStatus.FAILED,
                error=f"Capability {context.capability} not supported",
                started_at=datetime.utcnow(),
                completed_at=datetime.utcnow(),
                duration_ms=0,
            )
        return AgentExecutionResult(
            task_id=context.task_id,
            agent_id=self.agent_id,
            status=ExecutionStatus.SUCCESS,
            output={"result": "ok"},
            started_at=datetime.utcnow(),
            completed_at=datetime.utcnow(),
            duration_ms=100,
        )

    async def health_check(self) -> AgentHealthReport:
        self._health_check_count += 1
        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=self._healthy,
            status=self.runtime.status,
            checks={"db": True, "api": True},
            message="Healthy" if self._healthy else "Unhealthy",
            checked_at=datetime.utcnow(),
        )


# ====== Enum and Type Tests ======


class TestAgentTypes:
    """Test AgentType enum values."""

    def test_agent_type_values(self):
        assert AgentType.ORCHESTRATOR == "orchestrator"
        assert AgentType.RED_TEAM == "red_team"
        assert AgentType.BLUE_TEAM == "blue_team"
        assert AgentType.DFIR == "dfir"
        assert AgentType.THREAT_INTEL == "threat_intel"
        assert AgentType.REPORTING == "reporting"

    def test_agent_capability_values(self):
        assert AgentCapability.RECON == "recon"
        assert AgentCapability.THREAT_HUNTING == "threat_hunting"
        assert AgentCapability.INCIDENT_RESPONSE == "incident_response"

    def test_agent_status_values(self):
        assert AgentStatus.INITIALIZING == "initializing"
        assert AgentStatus.IDLE == "idle"
        assert AgentStatus.BUSY == "busy"
        assert AgentStatus.ERROR == "error"
        assert AgentStatus.DISABLED == "disabled"
        assert AgentStatus.SHUTDOWN == "shutdown"

    def test_execution_status_values(self):
        assert ExecutionStatus.PENDING == "pending"
        assert ExecutionStatus.RUNNING == "running"
        assert ExecutionStatus.SUCCESS == "success"
        assert ExecutionStatus.FAILED == "failed"
        assert ExecutionStatus.TIMEOUT == "timeout"
        assert ExecutionStatus.CANCELLED == "cancelled"


# ====== Pydantic Model Tests ======


class TestAgentMetadata:
    """Test AgentMetadata Pydantic model."""

    def test_create_metadata_defaults(self):
        """Test metadata creates with defaults."""
        meta = AgentMetadata(
            name="Test Agent",
            description="A test agent",
            version="1.0.0",
            agent_type=AgentType.BLUE_TEAM,
        )
        assert meta.name == "Test Agent"
        assert isinstance(meta.agent_id, UUID)
        assert meta.enabled is True
        assert meta.capabilities == []
        assert meta.tags == []
        assert meta.config == {}

    def test_create_metadata_frozen(self):
        """Test metadata is immutable."""
        meta = AgentMetadata(
            name="Test Agent",
            description="Test",
            version="1.0.0",
            agent_type=AgentType.DFIR,
        )
        with pytest.raises(Exception):
            meta.name = "New Name"

    def test_metadata_capabilities_deduplication(self):
        """Test capabilities are deduplicated."""
        meta = AgentMetadata(
            name="Test Agent",
            description="Test",
            version="1.0.0",
            agent_type=AgentType.BLUE_TEAM,
            capabilities=[
                AgentCapability.THREAT_HUNTING,
                AgentCapability.THREAT_HUNTING,
                AgentCapability.LOG_ANALYSIS,
            ],
        )
        assert len(meta.capabilities) == 2
        assert AgentCapability.THREAT_HUNTING in meta.capabilities
        assert AgentCapability.LOG_ANALYSIS in meta.capabilities

    def test_metadata_name_validation(self):
        """Test name length constraints."""
        with pytest.raises(Exception):
            AgentMetadata(
                name="AB",  # too short
                description="Test",
                version="1.0.0",
                agent_type=AgentType.RED_TEAM,
            )

    def test_metadata_version_pattern(self):
        """Test version pattern validation."""
        with pytest.raises(Exception):
            AgentMetadata(
                name="Test Agent",
                description="Test",
                version="bad-version",
                agent_type=AgentType.RED_TEAM,
            )


class TestAgentRuntimeState:
    """Test AgentRuntimeState model."""

    def test_default_status(self):
        state = AgentRuntimeState(agent_id=uuid4())
        assert state.status == AgentStatus.INITIALIZING
        assert state.task_count == 0
        assert state.error_count == 0
        assert state.active_task_id is None


class TestAgentExecutionContext:
    """Test AgentExecutionContext model."""

    def test_create_context(self):
        ctx = AgentExecutionContext(
            task_id="task-123",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"query": "search logs"},
            organization_id=1,
            user_id=42,
            correlation_id="corr-abc",
        )
        assert ctx.task_id == "task-123"
        assert ctx.timeout_seconds == 300  # default
        assert ctx.capability == AgentCapability.LOG_ANALYSIS

    def test_timeout_range(self):
        """Test timeout must be 1-3600."""
        with pytest.raises(Exception):
            AgentExecutionContext(
                task_id="t1",
                capability=AgentCapability.RECON,
                payload={},
                organization_id=1,
                user_id=1,
                correlation_id="c1",
                timeout_seconds=9999,  # over max
            )


class TestAgentExecutionResult:
    """Test AgentExecutionResult model."""

    def test_success_result(self):
        now = datetime.utcnow()
        result = AgentExecutionResult(
            task_id="t1",
            agent_id=uuid4(),
            status=ExecutionStatus.SUCCESS,
            output={"data": "test"},
            started_at=now,
            completed_at=now,
            duration_ms=100,
        )
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output == {"data": "test"}

    def test_failed_result(self):
        now = datetime.utcnow()
        result = AgentExecutionResult(
            task_id="t1",
            agent_id=uuid4(),
            status=ExecutionStatus.FAILED,
            error="Something went wrong",
            started_at=now,
            completed_at=now,
            duration_ms=0,
        )
        assert result.status == ExecutionStatus.FAILED
        assert result.error == "Something went wrong"


# ====== BaseAgent Tests ======


class TestBaseAgent:
    """Test BaseAgent abstract class via MockAgent."""

    @pytest.fixture
    def agent(self):
        meta = AgentMetadata(
            name="Test Agent",
            description="Test agent for unit tests",
            version="1.0.0",
            agent_type=AgentType.BLUE_TEAM,
            capabilities=[AgentCapability.THREAT_HUNTING, AgentCapability.LOG_ANALYSIS],
        )
        return MockAgent(meta)

    @pytest.mark.asyncio
    async def test_agent_initialize_success(self, agent):
        await agent.initialize()
        # Should not raise

    @pytest.mark.asyncio
    async def test_agent_initialize_failure(self):
        meta = AgentMetadata(
            name="Failing Agent",
            description="Agent that fails init",
            version="1.0.0",
            agent_type=AgentType.RED_TEAM,
        )
        agent = MockAgent(meta, fail_init=True)
        with pytest.raises(RuntimeError, match="Init failed"):
            await agent.initialize()

    @pytest.mark.asyncio
    async def test_agent_properties(self, agent):
        assert isinstance(agent.agent_id, UUID)
        assert agent.is_healthy is True  # INITIALIZING is not ERROR or SHUTDOWN
        # Not available yet: status must be IDLE + enabled + healthy
        assert agent.is_available is False
        assert agent.metadata.name == "Test Agent"

    @pytest.mark.asyncio
    async def test_agent_available_when_idle(self, agent):
        agent._runtime.status = AgentStatus.IDLE
        assert agent.is_available is True

    @pytest.mark.asyncio
    async def test_agent_mark_busy_idle(self, agent):
        agent._mark_busy("task-1")
        assert agent.runtime.status == AgentStatus.BUSY
        assert agent.runtime.active_task_id == "task-1"
        assert agent.is_available is False

        agent._mark_idle()
        assert agent.runtime.status == AgentStatus.IDLE
        assert agent.runtime.active_task_id is None

    @pytest.mark.asyncio
    async def test_agent_mark_error(self, agent):
        agent._mark_error("Something broke")
        assert agent.runtime.status == AgentStatus.ERROR
        assert agent.runtime.error_message == "Something broke"
        assert agent.runtime.error_count == 1
        assert agent.is_healthy is False

    @pytest.mark.asyncio
    async def test_agent_execute_success(self, agent):
        ctx = AgentExecutionContext(
            task_id="task-1",
            capability=AgentCapability.THREAT_HUNTING,
            payload={"query": "find threats"},
            organization_id=1,
            user_id=1,
            correlation_id="corr-1",
        )
        result = await agent.execute(ctx)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output == {"result": "ok"}
        assert result.duration_ms == 100

    @pytest.mark.asyncio
    async def test_agent_execute_unsupported_capability(self, agent):
        ctx = AgentExecutionContext(
            task_id="task-2",
            capability=AgentCapability.ATTACK_SURFACE,
            payload={},
            organization_id=1,
            user_id=1,
            correlation_id="corr-2",
        )
        result = await agent.execute(ctx)
        assert result.status == ExecutionStatus.FAILED
        assert "not supported" in result.error

    @pytest.mark.asyncio
    async def test_agent_health_check(self, agent):
        report = await agent.health_check()
        assert report.healthy is True
        assert "db" in report.checks
        assert agent._health_check_count == 1

    @pytest.mark.asyncio
    async def test_agent_shutdown(self, agent):
        await agent.shutdown()
        assert agent.runtime.status == AgentStatus.SHUTDOWN
        assert agent.is_healthy is False
        assert agent.is_available is False

    @pytest.mark.asyncio
    async def test_agent_increment_task_count(self, agent):
        assert agent.runtime.task_count == 0
        agent._increment_task_count()
        assert agent.runtime.task_count == 1


# ====== AgentRegistry Tests ======


class TestAgentRegistry:
    """Test AgentRegistry singleton."""

    @pytest.fixture
    async def registry(self):
        reg = AgentRegistry()
        reg._agents = {}
        reg._running = False
        return reg

    @pytest.fixture
    def agent_a(self):
        meta = AgentMetadata(
            name="Agent Alpha",
            description="First test agent",
            version="1.0.0",
            agent_type=AgentType.BLUE_TEAM,
            capabilities=[AgentCapability.THREAT_HUNTING, AgentCapability.IOC_ENRICHMENT],
            enabled=True,
        )
        return MockAgent(meta)

    @pytest.fixture
    def agent_b(self):
        meta = AgentMetadata(
            name="Agent Beta",
            description="Second test agent",
            version="1.0.0",
            agent_type=AgentType.DFIR,
            capabilities=[AgentCapability.FORENSICS, AgentCapability.LOG_ANALYSIS],
            enabled=True,
        )
        return MockAgent(meta)

    @pytest.mark.asyncio
    async def test_singleton_pattern(self):
        reg1 = AgentRegistry.get_instance()
        reg2 = AgentRegistry.get_instance()
        assert reg1 is reg2

    @pytest.mark.asyncio
    async def test_register_agent(self, registry, agent_a):
        await registry.register_agent(agent_a)
        assert agent_a.agent_id in registry._agents
        assert agent_a.runtime.status == AgentStatus.IDLE

    @pytest.mark.asyncio
    async def test_register_agent_twice_raises(self, registry, agent_a):
        await registry.register_agent(agent_a)
        with pytest.raises(AgentAlreadyRegisteredError):
            await registry.register_agent(agent_a)

    @pytest.mark.asyncio
    async def test_register_failing_agent(self, registry):
        meta = AgentMetadata(
            name="Broken Agent",
            description="Agent that fails init",
            version="1.0.0",
            agent_type=AgentType.RED_TEAM,
        )
        agent = MockAgent(meta, fail_init=True)
        with pytest.raises(AgentRegistryError, match="Failed to initialize"):
            await registry.register_agent(agent)

    @pytest.mark.asyncio
    async def test_get_agent(self, registry, agent_a):
        await registry.register_agent(agent_a)
        got = await registry.get_agent(agent_a.agent_id)
        assert got is agent_a

    @pytest.mark.asyncio
    async def test_get_agent_not_found(self, registry):
        with pytest.raises(AgentNotFoundError):
            await registry.get_agent(uuid4())

    @pytest.mark.asyncio
    async def test_unregister_agent(self, registry, agent_a):
        await registry.register_agent(agent_a)
        await registry.unregister_agent(agent_a.agent_id)
        assert agent_a.metadata.name not in registry._agents

    @pytest.mark.asyncio
    async def test_unregister_not_found(self, registry):
        with pytest.raises(AgentNotFoundError):
            await registry.unregister_agent(uuid4())

    @pytest.mark.asyncio
    async def test_list_agents(self, registry, agent_a, agent_b):
        await registry.register_agent(agent_a)
        await registry.register_agent(agent_b)
        agents = await registry.list_agents()
        assert len(agents) == 2

    @pytest.mark.asyncio
    async def test_list_agents_enabled_only(self, registry, agent_a, agent_b):
        await registry.register_agent(agent_a)
        await registry.register_agent(agent_b)
        # Disable agent_b
        object.__setattr__(agent_b.metadata, "enabled", False)
        agents = await registry.list_agents(enabled_only=True)
        assert len(agents) == 1
        assert agents[0].name == "Agent Alpha"

    @pytest.mark.asyncio
    async def test_find_agents_by_capability(self, registry, agent_a, agent_b):
        await registry.register_agent(agent_a)
        await registry.register_agent(agent_b)
        found = await registry.find_agents_by_capability(AgentCapability.THREAT_HUNTING)
        assert len(found) == 1
        assert found[0].metadata.name == "Agent Alpha"

    @pytest.mark.asyncio
    async def test_find_agents_by_capability_no_match(self, registry, agent_a):
        await registry.register_agent(agent_a)
        found = await registry.find_agents_by_capability(AgentCapability.ATTACK_SURFACE)
        assert len(found) == 0

    @pytest.mark.asyncio
    async def test_get_agent_health(self, registry, agent_a):
        await registry.register_agent(agent_a)
        report = await registry.get_agent_health(agent_a.agent_id)
        assert report.healthy is True

    @pytest.mark.asyncio
    async def test_get_agent_health_not_found(self, registry):
        with pytest.raises(AgentNotFoundError):
            await registry.get_agent_health(uuid4())

    @pytest.mark.asyncio
    async def test_registry_stats(self, registry, agent_a, agent_b):
        await registry.register_agent(agent_a)
        await registry.register_agent(agent_b)
        stats = await registry.get_registry_stats()
        assert stats["total_agents"] == 2
        assert stats["by_type"]["blue_team"] == 1
        assert stats["by_type"]["dfir"] == 1
        assert stats["by_status"]["idle"] == 2
        assert stats["by_health"]["healthy"] == 2

    @pytest.mark.asyncio
    async def test_start_stop_heartbeat(self, registry):
        await registry.start()
        assert registry._running is True
        assert registry._heartbeat_task is not None
        await registry.stop()
        assert registry._running is False

    @pytest.mark.asyncio
    async def test_start_idempotent(self, registry):
        await registry.start()
        await registry.start()  # Should not raise, just warn
        assert registry._running is True
        await registry.stop()

    @pytest.mark.asyncio
    async def test_empty_registry_stats(self, registry):
        stats = await registry.get_registry_stats()
        assert stats["total_agents"] == 0
        assert stats["by_type"] == {}
        assert stats["by_status"] == {}

    @pytest.mark.asyncio
    async def test_list_agents_empty(self, registry):
        agents = await registry.list_agents()
        assert agents == []

    @pytest.mark.asyncio
    async def test_agent_unavailable_when_busy(self, registry, agent_a):
        await registry.register_agent(agent_a)
        agent_a._mark_busy("task-1")
        found = await registry.find_agents_by_capability(
            AgentCapability.THREAT_HUNTING, available_only=True
        )
        assert len(found) == 0

        # But should show with available_only=False
        found_all = await registry.find_agents_by_capability(
            AgentCapability.THREAT_HUNTING, available_only=False
        )
        assert len(found_all) == 1
