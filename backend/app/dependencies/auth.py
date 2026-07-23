"""FastAPI dependencies for authentication and authorization."""

import logging
import hashlib
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import jwt_manager
from app.core.rbac import RBACManager, TenantIsolationManager
from app.dependencies.database import get_db
from app.repositories.token_blacklist import TokenBlacklistRepository

logger = logging.getLogger(__name__)

security = HTTPBearer()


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
    token = credentials.credentials
    payload = jwt_manager.decode_token(token)

    if payload is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing user ID",
            headers={"WWW-Authenticate": "Bearer"},
        )

    jti = payload.get("jti")
    if jti is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing JTI",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Check if token is blacklisted (revoked via logout)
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

    # Verify is_superuser from DB — don't trust the JWT claim.
    # If a user is demoted, the old token still carries is_superuser: True.
    # Fetch the real value from the database on every request.
    try:
        from app.repositories import UserRepository
        user_repo = UserRepository(db)
        user = await user_repo.read(int(user_id))
        if user is not None:
            payload["is_superuser"] = user.is_superuser
        else:
            # User was deleted after token was issued — reject
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
                headers={"WWW-Authenticate": "Bearer"},
            )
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
    organization_id = current_user.get("org_id")

    if organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User not associated with an organization",
        )

    return {"id": organization_id}


async def require_permission(required_permission: str):
    """
    Factory function to create a dependency that checks for a specific permission.

    Args:
        required_permission: The required permission (e.g., "alerts:create")

    Returns:
        Dependency function
    """

    async def check_permission(
        current_user: dict = Depends(get_current_user),
        current_org: dict = Depends(get_current_organization),
        db: AsyncSession = Depends(get_db),
    ):
        user_id = current_user.get("sub")
        org_id = current_org.get("id")

        # Superusers can do anything
        if current_user.get("is_superuser"):
            return True

        # Check permission
        has_permission = await RBACManager.check_permission(
            db,
            user_id,
            org_id,
            required_permission,
        )

        if not has_permission:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: {required_permission}",
            )

        return True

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
    user_id = current_user.get("sub")
    org_id = current_org.get("id")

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
    user_id = current_user.get("sub")
    org_id = current_org.get("id")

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
):
    """
    Get complete authentication context (user + organization).

    Args:
        current_user: Current user
        org_id: Organization ID

    Returns:
        Authentication context dict
    """
    return {
        "user_id": current_user.get("sub"),
        "organization_id": org_id,
        "is_superuser": current_user.get("is_superuser"),
        "email": current_user.get("email"),
    }
