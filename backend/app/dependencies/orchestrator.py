"""Orchestrator dependency providers."""

from app.agents.registry.registry import AgentRegistry
from app.dependencies.learning import get_experience_store
from app.dependencies.memory import get_memory_manager
from app.orchestrator import Orchestrator
from app.rag.retrieval.retriever import MemoryRetriever


async def get_orchestrator() -> Orchestrator:
    """Return shared Orchestrator singleton wired to the shared MemoryManager."""
    if Orchestrator._instance is None:
        registry = AgentRegistry.get_instance()
        memory_manager = await get_memory_manager()
        memory_retriever = MemoryRetriever(memory_manager)
        experience_store = await get_experience_store()
        return await Orchestrator.get_instance(
            registry,
            memory_retriever,
            memory_manager,
            experience_store=experience_store,
        )
    return Orchestrator._instance
