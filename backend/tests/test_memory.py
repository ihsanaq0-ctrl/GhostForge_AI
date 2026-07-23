"""Unit tests for Memory Manager (Phase 2 Step 3)."""

import pytest
from uuid import UUID, uuid4
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

from app.memory.base.models import (
    MemoryContent,
    MemoryMetadata,
    MemoryRecord,
    MemorySearchQuery,
    MemorySearchResult,
    MemoryStoreRequest,
)
from app.memory.base.types import (
    MemoryScope,
    MemoryStatus,
    MemoryType,
    RetentionPolicy,
    SearchStrategy,
)
from app.memory.manager.manager import MemoryManager, RANKING_WEIGHTS
from app.memory.storage.backend import InMemoryBackend, AbstractStorageBackend


# ====== Enum Tests ======


class TestMemoryTypes:
    """Test memory type enums."""

    def test_memory_type_values(self):
        assert MemoryType.INVESTIGATION == "investigation"
        assert MemoryType.DECISION == "decision"
        assert MemoryType.SKILL == "skill"
        assert MemoryType.PLAYBOOK == "playbook"
        assert MemoryType.ORGANIZATIONAL == "organizational"
        assert MemoryType.THREAT_INTEL == "threat_intel"

    def test_memory_status_values(self):
        assert MemoryStatus.ACTIVE == "active"
        assert MemoryStatus.ARCHIVED == "archived"
        assert MemoryStatus.EXPIRED == "expired"
        assert MemoryStatus.DELETED == "deleted"

    def test_retention_policy_values(self):
        assert RetentionPolicy.PERMANENT == "permanent"
        assert RetentionPolicy.LONG_TERM == "long_term"
        assert RetentionPolicy.MEDIUM_TERM == "medium_term"
        assert RetentionPolicy.SHORT_TERM == "short_term"
        assert RetentionPolicy.CUSTOM == "custom"

    def test_memory_scope_values(self):
        assert MemoryScope.GLOBAL == "global"
        assert MemoryScope.ORGANIZATIONAL == "organizational"
        assert MemoryScope.AGENT == "agent"
        assert MemoryScope.SESSION == "session"

    def test_search_strategy_values(self):
        assert SearchStrategy.SEMANTIC == "semantic"
        assert SearchStrategy.KEYWORD == "keyword"
        assert SearchStrategy.HYBRID == "hybrid"
        assert SearchStrategy.STRUCTURED == "structured"


# ====== Pydantic Model Tests ======


class TestMemoryMetadata:
    """Test MemoryMetadata Pydantic model."""

    def test_create_metadata_defaults(self):
        meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Test Investigation",
        )
        assert meta.title == "Test Investigation"
        assert isinstance(meta.memory_id, UUID)
        assert meta.scope == MemoryScope.ORGANIZATIONAL
        assert meta.status == MemoryStatus.ACTIVE
        assert meta.retention_policy == RetentionPolicy.MEDIUM_TERM
        assert meta.confidence == 0.5
        assert meta.importance_score == 0.5
        assert meta.access_count == 0
        assert meta.tags == []

    def test_metadata_frozen(self):
        meta = MemoryMetadata(
            memory_type=MemoryType.DECISION,
            title="Test Decision",
        )
        with pytest.raises(Exception):
            meta.title = "New Title"

    def test_confidence_bounds(self):
        """Test confidence must be 0.0-1.0."""
        with pytest.raises(Exception):
            MemoryMetadata(
                memory_type=MemoryType.SKILL,
                title="Test",
                confidence=1.5,
            )

    def test_importance_bounds(self):
        with pytest.raises(Exception):
            MemoryMetadata(
                memory_type=MemoryType.PLAYBOOK,
                title="Test",
                importance_score=-0.1,
            )

    def test_tags_deduplication(self):
        meta = MemoryMetadata(
            memory_type=MemoryType.THREAT_INTEL,
            title="Test TI",
            tags=["malware", "ransomware", "malware"],
        )
        assert len(meta.tags) == 2


