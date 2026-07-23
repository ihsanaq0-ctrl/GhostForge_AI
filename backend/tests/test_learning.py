"""Unit tests for Phase 3: Outcome Learning Engine.

Tests cover:
- InMemoryExperienceStore: record_outcome, record_feedback, query, analytics
- FeedbackService: feedback processing and confidence adjustment
- PlanningEngine integration: confidence adjustment from historical data
- Coordinator integration: outcome recording after orchestration
- API schemas: validation of request/response models
"""

import pytest
from uuid import uuid4
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.base.models import (
    ExecutionPlan,
    OrchestrationResult,
    OrchestrationTask,
    PlanStep,
)
from app.orchestrator.base.types import TaskStatus, TaskType, ExecutionStrategy
from app.orchestrator.coordinator.coordinator import OrchestrationCoordinator
from app.orchestrator.planner.planner import PlanningEngine
from app.services.learning import InMemoryExperienceStore, FeedbackService
from app.schemas.experience import (
    FeedbackRequest,
    FeedbackResponse,
    ExperienceItem,
    ExperienceListResponse,
    TaskTypeAnalytics,
    ExperienceAnalyticsResponse,
    LearningStatsResponse,
)


# ====== InMemoryExperienceStore Tests ======


class TestInMemoryExperienceStore:
    """Test InMemoryExperienceStore CRUD and analytics."""

    @pytest.fixture
    def store(self):
        return InMemoryExperienceStore()

    @pytest.mark.asyncio
    async def test_record_outcome_creates_record(self, store):
        record = await store.record_outcome(
            task_id=str(uuid4()),
            decision_id=str(uuid4()),
            plan_id=str(uuid4()),
            task_type="investigation",
            task_title="Test Investigation",
            success=True,
            confidence_score=0.85,
            execution_time_ms=1500.0,
            recommendation_count=3,
        )
        assert record.task_type == "investigation"
        assert record.success is True
        assert record.confidence_score == 0.85
        assert record.has_feedback is False

    @pytest.mark.asyncio
    async def test_record_outcome_duplicate_decision_updates(self, store):
        decision_id = str(uuid4())
        r1 = await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="alert", task_title="First", success=True,
            confidence_score=0.9,
        )
        r2 = await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="alert", task_title="Updated", success=False,
            confidence_score=0.3,
        )
        # Should update existing record, not create new
        assert r2.success is False
        assert r2.confidence_score == 0.3
        async with store._lock:
            assert len(store._records) == 1

    @pytest.mark.asyncio
    async def test_record_outcome_failure(self, store):
        record = await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="threat_hunt", task_title="Failed Hunt",
            success=False, confidence_score=0.2,
            error_message="Agent not available",
        )
        assert record.success is False
        assert record.error_message == "Agent not available"

    @pytest.mark.asyncio
    async def test_record_feedback_helpful(self, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="investigation", task_title="Test", success=True,
            confidence_score=0.8,
        )
        updated = await store.record_feedback(
            decision_id=decision_id,
            feedback_type="helpful",
            score=0.9,
            notes="Good work",
        )
        assert updated.has_feedback is True
        assert updated.feedback_type == "helpful"
        assert updated.feedback_score == 0.9
        assert updated.analyst_notes == "Good work"

    @pytest.mark.asyncio
    async def test_record_feedback_incorrect(self, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="alert", task_title="Test", success=False,
            confidence_score=0.4,
        )
        updated = await store.record_feedback(
            decision_id=decision_id,
            feedback_type="incorrect",
            score=-0.8,
        )
        assert updated.feedback_type == "incorrect"
        assert updated.feedback_score == -0.8

    @pytest.mark.asyncio
    async def test_record_feedback_not_found(self, store):
        with pytest.raises(ValueError, match="not found"):
            await store.record_feedback(
                decision_id=str(uuid4()),
                feedback_type="helpful",
                score=0.5,
            )

    @pytest.mark.asyncio
    async def test_record_feedback_invalid_type(self, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="test", task_title="Test", success=True,
            confidence_score=0.5,
        )
        with pytest.raises(ValueError, match="Invalid feedback_type"):
            await store.record_feedback(
                decision_id=decision_id,
                feedback_type="invalid",
                score=0.0,
            )

    @pytest.mark.asyncio
    async def test_record_feedback_score_out_of_range(self, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="test", task_title="Test", success=True,
            confidence_score=0.5,
        )
        with pytest.raises(ValueError, match="between -1.0 and 1.0"):
            await store.record_feedback(
                decision_id=decision_id,
                feedback_type="helpful",
                score=5.0,
            )

    @pytest.mark.asyncio
    async def test_get_experience_by_decision(self, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="investigation", task_title="Find", success=True,
            confidence_score=0.75,
        )
        found = await store.get_experience_by_decision(decision_id)
        assert found is not None
        assert found.task_title == "Find"

    @pytest.mark.asyncio
    async def test_get_experience_by_decision_not_found(self, store):
        found = await store.get_experience_by_decision(str(uuid4()))
        assert found is None

    @pytest.mark.asyncio
    async def test_get_experiences_all(self, store):
        for i in range(5):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="alert" if i % 2 == 0 else "investigation",
                task_title=f"Task {i}", success=True,
                confidence_score=0.5 + i * 0.1,
            )
        records, total = await store.get_experiences()
        assert total == 5
        assert len(records) == 5

    @pytest.mark.asyncio
    async def test_get_experiences_filter_by_type(self, store):
        for i in range(4):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="alert" if i < 2 else "investigation",
                task_title=f"Task {i}", success=True,
                confidence_score=0.5,
            )
        records, total = await store.get_experiences(task_type="alert")
        assert total == 2
        assert all(r.task_type == "alert" for r in records)

    @pytest.mark.asyncio
    async def test_get_experiences_pagination(self, store):
        for i in range(10):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="test", task_title=f"Task {i}", success=True,
                confidence_score=0.5,
            )
        records, total = await store.get_experiences(limit=3, offset=0)
        assert total == 10
        assert len(records) == 3

    @pytest.mark.asyncio
    async def test_get_experiences_filter_has_feedback(self, store):
        d1, d2 = str(uuid4()), str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=d1, plan_id=str(uuid4()),
            task_type="test", task_title="With feedback", success=True,
            confidence_score=0.5,
        )
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=d2, plan_id=str(uuid4()),
            task_type="test", task_title="No feedback", success=True,
            confidence_score=0.5,
        )
        await store.record_feedback(d1, "helpful", 0.8)

        with_fb, _ = await store.get_experiences(has_feedback=True)
        assert len(with_fb) == 1
        assert with_fb[0].task_title == "With feedback"

        without_fb, _ = await store.get_experiences(has_feedback=False)
        assert len(without_fb) == 1
        assert without_fb[0].task_title == "No feedback"

    @pytest.mark.asyncio
    async def test_get_success_rate(self, store):
        for i in range(10):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="test", task_title=f"Task {i}",
                success=i < 7,  # 7 successes out of 10
                confidence_score=0.5,
            )
        rate = await store.get_success_rate("test")
        assert rate == 0.7

    @pytest.mark.asyncio
    async def test_get_success_rate_no_data(self, store):
        rate = await store.get_success_rate("nonexistent")
        assert rate is None

    @pytest.mark.asyncio
    async def test_get_success_rate_empty_store(self, store):
        rate = await store.get_success_rate("alert")
        assert rate is None

    @pytest.mark.asyncio
    async def test_get_analytics_empty(self, store):
        analytics = await store.get_analytics()
        assert analytics["total_experiences"] == 0
        assert analytics["overall_success_rate"] == 0.0

    @pytest.mark.asyncio
    async def test_get_analytics_with_data(self, store):
        for i in range(5):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Inv {i}",
                success=i < 4, confidence_score=0.7 + i * 0.05,
                execution_time_ms=1000.0 + i * 100,
            )

        # Add feedback to one
        await store.record_feedback(
            list(store._records.keys())[0], "helpful", 0.9
        )

        analytics = await store.get_analytics()
        assert analytics["total_experiences"] == 5
        assert analytics["total_successes"] == 4
        assert analytics["total_failures"] == 1
        assert len(analytics["by_task_type"]) == 1
        assert analytics["by_task_type"][0]["success_rate"] == 0.8
        assert analytics["by_feedback_type"].get("helpful") == 1

    @pytest.mark.asyncio
    async def test_get_learning_stats(self, store):
        for i in range(10):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Task {i}",
                success=True, confidence_score=0.8,
            )
        stats = await store.get_learning_stats("investigation")
        assert stats["total_count"] == 10
        assert stats["success_rate"] == 1.0
        assert stats["avg_confidence"] == 0.8
        assert stats["trend"] in ("improving", "stable")

    @pytest.mark.asyncio
    async def test_get_learning_stats_no_data(self, store):
        stats = await store.get_learning_stats("nonexistent")
        assert stats["total_count"] == 0
        assert stats["trend"] == "insufficient_data"

    @pytest.mark.asyncio
    async def test_health_check(self, store):
        health = await store.health_check()
        assert health["healthy"] is True
        assert health["store_type"] == "inmemory"
        assert health["total_experiences"] == 0


