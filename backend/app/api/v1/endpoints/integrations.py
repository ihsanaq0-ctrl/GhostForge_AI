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

from app.schemas.integration import (
    IntegrationExecuteRequest,
    IntegrationExecuteResponse,
    IntegrationHealthResponse,
    IntegrationInfo,
    IntegrationListResponse,
    NotificationRequest,
    NotificationResponse,
)
from app.dependencies.auth import get_current_user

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
    current_user: dict = Depends(get_current_user),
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
    current_user: dict = Depends(get_current_user),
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
    current_user: dict = Depends(get_current_user),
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
        user_id=current_user.get("sub"),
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
    current_user: dict = Depends(get_current_user),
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
        user_id=current_user.get("sub"),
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
