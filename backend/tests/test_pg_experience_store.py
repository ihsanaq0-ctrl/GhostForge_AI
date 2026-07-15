"""Tests for PostgreSQLExperienceStore using SQLite in-memory.

Tests the full interface of AbstractExperienceStore against the
PostgreSQLExperienceStore implementation, running on SQLite for CI speed.
"""

import pytest
from uuid import uuid4
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.db.session import AsyncSessionLocal
from app.models.base import BaseModel
from app.models.experience import ExperienceRecord as ExperienceRecordModel
from app.services.learning_store import PostgreSQLExperienceStore


@pytest.fixture(scope="function")
async def patch_engine():
    """Override AsyncSessionLocal with SQLite in-memory for these tests.

    Only creates the experience_records table (no PG-specific types).
    """
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(
            ExperienceRecordModel.metadata.create_all,
            tables=[ExperienceRecordModel.__table__],
        )

    test_session_factory = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )

    # Store original and patch
    import app.services.learning_store as ls_mod

    orig_ls = ls_mod.AsyncSessionLocal
    ls_mod.AsyncSessionLocal = test_session_factory

    yield test_session_factory

    # Restore
    ls_mod.AsyncSessionLocal = orig_ls
    await engine.dispose()


@pytest.fixture
def store():
    return PostgreSQLExperienceStore()


class TestPostgreSQLExperienceStore:
    """Test PostgreSQLExperienceStore CRUD and analytics."""

    @pytest.mark.asyncio
    async def test_record_outcome_creates_record(self, patch_engine, store):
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
    async def test_record_outcome_duplicate_decision_updates(self, patch_engine, store):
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
        assert r2.success is False
        assert r2.confidence_score == 0.3

        # Verify only one record exists
        sf = patch_engine
        async with sf() as session:
            from sqlalchemy import select, func
            stmt = select(func.count()).select_from(ExperienceRecordModel)
            result = await session.execute(stmt)
            count = result.scalar()
            assert count == 1

    @pytest.mark.asyncio
    async def test_record_outcome_failure(self, patch_engine, store):
        record = await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="threat_hunt", task_title="Failed Hunt",
            success=False, confidence_score=0.2,
            error_message="Agent not available",
        )
        assert record.success is False
        assert record.error_message == "Agent not available"

    @pytest.mark.asyncio
    async def test_record_feedback_helpful(self, patch_engine, store):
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
    async def test_record_feedback_incorrect(self, patch_engine, store):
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
    async def test_record_feedback_not_found(self, patch_engine, store):
        with pytest.raises(ValueError, match="not found"):
            await store.record_feedback(
                decision_id=str(uuid4()),
                feedback_type="helpful",
                score=0.5,
            )

    @pytest.mark.asyncio
    async def test_record_feedback_invalid_type(self, patch_engine, store):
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
    async def test_record_feedback_score_out_of_range(self, patch_engine, store):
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
    async def test_get_experience_by_decision(self, patch_engine, store):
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
    async def test_get_experience_by_decision_not_found(self, patch_engine, store):
        found = await store.get_experience_by_decision(str(uuid4()))
        assert found is None

    @pytest.mark.asyncio
    async def test_get_experiences_empty(self, patch_engine, store):
        records, total = await store.get_experiences()
        assert records == []
        assert total == 0

    @pytest.mark.asyncio
    async def test_get_experiences_pagination(self, patch_engine, store):
        # Create 5 records
        for i in range(5):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()),
                plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Test {i}",
                success=True, confidence_score=0.5,
            )

        records, total = await store.get_experiences(limit=3, offset=0)
        assert len(records) == 3
        assert total == 5

        records2, total2 = await store.get_experiences(limit=3, offset=3)
        assert len(records2) == 2
        assert total2 == 5

    @pytest.mark.asyncio
    async def test_get_experiences_filter_by_type(self, patch_engine, store):
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="investigation", task_title="Inv", success=True,
            confidence_score=0.5,
        )
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="threat_hunt", task_title="Hunt", success=True,
            confidence_score=0.5,
        )

        records, total = await store.get_experiences(task_type="investigation")
        assert total == 1
        assert records[0].task_type == "investigation"

    @pytest.mark.asyncio
    async def test_get_success_rate(self, patch_engine, store):
        # 3 successes, 1 failure for "investigation"
        for i in range(3):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()),
                plan_id=str(uuid4()),
                task_type="investigation", task_title=f"Success {i}",
                success=True, confidence_score=0.8,
            )
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="investigation", task_title="Failure",
            success=False, confidence_score=0.2,
        )

        rate = await store.get_success_rate("investigation")
        assert rate is not None
        assert rate == 0.75  # 3/4

    @pytest.mark.asyncio
    async def test_get_success_rate_no_data(self, patch_engine, store):
        rate = await store.get_success_rate("unknown")
        assert rate is None

    @pytest.mark.asyncio
    async def test_get_analytics_empty(self, patch_engine, store):
        analytics = await store.get_analytics()
        assert analytics["total_experiences"] == 0
        assert analytics["overall_success_rate"] == 0.0

    @pytest.mark.asyncio
    async def test_get_analytics_with_data(self, patch_engine, store):
        # Add mixed data
        for i in range(3):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()),
                plan_id=str(uuid4()),
                task_type="investigation", task_title=f"S{i}",
                success=True, confidence_score=0.9,
                execution_time_ms=100.0,
            )
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=str(uuid4()), plan_id=str(uuid4()),
            task_type="threat_hunt", task_title="Hunt",
            success=True, confidence_score=0.7,
        )

        analytics = await store.get_analytics()
        assert analytics["total_experiences"] == 4
        assert analytics["total_successes"] == 4
        assert analytics["total_failures"] == 0
        assert analytics["overall_success_rate"] == 1.0
        assert len(analytics["by_task_type"]) == 2

    @pytest.mark.asyncio
    async def test_get_learning_stats(self, patch_engine, store):
        # Create a few outcomes for same task_type
        for i in range(4):
            await store.record_outcome(
                task_id=str(uuid4()), decision_id=str(uuid4()),
                plan_id=str(uuid4()),
                task_type="investigation", task_title=f"L{i}",
                success=(i % 2 == 0), confidence_score=0.7 + (i * 0.05),
            )

        stats = await store.get_learning_stats("investigation")
        assert stats["task_type"] == "investigation"
        assert stats["total_count"] == 4
        assert 0 <= stats["success_rate"] <= 1.0
        assert stats["trend"] in ("improving", "declining", "stable", "insufficient_data")

    @pytest.mark.asyncio
    async def test_get_learning_stats_empty(self, patch_engine, store):
        stats = await store.get_learning_stats("unknown")
        assert stats["total_count"] == 0
        assert stats["trend"] == "insufficient_data"

    @pytest.mark.asyncio
    async def test_get_feedback_count(self, patch_engine, store):
        d1, d2 = str(uuid4()), str(uuid4())
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=d1, plan_id=str(uuid4()),
            task_type="test", task_title="A", success=True,
            confidence_score=0.5,
        )
        await store.record_outcome(
            task_id=str(uuid4()), decision_id=d2, plan_id=str(uuid4()),
            task_type="test", task_title="B", success=True,
            confidence_score=0.5,
        )
        await store.record_feedback(d1, "helpful", 0.8)

        assert await store.get_feedback_count() == 1

    @pytest.mark.asyncio
    async def test_health_check(self, patch_engine, store):
        result = await store.health_check()
        assert result["healthy"] is True
        assert result["store_type"] == "postgresql"
        assert result["total_experiences"] == 0
