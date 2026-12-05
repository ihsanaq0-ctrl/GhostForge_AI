"""Storage backend abstraction and in-memory implementation."""

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.memory.base.models import MemoryMetadata, MemoryRecord, MemorySearchQuery, MemorySearchResult
from app.memory.base.types import MemoryScope, MemoryStatus, MemoryType, RetentionPolicy, SearchStrategy


class AbstractStorageBackend(ABC):
    """
    Storage abstraction layer for Memory Manager.

    Implementations:
    - InMemoryBackend (Step 3): Dict-based, STRUCTURED search only
    - PostgreSQLBackend (Step 4): Persistence, retention management
    - QdrantBackend (Step 4): Vector embeddings, semantic search
    """

    @abstractmethod
    async def store(self, record: MemoryRecord) -> MemoryRecord:
        """Store a memory record."""
        pass

    @abstractmethod
    async def retrieve(self, memory_id: UUID) -> Optional[MemoryRecord]:
        """Retrieve a specific memory record."""
        pass

    @abstractmethod
    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> MemoryRecord:
        """Update specific fields of a memory record."""
        pass

    @abstractmethod
    async def delete(self, memory_id: UUID, hard_delete: bool = False) -> None:
        """Delete a memory (soft by default, hard if requested)."""
        pass

    @abstractmethod
    async def search(self, query: MemorySearchQuery) -> MemorySearchResult:
        """Search for memories matching query criteria."""
        pass

    @abstractmethod
    async def increment_access_count(self, memory_id: UUID) -> None:
        """Increment access counter on a memory (for ranking)."""
        pass

    @abstractmethod
    async def get_expired_memories(self) -> List[MemoryRecord]:
        """Get all memories that have expired and should be cleaned up."""
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, bool]:
        """Check backend health."""
        pass


