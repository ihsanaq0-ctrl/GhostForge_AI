"""Unit tests for Orchestrator Core (Phase 2 Step 5)."""

import pytest
from uuid import UUID, uuid4
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.base.models import (
    ExecutionPlan,
    OrchestrationResult,
    OrchestrationTask,
    PlanStep,
)
from app.orchestrator.base.types import (
    ExecutionStrategy,
    TaskStatus,
    TaskType,
)
from app.orchestrator.manager.orchestrator import Orchestrator
from app.orchestrator.planner.planner import PlanningEngine
from app.orchestrator.executor.executor import ExecutionEngine
from app.orchestrator.coordinator.coordinator import OrchestrationCoordinator
from app.orchestrator.schemas.orchestration import (
    OrchestratorHealthResponse,
    OrchestratorStatsResponse,
    SubmitTaskRequest,
    TaskResultResponse,
    TaskStatusResponse,
)


# ====== Enum Tests ======


class TestOrchestratorTypes:
    """Test orchestrator enum values."""

    def test_task_type_values(self):
        assert TaskType.ALERT == "alert"
        assert TaskType.INVESTIGATION == "investigation"
        assert TaskType.THREAT_HUNT == "threat_hunt"
        assert TaskType.INCIDENT_RESPONSE == "incident_response"
        assert TaskType.FORENSICS == "forensics"
        assert TaskType.THREAT_INTEL == "threat_intel"
        assert TaskType.RED_TEAM == "red_team"
        assert TaskType.VULNERABILITY_ASSESSMENT == "vulnerability_assessment"

    def test_task_status_values(self):
        assert TaskStatus.PENDING == "pending"
        assert TaskStatus.PLANNED == "planned"
        assert TaskStatus.RUNNING == "running"
        assert TaskStatus.COMPLETED == "completed"
        assert TaskStatus.FAILED == "failed"
        assert TaskStatus.CANCELLED == "cancelled"

    def test_execution_strategy_values(self):
        assert ExecutionStrategy.SEQUENTIAL == "sequential"
        assert ExecutionStrategy.PARALLEL == "parallel"
        assert ExecutionStrategy.HYBRID == "hybrid"


# ====== Pydantic Model Tests ======


class TestOrchestrationTask:
    """Test OrchestrationTask model."""

    def test_create_task_defaults(self):
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Test Investigation",
            description="Investigate suspicious activity",
        )
        assert isinstance(task.task_id, UUID)
        assert task.task_type == TaskType.INVESTIGATION
        assert task.priority == 50
        assert task.status == TaskStatus.PENDING
        assert task.context == {}
        assert task.organization_id is None

    def test_priority_bounds(self):
        with pytest.raises(Exception):
            OrchestrationTask(
                task_type=TaskType.ALERT,
                title="Test",
                description="Test",
                priority=200,
            )
        with pytest.raises(Exception):
            OrchestrationTask(
                task_type=TaskType.ALERT,
                title="Test",
                description="Test",
                priority=-1,
            )

    def test_empty_title_raises(self):
        with pytest.raises(Exception):
            OrchestrationTask(
                task_type=TaskType.ALERT,
                title="",
                description="Test",
            )


class TestPlanStep:
    """Test PlanStep model."""

    def test_create_step(self):
        agent_id = uuid4()
        step = PlanStep(
            agent_id=agent_id,
            agent_type="blue_team",
            description="Scan network",
            required_tools=["nmap"],
            timeout_seconds=300,
        )
        assert isinstance(step.step_id, UUID)
        assert step.agent_id == agent_id
        assert step.description == "Scan network"
        assert step.depends_on == []

    def test_timeout_bounds(self):
        with pytest.raises(Exception):
            PlanStep(
                agent_id=uuid4(),
                agent_type="test",
                description="Test",
                timeout_seconds=99999,
            )

    def test_empty_agent_type_raises(self):
        with pytest.raises(Exception):
            PlanStep(
                agent_id=uuid4(),
                agent_type="",
                description="Test",
            )


