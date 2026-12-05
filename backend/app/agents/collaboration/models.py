"""Pydantic models for agent collaboration — handoff, task delegation, result passing."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class CollaborationStrategy(str, Enum):
    """Strategy for multi-agent collaboration."""

    CHAIN = "chain"
    """Sequential: Agent A → Agent B → Agent C, each receives previous result."""

    FAN_OUT = "fan_out"
    """Parallel: All agents execute independently, results merged at end."""

    CONSENSUS = "consensus"
    """Parallel with voting: Each agent produces a verdict, weighted vote determines outcome."""


class AgentResult(BaseModel):
    """Result from a single agent execution within a collaboration."""

    agent_name: str = Field(description="Name of the agent that executed")
    agent_type: str = Field(description="Type of the agent")
    success: bool = Field(description="Whether the agent succeeded")
    output: Dict[str, Any] = Field(default_factory=dict, description="Agent output data")
    summary: str = Field(default="", description="Human-readable summary")
    confidence: float = Field(default=0.5, ge=0.0, le=1.0, description="Agent's confidence in its output")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    execution_time_ms: float = Field(default=0.0, description="Duration in ms")
    tool_calls: int = Field(default=0, description="Number of tools used")


class AgentHandoff(BaseModel):
    """Data passed from one agent to the next in a chain collaboration."""

    source_agent: str = Field(description="Agent that produced this handoff")
    task_type: str = Field(description="Original task type")
    findings: Dict[str, Any] = Field(default_factory=dict, description="Aggregated findings so far")
    iocs: List[str] = Field(default_factory=list, description="Indicators discovered")
    affected_hosts: List[str] = Field(default_factory=list, description="Affected systems")
    timeline: List[Dict[str, Any]] = Field(default_factory=list, description="Event timeline")
    confidence: float = Field(default=0.5, description="Current confidence score")
    summary: str = Field(default="", description="Accumulated summary")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional context")


class CollaborativeTask(BaseModel):
    """A multi-agent collaboration task."""

    collaboration_id: UUID = Field(default_factory=uuid4, description="Unique collaboration ID")
    strategy: CollaborationStrategy = Field(description="Collaboration strategy")
    task_type: str = Field(description="Type of task (alert, investigation, threat_hunt, etc.)")
    description: str = Field(description="Task description")
    agent_names: List[str] = Field(description="Ordered list of agent names to involve")
    organization_id: Optional[int] = Field(default=None, description="Tenant organization ID")
    user_id: Optional[int] = Field(default=None, description="Initiating user ID")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Task parameters")
    status: str = Field(default="pending", description="Status: pending/running/completed/failed")
    results: List[AgentResult] = Field(default_factory=list, description="Agent results")
    handoff: Optional[AgentHandoff] = Field(default=None, description="Accumulated handoff data")
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = Field(default=None)
