"""Expanded integration tests for authentication endpoints.

Covers: MFA setup/verify/disable/challenge, password reset, permissions,
token refresh edge cases, logout edge cases, rate limiting, and error paths.
"""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import User, Organization, OrganizationMember, Role
from app.repositories import UserRepository
from app.core.security import password_manager, jwt_manager
from app.schemas.auth import MFAVerifyRequest

# 8+ chars required by LoginRequest/UserCreate password validator
VALID_PASSWORD = "testpassword123"
WRONG_PASSWORD = "wrongpassword99"
SHORT_PASSWORD = "short"


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ======================================================================
# MFA Setup
# ======================================================================

@pytest.mark.asyncio
class TestMFASetup:

    async def test_setup_success(self, client: AsyncClient, access_token: str, test_user: User):
        response = await client.post(
            "/api/v1/auth/mfa/setup",
            headers=_auth_header(access_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert "secret" in data
        assert "qr_code_url" in data

    async def test_setup_already_enabled(self, client: AsyncClient, db: AsyncSession, test_user: User):
        repo = UserRepository(db)
        test_user.mfa_enabled = True
        test_user.mfa_secret = "TESTSECRET123"
        db.add(test_user)
        await db.commit()

        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        response = await client.post(
            "/api/v1/auth/mfa/setup",
            headers=_auth_header(token),
        )
        assert response.status_code == 400

    async def test_setup_unauthenticated(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/mfa/setup")
        assert response.status_code in (401, 403)

    async def test_setup_invalid_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/mfa/setup",
            headers=_auth_header("invalid_token_here"),
        )
        assert response.status_code == 401

    async def test_setup_nonexistent_user(self, client: AsyncClient, db: AsyncSession):
        """MFA setup with valid token but user not in DB ââ auth dep may reject first."""
        token = jwt_manager.create_access_token(
            data={"sub": "99999", "email": "ghost@test.com"}
        )
        response = await client.post(
            "/api/v1/auth/mfa/setup",
            headers=_auth_header(token),
        )
        assert response.status_code in (401, 404)


# ======================================================================
# MFA Verify
# ======================================================================

@pytest.mark.asyncio
class TestMFAVerify:

    async def test_verify_success(self, client: AsyncClient, db: AsyncSession, test_user: User):
        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        setup_resp = await client.post(
            "/api/v1/auth/mfa/setup",
            headers=_auth_header(token),
        )
        assert setup_resp.status_code == 200

        with patch("app.api.v1.endpoints.auth.MFAService") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.enable = AsyncMock(return_value=(True, None))
            mock_svc_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/auth/mfa/verify",
                json={"code": "123456"},
                headers=_auth_header(token),
            )
            assert response.status_code == 200
            assert response.json()["status"] == "enabled"

    async def test_verify_invalid_code(self, client: AsyncClient, test_user: User):
        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        with patch("app.api.v1.endpoints.auth.MFAService") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.enable = AsyncMock(return_value=(False, "Invalid TOTP code"))
            mock_svc_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/auth/mfa/verify",
                json={"code": "000000"},
                headers=_auth_header(token),
            )
            assert response.status_code == 400

    async def test_verify_unauthenticated(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/mfa/verify",
            json={"code": "123456"},
        )
        assert response.status_code in (401, 403)

    async def test_verify_user_not_found(self, client: AsyncClient, db: AsyncSession):
        token = jwt_manager.create_access_token(
            data={"sub": "99999", "email": "ghost@test.com"}
        )
        response = await client.post(
            "/api/v1/auth/mfa/verify",
            json={"code": "123456"},
            headers=_auth_header(token),
        )
        assert response.status_code in (401, 404)


# ======================================================================
# MFA Disable
# ======================================================================

@pytest.mark.asyncio
class TestMFADisable:

    async def test_disable_success(self, client: AsyncClient, test_user: User):
        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        with patch("app.api.v1.endpoints.auth.MFAService") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.disable = AsyncMock(return_value=(True, None))
            mock_svc_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/auth/mfa/disable",
                json={"code": "123456"},
                headers=_auth_header(token),
            )
            assert response.status_code == 200
            assert response.json()["status"] == "disabled"

    async def test_disable_invalid_code(self, client: AsyncClient, test_user: User):
        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        with patch("app.api.v1.endpoints.auth.MFAService") as mock_svc_cls:
            mock_svc = MagicMock()
            mock_svc.disable = AsyncMock(return_value=(False, "Invalid code"))
            mock_svc_cls.return_value = mock_svc

            response = await client.post(
                "/api/v1/auth/mfa/disable",
                json={"code": "000000"},
                headers=_auth_header(token),
            )
            assert response.status_code == 400

    async def test_disable_unauthenticated(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/mfa/disable",
            json={"code": "123456"},
        )
        assert response.status_code in (401, 403)

    async def test_disable_user_not_found(self, client: AsyncClient, db: AsyncSession):
        token = jwt_manager.create_access_token(
            data={"sub": "99999", "email": "ghost@test.com"}
        )
        response = await client.post(
            "/api/v1/auth/mfa/disable",
            json={"code": "123456"},
            headers=_auth_header(token),
        )
        assert response.status_code in (401, 404)


