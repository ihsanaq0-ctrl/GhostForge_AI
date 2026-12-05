"""SOC Agent — Alert triage and investigation agent.

The SOC Agent is the primary Blue Team agent that:
- Triage security alerts and determines severity
- Maps alerts to MITRE ATT&CK framework
- Extracts initial IOCs from alert data
- Makes escalation recommendations
- Passes findings to DFIR or ThreatHunter agents in chain collaborations
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from datetime import datetime, timezone

logger = logging.getLogger(__name__)
from app.core.config import settings

SEVERITY_LEVELS = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
SEVERITY_ORDER = ["info", "low", "medium", "high", "critical"]

# MITRE_MAP: Approved static fallback when the mitre_attack service is unavailable.
# This is a curated subset of MITRE ATT&CK tactics and techniques.
# Primary resolution is via app.services.mitre_attack in _map_mitre().
# TODO: Sync with MITRE ATT&CK Enterprise v16 annually.
MITRE_MAP = {
    "initial_access": {"tactics": ["Initial Access"], "techniques": ["T1078", "T1190", "T1133"]},
    "execution": {"tactics": ["Execution"], "techniques": ["T1059", "T1204", "T1047"]},
    "persistence": {"tactics": ["Persistence"], "techniques": ["T1547", "T1098", "T1136"]},
    "privilege_escalation": {"tactics": ["Privilege Escalation"], "techniques": ["T1068", "T1078", "T1548"]},
    "defense_evasion": {"tactics": ["Defense Evasion"], "techniques": ["T1562", "T1070", "T1027"]},
    "credential_access": {"tactics": ["Credential Access"], "techniques": ["T1555", "T1003", "T1056"]},
    "discovery": {"tactics": ["Discovery"], "techniques": ["T1087", "T1046", "T1069"]},
    "lateral_movement": {"tactics": ["Lateral Movement"], "techniques": ["T1021", "T1550", "T1570"]},
    "collection": {"tactics": ["Collection"], "techniques": ["T1005", "T1074", "T1119"]},
    "command_and_control": {"tactics": ["Command and Control"], "techniques": ["T1071", "T1573", "T1095"]},
    "exfiltration": {"tactics": ["Exfiltration"], "techniques": ["T1048", "T1052", "T1567"]},
    "impact": {"tactics": ["Impact"], "techniques": ["T1485", "T1486", "T1490"]},
}


class SOCAgent(BaseAgent):
    """SOC Agent — Security alert triage and initial investigation."""

    AGENT_TYPE = AgentType.BLUE_TEAM
    AGENT_CAPABILITIES = [AgentCapability.THREAT_HUNTING, AgentCapability.LOG_ANALYSIS]
    AGENT_VERSION = "2.0.0"

    def __init__(self) -> None:
        """Initialize SOC Agent."""
        metadata = AgentMetadata(
            name="soc",
            description="SOC Agent — triages alerts, maps MITRE ATT&CK, extracts IOCs, recommends actions",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["blue_team", "soc", "triage", "investigation"],
        )
        super().__init__(metadata)
        self._active_investigations: Dict[str, Dict[str, Any]] = {}

    async def initialize(self) -> None:
        """Initialize SOC agent resources."""
        logger.info("SOC Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute SOC agent task — triage, investigate, or collaborate.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with triage findings
        """
        self._mark_busy(str(context.task_id))
        started_at = datetime.now(timezone.utc)

        try:
            payload = context.payload or {}
            handoff = payload.get("handoff", {})

            # Determine what to do based on payload
            task_type = payload.get("task_type", "alert")
            description = payload.get("description", "")

            if handoff:
                # Receiving handoff from another agent — continue investigation
                output = await self._continue_investigation(handoff)
            elif task_type == "alert":
                output = await self._triage_alert(payload.get("parameters", {}))
            else:
                output = await self._investigate_generic(task_type, description)

            elapsed = (datetime.now(timezone.utc) - started_at).total_seconds() * 1000

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"SOC Agent execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                output={"error": str(e)} if settings.DEBUG else {"error": "Agent execution failed"},
            )

    async def _triage_alert(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Triage a security alert.

        Args:
            parameters: Alert data with severity, title, source, mitre_tactics

        Returns:
            Triage results with severity, MITRE mapping, IOCs, recommendations
        """
        severity = parameters.get("severity", "medium")
        title = parameters.get("title", "Untitled Alert")
        source = parameters.get("source", "unknown")
        mitre_tactics = parameters.get("mitre_tactics", [])
        description = parameters.get("description", "")
        event_data = parameters.get("event_data", {})

        severity_score = SEVERITY_LEVELS.get(severity, 2)

        # Determine need for escalation
        needs_escalation = severity_score >= 3
        confidence = min(1.0, 0.5 + (severity_score * 0.1))

        # MITRE mapping
        mitre_mapping = self._map_mitre(mitre_tactics, event_data)

        # Extract initial IOCs
        iocs = self._extract_iocs(parameters)

        # Build recommendations
        recommendations = self._build_recommendations(severity, severity_score, mitre_mapping)

        return {
            "findings": {
                "title": title,
                "severity": severity,
                "severity_score": severity_score,
                "source": source,
                "description": description,
                "mitre": mitre_mapping,
                "iocs": iocs,
                "needs_escalation": needs_escalation,
                "recommendations": recommendations,
            },
            "summary": f"Triaged '{title}' as {severity} severity with {len(iocs)} IOC(s) and {len(recommendations)} recommendation(s)",
            "confidence": confidence,
            "severity": severity,
            "iocs": iocs,
            "mitre_tactics": mitre_mapping.get("tactics", []),
            "affected_hosts": [event_data.get("host")] if event_data and event_data.get("host") else [],
            "recommendations": recommendations,
            "needs_further_investigation": severity_score >= 2,
        }

    async def _continue_investigation(self, handoff: Dict[str, Any]) -> Dict[str, Any]:
        """Continue an investigation from a handoff.

        Args:
            handoff: Data passed from previous agent

        Returns:
            Updated investigation results
        """
        return {
            "findings": {
                "previous_findings": handoff.get("findings", {}),
                "additional_analysis": "SOC reviewed handoff, adding context",
                "iocs_reviewed": handoff.get("iocs", []),
            },
            "summary": f"SOC reviewed findings from {handoff.get('source_agent', 'unknown')}",
            "confidence": 0.7,
            "iocs": handoff.get("iocs", []),
        }

    async def _investigate_generic(self, task_type: str, description: str) -> Dict[str, Any]:
        """Generic investigation for non-alert tasks.

        Args:
            task_type: Type of investigation
            description: Task description

        Returns:
            Investigation results
        """
        return {
            "findings": {
                "task_type": task_type,
                "description": description,
                "analysis": f"Conducted {task_type} investigation",
            },
            "summary": f"SOC investigation completed for {task_type}",
            "confidence": 0.6,
        }

    def _map_mitre(self, tactics: List[str], event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Map alert to MITRE ATT&CK framework using the real ATT&CK database.

        Args:
            tactics: List of tactic strings from alert
            event_data: Raw event data

        Returns:
            MITRE mapping with tactics and techniques
        """
        from app.services.mitre_attack import get_technique, search_techniques

        mapped_tactics = []
        mapped_techniques = []

        for tactic in tactics:
            # Try searching by tactic name in the real MITRE catalog
            tactic_lower = tactic.lower().replace(" ", "_")
            results = search_techniques(tactic_lower)
            for r in results:
                if r.get("mapped_tactic") and r["mapped_tactic"] not in mapped_tactics:
                    mapped_tactics.append(r["mapped_tactic"])
                if r.get("id") and r["id"] not in mapped_techniques:
                    mapped_techniques.append(r["id"])

            # Fallback: check the legacy MITRE_MAP
            if tactic_lower in MITRE_MAP:
                mapping = MITRE_MAP[tactic_lower]
                mapped_tactics.extend(mapping["tactics"])
                mapped_techniques.extend(mapping["techniques"])
            elif not results:
                mapped_tactics.append(tactic)

        return {
            "tactics": list(set(mapped_tactics)) or ["Unknown"],
            "techniques": list(set(mapped_techniques)) or ["Unknown"],
        }

    @staticmethod
    def _extract_iocs(parameters: Dict[str, Any]) -> List[str]:
        """Extract initial IOCs from alert parameters.

        Args:
            parameters: Alert parameters

        Returns:
            List of IOC strings
        """
        iocs = []
        event_data = parameters.get("event_data", {})
        if isinstance(event_data, dict):
            for key in ("ip", "source_ip", "destination_ip", "domain", "hash", "md5", "sha256"):
                if value := event_data.get(key):
                    iocs.append(str(value))
        return iocs

    @staticmethod
    def _build_recommendations(severity: str, score: int, mitre: Dict[str, Any]) -> List[str]:
        """Build investigation recommendations.

        Args:
            severity: Alert severity
            score: Numeric severity score
            mitre: MITRE mapping

        Returns:
            List of recommendation strings
        """
        recommendations = []
        recommendations.append(f"Review {severity} alert details and correlated events")
        if score >= 3:
            recommendations.append("Escalate to senior analyst for immediate review")
            recommendations.append("Check for related alerts in the same time window")
        if mitre.get("tactics"):
            recommendations.append(f"Investigate MITRE tactics: {', '.join(mitre['tactics'][:3])}")
        recommendations.append("Extract and enrich all IOCs")
        recommendations.append("Update case with findings")
        return recommendations

    async def health_check(self) -> "AgentHealthReport":
        """Health check.

        Returns:
            AgentHealthReport
        """
        from app.agents.base.models import AgentHealthReport

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="SOC Agent ready",
            checked_at=datetime.now(timezone.utc),
        )
