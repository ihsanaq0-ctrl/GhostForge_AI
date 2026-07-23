"""Repository for TokenBlacklist model."""

import logging
from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, delete

from app.models import TokenBlacklist
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class TokenBlacklistRepository(BaseRepository):
    """Repository for TokenBlacklist model."""

    def __init__(self, session: AsyncSession):
        """Initialize TokenBlacklistRepository."""
        super().__init__(session, TokenBlacklist)

    async def is_token_blacklisted(self, jti: str) -> bool:
        """Check if a token is blacklisted by its JTI.

        Args:
            jti: The JWT ID of the token

        Returns:
            True if token is blacklisted, False otherwise
        """
        stmt = select(self.model).where(self.model.jti == jti)
        result = await self.session.execute(stmt)
        blacklist_entry = result.scalars().first()
        return blacklist_entry is not None

    async def blacklist_token(
        self,
        jti: str,
        token_type: str,
        user_id: int,
        reason: str,
        expires_at: datetime,
    ) -> TokenBlacklist:
        """Add a token to the blacklist.

        Args:
            jti: The JWT ID to blacklist
            token_type: Type of token (access/refresh)
            user_id: User ID
            reason: Reason for blacklist (logout/password_reset/etc)
            expires_at: When token would have expired

        Returns:
            Created TokenBlacklist entry
        """
        return await self.create({
            "jti": jti,
            "token_type": token_type,
            "user_id": user_id,
            "reason": reason,
            "expires_at": expires_at,
        })

    async def cleanup_expired_blacklist(self, before_date: datetime) -> int:
        """Remove expired entries from blacklist.

        Args:
            before_date: Aware datetime - remove entries with expires_at before this

        Returns:
            Number of rows deleted
        """
        stmt = delete(self.model).where(self.model.expires_at < before_date)
        result = await self.session.execute(stmt)
        await self.session.commit()

        logger.info(
            f"Cleaned up {result.rowcount} expired token blacklist entries",
            extra={"deleted_count": result.rowcount},
        )

        return result.rowcount