"""Main orchestrator singleton."""

import asyncio
import logging
from collections import OrderedDict
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID

from app.agents.registry.registry import AgentRegistry
from app.memory.manager.manager import MemoryManager
from app.orchestrator.base.models import (
    OrchestrationResult,
    OrchestrationTask,
)
from app.orchestrator.coordinator.coordinator import OrchestrationCoordinator
from app.rag.retrieval.retriever import MemoryRetriever

logger = logging.getLogger("ghostforge.orchestrator.manager")


class Orchestrator:
    """Main orchestrator singleton â€” central brain of GhostForge.

    Thread-safe singleton that manages all task orchestration:
    - Task intake (submit_task)
    - Task monitoring (get_task)
    - Task cancellation (cancel_task)
    - Statistics and health
    """

    _instance: Optional["Orchestrator"] = None
    _init_lock: asyncio.Lock = asyncio.Lock()

    def __init__(
        self,
        agent_registry: AgentRegistry,
        memory_retriever: MemoryRetriever,
        memory_manager: MemoryManager,
        experience_store: Optional[Any] = None,
        graph_integration: Optional[Any] = None,
    ) -> None:
        """Initialize orchestrator singleton.

        Args:
            agent_registry: Registry for agent lookup
            memory_retriever: Retriever for context (RAG)
            memory_manager: Manager for memory storage
            experience_store: Optional store for outcome learning (Phase 3)
            graph_integration: Optional knowledge graph integration (Phase 5)
        """
        if hasattr(self, "_initialized"):
            return

        self.coordinator = OrchestrationCoordinator(
            agent_registry,
            memory_retriever,
            memory_manager,
            experience_store=experience_store,
            graph_integration=graph_integration,
        )

        # Task tracking â€” bounded to prevent OOM
        self._MAX_TRACKED: int = 10_000
        self.RESULTS_TTL_SECONDS: int = 3600  # 1 hour
        self._tasks: "OrderedDict[UUID, OrchestrationTask]" = OrderedDict()
        self._results: "OrderedDict[UUID, OrchestrationResult]" = OrderedDict()
        self._cancelled: set = set()
        self._running_tasks: Dict[UUID, asyncio.Task] = {}

        # Statistics
        self._stats = {
            "total_tasks": 0,
            "completed_tasks": 0,
            "failed_tasks": 0,
            "cancelled_tasks": 0,
            "active_tasks": 0,
        }

        self._lock = asyncio.Lock()
        self._initialized = True

        logger.info(
            "Orchestrator initialized",
            extra={"component": "orchestrator.manager"},
        )

    def _evict_oldest(self) -> None:
        """Evict oldest completed/cancelled tasks when over the limit."""
        # First evict by count
        while len(self._tasks) > self._MAX_TRACKED:
            task_id, _ = self._tasks.popitem(last=False)
            self._results.pop(task_id, None)
            self._cancelled.discard(task_id)
            self._running_tasks.pop(task_id, None)

        # Then evict by age (TTL)
        expired_ids = []
        now = datetime.now(timezone.utc)
        for task_id, result in list(self._results.items()):
            if result.completed_at:
                # Normalize both to naive datetimes for safe subtraction
                completed = result.completed_at.replace(tzinfo=None) if result.completed_at.tzinfo is not None else result.completed_at
                age = (now.replace(tzinfo=None) - completed).total_seconds()
                if age > self.RESULTS_TTL_SECONDS:
                    expired_ids.append(task_id)

        for task_id in expired_ids:
            self._results.pop(task_id, None)
            logger.debug(
                "Evicted stale result (TTL expired)",
                extra={"task_id": str(task_id)},
            )

    @classmethod
    async def get_instance(
        cls,
        agent_registry: AgentRegistry = None,
        memory_retriever: MemoryRetriever = None,
        memory_manager: MemoryManager = None,
        experience_store: Optional[Any] = None,
        graph_integration: Optional[Any] = None,
    ) -> "Orchestrator":
        """Get orchestrator singleton instance (thread-safe).

        Args:
            agent_registry: Registry for first initialization
            memory_retriever: Retriever for first initialization
            memory_manager: Manager for first initialization
            experience_store: Store for first initialization (Phase 3)
            graph_integration: Graph integration for first initialization (Phase 5)

        Returns:
            Orchestrator singleton instance
        """
        if cls._instance is None:
            async with cls._init_lock:
                if cls._instance is None:
                    instance = cls(
                        agent_registry,
                        memory_retriever,
                        memory_manager,
                        experience_store=experience_store,
                        graph_integration=graph_integration,
                    )
                    cls._instance = instance
        return cls._instance

    async def submit_task(
        self, task: OrchestrationTask
    ) -> OrchestrationResult:
        """Submit a task for orchestration â€” runs in a background asyncio task.

        The task executes in the background immediately. Use get_task / get_task_result
        to track progress. Use cancel_task to cancel a running task.

        Args:
            task: OrchestrationTask to execute

        Returns:
            OrchestrationResult once execution completes
        """
        async with self._lock:
            self._tasks[task.task_id] = task
            self._stats["total_tasks"] += 1
            self._stats["active_tasks"] += 1

        # Check if already cancelled before starting
        if task.task_id in self._cancelled:
            cancelled = self._build_cancelled_result(task)
            async with self._lock:
                self._results[task.task_id] = cancelled
                self._stats["active_tasks"] = max(0, self._stats["active_tasks"] - 1)
            return cancelled

        logger.info(
            "Task submitted",
            extra={
                "task_id": str(task.task_id),
                "task_type": task.task_type.value,
                "priority": task.priority,
            },
        )

        # Run orchestration in background so cancel_task can interrupt it
        async def _run() -> OrchestrationResult:
            try:
                result = await self.coordinator.orchestrate(task)
                async with self._lock:
                    self._results[task.task_id] = result
                    self._stats["active_tasks"] -= 1
                    if result.success:
                        self._stats["completed_tasks"] += 1
                    else:
                        self._stats["failed_tasks"] += 1
                logger.info(
                    "Task orchestration completed",
                    extra={"task_id": str(task.task_id), "success": result.success},
                )
                return result
            except asyncio.CancelledError:
                logger.info(
                    "Task cancelled during execution",
                    extra={"task_id": str(task.task_id)},
                )
                cancelled = self._build_cancelled_result(task)
                async with self._lock:
                    self._results[task.task_id] = cancelled
                    self._stats["active_tasks"] -= 1
                return cancelled
            except Exception as e:
                logger.error(
                    f"Task orchestration failed: {e}",
                    extra={"task_id": str(task.task_id), "error_type": type(e).__name__},
                )
                async with self._lock:
                    self._stats["failed_tasks"] += 1
                    self._stats["active_tasks"] -= 1
                raise

        bg_task = asyncio.create_task(_run())
        async with self._lock:
            self._running_tasks[task.task_id] = bg_task

        try:
            return await bg_task
        finally:
            async with self._lock:
                self._running_tasks.pop(task.task_id, None)
            self._evict_oldest()

    def _build_cancelled_result(self, task: OrchestrationTask) -> OrchestrationResult:
        """Build a cancelled OrchestrationResult for a task."""
        from app.orchestrator.base.types import TaskStatus
        return OrchestrationResult(
            task_id=task.task_id,
            decision_id=UUID("00000000-0000-0000-0000-000000000000"),
            plan_id=UUID("00000000-0000-0000-0000-000000000000"),
            success=False,
            status=TaskStatus.CANCELLED,
            summary="Task was cancelled by user request.",
            findings={},
            recommendations=[],
            error_message="Task cancelled",
            confidence_score=0.0,
            tool_execution_ids=[],
            memory_ids=[],
        )

    async def get_task(self, task_id: UUID) -> Optional[OrchestrationTask]:
        """Get task details.

        Args:
            task_id: Task ID

        Returns:
            OrchestrationTask or None if not found
        """
        return self._tasks.get(task_id)

    async def list_tasks(
        self,
        organization_id: Optional[int] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[List[OrchestrationTask], int]:
        """List orchestration tasks, newest first, optionally scoped by org and status."""
        async with self._lock:
            tasks = list(reversed(list(self._tasks.values())))
            filtered: List[OrchestrationTask] = []
            for task in tasks:
                if organization_id is not None:
                    task_org = getattr(task, "organization_id", None)
                    if task_org is None or int(task_org) != int(organization_id):
                        continue
                if status:
                    t_status = (
                        task.status.value
                        if hasattr(task.status, "value")
                        else str(task.status)
                    )
                    if t_status != status:
                        continue
                filtered.append(task)
            total = len(filtered)
            return filtered[offset : offset + limit], total

    async def get_task_result(
        self, task_id: UUID
    ) -> Optional[OrchestrationResult]:
        """Get task execution result.

        Args:
            task_id: Task ID

        Returns:
            OrchestrationResult or None if not completed
        """
        return self._results.get(task_id)

    async def cancel_task(self, task_id: UUID) -> bool:
        """Cancel a running task â€” actually interrupts execution.

        Args:
            task_id: Task ID to cancel

        Returns:
            True if cancelled, False if not found or already completed
        """
        async with self._lock:
            if task_id not in self._tasks:
                logger.warning(
                    "Cannot cancel - task not found",
                    extra={"task_id": str(task_id)},
                )
                return False

            if task_id in self._results:
                logger.warning(
                    "Cannot cancel - task already completed",
                    extra={"task_id": str(task_id)},
                )
                return False

            self._cancelled.add(task_id)
            self._stats["cancelled_tasks"] += 1

            # Cancel the running asyncio task if it exists (its _run handler decrements active_tasks)
            bg_task = self._running_tasks.get(task_id)
            if bg_task and not bg_task.done():
                bg_task.cancel()
                logger.info(
                    "Task asyncio task cancelled",
                    extra={"task_id": str(task_id)},
                )
            else:
                self._stats["active_tasks"] = max(0, self._stats["active_tasks"] - 1)
                logger.info(
                    "Task marked as cancelled (no running task to interrupt)",
                    extra={"task_id": str(task_id)},
                )

        logger.info(
            "Task cancelled",
            extra={"task_id": str(task_id)},
        )

        return True

    async def get_stats(self, organization_id: Optional[int] = None) -> Dict:
        """Get orchestrator statistics, optionally scoped to one organization."""
        async with self._lock:
            if organization_id is None:
                return {
                    **self._stats,
                    "pending_tasks": len(
                        set(self._tasks.keys())
                        - set(self._results.keys())
                        - self._cancelled
                    ),
                }

            org_task_ids = {
                tid for tid, t in self._tasks.items()
                if getattr(t, "organization_id", None) is not None
                and int(t.organization_id) == int(organization_id)
            }
            completed = sum(
                1 for tid in org_task_ids
                if tid in self._results and getattr(self._results[tid], "success", False)
            )
            failed = sum(
                1 for tid in org_task_ids
                if tid in self._results and not getattr(self._results[tid], "success", False)
            )
            cancelled = sum(1 for tid in org_task_ids if tid in self._cancelled)
            pending = len(org_task_ids - set(self._results.keys()) - self._cancelled)
            return {
                "total_tasks": len(org_task_ids),
                "completed_tasks": completed,
                "failed_tasks": failed,
                "cancelled_tasks": cancelled,
                "active_tasks": len(
                    (org_task_ids & set(self._running_tasks.keys())) - set(self._results.keys())
                ),
                "pending_tasks": pending,
            }

    async def health_check(self) -> Dict:
        """Health check endpoint.

        Returns:
            Dictionary with health status
        """
        try:
            stats = await self.get_stats()
            return {
                "status": "healthy",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "statistics": stats,
            }
        except Exception as e:
            logger.error(
                f"Health check failed: {e}",
                extra={"error_type": type(e).__name__},
            )
            return {
                "status": "unhealthy",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "error": str(e),
            }
