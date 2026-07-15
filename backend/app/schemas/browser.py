"""Pydantic schemas for browser automation API endpoints."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class BrowserActionRequest(BaseModel):
    """Request to execute a browser action."""

    action: str = Field(description="Action: navigate, screenshot, extract_text, extract_table, fill_form, click, get_html, execute_js")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action parameters")


class BrowserActionResult(BaseModel):
    """Response from a browser action execution."""

    success: bool = Field(description="Whether the action succeeded")
    action: str = Field(description="Action that was executed")
    tool_name: str = Field(description="Tool that executed")
    url: Optional[str] = Field(default=None, description="Current page URL")
    title: Optional[str] = Field(default=None, description="Page title")
    text: Optional[str] = Field(default=None, description="Extracted text")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Structured result data")
    html: Optional[str] = Field(default=None, description="HTML source")
    has_screenshot: bool = Field(default=False, description="Whether a screenshot was captured")
    screenshot_data: Optional[str] = Field(default=None, description="Base64-encoded PNG screenshot")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    execution_time_ms: Optional[float] = Field(default=None, description="Duration in ms")


class BrowserToolInfo(BaseModel):
    """Summary of one browser automation tool."""

    name: str = Field(description="Tool name")
    version: str = Field(description="Tool version")
    enabled: bool = Field(description="Whether the tool is enabled")
    supported_actions: List[str] = Field(description="Actions this tool supports")
    healthy: bool = Field(description="Whether the tool passed health check")
    status: str = Field(description="Runtime status")
    config_message: str = Field(default="", description="Configuration status")
    tags: List[str] = Field(default_factory=list, description="Tool tags")


class BrowserToolListResponse(BaseModel):
    """Response listing browser automation tools."""

    tools: List[BrowserToolInfo] = Field(description="List of browser tools")
    total: int = Field(description="Total count")


class BrowserHealthResponse(BaseModel):
    """Detailed health for a browser tool."""

    name: str = Field(description="Tool name")
    healthy: bool = Field(description="Whether the tool is healthy")
    status: str = Field(description="Runtime status")
    checks: Dict[str, bool] = Field(default_factory=dict, description="Individual check results")
    message: str = Field(default="", description="Health message")
    checked_at: datetime = Field(description="When health was checked")
