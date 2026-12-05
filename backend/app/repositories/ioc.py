"""Repository for IOC models."""

import logging
from typing import List, Optional, Tuple
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func, not_
from sqlalchemy.orm import joinedload

from app.models.ioc import IOC, IOCRelationship, ThreatFeed, IOCType, IOCStatus, IOCSource
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class IOCRepository(BaseRepository):
    """Repository for IOC model."""

    def __init__(self, session: AsyncSession):
        """Initialize IOCRepository."""
        super().__init__(session, IOC)

    async def get_by_hash(self, ioc_hash: str, organization_id: int) -> Optional[IOC]:
        """Get IOC by dedup hash."""
        stmt = select(self.model).where(
            self.model.ioc_hash == ioc_hash,
            self.model.organization_id == organization_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_by_value(self, ioc_value: str, organization_id: int) -> Optional[IOC]:
        """Get IOC by raw value."""
        stmt = select(self.model).where(
            and_(
                self.model.ioc_value == ioc_value,
                self.model.deleted_at.is_(None),
                self.model.organization_id == organization_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_with_relationships(self, ioc_id: int, organization_id: int) -> Optional[IOC]:
        """Get IOC with eager-loaded relationships."""
        stmt = select(self.model).where(
            self.model.id == ioc_id,
            self.model.organization_id == organization_id,
        ).options(
            joinedload(self.model.relationships),
        ).execution_options(populate_existing=True)
        result = await self.session.execute(stmt)
        return result.unique().scalars().first()

    async def list_iocs(
        self,
        organization_id: int,
        ioc_type: Optional[IOCType] = None,
        severity: Optional[str] = None,
        status: Optional[IOCStatus] = None,
        tlp_level: Optional[str] = None,
        threat_actor: Optional[str] = None,
        malware_family: Optional[str] = None,
        source: Optional[IOCSource] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[IOC], int]:
        """List IOCs with filtering and pagination."""
        conditions = [self.model.deleted_at.is_(None), self.model.organization_id == organization_id]

        if ioc_type:
            conditions.append(self.model.ioc_type == ioc_type)
        if severity:
            conditions.append(self.model.severity == severity)
        if status:
            conditions.append(self.model.status == status)
        if tlp_level:
            conditions.append(self.model.tlp_level == tlp_level)
        if threat_actor:
            conditions.append(self.model.threat_actor.ilike(f"%{threat_actor}%"))
        if malware_family:
            conditions.append(self.model.malware_family.ilike(f"%{malware_family}%"))
        if source:
            conditions.append(self.model.source == source)
        if search:
            pattern = f"%{search}%"
            conditions.append(
                or_(
                    self.model.ioc_value.ilike(pattern),
                    self.model.description.ilike(pattern),
                    self.model.threat_actor.ilike(pattern),
                    self.model.malware_family.ilike(pattern),
                )
            )

        # Count
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # List
        offset = (page - 1) * limit
        stmt = select(self.model).where(
            and_(*conditions)
        ).order_by(
            desc(self.model.confidence),
            desc(self.model.created_at),
        ).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        iocs = result.scalars().all()

        return iocs, total

    async def get_stats(self, organization_id: int) -> dict:
        """Get IOC statistics."""
        base = [
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        ]

        # By type
        type_stmt = select(self.model.ioc_type, func.count(self.model.id)).where(
            *base
        ).group_by(self.model.ioc_type)
        type_result = dict((await self.session.execute(type_stmt)).all())

        # By severity
        sev_stmt = select(self.model.severity, func.count(self.model.id)).where(
            *base
        ).group_by(self.model.severity)
        sev_result = dict((await self.session.execute(sev_stmt)).all())

        # By status
        stat_stmt = select(self.model.status, func.count(self.model.id)).where(
            *base
        ).group_by(self.model.status)
        stat_result = dict((await self.session.execute(stat_stmt)).all())

        # By TLP
        tlp_stmt = select(self.model.tlp_level, func.count(self.model.id)).where(
            *base
        ).group_by(self.model.tlp_level)
        tlp_result = dict((await self.session.execute(tlp_stmt)).all())

        # Total
        total_stmt = select(func.count(self.model.id)).where(
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        )
        total = (await self.session.execute(total_stmt)).scalar() or 0

        return {
            "total": total,
            "by_type": {k.value if hasattr(k, "value") else str(k): v for k, v in type_result.items()},
            "by_severity": {k.value if hasattr(k, "value") else str(k): v for k, v in sev_result.items()},
            "by_status": {k.value if hasattr(k, "value") else str(k): v for k, v in stat_result.items()},
            "by_tlp": {k.value if hasattr(k, "value") else str(k): v for k, v in tlp_result.items()},
        }

    async def search_by_value(self, query: str, organization_id: int, limit: int = 20) -> List[IOC]:
        """Quick lookup by IOC value (exact or prefix)."""
        stmt = select(self.model).where(
            self.model.ioc_value.ilike(f"%{query}%"),
            self.model.organization_id == organization_id,
        ).order_by(
            desc(self.model.confidence)
        ).limit(limit)
        result = await self.session.execute(stmt)
        return result.scalars().all()


class IOCRelationshipRepository(BaseRepository):
    """Repository for IOCRelationship model."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, IOCRelationship)

    async def find_relationship(
        self, source_id: int, target_id: int
    ) -> Optional[IOCRelationship]:
        """Find a specific relationship between two IOCs."""
        stmt = select(self.model).where(
            and_(
                self.model.source_ioc_id == source_id,
                self.model.target_ioc_id == target_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_relationships_for_ioc(self, ioc_id: int) -> List[IOCRelationship]:
        """Get all relationships where IOC is the source."""
        stmt = select(self.model).where(
            and_(
                self.model.source_ioc_id == ioc_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_correlated_iocs(
        self,
        ioc_id: int,
        organization_id: Optional[int] = None,
        relationship_types: Optional[List[str]] = None,
        min_confidence: float = 0.3,
    ) -> List[Tuple[IOCRelationship, IOC]]:
        """Get correlated IOCs with their relationship info, scoped to org."""
        conditions = [
            self.model.source_ioc_id == ioc_id,
            self.model.deleted_at.is_(None),
            self.model.confidence >= min_confidence,
        ]
        if organization_id is not None:
            conditions.append(IOC.organization_id == organization_id)
        if relationship_types:
            conditions.append(self.model.relationship_type.in_(relationship_types))

        stmt = select(self.model, IOC).join(
            IOC, IOC.id == self.model.target_ioc_id
        ).where(
            and_(*conditions)
        )

        result = await self.session.execute(stmt)
        return result.all()


class ThreatFeedRepository(BaseRepository):
    """Repository for ThreatFeed model."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, ThreatFeed)

    async def list_active_feeds(self, organization_id: int) -> List[ThreatFeed]:
        """List all active threat feeds."""
        stmt = select(self.model).where(
            and_(
                self.model.is_active == True,
                self.model.deleted_at.is_(None),
                self.model.organization_id == organization_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_active_feed_count(self, organization_id: int) -> int:
        """Count active threat feeds."""
        stmt = select(func.count(self.model.id)).where(
            and_(
                self.model.is_active == True,
                self.model.deleted_at.is_(None),
                self.model.organization_id == organization_id,
            )
        )
        result = await self.session.execute(stmt)
        return result.scalar() or 0
