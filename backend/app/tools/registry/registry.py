"""Tool Registry singleton managing all tool lifecycle and routing."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional
from uuid import UUID

from app.tools.base.models import ToolHealthReport, ToolMetadata
from app.tools.base.tool import BaseTool
from app.tools.base.types import ToolStatus, ToolType


# ====== Custom Exceptions ======


class ToolRegistryError(Exception):
    """Base exception for Tool Registry errors."""

    pass


class ToolNotFoundError(ToolRegistryError):
    """Tool not found in registry."""

    pass


class ToolAlreadyRegisteredError(ToolRegistryError):
    """Tool already registered with same ID."""

    pass


# ====== ToolRegistry Singleton ======


class ToolRegistry:
    """Singleton registry managing all tool lifecycle, state, routing, and heartbeat.

    Design:
    - Single instance manages all tools globally
    - Thread-safe mutations via asyncio.Lock with double-checked locking
    - Heartbeat loop (60s) monitors health and auto-recovers ERROR → READY
    - Tools returning FAILED health checks → ERROR; recovering healthy → READY
    - All mutations idempotent: multiple register_tool() calls safe if metadata matches

    Integration:
    - Called from FastAPI lifespan startup: await ToolRegistry.get_instance().start()
    - Agents query for tools: registry.get_tool_by_name("nmap-scanner")
    - Tools executed: registry.get_tool(tool_id).execute(request)
    """

    HEARTBEAT_INTERVAL: int = 60

    _instance: Optional["ToolRegistry"] = None
    _lock: asyncio.Lock = asyncio.Lock()

    def __init__(self) -> None:
        """Initialize registry."""
        self._tools: Dict[UUID, BaseTool] = {}
        self._tools_by_name: Dict[str, BaseTool] = {}
        self._heartbeat_task: Optional[asyncio.Task] = None
        self._running = False
        self._mutation_lock = asyncio.Lock()
        self._logger = logging.getLogger("ghostforge.tools.registry")

    # ====== Singleton Pattern ======

    @classmethod
    async def get_instance(cls) -> "ToolRegistry":
        """Get or create singleton instance.

        Double-checked locking pattern prevents concurrent initialization.

        Returns:
            ToolRegistry singleton instance
        """
        if cls._instance is not None:
            return cls._instance

        async with cls._lock:
            if cls._instance is not None:
                return cls._instance

            instance = cls()
            cls._instance = instance
            return instance

    # ====== Lifecycle ======

    async def start(self) -> None:
        """Start registry and heartbeat loop.

        Call once during FastAPI lifespan startup.

        Raises:
            ToolRegistryError: If already running
        """
        if self._running:
            raise ToolRegistryError("Tool registry already running")

        self._running = True
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())
        self._logger.info(
            "Tool registry started",
            extra={"heartbeat_interval_seconds": self.HEARTBEAT_INTERVAL},
        )

    async def stop(self) -> None:
        """Stop registry and shutdown all tools gracefully.

        Call during FastAPI lifespan shutdown.
        """
        if not self._running:
            return

        self._running = False

        # Stop heartbeat loop
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass

        # Shutdown all tools
        async with self._mutation_lock:
            tools = list(self._tools.values())

        for tool in tools:
            try:
                await tool.shutdown()
            except Exception as e:
                self._logger.error(
                    "Error shutting down tool",
                    extra={"tool_id": str(tool.tool_id), "error": str(e)},
                )

        self._logger.info("Tool registry stopped")

    # ====== Registration ======

    async def register_tool(self, tool: BaseTool) -> None:
        """Register tool in registry.

        Process:
        1. Call tool.initialize() (may raise on failure)
        2. Set status to READY
        3. Add to _tools and _tools_by_name

        Args:
            tool: BaseTool instance to register

        Raises:
            ToolRegistryError: If tool already registered
            Exception: If tool.initialize() fails
        """
        tool_id = tool.tool_id
        tool_name = tool.metadata.name

        # Check if already registered (fast path, no lock)
        if tool_id in self._tools:
            existing = self._tools[tool_id]
            if existing.metadata.name == tool_name:
                self._logger.debug(
                    "Tool already registered (idempotent)",
                    extra={"tool_id": str(tool_id), "tool_name": tool_name},
                )
                return
            raise ToolAlreadyRegisteredError(
                f"Tool with ID {tool_id} already registered with different name"
            )

        # Initialize tool (outside lock, may take time)
        try:
            await tool.initialize()
            self._logger.debug(
                "Tool initialized",
                extra={"tool_id": str(tool_id), "tool_name": tool_name},
            )
        except Exception as e:
            self._logger.error(
                "Tool initialization failed",
                extra={"tool_id": str(tool_id), "tool_name": tool_name, "error": str(e)},
            )
            raise

        # Set status and register (with lock)
        async with self._mutation_lock:
            # Double-check after awaiting initialize()
            if tool_id in self._tools:
                existing = self._tools[tool_id]
                if existing.metadata.name == tool_name:
                    self._logger.debug(
                        "Tool already registered by concurrent caller",
                        extra={"tool_id": str(tool_id), "tool_name": tool_name},
                    )
                    return
                raise ToolAlreadyRegisteredError(
                    f"Tool with ID {tool_id} registered by concurrent caller"
                )

            tool._runtime.status = ToolStatus.READY
            tool._runtime.last_heartbeat = datetime.now(timezone.utc).replace(tzinfo=None)
            self._tools[tool_id] = tool
            self._tools_by_name[tool_name] = tool

        self._logger.info(
            "Tool registered",
            extra={
                "tool_id": str(tool_id),
                "tool_name": tool_name,
                "type": tool.metadata.tool_type.value,
            },
        )

    async def unregister_tool(self, tool_id: UUID) -> None:
        """Unregister tool from registry.

        Args:
            tool_id: ID of tool to unregister

        Raises:
            ToolNotFoundError: If tool not found
        """
        async with self._mutation_lock:
            tool = self._tools.pop(tool_id, None)
            if tool is None:
                raise ToolNotFoundError(f"Tool {tool_id} not registered")

            self._tools_by_name.pop(tool.metadata.name, None)

        await tool.shutdown()

        self._logger.info(
            "Tool unregistered", extra={"tool_id": str(tool_id), "tool_name": tool.metadata.name}
        )

    # ====== Retrieval ======

    async def get_tool(self, tool_id: UUID) -> BaseTool:
        """Get tool by ID.

        Args:
            tool_id: Tool ID to retrieve

        Returns:
            BaseTool instance

        Raises:
            ToolNotFoundError: If tool not found
        """
        tool = self._tools.get(tool_id)
        if tool is None:
            raise ToolNotFoundError(f"Tool {tool_id} not registered")
        return tool

    async def get_tool_by_name(self, name: str) -> BaseTool:
        """Get tool by name (convenience lookup).

        Linear scan over registered tools. Acceptable at typical scale.

        Args:
            name: Tool name to retrieve

        Returns:
            BaseTool instance

        Raises:
            ToolNotFoundError: If tool not found
        """
        tool = self._tools_by_name.get(name)
        if tool is None:
            raise ToolNotFoundError(f"Tool '{name}' not registered")
        return tool

    async def list_tools(
        self, enabled_only: bool = False, status_filter: Optional[ToolStatus] = None
    ) -> List[ToolMetadata]:
        """List registered tools with optional filtering.

        Args:
            enabled_only: Filter to enabled tools only
            status_filter: Filter to specific status (if provided)

        Returns:
            List of ToolMetadata for matching tools
        """
        tools = list(self._tools.values())
        result = []

        for tool in tools:
            if enabled_only and not tool.metadata.enabled:
                continue
            if status_filter and tool.runtime.status != status_filter:
                continue
            result.append(tool.metadata)

        return result

    async def find_tools_by_type(
        self, tool_type: ToolType, available_only: bool = True
    ) -> List[BaseTool]:
        """Find tools by type with optional availability filter.

        Args:
            tool_type: Tool type to match
            available_only: Filter to available (READY + enabled) tools only

        Returns:
            List of matching BaseTool instances
        """
        result = []
        for tool in self._tools.values():
            if tool.metadata.tool_type != tool_type:
                continue
            if available_only and not tool.is_available:
                continue
            result.append(tool)
        return result

    # ====== Observability ======

    async def get_tool_health(self, tool_id: UUID) -> ToolHealthReport:
        """Get health report for specific tool.

        Args:
            tool_id: Tool ID to check

        Returns:
            ToolHealthReport

        Raises:
            ToolNotFoundError: If tool not found
        """
        tool = await self.get_tool(tool_id)
        try:
            return await tool.health_check()
        except Exception as e:
            self._logger.error(
                "Health check failed",
                extra={"tool_id": str(tool_id), "error": str(e)},
            )
            return ToolHealthReport(
                tool_id=tool_id,
                healthy=False,
                status=ToolStatus.ERROR,
                checks={},
                message=f"Health check exception: {str(e)}",
                checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
            )

    async def get_registry_stats(self) -> dict:
        """Get registry statistics and tool overview.

        Returns:
            Dict with counts and health summary
        """
        tools = list(self._tools.values())
        total = len(tools)
        enabled = sum(1 for t in tools if t.metadata.enabled)
        by_status = {}

        for tool in tools:
            status = tool.runtime.status.value
            by_status[status] = by_status.get(status, 0) + 1

        return {
            "total_tools": total,
            "enabled_tools": enabled,
            "status_distribution": by_status,
            "tools_by_type": {
                t.value: len(await self.find_tools_by_type(t, available_only=False))
                for t in ToolType
            },
            "heartbeat_interval": self.HEARTBEAT_INTERVAL,
        }

    # ====== Background Heartbeat ======

    async def _heartbeat_loop(self) -> None:
        """Background heartbeat loop monitoring tool health.

        Runs every HEARTBEAT_INTERVAL seconds.
        - READY/BUSY → FAILED health check → ERROR (with error message)
        - ERROR → SUCCESSFUL health check → READY (recovery)
        - Updates last_heartbeat and error counts
        """
        while self._running:
            try:
                tools = list(self._tools.values())

                for tool in tools:
                    try:
                        # Get health report
                        report = await tool.health_check()

                        async with self._mutation_lock:
                            if report.healthy:
                                # Recovery: ERROR → READY
                                if tool.runtime.status == ToolStatus.ERROR:
                                    tool._runtime.status = ToolStatus.READY
                                    tool._runtime.error_message = None
                                    self._logger.info(
                                        "Tool recovered",
                                        extra={
                                            "tool_id": str(tool.tool_id),
                                            "tool_name": tool.metadata.name,
                                        },
                                    )
                            else:
                                # Failure: READY/BUSY → ERROR
                                if tool.runtime.status != ToolStatus.ERROR:
                                    tool._mark_error(
                                        report.message or "Health check failed"
                                    )
                                    self._logger.warning(
                                        "Tool unhealthy",
                                        extra={
                                            "tool_id": str(tool.tool_id),
                                            "tool_name": tool.metadata.name,
                                            "message": report.message,
                                        },
                                    )
                            tool._runtime.last_heartbeat = datetime.now(timezone.utc).replace(
                                tzinfo=None
                            )

                    except Exception as e:
                        self._logger.error(
                            "Heartbeat check exception",
                            extra={"tool_id": str(tool.tool_id), "error": str(e)},
                        )

                # Sleep before next heartbeat
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)

            except asyncio.CancelledError:
                break
            except Exception as e:
                self._logger.error("Heartbeat loop exception", extra={"error": str(e)})
                await asyncio.sleep(self.HEARTBEAT_INTERVAL)

        self._logger.debug("Heartbeat loop stopped")
