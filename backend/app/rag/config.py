"""RAG layer configuration — all tunable values live here."""

from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import settings


class RAGConfig(BaseSettings):
    """Centralized configuration for Qdrant RAG integration.
    
    All tunable values sourced here — zero magic numbers elsewhere in the RAG layer.
    Weights must sum to 1.0 for valid ranking formula.
    """

    # ====== Embedding Configuration ======
    EMBEDDING_MODEL: str = "BAAI/bge-small-en-v1.5"
    # BGE (Bidirectional GELU Encoder) — production quality, 384-dim, 7M parameters
    # Free model from Hugging Face, outperforms larger models on semantic similarity
    
    EMBEDDING_DIMENSION: int = 384  # Auto-detected at init; this is the default
    EMBEDDING_BATCH_SIZE: int = 32  # Batch embeddings for efficiency
    EMBEDDING_CACHE_TTL: int = 3600  # Seconds; cache repeated query embeddings to avoid re-computing

    # ====== Qdrant Configuration ======
    QDRANT_URL: str = getattr(settings, "QDRANT_URL", "http://localhost:6333")
    QDRANT_API_KEY: Optional[str] = getattr(settings, "QDRANT_API_KEY", None)
    QDRANT_COLLECTION: str = "ghostforge_memories"  # Collection name
    QDRANT_TOP_K_DEFAULT: int = 10  # Default number of results
    QDRANT_TOP_K_MAX: int = 100  # Safety cap to prevent excessive memory usage

    # ====== Ranking Weights (must sum to 1.0) ======
    # These are applied in RAGRankingEngine to produce final score from multiple signals
    RANK_WEIGHT_SEMANTIC: float = 0.50  # Vector similarity — highest because retrieval intent is semantic match
    RANK_WEIGHT_IMPORTANCE: float = 0.20  # Agent/human-assigned severity; prevents noise from dominating
    RANK_WEIGHT_CONFIDENCE: float = 0.15  # Data quality signal; low-confidence intel doesn't skew decisions
    RANK_WEIGHT_RECENCY: float = 0.10  # Newer findings are more actionable; decays smoothly
    RANK_WEIGHT_ACCESS: float = 0.05  # Popularity signal (lowest weight to avoid bias)

    # Validation: weights should sum to ~1.0
    @property
    def total_ranking_weight(self) -> float:
        """Sum of all ranking weights — should be 1.0 for valid formula."""
        return (
            self.RANK_WEIGHT_SEMANTIC
            + self.RANK_WEIGHT_IMPORTANCE
            + self.RANK_WEIGHT_CONFIDENCE
            + self.RANK_WEIGHT_RECENCY
            + self.RANK_WEIGHT_ACCESS
        )

    # ====== Security ======
    # Patterns to scan for and redact before embedding
    SENSITIVE_FIELD_PATTERNS: List[str] = [
        "password",
        "token",
        "api_key",
        "secret",
        "credential",
        "private_key",
        "access_key",
        "authentication",
    ]
    # These patterns are checked case-insensitively in text before embedding
    # Any detected values are replaced with [REDACTED] to prevent credential leakage

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="RAG_",
        extra="allow",
    )


# Global instance
rag_config = RAGConfig()
