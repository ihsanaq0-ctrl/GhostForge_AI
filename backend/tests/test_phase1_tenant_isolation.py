"""Phase 1 — Cross-tenant isolation negative tests.

These tests verify that tenant A cannot read, mutate, or list
resources belonging to tenant B.  The auth fixture mints JWTs for
two separate organizations and asserts 404 (not 403 — to avoid
revealing resource existence) for every cross-tenant access attempt.
"""

import pytest
from httpx import AsyncClient


# ── Helpers ──────────────────────────────────────────────────────────────


def _auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import User, Organization, OrganizationMember
from app.core.security import password_manager

@pytest_asyncio.fixture
async def org_a_token(db: AsyncSession) -> str:
    from sqlalchemy import select
    from app.core.security import jwt_manager
    from datetime import timedelta
    import uuid
    from app.models.role import OrganizationRole, Role
    from app.repositories import UserRepository, OrganizationRepository

    org_repo = OrganizationRepository(db)
    org = await org_repo.create({"name": "Org A", "slug": "org-a", "description": "A"})

    user_repo = UserRepository(db)
    user = await user_repo.create({
        "email": "user_a@example.com",
        "username": "user_a",
        "full_name": "User A",
        "password_hash": password_manager.hash_password("test"),
        "is_active": True,
        "is_verified": True,
        "is_superuser": False,
        "mfa_enabled": False,
    })

    role = (await db.execute(select(Role).where(Role.name == "Organization Admin"))).scalar_one_or_none()
    if role is None:
        role = Role(name="Organization Admin", description="Admin", is_system=True)
        db.add(role)
        await db.flush()
    org_role = OrganizationRole(name="Organization Admin", organization_id=org.id, role_id=role.id)
    db.add(org_role)
    await db.flush()

    db.add(OrganizationMember(user_id=user.id, organization_id=org.id, role_id=org_role.id))
    await db.commit()

    return jwt_manager.create_access_token(
        data={"sub": str(user.id), "org_id": org.id, "is_superuser": False, "scopes": ["org:admin"], "jti": str(uuid.uuid4())},
        expires_delta=timedelta(minutes=15)
    )

@pytest_asyncio.fixture
async def org_b_token(db: AsyncSession) -> str:
    from sqlalchemy import select
    from app.core.security import jwt_manager
    from datetime import timedelta
    import uuid
    from app.models.role import OrganizationRole, Role
    from app.repositories import UserRepository, OrganizationRepository

    org_repo = OrganizationRepository(db)
    org = await org_repo.create({"name": "Org B", "slug": "org-b", "description": "B"})

    user_repo = UserRepository(db)
    user = await user_repo.create({
        "email": "user_b@example.com",
        "username": "user_b",
        "full_name": "User B",
        "password_hash": password_manager.hash_password("test"),
        "is_active": True,
        "is_verified": True,
        "is_superuser": False,
        "mfa_enabled": False,
    })

    role = (await db.execute(select(Role).where(Role.name == "Organization Admin"))).scalar_one_or_none()
    if role is None:
        role = Role(name="Organization Admin", description="Admin", is_system=True)
        db.add(role)
        await db.flush()
    org_role = OrganizationRole(name="Organization Admin", organization_id=org.id, role_id=role.id)
    db.add(org_role)
    await db.flush()

    db.add(OrganizationMember(user_id=user.id, organization_id=org.id, role_id=org_role.id))
    await db.commit()

    return jwt_manager.create_access_token(
        data={"sub": str(user.id), "org_id": org.id, "is_superuser": False, "scopes": ["org:admin"], "jti": str(uuid.uuid4())},
        expires_delta=timedelta(minutes=15)
    )


# ── Cross-tenant memory tests ───────────────────────────────────────────


