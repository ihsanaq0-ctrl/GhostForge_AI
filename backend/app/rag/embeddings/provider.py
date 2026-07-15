"""Abstract embedding provider interface with swappable implementations."""

import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from app.rag.config import rag_config


class EmbeddingProvider(ABC):
    """Swappable embedding backend interface.
    
    Current default: SentenceTransformerProvider (BAAI/bge-small-en-v1.5)
    
    Future providers (swap without architecture changes):
      - SentenceTransformerProvider (bge-large, e5-large, etc.)
      - OpenAIEmbeddingProvider
      - AzureOpenAIEmbeddingProvider
      - VoyageAIEmbeddingProvider
      - LocalEmbeddingProvider (custom on-prem model)
    """

    @abstractmethod
    async def embed_text(self, text: str) -> List[float]:
        """Embed a single text string.
        
        Args:
            text: The text to embed. Will be sanitized for sensitive data.
            
        Returns:
            List of floats representing the embedding vector.
            
        Raises:
            ValueError: If sanitization fails or embedding fails.
        """
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Embed multiple texts efficiently.
        
        Args:
            texts: List of texts to embed. Each will be sanitized.
            
        Returns:
            List of embedding vectors, one per input text.
            
        Raises:
            ValueError: If sanitization or embedding fails.
        """
        pass

    @abstractmethod
    async def get_dimension(self) -> int:
        """Get the embedding dimension (e.g., 384 for BGE-small)."""
        pass

    @abstractmethod
    async def health_check(self) -> Dict[str, bool]:
        """Check provider health.
        
        Returns:
            Dict with health status and diagnostics.
        """
        pass

    @staticmethod
    def sanitize_for_embedding(text: str) -> str:
        """Scan text for sensitive patterns and redact them.
        
        Prevents passwords, tokens, API keys, and credentials from being
        embedded into vectors, which could be exposed via vector search.
        
        Args:
            text: The text to sanitize.
            
        Returns:
            Sanitized text with sensitive values replaced with [REDACTED].
        """
        sanitized = text
        
        for pattern in rag_config.SENSITIVE_FIELD_PATTERNS:
            # Case-insensitive pattern matching
            # Match pattern followed by = or : or whitespace + value
            regex = rf"{pattern}\s*[=:]\s*['\"]?([^'\":\s]+)['\"]?"
            matches = re.finditer(regex, sanitized, re.IGNORECASE)
            
            for match in matches:
                sanitized = sanitized.replace(match.group(0), f"{pattern}=[REDACTED]")
        
        return sanitized

    async def embed_with_sanitization(self, text: str) -> List[float]:
        """Embed text after sanitizing sensitive data.
        
        This is the method that should be called internally by subclasses
        to ensure sensitive data is never embedded.
        """
        sanitized = self.sanitize_for_embedding(text)
        return await self.embed_text(sanitized)
