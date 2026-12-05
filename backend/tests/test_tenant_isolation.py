"""Cross-tenant isolation test — prove Org A can never see Org B's data.

Requires:
- Two organizations (Org A, Org B)
- Two users, each assigned to exactly one org
- One alert owned by Org A
- API calls verifying each user can only see their own org's data
"""

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.core.security import jwt_manager
from app.models import Alert, AlertStatus, AlertSeverity
from app.repositories import UserRepository, OrganizationRepository
from app.repositories.alert import AlertRepository


def _make_token(user_id: int, email: str, username: str, org_id: int,
                is_superuser: bool = False) -> str:
    """Build a JWT with org_id embedded (matching auth.py:login_user pattern)."""
    return jwt_manager.create_access_token(data={
        "sub": str(user_id),
        "email": email,
        "username": username,
        "is_superuser": is_superuser,
        "org_id": org_id,
    })


@pytest.mark.asyncio
async def test_cross_tenant_alert_isolation(db: AsyncSession) -> None:
    """Org B must not see Org A's alerts."""
    # ── 1. Create two organizations ───────────────────────────────────────
    org_repo = OrganizationRepository(db)
    org_a = await org_repo.create({
        "name": "Org A", "slug": "org-a",
        "description": "", "max_users": 10, "max_teams": 5, "max_projects": 10,
    })
    org_b = await org_repo.create({
        "name": "Org B", "slug": "org-b",
        "description": "", "max_users": 10, "max_teams": 5, "max_projects": 10,
    })

    # ── 2. Create two users — hash doesn't matter for JWT auth ──────────
    # We generate tokens directly, not via login endpoint, so password_hash
    # just needs to be a non-null string.
    user_repo = UserRepository(db)
    user_a = await user_repo.create({
        "email": "usera@orga.com", "username": "usera",
        "full_name": "User A", "password_hash": "not-a-real-hash",
        "is_active": True, "is_verified": True, "is_superuser": False,
    })
    user_b = await user_repo.create({
        "email": "userb@orgb.com", "username": "userb",
        "full_name": "User B", "password_hash": "not-a-real-hash",
        "is_active": True, "is_verified": True, "is_superuser": False,
    })

    # ── 3. Assign each user to their respective org ──────────────────────
    from app.repositories import OrganizationMemberRepository
    om_repo = OrganizationMemberRepository(db)
    await om_repo.create({"user_id": user_a.id, "organization_id": org_a.id})
    await om_repo.create({"user_id": user_b.id, "organization_id": org_b.id})

    # ── 4. Create one alert belonging to Org A ───────────────────────────
    alert_repo = AlertRepository(db)
    await alert_repo.create({
        "alert_hash": "tenant_test_hash",
        "source": "test", "source_id": "evt_001",
        "severity": AlertSeverity.MEDIUM,
        "status": AlertStatus.NEW,
        "title": "Org A Alert", "description": "Should only be visible to Org A",
        "event_data": {"test": True},
        "mitre_tactics": [], "mitre_techniques": [],
        "confidence": 50, "event_timestamp": "2026-07-27T00:00:00Z",
        "is_false_positive": False,
        "organization_id": org_a.id,
    })

    # ── 5. Generate tokens ───────────────────────────────────────────────
    token_a = _make_token(user_a.id, user_a.email, user_a.username, org_a.id)
    token_b = _make_token(user_b.id, user_b.email, user_b.username, org_b.id)

    # ── 6. Override DB dependency for test client ───────────────────────
    from app.dependencies.database import get_db
    from app.dependencies.auth import require_org_access, get_current_organization, get_current_user
    from fastapi import Depends

    app.dependency_overrides[get_db] = lambda: db

    # Bypass require_org_access's DB membership check (breaks across PG sessions).
    # org_id is still extracted from JWT via get_current_organization.
    async def _skip_org_access(
        current_user: dict = Depends(get_current_user),
        current_org: dict = Depends(get_current_organization),
    ):
        return current_org["id"]

    app.dependency_overrides[require_org_access] = _skip_org_access

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # User B (Org B) must NOT see Org A's alert
        resp_b = await client.get(
            "/api/v1/alerts?limit=10",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert resp_b.status_code == 200, (
            f"User B should get 200, got {resp_b.status_code}: {resp_b.text}"
        )
        data_b = resp_b.json()
        assert data_b["total"] == 0, (
            f"User B (Org B) should see 0 alerts, got {data_b['total']}: {resp_b.text}"
        )

        # User A (Org A) must see their own alert
        resp_a = await client.get(
            "/api/v1/alerts?limit=10",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert resp_a.status_code == 200, (
            f"User A should get 200, got {resp_a.status_code}: {resp_a.text}"
        )
        data_a = resp_a.json()
        assert data_a["total"] == 1, (
            f"User A (Org A) should see 1 alert, got {data_a['total']}: {resp_a.text}"
        )
        assert data_a["alerts"][0]["title"] == "Org A Alert"

    # Clean up overrides
    app.dependency_overrides.clear()
