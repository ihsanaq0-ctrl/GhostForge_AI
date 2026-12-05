"""Qdrant collection lifecycle management."""

import logging
from typing import Any, Dict

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

from app.rag.config import rag_config


class CollectionManager:
    """Manages Qdrant collection lifecycle for GhostForge memories.
    
    Responsibilities:
    - Create collections with proper schema
    - Verify collections exist and have correct dimension
    - Get collection statistics
    - Safe initialization with idempotency
    """

    def __init__(self, client: AsyncQdrantClient) -> None:
        """Initialize manager.
        
        Args:
            client: Async Qdrant client.
        """
        self._client = client
        self._logger = logging.getLogger("ghostforge.rag.vectorstore.collections")

    async def create_collection(self, name: str, dimension: int) -> None:
        """Create a new collection.
        
        Args:
            name: Collection name.
            dimension: Vector dimension (e.g., 384).
            
        Raises:
            ValueError: If collection already exists with different dimension.
        """
        # Check if exists first
        if await self.collection_exists(name):
            existing_dim = await self._get_collection_dimension(name)
            if existing_dim != dimension:
                raise ValueError(
                    f"Collection {name} exists with dimension {existing_dim}, "
                    f"cannot create with dimension {dimension}"
                )
            self._logger.info(f"Collection {name} already exists", extra={"dimension": dimension})
            return

        # Create new collection
        try:
            await self._client.create_collection(
                collection_name=name,
                vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            )
            self._logger.info(
                "Collection created",
                extra={"collection": name, "dimension": dimension},
            )
        except Exception as e:
            self._logger.error(
                "Failed to create collection",
                extra={"collection": name, "error": str(e)},
            )
            raise

    async def collection_exists(self, name: str) -> bool:
        """Check if collection exists.
        
        Args:
            name: Collection name.
            
        Returns:
            True if collection exists, False otherwise.
        """
        try:
            await self._client.get_collection(name)
            return True
        except Exception:
            return False

    async def verify_collection(self, name: str, expected_dimension: int) -> bool:
        """Verify collection exists and has expected dimension.
        
        Args:
            name: Collection name.
            expected_dimension: Expected vector dimension.
            
        Returns:
            True if collection exists and dimension matches.
            
        Raises:
            ValueError: If dimension mismatch.
        """
        if not await self.collection_exists(name):
            return False

        actual_dim = await self._get_collection_dimension(name)
        if actual_dim != expected_dimension:
            raise ValueError(
                f"Collection {name} dimension mismatch: "
                f"expected {expected_dimension}, got {actual_dim}"
            )

        return True

    async def ensure_collection(self, name: str, dimension: int) -> None:
        """Create collection if not exists, verify dimension if exists.
        
        Args:
            name: Collection name.
            dimension: Expected vector dimension.
            
        Raises:
            ValueError: If collection exists with different dimension.
        """
        exists = await self.collection_exists(name)
        
        if exists:
            await self.verify_collection(name, dimension)
        else:
            await self.create_collection(name, dimension)

    async def get_collection_stats(self, name: str) -> Dict[str, Any]:
        """Get collection statistics.
        
        Args:
            name: Collection name.
            
        Returns:
            Dict with collection stats (point count, vector size, etc.).
        """
        try:
            collection_info = await self._client.get_collection(name)
            return {
                "collection": name,
                "points_count": getattr(collection_info, "points_count", 0),
                "vectors_count": getattr(collection_info, "vectors_count", None),
                "indexed_vectors_count": getattr(collection_info, "indexed_vectors_count", 0),
                "segment_count": getattr(collection_info, "segments_count", 0) or 0,
                "healthy": True,
            }
        except Exception as e:
            self._logger.error(
                "Failed to get collection stats",
                extra={"collection": name, "error": str(e)},
            )
            return {"collection": name, "healthy": False, "error": str(e)}

    async def _get_collection_dimension(self, name: str) -> int:
        """Get collection vector dimension.
        
        Args:
            name: Collection name.
            
        Returns:
            Vector dimension.
            
        Raises:
            ValueError: If collection not found or has no vectors.
        """
        collection_info = await self._client.get_collection(name)
        
        # Vector size is stored in config
        if hasattr(collection_info.config.params, "vectors") and collection_info.config.params.vectors:
            vectors_config = collection_info.config.params.vectors
            if hasattr(vectors_config, "size"):
                return vectors_config.size
        
        raise ValueError(f"Could not determine dimension for collection {name}")
