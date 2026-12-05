"""Authentication API routes."""

import logging
import hashlib
from datetime import datetime, timezone
from typing import Optional, Union

from fastapi import APIRouter, Body, HTTPException, Request, status, Depends
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter
from app.core.security import jwt_manager
from app.core.audit import create_audit_log

from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    MFAChallengeResponse,
    TokenPair,
    TokenResponse,
    RefreshTokenRequest,
    CurrentUserResponse,
    MFASetupResponse,
    MFAVerifyRequest,
    PasswordResetRequest,
    PasswordResetConfirm,
)
from app.schemas.user import UserCreate, UserResponse
from app.services.auth import AuthService
from app.services.mfa import MFAService
from app.dependencies import get_db, get_current_user
from app.models import TokenBlacklist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
@limiter.limit("3/minute")
async def register(
    request: Request,
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    """
    Register a new user.

    Rate-limited: 3 registrations per IP per minute.

    Args:
        request: FastAPI request (for rate limiter)
        user_data: User registration data
        db: Database session

    Returns:
        Created user response
    """
    auth_service = AuthService(db)
    user, error = await auth_service.register_user(user_data)

    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )

    return UserResponse.model_validate(user)


async def _record_login_audit(
    db: AsyncSession,
    request: Request,
    token_pair: TokenPair,
) -> None:
    """Record a user_login AuditLog entry containing non-secret token JTIs."""
    try:
        access_payload = jwt_manager.decode_token(token_pair.access_token) or {}
        refresh_payload = jwt_manager.decode_token(token_pair.refresh_token) or {}
        user_id = int(access_payload.get("sub", 0)) if access_payload.get("sub") else None
        org_id = access_payload.get("org_id")
        jti_meta = (
            f"access_jti={access_payload.get('jti', '')};"
            f"refresh_jti={refresh_payload.get('jti', '')}"
        )
        await create_audit_log(
            session=db,
            action="user_login",
            resource_type="User",
            resource_id=user_id,
            user_id=user_id,
            organization_id=org_id,
            new_value=jti_meta,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent", "")[:500],
            status="success",
        )
    except Exception:
        pass  # Non-critical — audit failure doesn't block login


@router.post("/login", response_model=Union[TokenPair, MFAChallengeResponse])
@limiter.limit("10/minute")
async def login(
    request: Request,
    login_data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> Union[TokenPair, MFAChallengeResponse]:
    """
    Authenticate user and return JWT tokens (or an MFA challenge when MFA is enabled).

    Rate-limited: 10 login attempts per IP per minute.
    """
    auth_service = AuthService(db)
    auth_result, error = await auth_service.login_user(login_data)

    if error or auth_result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error or "Invalid credentials",
        )

    if isinstance(auth_result, TokenPair):
        await _record_login_audit(db, request, auth_result)

    return auth_result


@router.post("/refresh", response_model=TokenPair)
@limiter.limit("10/minute")
async def refresh_token(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    """
    Refresh both access and refresh tokens (rotation).

    The old refresh token is blacklisted and a new pair is issued.
    Rate-limited: 10 refresh attempts per IP per minute.

    Args:
        request: FastAPI request (for rate limiter)
        refresh_data: Refresh token request
        db: Database session

    Returns:
        New token pair (access + refresh)
    """
    auth_service = AuthService(db)
    result, error = await auth_service.refresh_access_token(
        refresh_data.refresh_token
    )

    if error or result is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error or "Token refresh failed",
        )

    return result


