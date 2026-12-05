"""Phase A3 cross-tenant isolation regression tests."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from uuid import uuid4

from app.core.security import jwt_manager
from app.knowledge_graph.base.models import EntityNode, EntityType, GraphQuery, Relationship
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import RelationshipType
from app.knowledge_graph.traversal.engine import GraphTraversalEngine
from app.agents.collaboration.models import CollaborativeTask, CollaborationStrategy
from app.agents.collaboration.pipeline import CollaborationPipeline
from app.agents.chat_orchestrator_agent import ChatOrchestratorAgent
from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.memory.base.models import MemoryContent, MemoryStoreRequest
from app.memory.base.types import MemoryScope, MemoryType
from app.models.alert import AlertSeverity, AlertStatus
from app.orchestrator.base.models import OrchestrationTask
from app.orchestrator.base.types import TaskType
from app.orchestrator.manager.orchestrator import Orchestrator
from app.repositories import AlertRepository, OrganizationRepository
from app.services.case import CaseService
from app.services.ioc import IOCService
from app.services.learning import FeedbackService, InMemoryExperienceStore


def _make_token(user_id: int, org_id: int, is_superuser: bool = False) -> str:
    return jwt_manager.create_access_token({
        "sub": str(user_id),
        "org_id": str(org_id),
        "is_superuser": is_superuser,
    })


@pytest.mark.asyncio
class TestA3TenantIsolation:
    """Verify tenant isolation across cases, IOCs, learning, KG, memory, orchestrator, and chat."""

    async def test_case_cannot_link_other_org_alert(self, db: AsyncSession):
        org_a = await OrganizationRepository(db).create({"name": "CaseOrgA", "slug": "case-org-a"})
        org_b = await OrganizationRepository(db).create({"name": "CaseOrgB", "slug": "case-org-b"})
        case_service = CaseService(db)

        case_a, err = await case_service.create_case(
            {"title": "Org A Case", "severity": "high", "organization_id": org_a.id},
            created_by=1,
        )
        assert err is None and case_a is not None

        alert_b = await AlertRepository(db).create({
            "alert_hash": f"xt-hash-{uuid4().hex}",
            "source": "wazuh",
            "source_id": "evt-b",
            "severity": AlertSeverity.HIGH,
            "status": AlertStatus.NEW,
            "title": "Org B Alert",
            "event_data": {},
            "event_timestamp": "2026-06-29T10:00:00Z",
            "organization_id": org_b.id,
        })

        link, link_err = await case_service.link_alert_to_case(
            case_id=case_a.id,
            alert_id=alert_b.id,
            linked_by=1,
            organization_id=org_a.id,
        )
        assert link is None
        assert link_err == "Alert not found"

    async def test_ioc_per_org_uniqueness_and_correlation_isolation(self, db: AsyncSession):
        org_a = await OrganizationRepository(db).create({"name": "IOCOrgA", "slug": "ioc-org-a"})
        org_b = await OrganizationRepository(db).create({"name": "IOCOrgB", "slug": "ioc-org-b"})
        ioc_service = IOCService(db)

        res_a = await ioc_service.ingest_iocs(
            [
                {
                    "ioc_value": "198.51.100.77",
                    "ioc_type": "ipv4",
                    "threat_actor": "APT-SHARED",
                    "confidence": 80,
                    "severity": "high",
                },
                {
                    "ioc_value": "198.51.100.78",
                    "ioc_type": "ipv4",
                    "threat_actor": "APT-SHARED",
                    "confidence": 85,
                    "severity": "high",
                },
            ],
            organization_id=org_a.id,
        )
        assert res_a["ingested"] == 2 and res_a["errors"] == 0
        iocs_a, _ = await ioc_service.list_iocs(organization_id=org_a.id)
        ioc_a1 = next(i for i in iocs_a if i.ioc_value == "198.51.100.77")
        ioc_a2 = next(i for i in iocs_a if i.ioc_value == "198.51.100.78")

        # Exact same IOC value in Org B succeeds cleanly due to per-org hash index
        res_b = await ioc_service.ingest_iocs(
            [
                {
                    "ioc_value": "198.51.100.77",
                    "ioc_type": "ipv4",
                    "threat_actor": "APT-SHARED",
                    "confidence": 75,
                    "severity": "medium",
                }
            ],
            organization_id=org_b.id,
        )
        assert res_b["ingested"] == 1 and res_b["errors"] == 0

        # Correlate within Org A (verifies uninitialized-list bug fixed too)
        corr_a, corr_err = await ioc_service.correlate_ioc(
            organization_id=org_a.id, ioc_id=ioc_a1.id
        )
        assert corr_err is None and corr_a is not None
        assert corr_a["total_related"] == 1
        assert corr_a["related_iocs"][0].id == ioc_a2.id

        # Org B stats and correlation do NOT see Org A's relationships
        stats_b = await ioc_service.get_stats(org_b.id)
        assert stats_b["total"] == 1
        assert stats_b["total_correlations"] == 0

        cross_corr, cross_err = await ioc_service.correlate_ioc(
            organization_id=org_b.id, ioc_id=ioc_a1.id
        )
        assert cross_corr is None and cross_err == "IOC not found"

    async def test_learning_store_and_feedback_tenant_isolation(self):
        store = InMemoryExperienceStore()
        feedback_service = FeedbackService(store)

        await store.record_outcome(
            task_id="t1",
            decision_id="dec-org-1",
            plan_id="p1",
            task_type="investigation",
            task_title="Org 1 Inv",
            success=True,
            confidence_score=0.9,
            organization_id=1,
        )
        await store.record_outcome(
            task_id="t2",
            decision_id="dec-org-2",
            plan_id="p2",
            task_type="investigation",
            task_title="Org 2 Inv",
            success=False,
            confidence_score=0.4,
            organization_id=2,
        )

        exps_1, total_1 = await store.get_experiences(organization_id=1)
        assert total_1 == 1 and exps_1[0].decision_id == "dec-org-1"

        analytics_2 = await store.get_analytics(organization_id=2)
        assert analytics_2["total_experiences"] == 1
        assert analytics_2["total_failures"] == 1

        # Org 2 cannot give feedback on Org 1's decision
        with pytest.raises(ValueError):
            await feedback_service.record_feedback(
                decision_id="dec-org-1",
                feedback_type="helpful",
                score=1.0,
                organization_id=2,
            )

    async def test_knowledge_graph_tenant_isolation(self):
        store = GraphStore()
        engine = GraphTraversalEngine(store)

        node_a = EntityNode(
            entity_type=EntityType.HOST,
            name="shared-host",
            organization_id="1",
            confidence=0.9,
            importance_score=0.8,
        )
        node_b = EntityNode(
            entity_type=EntityType.HOST,
            name="shared-host",
            organization_id="2",
            confidence=0.9,
            importance_score=0.8,
        )
        node_b_other = EntityNode(
            entity_type=EntityType.THREAT_ACTOR,
            name="APT-B",
            organization_id="2",
            confidence=0.9,
            importance_score=0.9,
        )
        store.add_node(node_a)
        store.add_node(node_b)
        store.add_node(node_b_other)

        # Even if a bad edge existed across orgs, traversal & neighbors stay isolated
        store.add_relationship(
            Relationship(
                source_id=node_a.entity_id,
                target_id=node_b_other.entity_id,
                relationship_type=RelationshipType.RELATED_TO,
                organization_id="1",
            )
        )

        assert store.find_entity_by_name("shared-host", organization_id="1").entity_id == node_a.entity_id
        assert store.find_entity_by_name("shared-host", organization_id="2").entity_id == node_b.entity_id

        res = await engine.query(GraphQuery(query_text="", organization_id="1"))
        assert set(res.subgraph.nodes.keys()) == {node_a.entity_id}

        nbrs = store.get_neighbors(node_a.entity_id, organization_id="1")
        assert set(nbrs.nodes.keys()) == {node_a.entity_id}

        stats_1 = store.get_stats(organization_id="1")
        assert stats_1["node_count"] == 1
        assert stats_1["relationship_count"] == 0

    async def test_memory_and_orchestration_fail_closed_when_org_is_none(
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        from sqlalchemy import insert
        from app.dependencies import get_memory_manager, get_orchestrator
        from app.models import OrganizationMember, OrganizationRole
        from app.repositories import RoleRepository

        org_1 = await OrganizationRepository(db).create({"name": "MemOrg1", "slug": "mem-org-1"})
        role = await RoleRepository(db).create({"name": "Analyst", "description": "Analyst"})
        await db.execute(
            insert(OrganizationRole).values(
                name="Analyst",
                description="Analyst",
                organization_id=org_1.id,
                role_id=role.id,
            )
        )
        await db.commit()
        from sqlalchemy import select
        org_role = (
            await db.execute(
                select(OrganizationRole).where(
                    OrganizationRole.organization_id == org_1.id,
                    OrganizationRole.role_id == role.id,
                )
            )
        ).scalars().first()
        db.add(OrganizationMember(user_id=test_user.id, organization_id=org_1.id, role_id=org_role.id))
        await db.commit()

        token_1 = _make_token(test_user.id, org_1.id)
        headers_1 = {"Authorization": f"Bearer {token_1}"}

        mgr = await get_memory_manager()
        unowned_mem = await mgr.store_memory(
            MemoryStoreRequest(
                memory_type=MemoryType.INVESTIGATION,
                title="Unowned Memory",
                content=MemoryContent(summary="Secret without org"),
                scope=MemoryScope.ORGANIZATIONAL,
                confidence=0.8,
                organization_id=None,
            )
        )
        r_mem = await client.get(f"/api/v1/memory/{unowned_mem.metadata.memory_id}", headers=headers_1)
        assert r_mem.status_code == 404

        r_del = await client.delete(f"/api/v1/memory/{unowned_mem.metadata.memory_id}", headers=headers_1)
        assert r_del.status_code == 404

        r_sum = await client.get("/api/v1/memory/summary", headers=headers_1)
        assert r_sum.status_code == 200
        assert r_sum.json()["total_memories"] == 0

        # Orchestration: task with organization_id=None must fail closed
        orch = await get_orchestrator()
        unowned_task = OrchestrationTask(
            task_type=TaskType.INVESTIGATION,
            title="Unowned Task",
            description="No org",
            organization_id=None,
        )
        orch._tasks[unowned_task.task_id] = unowned_task

        r_task = await client.get(f"/api/v1/orchestration/tasks/{unowned_task.task_id}", headers=headers_1)
        assert r_task.status_code == 404

        stats_org1 = await orch.get_stats(organization_id=org_1.id)
        assert stats_org1["total_tasks"] == 0

    async def test_collaboration_and_chat_tenant_propagation(self):
        pipeline = CollaborationPipeline()
        missing_org_task = CollaborativeTask(
            strategy=CollaborationStrategy.CHAIN,
            task_type="test",
            description="Missing org",
            agent_names=["nonexistent"],
        )
        with pytest.raises(ValueError, match="organization_id"):
            CollaborationPipeline._resolve_tenant(missing_org_task)

        # Chat confirmation keys must not collide across orgs or users
        agent = ChatOrchestratorAgent()
        ctx_org1 = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.ORCHESTRATION,
            payload={"message": "deploy wazuh", "conversation_id": "shared-conv"},
            organization_id=1,
            user_id=10,
            correlation_id="c1",
        )
        res1 = await agent.execute(ctx_org1)
        assert res1.output["intent"] == "confirm"
        assert (1, 10, "shared-conv") in agent._pending_confirmations

        # Different user/org sending "yes" on same conversation_id does NOT trigger org1 confirmation
        ctx_org2 = AgentExecutionContext(
            task_id=str(uuid4()),
            capability=AgentCapability.ORCHESTRATION,
            payload={"message": "yes", "conversation_id": "shared-conv"},
            organization_id=2,
            user_id=20,
            correlation_id="c2",
        )
        res2 = await agent.execute(ctx_org2)
        assert (1, 10, "shared-conv") in agent._pending_confirmations
        assert res2.output["intent"] != "deploy_service"
