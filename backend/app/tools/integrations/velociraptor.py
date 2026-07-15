"""Velociraptor DFIR integration tool.

Connects to a self-hosted Velociraptor server REST API.
Free and open-source (AGPL-3.0).

Actions:
- collect_artifact: Execute VQL artifact collection on endpoints
- fetch_alerts: Retrieve recent hunts and artifacts
- health_check: Verify API connectivity
"""

import base64
import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult


class VelociraptorTool(BaseIntegrationTool):
    """Tool for querying a self-hosted Velociraptor DFIR server."""

    TOOL_TYPE = ToolType.DFIR
    SUPPORTED_ACTIONS = ["collect_artifact", "fetch_alerts", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    def __init__(self, base_url: str = "", api_key: str = "") -> None:
        """Initialize Velociraptor tool.

        Args:
            base_url: Velociraptor API URL (e.g. https://velociraptor:8000)
            api_key: Velociraptor API key
        """
        metadata = ToolMetadata(
            name="velociraptor",
            description="Velociraptor DFIR integration — collect artifacts and fetch alerts",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.API_KEY,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["dfir", "velociraptor", "forensics", "free"],
            config={"base_url": base_url},
        )
        super().__init__(metadata)
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._config_ok = bool(base_url and api_key)
        self._config_message = "Velociraptor not configured — set VELOCIRAPTOR_BASE_URL and VELOCIRAPTOR_API_KEY"

    async def initialize(self) -> None:
        """Validate configuration on startup."""
        if self._config_ok:
            self._logger.info(
                "Velociraptor configured",
                extra={"base_url": self._base_url},
            )

    async def _fetch_impl(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute Velociraptor API calls.

        Args:
            action: 'collect_artifact', 'fetch_alerts'
            parameters: Action-specific parameters

        Returns:
            IntegrationResult
        """
        client = await self._get_client()
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        if action == "collect_artifact":
            artifact = parameters.get("artifact", "")
            host = parameters.get("host", "")
            vql = parameters.get("vql", f"SELECT * FROM artifact('{artifact}')")

            payload = {
                "method": "POST",
                "path": "/api/v1/CollectArtifact",
                "body": {
                    "org_id": parameters.get("org_id", "root"),
                    "client_id": host,
                    "artifacts": [vql],
                },
            }
            response = await client.post(
                f"{self._base_url}/api/v1/CollectArtifact",
                headers=headers,
                json=payload["body"],
            )
            response.raise_for_status()
            data = response.json()

            return IntegrationResult(
                success=True,
                data={"flow_id": data.get("flow_id"), "artifact": artifact, "host": host},
                message=f"Artifact '{artifact}' collection started on {host}",
            )

        if action == "fetch_alerts":
            response = await client.get(
                f"{self._base_url}/api/v1/ServerVersion",
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()

            alerts = []
            if events := data.get("events", []):
                for item in events[: parameters.get("limit", 100)]:
                    alerts.append(
                        IntegrationAlert(
                            source="velociraptor",
                            source_id=str(item.get("id", uuid4())),
                            title=item.get("artifact", "Velociraptor Event"),
                            description=item.get("description"),
                            severity=self._map_velo_criticality(item.get("criticality", "medium")),
                            event_timestamp=item.get("timestamp"),
                            event_data=item,
                            mitre_tactics=[item.get("mitre_tactic")] if item.get("mitre_tactic") else None,
                            mitre_techniques=[item.get("mitre_technique")] if item.get("mitre_technique") else None,
                        )
                    )

            return IntegrationResult(
                success=True,
                alerts=alerts,
                message=f"Fetched {len(alerts)} events from Velociraptor",
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    async def _health_check_impl(self) -> Dict[str, Any]:
        """Ping Velociraptor server version endpoint.

        Returns:
            Dict with status details
        """
        client = await self._get_client()
        response = await client.get(
            f"{self._base_url}/api/v1/ServerVersion",
            headers={"Authorization": f"Bearer {self._api_key}"},
        )
        response.raise_for_status()

        return {
            "status": "healthy",
            "message": f"Velociraptor reachable at {self._base_url}",
            "base_url": self._base_url,
        }

    @staticmethod
    def _map_velo_criticality(criticality: str) -> str:
        """Map Velociraptor criticality to canonical severity.

        Args:
            criticality: Velociraptor criticality string

        Returns:
            Severity string
        """
        mapping = {
            "critical": "critical",
            "high": "high",
            "medium": "medium",
            "low": "low",
            "info": "info",
        }
        return mapping.get(criticality.lower(), "medium")
