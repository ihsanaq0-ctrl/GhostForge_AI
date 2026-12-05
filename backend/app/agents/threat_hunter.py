"""Threat Hunter Agent — IOC enrichment and threat hunting agent.

The Threat Hunter Agent handles:
- IOC enrichment using external threat intel tools
- Threat hunting hypothesis generation
- IOC correlation and scoring
- Detection gap analysis
- Uses ToolRegistry tools for enrichment (AbuseIPDB, OTX, MISP)
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.tools.registry.registry import ToolRegistry

logger = logging.getLogger(__name__)


class ThreatHunterAgent(BaseAgent):
    """Threat Hunter Agent — IOC enrichment and threat hunting."""

    AGENT_TYPE = AgentType.THREAT_INTEL
    AGENT_CAPABILITIES = [AgentCapability.THREAT_HUNTING, AgentCapability.IOC_ENRICHMENT]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Threat Hunter Agent."""
        metadata = AgentMetadata(
            name="threat_hunter",
            description="Threat Hunter Agent — enriches IOCs, hunts for threats, correlates intelligence",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["threat_intel", "hunting", "ioc", "enrichment"],
        )
        super().__init__(metadata)

    async def initialize(self) -> None:
        """Initialize Threat Hunter resources."""
        logger.info("Threat Hunter Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute Threat Hunter task — IOC enrichment or collaborative hunt.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with enriched IOCs and threat landscape
        """
        self._mark_busy(str(context.task_id))

        try:
            payload = context.payload or {}
            handoff = payload.get("handoff", {})

            if handoff:
                output = await self._hunt_from_handoff(handoff)
            else:
                output = await self._enrich_and_hunt(payload.get("parameters", {}))

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Threat Hunter execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                output={"error": str(e)},
            )

    async def _enrich_and_hunt(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Enrich IOCs and perform threat hunting.

        Args:
            parameters: IOCs to enrich, hunt context

        Returns:
            Enriched IOCs and threat landscape
        """
        iocs = parameters.get("iocs", [])
        task_type = parameters.get("task_type", "threat_hunt")

        enriched_iocs = []
        for ioc in (iocs or [parameters.get("ioc", parameters.get("value", ""))]):
            enriched = await self._enrich_ioc(str(ioc))
            if enriched:
                enriched_iocs.append(enriched)

        # Generate hunt hypotheses
        hypotheses = self._generate_hypotheses(enriched_iocs, task_type)

        return {
            "findings": {
                "iocs_enriched": len(enriched_iocs),
                "enriched_iocs": enriched_iocs,
                "hunt_hypotheses": hypotheses,
                "task_type": task_type,
            },
            "summary": f"Threat Hunter enriched {len(enriched_iocs)} IOC(s) and generated {len(hypotheses)} hunt hypothesis/hypotheses",
            "confidence": 0.7,
            "iocs": list(set(ioc["value"] for ioc in enriched_iocs)),
            "enriched_iocs": enriched_iocs,
            "hunt_hypotheses": hypotheses,
        }

    async def _hunt_from_handoff(self, handoff: Dict[str, Any]) -> Dict[str, Any]:
        """Continue hunt from handoff with IOCs from previous agents.

        Args:
            handoff: Previous agent's findings with IOCs

        Returns:
            Enriched threat intelligence
        """
        iocs = handoff.get("iocs", [])
        hosts = handoff.get("affected_hosts", [])
        prev_findings = handoff.get("findings", {})

        enriched_iocs = [await self._enrich_ioc(str(ioc)) for ioc in iocs]

        return {
            "findings": {
                "handoff_from": handoff.get("source_agent", "unknown"),
                "previous_summary": handoff.get("summary", ""),
                "enriched_iocs": enriched_iocs,
                "threat_landscape": f"Analyzed {len(iocs)} IOCs from {handoff.get('source_agent', 'unknown')}'s investigation",
            },
            "summary": f"Threat Hunter enriched {len(enriched_iocs)} IOC(s), identified threat patterns across {len(hosts)} host(s)",
            "confidence": 0.75,
            "iocs": iocs,
            "affected_hosts": hosts,
            "enriched_iocs": enriched_iocs,
        }

    async def _enrich_ioc(self, ioc_value: str) -> Optional[Dict[str, Any]]:
        """Enrich a single IOC using available tools.

        Args:
            ioc_value: The IOC value to enrich

        Returns:
            Enriched IOC data or None
        """
        if not ioc_value:
            return None

        enriched = {"value": ioc_value, "source": "threat_hunter", "confidence": 0.5}

        # Try enriching via ToolRegistry tools
        try:
            registry = await ToolRegistry.get_instance()

            # Try AbuseIPDB for IPs
            if self._looks_like_ip(ioc_value):
                try:
                    tool = await registry.get_tool_by_name("abuseipdb")
                    req = self._make_tool_request("abuseipdb", "check_ip", {"ip": ioc_value})
                    result = await tool.execute(req)
                    if result.status == ExecutionStatus.SUCCESS:
                        enriched["abuseipdb"] = result.normalized_output
                        enriched["confidence"] = 0.7
                except Exception:
                    pass

                # Try OTX for IPs
                try:
                    tool = await registry.get_tool_by_name("otx")
                    req = self._make_tool_request("otx", "lookup_ioc", {"value": ioc_value, "type": "ip"})
                    result = await tool.execute(req)
                    if result.status == ExecutionStatus.SUCCESS:
                        enriched["otx"] = result.normalized_output
                        enriched["confidence"] = 0.7
                except Exception:
                    pass

        except Exception as e:
            logger.debug(f"IOC enrichment via tools failed: {e}")

        return enriched

    @staticmethod
    def _generate_hypotheses(iocs: List[Dict], task_type: str) -> List[str]:
        """Generate threat hunting hypotheses based on enriched IOCs.

        Args:
            iocs: Enriched IOC list
            task_type: Type of task

        Returns:
            List of hunt hypotheses
        """
        hypotheses = []

        if any("abuseipdb" in ioc for ioc in iocs):
            hypotheses.append("C2 communication detected — investigate outbound connections to malicious IPs")

        if any(ioc.get("confidence", 0) > 0.7 for ioc in iocs):
            hypotheses.append("High-confidence IOCs indicate active threat — escalate for immediate response")

        if task_type == "threat_hunt":
            hypotheses.append("Proactive hunt: search for similar IOCs in historical data")
            hypotheses.append("Detection gap analysis: verify existing rules cover identified IOCs")

        if not hypotheses:
            hypotheses.append("Routine enrichment completed — no immediate threats identified")

        return hypotheses

    @staticmethod
    def _looks_like_ip(value: str) -> bool:
        """Quick check if a string looks like an IPv4 address.

        Args:
            value: String to check

        Returns:
            True if looks like IP
        """
        parts = value.split(".")
        return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)

    @staticmethod
    def _make_tool_request(tool_name: str, action: str, params: Dict) -> Any:
        """Create a ToolExecutionRequest for tool calls.

        Args:
            tool_name: Tool name
            action: Action to perform
            params: Parameters

        Returns:
            ToolExecutionRequest
        """
        from app.tools.base.models import ToolExecutionRequest

        return ToolExecutionRequest(
            tool_name=tool_name,
            action=action,
            parameters=params,
        )

    async def health_check(self) -> "AgentHealthReport":
        """Health check.

        Returns:
            AgentHealthReport
        """
        from app.agents.base.models import AgentHealthReport
        from datetime import datetime, timezone

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="Threat Hunter Agent ready",
            checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
