"""Repository for Alert models."""

import logging
import hashlib
from typing import List, Optional
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.orm import joinedload

from app.models.alert import Alert, AlertNote, AlertMitreMapping, AlertSeverity, AlertStatus
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class AlertRepository(BaseRepository):
    """Repository for Alert model."""

    def __init__(self, session: AsyncSession):
        """Initialize AlertRepository."""
        super().__init__(session, Alert)

    async def get_by_hash(self, alert_hash: str, organization_id: int) -> Optional[Alert]:
        """
        Get alert by hash (for deduplication).

        Args:
            alert_hash: Alert hash (SHA256)
            organization_id: Organization ID for tenant isolation

        Returns:
            Alert if found, None otherwise
        """
        stmt = select(self.model).where(
            self.model.alert_hash == alert_hash,
            self.model.organization_id == organization_id,
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_with_details(self, alert_id: int, organization_id: int) -> Optional[Alert]:
        """
        Get alert with all related data (notes, MITRE mappings).

        Args:
            alert_id: Alert ID
            organization_id: Organization ID for tenant isolation

        Returns:
            Alert with joined relationships
        """
        stmt = (
            select(self.model)
            .where(
                self.model.id == alert_id,
                self.model.organization_id == organization_id,
            )
            .options(
                joinedload(self.model.notes),
                joinedload(self.model.mitre_mappings),
            )
            .execution_options(populate_existing=True)
        )

        result = await self.session.execute(stmt)
        return result.unique().scalars().first()

    async def list_alerts(
        self,
        organization_id: int,
        severity: Optional[AlertSeverity] = None,
        source: Optional[str] = None,
        status: Optional[AlertStatus] = None,
        assigned_to: Optional[int] = None,
        is_false_positive: Optional[bool] = None,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[List[Alert], int]:
        """
        List alerts with filtering and pagination.

        Args:
            organization_id: Organization ID for tenant isolation
            severity: Filter by severity
            source: Filter by source
            status: Filter by status
            assigned_to: Filter by assignee
            is_false_positive: Filter by FP status
            page: Page number (1-indexed)
            limit: Items per page

        Returns:
            Tuple of (alerts, total_count)
        """
        # Build filter conditions
        conditions = [self.model.deleted_at.is_(None), self.model.organization_id == organization_id]

        if severity:
            conditions.append(self.model.severity == severity)
        if source:
            conditions.append(self.model.source == source)
        if status:
            conditions.append(self.model.status == status)
        if assigned_to is not None:
            conditions.append(self.model.assigned_to == assigned_to)
        if is_false_positive is not None:
            conditions.append(self.model.is_false_positive == is_false_positive)

        # Count query
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # List query with pagination
        offset = (page - 1) * limit
        stmt = select(self.model).where(
            and_(*conditions)
        ).order_by(
            desc(self.model.created_at)
        ).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        alerts = result.scalars().all()

        return alerts, total

    async def search_alerts(
        self,
        query: str,
        organization_id: int,
        severity: Optional[AlertSeverity] = None,
        page: int = 1,
        limit: int = 50,
    ) -> tuple[List[Alert], int]:
        """
        Search alerts by title/description.

        Args:
            query: Search query string
            organization_id: Organization ID for tenant isolation
            severity: Optional severity filter
            page: Page number
            limit: Items per page

        Returns:
            Tuple of (alerts, total_count)
        """
        conditions = [self.model.deleted_at.is_(None), self.model.organization_id == organization_id]

        # Search in title and description
        search_pattern = f"%{query}%"
        conditions.append(
            or_(
                self.model.title.ilike(search_pattern),
                self.model.description.ilike(search_pattern),
            )
        )

        if severity:
            conditions.append(self.model.severity == severity)

        # Count
        count_stmt = select(func.count(self.model.id)).where(and_(*conditions))
        count_result = await self.session.execute(count_stmt)
        total = count_result.scalar() or 0

        # Search
        offset = (page - 1) * limit
        stmt = select(self.model).where(
            and_(*conditions)
        ).order_by(
            desc(self.model.created_at)
        ).offset(offset).limit(limit)

        result = await self.session.execute(stmt)
        alerts = result.scalars().all()

        return alerts, total

    async def update_status(
        self,
        alert_id: int,
        new_status: AlertStatus,
    ) -> Optional[Alert]:
        """
        Update alert status.

        Args:
            alert_id: Alert ID
            new_status: New status

        Returns:
            Updated alert with eager-loaded relationships
        """
        alert = await self.read(alert_id)
        if not alert:
            return None

        alert.status = new_status
        self.session.add(alert)
        await self.session.commit()

        logger.info(
            f"Alert {alert_id} status updated to {new_status.value}",
            extra={"alert_id": alert_id, "status": new_status.value},
        )

        return await self.get_with_details(alert_id, alert.organization_id)

    async def mark_false_positive(
        self,
        alert_id: int,
        reason: str,
        feedback: Optional[str] = None,
    ) -> Optional[Alert]:
        """
        Mark alert as false positive.

        Args:
            alert_id: Alert ID
            reason: FP reason
            feedback: Optional feedback for ML training

        Returns:
            Updated alert with eager-loaded relationships
        """
        alert = await self.read(alert_id)
        if not alert:
            return None

        alert.is_false_positive = True
        alert.fp_reason = reason
        alert.fp_feedback = feedback
        alert.status = AlertStatus.DISMISSED

        self.session.add(alert)
        await self.session.commit()

        logger.info(
            f"Alert {alert_id} marked as false positive",
            extra={"alert_id": alert_id, "reason": reason},
        )

        return await self.get_with_details(alert_id, alert.organization_id)

    async def get_stats(self, organization_id: int) -> dict:
        """
        Get alert statistics.

        Args:
            organization_id: Organization ID for tenant isolation

        Returns:
            Dict with count by severity and status
        """
        base_conditions = [
            self.model.deleted_at.is_(None),
            self.model.organization_id == organization_id,
        ]

        # Count by severity
        severity_stmt = select(
            self.model.severity,
            func.count(self.model.id).label("count"),
        ).where(
            *base_conditions
        ).group_by(self.model.severity)

        severity_result = await self.session.execute(severity_stmt)
        severity_counts = {}
        for row in severity_result.all():
            # Enum keys (AlertSeverity, AlertStatus) must be converted to strings
            # for Pydantic v2 validation to accept them as dict keys.
            key = row[0].value if hasattr(row[0], "value") else str(row[0])
            severity_counts[key] = row[1]

        # Count by status
        status_stmt = select(
            self.model.status,
            func.count(self.model.id).label("count"),
        ).where(
            *base_conditions
        ).group_by(self.model.status)

        status_result = await self.session.execute(status_stmt)
        status_counts = {}
        for row in status_result.all():
            key = row[0].value if hasattr(row[0], "value") else str(row[0])
            status_counts[key] = row[1]

        return {
            "by_severity": severity_counts,
            "by_status": status_counts,
            "total": sum(severity_counts.values()),
        }


class AlertNoteRepository(BaseRepository):
    """Repository for AlertNote model."""

    def __init__(self, session: AsyncSession):
        """Initialize AlertNoteRepository."""
        super().__init__(session, AlertNote)

    async def get_alert_notes(self, alert_id: int, organization_id: int) -> List[AlertNote]:
        """
        Get all notes for an alert.

        Args:
            alert_id: Alert ID
            organization_id: Organization ID for tenant isolation

        Returns:
            List of notes
        """
        stmt = select(self.model).where(
            self.model.alert_id == alert_id,
            self.model.organization_id == organization_id,
        ).order_by(desc(self.model.created_at))

        result = await self.session.execute(stmt)
        return result.scalars().all()


class AlertMitreMappingRepository(BaseRepository):
    """Repository for AlertMitreMapping model."""

    def __init__(self, session: AsyncSession):
        """Initialize AlertMitreMappingRepository."""
        super().__init__(session, AlertMitreMapping)

    async def get_alert_mappings(self, alert_id: int, organization_id: int) -> List[AlertMitreMapping]:
        """
        Get all MITRE mappings for an alert.

        Args:
            alert_id: Alert ID
            organization_id: Organization ID for tenant isolation

        Returns:
            List of MITRE mappings
        """
        stmt = select(self.model).where(
            self.model.alert_id == alert_id,
            self.model.organization_id == organization_id,
        ).order_by(self.model.tactic)

        result = await self.session.execute(stmt)
        return result.scalars().all()


# Helper function for alert deduplication
def calculate_alert_hash(source: str, source_id: str, event_timestamp: str) -> str:
    """
    Calculate alert hash for deduplication.

    Args:
        source: Alert source
        source_id: Alert ID from source
        event_timestamp: Event timestamp

    Returns:
        SHA256 hash
    """
    key = f"{source}:{source_id}:{event_timestamp}"
    return hashlib.sha256(key.encode()).hexdigest()
