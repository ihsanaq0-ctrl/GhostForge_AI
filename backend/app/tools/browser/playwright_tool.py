"""Concrete Playwright-based browser automation tool.

Provides 8 actions for security dashboard navigation and data extraction:
- navigate: Load a URL
- screenshot: Capture page/selector screenshot
- extract_text: Get visible text from page or selector
- extract_table: Parse HTML table to JSON
- fill_form: Fill and optionally submit a form
- click: Click an element, optionally wait for navigation
- get_html: Get HTML source of page or element
- execute_js: Run custom JavaScript in page context
"""

import time
import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.tools.base.models import ToolMetadata
from app.tools.base.types import ToolType, CredentialType
from app.tools.browser.base import BaseBrowserTool, BrowserResult, BrowserScreenshot


class PlaywrightTool(BaseBrowserTool):
    """Full-featured browser automation tool using Playwright.

    Performs security dashboard navigation, screenshot capture,
    text extraction, form interaction, and JS execution.
    """

    TOOL_TYPE = ToolType.BROWSER
    SUPPORTED_ACTIONS = [
        "navigate",
        "screenshot",
        "extract_text",
        "extract_table",
        "fill_form",
        "click",
        "get_html",
        "execute_js",
    ]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = False

    def __init__(
        self,
        headless: bool = True,
        timeout: int = 30000,
        viewport_width: int = 1280,
        viewport_height: int = 720,
    ) -> None:
        """Initialize Playwright tool.

        Args:
            headless: Run browser in headless mode
            timeout: Default timeout for browser actions (ms)
            viewport_width: Browser viewport width
            viewport_height: Browser viewport height
        """
        metadata = ToolMetadata(
            name="playwright",
            description="Playwright browser automation — navigate, screenshot, extract, interact",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["browser", "playwright", "automation", "screenshot", "free"],
            config={
                "headless": headless,
                "timeout": timeout,
                "viewport": f"{viewport_width}x{viewport_height}",
            },
        )
        super().__init__(metadata)
        self._headless = headless
        self._timeout = timeout
        self._viewport_width = viewport_width
        self._viewport_height = viewport_height
        self._config_ok = False

        # Try importing Playwright to set config status
        try:
            import playwright  # noqa: F401
            self._config_ok = True
        except ImportError:
            self._config_message = "Playwright not installed — run 'pip install playwright' and 'playwright install chromium'"

    async def _run_action(self, action: str, parameters: Dict[str, Any]) -> BrowserResult:
        """Execute a browser action.

        Args:
            action: One of SUPPORTED_ACTIONS
            parameters: Action-specific parameters

        Returns:
            BrowserResult
        """
        action_map = {
            "navigate": self._action_navigate,
            "screenshot": self._action_screenshot,
            "extract_text": self._action_extract_text,
            "extract_table": self._action_extract_table,
            "fill_form": self._action_fill_form,
            "click": self._action_click,
            "get_html": self._action_get_html,
            "execute_js": self._action_execute_js,
        }

        handler = action_map.get(action)
        if handler is None:
            return BrowserResult(
                success=False, action=action, error=f"Unknown action: {action}"
            )

        return await handler(parameters)

    # ====== Action Implementations ======

    async def _action_navigate(self, params: Dict[str, Any]) -> BrowserResult:
        """Navigate to a URL.

        Parameters:
            url (required): Target URL
            wait_until (optional): 'load', 'domcontentloaded', 'networkidle'
        """
        url = params.get("url", "")
        if not url:
            return BrowserResult(success=False, action="navigate", error="URL is required")

        wait_until = params.get("wait_until", "load")
        start = time.monotonic()

        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)
            response = await page.goto(url, wait_until=wait_until)
            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="navigate",
                url=page.url,
                title=await page.title(),
                text=await page.inner_text("body") or "",
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_screenshot(self, params: Dict[str, Any]) -> BrowserResult:
        """Capture a screenshot.

        Parameters:
            url (optional): Navigate here first before screenshot
            full_page (optional): Capture full page (default false)
            selector (optional): CSS selector to capture a specific element
        """
        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            if selector := params.get("selector"):
                element = await page.wait_for_selector(selector)
                screenshot_bytes = await element.screenshot(type="png")
                import base64
                b64_data = base64.b64encode(screenshot_bytes).decode("utf-8")
                screenshot = BrowserScreenshot(data=b64_data)
            else:
                full_page = params.get("full_page", False)
                screenshot = await self._screenshot_page(page)

            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="screenshot",
                url=page.url,
                title=await page.title(),
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_extract_text(self, params: Dict[str, Any]) -> BrowserResult:
        """Extract visible text from the page or a specific element.

        Parameters:
            url (optional): Navigate here first
            selector (optional): CSS selector — extracts body text if omitted
        """
        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            if selector := params.get("selector"):
                element = await page.wait_for_selector(selector)
                text = await element.inner_text()
            else:
                text = await page.inner_text("body")

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="extract_text",
                url=page.url,
                title=await page.title(),
                text=text.strip()[:100000] if text else "",  # cap at 100k chars
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_extract_table(self, params: Dict[str, Any]) -> BrowserResult:
        """Parse an HTML table into a JSON array of objects.

        Parameters:
            url (optional): Navigate here first
            selector (required): CSS selector for the table element
            headers (optional): List of column names (auto-detected from <th> if omitted)
        """
        selector = params.get("selector", "")
        if not selector:
            return BrowserResult(success=False, action="extract_table", error="Table selector is required")

        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            # Extract table data via parameterized JS evaluation (no selector string interpolation)
            data = await page.evaluate(
                """
                (sel) => {
                    const table = document.querySelector(sel);
                    if (!table) return null;

                    const headers = Array.from(table.querySelectorAll('th')).map(th => th.innerText.trim());
                    const rows = Array.from(table.querySelectorAll('tr'));

                    // If header row exists, skip it for data
                    const dataRows = headers.length > 0 ? rows.slice(1) : rows;

                    return dataRows.map(row => {
                        const cells = Array.from(row.querySelectorAll('td, th'));
                        const rowData = {};
                        cells.forEach((cell, i) => {
                            const key = headers[i] || `column_${i}`;
                            rowData[key] = cell.innerText.trim();
                        });
                        return rowData;
                    }).filter(r => Object.keys(r).length > 0);
                }
                """,
                selector,
            )

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            if data is None:
                return BrowserResult(
                    success=False,
                    action="extract_table",
                    error=f"No table found matching selector '{selector}'",
                    url=page.url,
                    screenshot=screenshot,
                    execution_time_ms=elapsed,
                )

            return BrowserResult(
                success=True,
                action="extract_table",
                url=page.url,
                title=await page.title(),
                data={"rows": data, "row_count": len(data)},
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_fill_form(self, params: Dict[str, Any]) -> BrowserResult:
        """Fill form fields and optionally submit.

        Parameters:
            url (optional): Navigate here first
            fields (required): Dict of {selector: value} to fill
            submit (optional): Whether to click the submit button
            submit_selector (optional): CSS selector for submit button (default: 'input[type="submit"]')
        """
        fields = params.get("fields", {})
        if not fields:
            return BrowserResult(success=False, action="fill_form", error="Fields dict is required")

        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            # Fill each field
            for selector, value in fields.items():
                await page.fill(selector, str(value))

            # Optionally submit
            if params.get("submit", False):
                submit_sel = params.get("submit_selector", 'input[type="submit"], button[type="submit"]')
                await page.click(submit_sel)
                await page.wait_for_load_state("networkidle")

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="fill_form",
                url=page.url,
                title=await page.title(),
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_click(self, params: Dict[str, Any]) -> BrowserResult:
        """Click an element and optionally wait for navigation.

        Parameters:
            url (optional): Navigate here first
            selector (required): CSS selector for element to click
            wait_for_navigation (optional): Wait for page load after click (default true)
        """
        selector = params.get("selector", "")
        if not selector:
            return BrowserResult(success=False, action="click", error="Selector is required")

        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            await page.click(selector)

            if params.get("wait_for_navigation", True):
                await page.wait_for_load_state("networkidle")

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="click",
                url=page.url,
                title=await page.title(),
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_get_html(self, params: Dict[str, Any]) -> BrowserResult:
        """Get HTML source of the page or a specific element.

        Parameters:
            url (optional): Navigate here first
            selector (optional): CSS selector — returns full page HTML if omitted
        """
        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            if selector := params.get("selector"):
                element = await page.wait_for_selector(selector)
                html = await element.inner_html()
            else:
                html = await page.content()

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="get_html",
                url=page.url,
                title=await page.title(),
                data={"html_length": len(html)},
                html=html[:500000],  # cap at 500k chars
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()

    async def _action_execute_js(self, params: Dict[str, Any]) -> BrowserResult:
        """Execute custom JavaScript in the page context.

        Parameters:
            url (optional): Navigate here first
            script (required): JavaScript code to execute

        SECURITY: JavaScript runs in a sandboxed browser with route
           interception that blocks requests to private IPs, cloud metadata
           endpoints, and other dangerous destinations. All network requests
           are validated by _is_safe_url() before being sent.
        """
        script = params.get("script", "")
        if not script:
            return BrowserResult(success=False, action="execute_js", error="Script is required")

        self._logger.info(
            f"execute_js called (script length: {len(script)} chars) — "
            f"requests are filtered by route interception"
        )

        start = time.monotonic()
        context = await self._new_context()
        try:
            page = await context.new_page()
            page.set_default_timeout(self._timeout)

            if url := params.get("url"):
                await page.goto(url, wait_until="load")

            result = await page.evaluate(script)

            screenshot = await self._screenshot_page(page)
            elapsed = (time.monotonic() - start) * 1000

            return BrowserResult(
                success=True,
                action="execute_js",
                url=page.url,
                title=await page.title(),
                data={"js_result": result},
                screenshot=screenshot,
                execution_time_ms=elapsed,
            )
        finally:
            await context.close()
