"""Qdrant vector storage backend for semantic search."""

import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import FieldCondition, Filter, HasIdCondition, MatchAny, MatchValue, PointStruct

from app.rag.config import rag_config
from app.rag.embeddings.models import EmbeddingMetadata
from app.rag.schemas.rag import SearchCandidate
from app.rag.vectorstore.collections import CollectionManager


class QdrantBackend:
    """Vector storage and semantic search over GhostForge MemoryRecords.
    
    Stores vectors only — full records remain in MemoryManager's backend.
    This separation enables:
    - Fast semantic search without loading full records first
    - Efficient filtering by metadata
    - Clean separation of concerns
    """

    def __init__(
        self,
        qdrant_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> None:
        """Initialize Qdrant backend."""
        self._url = qdrant_url or rag_config.QDRANT_URL
        self._api_key = api_key if api_key is not None else rag_config.QDRANT_API_KEY
        self._client = AsyncQdrantClient(url=self._url, api_key=self._api_key)
        self._collection_manager = CollectionManager(self._client)
        self._logger = logging.getLogger("ghostforge.rag.vectorstore.qdrant")

    async def store_memory_vector(
        self,
        memory_id: UUID,
        embedding: List[float],
        payload: Dict[str, Any],
    ) -> EmbeddingMetadata:
        """Store memory vector in Qdrant.
        
        Args:
            memory_id: The memory ID (becomes point ID).
            embedding: Embedding vector.
            payload: Minimal metadata (memory_type, org_id, tags, etc.).
            
        Returns:
            EmbeddingMetadata tracking record.
            
        Raises:
            ValueError: If collection not initialized or point exists.
        """
        try:
            # Ensure collection exists
            dimension = len(embedding)
            collection = rag_config.QDRANT_COLLECTION
            await self._collection_manager.ensure_collection(collection, dimension)

            # Ensure memory_id string is preserved in payload for lossless lookup
            point_payload = {**payload, "memory_id": str(memory_id)}

            # Create point
            point = PointStruct(
                id=int(memory_id.int % (2**63 - 1)),  # Convert UUID to valid Qdrant ID
                vector=embedding,
                payload=point_payload,
            )

            # Upsert (insert or update)
            await self._client.upsert(
                collection_name=collection,
                points=[point],
            )

            # Create metadata record
            metadata = EmbeddingMetadata(
                memory_id=memory_id,
                model_name=rag_config.EMBEDDING_MODEL,
                dimension=dimension,
            )

            self._logger.info(
                "Memory vector stored",
                extra={
                    "memory_id": str(memory_id),
                    "dimension": dimension,
                    "embedding_id": metadata.embedding_id,
                },
            )

            return metadata

        except Exception as e:
            self._logger.error(
                "Failed to store memory vector",
                extra={"memory_id": str(memory_id), "error": str(e)},
            )
            raise

    async def retrieve_vector(self, memory_id: UUID) -> Optional[List[float]]:
        """Retrieve vector for a memory.
        
        Args:
            memory_id: The memory ID.
            
        Returns:
            Embedding vector or None if not found.
        """
        try:
            collection = rag_config.QDRANT_COLLECTION
            point_id = int(memory_id.int % (2**63 - 1))

            point = await self._client.retrieve(
                collection_name=collection,
                ids=[point_id],
            )

            if point and len(point) > 0:
                return point[0].vector
            return None

        except Exception as e:
            self._logger.error(
                "Failed to retrieve vector",
                extra={"memory_id": str(memory_id), "error": str(e)},
            )
            return None

    async def semantic_search(
        self,
        query_embedding: List[float],
        limit: int,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[SearchCandidate]:
        """Semantic search in Qdrant.
        
        Args:
            query_embedding: Query vector.
            limit: Max results to return.
            filters: Optional Qdrant filters for pre-filtering.
            
        Returns:
            List of SearchCandidate objects with memory_ids and scores.
        """
        try:
            collection = rag_config.QDRANT_COLLECTION

            # Build Qdrant filter from metadata filters if provided
            qdrant_filter = None
            if filters:
                must_conditions = []
                if filters.get("organization_id") is not None:
                    must_conditions.append(
                        FieldCondition(
                            key="organization_id",
                            match=MatchValue(value=str(filters["organization_id"])),
                        )
                    )
                if filters.get("memory_types"):
                    type_vals = [
                        t.value if hasattr(t, "value") else str(t)
                        for t in filters["memory_types"]
                    ]
                    must_conditions.append(
                        FieldCondition(
                            key="memory_type",
                            match=MatchAny(any=type_vals),
                        )
                    )
                if filters.get("tags"):
                    for tag in filters["tags"]:
                        must_conditions.append(
                            FieldCondition(
                                key="tags",
                                match=MatchValue(value=str(tag)),
                            )
                        )
                if must_conditions:
                    qdrant_filter = Filter(must=must_conditions)

            # Search
            search_results = await self._client.search(
                collection_name=collection,
                query_vector=query_embedding,
                query_filter=qdrant_filter,
                limit=limit,
                with_payload=True,
            )

            # Convert to SearchCandidates (recover full UUID from payload)
            candidates = []
            for result in search_results:
                raw_mid = (result.payload or {}).get("memory_id") if isinstance(result.payload, dict) else None
                try:
                    memory_id = UUID(str(raw_mid)) if raw_mid else UUID(int=int(result.id))
                except (ValueError, TypeError):
                    memory_id = UUID(int=int(result.id))

                candidate = SearchCandidate(
                    memory_id=memory_id,
                    semantic_score=max(0.0, min(1.0, float(result.score))),
                    source="semantic",
                )
                candidates.append(candidate)

            self._logger.debug(
                "Semantic search completed",
                extra={"query_dim": len(query_embedding), "results": len(candidates)},
            )

            return candidates

        except Exception as e:
            self._logger.error(
                "Semantic search failed",
                extra={"error": str(e)},
            )
            return []

    async def delete_vector(self, memory_id: UUID) -> None:
        """Delete vector for a memory.
        
        Args:
            memory_id: The memory ID.
        """
        try:
            collection = rag_config.QDRANT_COLLECTION
            point_id = int(memory_id.int % (2**63 - 1))

            await self._client.delete(
                collection_name=collection,
                points_selector=HasIdCondition(has_id=[point_id]),
            )

            self._logger.info(
                "Memory vector deleted",
                extra={"memory_id": str(memory_id)},
            )

        except Exception as e:
            self._logger.error(
                "Failed to delete vector",
                extra={"memory_id": str(memory_id), "error": str(e)},
            )

    async def health_check(self) -> Dict[str, bool]:
        """Check Qdrant backend health.
        
        Returns:
            Health status dict.
        """
        try:
            # Check server connectivity
            await self._client.get_collections()

            # Check collection if it exists
            collection = rag_config.QDRANT_COLLECTION
            stats = await self._collection_manager.get_collection_stats(collection)

            return {
                "healthy": stats.get("healthy", False),
                "server": self._url,
                "collection": collection,
                "points_count": stats.get("points_count", 0),
            }

        except Exception as e:
            return {
                "healthy": False,
                "server": self._url,
                "error": str(e),
            }
