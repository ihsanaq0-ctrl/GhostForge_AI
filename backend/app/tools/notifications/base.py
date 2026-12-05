"""Base notification tool — intermediate class for sending alerts/messages.

Extends BaseTool with a common send interface.
"""

import logging
from abc import abstractmethod
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field

from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult, ToolHealthReport, ToolMetadata
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus


class NotificationMessage(BaseModel):
    """A notification message to be sent."""

    to: str = Field(description="Recipient — channel, email address, or target")
    subject: str = Field(default="", description="Message subject/title")
    body: str = Field(description="Message body")
    severity: str = Field(default="info", description="Severity: critical/high/medium/low/info")


class BaseNotificationTool(BaseTool):
    """Intermediate base for notification delivery tools."""

    REQUIRES_CREDENTIALS: bool = True

    def __init__(self, metadata: ToolMetadata) -> None:
        """Initialize the notification tool.

        Args:
            metadata: Tool identity and configuration
        """
        super().__init__(metadata)
        self._config_ok: bool = False
        self._config_message: str = ""

    @abstractmethod
    async def _send_impl(self, message: NotificationMessage) -> Dict[str, Any]:
        """Actually deliver the notification.

        Args:
            message: The notification to send

        Returns:
            Dict with delivery result (success: bool, message_id: str, ...)
        """
        ...

    @abstractmethod
    async def _health_check_impl(self) -> Dict[str, Any]:
        """Verify the notification channel is configured.

        Returns:
            Dict with status details
        """
        ...

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Send a notification.

        Args:
            request: Execution request; parameters must contain 'to', 'body',
                     and optionally 'subject' and 'severity'

        Returns:
            ToolExecutionResult with delivery info
        """
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self._mark_busy(str(request.tool_execution_id))

        if not self._config_ok:
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=self._config_message,
                started_at=started_at,
            )
            self._mark_ready()
            return result

        try:
            message = NotificationMessage(
                to=request.parameters.get("to", ""),
                subject=request.parameters.get("subject", ""),
                body=request.parameters.get("body", ""),
                severity=request.parameters.get("severity", "info"),
            )

            delivery = await self._send_impl(message)

            result = self._build_result(
                request=request,
                status=ExecutionStatus.SUCCESS,
                normalized_output=delivery,
                started_at=started_at,
            )
            self._increment_execution_count()
            self._mark_ready()
            return result

        except Exception as e:
            self._logger.error(
                "Notification delivery failed",
                extra={"tool_name": self.metadata.name, "error": str(e)},
            )
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=str(e),
                started_at=started_at,
            )
            self._mark_ready()
            return result

    async def health_check(self) -> "ToolHealthReport":
        """Check notification channel health.

        Returns:
            ToolHealthReport
        """
        from datetime import datetime as dt

        from app.tools.base.models import ToolHealthReport
        from app.tools.base.types import ToolStatus

        if not self._config_ok:
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=False,
                status=ToolStatus.READY,
                checks={"configured": False},
                message=self._config_message,
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )

        try:
            details = await self._health_check_impl()
            healthy = details.get("status") == "healthy"
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=healthy,
                status=ToolStatus.READY if healthy else ToolStatus.ERROR,
                checks={"configured": True, "reachable": healthy},
                message=details.get("message", "ok"),
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )
        except Exception as e:
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=False,
                status=ToolStatus.ERROR,
                checks={"configured": True, "reachable": False},
                message=str(e),
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )
