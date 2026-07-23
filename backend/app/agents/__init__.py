"""GhostForge AI Agent Registry and Base Agent system.

This module provides the foundational infrastructure for all AI agents in GhostForge:

- **Base Module**: Abstract BaseAgent class, enums, and data models
- **Registry Module**: AgentRegistry singleton for lifecycle management

All concrete agents (Red Team, Blue Team, etc.) inherit from BaseAgent
and register themselves with AgentRegistry at startup.

Example:
    >>> from app.agents.registry import AgentRegistry
    >>> from my_agent import MyCustomAgent
    >>>
    >>> registry = AgentRegistry.get_instance()
    >>> agent = MyCustomAgent(metadata)
    >>> await registry.register_agent(agent)
    >>> available = await registry.find_agents_by_capability(AgentCapability.RECON)
"""

from app.agents.base import (
    AgentCapability,
    AgentExecutionContext,
    AgentExecutionResult,
    AgentHealthReport,
    AgentMetadata,
    AgentRuntimeState,
    AgentStatus,
    AgentType,
    BaseAgent,
    ExecutionStatus,
)
from app.agents.registry import (
    AgentAlreadyRegisteredError,
    AgentNotFoundError,
    AgentRegistry,
    AgentRegistryError,
)

__all__ = [
    # Base classes and types
    "BaseAgent",
    "AgentType",
    "AgentCapability",
    "AgentStatus",
    "ExecutionStatus",
    # Data models
    "AgentMetadata",
    "AgentRuntimeState",
    "AgentExecutionContext",
    "AgentExecutionResult",
    "AgentHealthReport",
    # Registry
    "AgentRegistry",
    "AgentRegistryError",
    "AgentNotFoundError",
    "AgentAlreadyRegisteredError",
    # Specialized agents
    "SOCAgent",
    "DFIRAgent",
    "ReconAgent",
    "ThreatHunterAgent",
]
