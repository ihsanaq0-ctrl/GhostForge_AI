"""RAG ranking engine combining multiple ranking signals."""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.memory.base.models import MemoryRecord
from app.rag.config import rag_config
from app.rag.schemas.rag import SearchCandidate


class RAGRankingEngine:
    """Produces final ranked ordering from semantic + structured candidates.
    
    Combines five ranking signals into a single composite score:
    
    final_score = (semantic_score  * RANK_WEIGHT_SEMANTIC)    # 0.50
                + (importance_score * RANK_WEIGHT_IMPORTANCE)  # 0.20
                + (confidence       * RANK_WEIGHT_CONFIDENCE)  # 0.15
                + (recency_score    * RANK_WEIGHT_RECENCY)     # 0.10
                + (access_score     * RANK_WEIGHT_ACCESS)      # 0.05
    
    where:
      recency_score = 1.0 / (1.0 + age_in_days)
      access_score = min(access_count / 100.0, 1.0)
      semantic_score = 0.0 for structured-only search
    
    Weight rationale:
    - semantic_score (0.50): Direct relevance to query intent (highest).
    - importance_score (0.20): Agent/human severity assignment prevents noise domination.
    - confidence (0.15): Data quality signal — low-confidence intel doesn't skew decisions.
    - recency (0.10): Newer findings more actionable; decays smoothly.
    - access (0.05): Popularity signal (lowest to avoid bias).
    """

    def __init__(self) -> None:
        """Initialize ranking engine."""
        self._logger = logging.getLogger("ghostforge.rag.retrieval.ranking")
        self._weights = {
            "semantic": rag_config.RANK_WEIGHT_SEMANTIC,
            "importance": rag_config.RANK_WEIGHT_IMPORTANCE,
            "confidence": rag_config.RANK_WEIGHT_CONFIDENCE,
            "recency": rag_config.RANK_WEIGHT_RECENCY,
            "access": rag_config.RANK_WEIGHT_ACCESS,
        }

    def rank(
        self,
        candidates: List[SearchCandidate],
        records: Dict[Any, MemoryRecord],
    ) -> List[MemoryRecord]:
        """Produce final ranked ordering.
        
        Args:
            candidates: SearchCandidates from hybrid search.
            records: Map of memory_id → MemoryRecord for hydration.
            
        Returns:
            Sorted list of MemoryRecords by final score (highest first).
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        scored_records = []

        for candidate in candidates:
            memory_id = candidate.memory_id
            
            # Hydrate candidate with full record
            record = records.get(memory_id)
            if record is None:
                self._logger.warning(
                    "Candidate not hydrated",
                    extra={"memory_id": str(memory_id)},
                )
                continue

            meta = record.metadata

            # Calculate component scores
            semantic_score = candidate.semantic_score  # 0.0-1.0 from Qdrant

            importance_score = meta.importance_score  # 0.0-1.0

            confidence_score = meta.confidence  # 0.0-1.0

            # Recency: 1.0/(1.0 + days) — newer memories score higher
            age_days = (now - meta.created_at).days
            recency_score = 1.0 / (1.0 + age_days)

            # Access: min(count / 100.0, 1.0) — normalize hit frequency
            access_score = min(meta.access_count / 100.0, 1.0)

            # Composite score using weights from config
            final_score = (
                (semantic_score * self._weights["semantic"])
                + (importance_score * self._weights["importance"])
                + (confidence_score * self._weights["confidence"])
                + (recency_score * self._weights["recency"])
                + (access_score * self._weights["access"])
            )

            # Update candidate with final score
            candidate.final_score = final_score

            scored_records.append((final_score, record))

            self._logger.debug(
                "Scored candidate",
                extra={
                    "memory_id": str(memory_id),
                    "semantic": round(semantic_score, 3),
                    "importance": round(importance_score, 3),
                    "confidence": round(confidence_score, 3),
                    "recency": round(recency_score, 3),
                    "access": round(access_score, 3),
                    "final_score": round(final_score, 3),
                },
            )

        # Sort by final score (descending)
        scored_records.sort(key=lambda x: x[0], reverse=True)

        result = [record for _, record in scored_records]

        self._logger.info(
            "Ranking complete",
            extra={
                "total": len(result),
                "top_score": round(scored_records[0][0], 3) if scored_records else 0.0,
            },
        )

        return result

    def get_weights(self) -> Dict[str, float]:
        """Get current ranking weights.
        
        Returns:
            Dict of weight name → value.
        """
        return self._weights.copy()
