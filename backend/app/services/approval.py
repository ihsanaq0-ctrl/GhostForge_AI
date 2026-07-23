"""Approval service for high-risk action governance."""

import logging
from typing import List, Optional, Dict, Any, Tuple
from datetime import datetime, timezone, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy import select, and_

from app.models import Role, OrganizationMember, OrganizationRole
from app.models.approval import (
    ApprovalRequest, ApprovalVote, ApprovalWorkflow,
    ApprovalStatus, ApprovalActionType, DEFAULT_WORKFLOWS,
)
from app.repositories.approval import (
    ApprovalRequestRepository,
    ApprovalVoteRepository,
    ApprovalWorkflowRepository,
)

logger = logging.getLogger(__name__)


class ApprovalService:
    """Service for approval workflow operations."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.request_repo = ApprovalRequestRepository(session)
        self.vote_repo = ApprovalVoteRepository(session)
        self.workflow_repo = ApprovalWorkflowRepository(session)

    async def initialize_workflows(self) -> None:
        """Seed default approval workflows on first run."""
        for wf_data in DEFAULT_WORKFLOWS:
            existing = await self.workflow_repo.get_by_action_type(wf_data["action_type"].value)
            if not existing:
                await self.workflow_repo.create({
                    "name": wf_data["name"],
                    "description": wf_data["description"],
                    "action_type": wf_data["action_type"],
                    "required_votes": wf_data["required_votes"],
                    "required_roles": wf_data["required_roles"],
                    "allow_self_approval": wf_data["allow_self_approval"],
                    "auto_expire_hours": wf_data["auto_expire_hours"],
                    "escalation_role": wf_data["escalation_role"],
                    "escalation_hours": wf_data["escalation_hours"],
                })
                logger.info(f"Seeded approval workflow: {wf_data['name']}")

    async def request_approval(
        self,
        title: str,
        description: str,
        action_type: str,
        requested_by: int,
        target_type: Optional[str] = None,
        target_id: Optional[int] = None,
        context_data: Optional[Dict[str, Any]] = None,
        risk_justification: Optional[str] = None,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Create a new approval request with the appropriate workflow."""
        try:
            atype = ApprovalActionType(action_type.lower())
        except ValueError:
            return None, f"Invalid action type: {action_type}"

        # Find matching workflow
        workflow = await self.workflow_repo.get_by_action_type(atype.value)
        if workflow:
            required_votes = workflow.required_votes
            required_roles = workflow.required_roles.copy() if workflow.required_roles else []
            expire_hours = workflow.auto_expire_hours
        else:
            required_votes = 1
            required_roles = []
            expire_hours = 48

        # Calculate expiry
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=expire_hours)).isoformat()

        try:
            request = await self.request_repo.create({
                "title": title,
                "description": description,
                "action_type": atype,
                "status": ApprovalStatus.PENDING,
                "requested_by": requested_by,
                "workflow_id": workflow.id if workflow else None,
                "target_type": target_type,
                "target_id": target_id,
                "context_data": context_data,
                "risk_justification": risk_justification,
                "required_votes": required_votes,
                "required_roles": required_roles,
                "approved_votes": 0,
                "denied_votes": 0,
                "expires_at": expires_at,
            })

            logger.info(
                f"Approval request created: {request.id} by user {requested_by}",
                extra={"request_id": request.id, "action_type": action_type, "user_id": requested_by},
            )
            return request, None

        except Exception as e:
            logger.error(f"Failed to create approval request: {str(e)}", exc_info=True)
            return None, str(e)

    async def approve_request(
        self,
        request_id: int,
        voter_id: int,
        reason: Optional[str] = None,
        org_id: Optional[int] = None,
        is_superuser: bool = False,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Approve an approval request."""
        return await self._cast_vote(request_id, voter_id, "approve", reason, org_id, is_superuser)

    async def deny_request(
        self,
        request_id: int,
        voter_id: int,
        reason: Optional[str] = None,
        org_id: Optional[int] = None,
        is_superuser: bool = False,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Deny an approval request."""
        return await self._cast_vote(request_id, voter_id, "deny", reason, org_id, is_superuser)

    async def get_request(self, request_id: int) -> Optional[ApprovalRequest]:
        """Get approval request with votes."""
        return await self.request_repo.get_with_votes(request_id)

    async def list_requests(
        self,
        status: Optional[str] = None,
        action_type: Optional[str] = None,
        requested_by: Optional[int] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[ApprovalRequest], int]:
        """List approval requests with filters."""
        return await self.request_repo.list_requests(
            status=status,
            action_type=action_type,
            requested_by=requested_by,
            page=page,
            limit=limit,
        )

    async def list_pending(self) -> Tuple[List[ApprovalRequest], int]:
        """Convenience method - list only pending approvals."""
        return await self.request_repo.list_requests(
            status="pending",
            page=1,
            limit=100,
        )

    async def get_stats(self) -> Dict[str, Any]:
        """Get approval statistics."""
        stats = await self.request_repo.get_stats()

        total_decided = stats.get("approved", 0) + stats.get("denied", 0)
        if total_decided > 0:
            stats["approval_rate"] = round(stats.get("approved", 0) / total_decided * 100, 1)
        else:
            stats["approval_rate"] = None

        stats["avg_decision_hours"] = None  # TODO: Calculate from timestamps

        return stats

    async def check_expired(self) -> int:
        """Check for and expire overdue pending requests."""
        now = datetime.now(timezone.utc).isoformat()

        # Find expired pending requests
        pending, _ = await self.request_repo.list_requests(status="pending", limit=1000)

        expired_count = 0
        for req in pending:
            if req.expires_at and req.expires_at < now:
                req.status = ApprovalStatus.EXPIRED
                self.session.add(req)
                expired_count += 1

        if expired_count > 0:
            await self.session.commit()
            logger.info(f"Expired {expired_count} overdue approval requests")

        return expired_count

    # Private helpers

    async def _get_user_role_name(self, user_id: int, org_id: int) -> Optional[str]:
        """Look up a user's role name via OrganizationMember -> OrganizationRole -> Role.

        Args:
            user_id: The user ID
            org_id: The organization ID

        Returns:
            Role name string, or None if the user has no role in the org.
        """
        stmt = select(Role.name).join(
            OrganizationRole, OrganizationRole.role_id == Role.id
        ).join(
            OrganizationMember, OrganizationMember.role_id == OrganizationRole.id
        ).where(
            and_(
                OrganizationMember.user_id == user_id,
                OrganizationMember.organization_id == org_id,
                OrganizationMember.deleted_at.is_(None),
            )
        )
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def _cast_vote(
        self,
        request_id: int,
        voter_id: int,
        vote: str,
        reason: Optional[str] = None,
        org_id: Optional[int] = None,
        is_superuser: bool = False,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Cast and process a vote on an approval request."""
        # Get request
        request = await self.request_repo.get_with_votes(request_id)
        if not request:
            return None, "Approval request not found"

        if request.status != ApprovalStatus.PENDING:
            return None, f"Request is already {request.status.value}"

        # Check if already voted
        existing = await self.vote_repo.find_vote(request_id, voter_id)
        if existing:
            return None, "You have already voted on this request"

        # Check self-approval
        if voter_id == request.requested_by:
            return None, "You cannot approve or deny your own request"

        # Resolve voter's role — superusers bypass role restrictions
        voter_role: Optional[str] = None
        if is_superuser:
            voter_role = "Super Admin"
        elif org_id:
            voter_role = await self._get_user_role_name(voter_id, org_id)

        # Enforce required_roles if the request specifies any.
        # We fail CLOSED: if we cannot determine the voter's role (no org_id,
        # or the join returns None), the vote is rejected. This prevents a
        # user with no org membership from bypassing role enforcement.
        required = request.required_roles or []
        if required:
            if voter_role is None:
                return None, (
                    "Unable to verify your role — organization membership "
                    "required to vote on approvals"
                )
            if voter_role not in required:
                logger.warning(
                    f"Vote rejected: user {voter_id} has role '{voter_role}' "
                    f"but required roles are {required}"
                )
                return None, (
                    f"Access denied: your role '{voter_role}' is not authorized "
                    f"for this approval. Required roles: {', '.join(required)}"
                )

        try:
            vote_entry = await self.vote_repo.create({
                "approval_request_id": request_id,
                "voter_id": voter_id,
                "vote": vote,
                "reason": reason,
                "voter_role": voter_role or "Unknown",
            })

            # Update counts
            if vote == "approve":
                request.approved_votes += 1
            else:
                request.denied_votes += 1

            # Check if threshold reached
            if request.approved_votes >= request.required_votes:
                request.status = ApprovalStatus.APPROVED
                request.decided_at = datetime.now(timezone.utc).isoformat()
                request.decided_by = voter_id
                logger.info(f"Approval request {request_id} APPROVED")
            elif request.denied_votes > 0 and request.denied_votes >= request.required_votes:
                request.status = ApprovalStatus.DENIED
                request.decided_at = datetime.now(timezone.utc).isoformat()
                request.decided_by = voter_id
                logger.info(f"Approval request {request_id} DENIED")

            self.session.add(request)
            await self.session.commit()

            return await self.request_repo.get_with_votes(request_id), None

        except Exception as e:
            logger.error(f"Failed to cast vote: {str(e)}", exc_info=True)
            return None, str(e)
