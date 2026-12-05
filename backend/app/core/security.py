"""Security utilities for GhostForge AI backend."""

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any
from uuid import uuid4

import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError

from app.core.config import settings

logger = logging.getLogger(__name__)

class PasswordManager:
    """Manager for password-related operations."""

    @staticmethod
    def hash_password(password: str) -> str:
        """
        Hash a password using bcrypt.

        Args:
            password: The password to hash

        Returns:
            Hashed password (string)
        """
        return bcrypt.hashpw(
            password.encode("utf-8"), bcrypt.gensalt()
        ).decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """
        Verify a password against a bcrypt hash.

        Args:
            plain_password: The plain password to verify
            hashed_password: The hashed bcrypt string

        Returns:
            True if password matches, False otherwise
        """
        if not hashed_password:
            return False
        try:
            return bcrypt.checkpw(
                plain_password.encode("utf-8"),
                hashed_password.encode("utf-8"),
            )
        except Exception as e:
            logger.error(f"Password verification failed: {str(e)}")
            return False


class JWTManager:
    """Manager for JWT token generation and validation."""

    @staticmethod
    def create_access_token(
        data: Dict[str, Any],
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """
        Create a JWT access token.

        Args:
            data: Data to encode in the token
            expires_delta: Custom expiration time

        Returns:
            JWT access token
        """
        now = datetime.now(timezone.utc)
        to_encode = data.copy()

        if expires_delta:
            expire = now + expires_delta
        else:
            expire = now + timedelta(
                minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
            )

        to_encode.update(
            {
                "exp": expire,
                "iat": now.timestamp(),
                "jti": str(uuid4()),
                "type": "access",
            }
        )

        try:
            encoded_jwt = jwt.encode(
                to_encode,
                settings.SECRET_KEY,
                algorithm=settings.ALGORITHM,
            )
            return encoded_jwt
        except Exception as e:
            logger.error(f"Failed to create access token: {str(e)}")
            raise

    @staticmethod
    def create_refresh_token(
        data: Dict[str, Any],
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """
        Create a JWT refresh token.

        Args:
            data: Data to encode in the token
            expires_delta: Custom expiration time (default: 7 days)

        Returns:
            JWT refresh token
        """
        now = datetime.now(timezone.utc)
        to_encode = data.copy()

        if expires_delta:
            expire = now + expires_delta
        else:
            expire = now + timedelta(days=7)

        to_encode.update(
            {
                "exp": expire,
                "iat": now.timestamp(),
                "jti": str(uuid4()),
                "type": "refresh",
            }
        )

        try:
            encoded_jwt = jwt.encode(
                to_encode,
                settings.SECRET_KEY,
                algorithm=settings.ALGORITHM,
            )
            return encoded_jwt
        except Exception as e:
            logger.error(f"Failed to create refresh token: {str(e)}")
            raise

    @staticmethod
    def create_mfa_challenge_token(
        data: Dict[str, Any],
        expires_delta: Optional[timedelta] = None,
    ) -> str:
        """Create a short-lived single-purpose JWT for completing an MFA login challenge."""
        now = datetime.now(timezone.utc)
        to_encode = data.copy()
        expire = now + (expires_delta or timedelta(minutes=5))
        to_encode.update(
            {
                "exp": expire,
                "iat": now.timestamp(),
                "jti": str(uuid4()),
                "type": "mfa_challenge",
            }
        )
        return jwt.encode(
            to_encode,
            settings.SECRET_KEY,
            algorithm=settings.ALGORITHM,
        )

    @staticmethod
    def decode_token(token: str) -> Optional[Dict[str, Any]]:
        """
        Decode and validate a JWT token.

        Args:
            token: The JWT token to decode

        Returns:
            Decoded token data or None if invalid
        """
        try:
            payload = jwt.decode(
                token,
                settings.SECRET_KEY,
                algorithms=[settings.ALGORITHM],
            )
            return payload
        except InvalidTokenError as e:
            logger.error(f"Failed to decode token: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error decoding token: {str(e)}")
            return None


# Instantiate managers
password_manager = PasswordManager()
jwt_manager = JWTManager()

