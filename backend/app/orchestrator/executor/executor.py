"""Executor engine for orchestration."""

import asyncio
import logging
from typing import Dict, List, Optional
from uuid import UUID

from app.agents.registry.registry import AgentRegistry
from app.orchestrator.base.models import ExecutionPlan, OrchestrationResult, PlanStep
from app.orchestrator.base.types import ExecutionStrategy, TaskStatus

logger = logging.getLogger("ghostforge.orchestrator.executor")


class ExecutionEngine:
    """Executes orchestration plans."""

    def __init__(self, agent_registry: AgentRegistry) -> None:
        """Initialize execution engine.

        Args:
            agent_registry: Registry for agent lookup and execution
        """
        self.agent_registry = agent_registry
        logger.info(
            "ExecutionEngine initialized",
            extra={"component": "orchestrator.executor"},
        )

    async def execute_plan(
        self,
        plan: ExecutionPlan,
        task_id: UUID,
    ) -> OrchestrationResult:
        """Execute an orchestration plan.

        Args:
            plan: ExecutionPlan to execute
            task_id: Task ID for tracing

        Returns:
            OrchestrationResult with execution results
        """
        logger.info(
            "Starting plan execution",
            extra={
                "plan_id": str(plan.plan_id),
                "task_id": str(task_id),
                "strategy": plan.execution_strategy.value,
                "step_count": len(plan.steps),
            },
        )

        result = OrchestrationResult(
            task_id=task_id,
            decision_id=plan.decision_id,
            plan_id=plan.plan_id,
            status=TaskStatus.RUNNING,
        )

        try:
            # Execute based on strategy
            if plan.execution_strategy == ExecutionStrategy.SEQUENTIAL:
                await self._execute_sequential(plan, result)
            elif plan.execution_strategy == ExecutionStrategy.PARALLEL:
                await self._execute_parallel(plan, result)
            else:  # HYBRID
                await self._execute_hybrid(plan, result)

            result.status = TaskStatus.COMPLETED
            result.success = len(result.tool_execution_ids) > 0
            result.completed_at = asyncio.get_event_loop().time()

            logger.info(
                "Plan execution completed",
                extra={
                    "plan_id": str(plan.plan_id),
                    "success": result.success,
                    "tool_count": len(result.tool_execution_ids),
                },
            )

        except Exception as e:
            logger.error(
                f"Error executing plan: {e}",
                extra={
                    "plan_id": str(plan.plan_id),
                    "error_type": type(e).__name__,
                },
            )
            result.status = TaskStatus.FAILED
            result.success = False
            result.error_message = str(e)

        return result

    async def _execute_sequential(
        self, plan: ExecutionPlan, result: OrchestrationResult
    ) -> None:
        """Execute steps sequentially.

        Args:
            plan: Plan to execute
            result: Result accumulator
        """
        logger.info(
            "Executing plan sequentially",
            extra={"plan_id": str(plan.plan_id), "step_count": len(plan.steps)},
        )

        previous_results: Dict[str, Any] = {}

        for i, step in enumerate(plan.steps):
            logger.info(
                f"Executing step {i + 1}/{len(plan.steps)}",
                extra={
                    "step_id": str(step.step_id),
                    "agent_id": str(step.agent_id),
                },
            )

            # Pass previous agent findings as handoff context
            if previous_results:
                step.parameters["handoff"] = {
                    "source_agent": plan.steps[i - 1].agent_type if i > 0 else "orchestrator",
                    "findings": previous_results.get("findings", {}),
                    "iocs": previous_results.get("iocs", []),
                    "affected_hosts": previous_results.get("affected_hosts", []),
                    "summary": previous_results.get("summary", ""),
                    "confidence": previous_results.get("confidence", 0.5),
                }

            step_result = await self.execute_step(step, plan.decision_id)

            result.tool_execution_ids.extend(step_result.get("tool_execution_ids", []))
            result.memory_ids.extend(step_result.get("memory_ids", []))
            result.findings[step.agent_type] = step_result.get("findings", {})

            # Store results for next step's handoff
            if step_result.get("findings"):
                previous_results = step_result["findings"]
            if step_result.get("output"):
                previous_results.update(step_result["output"] if isinstance(step_result["output"], dict) else {})

            # Stop if step failed
            if not step_result.get("success", False):
                logger.warning(
                    f"Step failed, stopping sequential execution",
                    extra={"step_id": str(step.step_id)},
                )
                break

    async def _execute_parallel(
        self, plan: ExecutionPlan, result: OrchestrationResult
    ) -> None:
        """Execute steps in parallel.

        Args:
            plan: Plan to execute
            result: Result accumulator
        """
        logger.info(
            "Executing plan in parallel",
            extra={"plan_id": str(plan.plan_id), "step_count": len(plan.steps)},
        )

        # Execute all steps concurrently
        tasks = [
            self.execute_step(step, plan.decision_id) for step in plan.steps
        ]

        step_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Aggregate results
        for step, step_result in zip(plan.steps, step_results):
            if isinstance(step_result, Exception):
                logger.error(
                    f"Step execution failed: {step_result}",
                    extra={"step_id": str(step.step_id)},
                )
                continue

            result.tool_execution_ids.extend(
                step_result.get("tool_execution_ids", [])
            )
            result.memory_ids.extend(step_result.get("memory_ids", []))
            result.findings[step.agent_type] = step_result.get("findings", {})

    async def _execute_hybrid(
        self, plan: ExecutionPlan, result: OrchestrationResult
    ) -> None:
        """Execute steps with dependency-aware scheduling.

        Args:
            plan: Plan to execute
            result: Result accumulator
        """
        logger.info(
            "Executing plan with hybrid strategy",
            extra={"plan_id": str(plan.plan_id)},
        )

        # Group steps by dependencies
        step_map = {step.step_id: step for step in plan.steps}
        executed = set()

        while len(executed) < len(plan.steps):
            # Find steps with all dependencies satisfied
            ready_steps = [
                step
                for step in plan.steps
                if step.step_id not in executed
                and all(dep_id in executed for dep_id in step.depends_on)
            ]

            if not ready_steps:
                logger.warning(
                    "No ready steps found (circular dependency?)",
                    extra={"plan_id": str(plan.plan_id)},
                )
                break

            # Execute ready steps in parallel
            tasks = [
                self.execute_step(step, plan.decision_id) for step in ready_steps
            ]

            step_results = await asyncio.gather(*tasks, return_exceptions=True)

            # Aggregate and mark as executed
            for step, step_result in zip(ready_steps, step_results):
                if isinstance(step_result, Exception):
                    logger.error(
                        f"Step execution failed: {step_result}",
                        extra={"step_id": str(step.step_id)},
                    )
                else:
                    result.tool_execution_ids.extend(
                        step_result.get("tool_execution_ids", [])
                    )
                    result.memory_ids.extend(
                        step_result.get("memory_ids", [])
                    )
                    result.findings[step.agent_type] = step_result.get(
                        "findings", {}
                    )

                executed.add(step.step_id)

    async def execute_step(
        self, step: PlanStep, decision_id: UUID
    ) -> Dict:
        """Execute a single plan step via agent.

        Args:
            step: PlanStep to execute
            decision_id: Decision ID for tracing

        Returns:
            Dictionary with execution results
        """
        logger.info(
            f"Executing step via agent",
            extra={
                "step_id": str(step.step_id),
                "agent_id": str(step.agent_id),
                "agent_type": step.agent_type,
            },
        )

        try:
            # Get agent from registry
            agent = await self.agent_registry.get_agent(step.agent_id)

            if not agent:
                logger.error(
                    f"Agent not found",
                    extra={"agent_id": str(step.agent_id)},
                )
                return {"success": False, "error": "Agent not found"}

            # Build execution context
            from app.agents.base.models import AgentExecutionContext

            context = AgentExecutionContext(
                task_id=step.step_id,
                capability=step.agent_type,
                payload=step.parameters,
                organization_id=None,
                user_id=None,
                correlation_id=None,
                timeout_seconds=step.timeout_seconds,
                metadata={"decision_id": str(decision_id)},
            )

            # Execute agent (never call tools directly)
            result = await agent.execute(context)

            logger.info(
                f"Step execution completed",
                extra={
                    "step_id": str(step.step_id),
                    "status": result.status,
                },
            )

            # Extract tool executions from result
            tool_execution_ids = [
                result.output.get("tool_execution_id")
            ] if isinstance(result.output, dict) else []

            findings = result.output or {}
            if isinstance(findings, dict):
                output_data = findings
            else:
                output_data = {"result": str(findings)}

            return {
                "success": result.status.value == "success" if hasattr(result.status, 'value') else result.status == "success",
                "tool_execution_ids": [
                    uid for uid in tool_execution_ids if uid
                ],
                "memory_ids": [],
                "findings": output_data,
                "output": output_data,
            }

        except Exception as e:
            logger.error(
                f"Error executing step: {e}",
                extra={
                    "step_id": str(step.step_id),
                    "error_type": type(e).__name__,
                },
            )
            return {"success": False, "error": str(e)}
