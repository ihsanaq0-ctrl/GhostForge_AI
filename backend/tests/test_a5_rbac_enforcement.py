"""Tests verifying Phase A5 RBAC query fixes and endpoint permission enforcement."""

from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rbac import RBACManager
from app.core.security import jwt_manager, password_manager
from app.models import (
    Organization,
    OrganizationMember,
    OrganizationRole,
    Permission,
    Role,
    User,
)
from app.models.role import role_permission_association
from app.repositories.role import RoleRepository


async def _create_member_with_role(
    db: AsyncSession,
    *,
    org: Organization,
    email: str,
    username: str,
    role: Role,
    is_superuser: bool = False,
) -> tuple[User, str]:
    user = User(
        email=email,
        username=username,
        full_name=username,
        password_hash=password_manager.hash_password("StrongPass123!"),
        is_active=True,
        is_verified=True,
        is_superuser=is_superuser,
    )
    db.add(user)
    await db.flush()

    org_role = OrganizationRole(name=role.name, organization_id=org.id, role_id=role.id)
    db.add(org_role)
    await db.flush()

    member = OrganizationMember(user_id=user.id, organization_id=org.id, role_id=org_role.id)
    db.add(member)
    await db.commit()

    token = jwt_manager.create_access_token(
        data={
            "sub": str(user.id),
            "email": user.email,
            "org_id": org.id,
            "is_superuser": is_superuser,
        }
    )
    return user, token


@pytest.mark.asyncio
async def test_role_repository_and_rbac_manager_permission_queries(db: AsyncSession):
    """RoleRepository.get_permissions and RBACManager.get_user_permissions resolve full join chain."""
    org = Organization(name="RBAC Query Org", slug="rbac-query-org")
    db.add(org)
    await db.flush()

    perm1 = Permission(name="audit:view", description="View audit", resource="audit", action="view")
    perm2 = Permission(name="integrations:view", description="View integ", resource="integrations", action="view")
    custom_role = Role(name="Custom Auditor", description="Custom", is_system=False)
    db.add_all([perm1, perm2, custom_role])
    await db.flush()

    await db.execute(
        insert(role_permission_association),
        [
            {"role_id": custom_role.id, "permission_id": perm1.id},
            {"role_id": custom_role.id, "permission_id": perm2.id},
        ],
    )
    await db.commit()

    role_repo = RoleRepository(db)
    role_perms = await role_repo.get_permissions(custom_role.id)
    assert role_perms == {"audit:view", "integrations:view"}

    user, _ = await _create_member_with_role(
        db, org=org, email="auditor@test.com", username="auditor", role=custom_role
    )
    user_perms = await RBACManager.get_user_permissions(db, user.id, org.id)
    assert user_perms == {"audit:view", "integrations:view"}
    assert await RBACManager.check_permission(db, user.id, org.id, "audit:view") is True
    assert await RBACManager.check_permission(db, user.id, org.id, "attacks:execute") is False


@pytest.mark.asyncio
async def test_auth_me_permissions_endpoint_returns_permission_strings(
    client: AsyncClient, db: AsyncSession
):
    org = Organization(name="Me Perms Org", slug="me-perms-org")
    db.add(org)
    await db.flush()

    admin_role = Role(name="Organization Admin", description="Admin", is_system=True)
    db.add(admin_role)
    await db.flush()

    _, token = await _create_member_with_role(
        db, org=org, email="meadmin@test.com", username="meadmin", role=admin_role
    )

    resp = await client.get(
        "/api/v1/auth/me/permissions",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["organizations"]) == 1
    perms = body["organizations"][0]["permissions"]
    assert isinstance(perms, list)
    assert "audit:view" in perms
    assert "organizations:manage" in perms


@pytest.mark.asyncio
async def test_endpoint_rbac_denies_low_privilege_users(client: AsyncClient, db: AsyncSession):
    """Low-privilege Security Analyst cannot call audit, RoE admin, execute integrations/agents, or red-team."""
    org = Organization(name="Enforce Org", slug="enforce-org")
    db.add(org)
    await db.flush()

    analyst_role = Role(name="Security Analyst", description="Analyst", is_system=True)
    admin_role = Role(name="Organization Admin", description="Admin", is_system=True)
    db.add_all([analyst_role, admin_role])
    await db.flush()

    _, analyst_token = await _create_member_with_role(
        db, org=org, email="analyst@enforce.com", username="analystenf", role=analyst_role
    )
    _, admin_token = await _create_member_with_role(
        db, org=org, email="admin@enforce.com", username="adminenf", role=admin_role
    )

    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # Audit logs: Security Analyst lacks audit:view -> 403; Org Admin -> 200
    assert (await client.get("/api/v1/audit/logs", headers=analyst_headers)).status_code == 403
    assert (await client.get("/api/v1/audit/logs/summary", headers=analyst_headers)).status_code == 403
    assert (await client.get("/api/v1/audit/logs", headers=admin_headers)).status_code == 200

    # RoE mutations: Security Analyst is NOT Organization Admin -> 403; Admin -> 201
    roe_payload = {
        "target": "10.20.0.0/24",
        "target_type": "cidr",
        "action_classes": ["recon"],
        "description": "Authorized scope",
    }
    assert (
        await client.post(f"/api/v1/organizations/{org.id}/rules-of-engagement", json=roe_payload, headers=analyst_headers)
    ).status_code == 403
    roe_ok = await client.post(
        f"/api/v1/organizations/{org.id}/rules-of-engagement",
        json=roe_payload,
        headers=admin_headers,
    )
    assert roe_ok.status_code == 201
    rule_id = roe_ok.json()["id"]
    assert (
        await client.patch(
            f"/api/v1/organizations/{org.id}/rules-of-engagement/{rule_id}/deactivate",
            headers=analyst_headers,
        )
    ).status_code == 403
    # Analyst CAN list RoE (member read)
    assert (
        await client.get(f"/api/v1/organizations/{org.id}/rules-of-engagement", headers=analyst_headers)
    ).status_code == 200

    # Integrations: Analyst has integrations:view (200) -> 403 on integrations:execute
    assert (
        await client.post(
            "/api/v1/integrations/wazuh/execute",
            json={"action": "get_alerts", "parameters": {}},
            headers=analyst_headers,
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/integrations/notify",
            json={"channel": "slack", "to": "#soc", "body": "hi"},
            headers=analyst_headers,
        )
    ).status_code == 403

    # Agents: Analyst has agents:view -> 403 on agents:execute
    assert (
        await client.post(
            "/api/v1/agents/soc/execute",
            json={"task_type": "triage", "description": "test", "parameters": {}},
            headers=analyst_headers,
        )
    ).status_code == 403

    # Red-team even when feature flag enabled: Analyst lacks attacks:execute -> 403
    with patch("app.api.v1.endpoints.red_team.settings.UNSAFE_FEATURES_ENABLED", True):
        assert (
            await client.post(
                "/api/v1/red-team/campaigns",
                json={"name": "test", "target": "10.20.0.1", "target_type": "ip", "phases": ["recon"]},
                headers=analyst_headers,
            )
        ).status_code == 403
        assert (
            await client.get("/api/v1/red-team/c2/beacons", headers=analyst_headers)
        ).status_code == 403
