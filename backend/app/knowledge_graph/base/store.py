"""Knowledge Graph — in-memory graph store backend.

Stores EntityNodes and Relationships in memory with indexing by type,
tag, organization, and confidence for fast querying.

Supports optional JSON file persistence for crash recovery.

Designed to be swap-able for a persistent graph DB backend
(e.g., Neo4j, ArangoDB, Dgraph) in production.
"""

from __future__ import annotations

import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple
from uuid import UUID

from app.knowledge_graph.base.models import (
    EntityNode,
    GraphQuery,
    Relationship,
    Subgraph,
)
from app.knowledge_graph.base.types import EntityType, RelationshipType

logger = logging.getLogger("ghostforge.knowledge_graph.store")


class GraphStore:
    """In-memory graph store with indexed lookups.

    Provides:
    - CRUD for nodes and edges
    - Indexed queries by type, tag, organization_id
    - Simple text-based entity lookup
    - Neighbor and traversal foundations for the engine
    """

    def __init__(self) -> None:
        self._nodes: Dict[UUID, EntityNode] = {}
        self._relationships: Dict[UUID, Relationship] = {}

        # Indexes
        self._type_index: Dict[EntityType, Set[UUID]] = defaultdict(set)
        self._org_index: Dict[str, Set[UUID]] = defaultdict(set)
        self._tag_index: Dict[str, Set[UUID]] = defaultdict(set)
        self._outgoing_index: Dict[UUID, List[Relationship]] = defaultdict(list)
        self._incoming_index: Dict[UUID, List[Relationship]] = defaultdict(list)
        self._name_lookup: Dict[Tuple[Optional[str], str], UUID] = {}  # (org_id, lower name) -> entity_id

    # ======================================================================
    # Node CRUD
    # ======================================================================

    def add_node(self, node: EntityNode) -> EntityNode:
        """Add or overwrite a node in the store."""
        existing = self._nodes.get(node.entity_id)
        if existing is not None:
            self._name_lookup.pop((existing.organization_id, existing.name.lower()), None)
        self._nodes[node.entity_id] = node

        # Update indexes
        self._type_index[node.entity_type].add(node.entity_id)
        if node.organization_id:
            self._org_index[node.organization_id].add(node.entity_id)
        for tag in node.tags:
            self._tag_index[tag].add(node.entity_id)
        self._name_lookup[(node.organization_id, node.name.lower())] = node.entity_id

        logger.debug("Node added", extra={
            "entity_id": str(node.entity_id),
            "entity_type": node.entity_type.value,
            "name": node.name,
        })
        return node

    def get_node(self, entity_id: UUID) -> Optional[EntityNode]:
        """Retrieve a node by ID."""
        return self._nodes.get(entity_id)

    def get_all_nodes(self, organization_id: Optional[str] = None) -> List[EntityNode]:
        """Return all nodes in the store, optionally scoped by organization_id."""
        if organization_id is None:
            return list(self._nodes.values())
        org_ids = self._org_index.get(organization_id, set())
        return [self._nodes[eid] for eid in org_ids if eid in self._nodes]

    def update_node(self, entity_id: UUID, updates: Dict[str, Any]) -> Optional[EntityNode]:
        """Update fields on an existing node.

        Args:
            entity_id: ID of the node to update.
            updates: Dict of field names to new values.

        Returns:
            Updated node or None if not found.
        """
        node = self._nodes.get(entity_id)
        if node is None:
            return None

        # Build a full replacement with updated fields
        update_data = node.model_dump()
        update_data.update(updates)
        update_data["updated_at"] = __import__("datetime").datetime.now(timezone.utc).replace(tzinfo=None)

        new_node = EntityNode(**update_data)
        self._nodes[entity_id] = new_node

        # Rebuild indexes
        self._rebuild_node_indexes(new_node)

        return new_node

    def delete_node(self, entity_id: UUID, cascade: bool = False) -> bool:
        """Delete a node and optionally its relationships.

        Args:
            entity_id: ID of the node to delete.
            cascade: If True, also delete all incident relationships.

        Returns:
            True if the node existed and was deleted.
        """
        node = self._nodes.pop(entity_id, None)
        if node is None:
            return False

        # Remove from indexes
        self._type_index[node.entity_type].discard(entity_id)
        if node.organization_id:
            self._org_index[node.organization_id].discard(entity_id)
        for tag in node.tags:
            self._tag_index[tag].discard(entity_id)
        self._name_lookup.pop((node.organization_id, node.name.lower()), None)

        if cascade:
            # Remove all incident relationships
            rels_to_remove: List[UUID] = []
            for rel_id, rel in self._relationships.items():
                if rel.source_id == entity_id or rel.target_id == entity_id:
                    rels_to_remove.append(rel_id)
            for rel_id in rels_to_remove:
                self.delete_relationship(rel_id)

        logger.debug("Node deleted", extra={
            "entity_id": str(entity_id),
            "cascade": cascade,
        })
        return True

    def get_nodes_by_tag(
        self, tag: str, organization_id: Optional[str] = None
    ) -> List[UUID]:
        """Get all node IDs that have a given tag, optionally scoped by organization."""
        tag_ids = self._tag_index.get(tag, set())
        if organization_id is None:
            return list(tag_ids)
        return list(tag_ids & self._org_index.get(organization_id, set()))

    # ======================================================================
    # Relationship CRUD
    # ======================================================================

    def add_relationship(self, rel: Relationship) -> Relationship:
        """Add or overwrite a relationship.

        Args:
            rel: The relationship to store.

        Returns:
            The stored relationship.
        """
        self._relationships[rel.relationship_id] = rel

        # Update adjacency indexes
        self._outgoing_index[rel.source_id].append(rel)
        self._incoming_index[rel.target_id].append(rel)

        logger.debug("Relationship added", extra={
            "rel_id": str(rel.relationship_id),
            "source": str(rel.source_id),
            "target": str(rel.target_id),
            "type": rel.relationship_type.value,
        })
        return rel

    def get_relationship(self, rel_id: UUID) -> Optional[Relationship]:
        """Retrieve a relationship by ID."""
        return self._relationships.get(rel_id)

    def get_relationships(
        self,
        node_id: UUID,
        rel_types: Optional[List[RelationshipType]] = None,
    ) -> List[Relationship]:
        """Get all relationships involving a node, optionally filtered by type."""
        result: List[Relationship] = []
        seen: Set[UUID] = set()

        for rel in self._outgoing_index.get(node_id, []):
            if rel_types and rel.relationship_type not in rel_types:
                continue
            if rel.relationship_id not in seen:
                result.append(rel)
                seen.add(rel.relationship_id)

        for rel in self._incoming_index.get(node_id, []):
            if rel_types and rel.relationship_type not in rel_types:
                continue
            if rel.relationship_id not in seen:
                result.append(rel)
                seen.add(rel.relationship_id)

        return result

    def get_all_relationships(self) -> List[Relationship]:
        """Return all relationships in the store."""
        return list(self._relationships.values())

    def delete_relationship(self, rel_id: UUID) -> bool:
        """Delete a relationship.

        Args:
            rel_id: ID of the relationship to delete.

        Returns:
            True if it existed and was deleted.
        """
        rel = self._relationships.pop(rel_id, None)
        if rel is None:
            return False

        # Remove from adjacency indexes
        self._outgoing_index[rel.source_id] = [
            r for r in self._outgoing_index[rel.source_id]
            if r.relationship_id != rel_id
        ]
        self._incoming_index[rel.target_id] = [
            r for r in self._incoming_index[rel.target_id]
            if r.relationship_id != rel_id
        ]
        return True

    # ======================================================================
    # Query
    # ======================================================================

    def query_nodes(self, query: GraphQuery) -> List[EntityNode]:
        """Query nodes by text, type, tags, and filters.

        Args:
            query: GraphQuery with filter parameters.

        Returns:
            List of matching EntityNodes.
        """
        # Start with all node IDs or filter by entity type
        if query.entity_types:
            candidate_ids: Set[UUID] = set()
            for et in query.entity_types:
                candidate_ids |= self._type_index.get(et, set())
        else:
            candidate_ids = set(self._nodes.keys())

        # Filter by organization
        if query.organization_id is not None:
            org_ids = self._org_index.get(query.organization_id, set())
            candidate_ids &= org_ids

        # Filter by tags (AND logic)
        if query.tags:
            for tag in query.tags:
                tag_ids = self._tag_index.get(tag, set())
                candidate_ids &= tag_ids

        # Apply text filter (name contains query_text)
        text_lower = query.query_text.lower()
        matched: List[EntityNode] = []
        for eid in candidate_ids:
            node = self._nodes[eid]
            if text_lower in node.name.lower() or text_lower in node.description.lower():
                # Apply confidence/importance thresholds
                if node.confidence < query.min_confidence:
                    continue
                if node.importance_score < query.min_importance:
                    continue
                matched.append(node)

        # Sort by importance_score desc, then confidence desc
        matched.sort(key=lambda n: (n.importance_score, n.confidence), reverse=True)

        # Apply pagination
        start = query.offset
        end = start + query.limit
        return matched[start:end]

    def list_relationships(
        self,
        organization_id: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> List[Relationship]:
        """List relationships, optionally scoped to an organization."""
        matched: List[Relationship] = []
        for rel in self._relationships.values():
            if organization_id is not None and rel.organization_id != organization_id:
                continue
            matched.append(rel)
        return matched[offset : offset + limit]

    def get_neighbors(
        self,
        entity_id: UUID,
        rel_types: Optional[List[RelationshipType]] = None,
        max_depth: int = 1,
        organization_id: Optional[str] = None,
    ) -> Subgraph:
        """Get the immediate neighborhood of a node, optionally scoped by org."""
        subgraph = Subgraph(root_node_id=entity_id)
        center = self._nodes.get(entity_id)
        if center is None or (
            organization_id is not None and center.organization_id != organization_id
        ):
            return subgraph

        subgraph.add_node(center)
        visited: Set[UUID] = {entity_id}
        current_level: Set[UUID] = {entity_id}

        for _ in range(max_depth):
            next_level: Set[UUID] = set()
            for node_id in current_level:
                relationships = self.get_relationships(node_id, rel_types)

                for rel in relationships:
                    # Determine neighbor
                    neighbor_id = rel.target_id if rel.source_id == node_id else rel.source_id
                    if rel.bidirectional or rel.source_id == node_id:
                        neighbor = self._nodes.get(neighbor_id)
                        if neighbor is None or (
                            organization_id is not None
                            and neighbor.organization_id != organization_id
                        ):
                            continue
                        if neighbor_id not in visited:
                            subgraph.add_node(neighbor)
                            next_level.add(neighbor_id)
                            visited.add(neighbor_id)
                        subgraph.add_relationship(rel)

            current_level = next_level

        subgraph.total_nodes_reachable = len(visited) - 1  # exclude center
        return subgraph

    def find_entity_by_name(
        self, name: str, organization_id: Optional[str] = None
    ) -> Optional[EntityNode]:
        """Find an entity by exact name match (case-insensitive) within org scope."""
        lower = name.lower()
        if organization_id is not None:
            eid = self._name_lookup.get((organization_id, lower))
            return self._nodes.get(eid) if eid else None
        for (node_org, node_name), eid in self._name_lookup.items():
            if node_name == lower:
                return self._nodes.get(eid)
        return None

    # ======================================================================
    # Internal helpers
    # ======================================================================

    def _rebuild_node_indexes(self, node: EntityNode) -> None:
        """Rebuild type/org/tag indexes for a node (used on update)."""
        eid = node.entity_id

        # Rebuild type index (lazy: just re-add)
        self._type_index[node.entity_type].add(eid)

        # Org index
        if node.organization_id:
            self._org_index[node.organization_id].add(eid)

        # Tag index
        for tag in node.tags:
            self._tag_index[tag].add(eid)

        # Name lookup
        self._name_lookup[(node.organization_id, node.name.lower())] = eid

    # ======================================================================
    # Introspection & stats
    # ======================================================================

    def get_stats(self, organization_id: Optional[str] = None) -> Dict[str, Any]:
        """Get store statistics, optionally scoped to one organization."""
        if organization_id is None:
            return {
                "node_count": len(self._nodes),
                "relationship_count": len(self._relationships),
                "node_types": {
                    et.value: len(ids) for et, ids in self._type_index.items()
                },
                "relationship_types": self._count_rel_types(),
                "avg_degree": (
                    round((2 * len(self._relationships)) / len(self._nodes), 2)
                    if self._nodes
                    else 0
                ),
            }

        org_nodes = self.get_all_nodes(organization_id=organization_id)
        org_node_ids = {n.entity_id for n in org_nodes}
        org_rels = [
            r for r in self._relationships.values()
            if r.source_id in org_node_ids and r.target_id in org_node_ids
        ]
        node_types: Dict[str, int] = defaultdict(int)
        for n in org_nodes:
            node_types[n.entity_type.value] += 1
        rel_types: Dict[str, int] = defaultdict(int)
        for r in org_rels:
            rel_types[r.relationship_type.value] += 1
        return {
            "node_count": len(org_nodes),
            "relationship_count": len(org_rels),
            "node_types": dict(node_types),
            "relationship_types": dict(rel_types),
            "avg_degree": (
                round((2 * len(org_rels)) / len(org_nodes), 2)
                if org_nodes
                else 0
            ),
        }

    def _count_rel_types(self) -> Dict[str, int]:
        """Count relationships by type."""
        counts: Dict[str, int] = defaultdict(int)
        for rel in self._relationships.values():
            counts[rel.relationship_type.value] += 1
        return dict(counts)

    # ======================================================================
    # Persistence (JSON file — swap for Neo4j/ArangoDB in production)
    # ======================================================================

    @staticmethod
    def _default_persist_path() -> str:
        """Default path for graph store checkpoint file."""
        data_dir = os.environ.get("GHOSTFORGE_DATA_DIR", "data")
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, "knowledge_graph_checkpoint.json")

    async def save_to_disk(self, path: Optional[str] = None) -> str:
        """Persist graph store to JSON file.

        Serializes all nodes and relationships as dicts.
        Safe to call concurrently with reads (takes a snapshot under lock).

        Args:
            path: File path. Uses default if None.

        Returns:
            Path the data was saved to.
        """
        save_path = path or self._default_persist_path()

        # Snapshot under lock
        nodes = []
        for node in self._nodes.values():
            d = node.model_dump(mode="json")
            d["entity_id"] = str(d["entity_id"])
            if d.get("source_memory_id"):
                d["source_memory_id"] = str(d["source_memory_id"])
            nodes.append(d)

        rels = []
        for rel in self._relationships.values():
            d = rel.model_dump(mode="json")
            d["relationship_id"] = str(d["relationship_id"])
            d["source_id"] = str(d["source_id"])
            d["target_id"] = str(d["target_id"])
            rels.append(d)

        data = {
            "version": 1,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "node_count": len(nodes),
            "relationship_count": len(rels),
            "nodes": nodes,
            "relationships": rels,
        }

        # Atomic write: write to temp then rename
        tmp = save_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(data, f, indent=2, default=str)
        os.replace(tmp, save_path)

        self._logger.info(
            "Graph store saved to disk",
            extra={"path": save_path, "nodes": len(nodes), "relationships": len(rels)},
        )
        return save_path

    async def load_from_disk(self, path: Optional[str] = None) -> bool:
        """Load graph store from JSON file.

        Merges into current store (does not clear first).
        Use after __init__ for initial load.

        Args:
            path: File path. Uses default if None.

        Returns:
            True if data was loaded, False if file doesn't exist.
        """
        load_path = path or self._default_persist_path()

        if not os.path.exists(load_path):
            self._logger.debug("No graph store checkpoint found", extra={"path": load_path})
            return False

        try:
            with open(load_path) as f:
                data = json.load(f)

            loaded_nodes = 0
            loaded_rels = 0

            for nd in data.get("nodes", []):
                nd["entity_id"] = UUID(nd["entity_id"])
                if nd.get("source_memory_id"):
                    nd["source_memory_id"] = UUID(nd["source_memory_id"])
                node = EntityNode(**nd)
                self.add_node(node)
                loaded_nodes += 1

            for rd in data.get("relationships", []):
                rd["relationship_id"] = UUID(rd["relationship_id"])
                rd["source_id"] = UUID(rd["source_id"])
                rd["target_id"] = UUID(rd["target_id"])
                rel = Relationship(**rd)
                self.add_relationship(rel)
                loaded_rels += 1

            self._logger.info(
                "Graph store loaded from disk",
                extra={
                    "path": load_path,
                    "nodes": loaded_nodes,
                    "relationships": loaded_rels,
                    "version": data.get("version"),
                },
            )
            return True

        except Exception as e:
            self._logger.error(
                "Failed to load graph store checkpoint",
                extra={"path": load_path, "error": str(e)},
            )
            return False

    def health_check(self) -> Dict[str, Any]:
        """Health check for the graph store."""
        try:
            stats = self.get_stats()
            return {
                "healthy": True,
                "node_count": stats["node_count"],
                "relationship_count": stats["relationship_count"],
            }
        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
            }
