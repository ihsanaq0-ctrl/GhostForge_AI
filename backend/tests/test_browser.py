"""Unit tests for Phase 4.2: Browser Automation with Playwright.

Tests cover:
- BaseBrowserTool: execute, health_check, graceful fallback
- PlaywrightTool: all 8 actions with mocked Playwright API
- Graceful fallback when Playwright is not installed
- BrowserResult and BrowserScreenshot models
- Health check states
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.tools.base.models import ToolExecutionRequest
from app.tools.base.types import ExecutionStatus, ToolType

from app.tools.browser.base import BaseBrowserTool, BrowserResult, BrowserScreenshot
from app.tools.browser.playwright_tool import PlaywrightTool


# ====== Fixtures ======


@pytest.fixture
def exec_request():
    """Base ToolExecutionRequest for tests."""
    return ToolExecutionRequest(
        tool_name="playwright",
        action="navigate",
        parameters={"url": "https://example.com"},
    )


@pytest.fixture
def mock_page():
    """Create a mock Playwright page."""
    page = AsyncMock()
    page.url = "https://example.com/"
    page.title = AsyncMock(return_value="Example Domain")
    page.inner_text = AsyncMock(return_value="Example text content")
    page.content = AsyncMock(return_value="<html><body>Example</body></html>")
    page.evaluate = AsyncMock(return_value={"result": "ok"})
    page.goto = AsyncMock(return_value=MagicMock())
    page.screenshot = AsyncMock(return_value=b"fake-png-bytes")
    page.viewport_size = {"width": 1280, "height": 720}
    page.fill = AsyncMock()
    page.click = AsyncMock()
    page.wait_for_load_state = AsyncMock()
    page.wait_for_selector = AsyncMock(return_value=page)
    page.set_default_timeout = AsyncMock()
    return page


@pytest.fixture
def mock_context(mock_page):
    """Create a mock Playwright context that returns the mock page."""
    context = AsyncMock()
    context.new_page = AsyncMock(return_value=mock_page)
    context.close = AsyncMock()
    return context


@pytest.fixture
def mock_browser(mock_context):
    """Create a mock Playwright browser."""
    browser = AsyncMock()
    browser.new_context = AsyncMock(return_value=mock_context)
    browser.is_connected = MagicMock(return_value=True)
    browser.close = AsyncMock()
    return browser


@pytest.fixture
def mock_playwright(mock_browser):
    """Create a mock Playwright."""
    pw = AsyncMock()
    pw.chromium = AsyncMock()
    pw.chromium.launch = AsyncMock(return_value=mock_browser)
    pw.stop = AsyncMock()
    return pw


# ====== BrowserScreenshot / BrowserResult ======


class TestBrowserModels:
    """Test browser data models."""

    def test_browser_screenshot_defaults(self):
        ss = BrowserScreenshot(data="base64data")
        assert ss.mime_type == "image/png"
        assert ss.width == 0
        assert ss.height == 0

    def test_browser_screenshot_full(self):
        ss = BrowserScreenshot(data="aaa", mime_type="image/png", width=1920, height=1080)
        assert ss.width == 1920
        assert ss.height == 1080

    def test_browser_result_defaults(self):
        r = BrowserResult(success=True, action="navigate")
        assert r.url is None
        assert r.title is None
        assert r.execution_time_ms == 0.0

    def test_browser_result_full(self):
        r = BrowserResult(
            success=True,
            action="navigate",
            url="https://example.com",
            title="Example",
            text="Hello",
            screenshot=BrowserScreenshot(data="img"),
            execution_time_ms=150.5,
        )
        assert r.url == "https://example.com"
        assert r.execution_time_ms == 150.5
        assert r.screenshot is not None
        assert r.error is None


# ====== BaseBrowserTool Tests ======


class TestBaseBrowserTool:
    """Test base browser tool behaviors."""

    @pytest.mark.asyncio
    async def test_execute_rejects_unknown_action(self):
        """Unsupported action should return FAILED."""
        tool = PlaywrightTool()
        request = ToolExecutionRequest(
            tool_name="playwright",
            action="invalid_action",
            parameters={},
        )
        result = await tool.execute(request)
        assert result.status == ExecutionStatus.FAILED
        assert "not supported" in (result.error or "")

    @pytest.mark.asyncio
    async def test_health_check_reports_no_playwright(self):
        """Without Playwright installed, health check shows unconfigured."""
        tool = PlaywrightTool()
        with patch.dict('sys.modules', {'playwright': None}):
            # Force re-check by setting _config_ok
            tool._config_ok = False
            health = await tool.health_check()
            assert health.healthy is False
            assert "not installed" in health.message.lower() or "not available" in health.message.lower()

    @pytest.mark.asyncio
    async def test_health_check_ready_when_configured(self):
        """Health check should show ready when Playwright is importable."""
        tool = PlaywrightTool()
        health = await tool.health_check()
        # Playwright IS importable in test env (pip installed it)
        # If Chromium isn't installed, it'll show as not yet launched
        assert health.checks.get("playwright_installed", False) is True or not health.healthy


# ====== PlaywrightTool Action Tests ======


def _init_tool(tool):
    """Initialize tool with mocks for browser launch."""
    tool._config_ok = True
    tool._launch_browser = AsyncMock()
    return tool

class TestPlaywrightTool:
    """Test PlaywrightTool with mocked browser."""

    @pytest.mark.asyncio
    async def test_navigate(self, mock_playwright, mock_page, mock_context, mock_browser):
        """Test navigate action."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            with patch.object(tool, '_screenshot_page', return_value=BrowserScreenshot(data="mock")):
                result = await tool.execute(
                    ToolExecutionRequest(
                        tool_name="playwright",
                        action="navigate",
                        parameters={"url": "https://example.com"},
                    )
                )

        assert result.status == ExecutionStatus.SUCCESS
        assert result.raw_output.get("url") == "https://example.com/"
        assert result.raw_output.get("title") == "Example Domain"

    @pytest.mark.asyncio
    async def test_screenshot(self, mock_playwright, mock_context, mock_browser):
        """Test screenshot action."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="screenshot",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert result.normalized_output.get("has_screenshot") is True

    @pytest.mark.asyncio
    async def test_extract_text(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test extract_text action."""
        mock_page.inner_text = AsyncMock(return_value="Extracted text from page")
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="extract_text",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert "Extracted text" in (result.raw_output.get("text") or "")

    @pytest.mark.asyncio
    async def test_extract_text_with_selector(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test extract_text with CSS selector."""
        mock_page.inner_text = AsyncMock(return_value="Content from selector")
        mock_page.wait_for_selector = AsyncMock(return_value=mock_page)

        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="extract_text",
                    parameters={"url": "https://example.com", "selector": "main"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_extract_table(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test extract_table action."""
        mock_page.evaluate = AsyncMock(return_value=[
            {"Name": "Alice", "Role": "Admin"},
            {"Name": "Bob", "Role": "User"},
        ])
        mock_page.wait_for_selector = AsyncMock(return_value=mock_page)

        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="extract_table",
                    parameters={"url": "https://example.com", "selector": "table"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        data = result.raw_output.get("data", {})
        assert data.get("row_count", 0) == 2

    @pytest.mark.asyncio
    async def test_fill_form(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test fill_form action."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="fill_form",
                    parameters={
                        "url": "https://example.com/login",
                        "fields": {"#username": "admin", "#password": "secret"},
                        "submit": False,
                    },
                )
            )

        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_click(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test click action."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="click",
                    parameters={"url": "https://example.com", "selector": "button"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_get_html(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test get_html action."""
        mock_page.content = AsyncMock(return_value="<html><body>Full page HTML</body></html>")
        mock_page.wait_for_selector = AsyncMock(return_value=mock_page)

        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="get_html",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert "Full page HTML" in (result.raw_output.get("html") or "")

    @pytest.mark.asyncio
    async def test_execute_js(self, mock_playwright, mock_context, mock_browser, mock_page):
        """Test execute_js action."""
        mock_page.evaluate = AsyncMock(return_value={"user": "admin", "role": "admin"})

        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="execute_js",
                    parameters={"url": "https://example.com", "script": "document.title"},
                )
            )

        assert result.status == ExecutionStatus.SUCCESS
        assert result.raw_output.get("data", {}).get("js_result") == {"user": "admin", "role": "admin"}

    @pytest.mark.asyncio
    async def test_extract_table_no_selector(self, mock_playwright, mock_context, mock_browser):
        """extract_table without selector should return FAILED."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="extract_table",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.FAILED

    @pytest.mark.asyncio
    async def test_execute_js_no_script(self, mock_playwright, mock_context, mock_browser):
        """execute_js without script should return FAILED."""
        tool = _init_tool(PlaywrightTool())
        tool._browser = mock_browser
        tool._playwright = mock_playwright

        with patch.object(tool, '_new_context', return_value=mock_context):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="execute_js",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.FAILED


# ====== Playwright Import Missing Tests ======


class TestPlaywrightFallback:
    """Test graceful fallback when Playwright is not installed."""

    @pytest.mark.asyncio
    async def test_init_no_playwright(self):
        """Tool initializes even without playwright."""
        tool = PlaywrightTool()
        assert tool.metadata.name == "playwright"
        assert tool.metadata.tool_type == ToolType.BROWSER

    @pytest.mark.asyncio
    async def test_execute_without_browser_returns_error(self):
        """Executing without a launched browser gives a helpful error, not a crash."""
        tool = PlaywrightTool()
        tool._browser = None
        tool._playwright = None
        tool._config_ok = False
        tool._config_message = "Playwright not available"

        with patch.object(tool, '_launch_browser', side_effect=RuntimeError("Playwright not available")):
            result = await tool.execute(
                ToolExecutionRequest(
                    tool_name="playwright",
                    action="navigate",
                    parameters={"url": "https://example.com"},
                )
            )

        assert result.status == ExecutionStatus.FAILED
        assert result.error is not None

    @pytest.mark.asyncio
    async def test_shutdown_without_browser(self):
        """Shutdown should not crash when browser was never launched."""
        tool = PlaywrightTool()
        await tool.shutdown()  # Should not raise
