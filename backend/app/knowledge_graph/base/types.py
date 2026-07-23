"""Knowledge Graph — entity and relationship type enums."""

from __future__ import annotations

from enum import Enum


class EntityType(str, Enum):
    """Types of nodes in the knowledge graph."""

    ALERT = "alert"
    CASE = "case"
    IOC = "ioc"
    THREAT_ACTOR = "threat_actor"
    CAMPAIGN = "campaign"
    MITRE_ATTACK = "mitre_attack"
    MEMORY = "memory"
    AGENT = "agent"
    DECISION = "decision"
    SKILL = "skill"
    ORGANIZATIONAL = "organizational"
    PLAYBOOK = "playbook"
    HOST = "host"
    NETWORK = "network"
    DOMAIN = "domain"
    FILE_HASH = "file_hash"
    IP_ADDRESS = "ip_address"
    USER = "user"


class RelationshipType(str, Enum):
    """Types of relationships between entities."""

    # Threat intel relationships
    INDICATES = "indicates"               # IOC → ThreatActor
    ATTRIBUTED_TO = "attributed_to"        # Campaign → ThreatActor
    USES = "uses"                          # ThreatActor → TTP
    TARGETS = "targets"                    # ThreatActor → Sector/Region
    DELIVERS = "delivers"                  # Campaign → Malware
    MITIGATES = "mitigates"                # Control → Technique

    # Investigation relationships
    CONTAINS = "contains"                  # Case → Alert
    REFERENCES = "references"              # Alert → IOC
    INVOLVES = "involves"                  # Investigation → Host
    OBSERVED_ON = "observed_on"            # IOC → Host
    RELATED_TO = "related_to"              # Generic symmetrical relationship
    DERIVED_FROM = "derived_from"          # Memory → Decision

    # Memory / Knowledge relationships
    SIMILAR_TO = "similar_to"              # Memory ↔ Memory (semantic similarity)
    PRECEDES = "precedes"                  # Temporal ordering
    FOLLOWS = "follows"                    # Inverse of precedes
    CAUSES = "causes"                      # Causal link
    CORRELATED_WITH = "correlated_with"    # Statistical correlation
    EVIDENCE_FOR = "evidence_for"          # Evidence supporting a claim
    CONTRADICTS = "contradicts"            # Evidence against a claim

    # Agent / Execution relationships
    EXECUTED_BY = "executed_by"            # Task → Agent
    PRODUCED = "produced"                  # Agent → Memory/Decision
    USED_TOOL = "used_tool"                # Agent → Tool
    PART_OF = "part_of"                    # Sub-task → Task

    # Organizational
    BELONGS_TO = "belongs_to"              # Entity → Organization
    MANAGED_BY = "managed_by"              # Entity → Team/User
    DEPENDS_ON = "depends_on"              # Resource dependency


class TraversalStrategy(str, Enum):
    """Available graph traversal strategies."""

    BFS = "bfs"
    """Breadth-first search — discovers all nodes at depth N before N+1."""

    DFS = "dfs"
    """Depth-first search — follows one branch fully before backtracking."""

    WEIGHTED_BFS = "weighted_bfs"
    """BFS ordered by edge weight (highest first)."""

    SHORTEST_PATH = "shortest_path"
    """Find shortest weighted path between two nodes."""

    ALL_PATHS = "all_paths"
    """Find all paths between two nodes (up to max_depth)."""

    COMMUNITY = "community"
    """Cluster detection via shared neighbor analysis."""

    KEY_PATH = "key_path"
    """Find high-importance paths using importance_score-weighted traversal."""
