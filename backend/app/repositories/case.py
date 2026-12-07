"""Repository for Case models."""

import logging
from typing import List, Optional
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.orm import joinedload

from app.models.case import Case, CaseAlert, CaseNote, CaseTimelineEntry, CaseEvidence, CaseStatus, CaseSeverity
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class CaseRepository(BaseRepository):
    """Repository for Case model."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseRepository."""
        super().__init__(session, Case)

    async def get_with_details(self, case_id: int, organization_id: int) -> Optional[Case]:
        """
        Get case with all related data eagerly loaded.

        Args:
            case_id: Case ID
            organization_id: Organization ID for tenant isolation

        Returns:
            Case with joined relationships
        """
        stmt = (
            select(self.model)
            .where(
                self.model.id == case_id,
                self.model.organization_id == organization_id,
            )
            .options(
                joinedload(self.model.alerts),
                joinedload(self.model.notes),
                joinedload(self.model.timeline),
                joinedload(self.model.evidence),
            )
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(stmt)
        return result.unique().scalars().first()

    async def list_cases(
        self,
        organization_id: int,
        status: Optional[CaseStatus] = None,
        severity: Optional[CaseSeverity] = None,
        assigned_to: Optional[int] = None,
        created_by: Optional[int] = None,
        search: Optional[str] = None,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[List[Case], int]:
        """
        List cases with filtering and pagination.

        Args:
            organization_id: Organization ID for tenant isolation
            status: Filter by status
            severity: Filter by severity
            assigned_to: Filter by assignee
            created_by: Filter by creator
            search: Search in title and description
            page: Page number (1-indexed)
            limit: Items per page

        Returns:
            Tuple of (cases, total_count)
        """
        # Build filter conditions
        conditions = [
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        ]

        if status:
            conditions.append(self.model.status == status)
        if severity:
            conditions.append(self.model.severity == severity)
        if assigned_to is not None:
            conditions.append(self.model.assigned_to == assigned_to)
        if created_by is not None:
            conditions.append(self.model.created_by == created_by)
        if search:
            search_pattern = f"%{search}%"
            conditions.append(
                or_(
                    self.model.title.ilike(search_pattern),
                    self.model.description.ilike(search_pattern),
                )
            )

        # Count query
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # List query with pagination
        offset = (page - 1) * limit
        stmt = select(self.model).where(
            and_(*conditions)
        ).options(
            joinedload(self.model.alerts),
            joinedload(self.model.notes),
        ).order_by(
            desc(self.model.created_at)
        ).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        cases = result.unique().scalars().all()

        return cases, total

    async def update_status(
        self,
        case_id: int,
        new_status: CaseStatus,
        organization_id: int,
    ) -> Optional[Case]:
        """
        Update case status.

        Args:
            case_id: Case ID
            new_status: New status

        Returns:
            Updated case with eager-loaded relationships
        """
        case = await self.get_with_details(case_id, organization_id)
        if not case:
            return None

        case.status = new_status
        self.session.add(case)
        await self.session.commit()

        logger.info(
            f"Case {case_id} status updated to {new_status.value}",
            extra={"case_id": case_id, "status": new_status.value},
        )

        return await self.get_with_details(case_id, organization_id)

    async def get_stats(self, organization_id: int) -> dict:
        """
        Get case statistics.

        Args:
            organization_id: Organization ID for tenant isolation

        Returns:
            Dict with count by status and severity
        """
        base = [
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        ]

        # Count by status
        status_stmt = select(
            self.model.status,
            func.count(self.model.id).label("count"),
        ).where(
            *base
        ).group_by(self.model.status)

        status_result = await self.session.execute(status_stmt)
        status_counts = dict(status_result.all())

        # Count by severity
        severity_stmt = select(
            self.model.severity,
            func.count(self.model.id).label("count"),
        ).where(
            *base
        ).group_by(self.model.severity)

        severity_result = await self.session.execute(severity_stmt)
        severity_counts = dict(severity_result.all())

        # Active cases count
        active_conditions = base + [
            self.model.status.in_([CaseStatus.NEW, CaseStatus.INVESTIGATING, CaseStatus.CONTAINED]),
        ]
        active_stmt = select(func.count(self.model.id)).where(and_(*active_conditions))
        active_result = await self.session.execute(active_stmt)
        active_count = active_result.scalar() or 0

        # Total count
        total_stmt = select(func.count(self.model.id)).where(
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        )
        total_result = await self.session.execute(total_stmt)
        total_count = total_result.scalar() or 0

        return {
            "total": total_count,
            "by_status": {k.value if hasattr(k, "value") else str(k): v for k, v in status_counts.items()},
            "by_severity": {k.value if hasattr(k, "value") else str(k): v for k, v in severity_counts.items()},
            "active_cases": active_count,
        }


class CaseAlertRepository(BaseRepository):
    """Repository for CaseAlert junction model."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseAlertRepository."""
        super().__init__(session, CaseAlert)

    async def find_by_case_and_alert(
        self,
        case_id: int,
        alert_id: int,
    ) -> Optional[CaseAlert]:
        """Find a specific case-alert link."""
        stmt = select(self.model).where(
            and_(
                self.model.case_id == case_id,
                self.model.alert_id == alert_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def list_by_case(self, case_id: int) -> List[CaseAlert]:
        """List all alerts linked to a case."""
        stmt = select(self.model).where(
            and_(
                self.model.case_id == case_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().all()


class CaseNoteRepository(BaseRepository):
    """Repository for CaseNote model."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseNoteRepository."""
        super().__init__(session, CaseNote)

    async def list_by_case(self, case_id: int) -> List[CaseNote]:
        """List all notes for a case."""
        stmt = select(self.model).where(
            and_(
                self.model.case_id == case_id,
                self.model.deleted_at.is_(None),
            )
        ).order_by(desc(self.model.created_at))

        result = await self.session.execute(stmt)
        return result.scalars().all()


class CaseTimelineRepository(BaseRepository):
    """Repository for CaseTimelineEntry model."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseTimelineRepository."""
        super().__init__(session, CaseTimelineEntry)

    async def list_by_case(
        self,
        case_id: int,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[List[CaseTimelineEntry], int]:
        """List timeline entries for a case with pagination."""
        conditions = [
            self.model.case_id == case_id,
            self.model.deleted_at.is_(None),
        ]

        # Count
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # List
        offset = (page - 1) * limit
        stmt = select(self.model).where(
            and_(*conditions)
        ).order_by(
            desc(self.model.created_at)
        ).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        entries = result.scalars().all()

        return entries, total


class CaseEvidenceRepository(BaseRepository):
    """Repository for CaseEvidence model."""

    def __init__(self, session: AsyncSession):
        """Initialize CaseEvidenceRepository."""
        super().__init__(session, CaseEvidence)

    async def list_by_case(self, case_id: int) -> List[CaseEvidence]:
        """List all evidence for a case."""
        stmt = select(self.model).where(
            and_(
                self.model.case_id == case_id,
                self.model.deleted_at.is_(None),
            )
        ).order_by(desc(self.model.created_at))

        result = await self.session.execute(stmt)
        return result.scalars().all()
