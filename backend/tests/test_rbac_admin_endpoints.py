"""
Security test: verify that all 17 endpoints protected by require_org_admin
actually reject normal (non-admin) users with 403 Forbidden.

Endpoints tested (17 total):
  POST   /api/v1/projects
  PATCH  /api/v1/projects/{id}
  DELETE /api/v1/projects/{id}
  POST   /api/v1/projects/{id}/environments
  PATCH  /api/v1/projects/{id}/environments/{eid}
  DELETE /api/v1/projects/{id}/environments/{eid}
  POST   /api/v1/teams
  PATCH  /api/v1/teams/{id}
  DELETE /api/v1/teams/{id}
  POST   /api/v1/teams/{id}/members
  PATCH  /api/v1/teams/{id}/members/{uid}
  DELETE /api/v1/teams/{id}/members/{uid}
  POST   /api/v1/org-roles
  PATCH  /api/v1/org-roles/{id}
  DELETE /api/v1/org-roles/{id}
  GET    /api/v1/organizations/{id}
  GET    /api/v1/organizations/{id}/members
"""

import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.core.security import jwt_manager
from app.repositories import UserRepository, OrganizationRepository
from app.models import OrganizationMember
from app.models.role import OrganizationRole


def _make_token(user_id: int, email: str, username: str, org_id: int) -> str:
    return jwt_manager.create_access_token(data={
        "sub": str(user_id), "email": email, "username": username,
        "is_superuser": False, "org_id": str(org_id),
    })


