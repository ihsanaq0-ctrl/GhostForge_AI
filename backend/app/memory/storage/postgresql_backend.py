"""PostgreSQL storage backend for Memory Manager.

Implements AbstractStorageBackend against the MemoryRecordModel
SQLAlchemy model for production persistence.

Design decisions:
- STRUCTURED search implemented via SQL filters (ILIKE, ARRAY @>, etc.)
- SEMANTIC / HYBRID strategies raise NotImplementedError (go to Qdrant)
- Frozen MemoryMetadata is never mutated — reconstruct from DB rows
- Timezone-naive datetimes from Pydantic are converted to/from aware
"""

import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import func, select, text, update

from app.db.session import AsyncSessionLocal
from app.memory.base.models import (
    MemoryContent,
    MemoryMetadata,
    MemoryRecord,
    MemorySearchQuery,
    MemorySearchResult,
)
from app.memory.base.types import (
    MemoryScope,
    MemoryStatus,
    MemoryType,
    RetentionPolicy,
    SearchStrategy,
)
from app.memory.storage.backend import AbstractStorageBackend
from app.models.memory_record import MemoryRecordModel

logger = logging.getLogger("ghostforge.memory.storage.postgresql")


def _to_pydantic_record(db_record: MemoryRecordModel) -> MemoryRecord:
    """Convert a SQLAlchemy MemoryRecordModel to a Pydantic MemoryRecord.

    Handles timezone-aware -> naive conversion for compatibility
    with the existing MemoryMetadata frozen model.
    """

    def _naive(dt: Optional[datetime]) -> Optional[datetime]:
        if dt is None:
            return None
        return dt.replace(tzinfo=None)

    metadata = MemoryMetadata(
        memory_id=db_record.memory_id,
        memory_type=MemoryType(db_record.memory_type),
        title=db_record.title,
        scope=MemoryScope(db_record.scope),
        status=MemoryStatus(db_record.status),
        retention_policy=RetentionPolicy(db_record.retention_policy),
        expires_at=_naive(db_record.expires_at),
        source_agent_id=db_record.source_agent_id,
        source_decision_id=db_record.source_decision_id,
        source_tool_execution_id=db_record.source_tool_execution_id,
        organization_id=db_record.organization_id,
        tags=list(db_record.tags or []),
        confidence=db_record.confidence,
        importance_score=db_record.importance_score,
        related_memory_ids=list(db_record.related_memory_ids or []),
        access_count=db_record.access_count,
        last_accessed_at=_naive(db_record.last_accessed_at),
        created_at=_naive(db_record.created_at),
        updated_at=_naive(db_record.updated_at),
    )

    content = MemoryContent(
        raw=dict(db_record.content_raw or {}),
        structured=dict(db_record.content_structured or {}),
        summary=db_record.content_summary or "",
        key_facts=list(db_record.content_key_facts or []),
        embedding_id=db_record.content_embedding_id,
    )

    return MemoryRecord(metadata=metadata, content=content)


def _to_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Convert a naive datetime (from Pydantic) to timezone-aware UTC."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)


