"""Knowledge Graph — integration bridge with orchestrator and RAG.

This module wires the knowledge graph into the GhostForge ecosystem:
- Orchestrator planning: enriches context retrieval with graph relationships
- RAG retriever: adds graph relevance boost to ranking
- Dependency injection: makes graph components available via FastAPI DI

Usage in orchestrator:
    from app.knowledge_graph.integration import get_graph_integration
    enhancer = get_graph_integration()
    enriched = await enhancer.enrich_planning_context(task_type, description)
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.knowledge_graph.base.models import EntityNode, EntityType, GraphQuery, Subgraph
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import RelationshipType, TraversalStrategy
from app.knowledge_graph.graph_rag.enhancer import GraphRAGEnhancer
from app.knowledge_graph.traversal.engine import GraphTraversalEngine
from app.memory.base.models import MemoryRecord

logger = logging.getLogger("ghostforge.knowledge_graph.integration")


class GraphIntegration:
    """Integration bridge between the knowledge graph and the rest of GhostForge.

    Provides convenience methods for the orchestrator, planner,
    and RAG retriever to access graph functionality.
    """

    def __init__(
        self,
        store: GraphStore,
        traversal: GraphTraversalEngine,
        enhancer: GraphRAGEnhancer,
    ) -> None:
        """Initialize integration bridge.

        Args:
            store: Graph store instance.
            traversal: Graph traversal engine.
            enhancer: GraphRAG enhancer instance.
        """
        self.store = store
        self.traversal = traversal
        self.enhancer = enhancer
        self._logger = logging.getLogger("ghostforge.knowledge_graph.integration")

    async def enrich_planning_context(
        self,
        task_type: str,
        description: str,
        organization_id: Optional[str] = None,
        max_depth: int = 2,
    ) -> GraphPlanningContext:
        """Enrich planning context with knowledge graph data.

        Queries the graph for:
        1. Entities matching the task type (e.g., past alerts of same type)
        2. Related threat actors, campaigns, IOCs
        3. Decision patterns that worked for similar tasks

        Args:
            task_type: Type of task being planned.
            description: Task description for entity matching.
            organization_id: Tenant scope.
            max_depth: Traversal depth for related entities.

        Returns:
            GraphPlanningContext with enriched data.
        """
        # Step 1: Find entities matching the task description
        gq = GraphQuery(
            query_text=description,
            limit=10,
            max_depth=max_depth,
            organization_id=organization_id,
        )
        matched_entities = self.store.query_nodes(gq)

        # Step 2: Traverse from matched entities to find related context
        related_subgraph = Subgraph()
        entity_types_seen: set = set()
        high_confidence_paths: int = 0

        for entity in matched_entities[:5]:
            entity_types_seen.add(entity.entity_type)
            neighbor_query = GraphQuery(
                query_text="",
                max_depth=max_depth,
                limit=10,
                organization_id=organization_id,
            )
            result = await self.traversal.query(neighbor_query)
            related_subgraph.merge(result.subgraph)

            # Count high-confidence paths for signal
            for path in result.paths:
                if path.total_weight > 0.7:
                    high_confidence_paths += 1

        # Step 3: Extract relevant insights
        related_entities = list(related_subgraph.nodes.values())

        # Determine task_type matches from entity types
        entity_type_map: Dict[str, int] = {}
        for et in entity_types_seen:
            entity_type_map[et.value] = entity_type_map.get(et.value, 0) + 1

        # Build context
        context = GraphPlanningContext(
            matched_entity_count=len(matched_entities),
            related_entity_count=len(related_entities),
            entity_type_distribution=entity_type_map,
            high_confidence_path_count=high_confidence_paths,
            subgraph=related_subgraph,
            has_relevant_context=len(related_entities) > 0,
        )

        self._logger.info(
            "Planning context enriched",
            extra={
                "task_type": task_type,
                "matched_entities": context.matched_entity_count,
                "related_entities": context.related_entity_count,
                "high_confidence_paths": high_confidence_paths,
            },
        )

        return context

    async def record_execution_as_entity(
        self,
        name: str,
        entity_type: EntityType,
        description: str,
        properties: Dict[str, Any],
        tags: List[str],
        source_memory_id: Optional[UUID] = None,
        organization_id: Optional[str] = None,
        confidence: float = 0.5,
    ) -> EntityNode:
        """Record a task execution or decision as a graph entity.

        Called by the orchestrator after task completion to persist
        the outcome as a graph-queryable entity.

        Args:
            name: Entity name (e.g., "Investigation #123").
            entity_type: Type of entity.
            description: Entity description.
            properties: Additional key-value properties.
            tags: Tags for categorization.
            source_memory_id: Link to the resulting MemoryRecord.
            organization_id: Tenant scope.
            confidence: Confidence in this entity (0.0-1.0).

        Returns:
            The created EntityNode.
        """
        node = EntityNode(
            entity_type=entity_type,
            name=name,
            description=description,
            properties=properties,
            tags=tags,
            source_memory_id=source_memory_id,
            organization_id=organization_id,
            confidence=confidence,
        )
        return self.store.add_node(node)

    async def link_entities(
        self,
        source_id: UUID,
        target_id: UUID,
        rel_type: RelationshipType,
        weight: float = 1.0,
        properties: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Create a relationship between two entities.

        Args:
            source_id: Source entity ID.
            target_id: Target entity ID.
            rel_type: Type of relationship.
            weight: Relationship strength (0.0-1.0).
            properties: Optional edge properties.

        Returns:
            Created Relationship.
        """
        from app.knowledge_graph.base.models import Relationship
        rel = Relationship(
            source_id=source_id,
            target_id=target_id,
            relationship_type=rel_type,
            weight=weight,
            properties=properties or {},
        )
        return self.store.add_relationship(rel)


