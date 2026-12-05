"""Repository for Role and Permission models."""

import logging
from typing import List, Set, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, join

from app.models import Role, Permission, OrganizationMember
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class RoleRepository(BaseRepository):
    """Repository for Role model."""

    def __init__(self, session: AsyncSession):
        """Initialize RoleRepository."""
        super().__init__(session, Role)

    async def get_by_name(self, name: str) -> Optional[Role]:
        """
        Get role by name.

        Args:
            name: Role name

        Returns:
            Role if found, None otherwise
        """
        stmt = select(self.model).where(self.model.name == name)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_permissions(self, role_id: int) -> Set[str]:
        """Get all permission strings (e.g., ``alerts:read``) assigned to a role."""
        from app.models.role import Permission, Role, role_permission_association

        stmt = (
            select(Permission.name)
            .join(
                role_permission_association,
                role_permission_association.c.permission_id == Permission.id,
            )
            .join(Role, Role.id == role_permission_association.c.role_id)
            .where(
                Role.id == role_id,
                Role.deleted_at.is_(None),
                Permission.deleted_at.is_(None),
            )
        )

        result = await self.session.execute(stmt)
        permissions = result.scalars().all()
        return set(permissions) if permissions else set()


class PermissionRepository(BaseRepository):
    """Repository for Permission model."""

    def __init__(self, session: AsyncSession):
        """Initialize PermissionRepository."""
        super().__init__(session, Permission)

    async def get_by_action(self, action: str) -> Optional[Permission]:
        """
        Get permission by action name.

        Args:
            action: Action name (e.g., "alerts:read")

        Returns:
            Permission if found, None otherwise
        """
        stmt = select(self.model).where(self.model.action == action)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_all_actions(self) -> List[str]:
        """
        Get all available actions.

        Returns:
            List of action strings
        """
        stmt = select(self.model.action)
        result = await self.session.execute(stmt)
        return result.scalars().all()
