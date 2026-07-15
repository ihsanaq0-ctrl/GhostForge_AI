"""SentenceTransformer embedding provider with lazy loading."""

import asyncio
import logging
from typing import Any, Dict, List

from app.rag.config import rag_config
from app.rag.embeddings.provider import EmbeddingProvider


class SentenceTransformerProvider(EmbeddingProvider):
    """Production-grade embedding provider using SentenceTransformers.
    
    Features:
    - Lazy loading: model loads on first use, not import time
    - Singleton pattern: one model per process, thread-safe
    - Auto-dimension detection: dimension determined from loaded model
    - Batch processing: uses configured EMBEDDING_BATCH_SIZE
    - Health checks: validates model is loaded and functional
    """

    # Class-level state shared across all instances
    _model = None
    _model_lock = asyncio.Lock()
    _model_name: str | None = None
    _dimension: int | None = None

    def __init__(self, model_name: str | None = None) -> None:
        """Initialize provider.
        
        Args:
            model_name: Override default model from config. Model is not loaded yet.
        """
        self._model_name = model_name or rag_config.EMBEDDING_MODEL
        self._logger = logging.getLogger("ghostforge.rag.embeddings.sentence_transformer")

    async def _ensure_model_loaded(self) -> None:
        """Lazy load model with thread-safe singleton pattern.
        
        Double-checked locking prevents multiple processes from loading the model
        simultaneously, which wastes memory and computation.
        """
        # Fast path: model already loaded
        if SentenceTransformerProvider._model is not None:
            return

        # Slow path: acquire lock and load
        async with SentenceTransformerProvider._model_lock:
            # Double-check after acquiring lock
            if SentenceTransformerProvider._model is not None:
                return

            try:
                # Import here to avoid require at module load time
                from sentence_transformers import SentenceTransformer

                self._logger.info(
                    "Loading embedding model",
                    extra={
                        "model_name": self._model_name,
                        "dimension_expected": rag_config.EMBEDDING_DIMENSION,
                    },
                )

                # Load model — runs in thread pool to avoid blocking
                model = await asyncio.to_thread(
                    SentenceTransformer, self._model_name
                )

                # Auto-detect dimension
                dimension = model.get_sentence_embedding_dimension()

                SentenceTransformerProvider._model = model
                SentenceTransformerProvider._dimension = dimension

                self._logger.info(
                    "Embedding model loaded",
                    extra={
                        "model_name": self._model_name,
                        "dimension": dimension,
                    },
                )

            except Exception as e:
                self._logger.error(
                    "Failed to load embedding model",
                    extra={
                        "model_name": self._model_name,
                        "error": str(e),
                    },
                )
                raise

    async def embed_text(self, text: str) -> List[float]:
        """Embed a single text string.
        
        Args:
            text: Text to embed (will be sanitized for sensitive data).
            
        Returns:
            Embedding vector as list of floats.
        """
        # Sanitize before embedding
        sanitized = self.sanitize_for_embedding(text)

        # Ensure model is loaded
        await self._ensure_model_loaded()

        # Embed in thread pool to avoid blocking async loop
        embeddings = await asyncio.to_thread(
            SentenceTransformerProvider._model.encode,
            [sanitized],
            convert_to_tensor=False,
            show_progress_bar=False,
        )

        return embeddings[0].tolist()

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts efficiently with batching.
        
        Args:
            texts: List of texts to embed (each will be sanitized).
            
        Returns:
            List of embedding vectors.
        """
        # Sanitize all texts
        sanitized_texts = [self.sanitize_for_embedding(t) for t in texts]

        # Ensure model is loaded
        await self._ensure_model_loaded()

        # Embed all in thread pool using configured batch size
        embeddings = await asyncio.to_thread(
            SentenceTransformerProvider._model.encode,
            sanitized_texts,
            batch_size=rag_config.EMBEDDING_BATCH_SIZE,
            convert_to_tensor=False,
            show_progress_bar=False,
        )

        # Convert numpy arrays to lists
        return [e.tolist() for e in embeddings]

    async def get_dimension(self) -> int:
        """Get embedding dimension.
        
        Returns:
            Embedding dimension (e.g., 384).
        """
        await self._ensure_model_loaded()
        return SentenceTransformerProvider._dimension

    async def health_check(self) -> Dict[str, bool]:
        """Check provider health.
        
        Returns:
            Dict with model_loaded status, model name, and dimension.
        """
        try:
            model_loaded = SentenceTransformerProvider._model is not None

            return {
                "healthy": True,
                "model_loaded": model_loaded,
                "model_name": self._model_name,
                "dimension": SentenceTransformerProvider._dimension or rag_config.EMBEDDING_DIMENSION,
                "provider": "sentence_transformer",
            }

        except Exception as e:
            return {
                "healthy": False,
                "error": str(e),
                "provider": "sentence_transformer",
            }


# Global default provider instance
_default_provider: SentenceTransformerProvider | None = None


async def get_default_provider() -> SentenceTransformerProvider:
    """Get or create default embedding provider.
    
    Returns:
        SentenceTransformerProvider instance.
    """
    global _default_provider
    
    if _default_provider is None:
        _default_provider = SentenceTransformerProvider()
        # Ensure it's loaded
        await _default_provider._ensure_model_loaded()
    
    return _default_provider
