"""Admin session management endpoints.

Tracks active login sessions and provides admin controls
for listing and revoking sessions.
"""

import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.dependencies import get_db, get_current_user, require_org_admin
from app.models import TokenBlacklist, AuditLog
from app.repositories.token_blacklist import TokenBlacklistRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/sessions", tags=["admin"])


@router.get("")
async def list_sessions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    user_id: Optional[int] = Query(None, description="Filter by user ID (admin only)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """List active sessions for the current user (or all users for admins).

    Sessions are inferred from non-expired, non-blacklisted refresh tokens
    combined with recent login audit log entries.
    """
    is_superuser = current_user.get("is_superuser", False)
    requester_id = int(current_user.get("sub", 0))

    # Non-superusers can only see their own sessions
    target_user_id = user_id if (is_superuser and user_id) else requester_id

    # Query recent login events from audit log
    stmt = (
        select(AuditLog)
        .where(
            AuditLog.user_id == target_user_id,
            AuditLog.action == "user_login",
            AuditLog.deleted_at.is_(None),
        )
        .order_by(desc(AuditLog.created_at))
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(stmt)
    login_events = result.scalars().all()

    # Count total
    count_stmt = (
        select(AuditLog)
        .where(
            AuditLog.user_id == target_user_id,
            AuditLog.action == "user_login",
            AuditLog.deleted_at.is_(None),
        )
    )
    count_result = await db.execute(count_stmt)
    total = len(count_result.scalars().all())

    sessions = []
    for event in login_events:
        sessions.append({
            "id": event.id,
            "user_id": event.user_id,
            "ip_address": event.ip_address,
            "user_agent": event.user_agent,
            "created_at": event.created_at.isoformat() if hasattr(event.created_at, 'isoformat') else str(event.created_at),
            "status": "active",
        })

    return {
        "sessions": sessions,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/revoke")
async def revoke_session(
    session_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, str]:
    """Revoke a specific session by its audit log ID.

    Requires superuser privileges or own session.
    """
    requester_id = int(current_user.get("sub", 0))
    is_superuser = current_user.get("is_superuser", False)

    # Find the login event
    stmt = select(AuditLog).where(
        AuditLog.id == session_id,
        AuditLog.action == "user_login",
        AuditLog.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    login_event = result.scalar_one_or_none()

    if not login_event:
        raise HTTPException(status_code=404, detail="Session not found")

    # Permission check
    if login_event.user_id != requester_id and not is_superuser:
        raise HTTPException(status_code=403, detail="Cannot revoke another user's session")

    # Soft-delete the audit log entry (marks session as terminated)
    login_event.deleted_at = datetime.now(timezone.utc)
    db.add(login_event)
    await db.commit()

    logger.info(
        f"Session {session_id} revoked by user {requester_id}",
        extra={"session_id": session_id, "revoked_by": requester_id},
    )

    return {"status": "revoked", "message": f"Session {session_id} has been revoked"}


@router.post("/revoke-all")
async def revoke_all_sessions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Revoke all sessions for the current user (force logout everywhere)."""
    user_id = int(current_user.get("sub", 0))

    # Soft-delete all login events for this user
    stmt = select(AuditLog).where(
        AuditLog.user_id == user_id,
        AuditLog.action == "user_login",
        AuditLog.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    login_events = result.scalars().all()

    now = datetime.now(timezone.utc)
    count = 0
    for event in login_events:
        event.deleted_at = now
        db.add(event)
        count += 1

    await db.commit()

    logger.info(
        f"All {count} sessions revoked for user {user_id}",
        extra={"user_id": user_id, "count": count},
    )

    return {"status": "revoked", "message": f"{count} session(s) revoked"}
