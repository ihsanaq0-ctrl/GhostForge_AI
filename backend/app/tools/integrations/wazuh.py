"""Wazuh SIEM integration tool.

Connects to a self-hosted Wazuh Manager REST API.
Free and open-source (GPL-2.0).

Actions:
- fetch_alerts: Retrieve recent alerts with optional filters
- check_health: Verify API connectivity
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult


class WazuhTool(BaseIntegrationTool):
    """Tool for querying a self-hosted Wazuh SIEM Manager API."""

    TOOL_TYPE = ToolType.SIEM
    SUPPORTED_ACTIONS = ["fetch_alerts", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, base_url: str = "", api_token: str = "") -> None:
        """Initialize Wazuh tool.

        Args:
            base_url: Wazuh Manager API base URL (e.g. https://wazuh:55000)
            api_token: Wazuh API JWT token
        """
        metadata = ToolMetadata(
            name="wazuh",
            description="Wazuh SIEM integration — fetch alerts and check health",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.TOKEN,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["siem", "wazuh", "security", "free"],
            config={"base_url": base_url},
        )
        super().__init__(metadata)
        self._base_url = base_url.rstrip("/")
        self._api_token = api_token
        self._config_ok = bool(base_url and api_token)
        self._config_message = "Wazuh not configured — set WAZUH_BASE_URL and WAZUH_API_TOKEN"

    async def initialize(self) -> None:
        """Validate configuration on startup."""
        if self._config_ok:
            self._logger.info(
                "Wazuh configured",
                extra={"base_url": self._base_url},
            )

    async def _fetch_impl(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute Wazuh API calls.

        Args:
            action: 'fetch_alerts'
            parameters: Optional 'since', 'limit', 'status', 'severity' filters

        Returns:
            IntegrationResult with alerts
        """
        client = await self._get_client()

        if action == "fetch_alerts":
            params: Dict[str, Any] = {"limit": parameters.get("limit", 100)}
            if since := parameters.get("since"):
                params["timestamp"] = since
            if status := parameters.get("status"):
                params["status"] = status
            if severity := parameters.get("severity"):
                params["level"] = severity

            response = await client.get(
                f"{self._base_url}/api/v1/alerts",
                headers={"Authorization": f"Bearer {self._api_token}"},
                params=params,
            )
            response.raise_for_status()
            data = response.json()

            alerts = []
            for item in data.get("data", {}).get("items", []):
                alerts.append(
                    IntegrationAlert(
                        source="wazuh",
                        source_id=str(item.get("id", uuid4())),
                        title=item.get("rule", {}).get("description", "Wazuh Alert"),
                        description=item.get("rule", {}).get("description"),
                        severity=self._map_wazuh_level(item.get("rule", {}).get("level", 0)),
                        event_timestamp=item.get("timestamp"),
                        event_data=item,
                        mitre_tactics=[item.get("mitre", {}).get("tactic")] if item.get("mitre", {}).get("tactic") else None,
                        mitre_techniques=[item.get("mitre", {}).get("technique")] if item.get("mitre", {}).get("technique") else None,
                    )
                )

            return IntegrationResult(
                success=True,
                alerts=alerts,
                message=f"Fetched {len(alerts)} alerts from Wazuh",
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    async def _health_check_impl(self) -> Dict[str, Any]:
        """Ping Wazuh API version endpoint.

        Returns:
            Dict with status details
        """
        client = await self._get_client()
        response = await client.get(
            f"{self._base_url}/api/v1/version",
            headers={"Authorization": f"Bearer {self._api_token}"},
        )
        response.raise_for_status()

        return {
            "status": "healthy",
            "message": f"Wazuh API reachable at {self._base_url}",
            "base_url": self._base_url,
        }

    @staticmethod
    def _map_wazuh_level(level: int) -> str:
        """Map Wazuh rule level to canonical severity.

        Args:
            level: Wazuh rule level (0-15+)

        Returns:
            Severity string
        """
        if level >= 12:
            return "critical"
        if level >= 9:
            return "high"
        if level >= 6:
            return "medium"
        if level >= 3:
            return "low"
        return "info"
