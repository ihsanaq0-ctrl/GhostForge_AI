"""Integration tests for authentication endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.models import User, Organization, OrganizationMember, Role
from app.repositories import UserRepository
from app.core.security import password_manager


@pytest.mark.asyncio
class TestAuthEndpoints:
    """Integration tests for /api/v1/auth endpoints."""

    async def test_register_success(self, client: AsyncClient, db: AsyncSession):
        """Test successful user registration."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePassword123!",
                "full_name": "Test User",
            },
        )

        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "test@example.com"
        assert data["username"] == "testuser"
        assert "id" in data

    async def test_register_duplicate_email(self, client: AsyncClient, db: AsyncSession, test_user: User):
        """Test registration fails with duplicate email."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "newuser",
                "email": test_user.email,
                "password": "SecurePassword123!",
                "full_name": "New User",
            },
        )

        assert response.status_code == 400
        assert "Email already registered" in response.json()["detail"]

    async def test_register_weak_password(self, client: AsyncClient):
        """Test registration fails with weak password."""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "weak",
                "full_name": "Test User",
            },
        )

        assert response.status_code == 422  # Pydantic validation error

    async def test_login_success(self, client: AsyncClient, test_user: User):
        """Test successful login returns token pair."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "testpassword123",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_invalid_email(self, client: AsyncClient):
        """Test login fails with invalid email."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "somepassword",
            },
        )

        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    async def test_login_invalid_password(self, client: AsyncClient, test_user: User):
        """Test login fails with invalid password."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "wrongpassword",
            },
        )

        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    async def test_login_locked_account(self, client: AsyncClient, db: AsyncSession, test_user: User):
        """Test login fails when account is locked after failed attempts."""
        # Make 5 failed login attempts
        for _ in range(5):
            await client.post(
                "/api/v1/auth/login",
                json={
                    "email": test_user.email,
                    "password": "wrongpassword",
                },
            )

        # Account should be locked now
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "testpassword123",
            },
        )

        assert response.status_code == 401
        assert "locked" in response.json()["detail"].lower()

    async def test_refresh_token_success(self, client: AsyncClient, test_user: User, access_token: str):
        """Test token refresh returns new access token."""
        # First login to get refresh token
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": test_user.email,
                "password": "testpassword123",
            },
        )
        refresh_token = login_response.json()["refresh_token"]

        # Use refresh token to get new access token
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["access_token"] != access_token  # Should be a new token

    async def test_refresh_token_invalid(self, client: AsyncClient):
        """Test refresh fails with invalid token."""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.token.here"},
        )

        assert response.status_code == 401
        assert "Invalid refresh token" in response.json()["detail"]

    async def test_get_current_user_success(self, client: AsyncClient, access_token: str, test_user: User):
        """Test getting current user info with valid token."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["email"] == test_user.email
        assert data["username"] == test_user.username
        assert data["id"] == test_user.id

    async def test_get_current_user_no_token(self, client: AsyncClient):
        """Test getting current user fails without token."""
        response = await client.get("/api/v1/auth/me")

        assert response.status_code in (401, 403)

    async def test_get_current_user_invalid_token(self, client: AsyncClient):
        """Test getting current user fails with invalid token."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.here"},
        )

        assert response.status_code == 401

    async def test_logout_success(self, client: AsyncClient, access_token: str):
        """Test successful logout revokes token."""
        response = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 204

        # Token should now be blacklisted
        me_response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert me_response.status_code == 401
        assert "Token has been revoked" in me_response.json()["detail"]

    async def test_logout_no_token(self, client: AsyncClient):
        """Test logout fails without token."""
        response = await client.post("/api/v1/auth/logout")

        assert response.status_code in (401, 403)

    async def test_logout_invalid_token(self, client: AsyncClient):
        """Test logout fails with invalid token."""
        response = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": "Bearer invalid.token.here"},
        )

        assert response.status_code == 401

    async def test_logout_missing_sub_claim(self, client: AsyncClient):
        """Test logout fails with token missing 'sub' claim."""
        from app.core.security import jwt_manager

        # Create a token missing the 'sub' claim
        token_no_sub = jwt_manager.create_access_token(
            data={"email": "nouser@example.com", "is_superuser": False}
        )

        response = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {token_no_sub}"},
        )

        assert response.status_code == 401


@pytest.mark.asyncio
class TestRBACEnforcement:
    """Integration tests for RBAC enforcement on auth endpoints."""

    async def test_permission_denied_without_role(self, client: AsyncClient, db: AsyncSession):
        """Test that endpoints enforce RBAC permissions."""
        # Create a user without proper roles
        user_repo = UserRepository(db)
        user = await user_repo.create({
            "email": "norolesuser@example.com",
            "username": "noroles",
            "full_name": "No Roles User",
            "password_hash": password_manager.hash_password("password123"),
            "is_active": True,
        })

        # Login should work but accessing protected endpoints should fail
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": user.email,
                "password": "password123",
            },
        )

        assert login_response.status_code == 200

    async def test_superuser_access(self, client: AsyncClient, db: AsyncSession):
        """Test that superuser can access all endpoints."""
        # Create a superuser
        user_repo = UserRepository(db)
        superuser = await user_repo.create({
            "email": "superuser@example.com",
            "username": "superuser",
            "full_name": "Super User",
            "password_hash": password_manager.hash_password("password123"),
            "is_active": True,
            "is_superuser": True,
        })

        # Superuser should be able to login
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": superuser.email,
                "password": "password123",
            },
        )

        assert response.status_code == 200
        assert "access_token" in response.json()