class InMemoryBackend(AbstractStorageBackend):
    """
    Thread-safe in-memory backend for Memory Manager.

    Supports STRUCTURED search only (type, scope, tags, confidence, importance filters).
    Raises NotImplementedError for SEMANTIC, KEYWORD, HYBRID strategies.

    This is the only backend in Phase 2 Step 3. Future steps add PostgreSQL and Qdrant.
    """

    def __init__(self) -> None:
        """Initialize in-memory storage."""
        self._records: Dict[UUID, MemoryRecord] = {}
        self._logger = logging.getLogger("ghostforge.memory.storage.inmemory")
        import asyncio
        self._lock = asyncio.Lock()

    async def store(self, record: MemoryRecord) -> MemoryRecord:
        """Store a memory record."""
        async with self._lock:
            memory_id = record.metadata.memory_id
            self._records[memory_id] = record
            self._logger.info(
                "Memory stored",
                extra={
                    "memory_id": str(memory_id),
                    "memory_type": record.metadata.memory_type.value,
                    "title": record.metadata.title,
                },
            )
            return record

    async def retrieve(self, memory_id: UUID) -> Optional[MemoryRecord]:
        """Retrieve a specific memory record."""
        async with self._lock:
            return self._records.get(memory_id)

    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> MemoryRecord:
        """Update specific fields of a memory record."""
        async with self._lock:
            record = self._records.get(memory_id)
            if record is None:
                raise ValueError(f"Memory {memory_id} not found")

            # Update metadata fields
            if "status" in updates:
                object.__setattr__(record.metadata, "status", updates["status"])
            if "tags" in updates:
                object.__setattr__(record.metadata, "tags", updates["tags"])
            if "access_count" in updates:
                object.__setattr__(record.metadata, "access_count", updates["access_count"])
            if "last_accessed_at" in updates:
                object.__setattr__(record.metadata, "last_accessed_at", updates["last_accessed_at"])
            if "updated_at" in updates:
                object.__setattr__(
                    record.metadata, "updated_at", updates["updated_at"]
                )
            if "importance_score" in updates:
                object.__setattr__(record.metadata, "importance_score", updates["importance_score"])

            # Update content fields
            if "summary" in updates:
                record.content.summary = updates["summary"]
            if "key_facts" in updates:
                record.content.key_facts = updates["key_facts"]

            self._logger.debug(
                "Memory updated", extra={"memory_id": str(memory_id), "fields": list(updates.keys())}
            )

            return record

    async def delete(self, memory_id: UUID, hard_delete: bool = False) -> None:
        """Delete a memory (soft by default, hard if requested)."""
        async with self._lock:
            record = self._records.get(memory_id)
            if record is None:
                raise ValueError(f"Memory {memory_id} not found")

            if hard_delete:
                del self._records[memory_id]
                self._logger.info("Memory hard deleted", extra={"memory_id": str(memory_id)})
            else:
                # Soft delete: mark status as DELETED
                object.__setattr__(record.metadata, "status", MemoryStatus.DELETED)
                self._logger.info("Memory soft deleted", extra={"memory_id": str(memory_id)})

    async def search(self, query: MemorySearchQuery) -> MemorySearchResult:
        """Search for memories using STRUCTURED strategy only."""
        if query.strategy != SearchStrategy.STRUCTURED:
            raise NotImplementedError(
                f"Strategy {query.strategy.value} requires QdrantBackend — "
                "available in Phase 2 Step 4"
            )

        async with self._lock:
            results = []
            start_time = datetime.now(timezone.utc)

            for record in self._records.values():
                meta = record.metadata

                # Skip deleted memories
                if meta.status == MemoryStatus.DELETED:
                    continue

                # Filter by query text (basic substring match in title)
                if query.query_text and query.query_text.lower() not in meta.title.lower():
                    continue

                # Filter by memory types
                if query.memory_types and meta.memory_type not in query.memory_types:
                    continue

                # Filter by scope
                if query.scope and meta.scope != query.scope:
                    continue

                # Filter by organization
                if query.organization_id and meta.organization_id != query.organization_id:
                    continue

                # Filter by tags (AND logic: all query tags must be present)
                if query.tags:
                    if not all(tag in meta.tags for tag in query.tags):
                        continue

                # Filter by confidence
                if meta.confidence < query.min_confidence:
                    continue

                # Filter by importance
                if meta.importance_score < query.min_importance:
                    continue

                results.append(record)

            # Apply pagination
            total = len(results)
            paginated = results[query.offset : query.offset + query.limit]

            search_time_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

            return MemorySearchResult(
                records=paginated,
                total=total,
                query=query,
                strategy_used=SearchStrategy.STRUCTURED,
                search_time_ms=search_time_ms,
            )

    async def increment_access_count(self, memory_id: UUID) -> None:
        """Increment access counter on a memory (for ranking)."""
        async with self._lock:
            record = self._records.get(memory_id)
            if record is None:
                raise ValueError(f"Memory {memory_id} not found")

            access_count = record.metadata.access_count + 1
            object.__setattr__(record.metadata, "access_count", access_count)
            object.__setattr__(
                record.metadata, "last_accessed_at", datetime.now(timezone.utc).replace(tzinfo=None)
            )

    async def get_expired_memories(self) -> List[MemoryRecord]:
        """Get all memories that have expired based on retention policy."""
        async with self._lock:
            expired = []
            now = datetime.now(timezone.utc).replace(tzinfo=None)

            for record in self._records.values():
                meta = record.metadata

                # Skip if already expired or deleted
                if meta.status in (MemoryStatus.EXPIRED, MemoryStatus.DELETED):
                    continue

                # Determine expiry date based on policy
                expiry_date = None

                if meta.retention_policy == RetentionPolicy.PERMANENT:
                    continue  # Never expires

                elif meta.retention_policy == RetentionPolicy.LONG_TERM:
                    expiry_date = meta.created_at + timedelta(days=365)

                elif meta.retention_policy == RetentionPolicy.MEDIUM_TERM:
                    expiry_date = meta.created_at + timedelta(days=90)

                elif meta.retention_policy == RetentionPolicy.SHORT_TERM:
                    expiry_date = meta.created_at + timedelta(days=30)

                elif meta.retention_policy == RetentionPolicy.CUSTOM:
                    expiry_date = meta.expires_at

                if expiry_date and now >= expiry_date:
                    expired.append(record)

            return expired

    async def health_check(self) -> Dict[str, bool]:
        """Check backend health."""
        try:
            async with self._lock:
                record_count = len(self._records)
            return {
                "healthy": True,
                "backend_type": "inmemory",
                "record_count": record_count,
            }
        except Exception as e:
            self._logger.error("Health check failed", extra={"error": str(e)})
            return {"healthy": False, "error": str(e)}


# ====== Factory ======

_default_backend: Optional[AbstractStorageBackend] = None


def get_default_backend() -> AbstractStorageBackend:
    """Get or create the default in-memory storage backend.

    Returns a singleton InMemoryBackend instance for use by agents
    and other components that need memory access without DI wiring.
    """
    global _default_backend
    if _default_backend is None:
        _default_backend = InMemoryBackend()
    return _default_backend