class PostgreSQLBackend(AbstractStorageBackend):
    """PostgreSQL-backed implementation of memory storage.

    Stores all MemoryMetadata + MemoryContent fields in the
    memory_records table. Supports STRUCTURED search only.
    """

    def __init__(self) -> None:
        self._logger = logging.getLogger("ghostforge.memory.storage.postgresql")

    async def store(self, record: MemoryRecord) -> MemoryRecord:
        """Store a memory record in PostgreSQL."""
        meta = record.metadata
        content = record.content

        db_record = MemoryRecordModel(
            memory_id=meta.memory_id,
            memory_type=meta.memory_type.value,
            title=meta.title,
            scope=meta.scope.value,
            status=meta.status.value,
            retention_policy=meta.retention_policy.value,
            expires_at=_to_utc(meta.expires_at),
            organization_id=meta.organization_id,
            tags=list(meta.tags),
            confidence=meta.confidence,
            importance_score=meta.importance_score,
            access_count=meta.access_count,
            last_accessed_at=_to_utc(meta.last_accessed_at),
            source_agent_id=meta.source_agent_id,
            source_decision_id=meta.source_decision_id,
            source_tool_execution_id=meta.source_tool_execution_id,
            related_memory_ids=list(meta.related_memory_ids),
            content_raw=dict(content.raw),
            content_structured=dict(content.structured),
            content_summary=content.summary,
            content_key_facts=list(content.key_facts),
            content_embedding_id=content.embedding_id,
            created_at=_to_utc(meta.created_at),
            updated_at=_to_utc(meta.updated_at),
        )

        async with AsyncSessionLocal() as session:
            session.add(db_record)
            await session.commit()
            await session.refresh(db_record)

        logger.info(
            "Memory stored",
            extra={
                "memory_id": str(meta.memory_id),
                "memory_type": meta.memory_type.value,
                "title": meta.title,
            },
        )

        return _to_pydantic_record(db_record)

    async def retrieve(self, memory_id: UUID) -> Optional[MemoryRecord]:
        """Retrieve a memory record by memory_id (non-deleted only)."""
        async with AsyncSessionLocal() as session:
            stmt = (
                select(MemoryRecordModel)
                .where(MemoryRecordModel.memory_id == memory_id)
                .where(MemoryRecordModel.deleted_at.is_(None))
            )
            result = await session.execute(stmt)
            db_record = result.scalar_one_or_none()

            if db_record is None:
                return None

            return _to_pydantic_record(db_record)

    async def update(
        self, memory_id: UUID, updates: Dict[str, Any]
    ) -> MemoryRecord:
        """Update specific fields of a memory record.

        Reconstructs the Pydantic MemoryRecord from the updated DB row
        rather than mutating frozen MemoryMetadata.
        """
        async with AsyncSessionLocal() as session:
            # Fetch existing
            stmt = (
                select(MemoryRecordModel)
                .where(MemoryRecordModel.memory_id == memory_id)
                .where(MemoryRecordModel.deleted_at.is_(None))
            )
            result = await session.execute(stmt)
            db_record = result.scalar_one_or_none()

            if db_record is None:
                raise ValueError(f"Memory {memory_id} not found")

            # Apply updates to the ORM model
            field_map = {
                "status": ("status", lambda v: v.value if isinstance(v, MemoryStatus) else v),
                "tags": ("tags", lambda v: list(v)),
                "access_count": ("access_count", None),
                "last_accessed_at": ("last_accessed_at", _to_utc),
                "updated_at": ("updated_at", lambda v: v),
                "importance_score": ("importance_score", None),
                "summary": ("content_summary", None),
                "key_facts": ("content_key_facts", lambda v: list(v)),
            }

            for key, (col, transform) in field_map.items():
                if key in updates:
                    val = updates[key]
                    if transform:
                        val = transform(val)
                    setattr(db_record, col, val)

            # Update the timestamp
            db_record.updated_at = datetime.now(timezone.utc)

            await session.commit()
            await session.refresh(db_record)

            logger.debug(
                "Memory updated",
                extra={"memory_id": str(memory_id), "fields": list(updates.keys())},
            )

            return _to_pydantic_record(db_record)

    async def delete(
        self, memory_id: UUID, hard_delete: bool = False
    ) -> None:
        """Delete a memory (soft by default, hard if requested)."""
        async with AsyncSessionLocal() as session:
            stmt = select(MemoryRecordModel).where(
                MemoryRecordModel.memory_id == memory_id
            )
            result = await session.execute(stmt)
            db_record = result.scalar_one_or_none()

            if db_record is None:
                raise ValueError(f"Memory {memory_id} not found")

            if hard_delete:
                await session.delete(db_record)
                logger.info(
                    "Memory hard deleted",
                    extra={"memory_id": str(memory_id)},
                )
            else:
                db_record.deleted_at = datetime.now(timezone.utc)
                logger.info(
                    "Memory soft deleted",
                    extra={"memory_id": str(memory_id)},
                )

            await session.commit()

    async def search(self, query: MemorySearchQuery) -> MemorySearchResult:
        """Search for memories using STRUCTURED strategy only."""
        if query.strategy != SearchStrategy.STRUCTURED:
            raise NotImplementedError(
                f"Strategy {query.strategy.value} requires QdrantBackend — "
                "available in Phase 2 Step 4"
            )

        async with AsyncSessionLocal() as session:
            base = select(MemoryRecordModel).where(
                MemoryRecordModel.deleted_at.is_(None)
            )

            # Title substring match
            if query.query_text:
                base = base.where(
                    MemoryRecordModel.title.ilike(f"%{query.query_text}%")
                )

            # Memory type filter
            if query.memory_types:
                type_values = [t.value for t in query.memory_types]
                base = base.where(
                    MemoryRecordModel.memory_type.in_(type_values)
                )

            # Scope filter
            if query.scope:
                base = base.where(
                    MemoryRecordModel.scope == query.scope.value
                )

            # Organization filter
            if query.organization_id:
                base = base.where(
                    MemoryRecordModel.organization_id == query.organization_id
                )

            # Tag filter (AND: all query tags must be present)
            if query.tags:
                base = base.where(
                    MemoryRecordModel.tags.contains(list(query.tags))
                )

            # Confidence threshold
            if query.min_confidence > 0.0:
                base = base.where(
                    MemoryRecordModel.confidence >= query.min_confidence
                )

            # Importance threshold
            if query.min_importance > 0.0:
                base = base.where(
                    MemoryRecordModel.importance_score >= query.min_importance
                )

            # Get total count
            count_stmt = select(func.count()).select_from(base.subquery())
            count_result = await session.execute(count_stmt)
            total = count_result.scalar() or 0

            # Apply ordering (by created_at desc) and pagination
            stmt = (
                base
                .order_by(MemoryRecordModel.created_at.desc())
                .offset(query.offset)
                .limit(query.limit)
            )
            result = await session.execute(stmt)
            db_records = list(result.scalars().all())

            # Convert to Pydantic
            pydantic_records = [_to_pydantic_record(r) for r in db_records]

            return MemorySearchResult(
                records=pydantic_records,
                total=total,
                query=query,
                strategy_used=SearchStrategy.STRUCTURED,
                search_time_ms=0.0,  # Will be computed by the caller if needed
            )

    async def increment_access_count(self, memory_id: UUID) -> None:
        """Increment access counter on a memory (for ranking)."""
        async with AsyncSessionLocal() as session:
            stmt = (
                select(MemoryRecordModel)
                .where(MemoryRecordModel.memory_id == memory_id)
                .where(MemoryRecordModel.deleted_at.is_(None))
            )
            result = await session.execute(stmt)
            db_record = result.scalar_one_or_none()

            if db_record is None:
                raise ValueError(f"Memory {memory_id} not found")

            db_record.access_count += 1
            db_record.last_accessed_at = datetime.now(timezone.utc)
            await session.commit()

    async def get_expired_memories(self) -> List[MemoryRecord]:
        """Get all memories that have expired based on retention policy.

        Computes expiry in Python since it's not a hot path.
        """
        async with AsyncSessionLocal() as session:
            stmt = select(MemoryRecordModel).where(
                MemoryRecordModel.deleted_at.is_(None),
                MemoryRecordModel.status != MemoryStatus.EXPIRED.value,
            )
            result = await session.execute(stmt)
            db_records = list(result.scalars().all())

        now = datetime.now(timezone.utc)
        expired = []

        for db_record in db_records:
            if db_record.retention_policy == RetentionPolicy.PERMANENT.value:
                continue

            created = db_record.created_at
            if created is None:
                continue

            if db_record.retention_policy == RetentionPolicy.LONG_TERM.value:
                expiry = created + timedelta(days=365)
            elif db_record.retention_policy == RetentionPolicy.MEDIUM_TERM.value:
                expiry = created + timedelta(days=90)
            elif db_record.retention_policy == RetentionPolicy.SHORT_TERM.value:
                expiry = created + timedelta(days=30)
            elif db_record.retention_policy == RetentionPolicy.CUSTOM.value:
                expiry = db_record.expires_at
            else:
                continue

            if expiry and now >= expiry:
                expired.append(_to_pydantic_record(db_record))

        return expired

    async def health_check(self) -> Dict[str, bool]:
        """Check backend health."""
        try:
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))
                count_stmt = select(func.count()).select_from(MemoryRecordModel)
                count_result = await session.execute(count_stmt)
                record_count = count_result.scalar() or 0

            return {
                "healthy": True,
                "backend_type": "postgresql",
                "record_count": record_count,
            }
        except Exception as e:
            logger.error("Health check failed", extra={"error": str(e)})
            return {"healthy": False, "error": str(e)}
