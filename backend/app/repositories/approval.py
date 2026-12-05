"""Repository for Approval models."""

import logging
from typing import List, Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_, desc, func
from sqlalchemy.orm import joinedload

from app.models.approval import ApprovalRequest, ApprovalVote, ApprovalWorkflow
from app.repositories.base import BaseRepository

logger = logging.getLogger(__name__)


class ApprovalWorkflowRepository(BaseRepository):
    """Repository for ApprovalWorkflow model."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, ApprovalWorkflow)

    async def get_by_action_type(self, action_type: str) -> Optional[ApprovalWorkflow]:
        """Get workflow for a specific action type."""
        stmt = select(self.model).where(
            and_(
                self.model.action_type == action_type,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()


class ApprovalRequestRepository(BaseRepository):
    """Repository for ApprovalRequest model."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, ApprovalRequest)

    async def get_with_votes(
        self, request_id: int, organization_id: Optional[int] = None
    ) -> Optional[ApprovalRequest]:
        """Get approval request with eager-loaded votes, optionally scoped by org."""
        conditions = [
            self.model.id == request_id,
            self.model.deleted_at.is_(None),
        ]
        if organization_id is not None:
            conditions.append(self.model.organization_id == organization_id)

        stmt = select(self.model).where(
            and_(*conditions)
        ).options(
            joinedload(self.model.votes),
        )
        result = await self.session.execute(stmt)
        return result.unique().scalars().first()

    async def list_requests(
        self,
        status: Optional[str] = None,
        action_type: Optional[str] = None,
        requested_by: Optional[int] = None,
        organization_id: Optional[int] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[ApprovalRequest], int]:
        """List approval requests with filtering and pagination."""
        conditions = [self.model.deleted_at.is_(None)]

        if organization_id is not None:
            conditions.append(self.model.organization_id == organization_id)
        if status:
            conditions.append(self.model.status == status)
        if action_type:
            conditions.append(self.model.action_type == action_type)
        if requested_by is not None:
            conditions.append(self.model.requested_by == requested_by)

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
        requests = result.scalars().all()

        return requests, total

    async def list_decided(self, organization_id: Optional[int] = None) -> List[ApprovalRequest]:
        """List requests that have been decided (approved or denied)."""
        conditions = [
            self.model.status.in_(["approved", "denied"]),
            self.model.deleted_at.is_(None),
        ]
        if organization_id is not None:
            conditions.append(self.model.organization_id == organization_id)

        stmt = select(self.model).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalars().all()

    async def get_pending_count(self, organization_id: Optional[int] = None) -> int:
        """Count all pending approvals."""
        conditions = [
            self.model.status == "pending",
            self.model.deleted_at.is_(None),
        ]
        if organization_id is not None:
            conditions.append(self.model.organization_id == organization_id)

        stmt = select(func.count(self.model.id)).where(and_(*conditions))
        result = await self.session.execute(stmt)
        return result.scalar() or 0

    async def get_stats(self, organization_id: Optional[int] = None) -> dict:
        """Get approval statistics, optionally scoped to an organization."""
        base_conditions = [self.model.deleted_at.is_(None)]
        if organization_id is not None:
            base_conditions.append(self.model.organization_id == organization_id)

        # Total by status
        status_stmt = select(self.model.status, func.count(self.model.id)).where(
            and_(*base_conditions)
        ).group_by(self.model.status)
        status_result = {}
        for row in (await self.session.execute(status_stmt)).all():
            key = row[0].value if hasattr(row[0], "value") else str(row[0])
            status_result[key] = row[1]

        # Total by type
        type_stmt = select(self.model.action_type, func.count(self.model.id)).where(
            and_(*base_conditions)
        ).group_by(self.model.action_type)
        type_result = {}
        for row in (await self.session.execute(type_stmt)).all():
            key = row[0].value if hasattr(row[0], "value") else str(row[0])
            type_result[key] = row[1]

        # Total
        total_stmt = select(func.count(self.model.id)).where(and_(*base_conditions))
        total = (await self.session.execute(total_stmt)).scalar() or 0

        return {
            "total": total,
            "pending": status_result.get("pending", 0) if isinstance(status_result.get("pending"), int) else 0,
            "approved": status_result.get("approved", 0) if isinstance(status_result.get("approved"), int) else 0,
            "denied": status_result.get("denied", 0) if isinstance(status_result.get("denied"), int) else 0,
            "expired": status_result.get("expired", 0) if isinstance(status_result.get("expired"), int) else 0,
            "by_type": {str(k): v for k, v in type_result.items() if isinstance(v, int)},
        }


class ApprovalVoteRepository(BaseRepository):
    """Repository for ApprovalVote model."""

    def __init__(self, session: AsyncSession):
        super().__init__(session, ApprovalVote)

    async def find_vote(self, request_id: int, voter_id: int) -> Optional[ApprovalVote]:
        """Check if a user has already voted on a request."""
        stmt = select(self.model).where(
            and_(
                self.model.approval_request_id == request_id,
                self.model.voter_id == voter_id,
                self.model.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def count_votes(self, request_id: int) -> Tuple[int, int]:
        """Count approve and deny votes for a request."""
        # Approve count
        approve_stmt = select(func.count(self.model.id)).where(
            and_(
                self.model.approval_request_id == request_id,
                self.model.vote == "approve",
                self.model.deleted_at.is_(None),
            )
        )
        approve_count = (await self.session.execute(approve_stmt)).scalar() or 0

        # Deny count
        deny_stmt = select(func.count(self.model.id)).where(
            and_(
                self.model.approval_request_id == request_id,
                self.model.vote == "deny",
                self.model.deleted_at.is_(None),
            )
        )
        deny_count = (await self.session.execute(deny_stmt)).scalar() or 0

        return approve_count, deny_count
