"""Authentication service."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple, Union

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.schemas.auth import LoginRequest, MFAChallengeResponse, TokenPair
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

    async def ensure_user_organization(self, user: User) -> Optional[int]:
        """Return the user's primary org id, provisioning a personal workspace if none.

        Idempotent. Creates (once, globally) the system ``Organization Admin``
        Role, then an Organization + OrganizationRole + OrganizationMember so
        the user can use every tenant-scoped endpoint immediately.
        """
        from sqlalchemy import select
        from app.models.organization import Organization, OrganizationMember
        from app.models.role import OrganizationRole, Role

        try:
            row = (await self.session.execute(
                select(OrganizationMember.organization_id).where(
                    OrganizationMember.user_id == user.id,
                    OrganizationMember.deleted_at.is_(None),
                ).limit(1)
            )).first()
            if row:
                return int(row[0])

            # Persist anything pending (e.g. the freshly created user) so a
            # provisioning failure below can never roll it back.
            await self.session.commit()
            org_id: Optional[int] = None
            async with self.session.begin_nested():
                role = (await self.session.execute(
                    select(Role).where(Role.name == "Organization Admin")
                )).scalars().first()
                if role is None:
                    role = Role(
                        name="Organization Admin",
                        description="Organization administrator",
                        is_system=True,
                    )
                    self.session.add(role)
                    await self.session.flush()

                org = Organization(
                    name=f"{user.full_name or user.username}'s Workspace",
                    slug=f"ws-{user.username}-{user.id}".lower(),
                    description="Personal workspace (auto-provisioned)",
                )
                self.session.add(org)
                await self.session.flush()

                org_role = OrganizationRole(
                    name="Organization Admin", organization_id=org.id, role_id=role.id
                )
                self.session.add(org_role)
                await self.session.flush()

                self.session.add(OrganizationMember(
                    user_id=user.id, organization_id=org.id, role_id=org_role.id
                ))
                await self.session.flush()
                org_id = int(org.id)
            await self.session.commit()
            logger.info("Provisioned workspace org", extra={"user_id": user.id, "org_id": org_id})
            return org_id
        except Exception as e:
            logger.error(f"Failed to provision organization for user {user.id}: {e}", exc_info=True)
            return None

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
            logger.info("User registered", extra={"user_id": user.id})
            # Every user needs an organization — all SOC endpoints are tenant-scoped.
            await self.ensure_user_organization(user)
            return user, None
        except Exception as e:
            logger.error(f"Failed to register user: {str(e)}")
            return None, str(e)

    async def issue_tokens_for_user(self, user: User) -> TokenPair:
        """Issue an access + refresh JWT pair for a verified user."""
        primary_org_id = await self.ensure_user_organization(user)

        token_data = {
            "sub": str(user.id),
            "email": user.email,
            "username": user.username,
            "is_superuser": user.is_superuser,
        }
        if primary_org_id:
            token_data["org_id"] = primary_org_id

        access_token = jwt_manager.create_access_token(data=token_data)
        refresh_token = jwt_manager.create_refresh_token(
            data={"sub": str(user.id)}
        )

        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
        )

    async def login_user(
        self,
        login_data: LoginRequest,
        *,
        skip_mfa: bool = False,
    ) -> Tuple[Optional[Union[TokenPair, MFAChallengeResponse]], Optional[str]]:
        """
        Authenticate a user and return JWT tokens or an MFA challenge.

        Args:
            login_data: Login credentials
            skip_mfa: Internal flag used after MFA challenge verification

        Returns:
            Tuple of (TokenPair | MFAChallengeResponse, error_message).
        """
        # Find user by email
        user = await self.user_repo.get_by_email(login_data.email)
        if not user:
            logger.warning("Login failed: user not found")
            return None, "Invalid credentials"

        # Check if user is active
        if not user.is_active:
            logger.warning("Login failed: user inactive")
            return None, "User account is disabled"

        # Check if account is temporarily locked
        if user.locked_until is not None:
            try:
                lockout_time = user.locked_until
                if lockout_time.tzinfo is None:
                    lockout_time = lockout_time.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                if lockout_time > now:
                    remaining_minutes = int((lockout_time - now).total_seconds() / 60)
                    logger.warning(
                        "Login failed: account locked, "
                        f"{remaining_minutes} minutes remaining"
                    )
                    return None, f"Account is locked. Try again in {remaining_minutes} minutes."
                else:
                    # Lockout expired — clear it and reset failed attempts
                    user.locked_until = None
                    user.failed_login_attempts = 0
                    self.session.add(user)
            except Exception:
                # Invalid format — clear the lockout
                user.locked_until = None
                self.session.add(user)

        # Verify password
        if not password_manager.verify_password(login_data.password, user.password_hash):
            # Increment failed login attempts
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                # Lock account for 15 minutes instead of permanently disabling it
                user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
                user.failed_login_attempts = 0
                logger.warning(f"Account locked for 15 minutes after failed attempts: {user.id}")
            self.session.add(user)
            await self.session.commit()

            logger.warning("Login failed: invalid password")
            return None, "Invalid credentials"

        # Reset failed attempts on successful login
        user.failed_login_attempts = 0
        user.locked_until = None
        self.session.add(user)
        await self.session.commit()

        # Enforce MFA when enabled on the account
        if user.mfa_enabled and not skip_mfa:
            if login_data.mfa_code:
                from app.services.mfa import MFAService

                mfa_service = MFAService(self.session)
                if not await mfa_service.verify_code(user, login_data.mfa_code):
                    logger.warning("Login failed: invalid MFA code", extra={"user_id": user.id})
                    return None, "Invalid MFA code"
            else:
                mfa_token = jwt_manager.create_mfa_challenge_token(
                    {"sub": str(user.id), "email": user.email}
                )
                return MFAChallengeResponse(mfa_token=mfa_token), None

        # Generate tokens
        try:
            token_pair = await self.issue_tokens_for_user(user)
            logger.info("User logged in", extra={"user_id": user.id})
            return token_pair, None
        except Exception as e:
            logger.error(f"Failed to generate tokens: {str(e)}")
            return None, "Failed to generate authentication tokens"

    async def refresh_access_token(self, refresh_token: str) -> Tuple[Optional[TokenPair], Optional[str]]:
        """
        Generate a new access token + refresh token pair, rotating the
        refresh token. The old refresh token is blacklisted.

        Args:
            refresh_token: The refresh token

        Returns:
            Tuple of (TokenPair or None, error_message).
        """
        payload = jwt_manager.decode_token(refresh_token)
        if not payload:
            return None, "Invalid refresh token"

        if payload.get("type") != "refresh":
            return None, "Invalid refresh token type"

        user_id_str = payload.get("sub")
        jti = payload.get("jti")
        if not user_id_str or not jti:
            return None, "Invalid refresh token structure"

        # Convert to int for database query
        try:
            user_id = int(user_id_str)
        except (ValueError, TypeError):
            return None, "Invalid user ID in token"

        # Get user to verify they still exist, are active, not locked, and token not mass-revoked
        user = await self.user_repo.get_active(user_id)
        if not user:
            return None, "User not found or inactive"

        if user.locked_until is not None:
            lock_until = user.locked_until
            if lock_until.tzinfo is None:
                lock_until = lock_until.replace(tzinfo=timezone.utc)
            if lock_until > datetime.now(timezone.utc):
                return None, "User account is locked"

        if user.tokens_valid_after is not None:
            valid_after = user.tokens_valid_after
            if valid_after.tzinfo is None:
                valid_after = valid_after.replace(tzinfo=timezone.utc)
            iat = payload.get("iat")
            if iat is None:
                return None, "Refresh token has been revoked"
            token_iat = datetime.fromtimestamp(float(iat), tz=timezone.utc)
            if token_iat < valid_after:
                return None, "Refresh token has been revoked"

        # Blacklist the old refresh token (rotation)
        try:
            from app.repositories.token_blacklist import TokenBlacklistRepository
            blacklist_repo = TokenBlacklistRepository(self.session)
            is_blacklisted = await blacklist_repo.is_token_blacklisted(jti)
            if is_blacklisted:
                logger.warning(f"Refresh token reuse detected for user {user_id}")
                return None, "This refresh token has already been used. You may need to log in again."

            await blacklist_repo.blacklist_token(
                jti=jti,
                token_type="refresh",
                user_id=user.id,
                reason="rotation",
                expires_at=datetime.fromtimestamp(payload["exp"], tz=timezone.utc),
            )
        except Exception as e:
            logger.error(f"Failed to blacklist old refresh token: {e}")
            # Fail-closed — don't issue new tokens if we can't blacklist the old one
            return None, "Authentication temporarily unavailable. Try again later."

        # Generate new token pair
        try:
            return await self.issue_tokens_for_user(user), None
        except Exception as e:
            logger.error(f"Failed to generate tokens: {str(e)}")
            return None, "Failed to generate authentication tokens"
