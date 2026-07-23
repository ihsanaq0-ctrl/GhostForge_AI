"""SQLAlchemy model for persisted memory records.

Mirrors MemoryMetadata + MemoryContent from app.memory.base.models
as concrete PostgreSQL columns for efficient querying.
"""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class MemoryRecordModel(BaseModel):
    """Persistent memory record backing the AbstractStorageBackend interface.

    Maps to the Pydantic MemoryRecord (Metadata + Content) stored
    in PostgreSQL for production use.
    """

    __tablename__ = "memory_records"

    # Identity (memory_id is the domain key, id from BaseModel is the surrogate PK)
    memory_id: Mapped[UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False, default=uuid4, index=True
    )
    memory_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    scope: Mapped[str] = mapped_column(
        String(50), nullable=False, default="organizational", index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active", index=True
    )
    retention_policy: Mapped[str] = mapped_column(
        String(20), nullable=False, default="medium_term"
    )
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Organization / tenant
    organization_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True
    )

    # Tags & scoring
    tags: Mapped[List[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    importance_score: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.5
    )
    access_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_accessed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Source trace chain
    source_agent_id: Mapped[Optional[UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    source_decision_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    source_tool_execution_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )

    # Related memories (knowledge graph seeds)
    related_memory_ids: Mapped[List[UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, default=list
    )

    # Content fields (from MemoryContent)
    content_raw: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    content_structured: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict
    )
    content_summary: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    content_key_facts: Mapped[List[str]] = mapped_column(
        ARRAY(String), nullable=False, default=list
    )
    content_embedding_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<MemoryRecordModel(id={self.id}, memory_id={self.memory_id}, "
            f"type={self.memory_type}, title={self.title}, "
            f"status={self.status})>"
        )
