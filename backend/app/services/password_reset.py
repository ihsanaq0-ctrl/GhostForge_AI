"""Password reset service.

Generates time-limited reset tokens and handles password changes.
Sends the reset link via email if SMTP is configured, otherwise
logs it for development/testing.
"""

import logging
import secrets
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import password_manager
from app.repositories import UserRepository
from app.services.email import send_email

logger = logging.getLogger(__name__)

RESET_TOKEN_BYTES = 32  # 256-bit token
RESET_TOKEN_TTL_HOURS = 1  # token expires after 1 hour


class PasswordResetService:
    """Password reset token generation and confirmation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.user_repo = UserRepository(session)

    async def request_reset(self, email: str) -> Tuple[bool, Optional[str]]:
        """Generate a password reset token for the given email.

        Returns (success, message). Always returns a success message
        regardless of whether the email exists (to prevent email enumeration).
        The actual token is stored on the user record.
        """
        user = await self.user_repo.get_by_email(email)
        if not user:
            # Don't reveal whether the email exists
            logger.info("Password reset requested for unknown email")
            return True, "If that email is registered, a reset link has been generated."

        token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires = datetime.now(timezone.utc) + timedelta(hours=RESET_TOKEN_TTL_HOURS)

        user.password_reset_token = token_hash
        user.password_reset_expires = expires
        self.session.add(user)
        await self.session.commit()

        reset_url = f"/reset-password?token={token}"

        # Try to send email if SMTP is configured
        email_sent = await send_email(
            to=user.email,
            subject="GhostForge AI — Password Reset",
            body=(
                f"Hello {user.full_name or user.username},\n\n"
                f"A password reset was requested for your GhostForge AI account.\n\n"
                f"To reset your password, visit:\n{reset_url}\n\n"
                f"This link expires in {RESET_TOKEN_TTL_HOURS} hour(s).\n"
                f"If you did not request this reset, you can safely ignore this email.\n\n"
                f"— GhostForge AI Security Team"
            ),
        )

        if email_sent:
            logger.info("Password reset email sent", extra={"user_id": user.id})
        else:
            logger.warning(
                "Password reset email delivery failed or SMTP not configured",
                extra={"user_id": user.id},
            )

        return True, "If that email is registered, a reset link has been generated."

    async def confirm_reset(self, token: str, new_password: str) -> Tuple[bool, Optional[str]]:
        """Validate a reset token and change the password.

        Returns (success, error_message).
        """
        # Hash the provided token to find the user
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        user = await self.user_repo.get_by_reset_token(token_hash)
        if not user:
            return False, "Invalid or expired reset token."

        # Check expiry (normalize naive SQLite datetimes to UTC)
        if not user.password_reset_expires:
            return False, "Invalid or expired reset token."

        expires_at = user.password_reset_expires
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if datetime.now(timezone.utc) > expires_at:
            # Clear the expired token
            user.password_reset_token = None
            user.password_reset_expires = None
            self.session.add(user)
            await self.session.commit()
            return False, "Reset token has expired. Request a new one."

        # Hash and set the new password
        user.password_hash = password_manager.hash_password(new_password)

        # Clear the reset token
        user.password_reset_token = None
        user.password_reset_expires = None

        # Reset failed login attempts (user may have been locked out)
        user.failed_login_attempts = 0
        user.locked_until = None

        # Revoke all previously issued access/refresh tokens
        user.tokens_valid_after = datetime.now(timezone.utc)

        self.session.add(user)
        await self.session.commit()

        logger.info(f"Password reset completed for user {user.id}")
        return True, None
