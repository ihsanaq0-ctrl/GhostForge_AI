"""Audit Log model for compliance and security tracking."""

from typing import Optional

from sqlalchemy import String, Index, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class AuditLog(BaseModel):
    """Audit log for tracking all important actions."""

    __tablename__ = "audit_logs"

    # User who performed the action
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=True)

    # Action details
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    resource_id: Mapped[Optional[int]] = mapped_column(index=True, nullable=True)

    # Change tracking
    old_value: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    new_value: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)

    # Status and result
    status: Mapped[str] = mapped_column(String(50), default="success", nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Request context
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="audit_logs")

    # Indexes
    __table_args__ = (
        Index("idx_audit_log_action_timestamp", "action", "created_at"),
        Index("idx_audit_log_organization", "organization_id"),
        Index("idx_audit_log_resource_type", "resource_type", "resource_id"),
        Index("idx_audit_log_user_organization", "user_id", "organization_id"),
    )

    def __repr__(self) -> str:
        return f"<AuditLog(id={self.id}, action={self.action}, user_id={self.user_id})>"
