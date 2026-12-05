"""In-memory Experience Store and Feedback Service for Outcome Learning.

Provides:
- InMemoryExperienceStore: stores orchestration outcomes, records feedback, query/analytics
- FeedbackService: processes feedback requests and updates PlanningEngine confidence

This is the core of Phase 3 (Outcome Learning). Stores are in-memory dicts,
matching the pattern used by InMemoryBackend. A future Phase can add
PostgreSQL persistence by implementing the same interface against SQLAlchemy.
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, ClassVar

from app.orchestrator.base.types import TaskType
from app.services.learning_store import AbstractExperienceStore

logger = logging.getLogger("ghostforge.learning.store")


class ExperienceRecord:
    """In-memory experience record for an orchestration outcome.

    Mirrors the DB model fields but lives in-memory.
    """

    _id_counter: ClassVar[int] = 0

    def __init__(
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
    ) -> None:
        ExperienceRecord._id_counter += 1
        self.id = ExperienceRecord._id_counter
        self.organization_id = organization_id
        self.task_id = task_id
        self.decision_id = decision_id
        self.plan_id = plan_id
        self.task_type = task_type
        self.task_title = task_title
        self.success = success
        self.confidence_score = confidence_score
        self.execution_time_ms = execution_time_ms
        self.error_message = error_message
        self.findings_summary = findings_summary
        self.recommendation_count = recommendation_count

        # Feedback (attached later)
        self.feedback_type: Optional[str] = None  # helpful, incorrect, correction
        self.feedback_score: Optional[float] = None
        self.analyst_notes: Optional[str] = None
        self.has_feedback: bool = False

        # Learning state
        self.improved_since: bool = False
        self.training_included: bool = False
        self.created_at: datetime = datetime.now(timezone.utc)
        self.updated_at: datetime = datetime.now(timezone.utc)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for API responses."""
        return {
            "experience_id": id(self),
            "task_id": self.task_id,
            "decision_id": self.decision_id,
            "task_type": self.task_type,
            "task_title": self.task_title,
            "success": self.success,
            "confidence_score": self.confidence_score,
            "execution_time_ms": self.execution_time_ms,
            "error_message": self.error_message,
            "findings_summary": self.findings_summary,
            "recommendation_count": self.recommendation_count,
            "feedback_type": self.feedback_type,
            "feedback_score": self.feedback_score,
            "has_feedback": self.has_feedback,
            "created_at": self.created_at,
        }


