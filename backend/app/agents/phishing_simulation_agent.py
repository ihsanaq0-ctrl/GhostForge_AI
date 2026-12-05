"""Phishing Simulation Agent — Campaign management for security awareness.

The Phishing Simulation Agent handles:
- Campaign configuration (targets, template, landing page)
- Email delivery tracking via Gophish or direct SMTP
- Click/open rate analytics
- User awareness reporting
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


class PhishingSimulationAgent(BaseAgent):
    """Phishing Simulation Agent — Design, launch, and track simulated phishing."""

    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [
        AgentCapability.PHISHING,
        AgentCapability.SOCIAL_ENGINEERING,
    ]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Phishing Simulation Agent."""
        metadata = AgentMetadata(
            name="phishing_sim",
            description="PhishingSimulationAgent — designs and launches simulated phishing campaigns",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["red_team", "phishing", "social_engineering", "awareness"],
        )
        super().__init__(metadata)
        self._active_campaigns: Dict[str, Dict[str, Any]] = {}

    async def initialize(self) -> None:
        """Initialize Phishing resources."""
        logger.info("Phishing Simulation Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute phishing task.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with campaign results
        """
        self._mark_busy(str(context.task_id))
        started_at = datetime.now(timezone.utc)

        try:
            payload = context.payload or {}
            task_type = payload.get("task_type", "campaign")
            params = payload.get("parameters", {})

            if task_type == "campaign":
                output = await self._launch_campaign(params)
            elif task_type == "track":
                output = await self._track_campaign(params)
            elif task_type == "report":
                output = await self._generate_report(params)
            else:
                output = await self._launch_campaign(params)

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Phishing Simulation execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                error=str(e),
            )

    async def _launch_campaign(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Configure and launch a phishing campaign.

        Args:
            parameters: targets, template, landing_page, smtp_config

        Returns:
            Campaign launch results
        """
        targets = parameters.get("targets", [])
        template = parameters.get("template", "generic_credential")
        landing_page = parameters.get("landing_page", "generic_login")

        campaign_id = str(uuid4())[:8]
        gophish_output: Dict[str, Any] = {}
        launched = False

        # Try Gophish tool via ToolRegistry
        try:
            registry = await ToolRegistry.get_instance()
            gophish = await registry.get_tool_by_name("gophish")
            req = self._make_tool_request("gophish", "create_campaign", {
                "name": f"phish_{campaign_id}",
                "targets": targets,
                "template": template,
                "landing_page": landing_page,
            })
            result = await gophish.execute(req)
            status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
            if status_val == "success":
                gophish_output = result.normalized_output if isinstance(result.normalized_output, dict) else {}
                launched = True
                logger.info(f"Gophish campaign {campaign_id} launched via tool")
        except Exception as e:
            logger.debug(f"Gophish tool unavailable: {e}")

        campaign_record = {
            "campaign_id": campaign_id,
            "template": template,
            "landing_page": landing_page,
            "targets_count": len(targets),
            "status": "launched" if launched else "unavailable",
            "emails_sent": len(targets) if launched else 0,
            "emails_opened": 0,
            "links_clicked": 0,
            "credentials_submitted": 0,
        }
        self._active_campaigns[campaign_id] = campaign_record

        if not launched:
            return {
                "campaign_id": campaign_id,
                "template": template,
                "landing_page": landing_page,
                "targets_count": len(targets),
                "targets": targets[:10],
                "status": "unavailable",
                "gophish_result": {},
                "summary": "Phishing campaign launch unavailable: Gophish integration is not configured or reachable.",
                "confidence": 0.0,
            }

        return {
            "campaign_id": campaign_id,
            "template": template,
            "landing_page": landing_page,
            "targets_count": len(targets),
            "targets": targets[:10],
            "status": "launched",
            "gophish_result": gophish_output,
            "summary": f"Phishing campaign {campaign_id} launched with {len(targets)} target(s)",
            "confidence": 0.85,
        }

    async def _track_campaign(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Track a campaign's delivery and interaction stats."""
        campaign_id = parameters.get("campaign_id", "unknown")
        stats: Dict[str, Any] = {}
        from_gophish = False

        try:
            registry = await ToolRegistry.get_instance()
            gophish = await registry.get_tool_by_name("gophish")
            req = self._make_tool_request("gophish", "campaign_results", {"campaign_id": campaign_id})
            result = await gophish.execute(req)
            status_val = result.status.value if hasattr(result.status, "value") else str(result.status)
            if status_val == "success" and isinstance(result.normalized_output, dict):
                stats = result.normalized_output
                from_gophish = True
        except Exception:
            pass

        cached = self._active_campaigns.get(campaign_id, {})
        sent = int(stats.get("sent", stats.get("emails_sent", cached.get("emails_sent", 0))))
        opened = int(stats.get("opened", stats.get("emails_opened", cached.get("emails_opened", 0))))
        clicked = int(stats.get("clicked", stats.get("links_clicked", cached.get("links_clicked", 0))))
        submitted = int(stats.get("submitted", stats.get("credentials_submitted", cached.get("credentials_submitted", 0))))

        return {
            "campaign_id": campaign_id,
            "status": "tracked" if (from_gophish or campaign_id in self._active_campaigns) else "unavailable",
            "emails_sent": sent,
            "emails_opened": opened,
            "links_clicked": clicked,
            "credentials_submitted": submitted,
            "open_rate": round(opened / sent, 4) if sent else 0.0,
            "click_rate": round(clicked / sent, 4) if sent else 0.0,
            "summary": (
                f"Campaign {campaign_id}: {sent} sent, {opened} opened, {clicked} clicked"
                if (from_gophish or campaign_id in self._active_campaigns)
                else f"Campaign {campaign_id} tracking unavailable: Gophish integration not configured."
            ),
            "confidence": 0.85 if from_gophish else 0.0,
        }

    async def _generate_report(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Generate awareness report from tracked campaign data."""
        campaign_ids = parameters.get("campaign_ids") or list(self._active_campaigns.keys())
        tracked = [self._active_campaigns[cid] for cid in campaign_ids if cid in self._active_campaigns]

        if not tracked:
            return {
                "campaigns_analyzed": 0,
                "total_targets": 0,
                "overall_open_rate": 0.0,
                "overall_click_rate": 0.0,
                "credential_compromise_rate": 0.0,
                "status": "unavailable",
                "summary": "No campaign telemetry available — launch or sync Gophish campaigns first.",
                "recommendations": [],
            }

        total_targets = sum(int(c.get("targets_count", 0)) for c in tracked)
        total_sent = sum(int(c.get("emails_sent", 0)) for c in tracked)
        total_opened = sum(int(c.get("emails_opened", 0)) for c in tracked)
        total_clicked = sum(int(c.get("links_clicked", 0)) for c in tracked)
        total_submitted = sum(int(c.get("credentials_submitted", 0)) for c in tracked)

        return {
            "campaigns_analyzed": len(tracked),
            "total_targets": total_targets,
            "overall_open_rate": round(total_opened / total_sent, 4) if total_sent else 0.0,
            "overall_click_rate": round(total_clicked / total_sent, 4) if total_sent else 0.0,
            "credential_compromise_rate": round(total_submitted / total_sent, 4) if total_sent else 0.0,
            "status": "completed",
            "summary": f"Phishing awareness report compiled across {len(tracked)} campaign(s).",
            "recommendations": [
                "Increase security awareness training for clickers" if total_clicked else "Maintain baseline phishing resilience",
                "Enforce phishing-resistant MFA" if total_submitted else "Continue MFA enrollment verification",
            ],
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
            message="Phishing Simulation Agent ready",
            checked_at=datetime.now(timezone.utc),
        )