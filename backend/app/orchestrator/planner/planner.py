"""Planning engine for orchestration."""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from app.agents.registry.registry import AgentRegistry
from app.orchestrator.base.models import ExecutionPlan, PlanStep
from app.orchestrator.base.types import ExecutionStrategy, TaskType
from app.rag.retrieval.retriever import MemoryRetriever

logger = logging.getLogger("ghostforge.orchestrator.planner")


class PlanningEngine:
    """Generates execution plans for orchestration tasks."""

    def __init__(
        self,
        agent_registry: AgentRegistry,
        memory_retriever: MemoryRetriever,
        feedback_store: Optional[Any] = None,
        graph_integration: Optional[Any] = None,
    ) -> None:
        """Initialize planning engine.

        Args:
            agent_registry: Registry for agent lookup and capabilities
            memory_retriever: Retriever for context (similar investigations, skills)
            feedback_store: Optional experience store for outcome learning (Phase 3)
            graph_integration: Optional knowledge graph integration (Phase 5)
        """
        self.agent_registry = agent_registry
        self.memory_retriever = memory_retriever
        self._feedback_store = feedback_store
        self._graph_integration = graph_integration
        logger.info(
            "PlanningEngine initialized",
            extra={
                "component": "orchestrator.planner",
                "graph_integration": graph_integration is not None,
            },
        )

    def set_feedback_store(self, store: Any) -> None:
        """Set or update the feedback store reference (late binding).

        Args:
            store: ExperienceStore instance for outcome learning
        """
        self._feedback_store = store
        logger.info(
            "Feedback store attached to PlanningEngine",
            extra={"component": "orchestrator.planner"},
        )

    def set_graph_integration(self, integration: Any) -> None:
        """Set or update the graph integration reference (late binding).

        Args:
            integration: GraphIntegration instance for knowledge graph context
        """
        self._graph_integration = integration
        logger.info(
            "Graph integration attached to PlanningEngine",
            extra={"component": "orchestrator.planner"},
        )

    async def retrieve_context(
        self, task_type: TaskType, description: str, context: Dict
    ) -> Dict:
        """Retrieve relevant context from memory for planning.

        If graph integration is available (Phase 5), also enriches the
        context with knowledge graph entities and relationships.

        Args:
            task_type: Type of task being planned
            description: Task description for similarity search
            context: Task context (IOCs, hostnames, etc.)

        Returns:
            Dictionary containing:
                - similar_investigations: Past similar tasks
                - relevant_skills: Proven workflows
                - threat_intelligence: Related IOCs/threats
                - graph_context: (Phase 5) Graph entities and relationships
        """
        logger.info(
            "Retrieving context for planning",
            extra={
                "task_type": task_type.value,
                "description_length": len(description),
            },
        )

        try:
            # Query RAG for similar investigations
            results = await self.memory_retriever.retrieve_relevant_memories(
                query=f"{task_type.value}: {description}",
                limit=5,
            )

            context_data = {
                "similar_investigations": [
                    {
                        "memory_id": str(r.memory_id),
                        "title": r.metadata.get("title", ""),
                        "similarity": r.similarity_score,
                    }
                    for r in results.records
                ],
                "relevant_skills": [
                    r
                    for r in results.records
                    if r.metadata.get("type") == "skill"
                ],
                "threat_intelligence": context.get("iocs", []),
            }

            # Phase 5: Enrich with knowledge graph context
            if self._graph_integration is not None:
                try:
                    graph_ctx = await self._graph_integration.enrich_planning_context(
                        task_type=task_type.value,
                        description=description,
                        max_depth=2,
                    )
                    context_data["graph_context"] = graph_ctx.to_dict()
                    context_data["graph_context_boost"] = graph_ctx.graph_confidence_boost

                    logger.info(
                        "Graph context added to planning",
                        extra={
                            "matched_entities": graph_ctx.matched_entity_count,
                            "related_entities": graph_ctx.related_entity_count,
                            "confidence_boost": graph_ctx.graph_confidence_boost,
                        },
                    )
                except Exception as ghe:
                    logger.warning(
                        "Graph context enrichment failed",
                        extra={"error": str(ghe)},
                    )
                    context_data["graph_context"] = {}
                    context_data["graph_context_boost"] = 0.0
            else:
                context_data["graph_context"] = {}
                context_data["graph_context_boost"] = 0.0

            logger.info(
                "Context retrieved",
                extra={
                    "similar_count": len(context_data["similar_investigations"]),
                    "skills_count": len(context_data["relevant_skills"]),
                },
            )

            return context_data

        except Exception as e:
            logger.error(
                f"Error retrieving context: {e}",
                extra={"error_type": type(e).__name__},
            )
            return {
                "similar_investigations": [],
                "relevant_skills": [],
                "threat_intelligence": context.get("iocs", []),
                "graph_context": {},
                "graph_context_boost": 0.0,
            }

    async def create_plan(
        self,
        task_id: UUID,
        task_type: TaskType,
        description: str,
        context: Dict,
        retrieved_context: Dict,
    ) -> ExecutionPlan:
        """Create execution plan for a task.

        Args:
            task_id: Task ID for tracing
            task_type: Type of task
            description: Task description
            context: Task context
            retrieved_context: Context retrieved from memory

        Returns:
            ExecutionPlan with decision_id, steps, confidence, etc.
        """
        logger.info(
            "Creating execution plan",
            extra={"task_type": task_type.value, "task_id": str(task_id)},
        )

        # Generate decision_id immediately
        decision_id = uuid4()
        plan_id = uuid4()

        try:
            # Select agents based on task type
            agents = await self._select_agents_for_task(task_type)

            # Generate plan steps
            steps = await self._generate_steps(
                task_type, agents, description, context
            )

            # Score the plan
            confidence, context_relevance = await self.score_plan(
                task_type, agents, retrieved_context
            )

            plan = ExecutionPlan(
                plan_id=plan_id,
                decision_id=decision_id,
                task_id=task_id,
                selected_agents=[agent.agent_id for agent in agents],
                execution_strategy=self._determine_strategy(steps),
                steps=steps,
                estimated_duration_seconds=self._estimate_duration(steps),
                confidence=confidence,
                context_relevance=context_relevance,
            )

            logger.info(
                "Execution plan created",
                extra={
                    "plan_id": str(plan_id),
                    "decision_id": str(decision_id),
                    "agent_count": len(agents),
                    "step_count": len(steps),
                    "confidence": confidence,
                },
            )

            return plan

        except Exception as e:
            logger.error(
                f"Error creating plan: {e}",
                extra={"error_type": type(e).__name__},
            )
            raise

    async def score_plan(
        self,
        task_type: TaskType,
        agents: List,
        retrieved_context: Dict,
    ) -> tuple:
        """Score a plan by relevance, agent availability, and historical outcomes.

        Uses heuristic formula (agent availability + context relevance) then
        adjusts based on historical success rates from the feedback store
        (Phase 3 Outcome Learning).

        Args:
            task_type: Type of task
            agents: Selected agents
            retrieved_context: Context retrieved from memory

        Returns:
            Tuple of (confidence, context_relevance) scores (0.0-1.0)
        """
        # Context relevance based on similar investigations found
        similar_count = len(retrieved_context.get("similar_investigations", []))
        context_relevance = min(0.95, 0.3 + (similar_count * 0.15))

        # Confidence based on agent availability and task type match
        availability_score = sum(1 for a in agents if a.is_available) / len(agents)
        confidence = (availability_score * 0.7) + (context_relevance * 0.3)

        # Phase 5: Apply graph context boost if available
        graph_boost = retrieved_context.get("graph_context_boost", 0.0)
        if graph_boost > 0:
            confidence = min(1.0, confidence + graph_boost)
            logger.debug(
                "Confidence boosted by graph context",
                extra={
                    "graph_boost": graph_boost,
                    "new_confidence": confidence,
                },
            )

        # Adjust confidence based on historical success rates (Phase 3)
        if self._feedback_store is not None:
            try:
                success_rate = await self._feedback_store.get_success_rate(
                    task_type.value
                )
                if success_rate is not None:
                    if success_rate > 0.8:
                        # Strong history: boost confidence
                        adjustment = min(0.05, (success_rate - 0.8) * 0.1)
                        confidence = min(1.0, confidence + adjustment)
                        logger.debug(
                            "Confidence boosted by historical success rate",
                            extra={
                                "task_type": task_type.value,
                                "success_rate": success_rate,
                                "adjustment": adjustment,
                            },
                        )
                    elif success_rate < 0.5:
                        # Weak history: reduce confidence
                        adjustment = min(0.1, (0.5 - success_rate) * 0.15)
                        confidence = max(0.0, confidence - adjustment)
                        logger.debug(
                            "Confidence reduced by historical success rate",
                            extra={
                                "task_type": task_type.value,
                                "success_rate": success_rate,
                                "adjustment": adjustment,
                            },
                        )
            except Exception as e:
                # Don't let feedback store errors break planning
                logger.warning(
                    "Error adjusting confidence from feedback store",
                    extra={"error": str(e)},
                )

        logger.info(
            "Plan scored",
            extra={
                "confidence": confidence,
                "context_relevance": context_relevance,
                "agent_count": len(agents),
            },
        )

        return confidence, context_relevance

    async def _select_agents_for_task(self, task_type: TaskType) -> List:
        """Select appropriate agents for task type.

        Uses the named agent lookup for specialized agents first (SOC, DFIR, Recon,
        ThreatHunter), then falls back to capability-based search for generic agents.

        Args:
            task_type: Type of task

        Returns:
            List of selected agents
        """
        # Preferred specialized agents per task type (by name)
        named_agents = {
            TaskType.ALERT: ["soc", "dfir"],
            TaskType.INVESTIGATION: ["soc", "dfir", "threat_hunter"],
            TaskType.THREAT_HUNT: ["threat_hunter", "soc"],
            TaskType.INCIDENT_RESPONSE: ["dfir", "soc"],
            TaskType.FORENSICS: ["dfir"],
            TaskType.THREAT_INTEL: ["threat_hunter"],
            TaskType.RED_TEAM: ["recon"],
            TaskType.VULNERABILITY_ASSESSMENT: ["recon"],
        }

        # Try named agents first
        preferred = named_agents.get(task_type, [])
        agents = []

        for name in preferred:
            try:
                agent = await self.agent_registry.get_agent_by_name(name)
                if agent and agent.is_available:
                    agents.append(agent)
            except Exception:
                pass

        # Fallback to capability-based search
        if not agents:
            from app.agents.base.types import AgentCapability

            capability_map = {
                TaskType.ALERT: [AgentCapability.THREAT_HUNTING, AgentCapability.INCIDENT_RESPONSE],
                TaskType.INVESTIGATION: [AgentCapability.LOG_ANALYSIS, AgentCapability.FORENSICS],
                TaskType.THREAT_HUNT: [AgentCapability.THREAT_HUNTING, AgentCapability.IOC_ENRICHMENT],
                TaskType.INCIDENT_RESPONSE: [AgentCapability.INCIDENT_RESPONSE, AgentCapability.FORENSICS],
                TaskType.FORENSICS: [AgentCapability.FORENSICS, AgentCapability.LOG_ANALYSIS],
                TaskType.THREAT_INTEL: [AgentCapability.IOC_ENRICHMENT, AgentCapability.THREAT_HUNTING],
                TaskType.RED_TEAM: [AgentCapability.ATTACK_SURFACE, AgentCapability.VULNERABILITY_SCAN],
                TaskType.VULNERABILITY_ASSESSMENT: [AgentCapability.VULNERABILITY_SCAN, AgentCapability.RECON],
            }
            required_capabilities = capability_map.get(task_type, [AgentCapability.INCIDENT_RESPONSE])
            for cap in required_capabilities:
                found = await self.agent_registry.find_agents_by_capability(
                    capability=cap, available_only=True
                )
                for a in found:
                    if a not in agents:
                        agents.append(a)

        if not agents:
            logger.warning(
                f"No agents found for task type {task_type}",
                extra={"task_type": task_type.value},
            )
            all_agents = await self.agent_registry.list_agents(enabled_only=True)
            agents = [a for a in all_agents if a.is_available]

        return agents[:3]

    async def _generate_steps(
        self,
        task_type: TaskType,
        agents: List,
        description: str,
        context: Dict,
    ) -> List[PlanStep]:
        """Generate execution steps for agents.

        Args:
            task_type: Type of task
            agents: Selected agents
            description: Task description
            context: Task context

        Returns:
            List of execution steps
        """
        steps = []

        for i, agent in enumerate(agents):
            step = PlanStep(
                step_id=uuid4(),
                agent_id=agent.agent_id,
                agent_type=agent.metadata.agent_type.value,
                description=f"Execute {agent.metadata.name} for {task_type.value}",
                required_tools=list(agent.metadata.capabilities),
                depends_on=[] if i == 0 else [steps[i - 1].step_id],
                parameters={
                    "task_type": task_type.value,
                    "description": description,
                    "context": context,
                },
                timeout_seconds=300,
            )
            steps.append(step)

        return steps

    def _determine_strategy(self, steps: List[PlanStep]) -> ExecutionStrategy:
        """Determine execution strategy based on steps.

        Args:
            steps: Plan steps

        Returns:
            ExecutionStrategy (SEQUENTIAL, PARALLEL, or HYBRID)
        """
        # If all steps have no dependencies, use PARALLEL
        if all(len(s.depends_on) == 0 for s in steps):
            return ExecutionStrategy.PARALLEL

        # If only first step has no dependencies, use SEQUENTIAL
        if len(steps[0].depends_on) == 0 and all(
            s.depends_on for s in steps[1:]
        ):
            return ExecutionStrategy.SEQUENTIAL

        # Otherwise use HYBRID
        return ExecutionStrategy.HYBRID

    def _estimate_duration(self, steps: List[PlanStep]) -> int:
        """Estimate total duration of plan.

        Args:
            steps: Plan steps

        Returns:
            Estimated duration in seconds
        """
        # If SEQUENTIAL, sum all timeouts
        # If PARALLEL, max timeout
        # Default: 300 seconds per step
        return len(steps) * 300