class InMemoryExperienceStore(AbstractExperienceStore):
    """In-memory store for orchestration experiences.

    Thread-safe via asyncio.Lock. Follows the same pattern as InMemoryBackend
    from the Memory Manager.

    The store is the single source of truth for:
    1. Orchestration outcomes (written by OrchestrationCoordinator)
    2. Analyst feedback (written by FeedbackService/API)
    3. Analytics queries (read by API endpoints)
    4. Confidence adjustment (read by PlanningEngine)
    """

    def __init__(self) -> None:
        """Initialize empty store."""
        import asyncio
        self._lock = asyncio.Lock()
        self._records: Dict[str, ExperienceRecord] = {}  # decision_id -> record
        self._records_by_task: Dict[str, List[ExperienceRecord]] = {}  # task_id -> records
        self._logger = logging.getLogger("ghostforge.learning.store")

    # ====== Write Operations ======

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
    ) -> ExperienceRecord:
        """Record an orchestration outcome as an experience.

        Called by OrchestrationCoordinator after every task completion.

        Args:
            task_id: UUID string of the orchestration task
            decision_id: UUID string of the decision (unique key)
            plan_id: UUID string of the execution plan
            task_type: TaskType value (e.g., "investigation")
            task_title: Human-readable title
            success: Whether the orchestration succeeded
            confidence_score: Confidence score from planning (0.0-1.0)
            execution_time_ms: Duration in milliseconds
            error_message: Error message if failed
            findings_summary: Summary of findings
            recommendation_count: Number of recommendations

        Returns:
            The created ExperienceRecord
        """
        async with self._lock:
            # Prevent duplicate decision_ids
            if decision_id in self._records:
                existing = self._records[decision_id]
                if (
                    organization_id is not None
                    and existing.organization_id is not None
                    and existing.organization_id != organization_id
                ):
                    raise ValueError(f"Decision {decision_id} belongs to another organization")
                if existing.organization_id is None and organization_id is not None:
                    existing.organization_id = organization_id
                self._logger.warning(
                    "Duplicate decision_id, updating instead",
                    extra={"decision_id": decision_id},
                )
                existing.success = success
                existing.confidence_score = confidence_score
                existing.execution_time_ms = execution_time_ms
                existing.error_message = error_message
                existing.updated_at = datetime.now(timezone.utc)
                return existing

            record = ExperienceRecord(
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
                organization_id=organization_id,
            )

            self._records[decision_id] = record

            # Index by task_id
            if task_id not in self._records_by_task:
                self._records_by_task[task_id] = []
            self._records_by_task[task_id].append(record)

            self._logger.info(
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
    ) -> ExperienceRecord:
        """Record analyst feedback on a past decision."""
        if feedback_type not in ("helpful", "incorrect", "correction"):
            raise ValueError(
                f"Invalid feedback_type '{feedback_type}'. "
                "Must be 'helpful', 'incorrect', or 'correction'"
            )

        if score < -1.0 or score > 1.0:
            raise ValueError(f"Score must be between -1.0 and 1.0, got {score}")

        async with self._lock:
            record = self._records.get(decision_id)
            if record is None or (
                organization_id is not None and record.organization_id != organization_id
            ):
                raise ValueError(f"Decision {decision_id} not found")

            record.feedback_type = feedback_type
            record.feedback_score = score
            record.analyst_notes = notes
            record.has_feedback = True
            record.updated_at = datetime.now(timezone.utc)

            self._logger.info(
                "Feedback recorded",
                extra={
                    "decision_id": decision_id,
                    "feedback_type": feedback_type,
                    "score": score,
                },
            )

            return record

    # ====== Query Operations ======

    async def get_experience_by_decision(
        self, decision_id: str, organization_id: Optional[int] = None
    ) -> Optional[ExperienceRecord]:
        """Look up an experience by decision_id, enforcing tenant ownership."""
        async with self._lock:
            record = self._records.get(decision_id)
            if record is None:
                return None
            if organization_id is not None and record.organization_id != organization_id:
                return None
            return record

    async def get_experiences(
        self,
        task_type: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        has_feedback: Optional[bool] = None,
        organization_id: Optional[int] = None,
    ) -> Tuple[List[ExperienceRecord], int]:
        """Query experiences with optional filters."""
        async with self._lock:
            records = list(self._records.values())

        # Apply filters
        if organization_id is not None:
            records = [r for r in records if r.organization_id == organization_id]
        if task_type:
            records = [r for r in records if r.task_type == task_type]
        if has_feedback is not None:
            records = [r for r in records if r.has_feedback == has_feedback]

        # Sort by created_at descending (newest first)
        records.sort(key=lambda r: r.created_at, reverse=True)

        total = len(records)
        paginated = records[offset : offset + limit]

        return paginated, total

    async def get_success_rate(
        self, task_type: str, organization_id: Optional[int] = None
    ) -> Optional[float]:
        """Get success rate for a task type."""
        async with self._lock:
            records = [
                r for r in self._records.values()
                if r.task_type == task_type
                and (organization_id is None or r.organization_id == organization_id)
            ]

        if not records:
            return None

        successes = sum(1 for r in records if r.success)
        return successes / len(records)

    async def get_analytics(self, organization_id: Optional[int] = None) -> Dict[str, Any]:
        """Get aggregate analytics across all task types."""
        async with self._lock:
            records = [
                r for r in self._records.values()
                if organization_id is None or r.organization_id == organization_id
            ]

        total = len(records)
        if total == 0:
            return {
                "total_experiences": 0,
                "total_successes": 0,
                "total_failures": 0,
                "overall_success_rate": 0.0,
                "by_task_type": [],
                "by_feedback_type": {},
            }

        successes = sum(1 for r in records if r.success)
        failures = total - successes

        # Group by task type
        by_type: Dict[str, Dict[str, Any]] = {}
        for record in records:
            tt = record.task_type
            if tt not in by_type:
                by_type[tt] = {
                    "task_type": tt,
                    "total_count": 0,
                    "success_count": 0,
                    "failure_count": 0,
                    "confidence_sum": 0.0,
                    "execution_time_sum": 0.0,
                    "execution_time_count": 0,
                    "feedback_count": 0,
                    "feedback_score_sum": 0.0,
                }
            group = by_type[tt]
            group["total_count"] += 1
            group["confidence_sum"] += record.confidence_score
            if record.success:
                group["success_count"] += 1
            else:
                group["failure_count"] += 1
            if record.execution_time_ms is not None:
                group["execution_time_sum"] += record.execution_time_ms
                group["execution_time_count"] += 1
            if record.has_feedback:
                group["feedback_count"] += 1
                if record.feedback_score is not None:
                    group["feedback_score_sum"] += record.feedback_score

        # Build by_task_type list
        by_task_type = []
        for tt, group in sorted(by_type.items()):
            tc = group["total_count"]
            by_task_type.append({
                "task_type": tt,
                "total_count": tc,
                "success_count": group["success_count"],
                "failure_count": group["failure_count"],
                "success_rate": round(group["success_count"] / tc, 3) if tc > 0 else 0.0,
                "avg_confidence": round(group["confidence_sum"] / tc, 3) if tc > 0 else 0.0,
                "avg_execution_time_ms": (
                    round(group["execution_time_sum"] / group["execution_time_count"], 1)
                    if group["execution_time_count"] > 0 else None
                ),
                "feedback_count": group["feedback_count"],
                "avg_feedback_score": (
                    round(group["feedback_score_sum"] / group["feedback_count"], 3)
                    if group["feedback_count"] > 0 else None
                ),
            })

        # Group by feedback type
        by_feedback: Dict[str, int] = {}
        for record in records:
            if record.has_feedback and record.feedback_type:
                ft = record.feedback_type
                by_feedback[ft] = by_feedback.get(ft, 0) + 1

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
        """Get learning stats for a specific task type."""
        async with self._lock:
            records = [
                r for r in self._records.values()
                if r.task_type == task_type
                and (organization_id is None or r.organization_id == organization_id)
            ]

        total = len(records)
        if total == 0:
            return {
                "task_type": task_type,
                "total_count": 0,
                "success_rate": 0.0,
                "avg_confidence": 0.0,
                "trend": "insufficient_data",
            }

        # Sort by time
        sorted_records = sorted(records, key=lambda r: r.created_at)
        successes = sum(1 for r in records if r.success)
        avg_conf = sum(r.confidence_score for r in records) / total

        # Determine trend by comparing recent half vs older half
        mid = len(sorted_records) // 2
        older = sorted_records[:mid]
        newer = sorted_records[mid:]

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
        """Get total number of experiences with feedback."""
        async with self._lock:
            return sum(
                1 for r in self._records.values()
                if r.has_feedback
                and (organization_id is None or r.organization_id == organization_id)
            )

    async def health_check(self) -> Dict[str, Any]:
        """Health check for the experience store."""
        async with self._lock:
            return {
                "healthy": True,
                "store_type": "inmemory",
                "total_experiences": len(self._records),
                "experiences_with_feedback": sum(
                    1 for r in self._records.values() if r.has_feedback
                ),
            }


