"""Authentication API routes."""

import logging
import hashlib
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, status, Depends
from fastapi.security import HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.limiter import limiter

from app.schemas.auth import (
    LoginRequest,
    TokenPair,
    TokenResponse,
    RefreshTokenRequest,
    CurrentUserResponse,
)
from app.schemas.user import UserCreate, UserResponse
from app.services.auth import AuthService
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

    return UserResponse.from_orm(user)


@router.post("/login", response_model=TokenPair)
@limiter.limit("10/minute")
async def login(
    request: Request,
    login_data: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenPair:
    """
    Authenticate user and return JWT tokens.

    Rate-limited: 10 login attempts per IP per minute.

    Args:
        request: FastAPI request (for rate limiter)
        login_data: Login credentials
        db: Database session

    Returns:
        JWT token pair
    """
    auth_service = AuthService(db)
    token_pair, error = await auth_service.login_user(login_data)

    if error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error,
        )

    return token_pair


@router.post("/refresh", response_model=TokenResponse)
@limiter.limit("10/minute")
async def refresh_token(
    request: Request,
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """
    Refresh an access token using a refresh token.

    Rate-limited: 10 refresh attempts per IP per minute.

    Args:
        request: FastAPI request (for rate limiter)
        refresh_data: Refresh token request
        db: Database session

    Returns:
        New access token
    """
    auth_service = AuthService(db)
    access_token, error = await auth_service.refresh_access_token(
        refresh_data.refresh_token
    )

    if error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=error,
        )

    return TokenResponse(access_token=access_token, token_type="bearer")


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

        return CurrentUserResponse.from_orm(user)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: invalid user ID",
        )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Logout user and revoke their access token.

    Blacklists the access token so it cannot be used again.

    Args:
        request: FastAPI request (to extract the Bearer token)
        current_user: Current user from JWT
        db: Database session

    Returns:
        204 No Content on success
    """
    from app.repositories.token_blacklist import TokenBlacklistRepository

    # Extract the raw token from the Authorization header
    auth_header = request.headers.get("authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header",
        )
    raw_token = auth_header.removeprefix("Bearer ")

    user_id = current_user.get("sub")
    exp = current_user.get("exp")

    if not exp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid token: missing expiration",
        )

    try:
        # Convert exp timestamp to ISO format
        exp_datetime = datetime.utcfromtimestamp(exp).isoformat()

        # Hash the FULL raw token — same method as the auth check in dependencies/auth.py
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()

        # Blacklist the token
        blacklist_repo = TokenBlacklistRepository(db)
        await blacklist_repo.blacklist_token(
            token_hash=token_hash,
            token_type="access",
            user_id=user_id,
            reason="logout",
            expires_at=exp_datetime,
            revoked_at=datetime.utcnow().isoformat(),
        )

        logger.info(f"User {user_id} logged out successfully")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to logout user {user_id}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Logout failed",
        )