class TestMemoryContent:
    """Test MemoryContent model."""

    def test_create_content(self):
        content = MemoryContent(
            raw={"event_id": 1234},
            structured={"severity": "high"},
            summary="A critical alert was triggered",
            key_facts=["fact 1", "fact 2"],
        )
        assert content.raw["event_id"] == 1234
        assert content.summary == "A critical alert was triggered"
        assert len(content.key_facts) == 2
        assert content.embedding_id is None


class TestMemoryRecord:
    """Test MemoryRecord model — full persistence unit."""

    def test_create_record(self):
        meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Test Record",
        )
        content = MemoryContent(
            summary="Test content",
            key_facts=["fact A"],
        )
        record = MemoryRecord(metadata=meta, content=content)
        assert record.metadata.memory_id == meta.memory_id
        assert record.content.summary == "Test content"


class TestMemorySearchQuery:
    """Test MemorySearchQuery model."""

    def test_default_strategy(self):
        query = MemorySearchQuery(query_text="test query")
        assert query.strategy == SearchStrategy.STRUCTURED
        assert query.limit == 10
        assert query.min_confidence == 0.0

    def test_limit_bounds(self):
        with pytest.raises(Exception):
            MemorySearchQuery(query_text="test", limit=0)
        with pytest.raises(Exception):
            MemorySearchQuery(query_text="test", limit=101)


# ====== InMemoryBackend Tests ======


