"""SQLAlchemy model for orchestration experiences and analyst feedback."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class ExperienceRecord(BaseModel):
    """Stores orchestration outcomes for training and analytics.

    Each record captures one orchestration task's result, with optional
    analyst feedback attached later. Used by:
    - PlanningEngine: adjusts confidence based on historical success rates
    - Feedback API: records analyst feedback on past decisions
    - Analytics API: aggregates per-task-type stats
    - Future RL training pipeline: feeds experiences into PolicyNetwork
    """

    __tablename__ = "experience_records"

    # Tenant isolation
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Identity
    task_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    decision_id: Mapped[str] = mapped_column(
        String(36), nullable=False, unique=True, index=True
    )
    plan_id: Mapped[str] = mapped_column(String(36), nullable=False)

    # Task info
    task_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )
    task_title: Mapped[str] = mapped_column(String(256), nullable=False)

    # Outcome
    success: Mapped[bool] = mapped_column(Boolean, nullable=False)
    confidence_score: Mapped[float] = mapped_column(Float, nullable=False)
    execution_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    findings_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recommendation_count: Mapped[int] = mapped_column(Integer, default=0)

    # Analyst feedback (attached after the fact)
    feedback_type: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True, default=None
    )
    feedback_score: Mapped[Optional[float]] = mapped_column(
        Float, nullable=True, default=None
    )
    analyst_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    has_feedback: Mapped[bool] = mapped_column(Boolean, default=False)

    # Learning state
    improved_since: Mapped[bool] = mapped_column(Boolean, default=False)
    training_included: Mapped[bool] = mapped_column(Boolean, default=False)

    def __repr__(self) -> str:
        return (
            f"<ExperienceRecord(id={self.id}, task_type={self.task_type}, "
            f"decision_id={self.decision_id}, success={self.success}, "
            f"confidence={self.confidence_score}, feedback={self.feedback_type})>"
        )