@router.get("/me", response_model=CurrentUserResponse)
async def get_current_user_info(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CurrentUserResponse:
    """
    Get current user information from JWT token.

    Args:
        current_user: Current user from JWT
        db: Database session

    Returns:
        Current user information
    """
    from app.repositories import UserRepository, TokenBlacklistRepository

    user_id = current_user.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing user ID",
        )

    try:
        # Blacklist check is handled by get_current_user dependency (hashes the full token)
        # No need to duplicate it here — if the token were revoked, the dependency would
        # have already raised 401.

        user_repo = UserRepository(db)
        # Convert string user_id back to int for database lookup
        user = await user_repo.read(int(user_id))

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        return CurrentUserResponse.model_validate(user)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: invalid user ID",
        )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    logout_data: Optional[LogoutRequest] = Body(None),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Logout user and revoke their access token (and optional refresh token).
    """
    from app.repositories.token_blacklist import TokenBlacklistRepository

    # Extract the raw token from the Authorization header
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )

    sub = current_user.get("sub")
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
        )
    user_id = int(sub)
    jti = current_user.get("jti")
    exp = current_user.get("exp")

    if not jti or not exp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token: missing jti or expiration",
        )

    try:
        # Convert exp timestamp to datetime object
        exp_datetime = datetime.fromtimestamp(exp, tz=timezone.utc)

        # Blacklist the access token by its JTI
        blacklist_repo = TokenBlacklistRepository(db)
        await blacklist_repo.blacklist_token(
            jti=jti,
            token_type="access",
            user_id=int(user_id),
            reason="logout",
            expires_at=exp_datetime,
        )

        # Also revoke the companion refresh token when supplied
        if logout_data and logout_data.refresh_token:
            ref_payload = jwt_manager.decode_token(logout_data.refresh_token)
            if (
                ref_payload
                and ref_payload.get("type") == "refresh"
                and str(ref_payload.get("sub")) == str(user_id)
                and ref_payload.get("jti")
                and ref_payload.get("exp")
            ):
                await blacklist_repo.blacklist_token(
                    jti=ref_payload["jti"],
                    token_type="refresh",
                    user_id=user_id,
                    reason="logout",
                    expires_at=datetime.fromtimestamp(ref_payload["exp"], tz=timezone.utc),
                )

        logger.info("User logged out successfully", extra={"user_id": user_id})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to logout user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed",
        )


# ======================================================================
# MFA (TOTP) endpoints
# ======================================================================


@router.post("/mfa/setup", response_model=MFASetupResponse)
@limiter.limit("5/minute")
async def mfa_setup(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MFASetupResponse:
    """Generate a TOTP secret and provisioning URI for MFA setup."""
    from app.repositories import UserRepository

    user_repo = UserRepository(db)
    user_str_id = current_user.get("sub")
    user = await user_repo.read(int(user_str_id)) if user_str_id else None
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA is already enabled")

    mfa_service = MFAService(db)
    secret, uri = await mfa_service.generate_secret(user)

    # Encrypt TOTP secret at rest before persistence (user must still verify to enable)
    user.mfa_secret = mfa_service.encrypt_secret(secret)
    db.add(user)
    await db.commit()

    return MFASetupResponse(secret=secret, qr_code_url=uri)


@router.post("/mfa/verify")
@limiter.limit("10/minute")
async def mfa_verify(
    request: Request,
    verify_data: MFAVerifyRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Verify a TOTP code and enable MFA."""
    from app.repositories import UserRepository

    user_repo = UserRepository(db)
    user_str_id = current_user.get("sub")
    user = await user_repo.read(int(user_str_id)) if user_str_id else None
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    mfa_service = MFAService(db)
    success, error = await mfa_service.enable(user, verify_data.code)
    if not success:
        raise HTTPException(status_code=400, detail=error or "Verification failed")

    return {"status": "enabled", "message": "MFA is now active"}


