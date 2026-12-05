"""Tests verifying Phase A4 authentication, MFA, session revocation, and WebSocket auth hardening."""

from datetime import datetime, timedelta, timezone
import pyotp
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.testclient import TestClient

from app.core.limiter import limiter
from app.core.security import jwt_manager, password_manager
from app.main import app
from app.models import AuditLog, Organization, OrganizationMember, OrganizationRole, Role, User
from app.repositories.token_blacklist import TokenBlacklistRepository
from app.services.password_reset import PasswordResetService


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Reset in-memory slowapi counters so rapid test logins do not hit 429."""
    try:
        limiter._storage.reset()
    except Exception:
        pass
    yield


async def _seed_user_with_org(
    db: AsyncSession,
    *,
    email: str = "a4user@example.com",
    username: str = "a4user",
    password: str = "StrongPass123!",
) -> tuple[User, Organization]:
    user = User(
        email=email,
        username=username,
        full_name="A4 User",
        password_hash=password_manager.hash_password(password),
        is_active=True,
        is_verified=True,
        is_superuser=False,
    )
    org = Organization(name=f"Org-{username}", slug=f"org-{username}")
    db.add_all([user, org])
    await db.flush()

    role = (await db.execute(select(Role).where(Role.name == "Organization Admin"))).scalar_one_or_none()
    if role is None:
        role = Role(name="Organization Admin", description="Admin", is_system=True)
        db.add(role)
        await db.flush()

    org_role = OrganizationRole(name="Organization Admin", organization_id=org.id, role_id=role.id)
    db.add(org_role)
    await db.flush()

    member = OrganizationMember(user_id=user.id, organization_id=org.id, role_id=org_role.id)
    db.add(member)
    await db.commit()
    await db.refresh(user)
    return user, org


@pytest.mark.asyncio
async def test_mfa_secret_encrypted_at_rest_and_login_requires_challenge(
    client: AsyncClient, db: AsyncSession
):
    user, _ = await _seed_user_with_org(db, email="mfa@example.com", username="mfauser")

    login1 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login1.status_code == 200
    access1 = login1.json()["access_token"]

    setup = await client.post(
        "/api/v1/auth/mfa/setup",
        headers={"Authorization": f"Bearer {access1}"},
    )
    assert setup.status_code == 200
    plain_secret = setup.json()["secret"]

    await db.refresh(user)
    assert user.mfa_secret is not None
    assert user.mfa_secret != plain_secret  # encrypted, never plaintext in DB
    assert "." in user.mfa_secret

    totp = pyotp.TOTP(plain_secret)
    verify = await client.post(
        "/api/v1/auth/mfa/verify",
        headers={"Authorization": f"Bearer {access1}"},
        json={"code": totp.now()},
    )
    assert verify.status_code == 200

    # Login now MUST NOT return access_token directly; must return MFA challenge
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login2.status_code == 200
    body2 = login2.json()
    assert body2.get("mfa_required") is True
    assert "access_token" not in body2
    mfa_token = body2["mfa_token"]

    # Wrong code fails
    bad = await client.post(
        "/api/v1/auth/mfa/challenge",
        json={"code": "000000" if totp.now() != "000000" else "111111", "mfa_token": mfa_token},
    )
    assert bad.status_code == 401

    # Valid code succeeds once and replay is rejected
    ok = await client.post(
        "/api/v1/auth/mfa/challenge",
        json={"code": totp.now(), "mfa_token": mfa_token},
    )
    assert ok.status_code == 200
    assert "access_token" in ok.json()
    assert "refresh_token" in ok.json()

    replay = await client.post(
        "/api/v1/auth/mfa/challenge",
        json={"code": totp.now(), "mfa_token": mfa_token},
    )
    assert replay.status_code == 401


@pytest.mark.asyncio
async def test_token_type_confusion_and_live_user_checks(client: AsyncClient, db: AsyncSession):
    user, _ = await _seed_user_with_org(db, email="types@example.com", username="typeuser")
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]
    refresh = login.json()["refresh_token"]

    # Refresh token MUST NOT work as Bearer token
    me_with_refresh = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {refresh}"},
    )
    assert me_with_refresh.status_code == 401

    # Access token MUST NOT work on /auth/refresh
    refresh_with_access = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": access},
    )
    assert refresh_with_access.status_code == 401

    # Locking user immediately invalidates active access token
    user.locked_until = datetime.now(timezone.utc) + timedelta(minutes=10)
    db.add(user)
    await db.commit()
    locked_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert locked_resp.status_code == 401

    # Deactivating user also invalidates active access token
    user.locked_until = None
    user.is_active = False
    db.add(user)
    await db.commit()
    disabled_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access}"},
    )
    assert disabled_resp.status_code == 401


@pytest.mark.asyncio
async def test_logout_and_password_reset_revoke_existing_sessions(
    client: AsyncClient, db: AsyncSession
):
    user, _ = await _seed_user_with_org(db, email="revoke@example.com", username="revokeuser")
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    access1 = login.json()["access_token"]
    refresh1 = login.json()["refresh_token"]

    # Logout passing refresh_token revokes BOTH access and refresh tokens
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {access1}"},
        json={"refresh_token": refresh1},
    )
    assert logout_resp.status_code == 204

    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access1}"})).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})).status_code == 401

    # Re-login and verify password reset revokes all active access & refresh tokens
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login2.status_code == 200
    access2 = login2.json()["access_token"]
    refresh2 = login2.json()["refresh_token"]

    import hashlib, secrets
    raw_reset = secrets.token_urlsafe(32)
    user.password_reset_token = hashlib.sha256(raw_reset.encode()).hexdigest()
    # Store naive datetime to mimic SQLite strip-tz behavior
    user.password_reset_expires = (datetime.now(timezone.utc) + timedelta(hours=1)).replace(tzinfo=None)
    db.add(user)
    await db.commit()

    reset_svc = PasswordResetService(db)
    ok, err = await reset_svc.confirm_reset(raw_reset, "NewStrongPass999!")
    assert ok is True, err

    # Old access & refresh tokens are now rejected
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})).status_code == 401

    # New login works with new password
    login3 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "NewStrongPass999!"},
    )
    assert login3.status_code == 200


@pytest.mark.asyncio
async def test_admin_sessions_revoke_without_deleting_audit_logs(
    client: AsyncClient, db: AsyncSession
):
    user, _ = await _seed_user_with_org(db, email="sess@example.com", username="sessuser")
    login1 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    assert login1.status_code == 200
    access1 = login1.json()["access_token"]
    refresh1 = login1.json()["refresh_token"]

    sessions_resp = await client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {access1}"},
    )
    assert sessions_resp.status_code == 200
    sessions = sessions_resp.json()["sessions"]
    assert len(sessions) == 1
    session_id = sessions[0]["id"]

    # Revoke single session
    revoke_resp = await client.post(
        f"/api/v1/auth/sessions/revoke?session_id={session_id}",
        headers={"Authorization": f"Bearer {access1}"},
    )
    assert revoke_resp.status_code == 200

    # Original access and refresh tokens are now rejected
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access1}"})).status_code == 401
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})).status_code == 401

    # Original AuditLog was NOT soft-deleted
    log_row = (await db.execute(select(AuditLog).where(AuditLog.id == session_id))).scalar_one()
    assert log_row.deleted_at is None

    # Login again and verify revoke-all invalidates token and leaves AuditLog intact
    login2 = await client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "StrongPass123!"},
    )
    access2 = login2.json()["access_token"]
    revoke_all = await client.post(
        "/api/v1/auth/sessions/revoke-all",
        headers={"Authorization": f"Bearer {access2}"},
    )
    assert revoke_all.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access2}"})).status_code == 401

    logs_after = (await db.execute(select(AuditLog).where(AuditLog.user_id == user.id, AuditLog.action == "user_login"))).scalars().all()
    assert len(logs_after) >= 2
    assert all(l.deleted_at is None for l in logs_after)


@pytest.mark.asyncio
async def test_websocket_chat_rejects_unauthenticated_and_revoked_before_accept(
    client: AsyncClient, db: AsyncSession
):
    from starlette.websockets import WebSocketDisconnect
    from fastapi import FastAPI
    from app.api.v1.endpoints.chat import router as chat_router
    from app.dependencies import get_db as dep_get_db

    user, org = await _seed_user_with_org(db, email="ws@example.com", username="wsuser")
    revoked_token = jwt_manager.create_access_token(
        data={"sub": str(user.id), "org_id": org.id, "is_superuser": False}
    )
    payload = jwt_manager.decode_token(revoked_token)
    assert payload is not None
    await TokenBlacklistRepository(db).blacklist_token(
        jti=payload["jti"],
        token_type="access",
        user_id=user.id,
        reason="test",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
    )
    refresh_token = jwt_manager.create_refresh_token(data={"sub": str(user.id)})

    # Build lightweight WS test app reusing the real get_db override
    ws_app = FastAPI()
    ws_app.include_router(chat_router, prefix="/api/v1")
    ws_app.dependency_overrides[dep_get_db] = app.dependency_overrides[dep_get_db]

    with TestClient(ws_app) as sync_client:
        # Missing token
        with pytest.raises(WebSocketDisconnect):
            with sync_client.websocket_connect("/api/v1/chat/ws"):
                pass

        # Blacklisted access token
        with pytest.raises(WebSocketDisconnect):
            with sync_client.websocket_connect(
                "/api/v1/chat/ws",
                subprotocols=[f"auth,{revoked_token}"],
            ):
                pass

        # Refresh token rejected
        with pytest.raises(WebSocketDisconnect):
            with sync_client.websocket_connect(
                "/api/v1/chat/ws",
                subprotocols=[f"auth,{refresh_token}"],
            ):
                pass
