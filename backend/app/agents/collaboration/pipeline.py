"""CollaborationPipeline — orchestrates multi-agent workflows.

Supports three collaboration strategies:
- CHAIN: Sequential handoff, each agent passes results to the next
- FAN_OUT: Parallel execution, results merged at end
- CONSENSUS: Parallel execution with weighted voting
"""

import asyncio
import logging
from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from app.agents.base.types import AgentCapability
from app.agents.collaboration.models import (
    AgentHandoff,
    AgentResult,
    CollaborationStrategy,
    CollaborativeTask,
)
from app.tools.registry.registry import ToolRegistry

logger = logging.getLogger("ghostforge.agents.collaboration")


class CollaborationPipeline:
    """Orchestrates multi-agent collaboration workflows."""

    def __init__(self) -> None:
        self._tasks: Dict[UUID, CollaborativeTask] = {}
        self._lock = asyncio.Lock()

    async def run(
        self, task: CollaborativeTask, agent_lookup: Dict[str, Any]
    ) -> CollaborativeTask:
        """Run a collaboration task using the specified strategy.

        Args:
            task: The collaborative task to execute
            agent_lookup: Dict mapping agent names to agent instances

        Returns:
            Updated task with results populated
        """
        task.status = "running"

        try:
            if task.strategy == CollaborationStrategy.CHAIN:
                await self._run_chain(task, agent_lookup)
            elif task.strategy == CollaborationStrategy.FAN_OUT:
                await self._run_fan_out(task, agent_lookup)
            elif task.strategy == CollaborationStrategy.CONSENSUS:
                await self._run_consensus(task, agent_lookup)

            task.status = "completed"
            task.completed_at = datetime.now(timezone.utc)

        except Exception as e:
            logger.error(f"Collaboration failed: {e}")
            task.status = "failed"

        async with self._lock:
            self._tasks[task.collaboration_id] = task

        return task

    async def _run_chain(
        self, task: CollaborativeTask, agent_lookup: Dict[str, Any]
    ) -> None:
        """Execute agents sequentially, passing handoff data between them.

        Args:
            task: Collaborative task
            agent_lookup: Agent name -> instance mapping
        """
        handoff = AgentHandoff(
            source_agent="orchestrator",
            task_type=task.task_type,
            findings=task.parameters.get("initial_findings", {}),
            iocs=task.parameters.get("initial_iocs", []),
            affected_hosts=task.parameters.get("initial_hosts", []),
        )

        for agent_name in task.agent_names:
            agent = agent_lookup.get(agent_name)
            if not agent:
                task.results.append(
                    AgentResult(
                        agent_name=agent_name,
                        agent_type="unknown",
                        success=False,
                        error=f"Agent '{agent_name}' not found",
                    )
                )
                continue

            start = time.monotonic()
            try:
                from app.agents.base.models import AgentExecutionContext

                org_id, uid = self._resolve_tenant(task)
                context = AgentExecutionContext(
                    task_id=str(uuid4()),
                    capability=agent.metadata.capabilities[0] if agent.metadata.capabilities else AgentCapability.ORCHESTRATION,
                    payload={
                        "task_type": task.task_type,
                        "description": task.description,
                        "handoff": handoff.model_dump() if hasattr(handoff, "model_dump") else {},
                        "parameters": task.parameters,
                    },
                    organization_id=org_id,
                    user_id=uid,
                    correlation_id=str(task.collaboration_id),
                    metadata={"collaboration_id": str(task.collaboration_id)},
                )

                result = await agent.execute(context)
                elapsed = (time.monotonic() - start) * 1000

                agent_output = result.output or {}
                if isinstance(agent_output, dict):
                    handoff = self._merge_handoff(handoff, agent_output, agent_name)

                task.results.append(
                    AgentResult(
                        agent_name=agent_name,
                        agent_type=agent.metadata.agent_type.value if hasattr(agent.metadata.agent_type, "value") else str(agent.metadata.agent_type),
                        success=result.status.value == "success" if hasattr(result.status, 'value') else result.status == "success",
                        output=agent_output,
                        summary=agent_output.get("summary", ""),
                        confidence=agent_output.get("confidence", 0.5),
                        error=result.error,
                        execution_time_ms=elapsed,
                        tool_calls=len(agent_output.get("tool_calls", [])),
                    )
                )
            except Exception as e:
                elapsed = (time.monotonic() - start) * 1000
                task.results.append(
                    AgentResult(
                        agent_name=agent_name,
                        agent_type="unknown",
                        success=False,
                        error=str(e),
                        execution_time_ms=elapsed,
                    )
                )

        task.handoff = handoff

    async def _run_fan_out(
        self, task: CollaborativeTask, agent_lookup: Dict[str, Any]
    ) -> None:
        """Execute all agents in parallel, merge results.

        Args:
            task: Collaborative task
            agent_lookup: Agent name -> instance mapping
        """
        async def execute_agent(agent_name: str) -> AgentResult:
            agent = agent_lookup.get(agent_name)
            if not agent:
                return AgentResult(
                    agent_name=agent_name, agent_type="unknown",
                    success=False, error=f"Agent '{agent_name}' not found",
                )

            start = time.monotonic()
            try:
                from app.agents.base.models import AgentExecutionContext

                org_id, uid = self._resolve_tenant(task)
                context = AgentExecutionContext(
                    task_id=str(uuid4()),
                    capability=agent.metadata.capabilities[0] if agent.metadata.capabilities else AgentCapability.ORCHESTRATION,
                    payload={
                        "task_type": task.task_type,
                        "description": task.description,
                        "parameters": task.parameters,
                    },
                    organization_id=org_id,
                    user_id=uid,
                    correlation_id=str(task.collaboration_id),
                    metadata={"collaboration_id": str(task.collaboration_id)},
                )

                result = await agent.execute(context)
                elapsed = (time.monotonic() - start) * 1000

                agent_output = result.output or {}
                return AgentResult(
                    agent_name=agent_name,
                    agent_type=agent.metadata.agent_type.value if hasattr(agent.metadata.agent_type, "value") else str(agent.metadata.agent_type),
                    success=result.status.value == "success" if hasattr(result.status, 'value') else result.status == "success",
                    output=agent_output,
                    summary=agent_output.get("summary", ""),
                    confidence=agent_output.get("confidence", 0.5),
                    error=result.error,
                    execution_time_ms=elapsed,
                )
            except Exception as e:
                elapsed = (time.monotonic() - start) * 1000
                return AgentResult(
                    agent_name=agent_name, agent_type="unknown",
                    success=False, error=str(e), execution_time_ms=elapsed,
                )

        tasks = [execute_agent(name) for name in task.agent_names]
        results = await asyncio.gather(*tasks)
        task.results = list(results)

        # Merge handoff from all results
        handoff = AgentHandoff(
            source_agent="orchestrator",
            task_type=task.task_type,
        )
        for r in task.results:
            if r.success and r.output:
                handoff = self._merge_handoff(handoff, r.output, r.agent_name)
        task.handoff = handoff

    async def _run_consensus(
        self, task: CollaborativeTask, agent_lookup: Dict[str, Any]
    ) -> None:
        """Execute all agents in parallel, then apply weighted voting.

        Args:
            task: Collaborative task
            agent_lookup: Agent name -> instance mapping
        """
        await self._run_fan_out(task, agent_lookup)

        # Weighted voting
        if task.results:
            total_weight = sum(r.confidence for r in task.results if r.success)
            consensus_confidence = total_weight / len(task.results) if task.results else 0

            # Count verdicts
            true_positives = sum(1 for r in task.results if r.output.get("verdict") == "tp")
            false_positives = sum(1 for r in task.results if r.output.get("verdict") == "fp")
            inconclusive = sum(1 for r in task.results if r.output.get("verdict") not in ("tp", "fp"))

            task.handoff = AgentHandoff(
                source_agent="consensus",
                task_type=task.task_type,
                findings={
                    "consensus_confidence": consensus_confidence,
                    "true_positive_votes": true_positives,
                    "false_positive_votes": false_positives,
                    "inconclusive_votes": inconclusive,
                    "verdict": "tp" if true_positives > false_positives else "fp",
                },
                confidence=consensus_confidence,
                summary=f"Consensus: {true_positives} TP / {false_positives} FP / {inconclusive} inconclusive",
            )

    @staticmethod
    def _resolve_tenant(task: CollaborativeTask) -> tuple[int, int]:
        """Resolve validated (organization_id, user_id) from a collaborative task."""
        org_id = (
            task.organization_id
            if task.organization_id is not None
            else task.parameters.get("organization_id")
        )
        if org_id is None:
            raise ValueError("organization_id is required on CollaborativeTask")
        uid = (
            task.user_id
            if task.user_id is not None
            else task.parameters.get("user_id", 0)
        )
        return int(org_id), int(uid or 0)

    @staticmethod
    def _merge_handoff(
        handoff: AgentHandoff, agent_output: Dict[str, Any], agent_name: str
    ) -> AgentHandoff:
        """Merge an agent's output into the accumulated handoff data.

        Args:
            handoff: Current accumulated handoff
            agent_output: Agent's output dict
            agent_name: Name of the agent

        Returns:
            Updated handoff
        """
        handoff.findings[agent_name] = agent_output.get("findings", agent_output)

        new_iocs = agent_output.get("iocs", [])
        if isinstance(new_iocs, list):
            handoff.iocs.extend(ioc for ioc in new_iocs if ioc not in handoff.iocs)

        new_hosts = agent_output.get("affected_hosts", [])
        if isinstance(new_hosts, list):
            handoff.affected_hosts.extend(h for h in new_hosts if h not in handoff.affected_hosts)

        new_timeline = agent_output.get("timeline", [])
        if isinstance(new_timeline, list):
            handoff.timeline.extend(new_timeline)

        handoff.summary += f"\n[{agent_name}] {agent_output.get('summary', '')}".strip()
        handoff.confidence = agent_output.get("confidence", handoff.confidence)
        handoff.source_agent = agent_name

        return handoff

    async def get_task(self, collaboration_id: UUID) -> Optional[CollaborativeTask]:
        """Get a collaboration task by ID.

        Args:
            collaboration_id: Collaboration task ID

        Returns:
            CollaborativeTask or None
        """
        async with self._lock:
            return self._tasks.get(collaboration_id)