@router.post("/mfa/disable")
@limiter.limit("5/minute")
async def mfa_disable(
    request: Request,
    verify_data: MFAVerifyRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Disable MFA (requires current TOTP code)."""
    from app.repositories import UserRepository

    user_repo = UserRepository(db)
    user_str_id = current_user.get("sub")
    user = await user_repo.read(int(user_str_id)) if user_str_id else None
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    mfa_service = MFAService(db)
    success, error = await mfa_service.disable(user, verify_data.code)
    if not success:
        raise HTTPException(status_code=400, detail=error or "Disable failed")

    return {"status": "disabled", "message": "MFA is now disabled"}


@router.post("/mfa/challenge")
@limiter.limit("10/minute")
async def mfa_challenge(
    request: Request,
    verify_data: MFAVerifyRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Verify TOTP code during MFA login challenge.

    Supports either:
    1) ``mfa_token`` (issued by ``POST /auth/login`` when ``mfa_enabled=True``) + ``code``
    2) Legacy ``email`` + ``password`` + ``code`` flow.
    """
    from app.repositories import UserRepository
    from app.repositories.token_blacklist import TokenBlacklistRepository
    from app.services.auth import AuthService
    from app.services.mfa import MFAService

    mfa_service = MFAService(db)
    user_repo = UserRepository(db)
    auth_service = AuthService(db)

    if verify_data.mfa_token:
        payload = jwt_manager.decode_token(verify_data.mfa_token)
        if not payload or payload.get("type") != "mfa_challenge":
            raise HTTPException(status_code=401, detail="Invalid or expired MFA challenge token")
        jti = payload.get("jti")
        sub = payload.get("sub")
        if not jti or not sub:
            raise HTTPException(status_code=401, detail="Invalid MFA challenge token")

        blacklist_repo = TokenBlacklistRepository(db)
        if await blacklist_repo.is_token_blacklisted(jti):
            raise HTTPException(status_code=401, detail="MFA challenge token already used")

        user = await user_repo.get_active(int(sub))
        if not user or not user.mfa_enabled:
            raise HTTPException(status_code=400, detail="MFA not enabled for this account")
        if user.locked_until is not None:
            lock_until = user.locked_until
            if lock_until.tzinfo is None:
                lock_until = lock_until.replace(tzinfo=timezone.utc)
            if lock_until > datetime.now(timezone.utc):
                raise HTTPException(status_code=401, detail="User account is locked")

        is_valid = await mfa_service.verify_code(user, verify_data.code)
        if not is_valid:
            raise HTTPException(status_code=401, detail="Invalid MFA code")

        # Consume challenge token so it cannot be replayed
        await blacklist_repo.blacklist_token(
            jti=jti,
            token_type="mfa_challenge",
            user_id=user.id,
            reason="mfa_consumed",
            expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
        )
        token_pair = await auth_service.issue_tokens_for_user(user)
        await _record_login_audit(db, request, token_pair)
        return {
            "access_token": token_pair.access_token,
            "refresh_token": token_pair.refresh_token,
            "token_type": token_pair.token_type,
        }

    # Verify TOTP code using the email + password fallback flow
    if not verify_data.email:
        raise HTTPException(status_code=400, detail="Email or mfa_token required for MFA challenge")

    user = await user_repo.get_by_email(verify_data.email)
    if not user or not user.mfa_enabled:
        raise HTTPException(status_code=400, detail="MFA not enabled for this account")

    is_valid = await mfa_service.verify_code(user, verify_data.code)
    if not is_valid:
        raise HTTPException(status_code=401, detail="Invalid MFA code")

    # Issue tokens after successful MFA verification
    if not verify_data.password:
        raise HTTPException(status_code=400, detail="Password or mfa_token required to complete MFA challenge")

    token_pair, error = await auth_service.login_user(
        LoginRequest(email=user.email, password=verify_data.password),
        skip_mfa=True,
    )
    if error or not isinstance(token_pair, TokenPair):
        raise HTTPException(status_code=401, detail=error or "Authentication failed")

    await _record_login_audit(db, request, token_pair)
    return {
        "access_token": token_pair.access_token,
        "refresh_token": token_pair.refresh_token,
        "token_type": token_pair.token_type,
    }


# ======================================================================
# Password reset endpoints
# ======================================================================


@router.post("/password-reset/request")
@limiter.limit("3/hour")
async def password_reset_request(
    request: Request,
    reset_data: PasswordResetRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Request a password reset link.

    Always returns the same message regardless of whether the email
    exists (prevents email enumeration). In production this sends
    an email; currently the token is logged.
    """
    from app.services.password_reset import PasswordResetService

    service = PasswordResetService(db)
    success, message = await service.request_reset(reset_data.email)
    return {"message": message}


@router.post("/password-reset/confirm")
@limiter.limit("5/minute")
async def password_reset_confirm(
    request: Request,
    confirm_data: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Confirm a password reset with a token and new password."""
    from app.services.password_reset import PasswordResetService

    service = PasswordResetService(db)
    success, error = await service.confirm_reset(
        confirm_data.token,
        confirm_data.new_password,
    )
    if not success:
        raise HTTPException(status_code=400, detail=error or "Password reset failed")
    return {"message": "Password has been reset successfully"}


@router.get("/me/permissions")
async def get_my_permissions(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get the current user's permissions across organizations.

    Returns a list of permissions for each organization the user belongs to,
    including any superuser-level permissions for superusers.
    """
    user_id = int(current_user.get("sub", 0))
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid user")

    from app.core.rbac import RBACManager
    from app.models.organization import OrganizationMember

    # Get user's active org memberships
    stmt = select(OrganizationMember).where(
        OrganizationMember.user_id == user_id,
        OrganizationMember.deleted_at.is_(None),
    )
    result = await db.execute(stmt)
    memberships = result.scalars().all()

    org_permissions = []
    for membership in memberships:
        perms = await RBACManager.get_user_permissions(db, user_id, membership.organization_id)
        org_permissions.append({
            "organization_id": membership.organization_id,
            "organization_role": membership.role_id,
            "permissions": sorted(perms) if perms else [],
        })

    is_superuser = current_user.get("is_superuser", False)

    return {
        "user_id": user_id,
        "is_superuser": is_superuser,
        "organizations": org_permissions,
    }
