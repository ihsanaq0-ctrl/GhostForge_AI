"""Knowledge Graph — traversal engine.

Implements multiple traversal strategies:
- BFS: breadth-first search, level-by-level expansion
- DFS: depth-first search, path-to-leaf exploration
- Weighted BFS: BFS ordered by highest edge weight
- Shortest Path: Dijkstra-like minimum-weight path
- All Paths: enumerate all simple paths up to max_depth
- Community: cluster detection via shared neighbors
- Key Path: high-importance path using importance_score
"""

from __future__ import annotations

import logging
from collections import deque
from typing import Callable, Dict, List, Optional, Set, Tuple
from uuid import UUID

from app.knowledge_graph.base.models import (
    EntityNode,
    GraphPath,
    GraphQuery,
    GraphResult,
    Relationship,
    Subgraph,
)
from app.knowledge_graph.base.store import GraphStore
from app.knowledge_graph.base.types import TraversalStrategy

logger = logging.getLogger("ghostforge.knowledge_graph.traversal")


class GraphTraversalEngine:
    """Graph traversal engine supporting multiple strategies.

    Operates over a GraphStore to find paths, neighborhoods,
    and communities within the knowledge graph.
    """

    def __init__(self, store: GraphStore) -> None:
        """Initialize traversal engine.

        Args:
            store: GraphStore instance for node/edge lookups.
        """
        self._store = store
        self._strategy_map: Dict[TraversalStrategy, Callable] = {
            TraversalStrategy.BFS: self._traverse_bfs,
            TraversalStrategy.DFS: self._traverse_dfs,
            TraversalStrategy.WEIGHTED_BFS: self._traverse_weighted_bfs,
            TraversalStrategy.SHORTEST_PATH: self._traverse_shortest_path,
            TraversalStrategy.ALL_PATHS: self._traverse_all_paths,
            TraversalStrategy.COMMUNITY: self._traverse_community,
            TraversalStrategy.KEY_PATH: self._traverse_key_path,
        }
        logger.info(
            "GraphTraversalEngine initialized",
            extra={"strategies": list(self._strategy_map.keys())},
        )

    async def query(
        self,
        query: GraphQuery,
        strategy: TraversalStrategy = TraversalStrategy.BFS,
    ) -> GraphResult:
        """Execute a graph query using the specified strategy.

        Args:
            query: GraphQuery with filters and parameters.
            strategy: Traversal strategy to use.

        Returns:
            GraphResult with subgraph and optional paths.
        """
        import time
        start_time = time.monotonic()

        # Step 1: Find matching seed nodes (exact ID when provided, else text/filter search)
        if query.root_entity_id is not None:
            seed = self._store.get_node(query.root_entity_id)
            seed_nodes = (
                [seed]
                if seed is not None and self._passes_filters(seed, query)
                else []
            )
        else:
            seed_nodes = self._store.query_nodes(query)

        if not seed_nodes:
            elapsed_ms = (time.monotonic() - start_time) * 1000
            return GraphResult(
                subgraph=Subgraph(),
                query=query,
                traversal_time_ms=elapsed_ms,
                total_entities_found=0,
                strategy_used=strategy.value,
            )

        # Step 2: Traverse from each seed node
        traversal_fn = self._strategy_map.get(strategy, self._traverse_bfs)
        combined = Subgraph()

        for seed in seed_nodes:
            subgraph_or_result = traversal_fn(seed.entity_id, query)
            # Some strategies (SHORTEST_PATH) return GraphResult, others return Subgraph
            if isinstance(subgraph_or_result, GraphResult):
                subgraph = subgraph_or_result.subgraph
            else:
                subgraph = subgraph_or_result
            combined.merge(subgraph)

        # Step 3: Find paths if requested
        paths: List[GraphPath] = []
        if query.include_paths and len(seed_nodes) >= 2:
            for i in range(len(seed_nodes)):
                for j in range(i + 1, len(seed_nodes)):
                    path_result = self._traverse_shortest_path(
                        seed_nodes[i].entity_id,
                        query,
                        target_id=seed_nodes[j].entity_id,
                    )
                    if path_result.paths:
                        paths.extend(path_result.paths)

        elapsed_ms = (time.monotonic() - start_time) * 1000
        total_found = len(combined.nodes)

        return GraphResult(
            subgraph=combined,
            paths=paths,
            query=query,
            traversal_time_ms=elapsed_ms,
            total_entities_found=total_found,
            strategy_used=strategy.value,
        )

    async def find_shortest_path(
        self,
        source_id: UUID,
        target_id: UUID,
        max_depth: int = 10,
        organization_id: Optional[str] = None,
    ) -> Optional[GraphPath]:
        """Find the shortest weighted path between two nodes."""
        query = GraphQuery(
            query_text="",
            organization_id=organization_id,
            max_depth=max_depth,
            limit=100,
        )
        result = self._traverse_shortest_path(source_id, query, target_id=target_id)

        # Find the path that ends at the target_id
        for path in result.paths:
            if path.nodes and path.nodes[-1].entity_id == target_id:
                return path

        # Fallback: return any path
        if result.paths:
            return result.paths[0]
        return None

    # ======================================================================
    # Traversal strategies
    # ======================================================================

    def _traverse_bfs(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """Breadth-first search from a seed node."""
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return subgraph
        subgraph.add_node(seed)

        visited: Set[UUID] = {seed_id}
        queue: deque[Tuple[UUID, int]] = deque([(seed_id, 0)])

        while queue:
            current_id, depth = queue.popleft()
            if depth >= query.max_depth:
                continue

            relationships = self._store.get_relationships(
                current_id, query.relationship_types
            )

            for rel in relationships:
                neighbor_id = rel.target_id if rel.source_id == current_id else rel.source_id
                can_traverse = rel.bidirectional or rel.source_id == current_id
                if can_traverse and neighbor_id not in visited:
                    neighbor = self._store.get_node(neighbor_id)
                    if neighbor and self._passes_filters(neighbor, query):
                        subgraph.add_node(neighbor)
                        visited.add(neighbor_id)
                        queue.append((neighbor_id, depth + 1))

                subgraph.add_relationship(rel)

        subgraph.total_nodes_reachable = len(visited) - 1
        return subgraph

    def _traverse_dfs(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """Depth-first search from a seed node."""
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return subgraph
        subgraph.add_node(seed)

        visited: Set[UUID] = {seed_id}

        def _dfs(current_id: UUID, depth: int) -> None:
            if depth >= query.max_depth:
                return

            relationships = self._store.get_relationships(
                current_id, query.relationship_types
            )

            for rel in relationships:
                neighbor_id = rel.target_id if rel.source_id == current_id else rel.source_id
                can_traverse = rel.bidirectional or rel.source_id == current_id
                if can_traverse and neighbor_id not in visited:
                    neighbor = self._store.get_node(neighbor_id)
                    if neighbor and self._passes_filters(neighbor, query):
                        subgraph.add_node(neighbor)
                        visited.add(neighbor_id)
                        subgraph.add_relationship(rel)
                        _dfs(neighbor_id, depth + 1)

        _dfs(seed_id, 0)
        subgraph.total_nodes_reachable = len(visited) - 1
        return subgraph

    def _traverse_weighted_bfs(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """BFS from seed, prioritizing higher-weight edges."""
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return subgraph
        subgraph.add_node(seed)

        visited: Set[UUID] = {seed_id}
        # Priority queue using sorted list by weight descending
        candidates: List[Tuple[float, UUID, int, Relationship]] = []

        def _add_candidates(node_id: UUID, depth: int) -> None:
            if depth >= query.max_depth:
                return
            rels = self._store.get_relationships(node_id, query.relationship_types)
            for rel in rels:
                neighbor_id = rel.target_id if rel.source_id == node_id else rel.source_id
                can_traverse = rel.bidirectional or rel.source_id == node_id
                if can_traverse and neighbor_id not in visited:
                    candidates.append((-rel.weight, neighbor_id, depth + 1, rel))

        _add_candidates(seed_id, 0)

        while candidates:
            candidates.sort(key=lambda x: x[0])  # Sort by -weight
            neg_weight, current_id, depth, rel = candidates.pop(0)

            if current_id in visited:
                continue

            neighbor = self._store.get_node(current_id)
            if neighbor and self._passes_filters(neighbor, query):
                subgraph.add_node(neighbor)
                visited.add(current_id)
                subgraph.add_relationship(rel)
                _add_candidates(current_id, depth)

        subgraph.total_nodes_reachable = len(visited) - 1
        return subgraph

    def _traverse_shortest_path(
        self,
        seed_id: UUID,
        query: GraphQuery,
        target_id: Optional[UUID] = None,
    ) -> GraphResult:
        """Dijkstra-like shortest path between seed and target.

        If target_id is None, finds paths between seed and all
        other nodes reachable within max_depth.
        """
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return GraphResult(
                subgraph=subgraph, query=query,
                traversal_time_ms=0, total_entities_found=0, strategy_used="shortest_path",
            )

        subgraph.add_node(seed)
        paths: Dict[UUID, GraphPath] = {}

        # Dijkstra: dict of node_id -> (distance, prev_node_id, prev_rel)
        distances: Dict[UUID, float] = {seed_id: 0.0}
        previous: Dict[UUID, Tuple[UUID, Relationship]] = {}
        unvisited: Set[UUID] = {seed_id}
        visited: Set[UUID] = set()

        while unvisited:
            # Pick closest unvisited node
            current_id = min(unvisited, key=lambda x: distances.get(x, float("inf")))
            unvisited.remove(current_id)
            visited.add(current_id)

            if target_id and current_id == target_id:
                break

            # Explore neighbors
            rels = self._store.get_relationships(current_id, query.relationship_types)
            for rel in rels:
                neighbor_id = rel.target_id if rel.source_id == current_id else rel.source_id
                can_traverse = rel.bidirectional or rel.source_id == current_id
                if not can_traverse or neighbor_id in visited:
                    continue

                neighbor = self._store.get_node(neighbor_id)
                if not self._passes_filters(neighbor, query):
                    continue

                # Edge weight: 1.0 - rel.weight (so higher weight = shorter distance)
                edge_cost = max(0.01, 1.0 - rel.weight)
                new_distance = distances[current_id] + edge_cost

                if new_distance < distances.get(neighbor_id, float("inf")):
                    distances[neighbor_id] = new_distance
                    previous[neighbor_id] = (current_id, rel)
                    unvisited.add(neighbor_id)

        # Reconstruct paths
        for node_id in list(distances.keys())[:query.limit]:
            if node_id == seed_id:
                continue
            path = self._reconstruct_path(seed_id, node_id, previous, distances)
            if path and path.length <= query.max_depth:
                if self._passes_filters(self._store.get_node(node_id), query):
                    paths[node_id] = path
                    # Add all nodes and relationships along the path to subgraph
                    for n in path.nodes:
                        subgraph.add_node(n)
                    for r in path.relationships:
                        subgraph.add_relationship(r)

        subgraph.total_nodes_reachable = len(paths)

        return GraphResult(
            subgraph=subgraph,
            paths=list(paths.values()),
            query=query,
            traversal_time_ms=0,
            total_entities_found=len(paths),
            strategy_used="shortest_path",
        )

    def _traverse_all_paths(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """Find all simple paths between seed and other nodes (up to max_depth).

        NOTE: This is exponential — only use with small graphs or shallow depths.
        """
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return subgraph
        subgraph.add_node(seed)

        all_paths: List[GraphPath] = []
        visited: Set[UUID] = {seed_id}
        current_nodes: List[EntityNode] = [seed]
        current_rels: List[Relationship] = []

        def _explore(current_id: UUID, depth: int) -> None:
            if depth >= query.max_depth:
                return

            rels = self._store.get_relationships(current_id, query.relationship_types)
            for rel in rels:
                neighbor_id = rel.target_id if rel.source_id == current_id else rel.source_id
                can_traverse = rel.bidirectional or rel.source_id == current_id
                if not can_traverse or neighbor_id in visited:
                    continue

                neighbor = self._store.get_node(neighbor_id)
                if not self._passes_filters(neighbor, query):
                    continue

                visited.add(neighbor_id)
                current_nodes.append(neighbor)
                current_rels.append(rel)

                # Record this path
                path = GraphPath(
                    nodes=list(current_nodes),
                    relationships=list(current_rels),
                    total_weight=sum(r.weight for r in current_rels),
                    length=depth + 1,
                )
                all_paths.append(path)

                # Add to subgraph
                subgraph.add_node(neighbor)
                subgraph.add_relationship(rel)

                _explore(neighbor_id, depth + 1)

                # Backtrack
                visited.remove(neighbor_id)
                current_nodes.pop()
                current_rels.pop()

        _explore(seed_id, 0)
        subgraph.total_nodes_reachable = len(visited) - 1
        return subgraph

    def _traverse_community(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """Community detection via shared neighbor analysis.

        Finds nodes that share significant overlap in their neighbor sets
        with the seed node. Good for finding related entities that aren't
        directly connected.
        """
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if not self._passes_filters(seed, query):
            return subgraph
        subgraph.add_node(seed)

        # Get seed's direct neighbors
        seed_rels = self._store.get_relationships(seed_id, query.relationship_types)
        seed_neighbors: Set[UUID] = set()
        for rel in seed_rels:
            nid = rel.target_id if rel.source_id == seed_id else rel.source_id
            if rel.bidirectional or rel.source_id == seed_id:
                neighbor = self._store.get_node(nid)
                if self._passes_filters(neighbor, query):
                    seed_neighbors.add(nid)
                    subgraph.add_node(neighbor)
                    subgraph.add_relationship(rel)

        # For each neighbor, find their neighbors (2-hop) and count overlaps
        jaccard_scores: List[Tuple[float, UUID]] = []
        for neighbor_id in seed_neighbors:
            nb_rels = self._store.get_relationships(neighbor_id, query.relationship_types)
            for rel in nb_rels:
                nid = rel.target_id if rel.source_id == neighbor_id else rel.source_id
                if nid == seed_id or nid in seed_neighbors:
                    continue
                can_traverse = rel.bidirectional or rel.source_id == neighbor_id
                if not can_traverse:
                    continue

                candidate_node = self._store.get_node(nid)
                if not self._passes_filters(candidate_node, query):
                    continue

                # Check shared neighbor count (community signal)
                nid_rels = self._store.get_relationships(nid, query.relationship_types)
                nid_neighbors = set()
                for r in nid_rels:
                    other = r.target_id if r.source_id == nid else r.source_id
                    if other != seed_id and (r.bidirectional or r.source_id == nid):
                        other_node = self._store.get_node(other)
                        if self._passes_filters(other_node, query):
                            nid_neighbors.add(other)

                shared = len(seed_neighbors & nid_neighbors)
                union = len(seed_neighbors | nid_neighbors)
                jaccard = shared / union if union > 0 else 0

                if jaccard > 0.3:  # Community threshold
                    jaccard_scores.append((jaccard, nid))
                    subgraph.add_node(candidate_node)
                    subgraph.add_relationship(rel)

        subgraph.total_nodes_reachable = len(jaccard_scores)
        return subgraph

    def _traverse_key_path(self, seed_id: UUID, query: GraphQuery) -> Subgraph:
        """Key path: traverse following highest importance_score nodes.

        Like a beam search — at each step expands the top-k nodes
        by importance_score, then continues.
        """
        subgraph = Subgraph(root_node_id=seed_id)
        seed = self._store.get_node(seed_id)
        if seed is None:
            return subgraph
        subgraph.add_node(seed)

        beam_width = 3
        visited: Set[UUID] = {seed_id}
        frontier: List[Tuple[float, UUID, int]] = [(0.0, seed_id, 0)]

        while frontier:
            # Sort by importance descending (use -score for max-heap)
            frontier.sort(key=lambda x: -x[0])
            new_frontier: List[Tuple[float, UUID, int]] = []

            for score, current_id, depth in frontier[:beam_width]:
                if depth >= query.max_depth:
                    continue

                rels = self._store.get_relationships(current_id, query.relationship_types)
                for rel in rels:
                    nid = rel.target_id if rel.source_id == current_id else rel.source_id
                    can_traverse = rel.bidirectional or rel.source_id == current_id
                    if not can_traverse or nid in visited:
                        continue

                    node = self._store.get_node(nid)
                    if node is None or not self._passes_filters(node, query):
                        continue

                    subgraph.add_node(node)
                    subgraph.add_relationship(rel)
                    visited.add(nid)
                    new_frontier.append((node.importance_score, nid, depth + 1))

            frontier = new_frontier

        subgraph.total_nodes_reachable = len(visited) - 1
        return subgraph

    # ======================================================================
    # Helpers
    # ======================================================================

    def _passes_filters(self, node: Optional[EntityNode], query: GraphQuery) -> bool:
        """Check if a node passes tenant, confidence, and importance filters."""
        if node is None:
            return False
        if query.organization_id is not None and node.organization_id != query.organization_id:
            return False
        if node.confidence < query.min_confidence:
            return False
        if node.importance_score < query.min_importance:
            return False
        return True

    def _reconstruct_path(
        self,
        source_id: UUID,
        target_id: UUID,
        previous: Dict[UUID, Tuple[UUID, Relationship]],
        distances: Dict[UUID, float],
    ) -> Optional[GraphPath]:
        """Reconstruct a path from Dijkstra results."""
        if target_id not in previous:
            return None

        nodes: List[EntityNode] = []
        rels: List[Relationship] = []
        current = target_id

        while current in previous:
            prev_id, rel = previous[current]
            node = self._store.get_node(current)
            if node:
                nodes.append(node)
            rels.append(rel)
            current = prev_id

        # Add source node
        source = self._store.get_node(source_id)
        if source:
            nodes.append(source)

        nodes.reverse()
        rels.reverse()

        return GraphPath(
            nodes=nodes,
            relationships=rels,
            total_weight=sum(r.weight for r in rels),
            length=len(rels),
            metadata={"distance": distances.get(target_id, 0)},
        )

    async def health_check(self) -> dict:
        """Check traversal engine health."""
        try:
            stats = self._store.get_stats()
            return {
                "healthy": True,
                "strategies": list(self._strategy_map.keys()),
                "store": {
                    "node_count": stats["node_count"],
                    "relationship_count": stats["relationship_count"],
                },
            }
        except Exception as e:
            return {"healthy": False, "error": str(e)}