class TestExecutionPlan:
    """Test ExecutionPlan model."""

    def test_create_plan(self):
        plan = ExecutionPlan(
            task_id=uuid4(),
            decision_id=uuid4(),
            selected_agents=[uuid4()],
            steps=[PlanStep(
                agent_id=uuid4(),
                agent_type="blue_team",
                description="Step 1",
            )],
        )
        assert isinstance(plan.plan_id, UUID)
        assert plan.execution_strategy == ExecutionStrategy.SEQUENTIAL
        assert plan.confidence == 0.5
        assert plan.estimated_duration_seconds == 300

    def test_empty_agents_raises(self):
        with pytest.raises(Exception):
            ExecutionPlan(
                task_id=uuid4(),
                decision_id=uuid4(),
                selected_agents=[],
                steps=[PlanStep(
                    agent_id=uuid4(),
                    agent_type="test",
                    description="Step",
                )],
            )

    def test_empty_steps_raises(self):
        with pytest.raises(Exception):
            ExecutionPlan(
                task_id=uuid4(),
                decision_id=uuid4(),
                selected_agents=[uuid4()],
                steps=[],
            )


class TestOrchestrationResult:
    """Test OrchestrationResult model."""

    def test_success_result(self):
        result = OrchestrationResult(
            task_id=uuid4(),
            decision_id=uuid4(),
            plan_id=uuid4(),
            success=True,
            summary="Completed successfully",
            findings={"port_scan": {"open_ports": [22, 80]}},
            recommendations=["Close port 22"],
            confidence_score=0.95,
        )
        assert result.success is True
        assert result.confidence_score == 0.95
        assert result.tool_execution_ids == []
        assert result.memory_ids == []

    def test_failed_result(self):
        result = OrchestrationResult(
            task_id=uuid4(),
            decision_id=uuid4(),
            plan_id=uuid4(),
            success=False,
            status=TaskStatus.FAILED,
            error_message="Something went wrong",
            confidence_score=0.0,
        )
        assert result.success is False
        assert result.error_message == "Something went wrong"

    def test_trace_chain(self):
        tool_id_1 = uuid4()
        tool_id_2 = uuid4()
        mem_id_1 = uuid4()
        mem_id_2 = uuid4()
        emb_id_1 = uuid4()
        result = OrchestrationResult(
            task_id=uuid4(),
            decision_id=uuid4(),
            plan_id=uuid4(),
            success=True,
            tool_execution_ids=[tool_id_1, tool_id_2],
            memory_ids=[mem_id_1, mem_id_2],
            embedding_ids=[emb_id_1],
            summary="Trace chain test",
        )
        assert len(result.tool_execution_ids) == 2
        assert len(result.memory_ids) == 2
        assert len(result.embedding_ids) == 1


# ====== Orchestrator Tests ======


