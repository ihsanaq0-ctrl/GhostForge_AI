"""Token blacklist model for logout functionality."""

from typing import Optional
from datetime import datetime

from sqlalchemy import String, Index, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.models.base import BaseModel


class TokenBlacklist(BaseModel):
    """Blacklisted tokens (revoked/logged out)."""

    __tablename__ = "token_blacklist"

    # Token info
    jti: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    token_type: Mapped[str] = mapped_column(String(50), nullable=False)  # "access" or "refresh"

    # User info
    user_id: Mapped[int] = mapped_column(index=True, nullable=False)

    # Revocation reason
    reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # "logout", "password_reset", etc.

    # Expiration info
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)

    # Revocation timestamp
    revoked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True, server_default=func.now())

    # Indexes
    __table_args__ = (
        Index("idx_token_blacklist_user", "user_id", "revoked_at"),
        Index("idx_token_blacklist_expires", "expires_at"),
    )

    def __repr__(self) -> str:
        return f"<TokenBlacklist(id={self.id}, user_id={self.user_id}, reason={self.reason})>"