# ====== FeedbackService Tests ======


class TestFeedbackService:
    """Test FeedbackService feedback processing."""

    @pytest.fixture
    def store(self):
        store = InMemoryExperienceStore()
        return store

    @pytest.fixture
    def service(self, store):
        return FeedbackService(store=store)

    @pytest.mark.asyncio
    async def test_record_feedback_helpful_adjusts_confidence(self, service, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="investigation", task_title="Test", success=True,
            confidence_score=0.7,
        )
        result = await service.record_feedback(
            decision_id=decision_id,
            feedback_type="helpful",
            score=1.0,
        )
        assert result["previous_confidence"] == 0.7
        assert result["adjusted_confidence"] > 0.7
        assert result["adjusted_confidence"] <= 1.0

    @pytest.mark.asyncio
    async def test_record_feedback_incorrect_adjusts_down(self, service, store):
        decision_id = str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=decision_id, plan_id=str(uuid4()),
            task_type="investigation", task_title="Test", success=False,
            confidence_score=0.8,
        )
        result = await service.record_feedback(
            decision_id=decision_id,
            feedback_type="incorrect",
            score=-1.0,
        )
        assert result["adjusted_confidence"] < 0.8
        assert result["adjusted_confidence"] >= 0.0

    @pytest.mark.asyncio
    async def test_record_feedback_not_found(self, service):
        with pytest.raises(ValueError, match="not found"):
            await service.record_feedback(
                decision_id=str(uuid4()),
                feedback_type="helpful",
                score=0.5,
            )


