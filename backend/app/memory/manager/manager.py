"""Central Memory Manager coordinating all memory operations."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.memory.base.models import (
    MemoryContent,
    MemoryMetadata,
    MemoryRecord,
    MemorySearchQuery,
    MemorySearchResult,
    MemoryStoreRequest,
)
from app.memory.base.types import MemoryScope, MemoryStatus, MemoryType, RetentionPolicy, SearchStrategy
from app.memory.storage.backend import AbstractStorageBackend


# Ranking formula weights (tunable via config.py in future)
RANKING_WEIGHTS = {
    "confidence": 0.30,      # Reliability of the memory
    "importance_score": 0.35,  # Severity weight (highest priority)
    "recency": 0.20,         # How recent (newer = higher)
    "access": 0.15,          # Hit frequency
}


class MemoryManager:
    """
    Central coordinator for all memory operations in GhostForge AI.

    Backend is injected at construction — swap InMemoryBackend for
    PostgreSQLBackend or QdrantBackend in Step 4 with zero manager changes.

    Full trace chain support:
    - source_decision_id: Links back to AgentExecutionResult.decision_id
    - source_tool_execution_id: Links back to ToolExecutionResult.tool_execution_id
    - memory_id: Unique identifier for this memory (links to future knowledge graph)
    """

    def __init__(self, backend: AbstractStorageBackend) -> None:
        """Initialize Memory Manager with storage backend."""
        self._backend = backend
        self._logger = logging.getLogger("ghostforge.memory.manager")

    # ====== Core CRUD ======

    async def store_memory(self, request: MemoryStoreRequest) -> MemoryRecord:
        """Store a new memory record."""
        now = datetime.now(timezone.utc).replace(tzinfo=None)

        # Build metadata
        metadata = MemoryMetadata(
            memory_type=request.memory_type,
            title=request.title,
            scope=request.scope,
            retention_policy=request.retention_policy,
            status=MemoryStatus.ACTIVE,
            tags=request.tags,
            confidence=request.confidence,
            importance_score=request.importance_score,
            related_memory_ids=request.related_memory_ids,
            source_agent_id=request.source_agent_id,
            source_decision_id=request.source_decision_id,
            source_tool_execution_id=request.source_tool_execution_id,
            organization_id=request.organization_id,
            expires_at=request.expires_at,
            created_at=now,
            updated_at=now,
        )

        # Build record
        record = MemoryRecord(metadata=metadata, content=request.content)

        # Store
        stored = await self._backend.store(record)

        # Schedule embedding (no-op in Step 3, implemented in Step 4)
        await self._schedule_embedding(stored)

        self._logger.info(
            "Memory stored",
            extra={
                "memory_id": str(stored.metadata.memory_id),
                "memory_type": request.memory_type.value,
                "source_decision_id": request.source_decision_id,
                "source_tool_execution_id": request.source_tool_execution_id,
            },
        )

        return stored

    async def retrieve_memory(self, memory_id: UUID) -> Optional[MemoryRecord]:
        """Retrieve a specific memory record."""
        record = await self._backend.retrieve(memory_id)

        if record:
            # Increment access counter
            await self._backend.increment_access_count(memory_id)

            self._logger.debug(
                "Memory retrieved",
                extra={"memory_id": str(memory_id), "access_count": record.metadata.access_count},
            )

        return record

    async def update_memory(self, memory_id: UUID, updates: Dict[str, Any]) -> MemoryRecord:
        """Update specific fields of a memory record."""
        updates["updated_at"] = datetime.now(timezone.utc).replace(tzinfo=None)
        record = await self._backend.update(memory_id, updates)

        self._logger.debug(
            "Memory updated",
            extra={"memory_id": str(memory_id), "fields": list(updates.keys())},
        )

        return record

    async def delete_memory(self, memory_id: UUID, hard_delete: bool = False) -> None:
        """Delete a memory (soft by default, hard if requested)."""
        await self._backend.delete(memory_id, hard_delete=hard_delete)

        self._logger.info(
            "Memory deleted",
            extra={"memory_id": str(memory_id), "hard_delete": hard_delete},
        )

    # ====== Search and Ranking ======

    async def search_memory(self, query: MemorySearchQuery) -> MemorySearchResult:
        """Search for memories matching query criteria."""
        result = await self._backend.search(query)

        # Rank results
        result.records = await self.rank_memories(result.records)

        self._logger.debug(
            "Memory search completed",
            extra={
                "query_text": query.query_text,
                "strategy": query.strategy.value,
                "results_count": len(result.records),
                "total_matching": result.total,
                "search_time_ms": result.search_time_ms,
            },
        )

        return result

    async def rank_memories(self, records: List[MemoryRecord]) -> List[MemoryRecord]:
        """Rank memories using composite formula.

        Scoring formula:
        score = (confidence × 0.30)
              + (importance_score × 0.35)
              + (recency_score × 0.20)
              + (access_score × 0.15)

        where:
          recency_score = 1.0 / (1.0 + age_in_days)
          access_score = min(access_count / 100.0, 1.0)

        importance_score carries highest weight (0.35) so critical incidents
        (ransomware at 0.95) always surface above routine noise (failed login at 0.2)
        even when the noise is more recent or more frequently accessed.
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        scored_records = []

        for record in records:
            meta = record.metadata

            # Calculate recency score (0.0–1.0, newer = higher)
            age_days = (now - meta.created_at).days
            recency_score = 1.0 / (1.0 + age_days)

            # Calculate access score (0.0–1.0, capped at 100 accesses)
            access_score = min(meta.access_count / 100.0, 1.0)

            # Composite score
            score = (
                (meta.confidence * RANKING_WEIGHTS["confidence"])
                + (meta.importance_score * RANKING_WEIGHTS["importance_score"])
                + (recency_score * RANKING_WEIGHTS["recency"])
                + (access_score * RANKING_WEIGHTS["access"])
            )

            scored_records.append((score, record))

        # Sort by score descending
        scored_records.sort(key=lambda x: x[0], reverse=True)

        return [record for _, record in scored_records]

    # ====== Typed Convenience Methods ======

    async def store_investigation(
        self,
        title: str,
        content: MemoryContent,
        tags: List[str],
        **kwargs,
    ) -> MemoryRecord:
        """Store an investigation memory (incident record)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title=title,
            content=content,
            tags=tags,
            retention_policy=RetentionPolicy.MEDIUM_TERM,
            **kwargs,
        )
        return await self.store_memory(request)

    async def store_decision(
        self,
        title: str,
        content: MemoryContent,
        confidence: float,
        **kwargs,
    ) -> MemoryRecord:
        """Store a decision memory (agent reasoning snapshot)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.DECISION,
            title=title,
            content=content,
            confidence=confidence,
            retention_policy=RetentionPolicy.MEDIUM_TERM,
            **kwargs,
        )
        return await self.store_memory(request)

    async def store_skill(
        self,
        title: str,
        content: MemoryContent,
        tags: List[str],
        **kwargs,
    ) -> MemoryRecord:
        """Store a skill memory (reusable workflow)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.SKILL,
            title=title,
            content=content,
            tags=tags,
            retention_policy=RetentionPolicy.LONG_TERM,
            importance_score=0.7,  # Skills are important for reuse
            **kwargs,
        )
        return await self.store_memory(request)

    async def store_playbook(
        self,
        title: str,
        content: MemoryContent,
        tags: List[str],
        **kwargs,
    ) -> MemoryRecord:
        """Store a playbook memory (autonomous response template)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.PLAYBOOK,
            title=title,
            content=content,
            tags=tags,
            scope=MemoryScope.ORGANIZATIONAL,
            retention_policy=RetentionPolicy.LONG_TERM,
            importance_score=0.8,  # Playbooks are critical
            **kwargs,
        )
        return await self.store_memory(request)

    async def store_org_fact(
        self,
        title: str,
        content: MemoryContent,
        **kwargs,
    ) -> MemoryRecord:
        """Store an organizational fact (persistent tenant knowledge)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.ORGANIZATIONAL,
            title=title,
            content=content,
            scope=MemoryScope.ORGANIZATIONAL,
            retention_policy=RetentionPolicy.PERMANENT,
            **kwargs,
        )
        return await self.store_memory(request)

    async def store_threat_intel(
        self,
        title: str,
        content: MemoryContent,
        tags: List[str],
        confidence: float,
        **kwargs,
    ) -> MemoryRecord:
        """Store threat intelligence memory (enriched IOC/actor/campaign)."""
        request = MemoryStoreRequest(
            memory_type=MemoryType.THREAT_INTEL,
            title=title,
            content=content,
            tags=tags,
            confidence=confidence,
            retention_policy=RetentionPolicy.LONG_TERM,
            **kwargs,
        )
        return await self.store_memory(request)

    # ====== Lifecycle ======

    async def expire_memories(self) -> int:
        """Mark expired memories for cleanup based on retention policy."""
        expired = await self._backend.get_expired_memories()

        count = 0
        for record in expired:
            await self.update_memory(
                record.metadata.memory_id, {"status": MemoryStatus.EXPIRED}
            )
            count += 1

        if count > 0:
            self._logger.info("Memories expired", extra={"count": count})

        return count

    async def get_stats(self) -> Dict[str, Any]:
        """Get Memory Manager statistics."""
        health = await self._backend.health_check()

        return {
            "backend": health,
            "ranking_weights": RANKING_WEIGHTS,
        }

    async def get_org_stats(self, organization_id: Optional[str] = None) -> Dict[str, Any]:
        """Get MemoryStatsResponse-compatible statistics scoped by organization."""
        by_type: Dict[str, int] = {}
        by_scope: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        total_memories = 0
        offset = 0
        page_size = 100

        while True:
            query = MemorySearchQuery(
                query_text="",
                organization_id=organization_id,
                limit=page_size,
                offset=offset,
                strategy=SearchStrategy.STRUCTURED,
            )
            result = await self._backend.search(query)
            if not result.records:
                break
            for rec in result.records:
                total_memories += 1
                meta = rec.metadata
                mtype = meta.memory_type.value if hasattr(meta.memory_type, "value") else str(meta.memory_type)
                mscope = meta.scope.value if hasattr(meta.scope, "value") else str(meta.scope)
                mstatus = meta.status.value if hasattr(meta.status, "value") else str(meta.status)
                by_type[mtype] = by_type.get(mtype, 0) + 1
                by_scope[mscope] = by_scope.get(mscope, 0) + 1
                by_status[mstatus] = by_status.get(mstatus, 0) + 1
            offset += len(result.records)
            if offset >= result.total or len(result.records) < page_size:
                break

        return {
            "total_memories": total_memories,
            "by_type": by_type,
            "by_scope": by_scope,
            "by_status": by_status,
            "total_active": by_status.get(MemoryStatus.ACTIVE.value, 0),
            "total_archived": by_status.get(MemoryStatus.ARCHIVED.value, 0),
            "total_expired": by_status.get(MemoryStatus.EXPIRED.value, 0),
        }

    # ====== Internal Hooks ======

    async def _schedule_embedding(self, record: MemoryRecord) -> None:
        """Schedule vector embedding for memory record.

        In Phase 2 Step 3: No-op, logs debug message.
        In Phase 2 Step 4: Embeds memory content and stores vector in Qdrant.

        Text to embed = {title}. {summary} {key_facts joined by space}
        This gives the embedding model maximum signal for semantic similarity.
        """
        try:
            # Try to use RAG layer if available (Phase 2 Step 4+)
            from app.rag.embeddings.sentence_transformer import get_default_provider
            from app.rag.vectorstore.qdrant_backend import QdrantBackend

            # Step 1: Construct embedding text
            title = record.metadata.title
            summary = record.content.summary
            key_facts = " ".join(record.content.key_facts)
            embedding_text = f"{title}. {summary} {key_facts}".strip()

            # Step 2: Get embedding provider
            embedding_provider = await get_default_provider()

            # Step 3: Embed text (sanitization happens inside provider)
            embedding = await embedding_provider.embed_text(embedding_text)

            # Step 4: Store in Qdrant
            qdrant_backend = QdrantBackend()
            embedding_metadata = await qdrant_backend.store_memory_vector(
                memory_id=record.metadata.memory_id,
                embedding=embedding,
                payload={
                    "memory_id": str(record.metadata.memory_id),
                    "memory_type": record.metadata.memory_type.value,
                    "organization_id": record.metadata.organization_id,
                    "tags": record.metadata.tags,
                    "importance_score": record.metadata.importance_score,
                    "confidence": record.metadata.confidence,
                    "created_at": record.metadata.created_at.isoformat(),
                },
            )

            # Step 5: Update memory record with embedding_id
            # Note: This is an in-place update on the record's content (not frozen)
            record.content.embedding_id = embedding_metadata.embedding_id

            self._logger.info(
                "Memory embedding stored in Qdrant",
                extra={
                    "memory_id": str(record.metadata.memory_id),
                    "embedding_id": embedding_metadata.embedding_id,
                    "dimension": embedding_metadata.dimension,
                },
            )

        except ImportError:
            # Step 3 behavior: RAG layer not available, just log
            self._logger.debug(
                "Embedding scheduled — RAG layer not available (Phase 2 Step 3)",
                extra={"memory_id": str(record.metadata.memory_id)},
            )
        except Exception as e:
            # Log error but don't raise — embedding is optional, storage is not
            self._logger.warning(
                "Failed to schedule embedding",
                extra={
                    "memory_id": str(record.metadata.memory_id),
                    "error": str(e),
                },
            )
