"""Orchestrator dependency providers."""

from app.agents.registry.registry import AgentRegistry
from app.memory.manager.manager import MemoryManager
from app.memory.storage.backend import InMemoryBackend
from app.orchestrator import Orchestrator
from app.rag.retrieval.retriever import MemoryRetriever
from app.services.learning import InMemoryExperienceStore


_orchestrator = None


async def get_orchestrator() -> Orchestrator:
    """
    Return singleton orchestrator instance with outcome learning support.
    """

    global _orchestrator

    if _orchestrator is None:
        registry = AgentRegistry.get_instance()

        memory_manager = MemoryManager(
            InMemoryBackend()
        )

        memory_retriever = MemoryRetriever(
            memory_manager
        )

        from app.dependencies.learning import get_experience_store
        experience_store = await get_experience_store()

        _orchestrator = Orchestrator(
            registry,
            memory_retriever,
            memory_manager,
            experience_store=experience_store,
        )

    return _orchestrator