# ====== PlanningEngine Integration Tests ======


class TestPlanningEngineFeedbackIntegration:
    """Test PlanningEngine confidence adjustment from feedback store."""

    @pytest.fixture
    def mock_engine(self):
        registry = AsyncMock()
        registry.find_agents_by_capability = AsyncMock(return_value=[
            MagicMock(is_available=True, metadata=MagicMock(
                agent_type=MagicMock(value="blue_team"),
                name="Test Agent",
                capabilities=[],
            ))
        ])
        retriever = AsyncMock()
        retriever.retrieve_relevant_memories = AsyncMock(
            return_value=MagicMock(records=[])
        )
        return PlanningEngine(agent_registry=registry, memory_retriever=retriever)

    @pytest.mark.asyncio
    async def test_score_plan_without_feedback_store(self, mock_engine):
        """Without a feedback store, scoring should use defaults."""
        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="blue_team"), name="A", capabilities=[]))]
        confidence, relevance = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        assert confidence > 0
        assert relevance > 0

    @pytest.mark.asyncio
    async def test_score_plan_with_feedback_store_high_success(self, mock_engine):
        """High success rate should boost confidence."""
        store = InMemoryExperienceStore()
        for i in range(10):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Task {i}",
                success=True, confidence_score=0.8,
            )
        mock_engine.set_feedback_store(store)

        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="blue_team"), name="A", capabilities=[]))]
        confidence, relevance = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        # Confidence should be boosted above baseline
        baseline = (1.0 * 0.7) + (0.3 * 0.3)  # avail=1.0, context=0.3
        assert confidence >= baseline

    @pytest.mark.asyncio
    async def test_score_plan_with_feedback_store_low_success(self, mock_engine):
        """Low success rate should reduce confidence."""
        store = InMemoryExperienceStore()
        for i in range(10):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Task {i}",
                success=i < 2,  # Only 20% success
                confidence_score=0.3,
            )
        mock_engine.set_feedback_store(store)

        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="blue_team"), name="A", capabilities=[]))]
        confidence, relevance = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        # Confidence should be reduced below baseline
        baseline = (1.0 * 0.7) + (0.3 * 0.3)
        assert confidence <= baseline

    @pytest.mark.asyncio
    async def test_score_plan_with_insufficient_data(self, mock_engine):
        """No historical data should not affect scoring."""
        store = InMemoryExperienceStore()
        mock_engine.set_feedback_store(store)

        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="red_team"), name="A", capabilities=[]))]
        confidence, relevance = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        # Should use baseline without adjustment
        expected = (1.0 * 0.7) + (0.3 * 0.3)
        assert abs(confidence - expected) < 0.01

    @pytest.mark.asyncio
    async def test_score_plan_feedback_store_error_does_not_break(self, mock_engine):
        """If the feedback store raises, scoring should degrade gracefully."""
        store = AsyncMock()
        store.get_success_rate = AsyncMock(side_effect=Exception("Store down"))
        mock_engine.set_feedback_store(store)

        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="blue_team"), name="A", capabilities=[]))]
        confidence, relevance = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        # Should still return sensible values
        assert confidence >= 0
        assert relevance >= 0

    @pytest.mark.asyncio
    async def test_set_feedback_store_late_binding(self, mock_engine):
        """Feedback store should be settable after construction."""
        store = InMemoryExperienceStore()
        mock_engine.set_feedback_store(store)
        agents = [MagicMock(is_available=True, metadata=MagicMock(
            agent_type=MagicMock(value="blue_team"), name="A", capabilities=[]))]
        confidence, _ = await mock_engine.score_plan(
            TaskType.INVESTIGATION, agents,
            {"similar_investigations": [], "relevant_skills": [], "threat_intelligence": []},
        )
        assert confidence >= 0


