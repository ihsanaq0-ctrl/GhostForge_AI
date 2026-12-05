"""Approval workflow API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.approval import (
    ApprovalRequestCreate,
    ApprovalVoteRequest,
    ApprovalDetailResponse,
    ApprovalListPaginatedResponse,
    ApprovalListResponse,
    ApprovalVoteResponse,
    ApprovalStatsResponse,
)
from app.services.approval import ApprovalService
from app.dependencies import get_db, get_auth_context
from app.dependencies.auth import AuthContext, resolve_org_scope

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/approvals", tags=["approvals"])


@router.post("/request", response_model=ApprovalDetailResponse, status_code=status.HTTP_201_CREATED)
async def request_approval(
    request: ApprovalRequestCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalDetailResponse:
    """Request approval for a high-risk action — tagged with caller's org."""
    org_id = resolve_org_scope(ctx, require_org=True)
    try:
        service = ApprovalService(db)
        await service.initialize_workflows()

        approval, error = await service.request_approval(
            title=request.title,
            description=request.description,
            action_type=request.action_type,
            requested_by=ctx.user_id,
            target_type=request.target_type,
            target_id=request.target_id,
            context_data=request.context_data,
            risk_justification=request.risk_justification,
            organization_id=org_id,
            tool_name=request.tool_name,
            tool_action=request.tool_action,
            risk_level=request.risk_level,
            roe_id=request.roe_id,
            target=request.target,
            action_class=request.action_class,
        )

        if error:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)

        # Re-fetch with eager-loaded votes
        approval = await service.get_request(approval.id, organization_id=org_id)
        return ApprovalDetailResponse.model_validate(approval)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create approval request: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to create approval request") from e


@router.get("", response_model=ApprovalListPaginatedResponse)
async def list_approvals(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    action_type: Optional[str] = Query(None, description="Filter by action type"),
    requested_by: Optional[int] = Query(None, description="Filter by requestor"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(50, ge=1, le=100, description="Items per page"),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalListPaginatedResponse:
    """List approval requests with filtering — scoped to caller's organization."""
    org_id = resolve_org_scope(ctx, require_org=False)
    try:
        service = ApprovalService(db)
        requests, total = await service.list_requests(
            status=status_filter,
            action_type=action_type,
            requested_by=requested_by,
            organization_id=org_id,
            page=page,
            limit=limit,
        )

        approval_list = [
            ApprovalListResponse(
                id=r.id, title=r.title,
                action_type=r.action_type.value if hasattr(r.action_type, "value") else str(r.action_type),
                status=r.status.value if hasattr(r.status, "value") else str(r.status),
                requested_by=r.requested_by,
                required_votes=r.required_votes,
                approved_votes=r.approved_votes,
                denied_votes=r.denied_votes,
                expires_at=r.expires_at,
                created_at=r.created_at.isoformat() if hasattr(r.created_at, "isoformat") else str(r.created_at),
            )
            for r in requests
        ]

        pages = (total + limit - 1) // limit
        return ApprovalListPaginatedResponse(
            approvals=approval_list, total=total, page=page, limit=limit, pages=pages
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to list approvals: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to list approvals") from e


@router.get("/summary", response_model=ApprovalStatsResponse)
async def get_approval_stats(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalStatsResponse:
    """Get approval workflow statistics scoped to caller's organization."""
    org_id = resolve_org_scope(ctx, require_org=False)
    try:
        service = ApprovalService(db)
        stats = await service.get_stats(organization_id=org_id)
        return ApprovalStatsResponse(**stats)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get approval stats: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve statistics") from e


@router.get("/{request_id:int}", response_model=ApprovalDetailResponse)
async def get_approval_status(
    request_id: int,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalDetailResponse:
    """Get approval request details including votes."""
    org_id = resolve_org_scope(ctx, require_org=False)
    try:
        service = ApprovalService(db)
        approval = await service.get_request(request_id, organization_id=org_id)

        if not approval:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")

        return ApprovalDetailResponse.model_validate(approval)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get approval {request_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve approval") from e


@router.post("/{request_id:int}/approve", response_model=ApprovalDetailResponse)
async def approve_request(
    request_id: int,
    vote_data: ApprovalVoteRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalDetailResponse:
    """Vote to approve a request."""
    org_id = resolve_org_scope(ctx, require_org=False)
    try:
        service = ApprovalService(db)
        result, error = await service.approve_request(
            request_id=request_id,
            voter_id=ctx.user_id,
            reason=vote_data.reason,
            org_id=org_id,
            is_superuser=ctx.is_superuser,
        )

        if not result:
            detail = error or "Approval request not found"
            if "not found" in detail.lower() and "request" in detail.lower():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
            if "Access denied" in detail or "Unable to verify your role" in detail:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

        return ApprovalDetailResponse.model_validate(result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to approve request {request_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to process approval") from e


@router.post("/{request_id:int}/deny", response_model=ApprovalDetailResponse)
async def deny_request(
    request_id: int,
    vote_data: ApprovalVoteRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ApprovalDetailResponse:
    """Vote to deny a request."""
    org_id = resolve_org_scope(ctx, require_org=False)
    try:
        service = ApprovalService(db)
        result, error = await service.deny_request(
            request_id=request_id,
            voter_id=ctx.user_id,
            reason=vote_data.reason,
            org_id=org_id,
            is_superuser=ctx.is_superuser,
        )

        if not result:
            detail = error or "Approval request not found"
            if "not found" in detail.lower() and "request" in detail.lower():
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
            if "Access denied" in detail or "Unable to verify your role" in detail:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)

        return ApprovalDetailResponse.model_validate(result)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to deny request {request_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to process denial") from e