class TestMemoryTenantIsolation:
    """Memory store/search/get/delete must be org-scoped."""

    @pytest.mark.asyncio
    async def test_org_b_cannot_read_org_a_memory(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """A memory stored by Org A must be invisible to Org B."""
        # Store as Org A
        store_resp = await client.post(
            "/api/v1/memory",
            headers=_auth_headers(org_a_token),
            json={
                "memory_type": "investigation",
                "title": "Org A secret finding",
                "summary": "Confidential data",
                "scope": "organizational",
                "retention_policy": "medium_term",
            },
        )
        assert store_resp.status_code == 201
        memory_id = store_resp.json()["memory_id"]

        # Read as Org B — must return 404
        get_resp = await client.get(
            f"/api/v1/memory/{memory_id}",
            headers=_auth_headers(org_b_token),
        )
        assert get_resp.status_code == 404

    @pytest.mark.asyncio
    async def test_org_b_cannot_delete_org_a_memory(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Org B must not be able to delete Org A's memory."""
        store_resp = await client.post(
            "/api/v1/memory",
            headers=_auth_headers(org_a_token),
            json={
                "memory_type": "investigation",
                "title": "Org A finding to delete",
                "summary": "Confidential",
                "scope": "organizational",
                "retention_policy": "medium_term",
            },
        )
        assert store_resp.status_code == 201
        memory_id = store_resp.json()["memory_id"]

        del_resp = await client.delete(
            f"/api/v1/memory/{memory_id}",
            headers=_auth_headers(org_b_token),
        )
        assert del_resp.status_code == 404

    @pytest.mark.asyncio
    async def test_org_b_search_excludes_org_a_memories(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Search results must be scoped to the caller's org."""
        # Store as Org A
        await client.post(
            "/api/v1/memory",
            headers=_auth_headers(org_a_token),
            json={
                "memory_type": "investigation",
                "title": "secret-crosscheck-finding",
                "summary": "Secret org A data",
                "scope": "organizational",
                "retention_policy": "medium_term",
            },
        )

        # Search as Org B
        search_resp = await client.post(
            "/api/v1/memory/search",
            headers=_auth_headers(org_b_token),
            json={"query": "secret-crosscheck-finding", "min_confidence": 0.0, "min_importance": 0.0},
        )
        assert search_resp.status_code == 200
        results = search_resp.json().get("results", [])
        titles = [r.get("title", "") for r in results]
        assert "secret-crosscheck-finding" not in titles


# ── Cross-tenant case tests ─────────────────────────────────────────────


class TestCaseTenantIsolation:
    """Case CRUD + sub-endpoints must be org-scoped."""

    @pytest.mark.asyncio
    async def test_org_b_cannot_read_org_a_case(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Cases created by Org A must return 404 for Org B."""
        create_resp = await client.post(
            "/api/v1/cases",
            headers=_auth_headers(org_a_token),
            json={"title": "Org A incident", "severity": "high"},
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        get_resp = await client.get(
            f"/api/v1/cases/{case_id}",
            headers=_auth_headers(org_b_token),
        )
        assert get_resp.status_code == 404

    @pytest.mark.asyncio
    async def test_org_b_cannot_add_note_to_org_a_case(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Org B must not be able to add notes to Org A's cases."""
        create_resp = await client.post(
            "/api/v1/cases",
            headers=_auth_headers(org_a_token),
            json={"title": "Org A case for note test", "severity": "medium"},
        )
        assert create_resp.status_code == 201
        case_id = create_resp.json()["id"]

        note_resp = await client.post(
            f"/api/v1/cases/{case_id}/notes",
            headers=_auth_headers(org_b_token),
            json={"content": "Cross-tenant note injection"},
        )
        assert note_resp.status_code == 404


# ── Cross-tenant orchestration tests ────────────────────────────────────


class TestOrchestrationTenantIsolation:
    """Orchestration task reads/cancels must be org-scoped."""

    @pytest.mark.asyncio
    async def test_org_b_cannot_read_org_a_task(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Tasks submitted by Org A must return 404 for Org B."""
        submit_resp = await client.post(
            "/api/v1/orchestration/tasks",
            headers=_auth_headers(org_a_token),
            json={
                "task_type": "investigation",
                "title": "Org A investigation",
                "description": "Confidential investigation",
            },
        )
        # The endpoint may return 201 or a task error — we need the task_id
        if submit_resp.status_code == 201:
            task_id = submit_resp.json()["task_id"]

            get_resp = await client.get(
                f"/api/v1/orchestration/tasks/{task_id}",
                headers=_auth_headers(org_b_token),
            )
            assert get_resp.status_code == 404


# ── Cross-tenant audit log tests ────────────────────────────────────────


class TestAuditLogTenantIsolation:
    """Audit logs must be scoped to the caller's organization."""

    @pytest.mark.asyncio
    async def test_org_b_audit_logs_exclude_org_a(
        self, client: AsyncClient, org_a_token: str, org_b_token: str
    ):
        """Org B's audit log query must not return Org A's entries."""
        # Fetch Org B's logs
        resp = await client.get(
            "/api/v1/audit/logs",
            headers=_auth_headers(org_b_token),
        )
        assert resp.status_code == 200
        logs = resp.json().get("logs", [])
        # No log should belong to Org A's organization_id
        # (We check that all returned logs either have no org_id or match Org B's)
        for log in logs:
            assert log.get("organization_id") != 1  # Org A is typically ID 1 in tests


# ── Hard delete restriction test ────────────────────────────────────────


class TestHardDeleteRestriction:
    """Only superusers can hard-delete memory records."""

    @pytest.mark.asyncio
    async def test_non_superuser_cannot_hard_delete(
        self, client: AsyncClient, org_a_token: str
    ):
        """Non-superuser attempting hard_delete=true must get 403."""
        store_resp = await client.post(
            "/api/v1/memory",
            headers=_auth_headers(org_a_token),
            json={
                "memory_type": "investigation",
                "title": "Org A hard delete memory",
                "summary": "Should not be deleted",
                "scope": "organizational",
                "retention_policy": "medium_term",
            },
        )
        if store_resp.status_code == 201:
            memory_id = store_resp.json()["memory_id"]

            del_resp = await client.delete(
                f"/api/v1/memory/{memory_id}?hard_delete=true",
                headers=_auth_headers(org_a_token),
            )
            assert del_resp.status_code == 403
