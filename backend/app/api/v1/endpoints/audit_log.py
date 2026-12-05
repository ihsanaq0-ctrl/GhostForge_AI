"""Audit log API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db, get_auth_context, require_permission
from app.dependencies.auth import AuthContext
from app.models.auditlog import AuditLog

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/audit", tags=["audit"])


def _log_to_dict(log: AuditLog) -> dict:
    return {
        "id": log.id,
        "user_id": getattr(log, "user_id", None),
        "organization_id": getattr(log, "organization_id", None),
        "action": log.action,
        "resource_type": log.resource_type,
        "resource_id": getattr(log, "resource_id", None),
        "status": getattr(log, "status", "unknown"),
        "error_message": getattr(log, "error_message", None),
        "ip_address": getattr(log, "ip_address", None),
        "created_at": log.created_at.isoformat() if hasattr(log.created_at, "isoformat") else str(log.created_at),
    }


@router.get("/logs")
async def get_audit_logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    action: Optional[str] = Query(None, description="Filter by action"),
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    ctx: AuthContext = Depends(require_permission("audit:view")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get paginated audit logs — scoped to the caller's organization."""
    # Base query scoped to tenant
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == ctx.organization_id)
        .order_by(desc(AuditLog.created_at))
        .offset(offset)
        .limit(limit)
    )

    if action:
        stmt = stmt.where(AuditLog.action == action)
    if resource_type:
        stmt = stmt.where(AuditLog.resource_type == resource_type)

    result = await db.execute(stmt)
    logs = result.scalars().all()

    # Get total count — also scoped to tenant
    count_stmt = select(func.count(AuditLog.id)).where(
        AuditLog.organization_id == ctx.organization_id
    )
    if action:
        count_stmt = count_stmt.where(AuditLog.action == action)
    if resource_type:
        count_stmt = count_stmt.where(AuditLog.resource_type == resource_type)
    total = (await db.execute(count_stmt)).scalar() or 0

    return {
        "logs": [_log_to_dict(log) for log in logs],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/logs/summary")
async def get_audit_stats(
    ctx: AuthContext = Depends(require_permission("audit:view")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get audit log statistics — scoped to the caller's organization."""
    org_filter = AuditLog.organization_id == ctx.organization_id

    stmt = (
        select(AuditLog.action, func.count(AuditLog.id))
        .where(org_filter)
        .group_by(AuditLog.action)
    )
    result = await db.execute(stmt)
    by_action = {row[0]: row[1] for row in result}

    stmt2 = (
        select(AuditLog.resource_type, func.count(AuditLog.id))
        .where(org_filter)
        .group_by(AuditLog.resource_type)
    )
    result2 = await db.execute(stmt2)
    by_resource = {row[0]: row[1] for row in result2}

    count_stmt = select(func.count(AuditLog.id)).where(org_filter)
    total = (await db.execute(count_stmt)).scalar() or 0

    return {
        "total_logs": total,
        "by_action": by_action,
        "by_resource": by_resource,
    }
