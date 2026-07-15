"""Pydantic schemas for Memory REST API."""

from typing import Any, Dict, List, Optional, Union
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict, field_validator


class MemoryStoreRequest(BaseModel):
    """Request to store a new memory."""

    memory_type: str = Field(..., description="Memory type: investigation, decision, skill, playbook, organizational, threat_intel")
    title: str = Field(..., min_length=3, max_length=256, description="Memory title")
    scope: str = Field(default="organizational", description="Scope: global, organizational, agent, session")
    retention_policy: str = Field(default="medium_term", description="Retention: permanent, long_term, medium_term, short_term")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="Reliability (0.0–1.0)")
    importance_score: float = Field(default=0.5, ge=0.0, le=1.0, description="Importance for ranking (0.0–1.0)")
    summary: str = Field(default="", description="One-paragraph synthesis")
    key_facts: List[str] = Field(default_factory=list, description="Bullet-point facts")
    raw_content: Dict[str, Any] = Field(default_factory=dict, description="Unstructured original content")
    structured_content: Dict[str, Any] = Field(default_factory=dict, description="Normalized queryable fields")
    organization_id: Optional[str] = Field(None, description="Tenant scope")


class MemorySearchRequest(BaseModel):
    """Request to search memories."""

    query: str = Field(..., description="Search text")
    memory_types: Optional[List[str]] = Field(None, description="Filter by memory types")
    scopes: Optional[List[str]] = Field(None, description="Filter by scopes")
    tags: Optional[List[str]] = Field(None, description="Filter by tags")
    min_confidence: Optional[float] = Field(None, ge=0.0, le=1.0, description="Minimum confidence")
    min_importance: Optional[float] = Field(None, ge=0.0, le=1.0, description="Minimum importance score")
    organization_id: Optional[str] = Field(None, description="Tenant scope")
    limit: int = Field(default=20, ge=1, le=100, description="Max results")


class MemoryResponse(BaseModel):
    """Memory record response."""

    memory_id: str
    memory_type: str
    title: str
    scope: str
    status: str
    retention_policy: str
    tags: List[str] = []
    confidence: float
    importance_score: float
    summary: str
    key_facts: List[str] = []
    organization_id: Optional[str] = None
    access_count: int = 0
    created_at: str
    updated_at: str
    expires_at: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class MemorySearchResponse(BaseModel):
    """Memory search response."""

    results: List[MemoryResponse]
    total: int
    query: str


class MemoryStatsResponse(BaseModel):
    """Memory statistics response."""

    total_memories: int
    by_type: dict
    by_scope: dict
    by_status: dict
    total_active: int
    total_archived: int
    total_expired: int