class TestOrchestrator:
    """Test Orchestrator singleton with mocked dependencies."""

    @pytest.fixture
    def mock_deps(self):
        return {
            "agent_registry": AsyncMock(spec_set=[]),
            "memory_retriever": AsyncMock(spec_set=[]),
            "memory_manager": AsyncMock(spec_set=[]),
        }

    @pytest.fixture
    async def orchestrator(self, mock_deps):
        """Create orchestrator with clean state for each test."""
        # Reset singleton for test isolation
        Orchestrator._instance = None
        orch = Orchestrator(**mock_deps)
        # Clear tasks/results for fresh state
        orch._tasks = {}
        orch._results = {}
        orch._cancelled = set()
        orch._stats = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "cancelled_tasks": 0,
            "active_tasks": 0,
        }
        return orch

    @pytest.mark.asyncio
    async def test_singleton(self, mock_deps):
        Orchestrator._instance = None
        o1 = await Orchestrator.get_instance(**mock_deps)
        o2 = await Orchestrator.get_instance(**mock_deps)
        assert o1 is o2

    @pytest.mark.asyncio
    async def test_get_instance(self, mock_deps):
        Orchestrator._instance = None
        instance = await Orchestrator.get_instance(**mock_deps)
        assert isinstance(instance, Orchestrator)

    @pytest.mark.asyncio
    async def test_submit_task(self, orchestrator):
        # Mock the coordinator to avoid full pipeline
        orchestrator.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(), decision_id=uuid4(), plan_id=uuid4(),
            success=True, summary="Mocked", confidence_score=0.8,
        ))
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Test Task",
            description="A test task",
            priority=75,
        )
        result = await orchestrator.submit_task(task)

        assert result is not None
        assert result.success is True
        assert task.task_id in orchestrator._tasks
        stats = await orchestrator.get_stats()
        assert stats["total_tasks"] == 1
        assert stats["active_tasks"] == 0

    @pytest.mark.asyncio
    async def test_submit_task_tracks_stats(self, orchestrator):
        orchestrator.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(), decision_id=uuid4(), plan_id=uuid4(),
            success=True, summary="OK", confidence_score=0.9,
        ))
        task = OrchestrationTask(
            task_type=TaskType.ALERT,
            title="Alert Task",
            description="Test alert",
        )
        await orchestrator.submit_task(task)
        stats = await orchestrator.get_stats()
        assert stats["total_tasks"] == 1
        assert stats["completed_tasks"] == 1

    @pytest.mark.asyncio
    async def test_get_task(self, orchestrator):
        orchestrator.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(), decision_id=uuid4(), plan_id=uuid4(),
            success=True, summary="OK", confidence_score=0.9,
        ))
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Find",
            description="Find it",
        )
        await orchestrator.submit_task(task)

        found = await orchestrator.get_task(task.task_id)
        assert found is not None
        assert found.title == "Find"

    @pytest.mark.asyncio
    async def test_get_task_not_found(self, orchestrator):
        result = await orchestrator.get_task(uuid4())
        assert result is None

    @pytest.mark.asyncio
    async def test_get_task_result(self, orchestrator):
        orchestrator.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(), decision_id=uuid4(), plan_id=uuid4(),
            success=True, summary="OK", confidence_score=0.8,
        ))
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Get Result",
            description="Test",
        )
        result = await orchestrator.submit_task(task)
        task_result = await orchestrator.get_task_result(task.task_id)
        assert task_result is not None
        assert task_result.decision_id == result.decision_id

    @pytest.mark.asyncio
    async def test_get_task_result_not_found(self, orchestrator):
        result = await orchestrator.get_task_result(uuid4())
        assert result is None

    @pytest.mark.asyncio
    async def test_cancel_task(self, orchestrator):
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Cancel Me",
            description="To be cancelled",
        )
        # Manually add task without executing (simulate in-flight)
        orchestrator._tasks[task.task_id] = task
        orchestrator._stats["total_tasks"] = 1
        orchestrator._stats["active_tasks"] = 1

        cancelled = await orchestrator.cancel_task(task.task_id)
        assert cancelled is True
        stats = await orchestrator.get_stats()
        assert stats["cancelled_tasks"] == 1

    @pytest.mark.asyncio
    async def test_cancel_not_found(self, orchestrator):
        cancelled = await orchestrator.cancel_task(uuid4())
        assert cancelled is False

    @pytest.mark.asyncio
    async def test_cancel_already_completed(self, orchestrator):
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Done",
            description="Already done",
        )
        await orchestrator.submit_task(task)  # Completes immediately
        cancelled = await orchestrator.cancel_task(task.task_id)
        assert cancelled is False  # Already has a result

    @pytest.mark.asyncio
    async def test_get_stats(self, orchestrator):
        stats = await orchestrator.get_stats()
        assert "total_tasks" in stats
        assert "completed_tasks" in stats
        assert "failed_tasks" in stats
        assert "cancelled_tasks" in stats
        assert "active_tasks" in stats
        assert "pending_tasks" in stats

    @pytest.mark.asyncio
    async def test_health_check(self, orchestrator):
        health = await orchestrator.health_check()
        assert health["status"] == "healthy"
        assert "timestamp" in health
        assert "statistics" in health

    @pytest.mark.asyncio
    async def test_health_check_with_stats(self, orchestrator):
        orchestrator.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(), decision_id=uuid4(), plan_id=uuid4(),
            success=True, summary="OK", confidence_score=0.9,
        ))
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Health Task",
            description="Test",
        )
        await orchestrator.submit_task(task)
        health = await orchestrator.health_check()
        assert health["statistics"]["total_tasks"] == 1
        assert health["statistics"]["completed_tasks"] == 1

    @pytest.mark.asyncio
    async def test_pending_task_count(self, orchestrator):
        """Tasks without results and not cancelled should count as pending."""
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Pending Task",
            description="Still pending",
        )
        # Manually insert into tasks without executing
        orchestrator._tasks[task.task_id] = task
        orchestrator._stats["total_tasks"] = 1
        orchestrator._stats["active_tasks"] = 1

        stats = await orchestrator.get_stats()
        assert stats["pending_tasks"] == 1


