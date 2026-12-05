"""FastAPI dependencies for authentication and authorization."""

import logging
import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import jwt_manager
from app.core.rbac import RBACManager, TenantIsolationManager
from app.dependencies.database import get_db
from app.repositories.token_blacklist import TokenBlacklistRepository

logger = logging.getLogger(__name__)

security = HTTPBearer()


@dataclass(frozen=True, slots=True)
class AuthContext:
    """Typed, immutable authentication context.

    Every protected endpoint should depend on this via ``get_auth_context``.
    Fields are server-derived — never trust values from the request body.
    """

    user_id: int
    organization_id: int
    is_superuser: bool
    email: Optional[str] = None


async def authenticate_access_token(token: str, db: AsyncSession) -> Dict[str, Any]:
    """Validate an access JWT, check blacklist and live DB user state.

    Shared by HTTP ``get_current_user`` and the WebSocket chat endpoint.
    """
    payload = jwt_manager.decode_token(token)
    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user ID",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id_int = int(user_id)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jti = payload.get("jti")
    if jti is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing JTI",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check if token is blacklisted (revoked via logout or session revoke)
    try:
        blacklist_repo = TokenBlacklistRepository(db)
        is_blacklisted = await blacklist_repo.is_token_blacklisted(jti)

        if is_blacklisted:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token has been revoked",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error checking token blacklist: {str(e)}")
        # Fail CLOSED — if the blacklist check fails we cannot trust this token
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication temporarily unavailable. Try again later.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify live DB user state (active, not deleted, not locked, not mass-revoked, superuser)
    try:
        from app.repositories import UserRepository
        user_repo = UserRepository(db)
        user = await user_repo.read(user_id_int)
        if user is None or user.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is disabled",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if user.locked_until is not None:
            lock_until = user.locked_until
            if lock_until.tzinfo is None:
                lock_until = lock_until.replace(tzinfo=timezone.utc)
            if lock_until > datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account is locked",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        if user.tokens_valid_after is not None:
            valid_after = user.tokens_valid_after
            if valid_after.tzinfo is None:
                valid_after = valid_after.replace(tzinfo=timezone.utc)
            iat = payload.get("iat")
            if iat is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            token_iat = datetime.fromtimestamp(float(iat), tz=timezone.utc)
            if token_iat < valid_after:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Token has been revoked",
                    headers={"WWW-Authenticate": "Bearer"},
                )
        payload["is_superuser"] = user.is_superuser
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error verifying user from DB: {str(e)}")
        # Fail CLOSED — can't authenticate without the database
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication temporarily unavailable",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


async def get_current_user(
    credentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Get the current authenticated user from JWT token.

    Also checks if token is blacklisted (revoked).

    Args:
        credentials: HTTP bearer token credentials
        db: Database session

    Returns:
        Decoded token payload with user information

    Raises:
        HTTPException: If token is invalid, expired, or blacklisted
    """
    return await authenticate_access_token(credentials.credentials, db)


async def get_current_organization(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """
    Get the current user's primary organization from token.

    Args:
        current_user: Current user from token

    Returns:
        Organization data from token

    Raises:
        HTTPException: If organization is not in token
    """
    org_id_raw = current_user.get("org_id")

    if org_id_raw is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not associated with an organization",
        )

    # Cast to int for DB type compatibility — JWT stores org_id as an int, but
    # in case a legacy token has a string, convert it explicitly here so every
    # downstream query compares int to int, not int to varchar.
    try:
        organization_id = int(org_id_raw)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid organization ID in token",
        )

    return {"id": organization_id}


def require_permission(required_permission: str):
    """
    Factory function to create a FastAPI dependency that checks for a specific RBAC permission.

    Args:
        required_permission: The required permission (e.g., "alerts:create")

    Returns:
        FastAPI dependency returning AuthContext on success
    """

    async def check_permission(
        ctx: AuthContext = Depends(get_auth_context),
        db: AsyncSession = Depends(get_db),
    ) -> AuthContext:
        # Superusers bypass per-org permission checks
        if ctx.is_superuser:
            return ctx

        org_id = resolve_org_scope(ctx)
        has_permission = await RBACManager.check_permission(
            db,
            ctx.user_id,
            org_id,
            required_permission,
        )

        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {required_permission}",
            )

        return ctx

    return check_permission


async def require_org_access(
    current_user: dict = Depends(get_current_user),
    current_org: dict = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
):
    """
    Verify that user has access to their organization.

    Args:
        current_user: Current user
        current_org: Current organization
        db: Database session

    Returns:
        Organization ID if access granted

    Raises:
        HTTPException: If access denied
    """
    user_id_raw = current_user.get("sub")
    org_id = current_org.get("id")

    # Cast user_id to int — JWT stores it as string, DB expects integer
    try:
        user_id = int(user_id_raw)
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid user ID in token",
        )

    # Superusers can access any org
    if current_user.get("is_superuser"):
        return org_id

    # Check org membership
    has_access = await TenantIsolationManager.verify_org_access(db, user_id, org_id)

    if not has_access:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )

    return org_id


async def require_org_admin(
    current_user: dict = Depends(get_current_user),
    current_org: dict = Depends(get_current_organization),
    db: AsyncSession = Depends(get_db),
):
    """
    Verify that user is an organization admin.

    Args:
        current_user: Current user
        current_org: Current organization
        db: Database session

    Returns:
        Organization ID if user is admin

    Raises:
        HTTPException: If user is not org admin
    """
    user_id_raw = current_user.get("sub")
    org_id = current_org.get("id")

    try:
        user_id = int(user_id_raw)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid user ID in token",
        )

    # Superusers are considered admins everywhere
    if current_user.get("is_superuser"):
        return org_id

    # Check if org admin
    is_admin = await RBACManager.is_organization_admin(db, user_id, org_id)

    if not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization admin access required",
        )

    return org_id


# Common dependency chains
async def get_auth_context(
    current_user: dict = Depends(get_current_user),
    org_id: int = Depends(require_org_access),
) -> AuthContext:
    """
    Get complete authentication context (user + organization).

    Returns an immutable, typed AuthContext whose organization_id is
    server-derived from the JWT — never from the request body.
    """
    raw_uid = current_user.get("sub")
    try:
        user_id = int(raw_uid)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
        )
    return AuthContext(
        user_id=user_id,
        organization_id=org_id,
        is_superuser=bool(current_user.get("is_superuser", False)),
        email=current_user.get("email"),
    )


async def require_path_org_access(
    org_id: int,
    ctx: AuthContext = Depends(get_auth_context),
) -> AuthContext:
    """Verify the path ``org_id`` matches the caller's authenticated organization."""
    if ctx.organization_id != org_id and not ctx.is_superuser:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )
    return ctx


async def require_path_org_admin(
    org_id: int,
    verified_org_id: int = Depends(require_org_admin),
    current_user: dict = Depends(get_current_user),
) -> int:
    """Verify caller is an admin of the path ``org_id`` (or a superuser)."""
    if verified_org_id != org_id and not current_user.get("is_superuser"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this organization",
        )
    return org_id


def resolve_org_scope(
    ctx: AuthContext,
    *,
    require_org: bool = True,
) -> Optional[int]:
    """Resolve the effective tenant ``organization_id`` from ``AuthContext``.

    Raises 403 when a caller lacks an organization context (unless ``require_org``
    is False and the caller is a superuser performing a cross-tenant read/action).
    """
    if ctx.organization_id is not None:
        return ctx.organization_id
    if ctx.is_superuser and not require_org:
        return None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No organization membership associated with this session.",
    )
