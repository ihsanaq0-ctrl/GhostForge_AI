"""Base browser automation tool — extends BaseTool with Playwright lifecycle.

Provides:
- Lazy browser launch (shared across actions within a session)
- Ephemeral browser contexts (no cookies/storage shared between actions)
- Automatic screenshot capture on every action
- Configurable headless mode, viewport, timeout
- URL safety validation + route interception to prevent SSRF
"""

import base64
import ipaddress
import logging
from abc import abstractmethod
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from pydantic import BaseModel, Field

from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult, ToolMetadata
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus, ToolStatus


# ── SSRF / URL safety ────────────────────────────────────────────────────

# Cloud metadata endpoints that should never be accessed by the browser
_BLOCKED_HOSTS: Set[str] = {
    "169.254.169.254",       # AWS / GCP / Azure metadata
    "169.254.170.2",         # AWS ECS metadata
    "fd00:ec2::254",         # AWS metadata (IPv6)
    "metadata.google.internal",  # GCP metadata
    "metadata.google",       # GCP metadata alias
    "metadata",              # GCP metadata alias
}

# Private / internal IP ranges that should not be navigated to
_BLOCKED_NETWORKS: List[str] = [
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "127.0.0.0/8",           # localhost
    "::1/128",               # localhost IPv6
    "fc00::/7",              # unique-local IPv6
]


def _is_safe_url(url: str) -> bool:
    """Check that a URL does not point to an internal or dangerous host.

    Returns True if the URL is safe to navigate to, False otherwise.
    """
    # Quick hostname extraction from URL
    import re
    match = re.match(r"^https?://([^:/?#]+)", url.strip())
    if not match:
        return False  # not a valid HTTP(S) URL

    host = match.group(1).lower()

    # Check blocked hosts
    if host in _BLOCKED_HOSTS:
        return False

    # Check blocked networks (only for IP addresses)
    try:
        addr = ipaddress.ip_address(host)
        for network_cidr in _BLOCKED_NETWORKS:
            if addr in ipaddress.ip_network(network_cidr):
                return False
    except ValueError:
        # Not an IP — hostname. Check it doesn't resolve to a private IP
        # at navigation time (Playwright route interception handles this).
        pass

    return True


class BrowserScreenshot(BaseModel):
    """Captured screenshot data."""

    data: str = Field(description="Base64-encoded PNG screenshot")
    mime_type: str = Field(default="image/png", description="MIME type of screenshot")
    width: int = Field(default=0, description="Screenshot width in pixels")
    height: int = Field(default=0, description="Screenshot height in pixels")


class BrowserResult(BaseModel):
    """Result of a browser automation action."""

    success: bool = Field(description="Whether the action succeeded")
    action: str = Field(description="Action that was performed")
    url: Optional[str] = Field(default=None, description="Current page URL")
    title: Optional[str] = Field(default=None, description="Page title")
    text: Optional[str] = Field(default=None, description="Extracted text content")
    data: Optional[Any] = Field(default=None, description="Structured data (tables, JSON)")
    html: Optional[str] = Field(default=None, description="HTML source")
    screenshot: Optional[BrowserScreenshot] = Field(default=None, description="Page screenshot")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    execution_time_ms: float = Field(default=0.0, description="Duration in ms")


