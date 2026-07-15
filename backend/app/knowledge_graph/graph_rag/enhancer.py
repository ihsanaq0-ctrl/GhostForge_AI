"""GraphRAG — enriches RAG results with knowledge graph context.

Sits between the RAG MemoryRetriever and the Orchestrator/Planner.
Takes retrieval results, queries the knowledge graph for related
entities, and appends graph context to enrich planning decisions.

This makes retrieval "graph-aware": a memory about a phishing campaign
doesn't just return similar text — it also surfaces the threat actor,
related IOCs, and past cases from the graph.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.knowledge_graph.base.models import (
    EntityNode,
    EntityType,
    GraphQuery,
    Subgraph,
)
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import RelationshipType
from app.knowledge_graph.traversal.engine import GraphTraversalEngine
from app.memory.base.models import MemoryRecord
from app.rag.schemas.rag import RetrievalResult

logger = logging.getLogger("ghostforge.knowledge_graph.graph_rag")


class GraphRAGEnhancer:
    """Enriches RAG retrieval results with knowledge graph context.

    Pipeline:
        1. MemoryRetriever returns rank-ordered MemoryRecord list
        2. GraphRAGEnhancer.extract_entities_from_records() → EntityNodes
        3. GraphRAGEnhancer.enrich() → queries graph for related entities
        4. Returns EnrichedRetrieval with original records + graph context

    The enriched context includes:
    - Related threat actors, campaigns, IOCs
    - Past case/alert relationships
    - Decision paths that led to similar outcomes
    - Community clusters (groups of related entities)
    """

    def __init__(
        self,
        graph_store: GraphStore,
        traversal_engine: GraphTraversalEngine,
    ) -> None:
        """Initialize GraphRAG enhancer.

        Args:
            graph_store: The knowledge graph store.
            traversal_engine: Engine for graph traversal.
        """
        self._store = graph_store
        self._traversal = traversal_engine
        self._logger = logging.getLogger("ghostforge.knowledge_graph.graph_rag")

    async def enrich(
        self,
        retrieval_result: RetrievalResult,
        max_depth: int = 2,
        max_nodes_per_record: int = 10,
    ) -> EnrichedRetrieval:
        """Enrich retrieval results with graph context.

        For each record in the retrieval result:
        1. Look for matching entity nodes in the graph
        2. Traverse from those nodes to find related entities
        3. Merge all found graph context

        Args:
            retrieval_result: Results from MemoryRetriever.
            max_depth: How far to traverse from matched entities.
            max_nodes_per_record: Max graph nodes to add per record.

        Returns:
            EnrichedRetrieval with original + graph context.
        """
        import time
        start_time = time.monotonic()

        all_graph_nodes: Dict[UUID, EntityNode] = {}
        all_graph_relationships: List[Any] = []
        entity_types_found: set = set()

        for record in retrieval_result.records[:10]:  # Top 10 records
            # Try to find graph entities matching this memory
            matched_entities = self._find_entities_for_record(record)

            for entity in matched_entities[:max_nodes_per_record]:
                all_graph_nodes[entity.entity_id] = entity
                entity_types_found.add(entity.entity_type)

                # Traverse to find related entities using public query API
                query = GraphQuery(
                    query_text="",
                    max_depth=max_depth,
                    limit=max_nodes_per_record,
                )
                result = await self._traversal.query(query, strategy="bfs")

                for nid, node in result.subgraph.nodes.items():
                    all_graph_nodes[nid] = node
                    entity_types_found.add(node.entity_type)

                all_graph_relationships.extend(result.subgraph.relationships)

        # Build the graph context
        graph_context = Subgraph(
            nodes=all_graph_nodes,
            relationships=all_graph_relationships,
        )

        elapsed_ms = (time.monotonic() - start_time) * 1000

        return EnrichedRetrieval(
            original_retrieval=retrieval_result,
            graph_context=graph_context,
            entity_types_found=list(entity_types_found),
            enrichment_time_ms=elapsed_ms,
            graph_node_count=len(all_graph_nodes),
            graph_edge_count=len(all_graph_relationships),
        )

    async def graph_search(
        self,
        query_text: str,
        entity_types: Optional[List[EntityType]] = None,
        relationship_types: Optional[List[RelationshipType]] = None,
        limit: int = 20,
        max_depth: int = 2,
    ) -> Subgraph:
        """Direct graph search — bypass vector search, use graph relationships.

        Useful for:
        - Relationship discovery ("what else is this actor connected to?")
        - Graph-first queries when vector search is unnecessary
        - Proactive threat hunting via graph patterns

        Args:
            query_text: Text to match against entity names/descriptions.
            entity_types: Optional filter by entity types.
            relationship_types: Optional filter by relationship types.
            limit: Max results.
            max_depth: Traversal depth from matched entities.

        Returns:
            Subgraph of matching entities and their relationships.
        """
        gq = GraphQuery(
            query_text=query_text,
            entity_types=entity_types,
            relationship_types=relationship_types,
            limit=limit,
            max_depth=max_depth,
        )

        result = await self._traversal.query(gq)
        return result.subgraph

    def compute_graph_relevance_score(
        self, record: MemoryRecord, graph_context: Subgraph
    ) -> float:
        """Compute a relevance boost score based on graph relationships.

        A memory that's well-connected in the graph gets a relevance boost.
        Factors:
        - Number of graph connections (degree centrality)
        - Diversity of entity types connected to
        - Average relationship weight

        Args:
            record: The memory record to score.
            graph_context: The graph context subgraph.

        Returns:
            Boost factor (0.0-0.3) to add to the RAG ranking score.
        """
        if not graph_context.nodes:
            return 0.0

        # Find nodes linked to this memory
        linked_nodes = 0
        total_weight = 0.0
        unique_types: set = set()

        memory_id_str = str(record.metadata.memory_id)
        for node in graph_context.nodes.values():
            if str(node.source_memory_id) == memory_id_str:
                linked_nodes += 1
                unique_types.add(node.entity_type)
                total_weight += node.importance_score

        if linked_nodes == 0:
            return 0.0

        # Boost: each connection adds value, diversity adds more
        connection_score = min(linked_nodes / 10, 0.15)
        diversity_score = min(len(unique_types) * 0.03, 0.10)
        weight_score = (total_weight / linked_nodes) * 0.05

        return round(min(connection_score + diversity_score + weight_score, 0.3), 4)

    def _find_entities_for_record(self, record: MemoryRecord) -> List[EntityNode]:
        """Find graph entities that correspond to a memory record.

        Tries multiple strategies:
        1. Exact source_memory_id match
        2. Name/title match
        3. Tag overlap

        Args:
            record: The memory record.

        Returns:
            List of matching entity nodes.
        """
        matched: List[EntityNode] = []
        seen: set = set()

        memory_id = record.metadata.memory_id
        title = record.metadata.title
        tags = record.metadata.tags

        # Strategy 1: source_memory_id match
        for node in self._store.get_all_nodes():
            if node.source_memory_id == memory_id:
                if node.entity_id not in seen:
                    matched.append(node)
                    seen.add(node.entity_id)

        # Strategy 2: name/title match
        name_match = self._store.find_entity_by_name(title)
        if name_match and name_match.entity_id not in seen:
            matched.append(name_match)
            seen.add(name_match.entity_id)

        # Strategy 3: tag overlap (partial)
        for tag in tags:
            tag_ids = self._store.get_nodes_by_tag(tag)
            for eid in list(tag_ids)[:3]:  # Limit tag matches
                if eid not in seen:
                    node = self._store.get_node(eid)
                    if node:
                        matched.append(node)
                        seen.add(eid)

        return matched

    async def health_check(self) -> dict:
        """Check GraphRAG health."""
        try:
            traversal_health = await self._traversal.health_check()
            store_stats = self._store.get_stats()
            return {
                "healthy": True,
                "traversal": traversal_health.get("healthy", False),
                "graph_size": {
                    "nodes": store_stats["node_count"],
                    "edges": store_stats["relationship_count"],
                },
            }
        except Exception as e:
            return {"healthy": False, "error": str(e)}


class EnrichedRetrieval:
    """Enhanced retrieval result with graph context appended."""

    def __init__(
        self,
        original_retrieval: RetrievalResult,
        graph_context: Subgraph,
        entity_types_found: List[str],
        enrichment_time_ms: float,
        graph_node_count: int,
        graph_edge_count: int,
    ) -> None:
        """Initialize enriched retrieval.

        Args:
            original_retrieval: The original RAG retrieval result.
            graph_context: Subgraph of related entities.
            entity_types_found: Entity types discovered.
            enrichment_time_ms: Time spent on graph enrichment.
            graph_node_count: Number of graph nodes added.
            graph_edge_count: Number of graph edges added.
        """
        self.original_retrieval = original_retrieval
        self.graph_context = graph_context
        self.entity_types_found = entity_types_found
        self.enrichment_time_ms = enrichment_time_ms
        self.graph_node_count = graph_node_count
        self.graph_edge_count = graph_edge_count
        self.total_records = len(original_retrieval.records)
        self.total_time_ms = original_retrieval.retrieval_time_ms + enrichment_time_ms

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for API responses."""
        return {
            "original_retrieval": {
                "records_count": self.total_records,
                "retrieval_time_ms": self.original_retrieval.retrieval_time_ms,
                "strategy_used": self.original_retrieval.strategy_used.value,
            },
            "graph_context": {
                "node_count": self.graph_node_count,
                "edge_count": self.graph_edge_count,
                "entity_types_found": self.entity_types_found,
            },
            "enrichment_time_ms": self.enrichment_time_ms,
            "total_time_ms": self.total_time_ms,
        }
