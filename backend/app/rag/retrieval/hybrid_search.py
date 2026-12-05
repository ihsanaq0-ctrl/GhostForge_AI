"""Hybrid search combining semantic and structured search."""

import asyncio
import logging
from typing import Any, Dict, List

from app.memory.base.models import MemoryRecord, MemorySearchQuery
from app.memory.base.types import SearchStrategy
from app.memory.manager.manager import MemoryManager
from app.rag.schemas.rag import RetrievalRequest, SearchCandidate
from app.rag.vectorstore.qdrant_backend import QdrantBackend


class HybridSearchEngine:
    """Merges Qdrant semantic results with MemoryManager structured results.
    
    Deduplicates by memory_id, then passes to RAGRankingEngine for final ranking.
    
    Search strategy routing:
    - SEMANTIC: Qdrant only — embed query → vector search → hydrate
    - KEYWORD: MemoryManager structured only — tag/type/scope filters
    - HYBRID: Both in parallel → deduplicate by memory_id → merge
    - STRUCTURED: MemoryManager only (unchanged from Step 3)
    """

    def __init__(
        self,
        memory_manager: MemoryManager,
        qdrant_backend: QdrantBackend,
    ) -> None:
        """Initialize hybrid search engine.
        
        Args:
            memory_manager: MemoryManager for structured search.
            qdrant_backend: QdrantBackend for semantic search.
        """
        self._memory_manager = memory_manager
        self._qdrant_backend = qdrant_backend
        self._logger = logging.getLogger("ghostforge.rag.retrieval.hybrid_search")

    async def search(
        self,
        request: RetrievalRequest,
        query_embedding: List[float],
    ) -> tuple[List[SearchCandidate], Dict[str, MemoryRecord]]:
        """Execute hybrid search.
        
        Args:
            request: Retrieval request with strategy and filters.
            query_embedding: Embedded query vector.
            
        Returns:
            Tuple of (SearchCandidates, hydrated MemoryRecords dict).
        """
        if request.strategy == SearchStrategy.SEMANTIC:
            return await self._semantic_search(request, query_embedding)

        elif request.strategy == SearchStrategy.KEYWORD:
            return await self._structured_search(request)

        elif request.strategy == SearchStrategy.HYBRID:
            return await self._hybrid_search(request, query_embedding)

        elif request.strategy == SearchStrategy.STRUCTURED:
            return await self._structured_search(request)

        else:
            raise ValueError(f"Unknown search strategy: {request.strategy}")

    async def _semantic_search(
        self,
        request: RetrievalRequest,
        query_embedding: List[float],
    ) -> tuple[List[SearchCandidate], Dict[str, MemoryRecord]]:
        """Semantic search via Qdrant."""
        self._logger.debug("Starting semantic search")

        # Search Qdrant with tenant/metadata filters
        filters: Dict[str, Any] = {}
        if request.organization_id is not None:
            filters["organization_id"] = request.organization_id
        if request.memory_types:
            filters["memory_types"] = request.memory_types
        if request.tags:
            filters["tags"] = request.tags

        candidates = await self._qdrant_backend.semantic_search(
            query_embedding=query_embedding,
            limit=request.limit,
            filters=filters or None,
        )

        # Hydrate records with tenant check
        records = {}
        for candidate in candidates:
            record = await self._memory_manager.retrieve_memory(candidate.memory_id)
            if record:
                if (
                    request.organization_id is not None
                    and str(record.metadata.organization_id) != str(request.organization_id)
                ):
                    continue
                records[candidate.memory_id] = record

        self._logger.debug(
            "Semantic search complete",
            extra={"candidates": len(candidates), "hydrated": len(records)},
        )

        return candidates, records

    async def _structured_search(
        self,
        request: RetrievalRequest,
    ) -> tuple[List[SearchCandidate], Dict[str, MemoryRecord]]:
        """Structured search via MemoryManager."""
        self._logger.debug("Starting structured search")

        # Convert request to MemorySearchQuery
        query = MemorySearchQuery(
            query_text=request.query_text,
            strategy=SearchStrategy.STRUCTURED,
            memory_types=request.memory_types,
            organization_id=request.organization_id,
            tags=request.tags,
            min_confidence=request.min_confidence,
            min_importance=request.min_importance,
            limit=request.limit,
        )

        # Search
        result = await self._memory_manager.search_memory(query)

        # Convert to SearchCandidates with zero semantic score
        candidates = [
            SearchCandidate(
                memory_id=record.metadata.memory_id,
                semantic_score=0.0,  # No semantic component
                source="structured",
            )
            for record in result.records
        ]

        # Build records dict
        records = {record.metadata.memory_id: record for record in result.records}

        self._logger.debug(
            "Structured search complete",
            extra={"candidates": len(candidates)},
        )

        return candidates, records

    async def _hybrid_search(
        self,
        request: RetrievalRequest,
        query_embedding: List[float],
    ) -> tuple[List[SearchCandidate], Dict[str, MemoryRecord]]:
        """Hybrid search combining semantic and structured.
        
        Runs both searches in parallel, then deduplicates and merges.
        """
        self._logger.debug("Starting hybrid search")

        # Run both searches in parallel
        semantic_task = asyncio.create_task(
            self._semantic_search(request, query_embedding)
        )
        structured_task = asyncio.create_task(
            self._structured_search(request)
        )

        semantic_candidates, semantic_records = await semantic_task
        structured_candidates, structured_records = await structured_task

        # Merge records dicts
        all_records = {**semantic_records, **structured_records}

        # Deduplicate candidates by memory_id, merging scores
        seen: Dict[str, SearchCandidate] = {}

        for candidate in semantic_candidates:
            mid_str = str(candidate.memory_id)
            if mid_str not in seen:
                seen[mid_str] = candidate
            else:
                # Merge: keep highest semantic score
                seen[mid_str].semantic_score = max(
                    seen[mid_str].semantic_score, candidate.semantic_score
                )

        for candidate in structured_candidates:
            mid_str = str(candidate.memory_id)
            if mid_str not in seen:
                seen[mid_str] = candidate
            else:
                # Mark as hybrid
                if seen[mid_str].source != "hybrid":
                    seen[mid_str].source = "hybrid"

        merged_candidates = list(seen.values())

        self._logger.debug(
            "Hybrid search complete",
            extra={
                "semantic": len(semantic_candidates),
                "structured": len(structured_candidates),
                "merged": len(merged_candidates),
                "hydrated": len(all_records),
            },
        )

        return merged_candidates, all_records
