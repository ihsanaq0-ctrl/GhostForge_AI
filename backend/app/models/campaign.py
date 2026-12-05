"""Durable Campaign model for red-team operations.

Replaces the fabricated in-memory campaign state that previously
returned hardcoded phases/findings. Every campaign is tenant-scoped,
approval-bound, and RoE-verified.
"""

import enum
from datetime import datetime
from typing import List, Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class CampaignState(str, enum.Enum):
    """Campaign lifecycle states."""

    DRAFT = "draft"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class Campaign(BaseModel):
    """Durable red-team campaign — tenant-scoped with approval binding."""

    __tablename__ = "campaigns"

    # ── Tenant scope ──────────────────────────────────────────────────
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), index=True, nullable=False
    )

    # ── Identity ──────────────────────────────────────────────────────
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── State ─────────────────────────────────────────────────────────
    state: Mapped[str] = mapped_column(
        String(30), nullable=False, default=CampaignState.DRAFT.value, index=True
    )

    # ── Provenance ────────────────────────────────────────────────────
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    # ── Policy binding ────────────────────────────────────────────────
    approval_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("approval_requests.id"), nullable=True
    )
    roe_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("rules_of_engagement.id"), nullable=True
    )

    # ── Target specification ──────────────────────────────────────────
    target: Mapped[str] = mapped_column(String(500), nullable=False)
    target_type: Mapped[str] = mapped_column(String(20), nullable=False)
    action_classes: Mapped[Optional[List[str]]] = mapped_column(
        JSON, nullable=True, default=list
    )

    # ── Lifecycle timestamps ──────────────────────────────────────────
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Results ───────────────────────────────────────────────────────
    result_summary: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True
    )  # Actual outcomes — never fabricated

    # ── Relationships ─────────────────────────────────────────────────
    deployments: Mapped[List["Deployment"]] = relationship(
        "Deployment",
        back_populates="campaign",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Campaign(id={self.id}, org={self.organization_id}, "
            f"name={self.name}, state={self.state})>"
        )


# Avoid circular import — Deployment is defined in deployment.py
from app.models.deployment import Deployment  # noqa: E402
