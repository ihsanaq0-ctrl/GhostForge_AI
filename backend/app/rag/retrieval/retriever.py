"""Primary retrieval interface for GhostForge AI agents."""

import logging
from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from app.memory.base.models import MemoryRecord
from app.memory.base.types import MemoryType
from app.memory.manager.manager import MemoryManager
from app.rag.config import rag_config
from app.rag.embeddings.sentence_transformer import get_default_provider
from app.rag.retrieval.hybrid_search import HybridSearchEngine
from app.rag.retrieval.ranking import RAGRankingEngine
from app.rag.schemas.rag import RetrievalRequest, RetrievalResult
from app.rag.vectorstore.qdrant_backend import QdrantBackend


class MemoryRetriever:
    """Primary retrieval interface for GhostForge AI agents.
    
    Single entry point for all memory retrieval. Agents and Orchestrator call this
    class only — never QdrantBackend or HybridSearchEngine directly.
    
    Flow:
      query_text
        ↓ EmbeddingProvider.embed_text()
        ↓ HybridSearchEngine.search()
            ├─ QdrantBackend.semantic_search()   → List[SearchCandidate]
            └─ MemoryManager.search_memory()     → List[MemoryRecord]
        ↓ RAGRankingEngine.rank()           → final ordered List[MemoryRecord]
        → RetrievalResult
    """

    def __init__(
        self,
        memory_manager: MemoryManager,
        qdrant_backend: Optional[QdrantBackend] = None,
    ) -> None:
        """Initialize retriever.
        
        Args:
            memory_manager: MemoryManager for structured search and hydration.
            qdrant_backend: QdrantBackend for semantic search. If None, creates default.
        """
        self._memory_manager = memory_manager
        self._qdrant_backend = qdrant_backend or QdrantBackend()
        self._hybrid_engine = HybridSearchEngine(memory_manager, self._qdrant_backend)
        self._ranking_engine = RAGRankingEngine()
        self._logger = logging.getLogger("ghostforge.rag.retrieval.retriever")

    async def retrieve_relevant_memories(
        self,
        query_text: str,
        limit: int = 10,
        organization_id: Optional[str] = None,
        memory_types: Optional[List[MemoryType]] = None,
        tags: Optional[List[str]] = None,
        min_confidence: float = 0.0,
        min_importance: float = 0.0,
        requesting_agent_id: Optional[UUID] = None,
        decision_id: Optional[str] = None,
    ) -> RetrievalResult:
        """Retrieve memories relevant to a query.
        
        Main retrieval method — combines semantic and structured search,
        deduplicates, ranks, and returns ordered results.
        
        Args:
            query_text: Natural language search query.
            limit: Max results (1-100).
            organization_id: Tenant scope.
            memory_types: Filter by memory type.
            tags: Filter by tags (AND logic).
            min_confidence: Minimum confidence threshold.
            min_importance: Minimum importance threshold.
            requesting_agent_id: For audit logging.
            decision_id: For audit linkage.
            
        Returns:
            RetrievalResult with ranked MemoryRecords.
            
        Raises:
            ValueError: If query is empty or limit is invalid.
        """
        start_time = datetime.now(timezone.utc)

        if not query_text or not query_text.strip():
            raise ValueError("Query text cannot be empty")

        limit = max(1, min(limit, rag_config.QDRANT_TOP_K_MAX))

        # Build retrieval request
        request = RetrievalRequest(
            query_text=query_text,
            limit=limit,
            organization_id=organization_id,
            memory_types=memory_types,
            tags=tags,
            min_confidence=min_confidence,
            min_importance=min_importance,
            requesting_agent_id=requesting_agent_id,
            decision_id=decision_id,
        )

        try:
            # Step 1: Embed query
            self._logger.debug("Embedding query", extra={"query": query_text[:100]})
            embedding_provider = await get_default_provider()
            query_embedding = await embedding_provider.embed_text(query_text)
            embedding_model = rag_config.EMBEDDING_MODEL

            # Step 2: Hybrid search
            self._logger.debug(
                "Starting hybrid search",
                extra={"strategy": request.strategy.value},
            )
            candidates, records_dict = await self._hybrid_engine.search(request, query_embedding)

            candidate_count_before_ranking = len(candidates)

            # Step 3: Rank
            self._logger.debug(
                "Ranking candidates",
                extra={"count": candidate_count_before_ranking},
            )
            ranked_records = self._ranking_engine.rank(candidates, records_dict)

            # Step 4: Return result
            elapsed_ms = (datetime.now(timezone.utc) - start_time).total_seconds() * 1000

            result = RetrievalResult(
                query=request,
                records=ranked_records,
                total=len(ranked_records),
                retrieval_time_ms=elapsed_ms,
                strategy_used=request.strategy,
                embedding_model_used=embedding_model,
                candidate_count_before_ranking=candidate_count_before_ranking,
            )

            self._logger.info(
                "Memory retrieval completed",
                extra={
                    "query": query_text[:100],
                    "strategy": request.strategy.value,
                    "results": len(ranked_records),
                    "time_ms": round(elapsed_ms, 2),
                    "decision_id": decision_id,
                    "requesting_agent_id": str(requesting_agent_id) if requesting_agent_id else None,
                },
            )

            return result

        except Exception as e:
            self._logger.error(
                "Retrieval failed",
                extra={
                    "query": query_text[:100],
                    "error": str(e),
                    "decision_id": decision_id,
                },
            )
            raise

    async def retrieve_for_decision(
        self,
        query_text: str,
        decision_id: str,
        organization_id: Optional[str] = None,
        limit: int = 10,
    ) -> RetrievalResult:
        """Retrieve context before an agent makes a decision.
        
        Convenience wrapper that links retrieval to a decision_id for audit trail.
        This is how the Orchestrator (Step 5) will call this layer.
        
        Args:
            query_text: Natural language query about the decision context.
            decision_id: The decision this retrieval supports.
            organization_id: Tenant scope.
            limit: Max results.
            
        Returns:
            RetrievalResult with context memories.
        """
        self._logger.info(
            "Retrieving decision context",
            extra={"decision_id": decision_id, "query": query_text[:100]},
        )

        return await self.retrieve_relevant_memories(
            query_text=query_text,
            limit=limit,
            organization_id=organization_id,
            decision_id=decision_id,
        )

    async def health_check(self) -> dict:
        """Check retrieval system health.
        
        Returns:
            Health status dict.
        """
        try:
            # Check embedding provider
            embedding_provider = await get_default_provider()
            embedding_health = await embedding_provider.health_check()

            # Check Qdrant backend
            qdrant_health = await self._qdrant_backend.health_check()

            # Check memory manager (via health_check if available)
            manager_health = await self._memory_manager.get_stats()

            return {
                "healthy": True,
                "retrieval_system": "operational",
                "embedding": embedding_health,
                "vectorstore": qdrant_health,
                "memory_manager": {
                    "ranking_weights": manager_health.get("ranking_weights", {}),
                },
            }

        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
            }
