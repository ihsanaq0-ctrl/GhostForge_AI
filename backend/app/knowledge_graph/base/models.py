"""Knowledge Graph — entity and relationship Pydantic models."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from app.knowledge_graph.base.types import EntityType, RelationshipType


class EntityNode(BaseModel):
    """A node in the knowledge graph representing an entity."""

    entity_id: UUID = Field(default_factory=uuid4, description="Unique entity ID")
    entity_type: EntityType = Field(description="Type of entity")
    name: str = Field(min_length=1, max_length=512, description="Entity name/label")
    description: str = Field(default="", max_length=4096, description="Entity description")
    properties: Dict[str, Any] = Field(
        default_factory=dict, description="Arbitrary key-value properties"
    )
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    source_memory_id: Optional[UUID] = Field(
        default=None, description="Link back to originating MemoryRecord"
    )
    source_decision_id: Optional[str] = Field(
        default=None, description="Link back to originating decision"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    confidence: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Confidence in entity accuracy"
    )
    importance_score: float = Field(
        default=0.5, ge=0.0, le=1.0, description="Severity/importance weight"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )


class Relationship(BaseModel):
    """An edge in the knowledge graph connecting two entities."""

    relationship_id: UUID = Field(default_factory=uuid4, description="Unique relationship ID")
    source_id: UUID = Field(description="Source entity ID")
    target_id: UUID = Field(description="Target entity ID")
    relationship_type: RelationshipType = Field(description="Type of relationship")
    properties: Dict[str, Any] = Field(
        default_factory=dict, description="Edge properties (weight, timestamp, etc.)"
    )
    weight: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Relationship strength/confidence"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None)
    )
    bidirectional: bool = Field(
        default=False, description="If true, traversal works in both directions"
    )


class GraphPath(BaseModel):
    """A path through the graph — sequence of nodes and edges."""

    nodes: List[EntityNode] = Field(description="Nodes along the path")
    relationships: List[Relationship] = Field(description="Edges connecting the nodes")
    total_weight: float = Field(default=0.0, description="Sum of edge weights")
    length: int = Field(default=0, description="Number of hops")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class Subgraph(BaseModel):
    """A subset of the graph — used for query results and visualization."""

    nodes: Dict[UUID, EntityNode] = Field(
        default_factory=dict, description="Nodes in the subgraph, keyed by ID"
    )
    relationships: List[Relationship] = Field(
        default_factory=list, description="Edges connecting the nodes"
    )
    root_node_id: Optional[UUID] = Field(default=None, description="Query origin")
    total_nodes_reachable: int = Field(
        default=0, description="Total reachable nodes (may exceed what's returned)"
    )

    def add_node(self, node: EntityNode) -> None:
        """Add a node, deduplicating by entity_id."""
        self.nodes[node.entity_id] = node

    def add_relationship(self, rel: Relationship) -> None:
        """Add a relationship if both endpoints exist in the subgraph."""
        if rel.source_id in self.nodes and rel.target_id in self.nodes:
            for existing in self.relationships:
                if existing.relationship_id == rel.relationship_id:
                    return
            self.relationships.append(rel)

    def merge(self, other: Subgraph) -> Subgraph:
        """Merge another subgraph into this one."""
        for node_id, node in other.nodes.items():
            self.nodes[node_id] = node
        for rel in other.relationships:
            if rel.source_id in self.nodes and rel.target_id in self.nodes:
                self.add_relationship(rel)
        return self


class GraphQuery(BaseModel):
    """Query parameters for graph exploration."""

    query_text: str = Field(
        default="", description="Natural language query or entity label fragment"
    )
    root_entity_id: Optional[UUID] = Field(
        default=None, description="Explicit seed entity ID to traverse from"
    )
    entity_types: Optional[List[EntityType]] = Field(
        default=None, description="Filter by entity types"
    )
    relationship_types: Optional[List[RelationshipType]] = Field(
        default=None, description="Filter by relationship types"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    tags: Optional[List[str]] = Field(default=None, description="Filter by tags")
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    min_importance: float = Field(default=0.0, ge=0.0, le=1.0)
    limit: int = Field(default=20, ge=1, le=200)
    offset: int = Field(default=0, ge=0)
    max_depth: int = Field(default=3, ge=1, le=10, description="Max traversal depth")
    include_paths: bool = Field(
        default=False, description="If true, return paths between matching nodes"
    )


class GraphResult(BaseModel):
    """Result from a graph query or traversal."""

    subgraph: Subgraph = Field(description="Matching subgraph")
    paths: List[GraphPath] = Field(
        default_factory=list, description="Paths found (if include_paths=True)"
    )
    query: GraphQuery = Field(description="Original query")
    traversal_time_ms: float = Field(description="Query duration in ms")
    total_entities_found: int = Field(description="Total matching entities")
    strategy_used: str = Field(description="Traversal strategy name")
