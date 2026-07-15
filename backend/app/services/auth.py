"""Authentication service."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.schemas.auth import LoginRequest, TokenPair
from app.schemas.user import UserCreate, UserResponse
from app.core.security import password_manager, jwt_manager
from app.repositories import UserRepository

logger = logging.getLogger(__name__)


class AuthService:
    """Service for authentication operations."""

    def __init__(self, session: AsyncSession):
        """Initialize AuthService."""
        self.session = session
        self.user_repo = UserRepository(session)

    async def register_user(self, user_data: UserCreate) -> Tuple[Optional[User], Optional[str]]:
        """
        Register a new user.

        Args:
            user_data: User registration data

        Returns:
            Tuple of (User, error_message). If successful, error_message is None.
        """
        # Check if email already exists
        existing_email = await self.user_repo.get_by_email(user_data.email)
        if existing_email:
            return None, "Email already registered"

        # Check if username already exists
        existing_username = await self.user_repo.get_by_username(user_data.username)
        if existing_username:
            return None, "Username already taken"

        # Hash password
        password_hash = password_manager.hash_password(user_data.password)

        # Create user
        try:
            user = await self.user_repo.create({
                "email": user_data.email,
                "username": user_data.username,
                "full_name": user_data.full_name,
                "password_hash": password_hash,
                "is_verified": False,
                "is_active": True,
            })
            logger.info(f"User registered: {user.id} ({user.email})")
            return user, None
        except Exception as e:
            logger.error(f"Failed to register user: {str(e)}")
            return None, str(e)

    async def login_user(self, login_data: LoginRequest) -> Tuple[Optional[TokenPair], Optional[str]]:
        """
        Authenticate a user and return JWT tokens.

        Args:
            login_data: Login credentials

        Returns:
            Tuple of (TokenPair, error_message). If successful, error_message is None.
        """
        # Find user by email
        user = await self.user_repo.get_by_email(login_data.email)
        if not user:
            logger.warning(f"Login failed: user not found ({login_data.email})")
            return None, "Invalid credentials"

        # Check if user is active
        if not user.is_active:
            logger.warning(f"Login failed: user inactive ({login_data.email})")
            return None, "User account is disabled"

        # Check if account is temporarily locked
        if user.locked_until:
            try:
                lockout_time = datetime.fromisoformat(user.locked_until)
                if lockout_time > datetime.now(timezone.utc):
                    remaining_minutes = int((lockout_time - datetime.now(timezone.utc)).total_seconds() / 60)
                    logger.warning(
                        f"Login failed: account locked ({login_data.email}), "
                        f"{remaining_minutes} minutes remaining"
                    )
                    return None, f"Account is locked. Try again in {remaining_minutes} minutes."
                else:
                    # Lockout expired — clear it and reset failed attempts
                    user.locked_until = None
                    user.failed_login_attempts = 0
                    self.session.add(user)
                    await self.session.commit()
            except (ValueError, TypeError):
                # Invalid format — clear the lockout
                user.locked_until = None
                self.session.add(user)
                await self.session.commit()

        # Verify password
        if not password_manager.verify_password(login_data.password, user.password_hash):
            # Increment failed login attempts
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                # Lock account for 15 minutes instead of permanently disabling it
                user.locked_until = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat()
                user.failed_login_attempts = 0
                logger.warning(f"Account locked for 15 minutes after failed attempts: {user.id}")
            self.session.add(user)
            await self.session.commit()

            logger.warning(f"Login failed: invalid password ({login_data.email})")
            return None, "Invalid credentials"

        # Reset failed attempts on successful login
        user.failed_login_attempts = 0
        user.locked_until = None
        self.session.add(user)
        await self.session.commit()

        # Generate tokens
        try:
            access_token = jwt_manager.create_access_token(
                data={
                    "sub": str(user.id),
                    "email": user.email,
                    "username": user.username,
                    "is_superuser": user.is_superuser,
                }
            )
            refresh_token = jwt_manager.create_refresh_token(
                data={"sub": str(user.id)}
            )

            logger.info(f"User logged in: {user.id} ({user.email})")

            return TokenPair(
                access_token=access_token,
                refresh_token=refresh_token,
                token_type="bearer",
            ), None
        except Exception as e:
            logger.error(f"Failed to generate tokens: {str(e)}")
            return None, "Failed to generate authentication tokens"

    async def refresh_access_token(self, refresh_token: str) -> Tuple[Optional[str], Optional[str]]:
        """
        Generate a new access token using a refresh token.

        Args:
            refresh_token: The refresh token

        Returns:
            Tuple of (access_token, error_message). If successful, error_message is None.
        """
        payload = jwt_manager.decode_token(refresh_token)
        if not payload:
            return None, "Invalid refresh token"

        user_id_str = payload.get("sub")
        if not user_id_str:
            return None, "Invalid refresh token structure"

        # Convert to int for database query
        try:
            user_id = int(user_id_str)
        except (ValueError, TypeError):
            return None, "Invalid user ID in token"

        # Get user to verify they still exist and are active
        user = await self.user_repo.get_active(user_id)
        if not user:
            return None, "User not found or inactive"

        # Generate new access token
        try:
            access_token = jwt_manager.create_access_token(
                data={
                    "sub": user.id,
                    "email": user.email,
                    "username": user.username,
                    "is_superuser": user.is_superuser,
                }
            )
            return access_token, None
        except Exception as e:
            logger.error(f"Failed to generate access token: {str(e)}")
            return None, "Failed to generate access token"
