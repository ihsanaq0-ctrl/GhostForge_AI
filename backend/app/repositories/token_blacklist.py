"""Repository for TokenBlacklist model."""

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.models import TokenBlacklist
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class TokenBlacklistRepository(BaseRepository):
    """Repository for TokenBlacklist model."""

    def __init__(self, session: AsyncSession):
        """Initialize TokenBlacklistRepository."""
        super().__init__(session, TokenBlacklist)

    async def is_token_blacklisted(self, token_hash: str) -> bool:
        """
        Check if a token is blacklisted.

        Args:
            token_hash: Hash of the token

        Returns:
            True if token is blacklisted, False otherwise
        """
        stmt = select(self.model).where(self.model.token_hash == token_hash)
        result = await self.session.execute(stmt)
        blacklist_entry = result.scalars().first()
        return blacklist_entry is not None

    async def blacklist_token(
        self,
        token_hash: str,
        token_type: str,
        user_id: int,
        reason: str,
        expires_at: str,
        revoked_at: str,
    ) -> TokenBlacklist:
        """
        Add a token to the blacklist.

        Args:
            token_hash: Hash of the token
            token_type: Type of token (access/refresh)
            user_id: User ID
            reason: Reason for blacklist (logout/password_reset/etc)
            expires_at: When token would have expired
            revoked_at: When token was revoked

        Returns:
            Created TokenBlacklist entry
        """
        return await self.create({
            "token_hash": token_hash,
            "token_type": token_type,
            "user_id": user_id,
            "reason": reason,
            "expires_at": expires_at,
            "revoked_at": revoked_at,
        })

    async def cleanup_expired_blacklist(self, before_date: str) -> int:
        """
        Remove expired entries from blacklist.

        Args:
            before_date: ISO format date string - remove entries with expires_at before this

        Returns:
            Number of rows deleted
        """
        from sqlalchemy import delete

        stmt = delete(self.model).where(self.model.expires_at < before_date)
        result = await self.session.execute(stmt)
        await self.session.commit()

        logger.info(
            f"Cleaned up {result.rowcount} expired token blacklist entries",
            extra={"deleted_count": result.rowcount},
        )

        return result.rowcount