class TestInMemoryBackend:
    """Test InMemoryBackend storage."""

    @pytest.fixture
    def backend(self):
        return InMemoryBackend()

    @pytest.fixture
    def sample_record(self):
        meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Suspicious PowerShell Activity",
            tags=["powershell", "malware"],
            confidence=0.8,
            importance_score=0.7,
            organization_id="org-1",
        )
        content = MemoryContent(
            summary="Detected suspicious PowerShell execution",
            key_facts=["Process: powershell.exe", "User: admin"],
        )
        return MemoryRecord(metadata=meta, content=content)

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, backend, sample_record):
        stored = await backend.store(sample_record)
        assert stored.metadata.memory_id == sample_record.metadata.memory_id

        retrieved = await backend.retrieve(sample_record.metadata.memory_id)
        assert retrieved is not None
        assert retrieved.metadata.title == "Suspicious PowerShell Activity"

    @pytest.mark.asyncio
    async def test_retrieve_not_found(self, backend):
        result = await backend.retrieve(uuid4())
        assert result is None

    @pytest.mark.asyncio
    async def test_update(self, backend, sample_record):
        await backend.store(sample_record)
        mid = sample_record.metadata.memory_id

        updated = await backend.update(mid, {"summary": "Updated summary"})
        assert updated.content.summary == "Updated summary"

    @pytest.mark.asyncio
    async def test_update_not_found(self, backend):
        with pytest.raises(ValueError, match="not found"):
            await backend.update(uuid4(), {"summary": "x"})

    @pytest.mark.asyncio
    async def test_soft_delete(self, backend, sample_record):
        await backend.store(sample_record)
        mid = sample_record.metadata.memory_id

        await backend.delete(mid, hard_delete=False)
        # Soft-deleted items should not appear in search
        query = MemorySearchQuery(query_text="Suspicious")
        results = await backend.search(query)
        assert len(results.records) == 0

    @pytest.mark.asyncio
    async def test_hard_delete(self, backend, sample_record):
        await backend.store(sample_record)
        mid = sample_record.metadata.memory_id

        await backend.delete(mid, hard_delete=True)
        retrieved = await backend.retrieve(mid)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_hard_delete_not_found(self, backend):
        with pytest.raises(ValueError, match="not found"):
            await backend.delete(uuid4(), hard_delete=True)

    @pytest.mark.asyncio
    async def test_search_basic(self, backend, sample_record):
        await backend.store(sample_record)
        query = MemorySearchQuery(query_text="Suspicious")
        results = await backend.search(query)
        assert len(results.records) == 1
        assert results.total == 1

    @pytest.mark.asyncio
    async def test_search_no_match(self, backend, sample_record):
        await backend.store(sample_record)
        query = MemorySearchQuery(query_text="Nonexistent")
        results = await backend.search(query)
        assert len(results.records) == 0

    @pytest.mark.asyncio
    async def test_search_filter_by_type(self, backend, sample_record):
        await backend.store(sample_record)
        query = MemorySearchQuery(
            query_text="Suspicious",
            memory_types=[MemoryType.DECISION],
        )
        results = await backend.search(query)
        assert len(results.records) == 0

    @pytest.mark.asyncio
    async def test_search_filter_by_tags(self, backend, sample_record):
        await backend.store(sample_record)
        query = MemorySearchQuery(
            query_text="Suspicious",
            tags=["malware"],
        )
        results = await backend.search(query)
        assert len(results.records) == 1

    @pytest.mark.asyncio
    async def test_search_pagination(self, backend):
        for i in range(20):
            meta = MemoryMetadata(
                memory_type=MemoryType.INVESTIGATION,
                title=f"Alert {i:03d}",
                tags=["test"],
            )
            content = MemoryContent(summary=f"Test alert {i}")
            await backend.store(MemoryRecord(metadata=meta, content=content))

        query = MemorySearchQuery(query_text="Alert", limit=5, offset=0)
        results = await backend.search(query)
        assert len(results.records) == 5
        assert results.total == 20

    @pytest.mark.asyncio
    async def test_search_strategy_not_implemented(self, backend, sample_record):
        await backend.store(sample_record)
        query = MemorySearchQuery(
            query_text="test",
            strategy=SearchStrategy.SEMANTIC,
        )
        with pytest.raises(NotImplementedError):
            await backend.search(query)

    @pytest.mark.asyncio
    async def test_increment_access_count(self, backend, sample_record):
        await backend.store(sample_record)
        mid = sample_record.metadata.memory_id
        assert sample_record.metadata.access_count == 0

        await backend.increment_access_count(mid)
        assert sample_record.metadata.access_count == 1

    @pytest.mark.asyncio
    async def test_increment_access_not_found(self, backend):
        with pytest.raises(ValueError):
            await backend.increment_access_count(uuid4())

    @pytest.mark.asyncio
    async def test_expired_memories_medium_term(self, backend):
        # Create a very old memory (MEDIUM_TERM = 90 days)
        old_meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Old Memory",
            retention_policy=RetentionPolicy.MEDIUM_TERM,
            created_at=datetime.utcnow() - timedelta(days=100),
        )
        old_content = MemoryContent(summary="Old data")
        await backend.store(MemoryRecord(metadata=old_meta, content=old_content))

        expired = await backend.get_expired_memories()
        assert len(expired) == 1

    @pytest.mark.asyncio
    async def test_permanent_memories_never_expire(self, backend):
        old_meta = MemoryMetadata(
            memory_type=MemoryType.ORGANIZATIONAL,
            title="Permanent Fact",
            retention_policy=RetentionPolicy.PERMANENT,
            created_at=datetime.utcnow() - timedelta(days=1000),
        )
        await backend.store(MemoryRecord(metadata=old_meta, content=MemoryContent()))

        expired = await backend.get_expired_memories()
        assert len(expired) == 0

    @pytest.mark.asyncio
    async def test_health_check(self, backend):
        health = await backend.health_check()
        assert health["healthy"] is True
        assert health["backend_type"] == "inmemory"
        assert health["record_count"] == 0


# ====== MemoryManager Tests ======