class TestOrchestratorWithMockCoordinator:
    """Test Orchestrator with mocked coordinator for isolated testing."""

    @pytest.fixture
    async def orchestrator(self):
        Orchestrator._instance = None
        orch = Orchestrator(
            agent_registry=AsyncMock(),
            memory_retriever=AsyncMock(),
            memory_manager=AsyncMock(),
        )
        # Replace coordinator with mock
        orch.coordinator = AsyncMock()
        orch.coordinator.orchestrate = AsyncMock(return_value=OrchestrationResult(
            task_id=uuid4(),
            decision_id=uuid4(),
            plan_id=uuid4(),
            success=True,
            summary="Mocked success",
            confidence_score=0.9,
        ))
        return orch

    @pytest.mark.asyncio
    async def test_submit_task_with_mocked_coordinator(self, orchestrator):
        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Mocked Task",
            description="Test",
        )
        result = await orchestrator.submit_task(task)
        assert result.success is True
        assert result.summary == "Mocked success"
        assert orchestrator.coordinator.orchestrate.called


# ====== PlanningEngine Tests ======


class TestPlanningEngine:
    """Test PlanningEngine with mocked dependencies."""

    @pytest.fixture
    def engine(self):
        return PlanningEngine(
            agent_registry=AsyncMock(),
            memory_retriever=AsyncMock(),
        )

    @pytest.mark.asyncio
    async def test_retrieve_context_empty_on_error(self, engine):
        """When memory retriever fails, should return empty context."""
        engine.memory_retriever.retrieve_relevant_memories = AsyncMock(
            side_effect=Exception("Connection failed")
        )
        context = await engine.retrieve_context(
            TaskType.INVESTIGATION, "test query", {}
        )
        assert context["similar_investigations"] == []
        assert context["relevant_skills"] == []
        assert context["threat_intelligence"] == []

    @pytest.mark.asyncio
    async def test_retrieve_context_success(self, engine):
        """Test successful context retrieval."""
        from app.rag.schemas.rag import RetrievalResult

        mock_result = MagicMock(spec=RetrievalResult)
        mock_result.records = []
        engine.memory_retriever.retrieve_relevant_memories = AsyncMock(
            return_value=mock_result
        )
        context = await engine.retrieve_context(
            TaskType.INVESTIGATION, "suspicious process", {"iocs": ["10.0.0.1"]}
        )
        assert context["similar_investigations"] == []
        assert context["threat_intelligence"] == ["10.0.0.1"]

    @pytest.mark.asyncio
    async def test_score_plan(self, engine):
        """Test plan scoring formula."""
        agents = [MagicMock(is_available=True), MagicMock(is_available=True)]
        retrieved_context = {"similar_investigations": ["a", "b", "c"]}
        confidence, relevance = await engine.score_plan(
            TaskType.ALERT, agents, retrieved_context
        )
        # 2/2 available = 1.0 * 0.7 + relevance * 0.3
        assert confidence > 0.5
        assert relevance > 0.5

    @pytest.mark.asyncio
    async def test_score_plan_no_context(self, engine):
        """Test scoring with no similar investigations."""
        agents = [MagicMock(is_available=True)]
        retrieved_context = {"similar_investigations": []}
        confidence, relevance = await engine.score_plan(
            TaskType.ALERT, agents, retrieved_context
        )
        assert confidence > 0
        assert relevance == 0.3  # base score with 0 results

    @pytest.mark.asyncio
    async def test_determine_strategy_all_independent(self, engine):
        steps = [
            PlanStep(agent_id=uuid4(), agent_type="a", description="1"),
            PlanStep(agent_id=uuid4(), agent_type="b", description="2"),
        ]
        strategy = engine._determine_strategy(steps)
        assert strategy == ExecutionStrategy.PARALLEL

    @pytest.mark.asyncio
    async def test_determine_strategy_sequential(self, engine):
        s1 = PlanStep(agent_id=uuid4(), agent_type="a", description="1")
        s2 = PlanStep(agent_id=uuid4(), agent_type="b", description="2", depends_on=[s1.step_id])
        s3 = PlanStep(agent_id=uuid4(), agent_type="c", description="3", depends_on=[s2.step_id])
        strategy = engine._determine_strategy([s1, s2, s3])
        assert strategy == ExecutionStrategy.SEQUENTIAL

    @pytest.mark.asyncio
    async def test_estimate_duration(self, engine):
        steps = [
            PlanStep(agent_id=uuid4(), agent_type="a", description="1"),
            PlanStep(agent_id=uuid4(), agent_type="b", description="2"),
        ]
        duration = engine._estimate_duration(steps)
        assert duration == 600  # 2 steps * 300 seconds


# ====== ExecutionEngine Tests ======


