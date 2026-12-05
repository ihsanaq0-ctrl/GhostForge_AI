"""Phase B2 regression tests: Orchestrator, Agents, & Chat Orchestrator."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent
from app.agents.dfir_agent import DFIRAgent
from app.agents.threat_hunter import ThreatHunterAgent
from app.api.v1.endpoints.chat import _track_connect, _track_disconnect, _track_message, _ws_message_counts
from app.dependencies.auth import AuthContext
from app.orchestrator.base.models import ExecutionPlan, OrchestrationTask, PlanStep
from app.orchestrator.base.types import ExecutionStrategy, TaskType
from app.orchestrator.executor.executor import ExecutionEngine
from app.orchestrator.manager.orchestrator import Orchestrator
from app.tools.base.types import ExecutionStatus as ToolExecStatus


@pytest.mark.asyncio
async def test_execution_engine_propagates_tenant_and_returns_datetime():
    captured_contexts = []

    class _FakeAgent:
        metadata = AgentMetadata(
            name="fake_soc",
            description="Fake SOC agent",
            version="1.0.0",
            agent_type=AgentType.BLUE_TEAM,
            capabilities=[AgentCapability.THREAT_HUNTING],
        )

        async def execute(self, ctx: AgentExecutionContext) -> AgentExecutionResult:
            captured_contexts.append(ctx)
            return AgentExecutionResult(
                task_id=ctx.task_id,
                agent_id=self.metadata.agent_id,
                status=ExecutionStatus.SUCCESS,
                output={"findings": {"summary": "ok"}},
                started_at=datetime.now(timezone.utc),
                completed_at=datetime.now(timezone.utc),
                duration_ms=5,
            )

    fake_agent = _FakeAgent()
    registry = MagicMock()
    registry.get_agent = AsyncMock(return_value=fake_agent)

    engine = ExecutionEngine(registry)
    step = PlanStep(
        step_id=uuid4(),
        agent_id=fake_agent.metadata.agent_id,
        agent_type="blue_team",
        description="Run triage",
        parameters={"task_type": "alert"},
    )
    plan = ExecutionPlan(
        task_id=uuid4(),
        decision_id=uuid4(),
        selected_agents=[fake_agent.metadata.agent_id],
        execution_strategy=ExecutionStrategy.SEQUENTIAL,
        steps=[step],
    )

    result = await engine.execute_plan(plan, plan.task_id, organization_id=17, user_id=9)
    assert result.success is True
    assert isinstance(result.completed_at, datetime)
    assert len(captured_contexts) == 1
    assert captured_contexts[0].organization_id == 17
    assert captured_contexts[0].user_id == 9
    assert captured_contexts[0].capability == AgentCapability.THREAT_HUNTING
    assert isinstance(captured_contexts[0].task_id, str)


@pytest.mark.asyncio
async def test_orchestrator_cancel_does_not_double_decrement_active_tasks():
    blocker = asyncio.Event()

    orch = Orchestrator(
        agent_registry=MagicMock(),
        memory_retriever=MagicMock(),
        memory_manager=MagicMock(),
    )

    async def slow_orchestrate(task: OrchestrationTask):
        await blocker.wait()
        raise AssertionError("should be cancelled")

    orch.coordinator.orchestrate = slow_orchestrate  # type: ignore[method-assign]
    task = OrchestrationTask(
        task_type=TaskType.INVESTIGATION,
        title="Slow task",
        description="Wait until cancelled",
        organization_id=1,
    )

    submit_coro = asyncio.create_task(orch.submit_task(task))
    await asyncio.sleep(0.05)
    cancelled = await orch.cancel_task(task.task_id)
    assert cancelled is True
    res = await submit_coro
    assert res.status.value == "cancelled"
    assert orch._stats["active_tasks"] == 0
    assert orch._stats["cancelled_tasks"] == 1


@pytest.mark.asyncio
async def test_dependencies_orchestrator_shares_memory_manager():
    from app.dependencies.memory import get_memory_manager
    from app.dependencies.orchestrator import get_orchestrator

    Orchestrator._instance = None
    shared_mm = await get_memory_manager()
    orch = await get_orchestrator()
    assert orch.coordinator.memory_manager is shared_mm
    Orchestrator._instance = None


@pytest.mark.asyncio
async def test_chat_orchestrator_list_agents_dispatch_and_hash_tool():
    chat = ChatOrchestratorAgent()
    fake_agent = MagicMock()
    fake_agent.metadata = AgentMetadata(
        name="threat_hunter",
        description="Hunter",
        version="1.0.0",
        agent_type=AgentType.THREAT_INTEL,
        capabilities=[AgentCapability.IOC_ENRICHMENT],
    )
    fake_agent.execute = AsyncMock(
        return_value=AgentExecutionResult(
            task_id="1",
            agent_id=fake_agent.metadata.agent_id,
            status=ExecutionStatus.FAILED,
            error="upstream down",
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            duration_ms=2,
        )
    )

    reg = MagicMock()
    reg.list_agents = AsyncMock(return_value=[fake_agent.metadata])
    reg.find_agents_by_capability = AsyncMock(return_value=[fake_agent])

    mock_otx = MagicMock()
    mock_otx.execute = AsyncMock(
        return_value=MagicMock(
            status=ToolExecStatus.SUCCESS,
            normalized_output={"message": "hash clean"},
        )
    )
    tool_reg = MagicMock()
    tool_reg.list_tools = AsyncMock(return_value=[])
    tool_reg.get_tool_by_name = AsyncMock(return_value=mock_otx)

    with (
        patch("app.agents.registry.registry.AgentRegistry.get_instance", return_value=reg),
        patch("app.tools.registry.registry.ToolRegistry.get_instance", AsyncMock(return_value=tool_reg)),
    ):
        listed = await chat._handle_list_agents()
        assert "threat_hunter" in listed

        dispatched = await chat._dispatch_to_agent(
            "hunt", TaskType.THREAT_INTEL, {"target": "1.2.3.4"},
            AgentCapability.IOC_ENRICHMENT, organization_id=1, user_id=1,
        )
        assert "upstream down" in dispatched

        hash_reply = await chat._handle_invoke_tool("check_hash", {"target": "a" * 64})
        assert "Otx result" in (hash_reply or "")
        req_arg = mock_otx.execute.call_args.args[0]
        assert req_arg.parameters["type"] == "hash"


def test_ws_message_counts_cleaned_on_disconnect():
    conn_id = _track_connect("127.0.0.1")
    _track_message(conn_id)
    assert conn_id in _ws_message_counts
    _track_disconnect("127.0.0.1", conn_id)
    assert conn_id not in _ws_message_counts


@pytest.mark.asyncio
async def test_threat_hunter_and_dfir_fixes():
    assert ThreatHunterAgent._looks_like_ip("192.0.2.1") is True
    assert ThreatHunterAgent._looks_like_ip("192.0.2.abc") is False

    hunter = ThreatHunterAgent()
    mock_abuse = MagicMock()
    mock_abuse.execute = AsyncMock(
        return_value=MagicMock(status=ToolExecStatus.SUCCESS, normalized_output={"score": 88})
    )
    reg = MagicMock()
    reg.get_tool_by_name = AsyncMock(side_effect=[mock_abuse, LookupError("no otx")])
    with patch("app.agents.threat_hunter.ToolRegistry.get_instance", AsyncMock(return_value=reg)):
        enriched = await hunter._enrich_ioc("8.8.8.8")
    assert enriched is not None
    assert "abuseipdb" in enriched

    dfir = DFIRAgent()
    mock_velo = MagicMock()
    mock_velo.execute = AsyncMock(
        return_value=MagicMock(status=ToolExecStatus.FAILED, error="agent offline", normalized_output=None)
    )
    tool_reg = MagicMock()
    tool_reg.get_tool_by_name = AsyncMock(return_value=mock_velo)
    with patch("app.agents.dfir_agent.ToolRegistry.get_instance", AsyncMock(return_value=tool_reg)):
        out = await dfir._collect_evidence({"host": "srv-1", "artifacts": ["processes"]})
    assert out["evidence"][0]["processes"]["collected"] is False

    handoff_out = await dfir._investigate_from_handoff({"affected_hosts": ["srv-1"]})
    assert handoff_out["timeline"][0]["timestamp"] != "2026-07-08T00:05:00Z"


@pytest.mark.asyncio
async def test_agents_execute_endpoint_status_comparison():
    from app.api.v1.endpoints.agents import execute_agent
    from app.schemas.agent import AgentExecuteRequest

    fake_agent = MagicMock()
    fake_agent.metadata = AgentMetadata(
        name="soc",
        description="SOC",
        version="1.0.0",
        agent_type=AgentType.BLUE_TEAM,
        capabilities=[AgentCapability.THREAT_HUNTING],
    )
    fake_agent.execute = AsyncMock(
        return_value=AgentExecutionResult(
            task_id="t1",
            agent_id=fake_agent.metadata.agent_id,
            status=ExecutionStatus.SUCCESS,
            output={"summary": "triaged"},
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
            duration_ms=4,
        )
    )
    reg = MagicMock()
    reg.list_agents = AsyncMock(return_value=[fake_agent.metadata])
    reg.get_agent = AsyncMock(return_value=fake_agent)
    with patch("app.agents.registry.registry.AgentRegistry.get_instance", return_value=reg):
        resp = await execute_agent(
            "soc",
            AgentExecuteRequest(task_type="alert", description="Check alert", parameters={}),
            ctx=AuthContext(user_id=1, organization_id=1, is_superuser=False),
            db=MagicMock(),
        )
    assert resp.success is True
