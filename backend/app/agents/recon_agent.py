"""Recon Agent — Asset discovery and attack surface mapping agent.

The Recon Agent handles:
- Asset discovery and enumeration
- Service and port detection
- Attack surface mapping
- Network reconnaissance
- Passes discovered assets to other agents for further investigation
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.tools.registry.registry import ToolRegistry

logger = logging.getLogger(__name__)


class ReconAgent(BaseAgent):
    """Recon Agent — Asset discovery and attack surface mapping."""

    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [AgentCapability.RECON, AgentCapability.ATTACK_SURFACE]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Recon Agent."""
        metadata = AgentMetadata(
            name="recon",
            description="Recon Agent — discovers assets, maps attack surface, enumerates services",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["red_team", "recon", "discovery", "attack_surface"],
        )
        super().__init__(metadata)

    async def initialize(self) -> None:
        """Initialize Recon agent resources."""
        logger.info("Recon Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute Recon task — asset discovery or collaboration handoff.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with discovered assets
        """
        self._mark_busy(str(context.task_id))

        try:
            payload = context.payload or {}
            handoff = payload.get("handoff", {})
            organization_id = context.organization_id

            if handoff:
                output = await self._deepen_recon(handoff)
            else:
                output = await self._discover_assets(payload.get("parameters", {}), organization_id)

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Recon Agent execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                output={"error": str(e)},
            )

    async def _discover_assets(self, parameters: Dict[str, Any],
                               organization_id: int = 0) -> Dict[str, Any]:
        """Discover assets based on target scope.

        Args:
            parameters: Target domains, IPs, scope
            organization_id: Organization ID for Rules of Engagement check

        Returns:
            Discovered assets and services
        """
        target = parameters.get("target", parameters.get("domain", parameters.get("ip", "unknown")))
        scope = parameters.get("scope", parameters.get("range", "internal"))
        ports = parameters.get("ports", [80, 443, 22, 3389, 8080, 8443])

        discovered = []
        open_ports = []

        # ── Rules of Engagement check (fail-closed) ──────────────────────
        if not organization_id:
            return {
                "findings": {
                    "target": target,
                    "error": "Organization context is required to verify Rules of Engagement.",
                },
                "summary": f"Target {target} blocked: organization context required for RoE check.",
                "confidence": 1.0,
                "affected_hosts": [],
                "open_ports": [],
            }

        try:
            from app.repositories.rules_of_engagement import RuleOfEngagementRepository
            from app.db.session import AsyncSessionLocal

            async with AsyncSessionLocal() as session:
                roe_repo = RuleOfEngagementRepository(session)
                approved = await roe_repo.is_target_approved(organization_id, target)
                if not approved:
                    logger.warning(
                        f"Target {target} is NOT approved by Rules of Engagement (org {organization_id})"
                    )
                    return {
                        "findings": {
                            "target": target,
                            "error": f"Target {target} is not approved in the Rules of Engagement.",
                        },
                        "summary": f"Target {target} is not approved in the Rules of Engagement.",
                        "confidence": 1.0,
                        "affected_hosts": [],
                        "open_ports": [],
                    }
                logger.info(f"Target {target} is approved by Rules of Engagement (org {organization_id})")
        except Exception as e:
            logger.error(f"RoE verification failed (failing closed): {e}")
            return {
                "findings": {
                    "target": target,
                    "error": f"Rules of Engagement verification unavailable: {e}",
                },
                "summary": f"Target {target} blocked: RoE verification unavailable.",
                "confidence": 1.0,
                "affected_hosts": [],
                "open_ports": [],
            }

        # Try real recon via ToolRegistry (nmap/nuclei)
        try:
            registry = await ToolRegistry.get_instance()
            for tool_name, tool_action in (("nmap", "quick_scan"), ("nuclei", "scan_target")):
                try:
                    tool = await registry.get_tool_by_name(tool_name)
                    req = self._make_tool_request(tool_name, tool_action, {
                        "target": target,
                        "ports": ports,
                        "scope": scope,
                    })
                    result = await tool.execute(req)
                    status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
                    if status_val != "success":
                        continue
                    output = result.normalized_output if hasattr(result, 'normalized_output') else {}
                    if isinstance(output, dict):
                        assets = output.get("assets", output.get("hosts", []))
                        discovered.extend(assets if isinstance(assets, list) else [assets])
                        ports_found = output.get("ports", output.get("open_ports", []))
                        open_ports.extend(ports_found if isinstance(ports_found, list) else [])
                except Exception as e:
                    logger.debug(f"Recon tool '{tool_name}' not available: {e}")

        except Exception:
            logger.debug("ToolRegistry not available for recon")

        # Fallback if no tools returned results — return honest empty result
        if not discovered:
            logger.warning(f"No recon tools produced results for {target} — returning empty discovery")

        return {
            "findings": {
                "target": target,
                "scope": scope,
                "assets_discovered": len(discovered),
                "assets": discovered,
                "open_ports": open_ports,
                "ports_scanned": ports,
            },
            "summary": f"Recon discovered {len(discovered)} assets with {len(open_ports)} open port(s) for {target}",
            "confidence": 0.7,
            "discovered_assets": [a.get("host", str(a)) for a in discovered],
            "affected_hosts": [a.get("host", str(a)) for a in discovered],
            "open_ports": open_ports,
        }

    async def _deepen_recon(self, handoff: Dict[str, Any]) -> Dict[str, Any]:
        """Continue recon from handoff data.

        Args:
            handoff: Previous agent's findings

        Returns:
            Extended recon results
        """
        # Propagate verified handoff hosts without inventing synthetic IPs or subdomains
        hosts = [str(h) for h in handoff.get("affected_hosts", []) if h]
        iocs = handoff.get("iocs", [])

        return {
            "findings": {
                "handoff_from": handoff.get("source_agent", "unknown"),
                "additional_assets": [],
                "total_enumerated": len(hosts),
            },
            "status": "unavailable" if not hosts else "handoff_received",
            "summary": (
                f"Recon received {len(hosts)} handoff host(s); no additional enumeration tool executed."
            ),
            "confidence": 0.0 if not hosts else 0.5,
            "affected_hosts": hosts,
            "iocs": iocs,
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
            message="Recon Agent ready",
            checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