# ======================================================================
# MFA Challenge (login-time MFA verification)
# ======================================================================

@pytest.mark.asyncio
class TestMFAChallenge:

    async def test_challenge_success(self, client: AsyncClient, db: AsyncSession, test_user: User):
        """Full MFA challenge flow: verify TOTP, then issue tokens."""
        test_user.mfa_enabled = True
        test_user.mfa_secret = "TESTSECRET123"
        db.add(test_user)
        await db.commit()

        # The mfa_challenge endpoint does "from app.services.mfa import MFAService"
        # inside the function body, so we patch at the source module.
        with patch("app.services.mfa.MFAService") as mock_mfa_cls:
            mock_mfa = MagicMock()
            mock_mfa.verify_code = AsyncMock(return_value=True)
            mock_mfa_cls.return_value = mock_mfa

            response = await client.post(
                "/api/v1/auth/mfa/challenge",
                json={
                    "code": "123456",
                    "email": test_user.email,
                    "password": VALID_PASSWORD,
                },
            )
            assert response.status_code == 200
            data = response.json()
            assert "access_token" in data
            assert "refresh_token" in data

    async def test_challenge_invalid_code(self, client: AsyncClient, db: AsyncSession, test_user: User):
        """MFA challenge with wrong TOTP code returns 401."""
        test_user.mfa_enabled = True
        test_user.mfa_secret = "TESTSECRET123"
        db.add(test_user)
        await db.commit()

        with patch("app.services.mfa.MFAService") as mock_mfa_cls:
            mock_mfa = MagicMock()
            mock_mfa.verify_code = AsyncMock(return_value=False)
            mock_mfa_cls.return_value = mock_mfa

            response = await client.post(
                "/api/v1/auth/mfa/challenge",
                json={
                    "code": "999999",
                    "email": test_user.email,
                    "password": VALID_PASSWORD,
                },
            )
            assert response.status_code == 401

    async def test_challenge_mfa_not_enabled(self, client: AsyncClient, test_user: User):
        """MFA challenge when MFA not enabled returns 400."""
        response = await client.post(
            "/api/v1/auth/mfa/challenge",
            json={
                "code": "123456",
                "email": test_user.email,
                "password": VALID_PASSWORD,
            },
        )
        assert response.status_code == 400

    async def test_challenge_wrong_password(self, client: AsyncClient, db: AsyncSession, test_user: User):
        """MFA challenge with correct TOTP but wrong password returns 401."""
        test_user.mfa_enabled = True
        test_user.mfa_secret = "TESTSECRET123"
        db.add(test_user)
        await db.commit()

        with patch("app.services.mfa.MFAService") as mock_mfa_cls:
            mock_mfa = MagicMock()
            mock_mfa.verify_code = AsyncMock(return_value=True)
            mock_mfa_cls.return_value = mock_mfa

            response = await client.post(
                "/api/v1/auth/mfa/challenge",
                json={
                    "code": "123456",
                    "email": test_user.email,
                    "password": WRONG_PASSWORD,
                },
            )
            # MFA passes but AuthService.login_user fails with wrong password
            assert response.status_code == 401

    async def test_challenge_missing_email(self, client: AsyncClient):
        """MFA challenge without email returns 400."""
        response = await client.post(
            "/api/v1/auth/mfa/challenge",
            json={"code": "123456"},
        )
        assert response.status_code == 400


# ======================================================================
# Password Reset
# ======================================================================

