"""Abstract BaseAgent class for all GhostForge AI agents."""

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import ClassVar, List
from uuid import UUID

from app.agents.base.models import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentHealthReport,
    AgentMetadata,
    AgentRuntimeState,
)
from app.agents.base.types import AgentCapability, AgentStatus, AgentType, ExecutionStatus


class BaseAgent(ABC):
    """Abstract base class for all GhostForge AI agents.

    All agents must implement:
    - initialize(): Setup and validation
    - execute(): Task execution (must never raise)
    - health_check(): Health status reporting

    Concrete agents inherit state management, logging, and result building.
    """

    AGENT_TYPE: ClassVar[AgentType]
    AGENT_CAPABILITIES: ClassVar[List[AgentCapability]] = []
    AGENT_VERSION: ClassVar[str] = "1.0.0"

    def __init__(self, metadata: AgentMetadata) -> None:
        """Initialize agent with metadata.

        Args:
            metadata: Agent identity and configuration
        """
        self._metadata = metadata
        self._runtime = AgentRuntimeState(agent_id=metadata.agent_id)
        self._logger = logging.getLogger(
            f"ghostforge.agents.{metadata.agent_type.value}.{metadata.name}"
        )

    # ====== Properties ======

    @property
    def agent_id(self) -> UUID:
        """Get agent ID."""
        return self._metadata.agent_id

    @property
    def metadata(self) -> AgentMetadata:
        """Get immutable agent metadata."""
        return self._metadata

    @property
    def runtime(self) -> AgentRuntimeState:
        """Get mutable runtime state."""
        return self._runtime

    @property
    def is_healthy(self) -> bool:
        """Check if agent is healthy (not ERROR or SHUTDOWN)."""
        return self._runtime.status not in (AgentStatus.ERROR, AgentStatus.SHUTDOWN)

    @property
    def is_available(self) -> bool:
        """Check if agent is available for task execution.

        Available = IDLE + enabled + healthy
        """
        return (
            self._runtime.status == AgentStatus.IDLE
            and self._metadata.enabled
            and self.is_healthy
        )

    # ====== Abstract Methods (must implement) ======

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize agent and validate dependencies.

        This method may raise to prevent broken agents from registering.
        Called once during registration.

        Raises:
            Exception: If initialization fails
        """
        pass

    @abstractmethod
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute a task with given capability.

        CRITICAL: This method must NEVER raise. All exceptions must be caught
        internally and returned as FAILED status.

        Args:
            context: Task execution context with capability and payload

        Returns:
            AgentExecutionResult with status and output/error
        """
        pass

    @abstractmethod
    async def health_check(self) -> AgentHealthReport:
        """Perform health check and return status.

        Called periodically by the registry heartbeat.

        Returns:
            AgentHealthReport with health status and checks
        """
        pass

    # ====== Concrete Helpers ======

    async def shutdown(self) -> None:
        """Gracefully shutdown the agent."""
        self._runtime.status = AgentStatus.SHUTDOWN
        self._logger.info(
            "Agent shutdown",
            extra={"agent_id": str(self.agent_id), "status": AgentStatus.SHUTDOWN.value},
        )

    def _build_result(
        self,
        context: AgentExecutionContext,
        status: ExecutionStatus,
        output: dict | None = None,
        error: str | None = None,
        decision_id: str | None = None,
    ) -> AgentExecutionResult:
        """Build execution result from task context.

        Args:
            context: Original execution context
            status: Execution status
            output: Task output (if successful)
            error: Error message (if failed)
            decision_id: Decision ID for outcome learning and feedback engine (optional)

        Returns:
            Populated AgentExecutionResult
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        started = context.metadata.get("started_at", now)
        if isinstance(started, str):
            started = datetime.fromisoformat(started)
        duration_ms = int((now - started).total_seconds() * 1000)

        return AgentExecutionResult(
            task_id=context.task_id,
            agent_id=self.agent_id,
            status=status,
            output=output,
            error=error,
            started_at=started,
            completed_at=now,
            duration_ms=duration_ms,
            decision_id=decision_id,
        )

    def _mark_busy(self, task_id: str) -> None:
        """Mark agent as busy with a task.

        Args:
            task_id: ID of executing task
        """
        self._runtime.status = AgentStatus.BUSY
        self._runtime.active_task_id = task_id
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.debug(
            "Agent marked busy",
            extra={
                "agent_id": str(self.agent_id),
                "task_id": task_id,
                "status": AgentStatus.BUSY.value,
            },
        )

    def _mark_idle(self) -> None:
        """Mark agent as idle."""
        self._runtime.status = AgentStatus.IDLE
        self._runtime.active_task_id = None
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.debug(
            "Agent marked idle",
            extra={
                "agent_id": str(self.agent_id),
                "status": AgentStatus.IDLE.value,
            },
        )

    def _mark_error(self, error_message: str) -> None:
        """Mark agent as in error state.

        Args:
            error_message: Error description
        """
        self._runtime.status = AgentStatus.ERROR
        self._runtime.error_message = error_message
        self._runtime.error_count += 1
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.error(
            "Agent marked error",
            extra={
                "agent_id": str(self.agent_id),
                "error": error_message,
                "error_count": self._runtime.error_count,
                "status": AgentStatus.ERROR.value,
            },
        )

    def _increment_task_count(self) -> None:
        """Increment successful task counter."""
        self._runtime.task_count += 1
