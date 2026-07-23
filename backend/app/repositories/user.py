"""User repository."""

import logging
from typing import Optional

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class UserRepository(BaseRepository[User]):
    """Repository for User model."""

    def __init__(self, session: AsyncSession):
        """Initialize UserRepository."""
        super().__init__(session, User)

    async def get_by_email(self, email: str) -> Optional[User]:
        """
        Get user by email.

        Args:
            email: User email

        Returns:
            User or None
        """
        query = select(User).where(
            and_(
                User.email == email,
                User.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def get_by_username(self, username: str) -> Optional[User]:
        """
        Get user by username.

        Args:
            username: Username

        Returns:
            User or None
        """
        query = select(User).where(
            and_(
                User.username == username,
                User.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def get_active(self, user_id: int) -> Optional[User]:
        """
        Get active user by ID.

        Args:
            user_id: User ID

        Returns:
            User or None if not found or inactive
        """
        query = select(User).where(
            and_(
                User.id == user_id,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def get_by_reset_token(self, token_hash: str) -> Optional[User]:
        """Get a user by their hashed password reset token."""
        query = select(User).where(
            and_(
                User.password_reset_token == token_hash,
                User.is_active.is_(True),
                User.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()
