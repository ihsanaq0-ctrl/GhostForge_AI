"""SQLAlchemy model for RL agent experiences and analyst feedback."""

from typing import Optional

from sqlalchemy import DateTime, Float, Integer, String, Text, Boolean, LargeBinary, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class RlExperience(BaseModel):
    """Stores RL agent state-action-reward experiences for policy training.

    Each record captures one agent execution's state vector, the action taken,
    and the resulting outcome. Analyst feedback is attached later via decision_id.

    Used by:
    - LearningBaseAgent._store_experience() — after each action execution
    - LearningBaseAgent.receive_analyst_feedback() — when analyst provides feedback
    - training_pipeline.py — to load training batches
    """

    __tablename__ = "rl_experiences"

    # Identity
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    decision_id: Mapped[str] = mapped_column(
        String(36), nullable=False, unique=True, index=True
    )

    # State & action
    state_vector: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    action_id: Mapped[int] = mapped_column(Integer, nullable=False)
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)
    action_rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    action_risk_level: Mapped[str] = mapped_column(String(20), default="low")

    # Outcome
    reward: Mapped[float] = mapped_column(Float, default=0.0)
    execution_status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    execution_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Next state (set when next experience in sequence is available)
    next_state_vector: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)

    # Analyst feedback (attached after the fact via receive_analyst_feedback)
    feedback_was_helpful: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    feedback_was_incorrect: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    feedback_correction: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    feedback_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    has_feedback: Mapped[bool] = mapped_column(Boolean, default=False)

    # Training state
    policy_version: Mapped[int] = mapped_column(Integer, default=1)
    training_included: Mapped[bool] = mapped_column(Boolean, default=False)

    def __repr__(self) -> str:
        return (
            f"<RlExperience(id={self.id}, agent_id={self.agent_id}, "
            f"action_type={self.action_type}, reward={self.reward}, "
            f"has_feedback={self.has_feedback})>"
        )
