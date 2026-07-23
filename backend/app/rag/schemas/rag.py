"""Retrieval-augmented generation schemas."""

from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.memory.base.models import MemoryRecord
from app.memory.base.types import MemoryType, SearchStrategy


class RetrievalRequest(BaseModel):
    """Input envelope for retrieval operations."""

    query_text: str = Field(description="Search query text")
    strategy: SearchStrategy = Field(default=SearchStrategy.HYBRID, description="Search method")
    limit: int = Field(default=10, ge=1, le=100, description="Max results")
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    memory_types: Optional[List[MemoryType]] = Field(default=None, description="Filter by type")
    tags: Optional[List[str]] = Field(default=None, description="Filter by tags (AND logic)")
    min_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Confidence threshold")
    min_importance: float = Field(default=0.0, ge=0.0, le=1.0, description="Importance threshold")
    requesting_agent_id: Optional[UUID] = Field(default=None, description="Agent making request")
    decision_id: Optional[str] = Field(default=None, description="For audit linkage")


class SearchCandidate(BaseModel):
    """Intermediate candidate in ranking pipeline.
    
    Returned from semantic/structured search before hydration and final ranking.
    """

    memory_id: UUID = Field(description="The memory ID")
    semantic_score: float = Field(default=0.0, ge=0.0, le=1.0, description="Vector similarity")
    source: str = Field(description="semantic | structured | hybrid")
    final_score: Optional[float] = Field(default=None, description="Set by RAGRankingEngine")


class RetrievalResult(BaseModel):
    """Output from retrieval operation."""

    query: RetrievalRequest = Field(description="Original query")
    records: List[MemoryRecord] = Field(description="Ranked results")
    total: int = Field(description="Total matching records")
    retrieval_time_ms: float = Field(description="Total time in milliseconds")
    strategy_used: SearchStrategy = Field(description="Strategy actually used")
    embedding_model_used: str = Field(description="Embedding model name")
    candidate_count_before_ranking: int = Field(
        default=0, description="Candidates before final ranking"
    )
