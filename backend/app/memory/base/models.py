"""Pydantic v2 schemas for the Memory Manager system."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.memory.base.types import (
    MemoryScope,
    MemoryStatus,
    MemoryType,
    RetentionPolicy,
    SearchStrategy,
)


class MemoryMetadata(BaseModel):
    """Frozen/immutable identity descriptor for a memory record."""

    model_config = ConfigDict(frozen=True)

    memory_id: UUID = Field(default_factory=uuid4, description="Unique memory identifier")
    memory_type: MemoryType = Field(description="Type of memory")
    title: str = Field(min_length=3, max_length=256, description="Memory title")
    scope: MemoryScope = Field(default=MemoryScope.ORGANIZATIONAL, description="Visibility scope")
    status: MemoryStatus = Field(default=MemoryStatus.ACTIVE, description="Memory status")
    retention_policy: RetentionPolicy = Field(
        default=RetentionPolicy.MEDIUM_TERM, description="Retention duration"
    )
    expires_at: Optional[datetime] = Field(
        default=None, description="Custom expiry time (used when policy is CUSTOM)"
    )
    source_agent_id: Optional[UUID] = Field(default=None, description="Agent that created this")
    source_decision_id: Optional[str] = Field(
        default=None, description="Link to agent decision that produced this"
    )
    source_tool_execution_id: Optional[str] = Field(
        default=None, description="Link to tool execution that produced this"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    confidence: float = Field(ge=0.0, le=1.0, default=0.5, description="Reliability (0.0–1.0)")
    importance_score: float = Field(
        ge=0.0, le=1.0, default=0.5, description="Severity weight for ranking (0.0–1.0)"
    )
    related_memory_ids: List[UUID] = Field(
        default_factory=list, description="Links to related memories (knowledge graph seeds)"
    )
    access_count: int = Field(default=0, ge=0, description="Total retrieval count")
    last_accessed_at: Optional[datetime] = Field(
        default=None, description="Last retrieval timestamp"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None), description="Creation time"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None), description="Update time"
    )

    @field_validator("tags", mode="before")
    @classmethod
    def deduplicate_tags(cls, v: List[str]) -> List[str]:
        """Deduplicate tags."""
        if isinstance(v, list):
            return list(set(v))
        return v or []


class MemoryContent(BaseModel):
    """Stored knowledge payload."""

    raw: Dict[str, Any] = Field(default_factory=dict, description="Unstructured original content")
    structured: Dict[str, Any] = Field(
        default_factory=dict, description="Normalized queryable fields"
    )
    summary: str = Field(default="", description="One-paragraph synthesis")
    key_facts: List[str] = Field(default_factory=list, description="Bullet-point facts")
    embedding_id: Optional[str] = Field(
        default=None, description="Reference to Qdrant vector record (null until Step 4)"
    )


class MemoryRecord(BaseModel):
    """Complete storable memory unit."""

    metadata: MemoryMetadata = Field(description="Frozen identity descriptor")
    content: MemoryContent = Field(description="Knowledge payload")


class MemorySearchQuery(BaseModel):
    """Input envelope for memory search."""

    query_text: str = Field(description="Search text")
    strategy: SearchStrategy = Field(default=SearchStrategy.STRUCTURED, description="Search method")
    memory_types: Optional[List[MemoryType]] = Field(default=None, description="Filter by types")
    scope: Optional[MemoryScope] = Field(default=None, description="Filter by scope")
    organization_id: Optional[str] = Field(default=None, description="Tenant filter")
    tags: Optional[List[str]] = Field(default=None, description="Filter by tags (AND logic)")
    min_confidence: float = Field(ge=0.0, le=1.0, default=0.0, description="Confidence threshold")
    min_importance: float = Field(
        ge=0.0, le=1.0, default=0.0, description="Importance threshold for filtering"
    )
    limit: int = Field(ge=1, le=100, default=10, description="Max results")
    offset: int = Field(ge=0, default=0, description="Pagination offset")
    requesting_agent_id: Optional[UUID] = Field(default=None, description="Agent making request")


class MemorySearchResult(BaseModel):
    """Output from memory search."""

    records: List[MemoryRecord] = Field(description="Matching records")
    total: int = Field(description="Total matching count")
    query: MemorySearchQuery = Field(description="Original query")
    strategy_used: SearchStrategy = Field(description="Strategy actually used")
    search_time_ms: float = Field(description="Search duration in milliseconds")


class MemoryStoreRequest(BaseModel):
    """Input envelope for storing a memory."""

    memory_type: MemoryType = Field(description="Type of memory")
    title: str = Field(min_length=3, max_length=256, description="Memory title")
    content: MemoryContent = Field(description="Knowledge payload")
    scope: MemoryScope = Field(default=MemoryScope.ORGANIZATIONAL, description="Visibility scope")
    retention_policy: RetentionPolicy = Field(
        default=RetentionPolicy.MEDIUM_TERM, description="Retention duration"
    )
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    confidence: float = Field(ge=0.0, le=1.0, description="Reliability (0.0–1.0)")
    importance_score: float = Field(
        ge=0.0, le=1.0, default=0.5, description="Severity weight (0.0–1.0)"
    )
    related_memory_ids: List[UUID] = Field(
        default_factory=list, description="Links to related memories"
    )
    source_agent_id: Optional[UUID] = Field(default=None, description="Creating agent")
    source_decision_id: Optional[str] = Field(
        default=None, description="Link to agent decision"
    )
    source_tool_execution_id: Optional[str] = Field(
        default=None, description="Link to tool execution"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    expires_at: Optional[datetime] = Field(default=None, description="Custom expiry time")

    @field_validator("tags", mode="before")
    @classmethod
    def deduplicate_tags(cls, v: List[str]) -> List[str]:
        """Deduplicate tags."""
        if isinstance(v, list):
            return list(set(v))
        return v or []