@pytest.mark.asyncio
async def test_normal_user_cannot_access_admin_endpoints(db: AsyncSession) -> None:
    """Every endpoint behind require_org_admin must return 403 for a normal user."""

    # ── 1. Create org ────────────────────────────────────────────────────
    org_repo = OrganizationRepository(db)
    org = await org_repo.create({
        "name": "Test Org", "slug": "test-org",
        "description": "", "max_users": 100, "max_teams": 10, "max_projects": 10,
    })

    # ── 2. Create a Role named "Organization Admin" and a Member role, then
    #    link them via OrganizationRole (which stores org_id + role_id) ──
    from app.models.role import Role
    role_admin = Role(name="Organization Admin", description="Full admin")
    role_member = Role(name="Member", description="Standard member")
    db.add(role_admin)
    db.add(role_member)
    await db.commit()

    org_role_admin = OrganizationRole(
        name="Org Admin", organization_id=org.id,
        role_id=role_admin.id, description="Full admin access",
    )
    org_role_member = OrganizationRole(
        name="Org Member", organization_id=org.id,
        role_id=role_member.id, description="Standard member",
    )
    db.add(org_role_admin)
    db.add(org_role_member)
    await db.commit()

    # ── 3. Create users ──────────────────────────────────────────────────
    user_repo = UserRepository(db)
    normal_user = await user_repo.create({
        "email": "normal@test.com", "username": "normal",
        "full_name": "Normal User", "password_hash": "x",
        "is_active": True, "is_verified": True, "is_superuser": False,
    })

    # ── 4. Assign normal user as a regular member (NOT admin) ────────────
    db.add(OrganizationMember(user_id=normal_user.id, organization_id=org.id,
                              role_id=org_role_member.id))
    await db.commit()

    # ── 5. Create other objects needed for ID references ─────────────────
    # Create a project, a team, and an org role for the URL parameters
    from app.repositories import OrganizationRepository as OrgRepo
    # Create a reference project, team and role directly using their models
    from app.models.project import Project
    from app.models.team import Team

    project = Project(name="Test Project", slug="test-project",
                      description="", organization_id=org.id)
    team = Team(name="Test Team", slug="test-team",
                description="", organization_id=org.id)
    db.add(project)
    db.add(team)
    await db.commit()
    # Make sure IDs are available
    await db.refresh(project)
    await db.refresh(team)

    from app.repositories.role import RoleRepository
    org_role_obj = await RoleRepository(db).create({
        "name": "Some Role", "description": "",
    })

    # ── 6. Generate token for normal user ────────────────────────────────
    token = _make_token(normal_user.id, normal_user.email, normal_user.username, org.id)

    # ── 7. Override DB dependency ────────────────────────────────────────
    from app.dependencies.database import get_db
    app.dependency_overrides[get_db] = lambda: db

    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {token}"}
    org_id_s = str(org.id)
    pid = str(project.id)
    tid = str(team.id)
    rid = str(org_role_obj.id)

    o = org_id_s  # shorthand
    endpoints = [
        ("POST", f"/api/v1/organizations/{o}/projects", {"json": {"name": "X", "slug": "x", "description": ""}}),
        ("PATCH", f"/api/v1/organizations/{o}/projects/{pid}", {"json": {"name": "X"}}),
        ("DELETE", f"/api/v1/organizations/{o}/projects/{pid}", {}),
        ("POST", f"/api/v1/organizations/{o}/projects/{pid}/environments", {"json": {"name": "env", "slug": "env"}}),
        ("PATCH", f"/api/v1/organizations/{o}/projects/{pid}/environments/{pid}", {"json": {"name": "env"}}),
        ("DELETE", f"/api/v1/organizations/{o}/projects/{pid}/environments/{pid}", {}),
        ("POST", f"/api/v1/organizations/{o}/teams", {"json": {"name": "T", "slug": "t", "description": ""}}),
        ("PATCH", f"/api/v1/organizations/{o}/teams/{tid}", {"json": {"name": "T"}}),
        ("DELETE", f"/api/v1/organizations/{o}/teams/{tid}", {}),
        ("POST", f"/api/v1/organizations/{o}/teams/{tid}/members", {"json": {"user_id": 999, "role": "member"}}),
        ("PATCH", f"/api/v1/organizations/{o}/teams/{tid}/members/{pid}", {"json": {"role": "admin"}}),
        ("DELETE", f"/api/v1/organizations/{o}/teams/{tid}/members/{pid}", {}),
        ("POST", f"/api/v1/organizations/{o}/roles", {"json": {"name": "R", "organization_id": 0, "permissions": []}}),
        ("PATCH", f"/api/v1/organizations/{o}/roles/{rid}", {"json": {"name": "R2"}}),
        ("DELETE", f"/api/v1/organizations/{o}/roles/{rid}", {}),
        ("GET", f"/api/v1/organizations/{o}", {}),
        ("GET", f"/api/v1/organizations/{o}/members", {}),
    ]

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        for method, path, kwargs in endpoints:
            resp = await client.request(method, path, headers=headers, **kwargs)
            assert resp.status_code == 403, (
                f"Expected 403 Forbidden, got {resp.status_code} for "
                f"{method} {path}: {resp.text[:200]}"
            )
            print(f"  ✅ 403 {method} {path}")

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_org_admin_cannot_access_or_mutate_other_org(db: AsyncSession) -> None:
    """An Organization Admin of Org A must get 403 on every Org B path route,
    and Org A's own CRUD (create, detail, delete, system-roles, permissions) must work."""
    from app.models.role import Role
    from app.models.project import Project
    from app.models.team import Team
    from app.dependencies.database import get_db

    org_repo = OrganizationRepository(db)
    org_a = await org_repo.create({
        "name": "Org A", "slug": "org-a-iso",
        "description": "", "max_users": 100, "max_teams": 10, "max_projects": 10,
    })
    org_b = await org_repo.create({
        "name": "Org B", "slug": "org-b-iso",
        "description": "", "max_users": 100, "max_teams": 10, "max_projects": 10,
    })

    role_admin = Role(name="Organization Admin", description="Full admin")
    role_analyst = Role(name="Analyst", description="SOC analyst")
    db.add_all([role_admin, role_analyst])
    await db.commit()

    org_role_a = OrganizationRole(
        name="Org Admin", organization_id=org_a.id, role_id=role_admin.id
    )
    org_role_b = OrganizationRole(
        name="Org Admin", organization_id=org_b.id, role_id=role_admin.id
    )
    db.add_all([org_role_a, org_role_b])
    await db.commit()

    user_repo = UserRepository(db)
    admin_a = await user_repo.create({
        "email": "admin_a@test.com", "username": "admin_a",
        "full_name": "Admin A", "password_hash": "x",
        "is_active": True, "is_verified": True, "is_superuser": False,
    })
    user_b = await user_repo.create({
        "email": "user_b@test.com", "username": "user_b",
        "full_name": "User B", "password_hash": "x",
        "is_active": True, "is_verified": True, "is_superuser": False,
    })
    db.add_all([
        OrganizationMember(user_id=admin_a.id, organization_id=org_a.id, role_id=org_role_a.id),
        OrganizationMember(user_id=user_b.id, organization_id=org_b.id, role_id=org_role_b.id),
    ])

    team_b = Team(name="Team B", slug="team-b", organization_id=org_b.id)
    proj_b = Project(name="Proj B", slug="proj-b", organization_id=org_b.id)
    db.add_all([team_b, proj_b])
    await db.commit()
    await db.refresh(team_b)
    await db.refresh(proj_b)

    token_a = _make_token(admin_a.id, admin_a.email, admin_a.username, org_a.id)
    headers_a = {"Authorization": f"Bearer {token_a}"}

    app.dependency_overrides[get_db] = lambda: db
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            # Cross-org reads & writes must all be blocked with 403
            cross_org_calls = [
                ("GET", f"/api/v1/organizations/{org_b.id}/roles", {}),
                ("POST", f"/api/v1/organizations/{org_b.id}/roles", {"json": {"name": "Rogue", "role_id": role_analyst.id}}),
                ("GET", f"/api/v1/organizations/{org_b.id}/roles/{org_role_b.id}", {}),
                ("PATCH", f"/api/v1/organizations/{org_b.id}/roles/{org_role_b.id}", {"json": {"name": "Hack"}}),
                ("DELETE", f"/api/v1/organizations/{org_b.id}/roles/{org_role_b.id}", {}),
                ("GET", f"/api/v1/organizations/{org_b.id}/teams", {}),
                ("POST", f"/api/v1/organizations/{org_b.id}/teams", {"json": {"name": "T", "slug": "t-b", "organization_id": org_b.id}}),
                ("GET", f"/api/v1/organizations/{org_b.id}/teams/{team_b.id}", {}),
                ("PATCH", f"/api/v1/organizations/{org_b.id}/teams/{team_b.id}", {"json": {"name": "H"}}),
                ("DELETE", f"/api/v1/organizations/{org_b.id}/teams/{team_b.id}", {}),
                ("GET", f"/api/v1/organizations/{org_b.id}/teams/{team_b.id}/members", {}),
                ("POST", f"/api/v1/organizations/{org_b.id}/teams/{team_b.id}/members", {"json": {"user_id": user_b.id, "role": "member"}}),
                ("GET", f"/api/v1/organizations/{org_b.id}/projects", {}),
                ("POST", f"/api/v1/organizations/{org_b.id}/projects", {"json": {"name": "P", "slug": "p-b", "organization_id": org_b.id}}),
                ("GET", f"/api/v1/organizations/{org_b.id}/projects/{proj_b.id}", {}),
                ("PATCH", f"/api/v1/organizations/{org_b.id}/projects/{proj_b.id}", {"json": {"name": "H"}}),
                ("DELETE", f"/api/v1/organizations/{org_b.id}/projects/{proj_b.id}", {}),
                ("GET", f"/api/v1/organizations/{org_b.id}/projects/{proj_b.id}/environments", {}),
                ("POST", f"/api/v1/organizations/{org_b.id}/projects/{proj_b.id}/environments", {"json": {"name": "E", "slug": "e-b", "project_id": proj_b.id}}),
            ]
            for method, path, kwargs in cross_org_calls:
                resp = await client.request(method, path, headers=headers_a, **kwargs)
                assert resp.status_code == 403, (
                    f"Cross-tenant breach! Expected 403, got {resp.status_code} for {method} {path}: {resp.text}"
                )

            # Own-org functionality (eager loading, unshadowed routes, delete(), create_organization)
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/roles", headers=headers_a)).status_code == 200
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/roles/system-roles", headers=headers_a)).status_code == 200
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/roles/permissions", headers=headers_a)).status_code == 200

            r_create = await client.post(
                f"/api/v1/organizations/{org_a.id}/roles",
                headers=headers_a,
                json={"name": "Org A Analyst", "role_id": role_analyst.id},
            )
            assert r_create.status_code == 201
            new_role_id = r_create.json()["id"]
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/roles/{new_role_id}", headers=headers_a)).status_code == 200
            assert (await client.delete(f"/api/v1/organizations/{org_a.id}/roles/{new_role_id}", headers=headers_a)).status_code == 204

            t_create = await client.post(
                f"/api/v1/organizations/{org_a.id}/teams",
                headers=headers_a,
                json={"name": "Blue Team", "slug": "blue-team", "organization_id": org_a.id},
            )
            assert t_create.status_code == 201
            tid = t_create.json()["id"]
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/teams/{tid}", headers=headers_a)).status_code == 200
            assert (await client.delete(f"/api/v1/organizations/{org_a.id}/teams/{tid}", headers=headers_a)).status_code == 204

            p_create = await client.post(
                f"/api/v1/organizations/{org_a.id}/projects",
                headers=headers_a,
                json={"name": "Proj A", "slug": "proj-a", "organization_id": org_a.id},
            )
            assert p_create.status_code == 201
            pid = p_create.json()["id"]
            assert (await client.get(f"/api/v1/organizations/{org_a.id}/projects/{pid}", headers=headers_a)).status_code == 200
            assert (await client.delete(f"/api/v1/organizations/{org_a.id}/projects/{pid}", headers=headers_a)).status_code == 204

            org_create = await client.post(
                "/api/v1/organizations",
                headers=headers_a,
                json={"name": "Admin A Second Org", "slug": "admin-a-second-org"},
            )
            assert org_create.status_code == 201
            assert len(await org_repo.get_by_user(admin_a.id)) == 2
    finally:
        app.dependency_overrides.clear()
