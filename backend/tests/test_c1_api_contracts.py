"""C1 integration tests for newly exposed/fixed frontend-consumed API endpoints."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import PasswordManager
from app.knowledge_graph.api import endpoints as kg_endpoints
from app.knowledge_graph.base.models import EntityNode, Relationship
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import EntityType, RelationshipType
from app.models.campaign import Campaign, CampaignState
from app.models.organization import Organization, OrganizationMember
from app.models.role import OrganizationRole, Permission, Role, role_permission_association
from app.models.user import User
from app.orchestrator.base.models import OrchestrationTask
from app.orchestrator.base.types import TaskType


async def _login(client: AsyncClient, email: str, password: str) -> dict:
    resp = await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.mark.asyncio
async def test_list_organizations_is_user_scoped(
    client: AsyncClient, db: AsyncSession
):
    org_a = Organization(name="Org A", slug="c1-org-a")
    org_b = Organization(name="Org B", slug="c1-org-b")
    db.add_all([org_a, org_b])
    await db.flush()

    role = Role(name="Org Admin C1", description="admin", is_system=True)
    db.add(role)
    await db.flush()

    org_role_a = OrganizationRole(organization_id=org_a.id, role_id=role.id, name="Admin")
    db.add(org_role_a)
    await db.flush()

    user_a = User(
        email="c1-user-a@test.com",
        username="c1usera",
        password_hash=PasswordManager.hash_password("StrongPass123!"),
        full_name="User A",
        is_active=True,
        is_verified=True,
    )
    user_b = User(
        email="c1-user-b@test.com",
        username="c1userb",
        password_hash=PasswordManager.hash_password("StrongPass123!"),
        full_name="User B",
        is_active=True,
        is_verified=True,
    )
    db.add_all([user_a, user_b])
    await db.flush()

    db.add_all([
        OrganizationMember(user_id=user_a.id, organization_id=org_a.id, role_id=org_role_a.id),
        OrganizationMember(user_id=user_b.id, organization_id=org_b.id),
    ])
    await db.commit()

    headers_a = await _login(client, "c1-user-a@test.com", "StrongPass123!")
    resp = await client.get("/api/v1/organizations", headers=headers_a)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    org_ids = [o["id"] for o in data["organizations"]]
    assert org_a.id in org_ids
    assert org_b.id not in org_ids
    assert data["total"] == 1
    assert data["total_users"] == 1


@pytest.mark.asyncio
async def test_orchestration_list_tasks_is_org_scoped(
    client: AsyncClient, db: AsyncSession
):
    from app.dependencies.orchestrator import get_orchestrator

    org_a = Organization(name="Orch Org A", slug="c1-orch-a")
    org_b = Organization(name="Orch Org B", slug="c1-orch-b")
    db.add_all([org_a, org_b])
    await db.flush()

    user_a = User(
        email="c1-orch-a@test.com",
        username="c1orcha",
        password_hash=PasswordManager.hash_password("StrongPass123!"),
        full_name="Orch A",
        is_active=True,
        is_verified=True,
    )
    db.add(user_a)
    await db.flush()
    db.add(OrganizationMember(user_id=user_a.id, organization_id=org_a.id))
    await db.commit()

    orch = await get_orchestrator()
    t_a = OrchestrationTask(
        task_id=uuid4(),
        task_type=TaskType.THREAT_HUNT,
        title="Task A",
        description="org A task",
        organization_id=org_a.id,
        context={"target": "10.0.0.1"},
    )
    t_b = OrchestrationTask(
        task_id=uuid4(),
        task_type=TaskType.THREAT_HUNT,
        title="Task B",
        description="org B task",
        organization_id=org_b.id,
        context={"target": "10.0.0.2"},
    )
    async with orch._lock:
        orch._tasks[t_a.task_id] = t_a
        orch._tasks[t_b.task_id] = t_b

    try:
        headers_a = await _login(client, "c1-orch-a@test.com", "StrongPass123!")
        resp = await client.get("/api/v1/orchestration/tasks", headers=headers_a)
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        ids = {t["task_id"] for t in payload["tasks"]}
        assert str(t_a.task_id) in ids
        assert str(t_b.task_id) not in ids
    finally:
        async with orch._lock:
            orch._tasks.pop(t_a.task_id, None)
            orch._tasks.pop(t_b.task_id, None)


@pytest.mark.asyncio
async def test_knowledge_graph_list_relationships_is_org_scoped(
    client: AsyncClient, db: AsyncSession
):
    org_a = Organization(name="KG Org A", slug="c1-kg-a")
    org_b = Organization(name="KG Org B", slug="c1-kg-b")
    db.add_all([org_a, org_b])
    await db.flush()

    user_a = User(
        email="c1-kg-a@test.com",
        username="c1kga",
        password_hash=PasswordManager.hash_password("StrongPass123!"),
        full_name="KG A",
        is_active=True,
        is_verified=True,
    )
    db.add(user_a)
    await db.flush()
    db.add(OrganizationMember(user_id=user_a.id, organization_id=org_a.id))
    await db.commit()

    store = GraphStore()
    n1 = EntityNode(entity_type=EntityType.IOC, name="1.2.3.4", organization_id=str(org_a.id))
    n2 = EntityNode(entity_type=EntityType.HOST, name="srv-a", organization_id=str(org_a.id))
    n3 = EntityNode(entity_type=EntityType.IOC, name="5.6.7.8", organization_id=str(org_b.id))
    n4 = EntityNode(entity_type=EntityType.HOST, name="srv-b", organization_id=str(org_b.id))
    for n in (n1, n2, n3, n4):
        store.add_node(n)
    rel_a = Relationship(
        source_id=n1.entity_id,
        target_id=n2.entity_id,
        relationship_type=RelationshipType.OBSERVED_ON,
        organization_id=str(org_a.id),
    )
    rel_b = Relationship(
        source_id=n3.entity_id,
        target_id=n4.entity_id,
        relationship_type=RelationshipType.OBSERVED_ON,
        organization_id=str(org_b.id),
    )
    store.add_relationship(rel_a)
    store.add_relationship(rel_b)

    orig_store = kg_endpoints._graph_store
    kg_endpoints._graph_store = store
    try:
        headers_a = await _login(client, "c1-kg-a@test.com", "StrongPass123!")
        resp = await client.get("/api/v1/knowledge-graph/relationships", headers=headers_a)
        assert resp.status_code == 200, resp.text
        rel_ids = {r["relationship_id"] for r in resp.json()}
        assert str(rel_a.relationship_id) in rel_ids
        assert str(rel_b.relationship_id) not in rel_ids
    finally:
        kg_endpoints._graph_store = orig_store


@pytest.mark.asyncio
async def test_red_team_list_campaigns_and_findings_shape(
    client: AsyncClient, db: AsyncSession
):
    org_a = Organization(name="RT Org A", slug="c1-rt-a")
    org_b = Organization(name="RT Org B", slug="c1-rt-b")
    db.add_all([org_a, org_b])
    await db.flush()

    perm1 = Permission(name="simulations:create", description="sim", resource="simulations", action="create")
    perm2 = Permission(name="reports:view", description="rep", resource="reports", action="view")
    role = Role(name="RT Operator C1", description="operator", is_system=False)
    db.add_all([perm1, perm2, role])
    await db.flush()

    await db.execute(
        insert(role_permission_association),
        [
            {"role_id": role.id, "permission_id": perm1.id},
            {"role_id": role.id, "permission_id": perm2.id},
        ],
    )

    org_role_a = OrganizationRole(organization_id=org_a.id, role_id=role.id, name="Operator")
    db.add(org_role_a)
    await db.flush()

    user_a = User(
        email="c1-rt-a@test.com",
        username="c1rta",
        password_hash=PasswordManager.hash_password("StrongPass123!"),
        full_name="RT A",
        is_active=True,
        is_verified=True,
    )
    db.add(user_a)
    await db.flush()
    db.add(OrganizationMember(user_id=user_a.id, organization_id=org_a.id, role_id=org_role_a.id))
    await db.flush()

    c_a = Campaign(
        organization_id=org_a.id,
        name="Camp A",
        state=CampaignState.APPROVED.value,
        created_by=user_a.id,
        target="10.10.0.1",
        target_type="ip",
        action_classes=["reconnaissance", "scanning"],
        result_summary={"findings": [{"title": "Open SSH", "severity": "info"}]},
    )
    c_b = Campaign(
        organization_id=org_b.id,
        name="Camp B",
        state=CampaignState.DRAFT.value,
        created_by=user_a.id,
        target="10.20.0.1",
        target_type="ip",
    )
    db.add_all([c_a, c_b])
    await db.commit()

    with patch("app.api.v1.endpoints.red_team.settings.UNSAFE_FEATURES_ENABLED", True):
        headers_a = await _login(client, "c1-rt-a@test.com", "StrongPass123!")
        list_resp = await client.get("/api/v1/red-team/campaigns", headers=headers_a)
        assert list_resp.status_code == 200, list_resp.text
        cids = {c["campaign_id"] for c in list_resp.json()["campaigns"]}
        assert c_a.id in cids
        assert c_b.id not in cids

        detail_resp = await client.get(f"/api/v1/red-team/campaigns/{c_a.id}", headers=headers_a)
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["status"] == CampaignState.APPROVED.value
        assert detail["phases_total"] == 2
        assert detail["findings_count"] == 1

        findings_resp = await client.get(f"/api/v1/red-team/campaigns/{c_a.id}/findings", headers=headers_a)
        assert findings_resp.status_code == 200
        assert len(findings_resp.json()["findings"]) == 1
