"""Pydantic schemas for integration and notification API endpoints."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class IntegrationInfo(BaseModel):
    """Summary of one registered integration tool."""

    name: str = Field(description="Tool name")
    tool_type: str = Field(description="Tool type category")
    version: str = Field(description="Tool version")
    enabled: bool = Field(description="Whether the tool is enabled")
    supported_actions: List[str] = Field(description="Actions this tool supports")
    healthy: bool = Field(description="Whether the tool passed health check")
    status: str = Field(description="Runtime status")
    config_message: str = Field(default="", description="Configuration status message")
    tags: List[str] = Field(default_factory=list, description="Tool tags")


class IntegrationListResponse(BaseModel):
    """Response listing all registered integrations."""

    integrations: List[IntegrationInfo] = Field(description="List of integrations")
    total: int = Field(description="Total count")


class IntegrationExecuteRequest(BaseModel):
    """Request to execute an action on an integration tool."""

    action: str = Field(description="Action to perform (e.g. fetch_alerts, check_ip)")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Action parameters")


class IntegrationExecuteResponse(BaseModel):
    """Response from executing an integration tool action."""

    success: bool = Field(description="Whether execution succeeded")
    action: str = Field(description="Action that was executed")
    tool_name: str = Field(description="Tool that executed")
    output: Dict[str, Any] = Field(default_factory=dict, description="Execution output")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    execution_time_ms: Optional[float] = Field(default=None, description="Duration in ms")


class IntegrationHealthResponse(BaseModel):
    """Detailed health for one integration."""

    name: str = Field(description="Tool name")
    healthy: bool = Field(description="Whether the tool is healthy")
    status: str = Field(description="Runtime status")
    checks: Dict[str, bool] = Field(default_factory=dict, description="Individual check results")
    message: str = Field(default="", description="Health message")
    checked_at: datetime = Field(description="When health was checked")


class NotificationRequest(BaseModel):
    """Request to send a notification via Slack or email."""

    channel: str = Field(description="Delivery channel: 'slack' or 'email'")
    to: str = Field(description="Recipient — channel name or email address")
    subject: str = Field(default="", description="Message subject")
    body: str = Field(description="Message body")
    severity: str = Field(default="info", description="Severity: critical/high/medium/low/info")


class NotificationResponse(BaseModel):
    """Confirmation that a notification was sent."""

    success: bool = Field(description="Whether delivery succeeded")
    channel: str = Field(description="Channel used")
    to: str = Field(description="Recipient")
    message: str = Field(default="Notification sent", description="Status message")
    error: Optional[str] = Field(default=None, description="Error message if failed")