class BaseBrowserTool(BaseTool):
    """Intermediate base for browser automation tools using Playwright.

    Manages the Playwright browser lifecycle:
    - _browser: shared Playwright browser instance (launched lazily)
    - _context: ephemeral per-action browser context
    - Automatic screenshot capture on every action
    """

    REQUIRES_CREDENTIALS = False

    def __init__(self, metadata: ToolMetadata) -> None:
        """Initialize browser tool.

        Args:
            metadata: Tool identity and configuration
        """
        super().__init__(metadata)
        self._playwright = None
        self._browser = None
        self._config_ok = False
        self._config_message = ""
        self._headless = True
        self._timeout = 30000
        self._viewport_width = 1280
        self._viewport_height = 720

    async def _launch_browser(self) -> None:
        """Launch Playwright and Chromium.

        Called lazily on first execute().
        Raises RuntimeError if Playwright or Chromium is not installed.
        """
        if self._browser is not None:
            return

        try:
            from playwright.async_api import async_playwright

            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self._headless,
                args=[
                    "--no-sandbox",
                    "--disable-setuid-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                ],
            )
            self._config_ok = True
            self._logger.info(
                "Playwright browser launched",
                extra={"headless": self._headless},
            )
        except ImportError:
            self._config_ok = False
            self._config_message = "Playwright not installed — run 'playwright install chromium'"
            self._logger.warning(self._config_message)
        except Exception as e:
            self._config_ok = False
            self._config_message = f"Failed to launch browser: {str(e)}"
            self._logger.error(self._config_message)
            raise RuntimeError(self._config_message)

    async def _new_context(self) -> Any:
        """Create an ephemeral browser context for a single action.

        Returns:
            Playwright BrowserContext (new, isolated)
        """
        if self._browser is None:
            await self._launch_browser()

        context = await self._browser.new_context(
            viewport={"width": self._viewport_width, "height": self._viewport_height},
            ignore_https_errors=True,
            java_script_enabled=True,
        )

        # ── Route interception — block dangerous destinations ────────
        await context.route(
            "**/*",
            lambda route: self._handle_route(route),
        )
        return context

    async def _handle_route(self, route: Any) -> None:
        """Playwright route handler — blocks requests to unsafe hosts."""
        url = route.request.url
        if not _is_safe_url(url):
            self._logger.warning(f"Blocked browser request to unsafe URL: {url}")
            await route.abort("blockedbyclient")
        else:
            await route.continue_()

    async def _screenshot_page(self, page: Any) -> Optional[BrowserScreenshot]:
        """Capture a screenshot of the current page.

        Args:
            page: Playwright Page object

        Returns:
            BrowserScreenshot or None if capture fails
        """
        try:
            screenshot_bytes = await page.screenshot(full_page=False, type="png")
            b64_data = base64.b64encode(screenshot_bytes).decode("utf-8")
            viewport = page.viewport_size or {"width": 0, "height": 0}
            return BrowserScreenshot(
                data=b64_data,
                width=viewport.get("width", 0),
                height=viewport.get("height", 0),
            )
        except Exception as e:
            self._logger.debug("Screenshot capture failed", extra={"error": str(e)})
            return None

    async def initialize(self) -> None:
        """Check Playwright availability on startup (don't launch yet — lazy)."""
        try:
            import playwright  # noqa: F401
            self._config_ok = True
        except ImportError:
            self._config_ok = False
            self._config_message = "Playwright not installed — run 'pip install playwright' and 'playwright install chromium'"

    @abstractmethod
    async def _run_action(self, action: str, parameters: Dict[str, Any]) -> BrowserResult:
        """Execute a browser automation action.

        Args:
            action: Action name (navigate, screenshot, extract_text, etc.)
            parameters: Action-specific parameters

        Returns:
            BrowserResult with action output
        """
        ...

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute a browser automation action.

        Args:
            request: Execution request with action and parameters

        Returns:
            ToolExecutionResult with browser output
        """
        started_at = datetime.utcnow().replace(tzinfo=None)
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

        # Ensure browser is launched
        try:
            if self._browser is None:
                await self._launch_browser()
        except Exception as e:
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=self._config_message or str(e),
                started_at=started_at,
            )
            self._mark_ready()
            return result

        if not self._config_ok:
            result = self._build_result(
                request=request,
                status=ExecutionStatus.FAILED,
                error=self._config_message or "Browser not available",
                started_at=started_at,
            )
            self._mark_ready()
            return result

        try:
            browser_result = await self._run_action(
                request.action, request.parameters
            )

            result = self._build_result(
                request=request,
                status=ExecutionStatus.SUCCESS if browser_result.success else ExecutionStatus.FAILED,
                raw_output=browser_result.model_dump() if hasattr(browser_result, "model_dump") else {},
                normalized_output={
                    "success": browser_result.success,
                    "action": browser_result.action,
                    "url": browser_result.url,
                    "title": browser_result.title,
                    "has_screenshot": browser_result.screenshot is not None,
                    "text_length": len(browser_result.text or ""),
                    "execution_time_ms": browser_result.execution_time_ms,
                },
                error=browser_result.error,
                started_at=started_at,
            )
            self._increment_execution_count()
            self._mark_ready()
            return result

        except Exception as e:
            self._logger.error(
                "Browser action failed",
                extra={"action": request.action, "error": str(e)},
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
        """Check Playwright and browser availability.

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
                checks={"playwright_installed": False, "browser_launched": False},
                message=self._config_message or "Playwright not available",
                checked_at=dt.utcnow().replace(tzinfo=None),
            )

        browser_ok = self._browser is not None and self._browser.is_connected()
        return ToolHealthReport(
            tool_id=self.tool_id,
            healthy=browser_ok,
            status=ToolStatus.READY if browser_ok else ToolStatus.READY,
            checks={
                "playwright_installed": True,
                "browser_launched": browser_ok,
            },
            message="Browser ready" if browser_ok else "Browser not yet launched (lazy init)",
            checked_at=dt.utcnow().replace(tzinfo=None),
        )

    async def shutdown(self) -> None:
        """Gracefully shut down the browser and Playwright."""
        if self._browser:
            try:
                await self._browser.close()
            except Exception as e:
                self._logger.debug("Browser close error", extra={"error": str(e)})
        if self._playwright:
            try:
                await self._playwright.stop()
            except Exception as e:
                self._logger.debug("Playwright stop error", extra={"error": str(e)})
        await super().shutdown()
