"""AbuseIPDB threat intelligence integration tool.

Free tier: 1,000 checks per day â€” no credit card required.
API: https://docs.abuseipdb.com

Actions:
- check_ip: Get IP reputation report
- health_check: Validate API key works
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from tenacity import retry, stop_after_attempt, wait_exponential

from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult


class AbuseIPDBTool(BaseIntegrationTool):
    """Tool for checking IP reputation via AbuseIPDB (free tier)."""

    TOOL_TYPE = ToolType.THREAT_INTEL
    SUPPORTED_ACTIONS = ["check_ip", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    BASE_URL = "https://api.abuseipdb.com/api/v2"

    def __init__(self, api_key: str = "") -> None:
        """Initialize AbuseIPDB tool.

        Args:
            api_key: AbuseIPDB API key (free tier OK)
        """
        metadata = ToolMetadata(
            name="abuseipdb",
            description="AbuseIPDB â€” free IP reputation checks (1,000/day)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.API_KEY,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["threat_intel", "abuseipdb", "ip_reputation", "free"],
            config={"base_url": self.BASE_URL},
        )
        super().__init__(metadata)
        self._api_key = api_key
        self._config_ok = bool(api_key)
        self._config_message = "AbuseIPDB not configured â€” set ABUSEIPDB_API_KEY"

    async def initialize(self) -> None:
        """Validate configuration on startup."""
        if self._config_ok:
            self._logger.info("AbuseIPDB configured")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _fetch_impl(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute AbuseIPDB API calls.

        Args:
            action: 'check_ip'
            parameters: {'ip': str, 'max_age_in_days': int (optional)}

        Returns:
            IntegrationResult with reputation data
        """
        client = await self._get_client()
        headers = {
            "Key": self._api_key,
            "Accept": "application/json",
        }

        if action == "check_ip":
            ip_address = parameters.get("ip", "")
            max_age = parameters.get("max_age_in_days", 90)

            response = await client.get(
                f"{self.BASE_URL}/check",
                headers=headers,
                params={
                    "ipAddress": ip_address,
                    "maxAgeInDays": max_age,
                    "verbose": True,
                },
            )
            response.raise_for_status()
            data = response.json()
            record = data.get("data", {})

            alerts = []
            if record.get("isPublic"):
                severity = "critical" if record.get("abuseConfidenceScore", 0) > 75 else \
                           "high" if record.get("abuseConfidenceScore", 0) > 50 else \
                           "medium" if record.get("abuseConfidenceScore", 0) > 25 else "low"

                alerts.append(
                    IntegrationAlert(
                        source="abuseipdb",
                        source_id=ip_address,
                        title=f"IP Reputation: {ip_address}",
                        description=(
                            f"Abuse confidence: {record.get('abuseConfidenceScore', 0)}%"
                            f" | Total reports: {record.get('totalReports', 0)}"
                            f" | Country: {record.get('countryCode', 'N/A')}"
                        ),
                        severity=severity,
                        event_timestamp=record.get("lastReportedAt"),
                        event_data=record,
                    )
                )

            return IntegrationResult(
                success=True,
                alerts=alerts,
                data={
                    "ip": ip_address,
                    "abuse_confidence_score": record.get("abuseConfidenceScore", 0),
                    "total_reports": record.get("totalReports", 0),
                    "is_whitelisted": record.get("isWhitelisted", False),
                    "country": record.get("countryCode"),
                    "domain": record.get("domain"),
                },
                message=f"IP {ip_address}: {record.get('abuseConfidenceScore', 0)}% abuse confidence",
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _health_check_impl(self) -> Dict[str, Any]:
        """Validate API key by checking a known-safe IP.

        Returns:
            Dict with status details
        """
        client = await self._get_client()
        response = await client.get(
            f"{self.BASE_URL}/check",
            headers={"Key": self._api_key, "Accept": "application/json"},
            params={"ipAddress": "8.8.8.8", "maxAgeInDays": 1},
        )
        response.raise_for_status()

        return {
            "status": "healthy",
            "message": "AbuseIPDB API key is valid (free tier)",
        }
