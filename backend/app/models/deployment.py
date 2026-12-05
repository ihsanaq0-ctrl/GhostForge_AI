"""Durable Deployment model for C2 infrastructure tracking.

Every C2 deployment is tenant-scoped, approval-bound, and carries
real state from the executor — never fabricated.
"""

import enum
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class DeploymentState(str, enum.Enum):
    """Deployment lifecycle states."""

    PENDING = "pending"
    DEPLOYING = "deploying"
    ACTIVE = "active"
    TEARING_DOWN = "tearing_down"
    TORN_DOWN = "torn_down"
    FAILED = "failed"


class Deployment(BaseModel):
    """Durable C2/infrastructure deployment — tenant-scoped with approval binding."""

    __tablename__ = "deployments"

    # ── Tenant scope ──────────────────────────────────────────────────
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), index=True, nullable=False
    )

    # ── Campaign reference (optional for standalone deployments) ──────
    campaign_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("campaigns.id"), nullable=True, index=True
    )

    # ── Deployment type ───────────────────────────────────────────────
    deployment_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # "c2_listener", "beacon", "implant", etc.

    # ── State ─────────────────────────────────────────────────────────
    state: Mapped[str] = mapped_column(
        String(30), nullable=False, default=DeploymentState.PENDING.value, index=True
    )

    # ── Provenance ────────────────────────────────────────────────────
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    # ── Policy binding ────────────────────────────────────────────────
    approval_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("approval_requests.id"), nullable=True
    )

    # ── Configuration (sanitised — no raw secrets) ────────────────────
    config: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True
    )

    # ── Target ────────────────────────────────────────────────────────
    target: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # ── Lifecycle timestamps ──────────────────────────────────────────
    started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    stopped_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Result (actual executor output — never fabricated) ────────────
    result: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True
    )

    # ── Relationships ─────────────────────────────────────────────────
    campaign: Mapped[Optional["Campaign"]] = relationship(
        "Campaign", back_populates="deployments"
    )

    def __repr__(self) -> str:
        return (
            f"<Deployment(id={self.id}, org={self.organization_id}, "
            f"type={self.deployment_type}, state={self.state})>"
        )