# ====== FeedbackService ======


class FeedbackService:
    """Service layer for processing analyst feedback.

    Orchestrates feedback recording and confidence adjustments.
    """

    def __init__(self, store: AbstractExperienceStore) -> None:
        """Initialize with experience store.

        Args:
            store: Experience store instance
        """
        self._store = store
        self._logger = logging.getLogger("ghostforge.learning.feedback")

    async def record_feedback(
        self,
        decision_id: str,
        feedback_type: str,
        score: float,
        notes: Optional[str] = None,
        organization_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Record feedback and return adjustment info."""
        record = await self._store.get_experience_by_decision(
            decision_id, organization_id=organization_id
        )
        if record is None:
            raise ValueError(f"Decision {decision_id} not found in experience store")

        previous_confidence = record.confidence_score

        # Record the feedback
        await self._store.record_feedback(
            decision_id=decision_id,
            feedback_type=feedback_type,
            score=score,
            notes=notes,
            organization_id=organization_id,
        )

        # Compute confidence adjustment based on feedback
        adjustment = 0.0
        if feedback_type == "helpful" and score > 0:
            adjustment = min(0.1, score * 0.05)  # +0.05 per 1.0 positive score
        elif feedback_type == "incorrect":
            adjustment = max(-0.2, -abs(score) * 0.1)  # -0.1 per 1.0 negative
        elif feedback_type == "correction":
            adjustment = max(-0.1, -abs(score) * 0.05)  # -0.05 per 1.0 correction

        adjusted_confidence = max(0.0, min(1.0, previous_confidence + adjustment))

        self._logger.info(
            "Feedback processed",
            extra={
                "decision_id": decision_id,
                "feedback_type": feedback_type,
                "score": score,
                "previous_confidence": previous_confidence,
                "adjusted_confidence": adjusted_confidence,
            },
        )

        return {
            "decision_id": decision_id,
            "feedback_type": feedback_type,
            "score": score,
            "previous_confidence": previous_confidence,
            "adjusted_confidence": adjusted_confidence,
        }
