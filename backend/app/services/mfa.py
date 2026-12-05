"""Multi-Factor Authentication (MFA) service using TOTP.

Provides TOTP-based MFA using the pyotp library (RFC 6238).
Integrates with the existing User model (mfa_enabled, mfa_secret fields).
"""

import logging
from typing import Optional, Tuple

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.field_encryption import decrypt_field, encrypt_field
from app.models import User
from app.repositories import UserRepository

logger = logging.getLogger(__name__)


class MFAService:
    """TOTP-based MFA operations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.user_repo = UserRepository(session)

    async def generate_secret(self, user: User) -> Tuple[str, str]:
        """Generate a new TOTP secret for a user.

        Returns:
            (secret_key, provisioning_uri) — the raw base32 secret and
            an otpauth:// URI for QR code generation.
        """
        import pyotp
        secret = pyotp.random_base32()
        uri = pyotp.totp.TOTP(secret).provisioning_uri(
            name=user.email,
            issuer_name="GhostForge AI",
        )
        return secret, uri

    @staticmethod
    def encrypt_secret(secret: str) -> str:
        """Encrypt a base32 TOTP secret before database persistence."""
        return encrypt_field(secret, settings.SECRET_KEY)

    @staticmethod
    def _get_plain_secret(user: User) -> Optional[str]:
        """Decrypt the stored MFA secret (with fallback for legacy plaintext secrets)."""
        if not user.mfa_secret:
            return None
        if "." in user.mfa_secret:
            decrypted = decrypt_field(user.mfa_secret, settings.SECRET_KEY)
            if decrypted:
                return decrypted
        return user.mfa_secret

    async def enable(self, user: User, code: str) -> Tuple[bool, Optional[str]]:
        """Verify a TOTP code and enable MFA for the user.

        Returns:
            (success, error_message)
        """
        if user.mfa_enabled:
            return False, "MFA is already enabled"

        plain_secret = self._get_plain_secret(user)
        if not plain_secret:
            return False, "MFA not set up. Generate a secret first."

        import pyotp
        totp = pyotp.TOTP(plain_secret)
        if not totp.verify(code, valid_window=1):
            return False, "Invalid verification code. Try again."

        user.mfa_enabled = True
        self.session.add(user)
        await self.session.commit()
        logger.info("MFA enabled", extra={"user_id": user.id})
        return True, None

    async def disable(self, user: User, code: str) -> Tuple[bool, Optional[str]]:
        """Verify current TOTP code and disable MFA.

        Returns:
            (success, error_message)
        """
        if not user.mfa_enabled:
            return False, "MFA is not enabled"

        plain_secret = self._get_plain_secret(user)
        if not plain_secret:
            return False, "MFA not configured"

        import pyotp
        totp = pyotp.TOTP(plain_secret)
        if not totp.verify(code, valid_window=1):
            return False, "Invalid verification code."

        user.mfa_enabled = False
        user.mfa_secret = None
        self.session.add(user)
        await self.session.commit()
        logger.info("MFA disabled", extra={"user_id": user.id})
        return True, None

    async def verify_code(self, user: User, code: str) -> bool:
        """Verify a TOTP code without modifying state.

        Used during login to validate the MFA code.
        """
        if not user.mfa_enabled:
            return False
        plain_secret = self._get_plain_secret(user)
        if not plain_secret:
            return False

        import pyotp
        totp = pyotp.TOTP(plain_secret)
        return totp.verify(code, valid_window=1)
