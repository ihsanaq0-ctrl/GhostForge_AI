"""Abstract experience store interface and PostgreSQL implementation.

Provides:
- AbstractExperienceStore: interface for experience/outcome storage
- PostgreSQLExperienceStore: SQLAlchemy-backed implementation
- InMemoryExperienceStore already exists in learning.py (will extend ABC)
"""

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

import sqlalchemy as sa
from sqlalchemy import func, select, text

from app.db.session import AsyncSessionLocal
from app.models.experience import ExperienceRecord as ExperienceRecordModel

logger = logging.getLogger("ghostforge.learning.learning_store")


# ====== Abstract Interface ======


class AbstractExperienceStore(ABC):
    """Abstract interface for experience/outcome storage.

    Implementations:
    - InMemoryExperienceStore (learning.py)   — dict-based, for dev/test
    - PostgreSQLExperienceStore (this file)   — persistent via SQLAlchemy
    """

    @abstractmethod
    async def record_outcome(
        self,
        task_id: str,
        decision_id: str,
        plan_id: str,
        task_type: str,
        task_title: str,
        success: bool,
        confidence_score: float,
        execution_time_ms: Optional[float] = None,
        error_message: Optional[str] = None,
        findings_summary: Optional[str] = None,
        recommendation_count: int = 0,
        organization_id: Optional[int] = None,
    ) -> Any:
        """Record an orchestration outcome."""
        ...

    @abstractmethod
    async def record_feedback(
        self,
        decision_id: str,
        feedback_type: str,
        score: float,
        notes: Optional[str] = None,
        organization_id: Optional[int] = None,
    ) -> Any:
        """Record analyst feedback on a past decision."""
        ...

    @abstractmethod
    async def get_experience_by_decision(
        self, decision_id: str, organization_id: Optional[int] = None
    ) -> Optional[Any]:
        """Look up an experience by decision_id."""
        ...

    @abstractmethod
    async def get_experiences(
        self,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        has_feedback: Optional[bool] = None,
        organization_id: Optional[int] = None,
    ) -> Tuple[List[Any], int]:
        """Query experiences with optional filters."""
        ...

    @abstractmethod
    async def get_success_rate(
        self, task_type: str, organization_id: Optional[int] = None
    ) -> Optional[float]:
        """Get success rate for a task type."""
        ...

    @abstractmethod
    async def get_analytics(self, organization_id: Optional[int] = None) -> Dict[str, Any]:
        """Get aggregate analytics across all task types."""
        ...

    @abstractmethod
    async def get_learning_stats(
        self, task_type: str, organization_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Get learning stats for a specific task type."""
        ...

    @abstractmethod
    async def get_feedback_count(self, organization_id: Optional[int] = None) -> int:
        """Get total number of experiences with feedback."""
        ...

    @abstractmethod
    async def health_check(self) -> Dict[str, Any]:
        """Check store health."""
        ...


# ====== PostgreSQL Implementation ======


class PostgreSQLExperienceStore(AbstractExperienceStore):
    """PostgreSQL-backed experience store using SQLAlchemy async sessions."""

    def __init__(self) -> None:
        self._logger = logging.getLogger("ghostforge.learning.store.postgresql")

    async def record_outcome(
        self,
        task_id: str,
        decision_id: str,
        plan_id: str,
        task_type: str,
        task_title: str,
        success: bool,
        confidence_score: float,
        execution_time_ms: Optional[float] = None,
        error_message: Optional[str] = None,
        findings_summary: Optional[str] = None,
        recommendation_count: int = 0,
        organization_id: Optional[int] = None,
    ) -> ExperienceRecordModel:
        async with AsyncSessionLocal() as session:
            # Check for duplicate decision_id — update if exists
            stmt = select(ExperienceRecordModel).where(
                ExperienceRecordModel.decision_id == decision_id
            )
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing is not None:
                if (
                    organization_id is not None
                    and existing.organization_id is not None
                    and existing.organization_id != organization_id
                ):
                    raise ValueError(f"Decision {decision_id} belongs to another organization")
                if existing.organization_id is None and organization_id is not None:
                    existing.organization_id = organization_id
                existing.success = success
                existing.confidence_score = confidence_score
                existing.execution_time_ms = execution_time_ms
                existing.error_message = error_message
                existing.findings_summary = findings_summary
                existing.recommendation_count = recommendation_count
                logger.info(
                    "Experience updated (duplicate decision_id)",
                    extra={"decision_id": decision_id},
                )
                await session.commit()
                await session.refresh(existing)
                return existing

            record = ExperienceRecordModel(
                organization_id=organization_id,
                task_id=task_id,
                decision_id=decision_id,
                plan_id=plan_id,
                task_type=task_type,
                task_title=task_title,
                success=success,
                confidence_score=confidence_score,
                execution_time_ms=execution_time_ms,
                error_message=error_message,
                findings_summary=findings_summary,
                recommendation_count=recommendation_count,
            )
            session.add(record)
            await session.commit()
            await session.refresh(record)

            logger.info(
                "Experience recorded",
                extra={
                    "decision_id": decision_id,
                    "task_type": task_type,
                    "success": success,
                    "confidence": confidence_score,
                },
            )

            return record

    async def record_feedback(
        self,
        decision_id: str,
        feedback_type: str,
        score: float,
        notes: Optional[str] = None,
        organization_id: Optional[int] = None,
    ) -> ExperienceRecordModel:
        if feedback_type not in ("helpful", "incorrect", "correction"):
            raise ValueError(
                f"Invalid feedback_type '{feedback_type}'. "
                "Must be 'helpful', 'incorrect', or 'correction'"
            )
        if score < -1.0 or score > 1.0:
            raise ValueError(f"Score must be between -1.0 and 1.0, got {score}")

        async with AsyncSessionLocal() as session:
            conditions = [ExperienceRecordModel.decision_id == decision_id]
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            stmt = select(ExperienceRecordModel).where(*conditions)
            result = await session.execute(stmt)
            record = result.scalar_one_or_none()

            if record is None:
                raise ValueError(f"Decision {decision_id} not found")

            record.feedback_type = feedback_type
            record.feedback_score = score
            record.analyst_notes = notes
            record.has_feedback = True
            await session.commit()
            await session.refresh(record)

            logger.info(
                "Feedback recorded",
                extra={
                    "decision_id": decision_id,
                    "feedback_type": feedback_type,
                    "score": score,
                },
            )

            return record

    async def get_experience_by_decision(
        self, decision_id: str, organization_id: Optional[int] = None
    ) -> Optional[ExperienceRecordModel]:
        async with AsyncSessionLocal() as session:
            conditions = [ExperienceRecordModel.decision_id == decision_id]
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            stmt = select(ExperienceRecordModel).where(*conditions)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def get_experiences(
        self,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        has_feedback: Optional[bool] = None,
        organization_id: Optional[int] = None,
    ) -> Tuple[List[ExperienceRecordModel], int]:
        async with AsyncSessionLocal() as session:
            # Build base query
            base_query = select(ExperienceRecordModel)

            # Apply filters
            conditions = []
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            if task_type:
                conditions.append(ExperienceRecordModel.task_type == task_type)
            if has_feedback is not None:
                conditions.append(ExperienceRecordModel.has_feedback == has_feedback)

            if conditions:
                base_query = base_query.where(*conditions)

            # Get total count
            count_query = select(func.count()).select_from(base_query.subquery())
            total_result = await session.execute(count_query)
            total = total_result.scalar() or 0

            # Apply ordering and pagination
            query = (
                base_query
                .order_by(ExperienceRecordModel.created_at.desc())
                .offset(offset)
                .limit(limit)
            )
            result = await session.execute(query)
            records = list(result.scalars().all())

            return records, total

    async def get_success_rate(
        self, task_type: str, organization_id: Optional[int] = None
    ) -> Optional[float]:
        async with AsyncSessionLocal() as session:
            conditions = [ExperienceRecordModel.task_type == task_type]
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            stmt = (
                select(
                    func.count().label("total"),
                    func.sum(
                        func.cast(ExperienceRecordModel.success, sa.Integer)
                    ).label("successes"),
                )
                .where(*conditions)
            )
            result = await session.execute(stmt)
            row = result.one_or_none()

            if row is None or row.total == 0:
                return None

            return row.successes / row.total

    async def get_analytics(self, organization_id: Optional[int] = None) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            org_filter = (
                [ExperienceRecordModel.organization_id == organization_id]
                if organization_id is not None
                else []
            )
            # Total records
            total_stmt = select(func.count()).select_from(ExperienceRecordModel).where(*org_filter)
            total_result = await session.execute(total_stmt)
            total = total_result.scalar() or 0

            if total == 0:
                return {
                    "total_experiences": 0,
                    "total_successes": 0,
                    "total_failures": 0,
                    "overall_success_rate": 0.0,
                    "by_task_type": [],
                    "by_feedback_type": {},
                }

            # Overall stats
            stats_stmt = select(
                func.sum(func.cast(ExperienceRecordModel.success, sa.Integer)).label("successes"),
                func.sum(
                    func.cast(~ExperienceRecordModel.success, sa.Integer)
                ).label("failures"),
            ).select_from(ExperienceRecordModel).where(*org_filter)
            stats_result = await session.execute(stats_stmt)
            stats_row = stats_result.one()
            successes = stats_row.successes or 0
            failures = stats_row.failures or 0

            # Per-task-type stats using SQL aggregation
            type_stmt = (
                select(
                    ExperienceRecordModel.task_type,
                    func.count().label("total_count"),
                    func.sum(
                        func.cast(ExperienceRecordModel.success, sa.Integer)
                    ).label("success_count"),
                    func.sum(
                        func.cast(~ExperienceRecordModel.success, sa.Integer)
                    ).label("failure_count"),
                    func.avg(ExperienceRecordModel.confidence_score).label("avg_confidence"),
                    func.avg(ExperienceRecordModel.execution_time_ms).label("avg_execution_time"),
                    func.sum(func.cast(ExperienceRecordModel.has_feedback, sa.Integer)).label("feedback_count"),
                    func.avg(ExperienceRecordModel.feedback_score).label("avg_feedback_score"),
                )
                .where(*org_filter)
                .group_by(ExperienceRecordModel.task_type)
            )
            type_result = await session.execute(type_stmt)
            by_task_type = []
            for row in type_result:
                by_task_type.append({
                    "task_type": row.task_type,
                    "total_count": row.total_count,
                    "success_count": row.success_count or 0,
                    "failure_count": row.failure_count or 0,
                    "success_rate": round((row.success_count or 0) / row.total_count, 3) if row.total_count > 0 else 0.0,
                    "avg_confidence": round(float(row.avg_confidence), 3) if row.avg_confidence else 0.0,
                    "avg_execution_time_ms": round(float(row.avg_execution_time), 1) if row.avg_execution_time else None,
                    "feedback_count": row.feedback_count or 0,
                    "avg_feedback_score": round(float(row.avg_feedback_score), 3) if row.avg_feedback_score else None,
                })

            # Feedback type breakdown
            feedback_stmt = (
                select(
                    ExperienceRecordModel.feedback_type,
                    func.count().label("count"),
                )
                .where(ExperienceRecordModel.has_feedback == True, *org_filter)
                .group_by(ExperienceRecordModel.feedback_type)
            )
            feedback_result = await session.execute(feedback_stmt)
            by_feedback = {}
            for row in feedback_result:
                if row.feedback_type:
                    by_feedback[row.feedback_type] = row.count

            return {
                "total_experiences": total,
                "total_successes": successes,
                "total_failures": failures,
                "overall_success_rate": round(successes / total, 3),
                "by_task_type": by_task_type,
                "by_feedback_type": by_feedback,
            }

    async def get_learning_stats(
        self, task_type: str, organization_id: Optional[int] = None
    ) -> Dict[str, Any]:
        async with AsyncSessionLocal() as session:
            conditions = [ExperienceRecordModel.task_type == task_type]
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            stmt = (
                select(ExperienceRecordModel)
                .where(*conditions)
                .order_by(ExperienceRecordModel.created_at.asc())
            )
            result = await session.execute(stmt)
            records = list(result.scalars().all())

        total = len(records)
        if total == 0:
            return {
                "task_type": task_type,
                "total_count": 0,
                "success_rate": 0.0,
                "avg_confidence": 0.0,
                "trend": "insufficient_data",
            }

        successes = sum(1 for r in records if r.success)
        avg_conf = sum(r.confidence_score for r in records) / total

        # Determine trend by comparing recent half vs older half
        mid = total // 2
        older = records[:mid]
        newer = records[mid:]

        older_success_rate = (
            sum(1 for r in older if r.success) / len(older) if older else 0.5
        )
        newer_success_rate = (
            sum(1 for r in newer if r.success) / len(newer) if newer else 0.5
        )

        diff = newer_success_rate - older_success_rate
        if diff > 0.1:
            trend = "improving"
        elif diff < -0.1:
            trend = "declining"
        else:
            trend = "stable"

        return {
            "task_type": task_type,
            "total_count": total,
            "success_rate": round(successes / total, 3),
            "avg_confidence": round(avg_conf, 3),
            "trend": trend,
        }

    async def get_feedback_count(self, organization_id: Optional[int] = None) -> int:
        async with AsyncSessionLocal() as session:
            conditions = [ExperienceRecordModel.has_feedback == True]
            if organization_id is not None:
                conditions.append(ExperienceRecordModel.organization_id == organization_id)
            stmt = (
                select(func.count())
                .select_from(ExperienceRecordModel)
                .where(*conditions)
            )
            result = await session.execute(stmt)
            return result.scalar() or 0

    async def health_check(self) -> Dict[str, Any]:
        try:
            async with AsyncSessionLocal() as session:
                # Check DB connectivity
                await session.execute(text("SELECT 1"))
                # Get count
                count_stmt = select(func.count()).select_from(ExperienceRecordModel)
                count_result = await session.execute(count_stmt)
                total = count_result.scalar() or 0

            return {
                "healthy": True,
                "store_type": "postgresql",
                "total_experiences": total,
            }
        except Exception as e:
            logger.error("Health check failed", extra={"error": str(e)})
            return {"healthy": False, "error": str(e)}
