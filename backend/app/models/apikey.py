"""API Key model for programmatic access."""

from typing import Optional

from sqlalchemy import String, Index, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class APIKey(BaseModel):
    """API Key for programmatic access to the platform."""

    __tablename__ = "api_keys"

    # Identity
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    key_prefix: Mapped[str] = mapped_column(String(10), nullable=False, index=True)

    # User relationship
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)

    # Scope and permissions
    scopes: Mapped[str] = mapped_column(String(1000), nullable=False)  # CSV list

    # Access control
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False, index=True)
    expires_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)

    # Usage tracking
    last_used_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_used_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="api_keys")

    # Indexes
    __table_args__ = (
        Index("idx_api_key_user_active", "user_id", "is_active"),
        Index("idx_api_key_prefix", "key_prefix"),
    )

    def __repr__(self) -> str:
        return f"<APIKey(id={self.id}, user_id={self.user_id}, prefix={self.key_prefix})>"
