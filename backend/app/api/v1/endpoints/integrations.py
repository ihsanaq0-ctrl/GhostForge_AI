"""Integration and notification API endpoints.

Provides REST API for:
- Listing registered integrations
- Executing integration actions (fetch alerts, check IPs, etc.)
- Checking integration health
- Sending notifications via Slack/email
"""

import logging
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.integration import (
    IntegrationExecuteRequest,
    IntegrationExecuteResponse,
    IntegrationHealthResponse,
    IntegrationInfo,
    IntegrationListResponse,
    NotificationRequest,
    NotificationResponse,
)
from app.dependencies import get_auth_context, get_db, require_permission
from app.dependencies.auth import AuthContext

_UNSAFE_INTEGRATION_TOOLS = frozenset({
    "deployer", "docker_deployer", "metasploit", "sliver", "gophish", "red_team",
})
_ROE_REQUIRED_TOOLS = frozenset({
    "nmap", "nuclei", "red_team", "metasploit", "sliver", "gophish",
})

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/integrations", tags=["integrations"])


async def _get_integration_tools() -> Dict[str, Any]:
    """Get all registered integration/notification tools from the ToolRegistry.

    Returns:
        Dict of {name: tool} for integration and notification tools only
    """
    from app.tools.registry.registry import ToolRegistry

    registry = await ToolRegistry.get_instance()
    tools = list(await registry.list_tools())

    # Filter to our integration and notification tools
    integration_names = {
        "wazuh", "velociraptor", "misp", "abuseipdb", "otx",
        "slack", "email",
    }
    return {t.name: await registry.get_tool_by_name(t.name) for t in tools if t.name in integration_names}


@router.get("", response_model=IntegrationListResponse)
async def list_integrations(
    ctx: AuthContext = Depends(require_permission("integrations:view")),
) -> IntegrationListResponse:
    """List all registered integration tools with their health status.

    Returns:
        IntegrationListResponse with all integrations
    """
    tools = await _get_integration_tools()
    integrations = []

    for name, tool in tools.items():
        try:
            health = await tool.health_check()
        except Exception:
            health = None

        integrations.append(
            IntegrationInfo(
                name=name,
                tool_type=tool.metadata.tool_type.value if hasattr(tool.metadata.tool_type, "value") else str(tool.metadata.tool_type),
                version=tool.metadata.version,
                enabled=tool.metadata.enabled,
                supported_actions=tool.metadata.supported_actions,
                healthy=health.healthy if health else False,
                status=tool.runtime.status.value if hasattr(tool.runtime.status, "value") else str(tool.runtime.status),
                config_message=health.message if health else "",
                tags=tool.metadata.tags,
            )
        )

    return IntegrationListResponse(
        integrations=integrations,
        total=len(integrations),
    )


@router.get("/{name}/health", response_model=IntegrationHealthResponse)
async def integration_health(
    name: str,
    ctx: AuthContext = Depends(require_permission("integrations:view")),
) -> IntegrationHealthResponse:
    """Get detailed health check for a specific integration.

    Args:
        name: Integration tool name (e.g. 'wazuh', 'misp')

    Returns:
        IntegrationHealthResponse with health details
    """
    from app.tools.registry.registry import ToolRegistry

    try:
        registry = await ToolRegistry.get_instance()
        tool = await registry.get_tool_by_name(name)
    except Exception as e:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Integration '{name}' not found",
        )

    health = await tool.health_check()

    return IntegrationHealthResponse(
        name=name,
        healthy=health.healthy,
        status=health.status.value if hasattr(health.status, "value") else str(health.status),
        checks=health.checks,
        message=health.message,
        checked_at=health.checked_at,
    )


