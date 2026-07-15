"""Unit tests for Qdrant RAG Integration (Phase 2 Step 4).

These tests validate the RAG layer components: embedding provider, ranking engine,
hybrid search, Qdrant backend, and the MemoryRetriever.
"""

import pytest
from uuid import uuid4
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.rag.config import RAGConfig, rag_config
from app.rag.embeddings.provider import EmbeddingProvider
from app.rag.embeddings.sentence_transformer import SentenceTransformerProvider
from app.rag.retrieval.ranking import RAGRankingEngine
from app.rag.schemas.rag import RetrievalRequest, RetrievalResult, SearchCandidate
from app.memory.base.models import MemoryContent, MemoryMetadata, MemoryRecord
from app.memory.base.types import MemoryType, SearchStrategy


# ====== Embedding Provider Tests ======


class TestEmbeddingProvider:
    """Test EmbeddingProvider abstract class and sanitization."""

    def test_sanitize_password(self):
        sanitized = EmbeddingProvider.sanitize_for_embedding(
            "password=secret123"
        )
        # The regex matches `password=` followed by value
        assert "[REDACTED]" in sanitized
        assert "secret123" not in sanitized

    def test_sanitize_api_key(self):
        sanitized = EmbeddingProvider.sanitize_for_embedding(
            "api_key = 'sk-abc123def456'"
        )
        assert "[REDACTED]" in sanitized
        assert "sk-abc123def456" not in sanitized

    def test_sanitize_token(self):
        sanitized = EmbeddingProvider.sanitize_for_embedding(
            "token: mysecrettoken123"
        )
        assert "[REDACTED]" in sanitized
        assert "mysecrettoken123" not in sanitized

    def test_sanitize_credential(self):
        sanitized = EmbeddingProvider.sanitize_for_embedding(
            "credential=admin:password123"
        )
        assert "[REDACTED]" in sanitized

    def test_sanitize_private_key(self):
        sanitized = EmbeddingProvider.sanitize_for_embedding(
            "private_key = /etc/ssh/id_rsa"
        )
        assert "[REDACTED]" in sanitized

    def test_sanitize_clean_text_unchanged(self):
        text = "This is a normal security alert with no secrets"
        sanitized = EmbeddingProvider.sanitize_for_embedding(text)
        assert sanitized == text

    def test_sanitize_multiple_patterns(self):
        text = (
            "password=admin123 and api_key='sk-test-key' "
            "and token: xyz789 and some normal text"
        )
        sanitized = EmbeddingProvider.sanitize_for_embedding(text)
        # All sensitive values should be redacted
        assert "admin123" not in sanitized
        assert "sk-test-key" not in sanitized
        assert "xyz789" not in sanitized
        # Normal text preserved
        assert "normal text" in sanitized


class TestRAGConfig:
    """Test RAGConfig settings."""

    def test_weights_sum_to_one(self):
        total = rag_config.total_ranking_weight
        assert total > 0.99, f"Weights sum to {total}, expected ~1.0"

    def test_default_config_values(self):
        assert rag_config.EMBEDDING_DIMENSION == 384
        assert rag_config.QDRANT_TOP_K_DEFAULT == 10
        assert rag_config.QDRANT_TOP_K_MAX == 100
        assert rag_config.EMBEDDING_MODEL == "BAAI/bge-small-en-v1.5"

    def test_sensitive_field_patterns(self):
        assert "password" in rag_config.SENSITIVE_FIELD_PATTERNS
        assert "token" in rag_config.SENSITIVE_FIELD_PATTERNS
        assert "api_key" in rag_config.SENSITIVE_FIELD_PATTERNS


# ====== Ranking Engine Tests ======


class TestRAGRankingEngine:
    """Test RAGRankingEngine composite scoring."""

    @pytest.fixture
    def engine(self):
        return RAGRankingEngine()

    @pytest.fixture
    def sample_records(self):
        return {
            uuid4(): MemoryRecord(
                metadata=MemoryMetadata(
                    memory_type=MemoryType.INVESTIGATION,
                    title="High Confidence Alert",
                    confidence=0.95,
                    importance_score=0.9,
                    created_at=datetime.utcnow(),
                    access_count=50,
                ),
                content=MemoryContent(summary="Test"),
            ),
            uuid4(): MemoryRecord(
                metadata=MemoryMetadata(
                    memory_type=MemoryType.INVESTIGATION,
                    title="Low Confidence Alert",
                    confidence=0.2,
                    importance_score=0.1,
                    created_at=datetime.utcnow(),
                    access_count=1,
                ),
                content=MemoryContent(summary="Test 2"),
            ),
        }

    def test_rank_basic(self, engine, sample_records):
        mid_high, mid_low = list(sample_records.keys())
        candidates = [
            SearchCandidate(memory_id=mid_high, semantic_score=0.9, source="semantic"),
            SearchCandidate(memory_id=mid_low, semantic_score=0.3, source="semantic"),
        ]
        ranked = engine.rank(candidates, sample_records)
        assert len(ranked) == 2
        assert ranked[0].metadata.title == "High Confidence Alert"
        assert ranked[1].metadata.title == "Low Confidence Alert"

    def test_rank_missing_hydration(self, engine, sample_records):
        """Candidates not in records dict should be skipped."""
        missing_id = uuid4()
        candidates = [
            SearchCandidate(memory_id=list(sample_records.keys())[0], semantic_score=0.9, source="semantic"),
            SearchCandidate(memory_id=missing_id, semantic_score=0.5, source="semantic"),
        ]
        ranked = engine.rank(candidates, sample_records)
        assert len(ranked) == 1

    def test_rank_empty_candidates(self, engine):
        ranked = engine.rank([], {})
        assert ranked == []

    def test_get_weights(self, engine):
        weights = engine.get_weights()
        assert "semantic" in weights
        assert "importance" in weights
        assert "confidence" in weights
        assert "recency" in weights
        assert "access" in weights
        total = sum(weights.values())
        assert total > 0.99, f"Weights sum to {total}"

    def test_semantic_score_propagated(self, engine, sample_records):
        mid = list(sample_records.keys())[0]
        candidates = [
            SearchCandidate(memory_id=mid, semantic_score=0.75, source="semantic"),
        ]
        ranked = engine.rank(candidates, sample_records)
        assert len(ranked) == 1
        # final_score should be set
        assert candidates[0].final_score is not None
        assert candidates[0].final_score > 0

    def test_recency_score_older_memories_rank_lower(self, engine):
        from datetime import timedelta

        old_id = uuid4()
        new_id = uuid4()
        records = {
            old_id: MemoryRecord(
                metadata=MemoryMetadata(
                    memory_type=MemoryType.INVESTIGATION,
                    title="Old Memory",
                    confidence=0.5,
                    importance_score=0.5,
                    created_at=datetime.utcnow() - timedelta(days=365),
                    access_count=5,
                ),
                content=MemoryContent(summary="Old"),
            ),
            new_id: MemoryRecord(
                metadata=MemoryMetadata(
                    memory_type=MemoryType.INVESTIGATION,
                    title="New Memory",
                    confidence=0.5,
                    importance_score=0.5,
                    created_at=datetime.utcnow(),
                    access_count=5,
                ),
                content=MemoryContent(summary="New"),
            ),
        }
        candidates = [
            SearchCandidate(memory_id=old_id, semantic_score=0.6, source="semantic"),
            SearchCandidate(memory_id=new_id, semantic_score=0.6, source="semantic"),
        ]
        ranked = engine.rank(candidates, records)
        assert ranked[0].metadata.title == "New Memory"
        assert ranked[1].metadata.title == "Old Memory"
