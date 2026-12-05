"""Abstract BaseTool class for all GhostForge tools."""

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import ClassVar, List
from uuid import UUID

from app.tools.base.models import (
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolHealthReport,
    ToolMetadata,
    ToolRuntimeState,
)
from app.tools.base.types import ExecutionStatus, ToolStatus, ToolType


class BaseTool(ABC):
    """Abstract base class for all GhostForge tools.

    All tools must implement:
    - initialize(): Setup and validation
    - execute(): Task execution (must never raise)
    - health_check(): Health status reporting

    Concrete tools inherit state management, logging, and result building.
    """

    TOOL_TYPE: ClassVar[ToolType]
    SUPPORTED_ACTIONS: ClassVar[List[str]] = []
    TOOL_VERSION: ClassVar[str] = "1.0.0"
    REQUIRES_CREDENTIALS: ClassVar[bool] = False

    def __init__(self, metadata: ToolMetadata) -> None:
        """Initialize tool with metadata.

        Args:
            metadata: Tool identity and configuration
        """
        self._metadata = metadata
        self._runtime = ToolRuntimeState(tool_id=metadata.tool_id)
        self._logger = logging.getLogger(
            f"ghostforge.tools.{metadata.tool_type.value}.{metadata.name}"
        )

    # ====== Properties ======

    @property
    def tool_id(self) -> UUID:
        """Get tool ID."""
        return self._metadata.tool_id

    @property
    def metadata(self) -> ToolMetadata:
        """Get immutable tool metadata."""
        return self._metadata

    @property
    def runtime(self) -> ToolRuntimeState:
        """Get mutable runtime state."""
        return self._runtime

    @property
    def is_ready(self) -> bool:
        """Check if tool is in READY state."""
        return self._runtime.status == ToolStatus.READY

    @property
    def is_available(self) -> bool:
        """Check if tool is available for execution.

        Available = READY + enabled
        """
        return self._runtime.status == ToolStatus.READY and self._metadata.enabled

    # ====== Abstract Methods (must implement) ======

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize tool and validate dependencies.

        This method may raise to prevent broken tools from registering.
        Called once during registration.

        Raises:
            Exception: If initialization fails
        """
        pass

    @abstractmethod
    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute a tool action with given parameters.

        CRITICAL: This method must NEVER raise. All exceptions must be caught
        internally and returned as FAILED status.

        Args:
            request: Tool execution request with parameters

        Returns:
            ToolExecutionResult with status and output/error
        """
        pass

    @abstractmethod
    async def health_check(self) -> ToolHealthReport:
        """Perform health check and return status.

        Called periodically by the registry heartbeat.

        Returns:
            ToolHealthReport with health status and checks
        """
        pass

    # ====== Concrete Helpers ======

    async def shutdown(self) -> None:
        """Gracefully shutdown the tool."""
        self._runtime.status = ToolStatus.SHUTDOWN
        self._logger.info(
            "Tool shutdown",
            extra={"tool_id": str(self.tool_id), "status": ToolStatus.SHUTDOWN.value},
        )

    def _build_result(
        self,
        request: ToolExecutionRequest,
        status: ExecutionStatus,
        raw_output: dict | None = None,
        normalized_output: dict | None = None,
        error: str | None = None,
        started_at: datetime | None = None,
    ) -> ToolExecutionResult:
        """Build execution result from tool execution.

        Args:
            request: Original execution request
            status: Execution status
            raw_output: Unmodified tool output
            normalized_output: Standardized schema output
            error: Error message (if failed)
            started_at: Execution start time

        Returns:
            Populated ToolExecutionResult
        """
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        if started_at is None:
            started_at = now

        execution_time_ms = int((now - started_at).total_seconds() * 1000)

        return ToolExecutionResult(
            tool_execution_id=request.tool_execution_id,
            decision_id=request.decision_id,
            tool_name=request.tool_name,
            action=request.action,
            status=status,
            raw_output=raw_output or {},
            normalized_output=normalized_output or self._build_normalized_skeleton(),
            error=error,
            started_at=started_at,
            completed_at=now,
            execution_time_ms=float(execution_time_ms),
            agent_id=request.agent_id,
            organization_id=request.organization_id,
        )

    def _build_normalized_skeleton(self) -> dict:
        """Build empty normalized output skeleton.

        Returns:
            Skeleton normalized output structure
        """
        return {
            "findings": [],
            "summary": "",
            "severity": None,
            "metadata": {},
        }

    def _validate_action(self, action: str) -> None:
        """Validate that action is supported.

        Args:
            action: Action to validate

        Raises:
            ValueError: If action not supported
        """
        if action not in self.SUPPORTED_ACTIONS:
            raise ValueError(
                f"Action '{action}' not supported by {self._metadata.name}. "
                f"Supported actions: {', '.join(self.SUPPORTED_ACTIONS)}"
            )

    def _mark_busy(self, execution_id: str) -> None:
        """Mark tool as busy executing a task.

        Args:
            execution_id: ID of executing task
        """
        self._runtime.status = ToolStatus.BUSY
        self._runtime.active_execution_id = execution_id
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.debug(
            "Tool marked busy",
            extra={
                "tool_id": str(self.tool_id),
                "execution_id": execution_id,
                "status": ToolStatus.BUSY.value,
            },
        )

    def _mark_ready(self) -> None:
        """Mark tool as ready."""
        self._runtime.status = ToolStatus.READY
        self._runtime.active_execution_id = None
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.debug(
            "Tool marked ready",
            extra={
                "tool_id": str(self.tool_id),
                "status": ToolStatus.READY.value,
            },
        )

    def _mark_error(self, error_message: str) -> None:
        """Mark tool as in error state.

        Args:
            error_message: Error description
        """
        self._runtime.status = ToolStatus.ERROR
        self._runtime.error_message = error_message
        self._runtime.error_count += 1
        self._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
        self._logger.error(
            "Tool marked error",
            extra={
                "tool_id": str(self.tool_id),
                "error": error_message,
                "error_count": self._runtime.error_count,
                "status": ToolStatus.ERROR.value,
            },
        )

    def _increment_execution_count(self) -> None:
        """Increment successful execution counter."""
        self._runtime.execution_count += 1
