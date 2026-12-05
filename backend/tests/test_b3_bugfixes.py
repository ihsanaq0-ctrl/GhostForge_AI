"""Phase B3 regression tests: RAG, Qdrant, Knowledge Graph, & RL Learning."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from app.core.config import settings
from app.knowledge_graph.api import endpoints as kg_endpoints
from app.main import app
from app.memory.base.models import MemoryContent, MemoryMetadata, MemoryRecord
from app.memory.base.types import MemoryScope, MemoryType, RetentionPolicy, SearchStrategy
from app.rag.config import rag_config
from app.rag.retrieval.hybrid_search import HybridSearchEngine
from app.rag.schemas.rag import RetrievalRequest, SearchCandidate
from app.rag.vectorstore.collections import CollectionManager
from app.rag.vectorstore.qdrant_backend import QdrantBackend


def test_rag_config_inherits_qdrant_settings():
    assert rag_config.QDRANT_URL == settings.QDRANT_URL
    assert rag_config.QDRANT_API_KEY == settings.QDRANT_API_KEY


@pytest.mark.asyncio
async def test_qdrant_backend_stores_uuid_payload_and_filters_org_id():
    backend = QdrantBackend(qdrant_url="http://localhost:6333", api_key="test-key")
    backend._collection_manager.ensure_collection = AsyncMock()
    backend._client.upsert = AsyncMock()

    orig_uuid = uuid4()
    await backend.store_memory_vector(
        memory_id=orig_uuid,
        embedding=[0.1, 0.2, 0.3],
        payload={"organization_id": "42", "memory_type": "investigation"},
    )

    upsert_kwargs = backend._client.upsert.call_args.kwargs
    pt = upsert_kwargs["points"][0]
    assert pt.payload["memory_id"] == str(orig_uuid)
    assert pt.payload["organization_id"] == "42"

    # Mock search return with truncated numeric ID + full UUID in payload
    fake_hit = SimpleNamespace(
        id=int(orig_uuid.int % (2**63 - 1)),
        score=0.91,
        payload={"memory_id": str(orig_uuid), "organization_id": "42"},
    )
    backend._client.search = AsyncMock(return_value=[fake_hit])

    candidates = await backend.semantic_search(
        query_embedding=[0.1, 0.2, 0.3],
        limit=5,
        filters={"organization_id": "42", "memory_types": [MemoryType.INVESTIGATION]},
    )

    assert len(candidates) == 1
    assert isinstance(candidates[0], SearchCandidate)
    assert candidates[0].memory_id == orig_uuid
    assert candidates[0].semantic_score == pytest.approx(0.91)

    search_filter = backend._client.search.call_args.kwargs["query_filter"]
    assert search_filter is not None
    keys = [c.key for c in search_filter.must]
    assert "organization_id" in keys
    assert "memory_type" in keys


@pytest.mark.asyncio
async def test_collection_manager_get_stats_handles_qdrant_schema():
    mock_client = MagicMock()
    mock_client.get_collection = AsyncMock(
        return_value=SimpleNamespace(
            points_count=12,
            vectors_count=12,
            indexed_vectors_count=12,
            segments_count=2,
        )
    )
    mgr = CollectionManager(mock_client)
    stats = await mgr.get_collection_stats("ghostforge_memories")
    assert stats["healthy"] is True
    assert stats["points_count"] == 12
    assert stats["segment_count"] == 2


@pytest.mark.asyncio
async def test_hybrid_search_enforces_org_filter_and_hydration_guard():
    org1_id = uuid4()
    org2_id = uuid4()

    rec_org1 = MemoryRecord(
        metadata=MemoryMetadata(
            memory_id=org1_id,
            memory_type=MemoryType.INVESTIGATION,
            title="Org 1 finding",
            scope=MemoryScope.ORGANIZATIONAL,
            retention_policy=RetentionPolicy.PERMANENT,
            organization_id="1",
        ),
        content=MemoryContent(raw={"a": 1}, summary="org1"),
    )
    rec_org2 = MemoryRecord(
        metadata=MemoryMetadata(
            memory_id=org2_id,
            memory_type=MemoryType.INVESTIGATION,
            title="Org 2 finding",
            scope=MemoryScope.ORGANIZATIONAL,
            retention_policy=RetentionPolicy.PERMANENT,
            organization_id="2",
        ),
        content=MemoryContent(raw={"b": 2}, summary="org2"),
    )

    mock_mm = MagicMock()
    mock_mm.retrieve_memory = AsyncMock(side_effect=lambda mid: {org1_id: rec_org1, org2_id: rec_org2}.get(mid))
    mock_qdrant = MagicMock()
    mock_qdrant.semantic_search = AsyncMock(
        return_value=[
            SearchCandidate(memory_id=org1_id, semantic_score=0.9, source="semantic"),
            SearchCandidate(memory_id=org2_id, semantic_score=0.8, source="semantic"),
        ]
    )

    engine = HybridSearchEngine(mock_mm, mock_qdrant)
    req = RetrievalRequest(
        query_text="finding",
        strategy=SearchStrategy.SEMANTIC,
        organization_id="1",
        limit=5,
    )
    _, records = await engine.search(req, [0.1, 0.2])

    assert mock_qdrant.semantic_search.call_args.kwargs["filters"]["organization_id"] == "1"
    assert org1_id in records
    assert org2_id not in records


@pytest.mark.asyncio
async def test_knowledge_graph_routes_single_prefix_and_async_startup():
    route_paths = {getattr(r, "path", "") for r in app.routes}
    assert "/api/v1/knowledge-graph/summary" in route_paths
    assert "/api/v1/knowledge-graph/health" in route_paths
    assert "/api/v1/knowledge-graph/knowledge-graph/summary" not in route_paths

    orig_store = kg_endpoints._graph_store
    orig_engine = kg_endpoints._traversal_engine
    orig_rag = kg_endpoints._graph_rag
    try:
        kg_endpoints._graph_store = None
        kg_endpoints._traversal_engine = None
        kg_endpoints._graph_rag = None
        with patch(
            "app.knowledge_graph.base.store.GraphStore.load_from_disk",
            new_callable=AsyncMock,
            return_value=True,
        ) as mock_load:
            await kg_endpoints.init_graph_components_async()
        mock_load.assert_awaited_once()
        assert kg_endpoints._graph_store is not None
    finally:
        kg_endpoints._graph_store = orig_store
        kg_endpoints._traversal_engine = orig_engine
        kg_endpoints._graph_rag = orig_rag


@pytest.mark.asyncio
async def test_knowledge_graph_traversal_root_entity_id_avoids_name_collision():
    from app.knowledge_graph.base.models import EntityNode, GraphQuery, Relationship
    from app.knowledge_graph.base.store import GraphStore
    from app.knowledge_graph.base.types import EntityType, RelationshipType, TraversalStrategy
    from app.knowledge_graph.traversal.engine import GraphTraversalEngine

    store = GraphStore()
    n1 = EntityNode(entity_type=EntityType.IOC, name="server", organization_id="1")
    n1_child = EntityNode(entity_type=EntityType.HOST, name="child-1", organization_id="1")
    n2 = EntityNode(entity_type=EntityType.IOC, name="server-2", organization_id="1")
    store.add_node(n1)
    store.add_node(n1_child)
    store.add_node(n2)
    store.add_relationship(
        Relationship(
            source_id=n1.entity_id,
            target_id=n1_child.entity_id,
            relationship_type=RelationshipType.OBSERVED_ON,
            organization_id="1",
        )
    )

    engine = GraphTraversalEngine(store)
    result = await engine.query(
        GraphQuery(query_text="server", root_entity_id=n1.entity_id, organization_id="1"),
        strategy=TraversalStrategy.DFS,
    )

    assert n1.entity_id in result.subgraph.nodes
    assert n1_child.entity_id in result.subgraph.nodes
    assert n2.entity_id not in result.subgraph.nodes
