"""Knowledge Graph module for GhostForge AI.

Phase 5: Knowledge Graph & Multi-Agent Collaboration.

Provides graph-based memory traversal, relationship-aware retrieval,
and GraphRAG integration alongside vector search.

Core types (always importable):
    EntityType, RelationshipType, TraversalStrategy
    EntityNode, Relationship, GraphPath, Subgraph, GraphQuery, GraphResult
    GraphStore, GraphTraversalEngine

GraphRAG & Integration (need RAG/memory deps):
    GraphRAGEnhancer -> from app.knowledge_graph.graph_rag.enhancer
    GraphIntegration -> from app.knowledge_graph.integration
    GraphPlanningContext -> from app.knowledge_graph.integration
"""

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
from app.knowledge_graph.traversal.engine import GraphTraversalEngine

__all__ = [
    # Types
    "EntityType",
    "RelationshipType",
    "TraversalStrategy",
    # Models
    "EntityNode",
    "Relationship",
    "GraphPath",
    "Subgraph",
    "GraphQuery",
    "GraphResult",
    # Store
    "GraphStore",
    # Traversal
    "GraphTraversalEngine",
]
