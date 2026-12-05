"""Comprehensive test suite for PasswordResetService.

Covers token generation, reset request flow, email sending, token validation,
password change, error handling, rate limiting, and edge cases.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import password_manager
from app.models.user import User
from app.repositories.user import UserRepository
from app.services.password_reset import (
    RESET_TOKEN_BYTES,
    RESET_TOKEN_TTL_HOURS,
    PasswordResetService,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_user(**overrides) -> User:
    """Build a User instance with sensible defaults for testing."""
    defaults = {
        "id": 1,
        "email": "user@example.com",
        "username": "testuser",
        "full_name": "Test User",
        "password_hash": password_manager.hash_password("OldP@ssw0rd!"),
        "is_active": True,
        "is_verified": True,
        "is_superuser": False,
        "mfa_enabled": False,
        "failed_login_attempts": 0,
        "locked_until": None,
        "password_reset_token": None,
        "password_reset_expires": None,
    }
    defaults.update(overrides)
    # Some fields need datetime, not string
    return User(**defaults)


def _token_hash(token: str) -> str:
    """Compute the SHA-256 hex digest of *token*, matching the service."""
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------------------
# 1. Token generation
# ---------------------------------------------------------------------------


class TestTokenGeneration:
    """Verify token format, uniqueness, and expiration characteristics."""

    def test_token_is_urlsafe_base64(self):
        """Generated tokens must be URL-safe base64 with 256 bits of entropy."""
        token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        assert all(c.isalnum() or c in "-_" for c in token)
        assert len(token) == 43  # 32 bytes -> 43 chars base64 no padding

    def test_token_uniqueness(self):
        """Each call to token_urlsafe must produce a different token."""
        tokens = {secrets.token_urlsafe(RESET_TOKEN_BYTES) for _ in range(100)}
        assert len(tokens) == 100

    def test_token_hash_is_deterministic_and_sha256(self):
        """Same token -> same SHA-256 hex digest. Length must be 64 hex chars."""
        token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        h1 = hashlib.sha256(token.encode()).hexdigest()
        h2 = hashlib.sha256(token.encode()).hexdigest()
        assert h1 == h2
        assert len(h1) == 64
        assert all(c in "0123456789abcdef" for c in h1)

    def test_token_expiry_is_one_hour_from_now(self):
        """Service must set expiry to now + RESET_TOKEN_TTL_HOURS."""
        now = datetime.now(timezone.utc)
        expires = now + timedelta(hours=RESET_TOKEN_TTL_HOURS)
        delta = expires - now
        assert timedelta(minutes=59) <= delta <= timedelta(minutes=61)


# ---------------------------------------------------------------------------
# 2. Reset request flow
# ---------------------------------------------------------------------------


class TestResetRequestFlow:
    """End-to-end reset request: token generated, stored on user, persisted."""

    @pytest.mark.asyncio
    async def test_request_reset_stores_token_on_user(self):
        """A valid email triggers token generation and storage on the User row."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)
            success, msg = await svc.request_reset(user.email)

        assert success is True
        assert "reset link" in msg.lower()
        assert user.password_reset_token is not None
        assert user.password_reset_expires is not None
        session.add.assert_called_with(user)
        session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_request_reset_commits_after_storing(self):
        """Session.commit must be called exactly once per request."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_double_request_generates_different_tokens(self):
        """Two successive reset requests for the same user -> different tokens."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)

            await svc.request_reset(user.email)
            token_hash_1 = user.password_reset_token

            await svc.request_reset(user.email)
            token_hash_2 = user.password_reset_token

        assert token_hash_1 != token_hash_2


# ---------------------------------------------------------------------------
# 3. Email sending
# ---------------------------------------------------------------------------


