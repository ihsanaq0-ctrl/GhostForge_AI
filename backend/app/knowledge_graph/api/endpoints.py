"""Knowledge Graph — REST API endpoints.

Provides:
- POST /knowledge-graph/entities — Create an entity
- GET /knowledge-graph/entities/{entity_id} — Get entity details
- GET /knowledge-graph/entities — Search/list entities
- POST /knowledge-graph/relationships — Create a relationship
- GET /knowledge-graph/neighbors/{entity_id} — Get neighborhood
- POST /knowledge-graph/traverse — Traverse with strategy
- POST /knowledge-graph/shortest-path — Find shortest path
- GET /knowledge-graph/stats — Graph statistics
- POST /knowledge-graph/graph-rag — Enrich RAG results with graph context
- GET /knowledge-graph/health — Health check
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_current_user
from app.knowledge_graph.base.models import (
    EntityNode,
    EntityType,
    GraphPath,
    GraphQuery,
    GraphResult,
    Relationship,
    RelationshipType,
    Subgraph,
)
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import TraversalStrategy
from app.knowledge_graph.graph_rag.enhancer import GraphRAGEnhancer
from app.knowledge_graph.traversal.engine import GraphTraversalEngine

logger = logging.getLogger("ghostforge.knowledge_graph.api")

router = APIRouter(prefix="/knowledge-graph", tags=["knowledge-graph"])


# ======================================================================
# Dependencies — will be wired via init_dependencies
# ======================================================================

_graph_store: Optional[GraphStore] = None
_traversal_engine: Optional[GraphTraversalEngine] = None
_graph_rag: Optional[GraphRAGEnhancer] = None


def get_graph_store() -> GraphStore:
    """Get graph store singleton."""
    if _graph_store is None:
        raise HTTPException(status_code=503, detail="Graph store not initialized")
    return _graph_store


def get_traversal_engine() -> GraphTraversalEngine:
    """Get traversal engine singleton."""
    if _traversal_engine is None:
        raise HTTPException(status_code=503, detail="Traversal engine not initialized")
    return _traversal_engine


def get_graph_rag() -> GraphRAGEnhancer:
    """Get GraphRAG enhancer singleton."""
    if _graph_rag is None:
        raise HTTPException(status_code=503, detail="GraphRAG not initialized")
    return _graph_rag


def init_graph_components() -> None:
    """Initialize knowledge graph components (call from app startup).

    Loads persisted data from disk if available.
    """
    global _graph_store, _traversal_engine, _graph_rag

    if _graph_store is not None:
        logger.info("Knowledge graph components already initialized")
        return

    _graph_store = GraphStore()

    # Load checkpoint from disk (non-blocking, best-effort)
    import asyncio
    try:
        asyncio.get_event_loop().run_until_complete(
            _graph_store.load_from_disk()
        )
    except Exception as e:
        logger.warning("Knowledge graph checkpoint load skipped", extra={"error": str(e)})

    _traversal_engine = GraphTraversalEngine(_graph_store)
    _graph_rag = GraphRAGEnhancer(_graph_store, _traversal_engine)

    logger.info(
        "Knowledge graph components initialized",
        extra={
            "store": "GraphStore",
            "traversal": "GraphTraversalEngine",
            "graph_rag": "GraphRAGEnhancer",
        },
    )


# ======================================================================
# Entity endpoints
# ======================================================================


@router.post("/entities", response_model=EntityNode, status_code=201)
async def create_entity(
    entity: EntityNode,
    current_user: dict = Depends(get_current_user),
    store: GraphStore = Depends(get_graph_store),
) -> EntityNode:
    """Create a new entity node in the knowledge graph.

    Args:
        entity: Entity data to create.

    Returns:
        The created entity with assigned UUID.
    """
    stored = store.add_node(entity)
    logger.info(
        "Entity created",
        extra={
            "entity_id": str(stored.entity_id),
            "entity_type": stored.entity_type.value,
            "name": stored.name,
        },
    )
    return stored


@router.get("/entities/{entity_id}", response_model=EntityNode)
async def get_entity(
    entity_id: UUID,
    current_user: dict = Depends(get_current_user),
    store: GraphStore = Depends(get_graph_store),
) -> EntityNode:
    """Get an entity by ID.

    Args:
        entity_id: UUID of the entity.

    Returns:
        EntityNode if found.

    Raises:
        HTTPException 404: If entity not found.
    """
    entity = store.get_node(entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")
    return entity


@router.get("/entities", response_model=List[EntityNode])
async def list_entities(
    current_user: dict = Depends(get_current_user),
    query_text: str = Query("", description="Search text (matches name/description)"),
    entity_type: Optional[str] = Query(None, description="Filter by entity type"),
    tag: Optional[str] = Query(None, description="Filter by tag"),
    min_confidence: float = Query(0.0, ge=0.0, le=1.0),
    min_importance: float = Query(0.0, ge=0.0, le=1.0),
    limit: int = Query(20, ge=1, le=200),
    offset: int = Query(0, ge=0),
    store: GraphStore = Depends(get_graph_store),
) -> List[EntityNode]:
    """Search/list entities in the knowledge graph.

    Args:
        query_text: Text search against name/description.
        entity_type: Optional entity type filter.
        tag: Optional tag filter.
        min_confidence: Minimum confidence threshold.
        min_importance: Minimum importance threshold.
        limit: Max results (1-200).
        offset: Pagination offset.

    Returns:
        List of matching EntityNodes.
    """
    entity_types: Optional[List[EntityType]] = None
    if entity_type:
        try:
            entity_types = [EntityType(entity_type)]
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid entity type: {entity_type}. Valid: {[e.value for e in EntityType]}",
            )

    tags: Optional[List[str]] = None
    if tag:
        tags = [tag]

    gq = GraphQuery(
        query_text=query_text,
        entity_types=entity_types,
        tags=tags,
        min_confidence=min_confidence,
        min_importance=min_importance,
        limit=limit,
        offset=offset,
    )

    return store.query_nodes(gq)


@router.delete("/entities/{entity_id}", status_code=204, response_model=None)
async def delete_entity(
    entity_id: UUID,
    current_user: dict = Depends(get_current_user),
    cascade: bool = Query(False, description="Cascade delete relationships"),
    store: GraphStore = Depends(get_graph_store),
) -> None:
    """Delete an entity.

    Args:
        entity_id: UUID of the entity to delete.
        cascade: If True, also deletes all incident relationships.
    """
    deleted = store.delete_node(entity_id, cascade=cascade)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")


# ======================================================================
# Relationship endpoints
# ======================================================================


@router.post("/relationships", response_model=Relationship, status_code=201)
async def create_relationship(
    rel: Relationship,
    current_user: dict = Depends(get_current_user),
    store: GraphStore = Depends(get_graph_store),
) -> Relationship:
    """Create a relationship between two entities.

    Args:
        rel: Relationship data (source_id, target_id, type, weight).

    Returns:
        The created relationship.

    Raises:
        HTTPException 400: If source or target entity doesn't exist.
    """
    # Validate both entities exist
    if store.get_node(rel.source_id) is None:
        raise HTTPException(
            status_code=400,
            detail=f"Source entity {rel.source_id} not found",
        )
    if store.get_node(rel.target_id) is None:
        raise HTTPException(
            status_code=400,
            detail=f"Target entity {rel.target_id} not found",
        )

    stored = store.add_relationship(rel)
    logger.info(
        "Relationship created",
        extra={
            "rel_id": str(stored.relationship_id),
            "source": str(stored.source_id),
            "target": str(stored.target_id),
            "type": stored.relationship_type.value,
        },
    )
    return stored


@router.get("/relationships/{rel_id}", response_model=Relationship)
async def get_relationship(
    rel_id: UUID,
    current_user: dict = Depends(get_current_user),
    store: GraphStore = Depends(get_graph_store),
) -> Relationship:
    """Get a relationship by ID."""
    rel = store.get_relationship(rel_id)
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Relationship {rel_id} not found")
    return rel


@router.delete("/relationships/{rel_id}", status_code=204, response_model=None)
async def delete_relationship(
    rel_id: UUID,
    current_user: dict = Depends(get_current_user),
    store: GraphStore = Depends(get_graph_store),
) -> None:
    """Delete a relationship."""
    deleted = store.delete_relationship(rel_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Relationship {rel_id} not found")


# ======================================================================
# Traversal endpoints
# ======================================================================


@router.get("/neighbors/{entity_id}", response_model=Subgraph)
async def get_neighbors(
    entity_id: UUID,
    current_user: dict = Depends(get_current_user),
    max_depth: int = Query(1, ge=1, le=10),
    strategy_name: str = Query("bfs", description="Traversal strategy"),
    store: GraphStore = Depends(get_graph_store),
    engine: GraphTraversalEngine = Depends(get_traversal_engine),
) -> Subgraph:
    """Get the neighborhood of an entity.

    Args:
        entity_id: Center entity.
        max_depth: How many hops to traverse (1-10).
        strategy_name: bfs, dfs, weighted_bfs, key_path, community.

    Returns:
        Subgraph of nearby entities and relationships.
    """
    if store.get_node(entity_id) is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")

    try:
        strategy = TraversalStrategy(strategy_name)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid strategy: {strategy_name}. Valid: {[s.value for s in TraversalStrategy]}",
        )

    gq = GraphQuery(query_text="", max_depth=max_depth, limit=100)
    result = await engine.query(gq, strategy=strategy)

    return result.subgraph


@router.post("/traverse", response_model=GraphResult)
async def traverse_graph(
    query: GraphQuery,
    current_user: dict = Depends(get_current_user),
    strategy: TraversalStrategy = Query(
        TraversalStrategy.BFS, description="Traversal strategy"
    ),
    engine: GraphTraversalEngine = Depends(get_traversal_engine),
) -> GraphResult:
    """Execute a graph traversal with the given query and strategy.

    Supports BFS, DFS, weighted BFS, shortest path, all paths,
    community detection, and key path strategies.
    """
    result = await engine.query(query, strategy=strategy)
    return result


@router.post("/shortest-path", response_model=Optional[GraphPath])
async def shortest_path(
    source_id: UUID = Query(..., description="Source entity ID"),
    target_id: UUID = Query(..., description="Target entity ID"),
    current_user: dict = Depends(get_current_user),
    max_depth: int = Query(10, ge=1, le=20),
    engine: GraphTraversalEngine = Depends(get_traversal_engine),
    store: GraphStore = Depends(get_graph_store),
) -> Optional[GraphPath]:
    """Find the shortest weighted path between two entities."""
    if store.get_node(source_id) is None:
        raise HTTPException(status_code=404, detail=f"Source entity {source_id} not found")
    if store.get_node(target_id) is None:
        raise HTTPException(status_code=404, detail=f"Target entity {target_id} not found")

    path = await engine.find_shortest_path(source_id, target_id, max_depth)
    if path is None:
        raise HTTPException(
            status_code=404,
            detail=f"No path found between {source_id} and {target_id} within {max_depth} hops",
        )
    return path


# ======================================================================
# GraphRAG endpoint
# ======================================================================


@router.post("/graph-rag/enrich")
async def enrich_retrieval(
    query_text: str = Query(..., description="Original search query"),
    max_depth: int = Query(2, ge=1, le=5),
    current_user: dict = Depends(get_current_user),
    graph_rag: GraphRAGEnhancer = Depends(get_graph_rag),
) -> Dict[str, Any]:
    """Enrich a text query with knowledge graph context.

    Performs a semantic search and augments results with
    related graph entities and relationships.

    Args:
        query_text: The original search query.
        max_depth: Graph traversal depth.

    Returns:
        Dict with original + enriched graph context.
    """
    try:
        from app.rag.retrieval.retriever import MemoryRetriever

        retriever = MemoryRetriever(memory_manager=None)  # type: ignore
        result = await retriever.retrieve_relevant_memories(query_text)

        enriched = await graph_rag.enrich(result, max_depth=max_depth)
        return {
            "records_count": len(result.records),
            "graph_nodes": enriched.graph_node_count,
            "graph_edges": enriched.graph_edge_count,
            "entity_types": enriched.entity_types_found,
            "total_time_ms": enriched.total_time_ms,
        }
    except ImportError:
        raise HTTPException(status_code=503, detail="RAG retriever not available")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ======================================================================
# Stats & health
# ======================================================================


@router.get("/stats")
async def graph_stats(
    store: GraphStore = Depends(get_graph_store),
) -> Dict[str, Any]:
    """Get knowledge graph statistics."""
    return store.get_stats()


@router.get("/health")
async def health_check(
    engine: GraphTraversalEngine = Depends(get_traversal_engine),
) -> dict:
    """Health check for the knowledge graph system."""
    return await engine.health_check()
