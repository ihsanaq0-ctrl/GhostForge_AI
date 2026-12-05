"""Rules of Engagement model — approved targets for security operations.

Each rule authorises specific action classes against a target (IP, CIDR,
or domain) within a time window.  Rules are tenant-scoped and carry a
scope hash for deterministic approval binding.
"""

import hashlib
import json
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class RuleOfEngagement(BaseModel):
    """Approved target that agents are authorized to scan/test."""

    __tablename__ = "rules_of_engagement"

    # ── Organisation tenant ───────────────────────────────────────────
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id"), index=True, nullable=False
    )

    # ── Target specification ──────────────────────────────────────────
    target: Mapped[str] = mapped_column(String(500), nullable=False)
    target_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # 'ip', 'cidr', 'domain'

    # ── Action classes authorised by this rule ────────────────────────
    action_classes: Mapped[List[str]] = mapped_column(
        JSON, nullable=False, default=list
    )  # e.g. ["recon", "scan"]

    # ── Validity window ───────────────────────────────────────────────
    valid_from: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    valid_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # ── Active status ─────────────────────────────────────────────────
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    # ── Provenance ────────────────────────────────────────────────────
    created_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ── Scope hash (for approval binding) ─────────────────────────────
    scope_hash: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True, index=True
    )

    # Timestamps (created_at, updated_at, deleted_at inherited from BaseModel)

    # ── Helpers ───────────────────────────────────────────────────────

    def is_currently_valid(self) -> bool:
        """Check if this rule is active and within its validity window."""
        if not self.is_active or self.is_deleted():
            return False
        now = datetime.now(timezone.utc)
        if self.valid_from:
            vf = self.valid_from if self.valid_from.tzinfo else self.valid_from.replace(tzinfo=timezone.utc)
            if now < vf:
                return False
        if self.valid_until:
            vu = self.valid_until if self.valid_until.tzinfo else self.valid_until.replace(tzinfo=timezone.utc)
            if now > vu:
                return False
        return True

    def covers_action_class(self, action_class: str) -> bool:
        """Check if this rule authorises the given action class."""
        return action_class in (self.action_classes or [])

    def compute_scope_hash(self) -> str:
        """Compute a deterministic scope hash for this RoE."""
        payload = json.dumps(
            {
                "organization_id": self.organization_id,
                "target": self.target,
                "target_type": self.target_type,
                "action_classes": sorted(self.action_classes or []),
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def __repr__(self) -> str:
        return (
            f"<RuleOfEngagement(id={self.id}, org={self.organization_id}, "
            f"target={self.target}, type={self.target_type}, "
            f"actions={self.action_classes}, active={self.is_active})>"
        )