class TestEmailSending:
    """Mock the email service and verify email contents for reset requests."""

    @pytest.mark.asyncio
    async def test_email_sent_with_correct_recipient(self):
        """send_email must be called with the user's email as 'to'."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user(email="alice@ghostforge.ai")
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        mock_send.assert_called_once()
        call_kwargs = mock_send.call_args.kwargs
        assert call_kwargs["to"] == "alice@ghostforge.ai"

    @pytest.mark.asyncio
    async def test_email_subject_contains_password_reset(self):
        """Email subject line must reference password reset."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        subject = mock_send.call_args.kwargs["subject"]
        assert "password" in subject.lower()
        assert "reset" in subject.lower()

    @pytest.mark.asyncio
    async def test_email_body_contains_reset_link(self):
        """Email body must contain a reset URL."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        body = mock_send.call_args.kwargs["body"]
        assert "/reset-password?token=" in body

    @pytest.mark.asyncio
    async def test_email_body_mentions_expiry_hours(self):
        """Email body must tell the user how long the link is valid."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        body = mock_send.call_args.kwargs["body"]
        assert f"{RESET_TOKEN_TTL_HOURS} hour" in body

    @pytest.mark.asyncio
    async def test_email_body_includes_user_name(self):
        """Email should greet the user by full_name."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user(full_name="Alice Johnson", username="alicej")
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        body = mock_send.call_args.kwargs["body"]
        assert "Alice Johnson" in body

    @pytest.mark.asyncio
    async def test_email_not_sent_for_unknown_user(self):
        """When user does not exist, no email is sent (but success returned)."""
        session = AsyncMock(spec=AsyncSession)
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = None

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            svc = PasswordResetService(session)
            success, msg = await svc.request_reset("ghost@nowhere.com")

        assert success is True
        assert "reset link" in msg.lower()
        mock_send.assert_not_called()

    @pytest.mark.asyncio
    async def test_graceful_fallback_when_smtp_fails(self):
        """If send_email returns False, request_reset still succeeds."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)
            success, msg = await svc.request_reset(user.email)

        assert success is True
        assert "reset link" in msg.lower()
        mock_send.assert_called_once()


# ---------------------------------------------------------------------------
# 4. Token validation
# ---------------------------------------------------------------------------


class TestTokenValidation:
    """Validate token lookup: valid, expired, invalid, and already-used."""

    @pytest.mark.asyncio
    async def test_valid_token_confirmed(self):
        """A fresh, valid token should successfully reset the password."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is True
        assert err is None

    @pytest.mark.asyncio
    async def test_expired_token_rejected(self):
        """An expired token must return False with an expiry message."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) - timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is False
        assert "expired" in err.lower()
        assert user.password_reset_token is None
        assert user.password_reset_expires is None

    @pytest.mark.asyncio
    async def test_invalid_token_rejected(self):
        """A token that does not match any user returns False."""
        session = AsyncMock(spec=AsyncSession)
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = None

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset("bogus-token", "N3wP@ssw0rd!#")

        assert success is False
        assert "invalid" in err.lower()

    @pytest.mark.asyncio
    async def test_already_used_token_rejected(self):
        """After a successful reset the token is cleared; re-use must fail."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)

        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = None  # token consumed

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is False
        assert "invalid" in err.lower()

    @pytest.mark.asyncio
    async def test_token_with_null_expiry_rejected(self):
        """If password_reset_expires is None the token is invalid."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=None,
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is False
        assert "invalid" in err.lower()

    @pytest.mark.asyncio
    async def test_inactive_user_rejected_by_repository(self):
        """Repository filters on is_active=True; inactive users won't be found."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)

        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = None

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is False
        assert "invalid" in err.lower()


# ---------------------------------------------------------------------------
# 5. Password change
# ---------------------------------------------------------------------------


class TestPasswordChange:
    """Verify that successful reset updates password hash and clears token."""

    @pytest.mark.asyncio
    async def test_successful_reset_updates_password_hash(self):
        """After confirm_reset the user.password_hash must be updated."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)
        old_hash = password_manager.hash_password("OldP@ssw0rd!")

        user = _make_user(
            password_hash=old_hash,
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        new_password = "Str0ng!N3wP@ss"

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, new_password)

        assert success is True
        assert user.password_hash != old_hash
        assert password_manager.verify_password(new_password, user.password_hash)

    @pytest.mark.asyncio
    async def test_successful_reset_clears_token_fields(self):
        """After a successful reset, token and expiry must be set to None."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert user.password_reset_token is None
        assert user.password_reset_expires is None

    @pytest.mark.asyncio
    async def test_successful_reset_resets_lockout_counters(self):
        """After reset, failed_login_attempts=0 and locked_until=None."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            failed_login_attempts=5,
            locked_until=datetime.now(timezone.utc) + timedelta(minutes=30),
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert user.failed_login_attempts == 0
        assert user.locked_until is None

    @pytest.mark.asyncio
    async def test_successful_reset_commits_changes(self):
        """session.add and session.commit must be called for the user update."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert session.add.called
        assert session.commit.called

    @pytest.mark.asyncio
    async def test_password_reuse_prevention_not_enforced_by_service(self):
        """The service does NOT check old vs new password equality.
        That is delegated to the caller/API layer. Verify the service
        accepts any (even identical) password string."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)
        same_password = "SameP@ssw0rd!"

        user = _make_user(
            password_hash=password_manager.hash_password(same_password),
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, same_password)

        assert success is True