class GraphPlanningContext:
    """Enriched planning context from the knowledge graph.

    Returned by GraphIntegration.enrich_planning_context() and
    consumed by PlanningEngine to adjust planning decisions.
    """

    def __init__(
        self,
        matched_entity_count: int = 0,
        related_entity_count: int = 0,
        entity_type_distribution: Optional[Dict[str, int]] = None,
        high_confidence_path_count: int = 0,
        subgraph: Optional[Subgraph] = None,
        has_relevant_context: bool = False,
    ) -> None:
        """Initialize planning context."""
        self.matched_entity_count = matched_entity_count
        self.related_entity_count = related_entity_count
        self.entity_type_distribution = entity_type_distribution or {}
        self.high_confidence_path_count = high_confidence_path_count
        self.subgraph = subgraph or Subgraph()
        self.has_relevant_context = has_relevant_context

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to dict for planner consumption."""
        return {
            "matched_entity_count": self.matched_entity_count,
            "related_entity_count": self.related_entity_count,
            "entity_type_distribution": self.entity_type_distribution,
            "high_confidence_path_count": self.high_confidence_path_count,
            "has_relevant_context": self.has_relevant_context,
            "graph_context_present": self.matched_entity_count > 0,
        }

    @property
    def graph_confidence_boost(self) -> float:
        """Compute a confidence boost for the planner based on graph context.

        Returns 0.0-0.15 boost factor:
        - Having matched entities → 0.05
        - Having related entities → 0.03
        - High confidence paths → 0.05
        - Diverse entity types → 0.02
        """
        boost = 0.0
        if self.matched_entity_count > 0:
            boost += 0.05
        if self.related_entity_count > 2:
            boost += 0.03
        if self.high_confidence_path_count > 0:
            boost += min(self.high_confidence_path_count * 0.02, 0.05)
        if len(self.entity_type_distribution) >= 3:
            boost += 0.02
        return round(min(boost, 0.15), 4)


# ======================================================================
# Singleton access
# ======================================================================

_integration_instance: Optional[GraphIntegration] = None


def get_graph_integration(
    store: Optional[GraphStore] = None,
    traversal: Optional[GraphTraversalEngine] = None,
    enhancer: Optional[GraphRAGEnhancer] = None,
) -> GraphIntegration:
    """Get or create the GraphIntegration singleton.

    Args:
        store: Graph store (required on first call).
        traversal: Traversal engine (required on first call).
        enhancer: GraphRAG enhancer (required on first call).

    Returns:
        GraphIntegration singleton.
    """
    global _integration_instance

    if _integration_instance is not None:
        return _integration_instance

    if store is None or traversal is None or enhancer is None:
        raise RuntimeError(
            "GraphIntegration not initialized. Call with store, traversal, and enhancer first."
        )

    _integration_instance = GraphIntegration(store, traversal, enhancer)
    logger.info("GraphIntegration initialized")
    return _integration_instance
