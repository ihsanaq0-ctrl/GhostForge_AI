"""Pydantic v2 schemas for the Agent Registry system."""

from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agents.base.types import AgentCapability, AgentStatus, AgentType, ExecutionStatus


class AgentMetadata(BaseModel):
    """Frozen/immutable agent identity descriptor."""

    model_config = ConfigDict(frozen=True)

    agent_id: UUID = Field(default_factory=uuid4, description="Unique agent identifier")
    name: str = Field(min_length=3, max_length=128, description="Agent name")
    description: str = Field(max_length=512, description="Agent description")
    version: str = Field(
        pattern=r"^\d+\.\d+\.\d+$", description="Semantic version (e.g., 1.0.0)"
    )
    agent_type: AgentType = Field(description="Agent type/role")
    capabilities: List[AgentCapability] = Field(
        default_factory=list, description="Supported agent capabilities"
    )
    enabled: bool = Field(default=True, description="Whether agent is enabled")
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        description="Creation timestamp (UTC)",
    )
    config: Dict[str, Any] = Field(
        default_factory=dict, description="Agent-specific configuration"
    )
    tags: List[str] = Field(default_factory=list, description="Agent tags for categorization")

    @field_validator("capabilities", mode="before")
    @classmethod
    def deduplicate_capabilities(cls, v: List[AgentCapability]) -> List[AgentCapability]:
        """Deduplicate capabilities list."""
        if isinstance(v, list):
            return list(set(v))
        return v or []


class AgentRuntimeState(BaseModel):
    """Mutable runtime state of an agent (held in-memory only)."""

    agent_id: UUID = Field(description="Agent ID")
    status: AgentStatus = Field(default=AgentStatus.INITIALIZING, description="Current status")
    last_heartbeat: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        description="Last heartbeat timestamp",
    )
    active_task_id: Optional[str] = Field(default=None, description="Currently executing task")
    error_message: Optional[str] = Field(default=None, description="Latest error message")
    task_count: int = Field(default=0, description="Total tasks executed")
    error_count: int = Field(default=0, description="Total errors encountered")


class AgentExecutionContext(BaseModel):
    """Input envelope for agent.execute() calls."""

    task_id: str = Field(description="Unique task identifier")
    capability: AgentCapability = Field(description="Required capability")
    payload: Dict[str, Any] = Field(description="Task-specific payload")
    organization_id: int = Field(description="Organization ID for RBAC and audit")
    user_id: int = Field(description="User ID for RBAC and audit")
    correlation_id: str = Field(description="Correlation ID for trace logging")
    timeout_seconds: int = Field(
        default=300, ge=1, le=3600, description="Task timeout in seconds (1-3600)"
    )
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class AgentExecutionResult(BaseModel):
    """Output envelope from agent.execute() calls."""

    task_id: str = Field(description="Task identifier")
    agent_id: UUID = Field(description="Agent that executed the task")
    status: ExecutionStatus = Field(description="Execution status")
    output: Optional[Dict[str, Any]] = Field(default=None, description="Task output")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    started_at: datetime = Field(description="Execution start time")
    completed_at: datetime = Field(description="Execution completion time")
    duration_ms: int = Field(description="Total execution duration in milliseconds")
    decision_id: Optional[str] = Field(
        default=None,
        description="Decision ID for outcome learning and feedback engine (Phase 3+). Example: DEC-1029",
    )

    @property
    def reason(self) -> Optional[str]:
        """Backward-compatible alias for ``error`` used by RL agents."""
        return self.error


class AgentHealthReport(BaseModel):
    """Health check report from an agent."""

    agent_id: UUID = Field(description="Agent ID")
    healthy: bool = Field(description="Whether agent is healthy")
    status: AgentStatus = Field(description="Agent status")
    checks: Dict[str, bool] = Field(
        default_factory=dict, description="Individual health check results"
    )
    message: str = Field(description="Health status message")
    checked_at: datetime = Field(description="When health check was performed")
