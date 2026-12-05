"""MISP Threat Intelligence integration tool.

Connects to a self-hosted MISP instance REST API.
Free and open-source (AGPL-3.0).

Actions:
- lookup_ioc: Search MISP events for a given IOC value
- fetch_events: Retrieve recent MISP events
- health_check: Verify API connectivity
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from tenacity import retry, stop_after_attempt, wait_exponential

from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult


class MISPTool(BaseIntegrationTool):
    """Tool for querying a self-hosted MISP threat intelligence instance."""

    TOOL_TYPE = ToolType.THREAT_INTEL
    SUPPORTED_ACTIONS = ["lookup_ioc", "fetch_events", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        """Initialize MISP tool.

        Args:
            base_url: MISP base URL (e.g. https://misp.local)
            api_key: MISP API key
        """
        metadata = ToolMetadata(
            name="misp",
            description="MISP Threat Intelligence integration â€” IOC lookup and event search",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.API_KEY,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["threat_intel", "misp", "ioc", "free"],
            config={"base_url": base_url},
        )
        super().__init__(metadata)
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._config_ok = bool(base_url and api_key)
        self._config_message = "MISP not configured â€” set MISP_BASE_URL and MISP_API_KEY"

    async def initialize(self) -> None:
        """Validate configuration on startup."""
        if self._config_ok:
            self._logger.info(
                "MISP configured",
                extra={"base_url": self._base_url},
            )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _fetch_impl(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute MISP API calls.

        Args:
            action: 'lookup_ioc', 'fetch_events'
            parameters: Action-specific parameters

        Returns:
            IntegrationResult
        """
        client = await self._get_client()
        headers = {
            "Authorization": self._api_key,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        if action == "lookup_ioc":
            ioc_value = parameters.get("value", "")
            ioc_type = parameters.get("type", "")

            search_body = {
                "returnFormat": "json",
                "value": ioc_value,
                "type": ioc_type,
            }
            response = await client.post(
                f"{self._base_url}/events/restSearch",
                headers=headers,
                json=search_body,
            )
            response.raise_for_status()
            data = response.json()

            alerts = []
            for event in data.get("response", []):
                event_data = event.get("Event", event)
                alerts.append(
                    IntegrationAlert(
                        source="misp",
                        source_id=str(event_data.get("id", uuid4())),
                        title=event_data.get("info", "MISP Event"),
                        description=f"MISP event containing IOC: {ioc_value}",
                        severity=self._map_misp_threat_level(event_data.get("threat_level_id", "3")),
                        event_timestamp=event_data.get("timestamp"),
                        event_data=event_data,
                        mitre_tactics=event_data.get("galaxy", []) if "galaxy" in event_data else None,
                    )
                )

            return IntegrationResult(
                success=True,
                alerts=alerts,
                message=f"Found {len(alerts)} MISP events matching '{ioc_value}'",
            )

        if action == "fetch_events":
            params: Dict[str, Any] = {"limit": parameters.get("limit", 100)}
            if since := parameters.get("since"):
                params["timestamp"] = since

            response = await client.get(
                f"{self._base_url}/events/index",
                headers=headers,
                params=params,
            )
            response.raise_for_status()
            data = response.json()

            alerts = []
            for event in data.get("response", []) if isinstance(data.get("response"), list) else data:
                event_data = event.get("Event", event)
                alerts.append(
                    IntegrationAlert(
                        source="misp",
                        source_id=str(event_data.get("id", uuid4())),
                        title=event_data.get("info", "MISP Event"),
                        description=event_data.get("info"),
                        severity=self._map_misp_threat_level(event_data.get("threat_level_id", "3")),
                        event_timestamp=event_data.get("timestamp"),
                        event_data=event_data,
                    )
                )

            return IntegrationResult(
                success=True,
                alerts=alerts,
                message=f"Fetched {len(alerts)} MISP events",
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _health_check_impl(self) -> Dict[str, Any]:
        """Ping MISP server status.

        Returns:
            Dict with status details
        """
        client = await self._get_client()
        response = await client.get(
            f"{self._base_url}/servers/status",
            headers={"Authorization": self._api_key, "Accept": "application/json"},
        )
        response.raise_for_status()

        return {
            "status": "healthy",
            "message": f"MISP reachable at {self._base_url}",
            "base_url": self._base_url,
        }

    @staticmethod
    def _map_misp_threat_level(level_id: str) -> str:
        """Map MISP threat level ID to canonical severity.

        Args:
            level_id: MISP threat level (1-4)

        Returns:
            Severity string
        """
        mapping = {
            "1": "high",     # High
            "2": "medium",   # Medium
            "3": "low",      # Low
            "4": "info",     # Undefined
        }
        return mapping.get(str(level_id), "medium")