class TestExecutionEngine:
    """Test ExecutionEngine with mocked agent registry."""

    @pytest.fixture
    def engine(self):
        return ExecutionEngine(agent_registry=AsyncMock())

    @pytest.mark.asyncio
    async def test_execute_step_agent_not_found(self, engine):
        engine.agent_registry.get_agent = AsyncMock(return_value=None)
        step = PlanStep(
            agent_id=uuid4(),
            agent_type="test",
            description="Test step",
        )
        result = await engine.execute_step(step, uuid4())
        assert result["success"] is False
        assert "not found" in result["error"]

    @pytest.mark.asyncio
    async def test_execute_step_error(self, engine):
        engine.agent_registry.get_agent = AsyncMock(side_effect=Exception("Registry down"))
        step = PlanStep(
            agent_id=uuid4(),
            agent_type="test",
            description="Failing step",
        )
        result = await engine.execute_step(step, uuid4())
        assert result["success"] is False

    @pytest.mark.asyncio
    async def test_execute_plan_empty_steps(self, engine):
        """An empty plan should produce a result with no successes."""
        plan = ExecutionPlan(
            task_id=uuid4(),
            decision_id=uuid4(),
            selected_agents=[uuid4()],
            steps=[PlanStep(
                agent_id=uuid4(),
                agent_type="test",
                description="Step that will fail because agent mock",
            )],
        )
        result = await engine.execute_plan(plan, uuid4())
        assert result is not None
        assert result.success is False  # no exec IDs collected


# ====== OrchestrationCoordinator Tests ======


class TestOrchestrationCoordinator:
    """Test OrchestrationCoordinator with mocked engines."""

    @pytest.fixture
    def coordinator(self):
        return OrchestrationCoordinator(
            agent_registry=AsyncMock(),
            memory_retriever=AsyncMock(),
            memory_manager=AsyncMock(),
        )

    @pytest.mark.asyncio
    async def test_orchestrate_handles_error(self, coordinator):
        """When orchestration fails, should return failed result with trace IDs."""
        coordinator.planning_engine.retrieve_context = AsyncMock(side_effect=Exception("Plan failed"))

        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Failing Task",
            description="Will fail",
        )
        result = await coordinator.orchestrate(task)
        assert result.success is False
        assert result.status == TaskStatus.FAILED
        assert result.error_message is not None


# ====== Schemas ======


class TestOrchestratorSchemas:
    """Test orchestration API schemas."""

    def test_submit_task_request(self):
        req = SubmitTaskRequest(
            task_type=TaskType.INVESTIGATION,
            title="API Test",
            description="Via API",
            priority=80,
        )
        assert req.task_type == TaskType.INVESTIGATION
        assert req.priority == 80
        assert req.organization_id is None

    def submit_task_request_priority_bounds(self):
        with pytest.raises(Exception):
            SubmitTaskRequest(
                task_type=TaskType.ALERT,
                title="Test",
                description="Test",
                priority=150,
            )

    def test_task_status_response(self):
        resp = TaskStatusResponse(
            task_id=uuid4(),
            status=TaskStatus.RUNNING,
            task_type=TaskType.ALERT,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow(),
        )
        assert resp.status == TaskStatus.RUNNING

    def test_task_result_response(self):
        resp = TaskResultResponse(
            task_id=uuid4(),
            decision_id=uuid4(),
            status=TaskStatus.COMPLETED,
            success=True,
            summary="Done",
            findings={},
            recommendations=[],
            confidence_score=0.8,
            tool_execution_ids=[uuid4()],
            memory_ids=[uuid4()],
            completed_at=datetime.utcnow(),
        )
        assert resp.success is True
        assert resp.confidence_score == 0.8

    def test_orchestrator_stats_response(self):
        resp = OrchestratorStatsResponse(
            total_tasks=10,
            completed_tasks=7,
            failed_tasks=2,
            cancelled_tasks=1,
            active_tasks=0,
            pending_tasks=0,
            timestamp=datetime.utcnow(),
        )
        assert resp.total_tasks == 10
        assert resp.completed_tasks + resp.failed_tasks + resp.cancelled_tasks == 10

    def test_orchestrator_health_response(self):
        stats = OrchestratorStatsResponse(
            total_tasks=0, completed_tasks=0, failed_tasks=0,
            cancelled_tasks=0, active_tasks=0, pending_tasks=0,
            timestamp=datetime.utcnow(),
        )
        resp = OrchestratorHealthResponse(
            status="healthy",
            timestamp=datetime.utcnow(),
            statistics=stats,
        )
        assert resp.status == "healthy"
        assert resp.error is None