@pytest.mark.asyncio
class TestPasswordReset:

    async def test_request_reset_success(self, client: AsyncClient):
        """Password reset request always returns 200 (prevents enumeration)."""
        with patch("app.services.password_reset.PasswordResetService") as mock_svc_cls:
            mock_service = MagicMock()
            mock_service.request_reset = AsyncMock(
                return_value=(True, "If that email exists, a reset link has been sent.")
            )
            mock_svc_cls.return_value = mock_service

            response = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": "user@example.com"},
            )
            assert response.status_code == 200
            assert "message" in response.json()

    async def test_request_reset_nonexistent_email(self, client: AsyncClient):
        """Request for unknown email still returns 200 (prevents enumeration)."""
        with patch("app.services.password_reset.PasswordResetService") as mock_svc_cls:
            mock_service = MagicMock()
            mock_service.request_reset = AsyncMock(
                return_value=(False, "If that email exists, a reset link has been sent.")
            )
            mock_svc_cls.return_value = mock_service

            response = await client.post(
                "/api/v1/auth/password-reset/request",
                json={"email": "nobody@example.com"},
            )
            assert response.status_code == 200

    async def test_request_reset_invalid_email(self, client: AsyncClient):
        """Invalid email format should fail validation."""
        response = await client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "not-an-email"},
        )
        assert response.status_code == 422

    async def test_confirm_reset_success(self, client: AsyncClient):
        """Valid reset token and new password should succeed."""
        with patch("app.services.password_reset.PasswordResetService") as mock_svc_cls:
            mock_service = MagicMock()
            mock_service.confirm_reset = AsyncMock(return_value=(True, None))
            mock_svc_cls.return_value = mock_service

            response = await client.post(
                "/api/v1/auth/password-reset/confirm",
                json={
                    "token": "valid_reset_token_123",
                    "new_password": "NewSecurePass1!",
                },
            )
            assert response.status_code == 200
            assert "reset successfully" in response.json()["message"].lower()

    async def test_confirm_reset_invalid_token(self, client: AsyncClient):
        """Invalid reset token should fail."""
        with patch("app.services.password_reset.PasswordResetService") as mock_svc_cls:
            mock_service = MagicMock()
            mock_service.confirm_reset = AsyncMock(
                return_value=(False, "Invalid or expired reset token")
            )
            mock_svc_cls.return_value = mock_service

            response = await client.post(
                "/api/v1/auth/password-reset/confirm",
                json={
                    "token": "bad_token_here",
                    "new_password": "NewSecurePass1!",
                },
            )
            assert response.status_code == 400

    async def test_confirm_reset_weak_password(self, client: AsyncClient):
        """Weak new password should fail validation."""
        response = await client.post(
            "/api/v1/auth/password-reset/confirm",
            json={
                "token": "some_valid_token",
                "new_password": SHORT_PASSWORD,
            },
        )
        assert response.status_code == 422


# ======================================================================
# Token Refresh expanded
# ======================================================================

@pytest.mark.asyncio
class TestTokenRefreshExpanded:

    async def test_refresh_with_bad_token(self, client: AsyncClient):
        with patch("app.api.v1.endpoints.auth.AuthService") as mock_auth_svc:
            mock_svc = MagicMock()
            mock_svc.refresh_access_token = AsyncMock(
                return_value=(None, "Invalid refresh token")
            )
            mock_auth_svc.return_value = mock_svc

            response = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": "bad_token_here"},
            )
            assert response.status_code == 401

    async def test_refresh_missing_body(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/refresh", json={})
        assert response.status_code == 422

    async def test_refresh_empty_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": ""},
        )
        assert response.status_code == 401


# ======================================================================
# Logout expanded
# ======================================================================

@pytest.mark.asyncio
class TestLogoutExpanded:

    async def test_logout_missing_jti(self, client: AsyncClient):
        """Token without jti should be rejected at auth layer (401)."""
        import jwt as pyjwt
        from datetime import datetime, timedelta, timezone
        from app.core.config import settings

        expire = datetime.now(timezone.utc) + timedelta(minutes=30)
        payload = {"sub": "1", "email": "test@test.com", "exp": expire}
        token_no_jti = pyjwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

        response = await client.post(
            "/api/v1/auth/logout",
            headers=_auth_header(token_no_jti),
        )
        # Auth dep may reject before endpoint checks jti
        assert response.status_code in (400, 401)

    async def test_logout_malformed_auth_header(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": "not_bearer_format"},
        )
        assert response.status_code == 401

    async def test_logout_success_and_revoked(
        self, client: AsyncClient, db: AsyncSession, test_user: User
    ):
        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email}
        )
        resp = await client.post(
            "/api/v1/auth/logout",
            headers=_auth_header(token),
        )
        assert resp.status_code == 204

        me_resp = await client.get(
            "/api/v1/auth/me",
            headers=_auth_header(token),
        )
        assert me_resp.status_code == 401


# ======================================================================
# Current User expanded
# ======================================================================

