"""API layer schemas for future REST endpoints."""

from typing import Any, Dict, List

from pydantic import BaseModel, Field

from app.memory.base.models import MemoryRecord, MemorySearchQuery, MemorySearchResult


class CreateMemoryRequest(BaseModel):
    """HTTP request to create a memory."""

    memory_type: str = Field(description="Type of memory")
    title: str = Field(description="Memory title")
    content: Dict[str, Any] = Field(description="Knowledge payload")
    tags: List[str] = Field(default_factory=list, description="Tags")
    confidence: float = Field(ge=0.0, le=1.0, description="Confidence (0.0–1.0)")
    importance_score: float = Field(ge=0.0, le=1.0, default=0.5, description="Importance")


class CreateMemoryResponse(BaseModel):
    """HTTP response from memory creation."""

    memory_id: str = Field(description="Created memory ID")
    memory_type: str = Field(description="Memory type")
    title: str = Field(description="Memory title")
    created_at: str = Field(description="Creation timestamp")


class UpdateMemoryRequest(BaseModel):
    """HTTP request to update a memory."""

    importance_score: float = Field(ge=0.0, le=1.0, default=0.5, description="Importance")
    tags: List[str] = Field(default_factory=list, description="Tags")


class UpdateMemoryResponse(BaseModel):
    """HTTP response from memory update."""

    memory_id: str = Field(description="Updated memory ID")
    updated_at: str = Field(description="Update timestamp")


class SearchMemoryRequest(BaseModel):
    """HTTP request to search memories."""

    query_text: str = Field(description="Search text")
    memory_types: List[str] = Field(default_factory=list, description="Filter by types")
    tags: List[str] = Field(default_factory=list, description="Filter by tags")
    min_confidence: float = Field(ge=0.0, le=1.0, default=0.0, description="Confidence threshold")
    limit: int = Field(ge=1, le=100, default=10, description="Max results")


class SearchMemoryResponse(BaseModel):
    """HTTP response from memory search."""

    records: List[Dict[str, Any]] = Field(description="Matching memory records")
    total: int = Field(description="Total matching count")
    search_time_ms: float = Field(description="Search duration")


class MemoryStatsResponse(BaseModel):
    """HTTP response with Memory Manager statistics."""

    backend_type: str = Field(description="Storage backend type")
    record_count: int = Field(description="Total records in storage")
    ranking_weights: Dict[str, float] = Field(description="Ranking formula weights")
