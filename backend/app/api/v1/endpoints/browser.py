"""Browser automation API endpoints.

Provides REST API for:
- Listing browser automation tools
- Executing browser actions (navigate, screenshot, extract, etc.)
- Checking browser tool health
"""

import logging
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rbac import RBACManager
from app.schemas.browser import (
    BrowserActionRequest,
    BrowserActionResult,
    BrowserHealthResponse,
    BrowserToolInfo,
    BrowserToolListResponse,
)
from app.dependencies import get_db, require_permission
from app.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/browser", tags=["browser"])


async def _get_browser_tool(name: str = "playwright"):
    """Get a browser automation tool from the ToolRegistry by name.

    Args:
        name: Tool name (default 'playwright')

    Returns:
        BaseTool instance

    Raises:
        HTTPException: If not found
    """
    from app.tools.registry.registry import ToolRegistry

    try:
        registry = await ToolRegistry.get_instance()
        tool = await registry.get_tool_by_name(name)
        return tool
    except Exception as e:
        raise HTTPException(
            status_code=http_status.HTTP_404_NOT_FOUND,
            detail=f"Browser tool '{name}' not found. Ensure Playwright is installed.",
        )


@router.get("", response_model=BrowserToolListResponse)
async def list_browser_tools(
    ctx: AuthContext = Depends(require_permission("agents:view")),
) -> BrowserToolListResponse:
    """List browser automation tools with health status.

    Returns:
        BrowserToolListResponse with available tools
    """
    try:
        from app.tools.registry.registry import ToolRegistry

        registry = await ToolRegistry.get_instance()
        all_tools = await registry.list_tools()

        browser_tools = []
        for meta in all_tools:
            if meta.tool_type.value != "browser" if hasattr(meta.tool_type, "value") else str(meta.tool_type) != "browser":
                continue

            try:
                tool = await registry.get_tool_by_name(meta.name)
                health = await tool.health_check()
            except Exception:
                health = None

            browser_tools.append(
                BrowserToolInfo(
                    name=meta.name,
                    version=meta.version,
                    enabled=meta.enabled,
                    supported_actions=meta.supported_actions,
                    healthy=health.healthy if health else False,
                    status=meta.enabled and "ready" or "disabled",
                    config_message=health.message if health else "",
                    tags=meta.tags,
                )
            )

        return BrowserToolListResponse(
            tools=browser_tools,
            total=len(browser_tools),
        )
    except Exception as e:
        logger.warning(f"Browser tool list unavailable: {e}")
        return BrowserToolListResponse(tools=[], total=0)


@router.get("/{name}/health", response_model=BrowserHealthResponse)
async def browser_health(
    name: str,
    ctx: AuthContext = Depends(require_permission("agents:view")),
) -> BrowserHealthResponse:
    """Get detailed health check for a browser tool.

    Args:
        name: Tool name (e.g. 'playwright')

    Returns:
        BrowserHealthResponse with health details
    """
    tool = await _get_browser_tool(name)
    health = await tool.health_check()

    return BrowserHealthResponse(
        name=name,
        healthy=health.healthy,
        status=health.status.value if hasattr(health.status, "value") else str(health.status),
        checks=health.checks,
        message=health.message,
        checked_at=health.checked_at,
    )


@router.post("/{name}/execute", response_model=BrowserActionResult)
async def execute_browser_action(
    name: str,
    request: BrowserActionRequest,
    ctx: AuthContext = Depends(require_permission("agents:execute")),
    db: AsyncSession = Depends(get_db),
) -> BrowserActionResult:
    """Execute a browser automation action.

    Args:
        name: Tool name (e.g. 'playwright')
        request: Action and parameters

    Returns:
        BrowserActionResult with results (screenshot, text, data, etc.)
    """
    from app.tools.base.models import ToolExecutionRequest

    if request.action == "execute_js":
        if not settings.UNSAFE_FEATURES_ENABLED:
            raise HTTPException(
                status_code=http_status.HTTP_403_FORBIDDEN,
                detail="execute_js is disabled until UNSAFE_FEATURES_ENABLED is true.",
            )
        if not ctx.is_superuser:
            rbac = RBACManager()
            is_admin = await rbac.check_role(
                int(ctx.user_id), "Organization Admin", db, org_id=int(ctx.organization_id)
            )
            if not is_admin:
                raise HTTPException(
                    status_code=http_status.HTTP_403_FORBIDDEN,
                    detail="Organization Admin privileges are required to run execute_js.",
                )

    tool = await _get_browser_tool(name)

    exec_request = ToolExecutionRequest(
        tool_name=name,
        action=request.action,
        parameters=request.parameters,
        user_id=str(ctx.user_id),
    )

    result = await tool.execute(exec_request)

    success = result.status.value == "success" if hasattr(result.status, "value") else result.status == "success"

    # Extract screenshot from raw_output if present
    screenshot_data = None
    raw = result.raw_output or {}
    if raw.get("screenshot"):
        screenshot_data = raw["screenshot"].get("data")

    return BrowserActionResult(
        success=success,
        action=request.action,
        tool_name=name,
        url=raw.get("url"),
        title=raw.get("title"),
        text=raw.get("text"),
        data=raw.get("data"),
        html=raw.get("html"),
        has_screenshot=screenshot_data is not None,
        screenshot_data=screenshot_data,
        error=result.error,
        execution_time_ms=result.execution_time_ms,
    )
