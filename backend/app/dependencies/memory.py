"""Memory Manager dependency provider."""

from app.core.config import settings
from app.memory.manager.manager import MemoryManager
from app.memory.storage.backend import InMemoryBackend
from app.memory.storage.postgresql_backend import PostgreSQLBackend


_memory_manager = None


async def get_memory_manager() -> MemoryManager:
    """Return singleton MemoryManager instance — in-memory or PostgreSQL.

    Backend selected via MEMORY_BACKEND env var.
    Defaults to in-memory (dev/test).
    """
    global _memory_manager

    if _memory_manager is None:
        if settings.MEMORY_BACKEND == "postgresql":
            backend = PostgreSQLBackend()
        else:
            backend = InMemoryBackend()
        _memory_manager = MemoryManager(backend=backend)

    return _memory_manager