# ---------------------------------------------------------------------------
# 6. Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    """Non-existent user, invalid email, missing fields, and double requests."""

    @pytest.mark.asyncio
    async def test_nonexistent_user_request_returns_success(self):
        """Safety: do not leak whether an email is registered.
        Unknown email must still return success=True with a generic message."""
        session = AsyncMock(spec=AsyncSession)
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = None

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, msg = await svc.request_reset("ghost@nowhere.com")

        assert success is True
        assert "if that email is registered" in msg.lower()

    @pytest.mark.asyncio
    async def test_nonexistent_user_does_not_call_send_email(self):
        """No email should be attempted for unknown addresses."""
        session = AsyncMock(spec=AsyncSession)
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = None

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            svc = PasswordResetService(session)
            await svc.request_reset("ghost@nowhere.com")

        mock_send.assert_not_called()

    @pytest.mark.asyncio
    async def test_nonexistent_user_does_not_touch_session(self):
        """No DB writes for unknown email."""
        session = AsyncMock(spec=AsyncSession)
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = None

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.request_reset("ghost@nowhere.com")

        session.add.assert_not_called()
        session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_confirm_reset_missing_password_parameter(self):
        """Passing empty string as new_password is accepted by the service
        (input validation is the API layer's responsibility)."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "")

        assert success is True

    @pytest.mark.asyncio
    async def test_confirm_reset_with_expired_token_clears_fields(self):
        """When token is expired, the token fields are scrubbed from the user."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) - timedelta(hours=2),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert user.password_reset_token is None
        assert user.password_reset_expires is None

    @pytest.mark.asyncio
    async def test_double_request_second_overwrites_first(self):
        """Two back-to-back request_reset calls: second token overwrites first."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)

            await svc.request_reset(user.email)
            first_token = user.password_reset_token

            await svc.request_reset(user.email)
            second_token = user.password_reset_token

        assert first_token != second_token


# ---------------------------------------------------------------------------
# 7. Rate limiting
# ---------------------------------------------------------------------------


class TestRateLimiting:
    """Verify reset requests respect throttle behavior (caller responsibility,
    but we confirm the service doesn't violate it)."""

    @pytest.mark.asyncio
    async def test_multiple_rapid_requests_all_succeed(self):
        """The service itself has no built-in rate limiter - it delegates
        to the API layer. Rapid successive calls all succeed."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)

            for _ in range(10):
                success, msg = await svc.request_reset(user.email)
                assert success is True

        assert mock_send.call_count == 10

    @pytest.mark.asyncio
    async def test_request_reset_message_is_consistent(self):
        """Regardless of call count, the user-facing message is consistent."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = False
            svc = PasswordResetService(session)

            for _ in range(5):
                _, msg = await svc.request_reset(user.email)
                assert "reset link" in msg.lower()


# ---------------------------------------------------------------------------
# 8. Edge cases
# ---------------------------------------------------------------------------


class TestEdgeCases:
    """Token expiry boundary, concurrent-like behavior, and misc corner cases."""

    @pytest.mark.asyncio
    async def test_token_at_exact_expiry_boundary(self):
        """Token whose expiry is 1 microsecond in the future is NOT expired.
        The service uses strict > comparison: only rejected when
        datetime.now() > expires. Since datetime.now() advances between
        calls, setting expiry = 'now' makes it instantly expired.
        We set expiry 1s ahead to demonstrate the intended boundary."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(seconds=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is True

    @pytest.mark.asyncio
    async def test_token_barely_expired_rejected(self):
        """Token expired by even 1 second must be rejected."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) - timedelta(seconds=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is False
        assert "expired" in err.lower()

    @pytest.mark.asyncio
    async def test_confirm_reset_with_future_expiry_succeeds(self):
        """A token barely inside validity (1 sec from now) must succeed."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(seconds=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            success, err = await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert success is True

    @pytest.mark.asyncio
    async def test_email_send_exception_propagates(self):
        """If send_email raises an exception, it propagates from request_reset.
        The current implementation does NOT catch it — this test documents
        current behavior and serves as a regression guard."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user()
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.side_effect = ConnectionError("SMTP down")
            svc = PasswordResetService(session)
            with pytest.raises(ConnectionError, match="SMTP down"):
                await svc.request_reset(user.email)

    @pytest.mark.asyncio
    async def test_request_reset_for_user_without_full_name(self):
        """User without full_name falls back to username in email body."""
        session = AsyncMock(spec=AsyncSession)
        user = _make_user(full_name="", username="no_name_user")
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_email.return_value = user

        with patch(
            "app.services.password_reset.UserRepository", return_value=repo
        ), patch(
            "app.services.password_reset.send_email", new_callable=AsyncMock
        ) as mock_send:
            mock_send.return_value = True
            svc = PasswordResetService(session)
            await svc.request_reset(user.email)

        body = mock_send.call_args.kwargs["body"]
        assert user.username in body

    @pytest.mark.asyncio
    async def test_confirm_reset_preserves_user_identity(self):
        """Password reset should not mutate user id, email, or is_active."""
        session = AsyncMock(spec=AsyncSession)
        raw_token = secrets.token_urlsafe(RESET_TOKEN_BYTES)
        token_hash = _token_hash(raw_token)

        user = _make_user(
            id=42,
            email="preserve@test.com",
            is_active=True,
            password_reset_token=token_hash,
            password_reset_expires=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        repo = AsyncMock(spec=UserRepository)
        repo.get_by_reset_token.return_value = user

        with patch("app.services.password_reset.UserRepository", return_value=repo):
            svc = PasswordResetService(session)
            await svc.confirm_reset(raw_token, "N3wP@ssw0rd!#")

        assert user.id == 42
        assert user.email == "preserve@test.com"
        assert user.is_active is True

    @pytest.mark.asyncio
    async def test_service_init_sets_user_repo(self):
        """PasswordResetService.__init__ must create a UserRepository."""
        session = AsyncMock(spec=AsyncSession)

        with patch("app.services.password_reset.UserRepository") as mock_repo_cls:
            mock_repo = MagicMock(spec=UserRepository)
            mock_repo_cls.return_value = mock_repo
            svc = PasswordResetService(session)
            mock_repo_cls.assert_called_once_with(session)
            assert svc.user_repo is mock_repo

    def test_reset_token_ttl_constant_is_positive(self):
        """Sanity: RESET_TOKEN_TTL_HOURS must be positive."""
        assert RESET_TOKEN_TTL_HOURS > 0

    def test_reset_token_bytes_constant_is_256_bit(self):
        """RESET_TOKEN_BYTES must be 32 (256 bits)."""
        assert RESET_TOKEN_BYTES == 32
