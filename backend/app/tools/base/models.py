"""Pydantic v2 schemas for the Tool Manager system."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.tools.base.types import CredentialType, ExecutionStatus, ToolStatus, ToolType


class ToolMetadata(BaseModel):
    """Frozen/immutable tool identity descriptor."""

    model_config = ConfigDict(frozen=True)

    tool_id: UUID = Field(default_factory=uuid4, description="Unique tool identifier")
    name: str = Field(
        min_length=3, max_length=128, description="Tool name (kebab-case recommended)"
    )
    description: str = Field(max_length=512, description="Tool description")
    version: str = Field(
        pattern=r"^\d+\.\d+\.\d+$", description="Semantic version (e.g., 1.0.0)"
    )
    tool_type: ToolType = Field(description="Tool operational type")
    enabled: bool = Field(default=True, description="Whether tool is enabled")
    requires_credentials: bool = Field(
        default=False, description="Whether tool requires credentials"
    )
    credential_type: CredentialType = Field(
        default=CredentialType.NONE, description="Type of credentials required"
    )
    supported_actions: List[str] = Field(
        default_factory=list, description="Actions this tool supports"
    )
    timeout_seconds: int = Field(
        default=300, ge=1, le=3600, description="Default timeout in seconds"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        description="Creation timestamp (UTC)",
    )
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    config: Dict[str, Any] = Field(default_factory=dict, description="Tool-specific config")

    @field_validator("supported_actions", mode="before")
    @classmethod
    def deduplicate_actions(cls, v: List[str]) -> List[str]:
        """Deduplicate supported actions."""
        if isinstance(v, list):
            return list(set(v))
        return v or []


class ToolRuntimeState(BaseModel):
    """Mutable runtime state of a tool (held in-memory only)."""

    tool_id: UUID = Field(description="Tool ID")
    status: ToolStatus = Field(default=ToolStatus.INITIALIZING, description="Current status")
    last_heartbeat: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        description="Last heartbeat timestamp",
    )
    active_execution_id: Optional[str] = Field(default=None, description="Currently executing task")
    error_message: Optional[str] = Field(default=None, description="Latest error message")
    execution_count: int = Field(default=0, description="Total executions")
    error_count: int = Field(default=0, description="Total errors encountered")


class ToolExecutionRequest(BaseModel):
    """Input envelope for tool.execute() calls."""

    tool_execution_id: str = Field(
        default_factory=lambda: str(uuid4()),
        description="Unique execution ID (primary trace key)",
    )
    tool_name: str = Field(description="Name of tool to execute")
    action: str = Field(description="Specific action being invoked")
    parameters: Dict[str, Any] = Field(description="Action-specific parameters")
    decision_id: Optional[str] = Field(
        default=None, description="Links back to agent decision"
    )
    agent_id: Optional[UUID] = Field(default=None, description="Requesting agent")
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    user_id: Optional[str] = Field(default=None, description="Requesting user (audit)")
    correlation_id: Optional[str] = Field(
        default=None, description="Distributed tracing ID"
    )
    timeout_seconds: int = Field(
        default=300, ge=1, le=3600, description="Per-request timeout override"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

    @field_validator("user_id", "organization_id", mode="before")
    @classmethod
    def _coerce_ids_to_str(cls, v):
        """Accept int/UUID user and org IDs from auth contexts."""
        if v is None or isinstance(v, str):
            return v
        return str(v)


class ToolExecutionResult(BaseModel):
    """Output envelope from tool.execute() calls."""

    tool_execution_id: str = Field(description="Mirrors request ID for correlation")
    decision_id: Optional[str] = Field(default=None, description="Passed through from request")
    tool_name: str = Field(description="Tool that executed")
    action: str = Field(description="Action executed")
    status: ExecutionStatus = Field(description="Execution status")
    raw_output: Dict[str, Any] = Field(default_factory=dict, description="Unmodified tool output")
    normalized_output: Dict[str, Any] = Field(
        default_factory=dict, description="Standardized schema output"
    )
    error: Optional[str] = Field(default=None, description="Error message if failed")
    started_at: Optional[datetime] = Field(default=None, description="Execution start time")
    completed_at: Optional[datetime] = Field(default=None, description="Execution completion")
    execution_time_ms: Optional[float] = Field(default=None, description="Duration in ms")
    agent_id: Optional[UUID] = Field(default=None, description="Requesting agent")
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")


class ToolHealthReport(BaseModel):
    """Health check report from a tool."""

    tool_id: UUID = Field(description="Tool ID")
    healthy: bool = Field(description="Whether tool is healthy")
    status: ToolStatus = Field(description="Tool status")
    checks: Dict[str, bool] = Field(
        default_factory=dict, description="Individual health check results"
    )
    message: str = Field(description="Health status message")
    checked_at: datetime = Field(description="When health check was performed")