@router.post("/{name}/execute", response_model=IntegrationExecuteResponse)
async def execute_integration(
    name: str,
    request: IntegrationExecuteRequest,
    ctx: AuthContext = Depends(require_permission("integrations:execute")),
    db: AsyncSession = Depends(get_db),
) -> IntegrationExecuteResponse:
    """Execute an action on an integration tool.

    Args:
        name: Integration tool name (e.g. 'wazuh', 'abuseipdb')
        request: Action and parameters to execute

    Returns:
        IntegrationExecuteResponse with results
    """
    from app.tools.base.models import ToolExecutionRequest
    from app.tools.registry.registry import ToolRegistry

    tool_key = name.strip().lower()
    if tool_key in _UNSAFE_INTEGRATION_TOOLS and not settings.UNSAFE_FEATURES_ENABLED:
        raise HTTPException(
            status_code=http_status.HTTP_403_FORBIDDEN,
            detail=f"Tool '{name}' is disabled until UNSAFE_FEATURES_ENABLED is true.",
        )

    if tool_key in _ROE_REQUIRED_TOOLS:
        target = request.parameters.get("target") or request.parameters.get("host") or request.parameters.get("ip")
        if not target:
            raise HTTPException(
                status_code=http_status.HTTP_400_BAD_REQUEST,
                detail=f"Target is required for Rules of Engagement check on '{name}'.",
            )
        from app.repositories.rules_of_engagement import RuleOfEngagementRepository

        roe_repo = RuleOfEngagementRepository(db)
        try:
            approved = await roe_repo.is_target_approved(int(ctx.organization_id), str(target))
        except Exception as e:
            logger.error(f"RoE check failed for integration '{name}' on target '{target}': {e}")
            raise HTTPException(
                status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rules of Engagement verification unavailable.",
            )
        if not approved:
            raise HTTPException(
                status_code=http_status.HTTP_403_FORBIDDEN,
                detail=f"Target '{target}' is not approved in the organization's Rules of Engagement.",
            )

    try:
        registry = await ToolRegistry.get_instance()
        tool = await registry.get_tool_by_name(name)
    except Exception as e:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Integration '{name}' not found",
        )

    exec_request = ToolExecutionRequest(
        tool_name=name,
        action=request.action,
        parameters=request.parameters,
        user_id=str(ctx.user_id),
    )

    result = await tool.execute(exec_request)

    return IntegrationExecuteResponse(
        success=result.status.value == "success" if hasattr(result.status, "value") else result.status == "success",
        action=request.action,
        tool_name=name,
        output=result.normalized_output or {},
        error=result.error,
        execution_time_ms=result.execution_time_ms,
    )


@router.post("/notify", response_model=NotificationResponse)
async def send_notification(
    request: NotificationRequest,
    ctx: AuthContext = Depends(require_permission("integrations:execute")),
) -> NotificationResponse:
    """Send a notification via Slack or email.

    Args:
        request: Notification details (channel, recipient, message)

    Returns:
        NotificationResponse with delivery confirmation
    """
    from app.tools.base.models import ToolExecutionRequest
    from app.tools.registry.registry import ToolRegistry

    channel = request.channel.lower()

    if channel == "slack":
        tool_name = "slack"
    elif channel == "email":
        tool_name = "email"
    else:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported notification channel: '{channel}'. Use 'slack' or 'email'.",
        )

    try:
        registry = await ToolRegistry.get_instance()
        tool = await registry.get_tool_by_name(tool_name)
    except Exception as e:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Notification tool '{tool_name}' not available",
        )

    exec_request = ToolExecutionRequest(
        tool_name=tool_name,
        action="send_message" if tool_name == "slack" else "send_email",
        parameters={
            "to": request.to,
            "subject": request.subject,
            "body": request.body,
            "severity": request.severity,
        },
        user_id=str(ctx.user_id),
    )

    result = await tool.execute(exec_request)

    success = result.status.value == "success" if hasattr(result.status, "value") else result.status == "success"

    return NotificationResponse(
        success=success,
        channel=channel,
        to=request.to,
        message="Notification sent" if success else "Notification failed",
        error=result.error,
    )
