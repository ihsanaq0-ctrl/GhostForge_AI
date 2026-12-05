"""Admin session management endpoints.

Tracks active login sessions and provides admin controls
for listing and revoking sessions.
"""

import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.dependencies import get_db, get_auth_context, require_org_admin
from app.dependencies.auth import AuthContext
from app.models import TokenBlacklist, AuditLog, User
from app.repositories.token_blacklist import TokenBlacklistRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/sessions", tags=["admin"])


def _extract_session_jtis(new_value: Optional[str]) -> Dict[str, str]:
    """Parse stored access/refresh JTIs from a login AuditLog entry."""
    jtis: Dict[str, str] = {}
    if not new_value:
        return jtis
    for part in new_value.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k in ("access_jti", "refresh_jti") and v:
                jtis[k] = v
    return jtis


def _to_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


@router.get("")
async def list_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    user_id: Optional[int] = Query(None, description="Filter by user ID (admin only)"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> Dict[str, Any]:
    """List login sessions for the current user (or target user for superusers)."""
    is_superuser = ctx.is_superuser
    requester_id = ctx.user_id

    # Non-superusers can only see their own sessions
    target_user_id = user_id if (is_superuser and user_id) else requester_id

    # Query recent login events from audit log (audit logs remain immutable)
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

    count_stmt = (
        select(AuditLog)
        .where(
            AuditLog.user_id == target_user_id,
            AuditLog.action == "user_login",
            AuditLog.deleted_at.is_(None),
        )
    )
    total = len((await db.execute(count_stmt)).scalars().all())

    # Fetch user's tokens_valid_after watermark + any explicit session_revoked audit events
    user_obj = (await db.execute(select(User).where(User.id == target_user_id))).scalar_one_or_none()
    valid_after = _to_utc(user_obj.tokens_valid_after) if (user_obj and user_obj.tokens_valid_after) else None

    revoked_ids_result = await db.execute(
        select(AuditLog.resource_id).where(
            AuditLog.action == "session_revoked",
            AuditLog.resource_type == "session",
            AuditLog.deleted_at.is_(None),
        )
    )
    revoked_session_ids = {row[0] for row in revoked_ids_result.all() if row[0] is not None}

    blacklist_repo = TokenBlacklistRepository(db)
    sessions = []
    for event in login_events:
        is_revoked = event.id in revoked_session_ids
        if not is_revoked and valid_after is not None and isinstance(event.created_at, datetime):
            if _to_utc(event.created_at) <= valid_after:
                is_revoked = True
        if not is_revoked:
            jtis = _extract_session_jtis(event.new_value)
            for jti in jtis.values():
                if await blacklist_repo.is_token_blacklisted(jti):
                    is_revoked = True
                    break

        sessions.append({
            "id": event.id,
            "user_id": event.user_id,
            "ip_address": event.ip_address,
            "user_agent": event.user_agent,
            "created_at": event.created_at.isoformat() if hasattr(event.created_at, 'isoformat') else str(event.created_at),
            "status": "revoked" if is_revoked else "active",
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
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, str]:
    """Revoke a specific session by blacklisting its JTIs (without deleting audit logs)."""
    requester_id = ctx.user_id
    is_superuser = ctx.is_superuser

    stmt = select(AuditLog).where(
        AuditLog.id == session_id,
        AuditLog.action == "user_login",
        AuditLog.deleted_at.is_(None),
    )
    login_event = (await db.execute(stmt)).scalar_one_or_none()

    if not login_event:
        raise HTTPException(status_code=404, detail="Session not found")

    if login_event.user_id != requester_id and not is_superuser:
        raise HTTPException(status_code=403, detail="Cannot revoke another user's session")

    target_user_id = login_event.user_id or requester_id
    now = datetime.now(timezone.utc)
    blacklist_repo = TokenBlacklistRepository(db)
    jtis = _extract_session_jtis(login_event.new_value)

    if jtis:
        for key, jti in jtis.items():
            tok_type = "access" if key == "access_jti" else "refresh"
            if not await blacklist_repo.is_token_blacklisted(jti):
                await blacklist_repo.blacklist_token(
                    jti=jti,
                    token_type=tok_type,
                    user_id=target_user_id,
                    reason="session_revoke",
                    expires_at=now + timedelta(days=7),
                )
    elif login_event.user_id:
        user_obj = (await db.execute(select(User).where(User.id == target_user_id))).scalar_one_or_none()
        if user_obj:
            user_obj.tokens_valid_after = now
            db.add(user_obj)

    audit = AuditLog(
        user_id=requester_id,
        organization_id=ctx.organization_id,
        action="session_revoked",
        resource_type="session",
        resource_id=session_id,
        status="success",
    )
    db.add(audit)
    await db.commit()

    logger.info(
        f"Session {session_id} revoked by user {requester_id}",
        extra={"session_id": session_id, "revoked_by": requester_id},
    )

    return {"status": "revoked", "message": f"Session {session_id} has been revoked"}


@router.post("/revoke-all")
async def revoke_all_sessions(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Revoke all sessions for the current user by advancing tokens_valid_after and blacklisting JTIs."""
    user_id = ctx.user_id
    now = datetime.now(timezone.utc)

    user_obj = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user_obj:
        user_obj.tokens_valid_after = now
        db.add(user_obj)

    stmt = select(AuditLog).where(
        AuditLog.user_id == user_id,
        AuditLog.action == "user_login",
        AuditLog.deleted_at.is_(None),
    )
    login_events = (await db.execute(stmt)).scalars().all()

    blacklist_repo = TokenBlacklistRepository(db)
    count = 0
    for event in login_events:
        count += 1
        jtis = _extract_session_jtis(event.new_value)
        for key, jti in jtis.items():
            tok_type = "access" if key == "access_jti" else "refresh"
            if not await blacklist_repo.is_token_blacklisted(jti):
                await blacklist_repo.blacklist_token(
                    jti=jti,
                    token_type=tok_type,
                    user_id=user_id,
                    reason="revoke_all",
                    expires_at=now + timedelta(days=7),
                )

    db.add(
        AuditLog(
            user_id=user_id,
            organization_id=ctx.organization_id,
            action="session_revoke_all",
            resource_type="User",
            resource_id=user_id,
            status="success",
        )
    )
    await db.commit()

    logger.info(
        f"All {count} sessions revoked for user {user_id}",
        extra={"user_id": user_id, "count": count},
    )

    return {"status": "revoked", "message": f"{count} session(s) revoked"}
