"""Tests for PostgreSQLBackend — mark as requiring PostgreSQL.

The MemoryRecordModel uses PostgreSQL-specific ARRAY(UUID) and JSONB
types that cannot be transparently emulated on SQLite (read-back of
ARRAY(UUID) fields requires PostgreSQL's result processor).

These tests are skipped on SQLite. They pass when run against a real
PostgreSQL database with TEST_DATABASE_URL set.

For a lightweight test, run against the default SQLite CI suite:
  pytest tests/test_pg_experience_store.py tests/test_learning.py
"""

import os
import pytest
from uuid import UUID, uuid4
from datetime import datetime, timedelta

from app.memory.storage.postgresql_backend import PostgreSQLBackend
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

# Skip if no real PostgreSQL available
pg_url = os.environ.get("TEST_DATABASE_URL", "")
requires_pg = pytest.mark.skipif(
    not pg_url or "postgresql" not in pg_url,
    reason="Requires real PostgreSQL (set TEST_DATABASE_URL)",
)


def _patch_async_session():
    """Override AsyncSessionLocal to use TEST_DATABASE_URL."""
    import app.memory.storage.postgresql_backend as pg_mod
    from app.db.session import AsyncSessionLocal

    orig = pg_mod.AsyncSessionLocal
    # If TEST_DATABASE_URL is set, override the session factory
    if pg_url:
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
        engine = create_async_engine(pg_url, echo=False)
        factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        pg_mod.AsyncSessionLocal = factory
        # Also patch learning_store if needed
        import app.services.learning_store as ls_mod
        orig_ls = ls_mod.AsyncSessionLocal
        ls_mod.AsyncSessionLocal = factory

        return lambda: (setattr(pg_mod, "AsyncSessionLocal", orig) or
                        setattr(ls_mod, "AsyncSessionLocal", orig_ls)) if False else None

    return None


@pytest.fixture
def backend():
    return PostgreSQLBackend()


@pytest.fixture
def sample_metadata():
    return MemoryMetadata(
        memory_type=MemoryType.INVESTIGATION,
        title="Test Investigation Memory",
        scope=MemoryScope.ORGANIZATIONAL,
        status=MemoryStatus.ACTIVE,
        retention_policy=RetentionPolicy.MEDIUM_TERM,
        tags=["test", "investigation"],
        confidence=0.85,
        importance_score=0.7,
    )


@pytest.fixture
def sample_content():
    return MemoryContent(
        raw={"raw_field": "raw_value"},
        structured={"structured_field": "structured_value"},
        summary="Test summary of the investigation memory.",
        key_facts=["Fact one", "Fact two"],
    )


@pytest.fixture
def sample_record(sample_metadata, sample_content):
    return MemoryRecord(metadata=sample_metadata, content=sample_content)


