"""Organization repository."""

import logging
from typing import Optional, List

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Organization, OrganizationMember
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class OrganizationRepository(BaseRepository[Organization]):
    """Repository for Organization model."""

    def __init__(self, session: AsyncSession):
        """Initialize OrganizationRepository."""
        super().__init__(session, Organization)

    async def get_by_slug(self, slug: str) -> Optional[Organization]:
        """
        Get organization by slug.

        Args:
            slug: Organization slug

        Returns:
            Organization or None
        """
        query = select(Organization).where(
            and_(
                Organization.slug == slug,
                Organization.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def get_by_user(self, user_id: int) -> List[Organization]:
        """Get all active organizations that a user belongs to."""
        query = (
            select(Organization)
            .join(
                OrganizationMember,
                OrganizationMember.organization_id == Organization.id,
            )
            .where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.deleted_at.is_(None),
                    Organization.deleted_at.is_(None),
                )
            )
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())


class OrganizationMemberRepository(BaseRepository[OrganizationMember]):
    """Repository for OrganizationMember model."""

    def __init__(self, session: AsyncSession):
        """Initialize OrganizationMemberRepository."""
        super().__init__(session, OrganizationMember)

    async def get_by_user_and_org(
        self,
        user_id: int,
        org_id: int,
    ) -> Optional[OrganizationMember]:
        """
        Get organization membership by user and org.

        Args:
            user_id: User ID
            org_id: Organization ID

        Returns:
            OrganizationMember or None
        """
        query = select(OrganizationMember).where(
            and_(
                OrganizationMember.user_id == user_id,
                OrganizationMember.organization_id == org_id,
                OrganizationMember.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().first()

    async def get_org_members(self, org_id: int) -> List[OrganizationMember]:
        """
        Get all members of an organization.

        Args:
            org_id: Organization ID

        Returns:
            List of organization members
        """
        query = select(OrganizationMember).where(
            and_(
                OrganizationMember.organization_id == org_id,
                OrganizationMember.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(query)
        return result.scalars().all()
