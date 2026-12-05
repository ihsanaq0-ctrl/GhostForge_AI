"""Approval service for high-risk action governance."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.policy import compute_scope_hash
from app.models import OrganizationMember, OrganizationRole, Role
from app.models.approval import (
    DEFAULT_WORKFLOWS,
    ApprovalActionType,
    ApprovalRequest,
    ApprovalStatus,
)
from app.models.auditlog import AuditLog
from app.models.rules_of_engagement import RuleOfEngagement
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
        # Phase 2 — scope-hash binding
        organization_id: Optional[int] = None,
        tool_name: Optional[str] = None,
        tool_action: Optional[str] = None,
        risk_level: Optional[str] = None,
        roe_id: Optional[int] = None,
        target: Optional[str] = None,
        action_class: Optional[str] = None,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Create a new approval request with the appropriate workflow."""
        try:
            atype = ApprovalActionType(action_type.lower())
        except ValueError:
            return None, f"Invalid action type: {action_type}"

        # Find matching workflow — fail safely (never fall back to 1 unprivileged vote)
        workflow = await self.workflow_repo.get_by_action_type(atype.value)
        if workflow:
            required_votes = max(1, int(workflow.required_votes))
            required_roles = workflow.required_roles.copy() if workflow.required_roles else []
            expire_hours = workflow.auto_expire_hours
        else:
            required_votes = 2
            required_roles = ["Organization Admin", "SOC Lead"]
            expire_hours = 48

        # Validate RoE belongs to the same organization if specified
        if roe_id is not None and organization_id is not None:
            roe_stmt = select(RuleOfEngagement).where(
                and_(
                    RuleOfEngagement.id == roe_id,
                    RuleOfEngagement.organization_id == organization_id,
                    RuleOfEngagement.deleted_at.is_(None),
                )
            )
            roe_obj = (await self.session.execute(roe_stmt)).scalars().first()
            if not roe_obj:
                return None, "Referenced Rule of Engagement not found"

        # Calculate expiry
        expires_at = (datetime.now(timezone.utc) + timedelta(hours=expire_hours)).isoformat()

        # Compute scope hash if Phase 2 fields are provided
        scope_hash_value = None
        if organization_id and target and target_type and action_class:
            scope_hash_value = compute_scope_hash(
                organization_id=organization_id,
                target=target,
                target_type=target_type,
                action_class=action_class,
                tool_name=tool_name,
                tool_action=tool_action,
            )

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
                "organization_id": organization_id,
                # Phase 2 fields
                "scope_hash": scope_hash_value,
                "tool_name": tool_name,
                "tool_action": tool_action,
                "risk_level": risk_level,
                "roe_id": roe_id,
            })

            # Write audit event
            audit = AuditLog(
                user_id=requested_by,
                organization_id=organization_id,
                action="approval.request.create",
                resource_type="approval_request",
                resource_id=request.id,
                new_value=f"action_type={action_type}, scope_hash={scope_hash_value}",
                status="success",
            )
            self.session.add(audit)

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

    async def get_request(
        self, request_id: int, organization_id: Optional[int] = None
    ) -> Optional[ApprovalRequest]:
        """Get approval request with votes, optionally scoped to an organization."""
        return await self.request_repo.get_with_votes(
            request_id, organization_id=organization_id
        )

    async def list_requests(
        self,
        status: Optional[str] = None,
        action_type: Optional[str] = None,
        requested_by: Optional[int] = None,
        organization_id: Optional[int] = None,
        page: int = 1,
        limit: int = 50,
    ) -> Tuple[List[ApprovalRequest], int]:
        """List approval requests with filters."""
        return await self.request_repo.list_requests(
            status=status,
            action_type=action_type,
            requested_by=requested_by,
            organization_id=organization_id,
            page=page,
            limit=limit,
        )

    async def list_pending(
        self, organization_id: Optional[int] = None
    ) -> Tuple[List[ApprovalRequest], int]:
        """Convenience method - list only pending approvals."""
        return await self.request_repo.list_requests(
            status="pending",
            organization_id=organization_id,
            page=1,
            limit=100,
        )

    async def validate_approval_for_execution(
        self,
        approval_id: int,
        scope_hash: str,
        organization_id: int,
    ) -> Tuple[Optional[ApprovalRequest], Optional[str]]:
        """Validate an approval at execution time.

        Called immediately before dispatching a high-risk operation.
        Checks:
        - Caller provides a valid organization_id
        - Approval exists and belongs to org
        - Status is APPROVED
        - scope_hash is present and matches
        - expires_at is valid and has not passed

        Returns:
            (approval, None) on success, (None, error_message) on failure
        """
        if organization_id is None:
            return None, "Organization context required"

        request = await self.request_repo.get_with_votes(
            approval_id, organization_id=organization_id
        )
        if not request:
            return None, "Approval not found"

        if request.status != ApprovalStatus.APPROVED:
            return None, f"Approval is not approved (status: {request.status.value if hasattr(request.status, 'value') else request.status})"

        if not request.scope_hash or not scope_hash or request.scope_hash != scope_hash:
            return None, "Scope hash mismatch — the approved scope does not match the requested execution"

        # Check expiry (fail closed if missing or unparseable)
        if not request.expires_at:
            return None, "Approval expiration is missing"
        try:
            expires = datetime.fromisoformat(request.expires_at)
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) > expires:
                return None, "Approval has expired"
        except (ValueError, TypeError):
            return None, "Approval expiration timestamp is invalid"

        return request, None

    async def get_stats(self, organization_id: Optional[int] = None) -> Dict[str, Any]:
        """Get approval statistics, optionally scoped to an organization."""
        stats = await self.request_repo.get_stats(organization_id=organization_id)

        total_decided = stats.get("approved", 0) + stats.get("denied", 0)
        if total_decided > 0:
            stats["approval_rate"] = round(stats.get("approved", 0) / total_decided * 100, 1)
        else:
            stats["approval_rate"] = None

        # Calculate average decision time from decided_at timestamps
        total_hours = 0.0
        decided_count = 0
        for req in await self.request_repo.list_decided(organization_id=organization_id):
            if req.created_at and req.decided_at:
                try:
                    decided_dt = datetime.fromisoformat(req.decided_at)
                    if decided_dt.tzinfo is None:
                        decided_dt = decided_dt.replace(tzinfo=timezone.utc)
                    created_dt = req.created_at
                    if created_dt.tzinfo is None:
                        created_dt = created_dt.replace(tzinfo=timezone.utc)
                    total_hours += (decided_dt - created_dt).total_seconds() / 3600
                    decided_count += 1
                except (ValueError, TypeError):
                    continue
        stats["avg_decision_hours"] = round(total_hours / decided_count, 2) if decided_count > 0 else 0.0

        return stats

    async def check_expired(self, organization_id: Optional[int] = None) -> int:
        """Check for and expire overdue pending requests."""
        now_dt = datetime.now(timezone.utc)

        # Find expired pending requests
        pending, _ = await self.request_repo.list_requests(
            status="pending", organization_id=organization_id, limit=1000
        )

        expired_count = 0
        for req in pending:
            if not req.expires_at:
                continue
            try:
                exp_dt = datetime.fromisoformat(req.expires_at)
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                if exp_dt < now_dt:
                    req.status = ApprovalStatus.EXPIRED
                    self.session.add(req)
                    expired_count += 1
            except (ValueError, TypeError):
                continue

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
        # Fetch request — scoped to org for non-superusers to prevent cross-tenant voting or existence leaks
        if not is_superuser and org_id is None:
            return None, (
                "Unable to verify your role — organization membership "
                "required to vote on approvals"
            )

        request = await self.request_repo.get_with_votes(
            request_id,
            organization_id=None if is_superuser else org_id,
        )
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

        # Resolve voter's role — superusers bypass role restrictions entirely
        voter_role: Optional[str] = None
        if is_superuser:
            voter_role = "Super Admin"
        elif org_id:
            voter_role = await self._get_user_role_name(voter_id, org_id)

        # Enforce required_roles if the request specifies any.
        # Superusers bypass this check entirely.
        required = request.required_roles or []
        if required and not is_superuser:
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
            await self.vote_repo.create({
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

            # Write audit event for the vote
            audit_org_id = org_id if org_id is not None else request.organization_id
            audit = AuditLog(
                user_id=voter_id,
                organization_id=audit_org_id,
                action=f"approval.vote.{vote}",
                resource_type="approval_request",
                resource_id=request_id,
                new_value=f"vote={vote}, scope_hash={request.scope_hash}",
                status="success",
            )
            self.session.add(audit)

            # Check if threshold reached
            if request.approved_votes >= request.required_votes:
                request.status = ApprovalStatus.APPROVED
                request.decided_at = datetime.now(timezone.utc).isoformat()
                request.decided_by = voter_id
                logger.info(f"Approval request {request_id} APPROVED")
                # Write audit event for decision
                decision_audit = AuditLog(
                    user_id=voter_id,
                    organization_id=audit_org_id,
                    action="approval.decision.approved",
                    resource_type="approval_request",
                    resource_id=request_id,
                    new_value=f"status=approved, scope_hash={request.scope_hash}",
                    status="success",
                )
                self.session.add(decision_audit)
            elif request.denied_votes > 0 and request.denied_votes >= request.required_votes:
                request.status = ApprovalStatus.DENIED
                request.decided_at = datetime.now(timezone.utc).isoformat()
                request.decided_by = voter_id
                logger.info(f"Approval request {request_id} DENIED")
                decision_audit = AuditLog(
                    user_id=voter_id,
                    organization_id=audit_org_id,
                    action="approval.decision.denied",
                    resource_type="approval_request",
                    resource_id=request_id,
                    new_value=f"status=denied, scope_hash={request.scope_hash}",
                    status="success",
                )
                self.session.add(decision_audit)

            self.session.add(request)
            await self.session.commit()

            return await self.request_repo.get_with_votes(request_id), None

        except Exception as e:
            logger.error(f"Failed to cast vote: {str(e)}", exc_info=True)
            return None, str(e)

