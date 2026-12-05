"""Base integration tool — intermediate class extending BaseTool for security integrations.

All security tool adapters inherit from this class, gaining:
- Pydantic models for IntegrationAlert and IntegrationResult
- Shared httpx.AsyncClient lifecycle
- Standardized health check patterns
"""

import logging
from abc import abstractmethod
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from app.tools.base.models import (
    ToolExecutionRequest,
    ToolExecutionResult,
    ToolHealthReport,
    ToolMetadata,
)
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus, ToolStatus

if TYPE_CHECKING:
    import httpx


class IntegrationAlert(BaseModel):
    """Normalized alert from an external security tool."""

    source: str = Field(description="Source tool name, e.g. 'wazuh'")
    source_id: str = Field(description="Unique ID from the source tool")
    title: str = Field(description="Alert title")
    description: Optional[str] = Field(default=None, description="Detailed description")
    severity: str = Field(default="medium", description="Severity: critical/high/medium/low/info")
    event_timestamp: Optional[str] = Field(default=None, description="When the event occurred")
    event_data: Optional[Dict[str, Any]] = Field(default=None, description="Raw event payload")
    mitre_tactics: Optional[List[str]] = Field(default=None, description="MITRE ATT&CK tactics")
    mitre_techniques: Optional[List[str]] = Field(default=None, description="MITRE ATT&CK techniques")


class IntegrationResult(BaseModel):
    """Result of an integration data-fetch operation."""

    success: bool = Field(description="Whether the operation succeeded")
    alerts: List[IntegrationAlert] = Field(default_factory=list, description="Alerts retrieved")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Non-alert response data")
    errors: List[str] = Field(default_factory=list, description="Error messages")
    message: str = Field(default="", description="Human-readable summary")


class BaseIntegrationTool(BaseTool):
    """Intermediate base for security integration tools.

    Extends BaseTool with HTTP client management and alert-fetching semantics.
    Subclasses must implement _fetch_impl() and _health_check_impl().
    """

    REQUIRES_CREDENTIALS: bool = True

    def __init__(self, metadata: ToolMetadata) -> None:
        """Initialize the integration tool.

        Args:
            metadata: Tool identity and configuration
        """
        super().__init__(metadata)
        self._http_client: Optional["httpx.AsyncClient"] = None
        self._config_ok: bool = False
        self._config_message: str = ""

    async def _get_client(self) -> "httpx.AsyncClient":
        """Get or create the shared HTTP client.

        Returns:
            httpx.AsyncClient instance
        """
        if self._http_client is None or self._http_client.is_closed:
            import httpx

            self._http_client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.metadata.timeout_seconds),
                follow_redirects=True,
            )
        return self._http_client

    async def shutdown(self) -> None:
        """Shut down the HTTP client gracefully."""
        if self._http_client and not self._http_client.is_closed:
            await self._http_client.aclose()
        await super().shutdown()

    # ====== Abstract methods for subclasses ======

    @abstractmethod
    async def _fetch_impl(
        self, action: str, parameters: Dict[str, Any]
    ) -> IntegrationResult:
        """Execute the actual API call for the given action.

        Args:
            action: The action to perform (e.g. 'fetch_alerts', 'lookup_ioc')
            parameters: Action-specific parameters

        Returns:
            IntegrationResult with results or errors
        """
        ...

    @abstractmethod
    async def _health_check_impl(self) -> Dict[str, Any]:
        """Perform the actual connectivity health check.

        Returns:
            Dict with 'status' ('healthy'/'unconfigured'/'error') and optional details
        """
        ...

    # ====== BaseTool overrides ======

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute a tool action via the external API.

        Args:
            request: Execution request with action and parameters

        Returns:
            ToolExecutionResult with output or error
        """
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self._mark_busy(str(request.tool_execution_id))

        try:
            self._validate_action(request.action)
        except ValueError as e:
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=str(e),
                started_at=started_at,
            )
            self._mark_ready()
            return result

        if not self._config_ok:
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=self._config_message or "Tool not configured",
                started_at=started_at,
            )
            self._mark_ready()
            return result

        try:
            integration_result = await self._fetch_impl(
                request.action, request.parameters
            )

            result = self._build_result(
                request=request,
                status=ExecutionStatus.SUCCESS if integration_result.success else ExecutionStatus.FAILED,
                raw_output=integration_result.model_dump() if hasattr(integration_result, "model_dump") else {},
                normalized_output={
                    "success": integration_result.success,
                    "alerts_count": len(integration_result.alerts),
                    "message": integration_result.message,
                    "errors": integration_result.errors,
                },
                error="; ".join(integration_result.errors) if integration_result.errors else None,
                started_at=started_at,
            )
            self._increment_execution_count()
            self._mark_ready()
            return result

        except Exception as e:
            self._logger.error(
                "Integration execution failed",
                extra={
                    "tool_name": self.metadata.name,
                    "action": request.action,
                    "error": str(e),
                },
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
        """Check health by pinging the external API.

        Returns:
            ToolHealthReport with health status
        """
        from datetime import datetime as dt

        from app.tools.base.models import ToolHealthReport
        from app.tools.base.types import ToolStatus

        if not self._config_ok:
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=False,
                status=ToolStatus.READY,  # Not ERROR — just unconfigured
                checks={"configured": False},
                message=self._config_message or "Not configured",
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )

        try:
            details = await self._health_check_impl()
            healthy = details.get("status") == "healthy"

            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=healthy,
                status=ToolStatus.READY if healthy else ToolStatus.ERROR,
                checks={"api_reachable": healthy},
                message=details.get("message", details.get("status", "unknown")),
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )
        except Exception as e:
            self._logger.error(
                "Health check failed",
                extra={"tool_name": self.metadata.name, "error": str(e)},
            )
            return ToolHealthReport(
                tool_id=self.tool_id,
                healthy=False,
                status=ToolStatus.ERROR,
                checks={"api_reachable": False},
                message=str(e),
                checked_at=dt.now(timezone.utc).replace(tzinfo=None),
            )