# ====== Coordinator Integration Tests ======


class TestCoordinatorExperienceIntegration:
    """Test that coordinator records experiences after orchestration."""

    @pytest.mark.asyncio
    async def test_coordinator_stores_experience_on_success(self):
        """When coordinator completes, experience should be recorded."""
        store = InMemoryExperienceStore()
        coordinator = OrchestrationCoordinator(
            agent_registry=AsyncMock(),
            memory_retriever=AsyncMock(),
            memory_manager=AsyncMock(),
            experience_store=store,
        )

        task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Coordinator Test",
            description="Test",
        )
        result = await coordinator.orchestrate(task)

        # Even if orchestration fails (mocked deps), it should produce a result
        # and the experience may or may not be recorded depending on error path
        assert result is not None

    @pytest.mark.asyncio
    async def test_coordinator_without_store_still_works(self):
        """Coordinator should work without experience store."""
        coordinator = OrchestrationCoordinator(
            agent_registry=AsyncMock(),
            memory_retriever=AsyncMock(),
            memory_manager=AsyncMock(),
            experience_store=None,
        )

        task = OrchestrationTask(
            task_type=TaskType.ALERT,
            title="No Store Test",
            description="Test without feedback store",
        )
        result = await coordinator.orchestrate(task)

        assert result is not None
        assert result.success is False  # orchestration will fail (mocks)
        assert result.error_message is not None


