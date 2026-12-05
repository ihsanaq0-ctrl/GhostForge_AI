"""AlienVault OTX (Open Threat Exchange) integration tool.

Free tier: 1,000 requests per day â€” no credit card required.
API: https://otx.alienvault.com/api/v1

Actions:
- lookup_ioc: Look up an IOC (IP, domain, URL, hash) in OTX
- health_check: Validate API key works
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from tenacity import retry, stop_after_attempt, wait_exponential

from app.tools.integrations.base import BaseIntegrationTool, IntegrationAlert, IntegrationResult


class OTXTool(BaseIntegrationTool):
    """Tool for querying AlienVault OTX threat intelligence (free tier)."""

    TOOL_TYPE = ToolType.THREAT_INTEL
    SUPPORTED_ACTIONS = ["lookup_ioc", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = True

    BASE_URL = "https://otx.alienvault.com/api/v1"

    # Map OTX indicator types to URL path segments
    TYPE_PATHS = {
        "ip": "IPv4",
        "ipv4": "IPv4",
        "ipv6": "IPv6",
        "domain": "domain",
        "hostname": "domain",
        "url": "url",
        "hash": "file",
        "md5": "file",
        "sha1": "file",
        "sha256": "file",
    }

    def __init__(self, api_key: str = "") -> None:
        """Initialize OTX tool.

        Args:
            api_key: AlienVault OTX API key (free tier OK)
        """
        metadata = ToolMetadata(
            name="otx",
            description="AlienVault OTX â€” free threat intelligence IOC lookups (1,000/day)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=True,
            credential_type=CredentialType.API_KEY,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["threat_intel", "otx", "alienvault", "ioc", "free"],
            config={"base_url": self.BASE_URL},
        )
        super().__init__(metadata)
        self._api_key = api_key
        self._config_ok = bool(api_key)
        self._config_message = "OTX not configured â€” set OTX_API_KEY"

    async def initialize(self) -> None:
        """Validate configuration on startup."""
        if self._config_ok:
            self._logger.info("OTX configured")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _fetch_impl(self, action: str, parameters: Dict[str, Any]) -> IntegrationResult:
        """Execute OTX API calls.

        Args:
            action: 'lookup_ioc'
            parameters: {'value': str, 'type': str (ip/domain/url/hash)}

        Returns:
            IntegrationResult with threat intelligence data
        """
        client = await self._get_client()
        headers = {"X-OTX-API-KEY": self._api_key, "Accept": "application/json"}

        if action == "lookup_ioc":
            ioc_value = parameters.get("value", "")
            ioc_type = parameters.get("type", "ip").lower()
            path_type = self.TYPE_PATHS.get(ioc_type, "IPv4")

            # Get general info
            response = await client.get(
                f"{self.BASE_URL}/indicators/{path_type}/{ioc_value}/general",
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()

            # Get reputation/geo info
            try:
                rep_response = await client.get(
                    f"{self.BASE_URL}/indicators/{path_type}/{ioc_value}/reputation",
                    headers=headers,
                )
                rep_response.raise_for_status()
                reputation = rep_response.json()
            except Exception:
                reputation = {}

            # Get passive DNS (if available)
            try:
                dns_response = await client.get(
                    f"{self.BASE_URL}/indicators/{path_type}/{ioc_value}/passive_dns",
                    headers=headers,
                    params={"limit": 10},
                )
                dns_response.raise_for_status()
                passive_dns = dns_response.json()
            except Exception:
                passive_dns = {}

            pulse_count = data.get("pulse_info", {}).get("count", 0) if data.get("pulse_info") else 0
            severity = "critical" if pulse_count > 10 else \
                       "high" if pulse_count > 5 else \
                       "medium" if pulse_count > 1 else "low"

            # Build pulse descriptions
            pulse_descriptions = []
            if data.get("pulse_info") and data["pulse_info"].get("pulses"):
                for pulse in data["pulse_info"]["pulses"][:5]:
                    pulse_descriptions.append(f"{pulse.get('name', 'unknown')} ({pulse.get('adversary', 'N/A')})")

            alerts = [
                IntegrationAlert(
                    source="otx",
                    source_id=ioc_value,
                    title=f"OTX Threat Intel: {ioc_value}",
                    description=(
                        f"Type: {ioc_type} | Pulses: {pulse_count}"
                        f" | {'; '.join(pulse_descriptions)}" if pulse_descriptions else ""
                    ),
                    severity=severity,
                    event_data={
                        "value": ioc_value,
                        "type": ioc_type,
                        "pulse_count": pulse_count,
                        "reputation": reputation,
                        "passive_dns": passive_dns,
                    },
                    mitre_techniques=list({
                        aid for p in (data.get("pulse_info", {}).get("pulses", []) if data.get("pulse_info") else [])
                        for aid in p.get("attack_ids", [])
                    }) or None,
                )
            ]

            return IntegrationResult(
                success=True,
                alerts=alerts,
                data={
                    "value": ioc_value,
                    "type": ioc_type,
                    "pulse_count": pulse_count,
                    "reputation_score": reputation.get("reputation", {}).get("reputation_score", 0),
                    "country": reputation.get("geo", {}).get("country_code"),
                },
                message=(
                    f"OTX lookup for {ioc_value}: {pulse_count} pulses"
                    f"{' (malicious)' if pulse_count > 0 else ''}"
                ),
            )

        return IntegrationResult(
            success=False,
            errors=[f"Unknown action: {action}"],
        )

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
    async def _health_check_impl(self) -> Dict[str, Any]:
        """Validate API key by checking user profile.

        Returns:
            Dict with status details
        """
        client = await self._get_client()
        response = await client.get(
            f"{self.BASE_URL}/user/me",
            headers={"X-OTX-API-KEY": self._api_key, "Accept": "application/json"},
        )
        response.raise_for_status()

        return {
            "status": "healthy",
            "message": "OTX API key is valid (free tier)",
        }
