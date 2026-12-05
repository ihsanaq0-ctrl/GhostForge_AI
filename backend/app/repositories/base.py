"""Base repository class with common CRUD operations."""

import logging
from typing import TypeVar, Generic, List, Optional, Type

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.orm import DeclarativeBase

from app.models.base import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class BaseRepository(Generic[T]):
    """Base repository with common CRUD operations."""

    MAX_PAGE_SIZE = 200

    def __init__(self, session: AsyncSession, model: Type[T]):
        """
        Initialize repository.

        Args:
            session: AsyncSession instance
            model: SQLAlchemy model class
        """
        self.session = session
        self.model = model

    async def create(self, obj_in: dict) -> T:
        """
        Create a new record.

        Args:
            obj_in: Data to create

        Returns:
            Created object
        """
        db_obj = self.model(**obj_in)
        self.session.add(db_obj)
        await self.session.commit()
        await self.session.refresh(db_obj)
        return db_obj

    async def read(self, id: int) -> Optional[T]:
        """
        Read a record by ID.

        Args:
            id: Record ID

        Returns:
            Record or None
        """
        query = select(self.model).where(
            and_(
                self.model.id == id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def read_multi(
        self,
        skip: int = 0,
        limit: int = 100,
        filters: Optional[dict] = None,
    ) -> List[T]:
        """
        Read multiple records with optional filters.

        Args:
            skip: Number of records to skip
            limit: Maximum records to return
            filters: Optional dictionary of filters

        Returns:
            List of records
        """
        query = select(self.model).where(self.model.deleted_at.is_(None))

        if filters:
            for key, value in filters.items():
                if hasattr(self.model, key):
                    query = query.where(getattr(self.model, key) == value)

        limit = min(limit, self.MAX_PAGE_SIZE)
        query = query.offset(skip).limit(limit)
        result = await self.session.execute(query)
        return result.scalars().all()

    async def update(self, id: int, obj_in: dict) -> Optional[T]:
        """
        Update a record.

        Args:
            id: Record ID
            obj_in: Data to update

        Returns:
            Updated object or None
        """
        db_obj = await self.read(id)
        if not db_obj:
            return None

        for key, value in obj_in.items():
            if hasattr(db_obj, key):
                setattr(db_obj, key, value)

        self.session.add(db_obj)
        await self.session.commit()
        await self.session.refresh(db_obj)
        return db_obj

    async def delete(self, id: int) -> bool:
        """
        Soft delete a record.

        Args:
            id: Record ID

        Returns:
            True if deleted, False if not found
        """
        db_obj = await self.read(id)
        if not db_obj:
            return False

        db_obj.soft_delete()
        self.session.add(db_obj)
        await self.session.commit()
        return True

    async def count(self, filters: Optional[dict] = None) -> int:
        """
        Count records.

        Args:
            filters: Optional dictionary of filters

        Returns:
            Count of records
        """
        query = select(func.count()).select_from(self.model).where(
            self.model.deleted_at.is_(None)
        )

        if filters:
            for key, value in filters.items():
                if hasattr(self.model, key):
                    query = query.where(getattr(self.model, key) == value)

        result = await self.session.execute(query)
        return result.scalar() or 0