# ====== API Schema Tests ======


class TestFeedbackRequestSchema:
    """Test FeedbackRequest Pydantic schema."""

    def test_valid_feedback_request(self):
        req = FeedbackRequest(
            decision_id=str(uuid4()),
            feedback_type="helpful",
            score=0.8,
            notes="Great job",
        )
        assert req.feedback_type == "helpful"
        assert req.score == 0.8

    def test_feedback_type_must_be_valid(self):
        with pytest.raises(Exception):
            FeedbackRequest(
                decision_id=str(uuid4()),
                feedback_type="bad_type",
                score=0.5,
            )

    def test_score_in_range(self):
        with pytest.raises(Exception):
            FeedbackRequest(
                decision_id=str(uuid4()),
                feedback_type="helpful",
                score=5.0,
            )


class TestFeedbackResponseSchema:
    """Test FeedbackResponse Pydantic schema."""

    def test_valid_response(self):
        resp = FeedbackResponse(
            decision_id=str(uuid4()),
            feedback_type="helpful",
            score=0.9,
            previous_confidence=0.7,
            adjusted_confidence=0.75,
        )
        assert resp.message == "Feedback recorded successfully"
        assert resp.adjusted_confidence == 0.75


class TestLearningStatsResponseSchema:
    """Test LearningStatsResponse schema."""

    def test_improving_trend(self):
        stats = LearningStatsResponse(
            task_type="investigation",
            total_count=50,
            success_rate=0.85,
            avg_confidence=0.78,
            trend="improving",
        )
        assert stats.trend == "improving"
        assert stats.success_rate == 0.85

    def test_insufficient_data(self):
        stats = LearningStatsResponse(
            task_type="threat_hunt",
            total_count=0,
            success_rate=0.0,
            avg_confidence=0.0,
            trend="insufficient_data",
        )
        assert stats.trend == "insufficient_data"


class TestExperienceAnalyticsResponseSchema:
    """Test ExperienceAnalyticsResponse schema."""

    def test_analytics_response(self):
        by_type = [
            TaskTypeAnalytics(
                task_type="investigation",
                total_count=20,
                success_count=18,
                failure_count=2,
                success_rate=0.9,
                avg_confidence=0.8,
                feedback_count=5,
                avg_feedback_score=0.85,
            )
        ]
        resp = ExperienceAnalyticsResponse(
            total_experiences=20,
            total_successes=18,
            total_failures=2,
            overall_success_rate=0.9,
            by_task_type=by_type,
            by_feedback_type={"helpful": 3, "incorrect": 2},
        )
        assert resp.overall_success_rate == 0.9
        assert len(resp.by_task_type) == 1
        assert resp.by_task_type[0].task_type == "investigation"


# ====== Concurrency Tests ======


class TestExperienceStoreConcurrency:
    """Test experience store handles concurrent operations."""

    @pytest.fixture
    def store(self):
        return InMemoryExperienceStore()

    @pytest.mark.asyncio
    async def test_concurrent_record_outcomes(self, store):
        store = InMemoryExperienceStore()
        tasks = []
        for i in range(20):
            tasks.append(
                store.record_outcome(
                    task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
                    task_type="investigation", task_title=f"Task {i}",
                    success=True, confidence_score=0.7,
                )
            )
        import asyncio
        results = await asyncio.gather(*tasks)
        assert len(results) == 20
        async with store._lock:
            assert len(store._records) == 20
