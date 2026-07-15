"""Enumerations for the Memory Manager system."""

from enum import Enum


class MemoryType(str, Enum):
    """Categorization of stored memories."""

    INVESTIGATION = "investigation"  # Full incident record: logs, findings, root cause, outcome
    DECISION = "decision"  # Agent reasoning snapshot: what was decided and what happened
    SKILL = "skill"  # Reusable workflow: tools used, sequence, success rate
    PLAYBOOK = "playbook"  # Autonomous playbook template for incident response
    ORGANIZATIONAL = "organizational"  # Persistent tenant facts that never expire
    THREAT_INTEL = "threat_intel"  # Enriched IOC / threat actor / campaign records


class MemoryStatus(str, Enum):
    """Lifecycle state of a memory record."""

    ACTIVE = "active"  # Normal retrievable state
    ARCHIVED = "archived"  # Past retention window but not deleted; read-only
    EXPIRED = "expired"  # Scheduled for deletion on next cleanup cycle
    DELETED = "deleted"  # Soft-deleted; excluded from all queries


class RetentionPolicy(str, Enum):
    """How long a memory is retained."""

    PERMANENT = "permanent"  # Never expires — ORGANIZATIONAL memories
    LONG_TERM = "long_term"  # 365 days — SKILL, THREAT_INTEL, PLAYBOOK
    MEDIUM_TERM = "medium_term"  # 90 days — INVESTIGATION, DECISION
    SHORT_TERM = "short_term"  # 30 days — ephemeral working memory
    CUSTOM = "custom"  # Explicit expiry date set on MemoryMetadata.expires_at


class MemoryScope(str, Enum):
    """Visibility scope of a memory."""

    GLOBAL = "global"  # Platform-level knowledge, visible to all agents across all tenants
    ORGANIZATIONAL = "organizational"  # Scoped to one tenant/organization
    AGENT = "agent"  # Private to the agent that created it
    SESSION = "session"  # Lives only for the duration of one task session


class SearchStrategy(str, Enum):
    """Memory search strategy (stubs now, implemented in Step 4)."""

    SEMANTIC = "semantic"  # Vector similarity search (Qdrant — Step 4)
    KEYWORD = "keyword"  # Exact/fuzzy text match (PostgreSQL full-text — Step 4)
    HYBRID = "hybrid"  # Semantic + keyword combined (Step 4)
    STRUCTURED = "structured"  # Filter by type/tag/scope/date (InMemoryBackend supports this)
