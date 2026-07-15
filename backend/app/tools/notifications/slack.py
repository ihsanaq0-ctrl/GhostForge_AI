"""Slack webhook notification tool.

Uses Slack Incoming Webhooks (free tier — no API key needed, just a webhook URL).
Simply POSTs a JSON payload to the webhook URL.

Actions:
- send_message: Send a message to a Slack channel via webhook
- health_check: Validate webhook URL format
"""

import logging
import re
from typing import Any, Dict
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.notifications.base import BaseNotificationTool, NotificationMessage


class SlackNotifier(BaseNotificationTool):
    """Send notifications to Slack via Incoming Webhooks (free tier)."""

    TOOL_TYPE = ToolType.REPORTING
    SUPPORTED_ACTIONS = ["send_message", "health_check"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = False  # Webhook URL is the credential itself

    WEBHOOK_PATTERN = re.compile(r"^https://hooks\.slack\.com/services/")

    def __init__(self, webhook_url: str = "") -> None:
        """Initialize Slack notifier.

        Args:
            webhook_url: Slack Incoming Webhook URL
        """
        metadata = ToolMetadata(
            name="slack",
            description="Slack notifications via Incoming Webhooks (free tier)",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            credential_type=CredentialType.TOKEN,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["notification", "slack", "messaging", "free"],
            config={"webhook_url": webhook_url[:30] + "..." if len(webhook_url) > 30 else webhook_url},
        )
        super().__init__(metadata)
        self._webhook_url = webhook_url
        self._config_ok = bool(webhook_url and self.WEBHOOK_PATTERN.match(webhook_url))
        self._config_message = (
            "Slack not configured — set SLACK_WEBHOOK_URL to a valid Slack Incoming Webhook URL"
        )

    async def initialize(self) -> None:
        """Validate webhook URL format on startup."""
        if self._webhook_url and not self.WEBHOOK_PATTERN.match(self._webhook_url):
            self._logger.warning("Slack webhook URL does not look like a valid Slack webhook")
            self._config_ok = False
            self._config_message = "Invalid Slack webhook URL format"
        elif self._config_ok:
            self._logger.info("Slack notifier configured")

    async def _send_impl(self, message: NotificationMessage) -> Dict[str, Any]:
        """Send message to Slack via webhook.

        Args:
            message: Notification to deliver

        Returns:
            Dict with delivery confirmation
        """
        import httpx

        # Format severity emoji prefix
        emoji_map = {
            "critical": ":red_circle:",
            "high": ":warning:",
            "medium": ":large_yellow_circle:",
            "low": ":large_green_circle:",
            "info": ":information_source:",
        }
        emoji = emoji_map.get(message.severity, ":information_source:")

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"{emoji} {message.subject or 'GhostForge AI Notification'}"},
            },
            {"type": "divider"},
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": message.body},
            },
            {"type": "context", "elements": [{"type": "mrkdwn", "text": f"Severity: *{message.severity}*"}]},
        ]

        payload = {
            "text": f"{emoji} {message.subject}",
            "blocks": blocks,
        }

        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(self._webhook_url, json=payload)
            response.raise_for_status()

        return {
            "success": True,
            "channel": message.to,
            "subject": message.subject,
        }

    async def _health_check_impl(self) -> Dict[str, Any]:
        """Validate webhook URL is well-formed.

        We don't call the webhook (it would post a test message) — just validate format.

        Returns:
            Dict with status details
        """
        if self.WEBHOOK_PATTERN.match(self._webhook_url):
            return {
                "status": "healthy",
                "message": "Slack webhook URL format is valid",
            }
        return {
            "status": "error",
            "message": "Invalid Slack webhook URL format",
        }
