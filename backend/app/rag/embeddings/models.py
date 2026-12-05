"""Pydantic v2 schemas for embedding operations."""

from datetime import datetime, timezone
from typing import List
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field


class EmbeddingMetadata(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    """Identity descriptor for an embedding record."""

    embedding_id: str = Field(default_factory=lambda: str(uuid4()), description="Unique embedding ID")
    memory_id: UUID = Field(description="The memory this embedding belongs to")
    model_name: str = Field(description="Model used (e.g., BAAI/bge-small-en-v1.5)")
    dimension: int = Field(description="Vector dimension")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        description="Creation timestamp (UTC)",
    )


class EmbeddingRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    """Input envelope for embedding a memory."""

    memory_id: UUID = Field(description="The memory to embed")
    text: str = Field(description="Sanitized text to embed (summary + key_facts)")
    model_override: str | None = Field(default=None, description="Use non-default model")


class EmbeddingResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    """Output from embedding operation."""

    embedding_id: str = Field(description="Unique embedding ID")
    memory_id: UUID = Field(description="Associated memory ID")
    vector: List[float] = Field(description="Embedding vector")
    dimension: int = Field(description="Vector dimension")
    model_used: str = Field(description="Model actually used")
    created_at: datetime = Field(description="Creation timestamp (UTC)")


class EmbeddingBatchRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    """Batch embedding request."""

    texts: List[str] = Field(description="Texts to embed")
    memory_ids: List[UUID] = Field(description="Corresponding memory IDs")
    model_override: str | None = Field(default=None)


class EmbeddingBatchResult(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    """Batch embedding results."""

    embeddings: List[EmbeddingResult] = Field(description="Embedding results")
    batch_size: int = Field(description="Number of embeddings generated")
    model_used: str = Field(description="Model used")
    total_time_ms: float = Field(description="Total processing time")
