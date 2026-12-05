"""Red Team Agent — Penetration testing orchestrator.

The Red Team Agent handles:
- Multi-phase penetration test planning and execution
- Vulnerability verification (not just scan — confirm exploitation path)
- Exploitation workflow management
- Findings reporting with evidence and remediation
- Coordinates with other red team sub-agents (phishing, C2, payload)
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

PHASE_TEMPLATES = {
    "recon": {
        "title": "Reconnaissance",
        "description": "Passive and active information gathering",
        "steps": ["whois", "dns_enum", "subdomain_discovery", "technology_fingerprint"],
    },
    "scanning": {
        "title": "Scanning & Enumeration",
        "description": "Port scanning, service detection, vulnerability scanning",
        "steps": ["port_scan", "service_detect", "vuln_scan", "banner_grab"],
    },
    "verification": {
        "title": "Vulnerability Verification",
        "description": "Confirm vulnerabilities are exploitable",
        "steps": ["verify_auth_bypass", "verify_injection", "verify_misconfig"],
    },
    "exploitation": {
        "title": "Exploitation",
        "description": "Gain and maintain access",
        "steps": ["exploit", "post_exploit", "lateral_move", "privilege_escalate"],
    },
    "reporting": {
        "title": "Reporting",
        "description": "Document findings, evidence, and remediation",
        "steps": ["compile_findings", "collect_evidence", "write_report"],
    },
}


class RedTeamAgent(BaseAgent):
    """Red Team Agent — Penetration testing orchestrator."""

    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [
        AgentCapability.RECON,
        AgentCapability.VULNERABILITY_SCAN,
        AgentCapability.VULNERABILITY_VERIFICATION,
        AgentCapability.EXPLOITATION,
    ]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Red Team Agent."""
        metadata = AgentMetadata(
            name="red_team",
            description="Red Team Agent — plans and executes multi-phase penetration tests",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["red_team", "pentest", "offensive", "exploitation"],
        )
        super().__init__(metadata)
        self._active_campaigns: Dict[str, Dict[str, Any]] = {}

    async def initialize(self) -> None:
        """Initialize Red Team resources."""
        logger.info("Red Team Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute red team task — campaign or handoff.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with findings
        """
        self._mark_busy(str(context.task_id))
        started_at = datetime.now(timezone.utc)
        organization_id = context.organization_id

        try:
            payload = context.payload or {}
            handoff = payload.get("handoff", {})

            if handoff:
                output = await self._continue_campaign(handoff)
            else:
                task_type = payload.get("task_type", "campaign")
                params = payload.get("parameters", {})
                params["organization_id"] = organization_id
                if task_type == "campaign":
                    output = await self._run_campaign(params)
                elif task_type == "verify":
                    output = await self._verify_vulnerability(params)
                elif task_type == "exploit":
                    output = await self._execute_exploit(params)
                else:
                    output = await self._run_campaign(params)

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Red Team execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                error=str(e),
            )

    async def _run_campaign(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Run a multi-phase penetration test campaign.

        Args:
            parameters: target, phases, scope

        Returns:
            Campaign results with phase-by-phase findings
        """
        target = parameters.get("target", "unknown")
        phases = parameters.get("phases", list(PHASE_TEMPLATES.keys()))
        scope = parameters.get("scope", {})

        campaign_id = str(uuid4())[:8]
        results = []
        all_findings = []

        for phase_name in phases:
            template = PHASE_TEMPLATES.get(phase_name)
            if not template:
                continue

            logger.info(f"Campaign {campaign_id}: starting phase {phase_name} on {target}")

            # Try ToolRegistry for each phase (propagate top-level organization_id)
            org_id = parameters.get("organization_id") or (
                scope.get("organization_id", 0) if isinstance(scope, dict) else 0
            )
            phase_results = await self._execute_phase(phase_name, target, scope, org_id)
            results.append({
                "phase": phase_name,
                "title": template["title"],
                "steps_completed": len(phase_results),
                "results": phase_results,
            })
            for r in phase_results:
                if r.get("finding"):
                    all_findings.append(r["finding"])

        return {
            "campaign_id": campaign_id,
            "target": target,
            "phases_executed": len(results),
            "phase_results": results,
            "total_findings": len(all_findings),
            "findings": all_findings,
            "summary": f"Red Team campaign {campaign_id} on {target}: {len(results)} phases, {len(all_findings)} finding(s)",
            "confidence": 0.7,
        }

    async def _execute_phase(self, phase: str, target: str, scope: Dict,
                             organization_id: int = 0) -> List[Dict]:
        """Execute a single campaign phase via ToolRegistry.

        Args:
            phase: Phase name (recon, scanning, verification, exploitation)
            target: Target identifier
            scope: Scope parameters
            organization_id: Organization ID for Rules of Engagement check

        Returns:
            List of step results
        """
        # ── Rules of Engagement check (fail-closed) ──────────────────────
        if not organization_id:
            return [{
                "tool": "RoE_check",
                "status": "blocked",
                "data": {
                    "error": f"Organization context required to verify Rules of Engagement for phase '{phase}'.",
                },
            }]

        try:
            from app.repositories.rules_of_engagement import RuleOfEngagementRepository
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                roe_repo = RuleOfEngagementRepository(session)
                approved = await roe_repo.is_target_approved(organization_id, target)
                if not approved:
                    logger.warning(
                        f"Target {target} is NOT approved by Rules of Engagement "
                        f"(org {organization_id}) — phase {phase} blocked"
                    )
                    return [{
                        "tool": "RoE_check",
                        "status": "blocked",
                        "data": {
                            "error": f"Target {target} is not approved in the Rules of Engagement."
                        },
                    }]
                logger.info(
                    f"Target {target} approved by RoE (org {organization_id}) — phase {phase}"
                )
        except Exception as e:
            logger.error(f"RoE verification failed (failing closed) for phase {phase}: {e}")
            return [{
                "tool": "RoE_check",
                "status": "blocked",
                "data": {
                    "error": f"Rules of Engagement verification unavailable: {e}",
                },
            }]

        results = []
        tool_map = {
            "recon": [("nmap", "quick_scan")],
            "scanning": [("nmap", "quick_scan"), ("nuclei", "scan_target")],
            "verification": [("nuclei", "scan_target")],
            "exploitation": [],
            "reporting": [],
        }

        tool_specs = tool_map.get(phase, [])
        for tool_name, tool_action in tool_specs:
            try:
                registry = await ToolRegistry.get_instance()
                tool = await registry.get_tool_by_name(tool_name)
                req = self._make_tool_request(tool_name, tool_action, {
                    "target": target,
                    "scope": scope,
                })
                result = await tool.execute(req)
                status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
                output = result.normalized_output if hasattr(result, "normalized_output") else {}
                results.append({
                    "tool": tool_name,
                    "status": "success" if status_val == "success" else "failed",
                    "data": output if status_val == "success" else {"error": result.error},
                })
            except Exception as e:
                logger.debug(f"Tool {tool_name} unavailable for phase {phase}: {e}")
                results.append({"tool": tool_name, "status": "skipped", "data": {}})

        # Fallback: generate phase-specific findings
        if not any(r["status"] == "success" for r in results):
            fallback = self._fallback_phase(phase, target)
            results.append(fallback)

        return results

    async def _verify_vulnerability(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Verify a suspected vulnerability is exploitable.

        Args:
            parameters: vuln_type, target, evidence

        Returns:
            Verification result
        """
        vuln_type = parameters.get("vuln_type", "unknown")
        target = parameters.get("target", "unknown")

        verification_steps = {
            "sqli": ["test_injection_points", "confirm_data_exfil", "test_error_based"],
            "xss": ["test_reflected", "test_stored", "test_dom_based"],
            "rce": ["test_command_injection", "test_file_upload", "test_deserialization"],
            "auth_bypass": ["test_horizontal", "test_vertical", "test_session_fixation"],
            "misconfig": ["test_default_creds", "test_exposed_endpoints", "test_permissions"],
        }

        steps = verification_steps.get(vuln_type, ["generic_verify"])
        step_results = []

        for step in steps:
            step_results.append({"step": step, "result": "unavailable", "verified": False})

        return {
            "vulnerability_type": vuln_type,
            "target": target,
            "verified": False,
            "status": "unavailable",
            "steps_performed": len(step_results),
            "steps": step_results,
            "summary": (
                f"Verification of {vuln_type} on {target} unavailable: "
                "no approved executor is configured (Phase 4 required)."
            ),
            "confidence": 0.0,
        }

    async def _execute_exploit(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Execute an exploitation workflow against a verified target.

        Args:
            parameters: target, vuln_type, technique

        Returns:
            Exploitation result
        """
        target = parameters.get("target", "unknown")
        vuln_type = parameters.get("vuln_type", "unknown")
        technique = parameters.get("technique", "auto")

        logger.info(f"Exploit request received: {technique} against {target} ({vuln_type}) — no executor available")

        return {
            "target": target,
            "vulnerability": vuln_type,
            "technique": technique,
            "exploitation_attempted": False,
            "access_gained": False,
            "status": "unavailable",
            "summary": (
                f"Exploitation of {vuln_type} on {target} unavailable: "
                "no approved executor is configured (Phase 4 required)."
            ),
            "confidence": 0.0,
        }

    async def _continue_campaign(self, handoff: Dict[str, Any]) -> Dict[str, Any]:
        """Continue a campaign from a handoff.

        Args:
            handoff: Previous agent's findings

        Returns:
            Extended campaign results
        """
        return {
            "findings": {
                "handoff_from": handoff.get("source_agent", "unknown"),
                "previous_findings": handoff.get("findings", {}),
                "additional_analysis": "Red Team reviewed handoff, continuing campaign",
            },
            "summary": f"Red Team continuing from {handoff.get('source_agent', 'unknown')}",
            "confidence": 0.75,
        }

    @staticmethod
    def _fallback_phase(phase: str, target: str) -> Dict:
        """Generate deterministic phase results when tools aren't available.

        Args:
            phase: Phase name
            target: Target identifier

        Returns:
            Fallback step result
        """
        # Tools are unavailable — return truthful status instead of fabricated findings.
        return {
            "tool": "fallback",
            "status": "unavailable",
            "data": {
                "message": f"No tools available for phase '{phase}' on target '{target}'.",
            },
        }

    @staticmethod
    def _make_tool_request(tool_name: str, action: str, params: Dict) -> Any:
        """Create a ToolExecutionRequest for tool calls."""
        from app.tools.base.models import ToolExecutionRequest

        return ToolExecutionRequest(
            tool_name=tool_name,
            action=action,
            parameters=params,
        )

    async def health_check(self) -> "AgentHealthReport":
        """Health check."""
        from app.agents.base.models import AgentHealthReport

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="Red Team Agent ready",
            checked_at=datetime.now(timezone.utc),
        )