@pytest.mark.asyncio
class TestCurrentUserExpanded:

    async def test_me_nonexistent_user(self, client: AsyncClient, db: AsyncSession):
        """Valid token with nonexistent user id."""
        token = jwt_manager.create_access_token(
            data={"sub": "99999", "email": "deleted@test.com"}
        )
        response = await client.get(
            "/api/v1/auth/me",
            headers=_auth_header(token),
        )
        assert response.status_code in (401, 404)

    async def test_me_missing_sub(self, client: AsyncClient):
        """Token without sub claim should fail."""
        import jwt as pyjwt
        from datetime import datetime, timedelta, timezone
        from app.core.config import settings
        import uuid

        expire = datetime.now(timezone.utc) + timedelta(minutes=30)
        payload = {"email": "test@test.com", "exp": expire, "jti": str(uuid.uuid4())}
        token_no_sub = pyjwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

        response = await client.get(
            "/api/v1/auth/me",
            headers=_auth_header(token_no_sub),
        )
        assert response.status_code == 401

    async def test_me_invalid_user_id(self, client: AsyncClient):
        """Token with non-numeric sub should fail."""
        import jwt as pyjwt
        from datetime import datetime, timedelta, timezone
        from app.core.config import settings
        import uuid

        expire = datetime.now(timezone.utc) + timedelta(minutes=30)
        payload = {
            "sub": "not_a_number",
            "email": "test@test.com",
            "exp": expire,
            "jti": str(uuid.uuid4()),
        }
        token = pyjwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

        response = await client.get(
            "/api/v1/auth/me",
            headers=_auth_header(token),
        )
        assert response.status_code == 401


# ======================================================================
# User Permissions
# ======================================================================

@pytest.mark.asyncio
class TestUserPermissions:

    async def test_permissions_no_orgs(self, client: AsyncClient, access_token: str):
        response = await client.get(
            "/api/v1/auth/me/permissions",
            headers=_auth_header(access_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data
        assert "is_superuser" in data
        assert "organizations" in data

    async def test_permissions_with_orgs(
        self, client: AsyncClient, db: AsyncSession,
        test_user: User, test_organization, test_role
    ):
        from app.models.organization import OrganizationMember
        member = OrganizationMember(
            user_id=test_user.id,
            organization_id=test_organization.id,
            role_id=test_role.id,
        )
        db.add(member)
        await db.commit()

        token = jwt_manager.create_access_token(
            data={"sub": str(test_user.id), "email": test_user.email, "is_superuser": False}
        )
        response = await client.get(
            "/api/v1/auth/me/permissions",
            headers=_auth_header(token),
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["organizations"]) >= 1

    async def test_permissions_superuser(self, client: AsyncClient, db: AsyncSession):
        repo = UserRepository(db)
        su = await repo.create({
            "email": "admin@test.com",
            "username": "adminuser",
            "full_name": "Admin",
            "password_hash": password_manager.hash_password(VALID_PASSWORD),
            "is_active": True,
            "is_superuser": True,
        })
        token = jwt_manager.create_access_token(
            data={"sub": str(su.id), "email": su.email, "is_superuser": True}
        )
        response = await client.get(
            "/api/v1/auth/me/permissions",
            headers=_auth_header(token),
        )
        assert response.status_code == 200
        assert response.json()["is_superuser"] is True

    async def test_permissions_unauthenticated(self, client: AsyncClient):
        response = await client.get("/api/v1/auth/me/permissions")
        assert response.status_code in (401, 403)

    async def test_permissions_invalid_token(self, client: AsyncClient):
        response = await client.get(
            "/api/v1/auth/me/permissions",
            headers=_auth_header("bad_token"),
        )
        assert response.status_code == 401


# ======================================================================
# Login / Register Edge Cases
# ======================================================================

@pytest.mark.asyncio
class TestLoginExpanded:

    async def test_login_missing_fields(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/login", json={})
        assert response.status_code == 422

    async def test_login_empty_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "", "password": VALID_PASSWORD},
        )
        assert response.status_code == 422

    async def test_login_short_password(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "test@example.com", "password": SHORT_PASSWORD},
        )
        assert response.status_code == 422

    async def test_login_inactive_user(self, client: AsyncClient, db: AsyncSession, test_user: User):
        test_user.is_active = False
        db.add(test_user)
        await db.commit()

        response = await client.post(
            "/api/v1/auth/login",
            json={"email": test_user.email, "password": VALID_PASSWORD},
        )
        assert response.status_code == 401  # inactive user rejected by auth check


@pytest.mark.asyncio
class TestRegisterExpanded:

    async def test_register_duplicate_username(self, client: AsyncClient, test_user: User):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": test_user.username,
                "email": "different@example.com",
                "password": VALID_PASSWORD,
                "full_name": "Another",
            },
        )
        assert response.status_code == 400  # Duplicate handled as business logic error

    async def test_register_missing_fields(self, client: AsyncClient):
        response = await client.post("/api/v1/auth/register", json={})
        assert response.status_code == 422

    async def test_register_invalid_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "newuser99",
                "email": "not-email",
                "password": VALID_PASSWORD,
                "full_name": "Test",
            },
        )
        assert response.status_code == 422

    async def test_register_short_username(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "ab",
                "email": "test99@example.com",
                "password": VALID_PASSWORD,
                "full_name": "Test",
            },
        )
        assert response.status_code == 422
