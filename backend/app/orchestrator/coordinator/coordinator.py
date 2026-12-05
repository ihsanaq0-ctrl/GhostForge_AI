"""Orchestration coordinator."""

import logging
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from app.agents.registry.registry import AgentRegistry
from app.memory.base.models import MemoryContent
from app.memory.manager.manager import MemoryManager
from app.orchestrator.base.models import (
    ExecutionPlan,
    OrchestrationResult,
    OrchestrationTask,
)
from app.orchestrator.base.types import TaskStatus
from app.orchestrator.executor.executor import ExecutionEngine
from app.orchestrator.planner.planner import PlanningEngine
from app.rag.retrieval.retriever import MemoryRetriever

logger = logging.getLogger("ghostforge.orchestrator.coordinator")


class OrchestrationCoordinator:
    """Orchestrates task planning and execution."""

    def __init__(
        self,
        agent_registry: AgentRegistry,
        memory_retriever: MemoryRetriever,
        memory_manager: MemoryManager,
        experience_store: Optional[Any] = None,
        graph_integration: Optional[Any] = None,
    ) -> None:
        """Initialize coordinator.

        Args:
            agent_registry: Registry for agent lookup
            memory_retriever: Retriever for context
            memory_manager: Manager for memory storage
            experience_store: Optional store for outcome learning (Phase 3)
            graph_integration: Optional knowledge graph integration (Phase 5)
        """
        self.planning_engine = PlanningEngine(
            agent_registry, memory_retriever,
            feedback_store=experience_store,
            graph_integration=graph_integration,
        )
        self.execution_engine = ExecutionEngine(agent_registry)
        self.memory_manager = memory_manager
        self.agent_registry = agent_registry
        self._experience_store = experience_store
        self._graph_integration = graph_integration

        logger.info(
            "OrchestrationCoordinator initialized",
            extra={"component": "orchestrator.coordinator"},
        )

    async def orchestrate(self, task: OrchestrationTask) -> OrchestrationResult:
        """Orchestrate a complete task from planning to execution to memory storage.

        This method implements the full orchestration pipeline:

        1. Task Understanding - Normalize request
        2. Context Retrieval - Query RAG for similar cases
        3. Decision Planning - Generate execution plan with decision_id
        4. Execution - Execute plan steps via agents
        5. Aggregate Results - Combine findings
        6. Store Outcomes - Create memories with trace chain
        7. Return Result - Complete with trace chain links

        Args:
            task: OrchestrationTask to execute

        Returns:
            OrchestrationResult with full trace chain
        """
        logger.info(
            "Starting orchestration",
            extra={
                "task_id": str(task.task_id),
                "task_type": task.task_type.value,
                "priority": task.priority,
            },
        )

        try:
            # Step 1: Retrieve context
            logger.info(
                "Retrieving context (RAG)",
                extra={"task_id": str(task.task_id)},
            )
            context = await self.planning_engine.retrieve_context(
                task.task_type, task.description, task.context
            )

            # Step 2: Create plan (generates decision_id)
            logger.info(
                "Creating execution plan",
                extra={"task_id": str(task.task_id)},
            )
            plan = await self.planning_engine.create_plan(
                task.task_id,
                task.task_type,
                task.description,
                task.context,
                context,
            )

            # Step 3: Execute plan
            logger.info(
                "Executing plan",
                extra={
                    "task_id": str(task.task_id),
                    "decision_id": str(plan.decision_id),
                },
            )
            task_user_id = int(task.context.get("user_id") or 0) if isinstance(task.context, dict) else 0
            result = await self.execution_engine.execute_plan(
                plan,
                task.task_id,
                organization_id=int(task.organization_id or 0),
                user_id=task_user_id,
            )

            # Update trace chain links
            result.confidence_score = plan.confidence

            # Step 4: Store outcomes in memory
            logger.info(
                "Storing outcomes in memory",
                extra={"task_id": str(task.task_id)},
            )
            await self._store_outcomes(task, result)

            logger.info(
                "Orchestration completed successfully",
                extra={
                    "task_id": str(task.task_id),
                    "decision_id": str(result.decision_id),
                    "success": result.success,
                },
            )

            return result

        except Exception as e:
            logger.error(
                f"Orchestration failed: {e}",
                extra={
                    "task_id": str(task.task_id),
                    "error_type": type(e).__name__,
                },
            )
            # Return failed result with trace chain
            return OrchestrationResult(
                task_id=task.task_id,
                decision_id=UUID("00000000-0000-0000-0000-000000000000"),
                plan_id=UUID("00000000-0000-0000-0000-000000000000"),
                success=False,
                status=TaskStatus.FAILED,
                error_message=str(e),
            )

    async def _store_outcomes(
        self, task: OrchestrationTask, result: OrchestrationResult
    ) -> None:
        """Store orchestration outcomes in memory with trace chain.

        Creates:
        1. Investigation Memory — task findings and results
        2. Decision Memory — recorded decision and confidence (if >= 0.7)
        3. Skill Memory — if high-confidence successful workflow (if >= 0.85)

        All linked via trace chain: task_id → decision_id → memory_ids

        Args:
            task: Original task
            result: Orchestration result
        """
        try:
            # Store investigation memory (always)
            investigation_content = MemoryContent(
                raw=result.findings,
                summary=result.summary or f"Investigation for task {task.task_id}",
                key_facts=[
                    f"Task type: {task.task_type.value}",
                    f"Success: {result.success}",
                    f"Confidence: {result.confidence_score:.2f}",
                    *result.recommendations,
                ],
            )
            org_scope = str(task.organization_id) if task.organization_id is not None else None
            investigation = await self.memory_manager.store_investigation(
                title=f"{task.task_type.value}: {task.title}",
                content=investigation_content,
                tags=[task.task_type.value],
                source_decision_id=str(result.decision_id),
                confidence=result.confidence_score,
                importance_score=0.6,
                organization_id=org_scope,
            )

            if investigation:
                result.memory_ids.append(investigation.metadata.memory_id)
                logger.info(
                    "Investigation memory stored",
                    extra={
                        "task_id": str(task.task_id),
                        "memory_id": str(investigation.metadata.memory_id),
                    },
                )

            # Store decision memory (if confidence >= 0.7)
            if result.confidence_score >= 0.7:
                decision_content = MemoryContent(
                    structured={
                        "decision_id": str(result.decision_id),
                        "task_type": task.task_type.value,
                        "task_id": str(task.task_id),
                        "success": result.success,
                    },
                    summary=f"Orchestration decision for {task.title}",
                )
                decision = await self.memory_manager.store_decision(
                    title=f"Decision: {task.title}",
                    content=decision_content,
                    confidence=result.confidence_score,
                    source_decision_id=str(result.decision_id),
                    importance_score=0.7,
                    organization_id=org_scope,
                )

                if decision:
                    logger.info(
                        "Decision memory stored",
                        extra={
                            "decision_id": str(result.decision_id),
                            "confidence": result.confidence_score,
                        },
                    )

            # Store skill memory (if successful and high confidence)
            if result.success and result.confidence_score >= 0.85:
                skill_content = MemoryContent(
                    structured={
                        "task_type": task.task_type.value,
                        "context": task.context,
                        "findings": result.findings,
                    },
                    summary=f"Successful workflow for {task.title}",
                )
                skill = await self.memory_manager.store_skill(
                    title=f"Skill: {task.task_type.value} at {result.confidence_score:.0%}",
                    content=skill_content,
                    tags=[task.task_type.value, "skill"],
                    confidence=result.confidence_score,
                    source_decision_id=str(result.decision_id),
                    success_rate=result.confidence_score,
                    organization_id=org_scope,
                )

                if skill:
                    logger.info(
                        "Skill memory stored",
                        extra={
                            "task_id": str(task.task_id),
                            "skill_type": task.task_type.value,
                        },
                    )

            # Record experience for outcome learning (Phase 3)
            if self._experience_store is not None:
                try:
                    await self._experience_store.record_outcome(
                        task_id=str(task.task_id),
                        decision_id=str(result.decision_id),
                        plan_id=str(result.plan_id),
                        task_type=task.task_type.value,
                        task_title=task.title,
                        success=result.success,
                        confidence_score=result.confidence_score,
                        execution_time_ms=None,
                        error_message=result.error_message,
                        findings_summary=result.summary,
                        recommendation_count=len(result.recommendations),
                        organization_id=task.organization_id,
                    )
                    logger.info(
                        "Experience recorded for outcome learning",
                        extra={
                            "task_id": str(task.task_id),
                            "decision_id": str(result.decision_id),
                        },
                    )
                except Exception as e:
                    logger.warning(
                        "Failed to record experience",
                        extra={"error": str(e)},
                    )

        except Exception as e:
            logger.error(
                f"Error storing outcomes: {e}",
                extra={
                    "task_id": str(task.task_id),
                    "error_type": type(e).__name__,
                },
            )