@requires_pg
class TestPostgreSQLBackendPG:
    """Test PostgreSQLBackend against a real PostgreSQL database."""

    @pytest.fixture(autouse=True)
    async def setup_db(self):
        """Create tables before each test, drop after."""
        from app.models.base import Base
        from app.db.session import async_engine

        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        yield

        async with async_engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, backend, sample_record):
        stored = await backend.store(sample_record)
        assert stored.metadata.memory_id == sample_record.metadata.memory_id
        assert stored.metadata.title == "Test Investigation Memory"

        retrieved = await backend.retrieve(sample_record.metadata.memory_id)
        assert retrieved is not None
        assert retrieved.metadata.title == "Test Investigation Memory"
        assert retrieved.content.summary == "Test summary of the investigation memory."

    @pytest.mark.asyncio
    async def test_retrieve_not_found(self, backend):
        result = await backend.retrieve(uuid4())
        assert result is None

    @pytest.mark.asyncio
    async def test_update_fields(self, backend, sample_record):
        await backend.store(sample_record)
        memory_id = sample_record.metadata.memory_id

        updated = await backend.update(memory_id, {
            "status": MemoryStatus.ARCHIVED,
            "tags": ["updated"],
            "importance_score": 0.9,
            "summary": "Updated summary",
            "key_facts": ["New fact"],
        })
        assert updated.metadata.status == MemoryStatus.ARCHIVED
        assert "updated" in updated.metadata.tags
        assert updated.metadata.importance_score == 0.9
        assert updated.content.summary == "Updated summary"
        assert updated.content.key_facts == ["New fact"]

    @pytest.mark.asyncio
    async def test_update_not_found(self, backend):
        with pytest.raises(ValueError, match="not found"):
            await backend.update(uuid4(), {"status": MemoryStatus.ARCHIVED})

    @pytest.mark.asyncio
    async def test_soft_delete(self, backend, sample_record):
        await backend.store(sample_record)
        memory_id = sample_record.metadata.memory_id

        await backend.delete(memory_id, hard_delete=False)
        retrieved = await backend.retrieve(memory_id)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_hard_delete(self, backend, sample_record):
        await backend.store(sample_record)
        memory_id = sample_record.metadata.memory_id

        await backend.delete(memory_id, hard_delete=True)
        retrieved = await backend.retrieve(memory_id)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_delete_not_found(self, backend):
        with pytest.raises(ValueError, match="not found"):
            await backend.delete(uuid4())

    @pytest.mark.asyncio
    async def test_search_empty(self, backend):
        query = MemorySearchQuery(query_text="anything", strategy=SearchStrategy.STRUCTURED)
        result = await backend.search(query)
        assert result.records == []
        assert result.total == 0

    @pytest.mark.asyncio
    async def test_search_by_text(self, backend, sample_record):
        await backend.store(sample_record)

        query = MemorySearchQuery(query_text="Investigation", strategy=SearchStrategy.STRUCTURED)
        result = await backend.search(query)
        assert result.total == 1
        assert result.records[0].metadata.title == "Test Investigation Memory"

    @pytest.mark.asyncio
    async def test_search_by_text_no_match(self, backend, sample_record):
        await backend.store(sample_record)

        query = MemorySearchQuery(query_text="Nonexistent", strategy=SearchStrategy.STRUCTURED)
        result = await backend.search(query)
        assert result.total == 0

    @pytest.mark.asyncio
    async def test_search_by_type(self, backend, sample_record):
        await backend.store(sample_record)
        other = MemoryMetadata(memory_type=MemoryType.DECISION, title="A Decision")
        await backend.store(MemoryRecord(metadata=other, content=MemoryContent()))

        query = MemorySearchQuery(
            query_text="", strategy=SearchStrategy.STRUCTURED,
            memory_types=[MemoryType.INVESTIGATION],
        )
        result = await backend.search(query)
        assert result.total == 1
        assert result.records[0].metadata.memory_type == MemoryType.INVESTIGATION

    @pytest.mark.asyncio
    async def test_search_by_scope(self, backend, sample_record):
        await backend.store(sample_record)

        query = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, scope=MemoryScope.ORGANIZATIONAL)
        result = await backend.search(query)
        assert result.total == 1

        query_agent = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, scope=MemoryScope.AGENT)
        result_agent = await backend.search(query_agent)
        assert result_agent.total == 0

    @pytest.mark.asyncio
    async def test_search_by_tags_and(self, backend, sample_record):
        await backend.store(sample_record)

        query = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, tags=["test", "investigation"])
        result = await backend.search(query)
        assert result.total == 1

        query_partial = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, tags=["test", "nonexistent"])
        result_partial = await backend.search(query_partial)
        assert result_partial.total == 0

    @pytest.mark.asyncio
    async def test_search_by_confidence(self, backend, sample_record):
        await backend.store(sample_record)

        query = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, min_confidence=0.8)
        result = await backend.search(query)
        assert result.total == 1

        query_high = MemorySearchQuery(query_text="", strategy=SearchStrategy.STRUCTURED, min_confidence=0.9)
        result_high = await backend.search(query_high)
        assert result_high.total == 0

    @pytest.mark.asyncio
    async def test_search_pagination(self, backend):
        for i in range(5):
            meta = MemoryMetadata(memory_type=MemoryType.INVESTIGATION, title=f"Memory {i}")
            await backend.store(MemoryRecord(metadata=meta, content=MemoryContent()))

        query = MemorySearchQuery(query_text="Memory", strategy=SearchStrategy.STRUCTURED, limit=3, offset=0)
        result = await backend.search(query)
        assert len(result.records) == 3
        assert result.total == 5

        query2 = MemorySearchQuery(query_text="Memory", strategy=SearchStrategy.STRUCTURED, limit=3, offset=3)
        result2 = await backend.search(query2)
        assert len(result2.records) == 2
        assert result2.total == 5

    @pytest.mark.asyncio
    async def test_search_semantic_not_implemented(self, backend):
        query = MemorySearchQuery(query_text="test", strategy=SearchStrategy.SEMANTIC)
        with pytest.raises(NotImplementedError, match="requires QdrantBackend"):
            await backend.search(query)

    @pytest.mark.asyncio
    async def test_increment_access_count(self, backend, sample_record):
        await backend.store(sample_record)
        memory_id = sample_record.metadata.memory_id

        await backend.increment_access_count(memory_id)
        retrieved = await backend.retrieve(memory_id)
        assert retrieved.metadata.access_count == 1

        await backend.increment_access_count(memory_id)
        retrieved2 = await backend.retrieve(memory_id)
        assert retrieved2.metadata.access_count == 2

    @pytest.mark.asyncio
    async def test_increment_access_count_not_found(self, backend):
        with pytest.raises(ValueError, match="not found"):
            await backend.increment_access_count(uuid4())

    @pytest.mark.asyncio
    async def test_get_expired_memories_none(self, backend, sample_record):
        await backend.store(sample_record)
        expired = await backend.get_expired_memories()
        assert expired == []

    @pytest.mark.asyncio
    async def test_get_expired_memories_short_term(self, backend):
        old_meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Old Memory",
            retention_policy=RetentionPolicy.SHORT_TERM,
            created_at=datetime.utcnow().replace(tzinfo=None) - timedelta(days=31),
            updated_at=datetime.utcnow().replace(tzinfo=None) - timedelta(days=31),
        )
        await backend.store(MemoryRecord(metadata=old_meta, content=MemoryContent()))
        expired = await backend.get_expired_memories()
        assert len(expired) == 1
        assert expired[0].metadata.title == "Old Memory"

    @pytest.mark.asyncio
    async def test_get_expired_memories_permanent_skips(self, backend):
        perm_meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Permanent Memory",
            retention_policy=RetentionPolicy.PERMANENT,
            created_at=datetime.utcnow().replace(tzinfo=None) - timedelta(days=999),
        )
        await backend.store(MemoryRecord(metadata=perm_meta, content=MemoryContent()))
        expired = await backend.get_expired_memories()
        assert expired == []

    @pytest.mark.asyncio
    async def test_health_check(self, backend):
        result = await backend.health_check()
        assert result["healthy"] is True
        assert result["backend_type"] == "postgresql"
        assert result["record_count"] == 0