class TestMemoryManager:
    """Test MemoryManager with InMemoryBackend."""

    @pytest.fixture
    def backend(self):
        return InMemoryBackend()

    @pytest.fixture
    def manager(self, backend):
        return MemoryManager(backend=backend)

    @pytest.mark.asyncio
    async def test_store_memory(self, manager):
        request = MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Test Investigation",
            content=MemoryContent(summary="Test", key_facts=["fact"]),
            confidence=0.8,
        )
        record = await manager.store_memory(request)
        assert isinstance(record.metadata.memory_id, UUID)
        assert record.metadata.status == MemoryStatus.ACTIVE

    @pytest.mark.asyncio
    async def test_store_and_retrieve(self, manager):
        request = MemoryStoreRequest(
            memory_type=MemoryType.DECISION,
            title="Test Decision",
            content=MemoryContent(summary="A decision"),
            confidence=0.9,
        )
        stored = await manager.store_memory(request)
        retrieved = await manager.retrieve_memory(stored.metadata.memory_id)
        assert retrieved is not None
        assert retrieved.metadata.memory_id == stored.metadata.memory_id

    @pytest.mark.asyncio
    async def test_retrieve_increments_access(self, manager):
        request = MemoryStoreRequest(
            memory_type=MemoryType.SKILL,
            title="Test Skill",
            content=MemoryContent(summary="A skill"),
            confidence=0.7,
        )
        stored = await manager.store_memory(request)
        mid = stored.metadata.memory_id
        assert stored.metadata.access_count == 0

        await manager.retrieve_memory(mid)
        assert stored.metadata.access_count == 1

    @pytest.mark.asyncio
    async def test_retrieve_not_found(self, manager):
        result = await manager.retrieve_memory(uuid4())
        assert result is None

    @pytest.mark.asyncio
    async def test_update_memory(self, manager):
        request = MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Original",
            content=MemoryContent(summary="Original"),
            confidence=0.5,
        )
        stored = await manager.store_memory(request)
        mid = stored.metadata.memory_id

        updated = await manager.update_memory(mid, {"summary": "Updated"})
        assert updated.content.summary == "Updated"

    @pytest.mark.asyncio
    async def test_delete_memory(self, manager):
        request = MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="To Delete",
            content=MemoryContent(summary="Delete me"),
            confidence=0.5,
        )
        stored = await manager.store_memory(request)
        mid = stored.metadata.memory_id

        await manager.delete_memory(mid, hard_delete=True)
        retrieved = await manager.retrieve_memory(mid)
        assert retrieved is None

    @pytest.mark.asyncio
    async def test_search_memory(self, manager):
        await manager.store_memory(MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="PowerShell Alert",
            content=MemoryContent(summary="Suspicious PS"),
            confidence=0.9,
            tags=["powershell"],
        ))
        await manager.store_memory(MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Network Scan",
            content=MemoryContent(summary="Port scan detected"),
            confidence=0.7,
            tags=["network"],
        ))

        query = MemorySearchQuery(query_text="PowerShell")
        results = await manager.search_memory(query)
        assert len(results.records) == 1
        assert results.records[0].metadata.title == "PowerShell Alert"

    @pytest.mark.asyncio
    async def test_rank_memories(self, manager, backend):
        """Test ranking formula sorts by composite score."""
        now = datetime.utcnow()
        records = []
        for i, (conf, imp, days_ago) in enumerate([
            (0.9, 0.9, 0),    # Should be first
            (0.5, 0.5, 10),   # Should be second
            (0.1, 0.1, 100),  # Should be last
        ]):
            meta = MemoryMetadata(
                memory_type=MemoryType.INVESTIGATION,
                title=f"Record {i}",
                confidence=conf,
                importance_score=imp,
                created_at=now - timedelta(days=days_ago),
            )
            records.append(MemoryRecord(metadata=meta, content=MemoryContent()))

        ranked = await manager.rank_memories(records)
        assert len(ranked) == 3
        assert ranked[0].metadata.confidence >= ranked[-1].metadata.confidence

    @pytest.mark.asyncio
    async def test_store_investigation(self, manager):
        record = await manager.store_investigation(
            title="Credential Theft",
            content=MemoryContent(summary="LSASS access detected"),
            tags=["credential", "t1003"],
            confidence=0.8,
        )
        assert record.metadata.memory_type == MemoryType.INVESTIGATION
        assert record.metadata.retention_policy == RetentionPolicy.MEDIUM_TERM

    @pytest.mark.asyncio
    async def test_store_decision(self, manager):
        record = await manager.store_decision(
            title="Block IP Decision",
            content=MemoryContent(summary="Decided to block 10.0.0.1"),
            confidence=0.85,
        )
        assert record.metadata.memory_type == MemoryType.DECISION
        assert record.metadata.retention_policy == RetentionPolicy.MEDIUM_TERM

    @pytest.mark.asyncio
    async def test_store_skill(self, manager):
        record = await manager.store_skill(
            title="Phishing Investigation Workflow",
            content=MemoryContent(summary="Standard phishing triage"),
            tags=["phishing", "triage"],
            confidence=0.85,
        )
        assert record.metadata.memory_type == MemoryType.SKILL
        assert record.metadata.retention_policy == RetentionPolicy.LONG_TERM
        assert record.metadata.importance_score == 0.7

    @pytest.mark.asyncio
    async def test_store_playbook(self, manager):
        record = await manager.store_playbook(
            title="Ransomware Response",
            content=MemoryContent(summary="Isolate and contain"),
            tags=["ransomware"],
            confidence=0.9,
        )
        assert record.metadata.memory_type == MemoryType.PLAYBOOK
        assert record.metadata.retention_policy == RetentionPolicy.LONG_TERM
        assert record.metadata.importance_score == 0.8

    @pytest.mark.asyncio
    async def test_org_fact(self, manager):
        record = await manager.store_org_fact(
            title="Office Location",
            content=MemoryContent(summary="HQ is in NYC"),
            confidence=0.9,
        )
        assert record.metadata.memory_type == MemoryType.ORGANIZATIONAL
        assert record.metadata.scope == MemoryScope.ORGANIZATIONAL
        assert record.metadata.retention_policy == RetentionPolicy.PERMANENT

    @pytest.mark.asyncio
    async def test_store_threat_intel(self, manager):
        record = await manager.store_threat_intel(
            title="APT29 Campaign",
            content=MemoryContent(summary="New TTPs observed"),
            tags=["apt29", "t1098"],
            confidence=0.75,
        )
        assert record.metadata.memory_type == MemoryType.THREAT_INTEL
        assert record.metadata.retention_policy == RetentionPolicy.LONG_TERM

    @pytest.mark.asyncio
    async def test_expire_memories(self, manager):
        old_meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Old",
            retention_policy=RetentionPolicy.SHORT_TERM,
            created_at=datetime.utcnow() - timedelta(days=60),
        )
        await manager._backend.store(MemoryRecord(metadata=old_meta, content=MemoryContent()))

        fresh_meta = MemoryMetadata(
            memory_type=MemoryType.INVESTIGATION,
            title="Fresh",
            retention_policy=RetentionPolicy.SHORT_TERM,
            created_at=datetime.utcnow(),
        )
        await manager._backend.store(MemoryRecord(metadata=fresh_meta, content=MemoryContent()))

        count = await manager.expire_memories()
        assert count == 1

    @pytest.mark.asyncio
    async def test_get_stats(self, manager):
        stats = await manager.get_stats()
        assert "backend" in stats
        assert "ranking_weights" in stats
        assert stats["ranking_weights"] == RANKING_WEIGHTS

    @pytest.mark.asyncio
    async def test_store_memory_with_trace_chain(self, manager):
        decision_id = "DEC-1001"
        tool_exec_id = "EXEC-2001"
        request = MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Traced Investigation",
            content=MemoryContent(summary="Trace chain test"),
            confidence=0.8,
            source_decision_id=decision_id,
            source_tool_execution_id=tool_exec_id,
        )
        record = await manager.store_memory(request)
        assert record.metadata.source_decision_id == decision_id
        assert record.metadata.source_tool_execution_id == tool_exec_id

    @pytest.mark.asyncio
    async def test_search_with_org_filter(self, manager):
        await manager.store_memory(MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Org1 Alert",
            content=MemoryContent(summary="Test"),
            confidence=0.5,
            organization_id="org-1",
        ))
        await manager.store_memory(MemoryStoreRequest(
            memory_type=MemoryType.INVESTIGATION,
            title="Org2 Alert",
            content=MemoryContent(summary="Test"),
            confidence=0.5,
            organization_id="org-2",
        ))

        query = MemorySearchQuery(
            query_text="Alert",
            organization_id="org-1",
        )
        results = await manager.search_memory(query)
        assert len(results.records) == 1
        assert results.records[0].metadata.title == "Org1 Alert"
