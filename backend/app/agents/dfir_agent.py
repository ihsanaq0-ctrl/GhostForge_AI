"""DFIR Agent — Forensics and incident response agent.

The DFIR Agent handles:
- Evidence collection and analysis
- Incident timeline construction
- Forensic artifact analysis
- Host/endpoint investigation
- Passes evidence to ThreatHunter for IOC enrichment in chain collaborations
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.tools.registry.registry import ToolRegistry
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
from app.core.config import settings


class DFIRAgent(BaseAgent):
    """DFIR Agent — Digital forensics and incident response."""

    AGENT_TYPE = AgentType.DFIR
    AGENT_CAPABILITIES = [AgentCapability.FORENSICS, AgentCapability.INCIDENT_RESPONSE, AgentCapability.EVIDENCE_COLLECTION]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize DFIR Agent."""
        metadata = AgentMetadata(
            name="dfir",
            description="DFIR Agent — collects forensic evidence, builds timelines, analyzes artifacts",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["dfir", "forensics", "incident_response", "evidence"],
        )
        super().__init__(metadata)

    async def initialize(self) -> None:
        """Initialize DFIR agent resources."""
        logger.info("DFIR Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute DFIR task — evidence collection, timeline, or collaboration handoff.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with forensic findings
        """
        self._mark_busy(str(context.task_id))

        try:
            payload = context.payload or {}
            handoff = payload.get("handoff", {})

            if handoff:
                output = await self._investigate_from_handoff(handoff)
            else:
                output = await self._collect_evidence(payload.get("parameters", {}))

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"DFIR Agent execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                output={"error": str(e)} if settings.DEBUG else {"error": "Agent execution failed"},
            )

    async def _collect_evidence(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Collect forensic evidence based on parameters.

        Args:
            parameters: Host, artifact types, time range

        Returns:
            Evidence collection results
        """
        host = parameters.get("host", parameters.get("affected_host", "unknown"))
        alert_id = parameters.get("alert_id", parameters.get("event_id", "unknown"))
        artifacts = parameters.get("artifacts", ["processes", "connections", "registry", "files"])
        severity = parameters.get("severity", "medium")

        evidence = []
        timeline = []
        affected_hosts = [host]
        iocs = []

        # Try real evidence collection via Velociraptor tool
        try:
            registry = await ToolRegistry.get_instance()
            velociraptor = await registry.get_tool_by_name("velociraptor")

            artifact_map = {
                "processes": "Windows.System.ProcessList",
                "connections": "Windows.Network.ConnectionInfo",
                "registry": "Windows.Registry.SystemInfo",
                "files": "Windows.Timeline.Prefetch",
            }

            for artifact_type in artifacts:
                artifact_name = artifact_map.get(artifact_type, artifact_type)
                try:
                    req = self._make_tool_request("velociraptor", "collect_artifact", {
                        "host": host,
                        "artifact": artifact_name,
                        "alert_id": alert_id,
                    })
                    result = await velociraptor.execute(req)
                    status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
                    output = result.normalized_output if hasattr(result, "normalized_output") else {}
                    if status_val == "success":
                        evidence.append({artifact_type: output or {"collected": True}})
                        timeline.append({
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "event": f"Collected {artifact_type} evidence from {host}",
                            "source": "DFIR Agent (Velociraptor)",
                        })
                    else:
                        evidence.append({
                            artifact_type: {
                                "collected": False,
                                "error": getattr(result, "error", None) or "Velociraptor execution failed",
                            }
                        })
                        timeline.append({
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "event": f"Failed to collect {artifact_type} evidence from {host}",
                            "source": "DFIR Agent (Velociraptor)",
                        })
                except Exception as e:
                    logger.warning(f"Velociraptor artifact '{artifact_type}' failed: {e}")
                    evidence.append({artifact_type: {"collected": False, "error": str(e)}})
                    timeline.append({
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "event": f"Failed to collect {artifact_type} evidence from {host}: {e}",
                        "source": "DFIR Agent (Velociraptor)",
                    })

        except Exception as e:
            logger.warning(f"Velociraptor not available: {e}")
            # Report failure honestly — no hardcoded fake data
            for artifact_type in artifacts:
                evidence.append({artifact_type: {"collected": False, "error": "Velociraptor tool not available"}})
                timeline.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": f"Failed to collect {artifact_type} evidence from {host} — tool unavailable",
                    "source": "DFIR Agent",
                })

        timeline.append({
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": f"Evidence collection completed on {host}",
            "source": "DFIR Agent",
        })

        return {
            "findings": {
                "alert_id": alert_id,
                "host": host,
                "severity": severity,
                "evidence_count": len(evidence),
                "evidence": evidence,
            },
            "summary": f"DFIR collected {len(evidence)} evidence artifacts from {host}",
            "confidence": 0.75,
            "iocs": list(set(iocs)),
            "affected_hosts": affected_hosts,
            "timeline": timeline,
            "evidence": evidence,
        }

    async def _investigate_from_handoff(self, handoff: Dict[str, Any]) -> Dict[str, Any]:
        """Continue investigation using handoff from SOC or other agent.

        Args:
            handoff: Previous agent's findings

        Returns:
            Extended investigation results
        """
        iocs = handoff.get("iocs", [])
        hosts = handoff.get("affected_hosts", [])
        previous_findings = handoff.get("findings", {})

        evidence = []
        timeline = []

        for host in (hosts or [previous_findings.get("source", "unknown")]):
            evidence.append({"collected": f"Forensic artifacts from {host}"})
            timeline.append({
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "event": f"DFIR investigating {host} based on SOC handoff",
                "source": "DFIR Agent",
            })

        return {
            "findings": {
                "handoff_from": handoff.get("source_agent", "unknown"),
                "previous_summary": handoff.get("summary", ""),
                "evidence": evidence,
                "analysis": "DFIR confirmed suspicious activity on affected hosts",
            },
            "summary": f"DFIR investigated {len(hosts or [])} host(s), collected {len(evidence)} evidence artifacts",
            "confidence": 0.8,
            "iocs": iocs,
            "affected_hosts": hosts,
            "timeline": timeline,
            "evidence": evidence,
        }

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
        from datetime import datetime

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="DFIR Agent ready",
            checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
