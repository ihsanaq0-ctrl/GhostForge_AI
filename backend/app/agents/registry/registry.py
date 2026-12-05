"""Agent Registry system for managing lifecycle of all GhostForge AI agents."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentStatus


# ====== Custom Exceptions ======


class AgentRegistryError(Exception):
    """Base exception for agent registry errors."""

    pass


class AgentNotFoundError(AgentRegistryError):
    """Agent not found in registry."""

    pass


class AgentAlreadyRegisteredError(AgentRegistryError):
    """Agent already registered with this ID."""

    pass


# ====== AgentRegistry Singleton ======


class AgentRegistry:
    """Thread-safe singleton registry for all GhostForge AI agents.

    Manages agent lifecycle:
    - Registration and initialization
    - Health monitoring via heartbeat loop
    - Task routing and capability-based lookup
    - Graceful shutdown

    All mutations are protected by asyncio.Lock to ensure thread-safety.
    """

    HEARTBEAT_INTERVAL: int = 30

    _instance: Optional["AgentRegistry"] = None
    _lock: asyncio.Lock = asyncio.Lock()

    def __init__(self) -> None:
        """Initialize registry."""
        self._agents: Dict[UUID, BaseAgent] = {}
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._running = False
        self._logger = logging.getLogger("ghostforge.agents.registry")

    @classmethod
    def get_instance(cls) -> "AgentRegistry":
        """Get registry singleton instance (double-checked locking).

        Returns:
            AgentRegistry singleton
        """
        if cls._instance is None:
            # Note: synchronous lock because get_instance is called from both
            # sync and async contexts (e.g. dependency injection)
            import threading
            if not hasattr(cls, "_instance_lock"):
                cls._instance_lock = threading.Lock()
            with cls._instance_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ====== Lifecycle Methods ======

    async def start(self) -> None:
        """Start registry and launch heartbeat loop.

        Call during FastAPI lifespan startup.
        """
        async with self._lock:
            if self._running:
                self._logger.warning("Registry already started")
                return

            self._running = True
            self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
            self._logger.info("Agent registry started with heartbeat loop")

    async def stop(self) -> None:
        """Stop registry and gracefully shutdown all agents.

        Call during FastAPI lifespan shutdown.
        """
        async with self._lock:
            if not self._running:
                self._logger.warning("Registry not running")
                return

            self._running = False

            if self._heartbeat_task:
                self._heartbeat_task.cancel()
                try:
                    await self._heartbeat_task
                except asyncio.CancelledError:
                    pass

            for agent in list(self._agents.values()):
                try:
                    await agent.shutdown()
                except Exception as e:
                    self._logger.error(
                        "Error shutting down agent",
                        extra={"agent_id": str(agent.agent_id), "error": str(e)},
                    )

            self._agents.clear()
            self._logger.info("Agent registry stopped")

    # ====== Agent Registration ======

    async def register_agent(self, agent: BaseAgent) -> None:
        """Register a new agent in the registry.

        Calls agent.initialize() and sets status to IDLE.
        Raises if initialization fails.

        Args:
            agent: Agent instance to register

        Raises:
            AgentAlreadyRegisteredError: If agent ID already registered
            AgentRegistryError: If initialization fails
        """
        agent_id = agent.agent_id
        agent_name = agent.metadata.name

        # Double-checked locking: check before lock
        if agent_id in self._agents:
            raise AgentAlreadyRegisteredError(f"Agent {agent_name} already registered")

        async with self._lock:
            # Double-checked locking: check again after lock
            if agent_id in self._agents:
                raise AgentAlreadyRegisteredError(f"Agent {agent_name} already registered")

            try:
                self._logger.info(
                    "Initializing agent",
                    extra={"agent_id": str(agent_id), "agent_name": agent_name},
                )
                await agent.initialize()

                # Update runtime state
                agent.runtime.status = AgentStatus.IDLE
                agent.runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)

                # Add to registry
                self._agents[agent_id] = agent

                self._logger.info(
                    "Agent registered successfully",
                    extra={
                        "agent_id": str(agent_id),
                        "agent_name": agent_name,
                        "type": agent.metadata.agent_type.value,
                        "capabilities": [c.value for c in agent.metadata.capabilities],
                    },
                )
            except Exception as e:
                self._logger.error(
                    "Agent initialization failed",
                    extra={"agent_id": str(agent_id), "agent_name": agent_name, "error": str(e)},
                )
                raise AgentRegistryError(f"Failed to initialize agent {agent_name}: {str(e)}")

    async def unregister_agent(self, agent_id: UUID) -> None:
        """Unregister an agent from the registry.

        Args:
            agent_id: ID of agent to unregister

        Raises:
            AgentNotFoundError: If agent not found
        """
        async with self._lock:
            if agent_id not in self._agents:
                raise AgentNotFoundError(f"Agent {agent_id} not found")

            agent = self._agents.pop(agent_id)
            try:
                await agent.shutdown()
            except Exception as e:
                self._logger.error(
                    "Error shutting down agent",
                    extra={"agent_id": str(agent_id), "error": str(e)},
                )

            self._logger.info(
                "Agent unregistered",
                extra={"agent_id": str(agent_id), "agent_name": agent.metadata.name},
            )

    # ====== Agent Queries ======

    async def get_agent(self, agent_id: UUID) -> BaseAgent:
        """Get agent by ID.

        Args:
            agent_id: Agent ID to retrieve

        Returns:
            BaseAgent instance

        Raises:
            AgentNotFoundError: If agent not found
        """
        async with self._lock:
            if agent_id not in self._agents:
                raise AgentNotFoundError(f"Agent {agent_id} not found")
            return self._agents[agent_id]

    async def get_agent_by_name(self, name: str) -> Optional[BaseAgent]:
        """Get agent by name.

        Args:
            name: Agent name to look up

        Returns:
            BaseAgent instance or None if not found
        """
        async with self._lock:
            for agent in self._agents.values():
                if agent.metadata.name == name:
                    return agent
            return None

    async def list_agents(
        self, enabled_only: bool = False, status_filter: Optional[AgentStatus] = None
    ) -> List[AgentMetadata]:
        """List all registered agents (metadata only).

        Args:
            enabled_only: Only include enabled agents
            status_filter: Filter by agent status

        Returns:
            List of agent metadata
        """
        async with self._lock:
            agents = list(self._agents.values())

        result = []
        for agent in agents:
            if enabled_only and not agent.metadata.enabled:
                continue
            if status_filter and agent.runtime.status != status_filter:
                continue
            result.append(agent.metadata)

        return result

    async def find_agents_by_capability(
        self, capability: AgentCapability, available_only: bool = True
    ) -> List[BaseAgent]:
        """Find agents supporting a specific capability.

        Args:
            capability: Required capability
            available_only: Only include IDLE + enabled agents

        Returns:
            List of agents supporting the capability
        """
        async with self._lock:
            agents = list(self._agents.values())

        result = []
        for agent in agents:
            if capability not in agent.metadata.capabilities:
                continue
            if available_only and not agent.is_available:
                continue
            result.append(agent)

        return result

    # ====== Health and Stats ======

    async def get_agent_health(self, agent_id: UUID) -> AgentHealthReport:
        """Get health report for an agent.

        Args:
            agent_id: Agent ID

        Returns:
            AgentHealthReport from the agent

        Raises:
            AgentNotFoundError: If agent not found
        """
        agent = await self.get_agent(agent_id)
        try:
            return await agent.health_check()
        except Exception as e:
            self._logger.error(
                "Health check failed",
                extra={"agent_id": str(agent_id), "error": str(e)},
            )
            return AgentHealthReport(
                agent_id=agent_id,
                healthy=False,
                status=agent.runtime.status,
                checks={"exception": False},
                message=f"Health check error: {str(e)}",
                checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )

    async def get_registry_stats(self) -> dict:
        """Get registry statistics.

        Returns:
            Dictionary with registry stats
        """
        async with self._lock:
            agents = list(self._agents.values())

        stats = {
            "total_agents": len(agents),
            "by_type": {},
            "by_status": {},
            "by_health": {"healthy": 0, "unhealthy": 0},
            "total_tasks": 0,
            "total_errors": 0,
        }

        for agent in agents:
            # By type
            agent_type = agent.metadata.agent_type.value
            stats["by_type"][agent_type] = stats["by_type"].get(agent_type, 0) + 1

            # By status
            status = agent.runtime.status.value
            stats["by_status"][status] = stats["by_status"].get(status, 0) + 1

            # By health
            if agent.is_healthy:
                stats["by_health"]["healthy"] += 1
            else:
                stats["by_health"]["unhealthy"] += 1

            # Task stats
            stats["total_tasks"] += agent.runtime.task_count
            stats["total_errors"] += agent.runtime.error_count

        return stats

    # ====== Heartbeat Loop ======

    async def _heartbeat_loop(self) -> None:
        """Periodic heartbeat loop for agent health monitoring.

        Runs continuously while registry is active.
        - Checks health of all agents
        - Auto-recovers ERROR → IDLE when healthy
        - Logs health transitions
        """
        self._logger.info("Heartbeat loop started", extra={"interval": self.HEARTBEAT_INTERVAL})

        while self._running:
            try:
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)

                if not self._running:
                    break

                async with self._lock:
                    agents = list(self._agents.values())

                for agent in agents:
                    try:
                        report = await agent.health_check()

                        old_status = agent.runtime.status
                        new_status = AgentStatus.ERROR if not report.healthy else AgentStatus.IDLE

                        # Status transition logging
                        if new_status != old_status:
                            if new_status == AgentStatus.IDLE and old_status == AgentStatus.ERROR:
                                self._logger.info(
                                    "Agent recovered from error",
                                    extra={
                                        "agent_id": str(agent.agent_id),
                                        "agent_name": agent.metadata.name,
                                    },
                                )
                                agent.runtime.status = AgentStatus.IDLE
                                agent.runtime.error_message = None
                            elif new_status == AgentStatus.ERROR and old_status != AgentStatus.ERROR:
                                self._logger.warning(
                                    "Agent health check failed",
                                    extra={
                                        "agent_id": str(agent.agent_id),
                                        "agent_name": agent.metadata.name,
                                        "message": report.message,
                                    },
                                )
                                agent.runtime.status = AgentStatus.ERROR
                                agent.runtime.error_message = report.message

                        agent.runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)

                    except Exception as e:
                        self._logger.error(
                            "Heartbeat check error",
                            extra={
                                "agent_id": str(agent.agent_id),
                                "agent_name": agent.metadata.name,
                                "error": str(e),
                            },
                        )

            except asyncio.CancelledError:
                break
            except Exception as e:
                self._logger.error("Heartbeat loop error", extra={"error": str(e)})

        self._logger.info("Heartbeat loop stopped")
