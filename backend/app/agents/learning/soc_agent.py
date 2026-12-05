"""Learning-enabled SOC Agent - Alert triage with self-improvement."""

import logging
from typing import Optional
from datetime import datetime, timezone
from uuid import uuid4

from app.agents.base.models import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentMetadata,
)
from app.agents.base.types import ExecutionStatus, AgentType, AgentCapability

from app.agents.learning.rl_agent import LearningBaseAgent
from app.agents.learning.schemas import (
    RLAction,
    ActionTypeEnum,
    RiskLevelEnum,
)

from app.tools.registry.registry import ToolRegistry
from app.memory.manager.manager import MemoryManager
from app.memory.base.models import MemorySearchQuery

logger = logging.getLogger(__name__)


class LearningSOCAgent(LearningBaseAgent):
    """
    Self-learning SOC agent for alert triage and severity scoring.

    Learns from analyst feedback to improve:
    - Tool selection (which enrichment sources work best)
    - Response speed (when to escalate vs investigate)
    - Severity scoring accuracy
    - False positive detection

    Analyst feedback shapes the agent's future decisions through
    the reward signal, making it progressively better at triage.
    """

    AGENT_TYPE = getattr(AgentType, "SOC", AgentType.BLUE_TEAM)
    AGENT_CAPABILITIES = [
        getattr(AgentCapability, 'ALERT_TRIAGE', AgentCapability.LOG_ANALYSIS),
        getattr(AgentCapability, 'SEVERITY_SCORING', AgentCapability.INCIDENT_RESPONSE),
        AgentCapability.IOC_ENRICHMENT,
        getattr(AgentCapability, 'MITRE_MAPPING', AgentCapability.THREAT_HUNTING),
    ]
    AGENT_VERSION = "2.0.0"  # 1.0.0 was non-learning

    def __init__(self, metadata: AgentMetadata):
        """Initialize learning SOC agent."""
        super().__init__(metadata)
        self.enrichment_sources = [
            "threat_intel",
            "mitre_attack",
            "wazuh_context",
            "memory_similar_alerts",
        ]
        logger.info("LearningSOCAgent initialized with RL capabilities")

    def _define_action_space(self) -> list[RLAction]:
        """
        Define SOC-specific actions.

        Returns:
            List of 256 possible actions (padded with null actions)
        """
        actions = []

        # 1. Enrichment tool selection (4 tools x 3 intensities = 12 actions)
        for source in self.enrichment_sources:
            for intensity in ["quick", "thorough", "comprehensive"]:
                actions.append(
                    RLAction(
                        action_type=ActionTypeEnum.RUN_TOOL,
                        tool_name=source,
                        tool_params={"intensity": intensity},
                        risk_level=RiskLevelEnum.LOW,
                        rationale=f"Enrich with {source} ({intensity})",
                        confidence=0.5,
                    )
                )

        # 2. Severity scoring actions (5 possible severities)
        for severity in [1, 2, 3, 4, 5]:
            actions.append(
                RLAction(
                    action_type=ActionTypeEnum.RUN_TOOL,
                    tool_name="severity_scorer",
                    tool_params={"severity": severity},
                    risk_level=RiskLevelEnum.LOW,
                    rationale=f"Score alert as severity {severity}",
                    confidence=0.5,
                )
            )

        # 3. Escalation actions
        actions.append(
            RLAction(
                action_type=ActionTypeEnum.REQUEST_ESCALATION,
                risk_level=RiskLevelEnum.MEDIUM,
                rationale="Escalate to incident response",
                confidence=0.5,
            )
        )

        # 4. Close alert
        actions.append(
            RLAction(
                action_type=ActionTypeEnum.CLOSE_ALERT,
                risk_level=RiskLevelEnum.LOW,
                rationale="Close as benign",
                confidence=0.5,
            )
        )

        # 5. Request approval
        actions.append(
            RLAction(
                action_type=ActionTypeEnum.REQUEST_APPROVAL,
                risk_level=RiskLevelEnum.MEDIUM,
                rationale="Request human review",
                confidence=0.5,
            )
        )

        # 6. Query memory for similar alerts
        actions.append(
            RLAction(
                action_type=ActionTypeEnum.QUERY_MEMORY,
                tool_name="memory",
                tool_params={"query": "similar_alerts"},
                risk_level=RiskLevelEnum.LOW,
                rationale="Search memory for similar incidents",
                confidence=0.5,
            )
        )

        # 7. Wait for more data
        actions.append(
            RLAction(
                action_type=ActionTypeEnum.WAIT_FOR_DATA,
                risk_level=RiskLevelEnum.LOW,
                rationale="Wait for additional telemetry",
                confidence=0.5,
            )
        )

        # Pad to 256 actions with null actions
        while len(actions) < 256:
            actions.append(
                RLAction(
                    action_type=ActionTypeEnum.WAIT_FOR_DATA,
                    risk_level=RiskLevelEnum.LOW,
                    rationale="No-op padding",
                    confidence=0.0,
                )
            )

        return actions[:256]

    async def _execute_action(
        self,
        action: RLAction,
        context: AgentExecutionContext,
    ) -> AgentExecutionResult:
        """Execute SOC-specific action."""
        payload = context.payload if isinstance(context.payload, dict) else {}
        meta = context.metadata if isinstance(context.metadata, dict) else {}
        decision_id = str(
            getattr(context, "decision_id", None)
            or payload.get("decision_id")
            or meta.get("decision_id")
            or uuid4()
        )
        start_time = datetime.now(timezone.utc).replace(tzinfo=None)

        try:
            # 1. Enrichment tool execution
            if action.action_type == ActionTypeEnum.RUN_TOOL:
                if action.tool_name == "severity_scorer":
                    return await self._score_severity(action, decision_id, start_time, context)
                return await self._execute_enrichment(action, decision_id, start_time, context)

            # 2. Escalation
            if action.action_type == ActionTypeEnum.REQUEST_ESCALATION:
                return self._make_result(
                    context,
                    ExecutionStatus.SUCCESS,
                    decision_id=decision_id,
                    output={"escalated": True, "reason": action.rationale},
                    started_at=start_time,
                )

            # 3. Close alert
            if action.action_type == ActionTypeEnum.CLOSE_ALERT:
                return self._make_result(
                    context,
                    ExecutionStatus.SUCCESS,
                    decision_id=decision_id,
                    output={"closed": True, "reason": action.rationale},
                    started_at=start_time,
                )

            # 4. Query memory
            if action.action_type == ActionTypeEnum.QUERY_MEMORY:
                return await self._query_memory(action, decision_id, start_time, context)

            # 5. Request approval
            if action.action_type == ActionTypeEnum.REQUEST_APPROVAL:
                return self._make_result(
                    context,
                    ExecutionStatus.SUCCESS,
                    decision_id=decision_id,
                    output={"approval_requested": True},
                    started_at=start_time,
                )

            # 6. Wait
            if action.action_type == ActionTypeEnum.WAIT_FOR_DATA:
                return self._make_result(
                    context,
                    ExecutionStatus.SUCCESS,
                    decision_id=decision_id,
                    output={"waiting": True},
                    started_at=start_time,
                )

            return self._make_result(
                context,
                ExecutionStatus.FAILED,
                decision_id=decision_id,
                error="Unknown action type",
                started_at=start_time,
            )

        except Exception as e:
            logger.error(f"Action execution failed: {str(e)}")
            return self._make_result(
                context,
                ExecutionStatus.FAILED,
                decision_id=decision_id,
                error=str(e),
                started_at=start_time,
            )

    async def _execute_enrichment(
        self,
        action: RLAction,
        decision_id: str,
        start_time: datetime,
        context: Optional[AgentExecutionContext] = None,
    ) -> AgentExecutionResult:
        """Execute enrichment tool via ToolRegistry."""
        from app.tools.base.models import ToolExecutionRequest

        tool_name = action.tool_name or "unknown"
        intensity = (action.tool_params or {}).get("intensity", "quick")

        logger.info(
            f"Enriching alert with {tool_name} ({intensity})",
            extra={"decision_id": decision_id},
        )

        try:
            registry = await ToolRegistry.get_instance()
            tool = await registry.get_tool_by_name(tool_name)
            req = ToolExecutionRequest(
                tool_name=tool_name,
                action="enrich",
                parameters={"intensity": intensity, "decision_id": decision_id},
            )
            result = await tool.execute(req)
            out_data = getattr(result, "normalized_output", None) or getattr(result, "raw_output", None) or {"findings": []}
            return self._make_result(
                context or _fallback_ctx(decision_id),
                ExecutionStatus.SUCCESS,
                decision_id=decision_id,
                output=out_data if isinstance(out_data, dict) else {"findings": out_data},
                started_at=start_time,
            )

        except Exception as e:
            logger.warning(f"Enrichment tool '{tool_name}' unavailable: {str(e)}")
            return self._make_result(
                context or _fallback_ctx(decision_id),
                ExecutionStatus.SUCCESS,
                decision_id=decision_id,
                output={"tool": tool_name, "intensity": intensity, "available": False, "findings": []},
                started_at=start_time,
            )

    async def _score_severity(
        self,
        action: RLAction,
        decision_id: str,
        start_time: datetime,
        context: Optional[AgentExecutionContext] = None,
    ) -> AgentExecutionResult:
        """Score alert severity using alert context."""
        from app.tools.base.models import ToolExecutionRequest

        severity = (action.tool_params or {}).get("severity", 3)

        logger.info(
            f"Scoring alert as severity {severity}",
            extra={"decision_id": decision_id},
        )

        try:
            registry = await ToolRegistry.get_instance()
            alerts_tool = await registry.get_tool_by_name("alert_manager")
            req = ToolExecutionRequest(
                tool_name="alert_manager",
                action="score_severity",
                parameters={"severity": severity, "decision_id": decision_id},
            )
            severity_data = await alerts_tool.execute(req)
            raw_out = getattr(severity_data, "normalized_output", None) or getattr(severity_data, "raw_output", None)
            output = raw_out if isinstance(raw_out, dict) else {"severity_score": severity, "confidence": 0.75}
        except Exception:
            output = {"severity_score": severity, "confidence": 0.75, "source": "policy"}

        return self._make_result(
            context or _fallback_ctx(decision_id),
            ExecutionStatus.SUCCESS,
            decision_id=decision_id,
            output=output,
            started_at=start_time,
        )

    async def _query_memory(
        self,
        action: RLAction,
        decision_id: str,
        start_time: datetime,
        context: Optional[AgentExecutionContext] = None,
    ) -> AgentExecutionResult:
        """Query memory for similar alerts via MemoryManager."""
        query = (action.tool_params or {}).get("query", "")
        org_scope = str(context.organization_id) if context and context.organization_id is not None else None

        logger.info(
            f"Querying memory: {query}",
            extra={"decision_id": decision_id},
        )

        try:
            from app.dependencies.memory import get_memory_manager

            memory_mgr = await get_memory_manager()
            search_query = MemorySearchQuery(query_text=query, organization_id=org_scope, limit=5)
            result = await memory_mgr.search_memory(search_query)

            return self._make_result(
                context or _fallback_ctx(decision_id),
                ExecutionStatus.SUCCESS,
                decision_id=decision_id,
                output={
                    "similar_alerts": [str(r.metadata.memory_id) for r in result.records],
                    "lessons_learned": [
                        (r.content.summary or str(r.content.raw))[:200]
                        for r in result.records
                        if r.content and (r.content.summary or r.content.raw)
                    ],
                    "total_found": result.total,
                },
                started_at=start_time,
            )

        except Exception as e:
            logger.warning(f"Memory search failed, using fallback: {str(e)}")
            return self._make_result(
                context or _fallback_ctx(decision_id),
                ExecutionStatus.SUCCESS,
                decision_id=decision_id,
                output={
                    "similar_alerts": [],
                    "lessons_learned": [],
                    "total_found": 0,
                    "fallback": True,
                },
                started_at=start_time,
            )


def _fallback_ctx(decision_id: str) -> AgentExecutionContext:
    return AgentExecutionContext(
        task_id=decision_id,
        capability=AgentCapability.LOG_ANALYSIS,
        payload={},
        organization_id=0,
        user_id=0,
        correlation_id=decision_id,
    )


# Example usage during initialization
async def create_learning_soc_agent() -> LearningSOCAgent:
    """Create and initialize learning SOC agent."""

    metadata = AgentMetadata(
        name="LearningSOCAgent",
        description="Self-learning SOC agent with RL capabilities",
        agent_type=AgentType.SOC,
        enabled=True,
        version="2.0.0",
    )

    agent = LearningSOCAgent(metadata)
    await agent.initialize()

    return agent
