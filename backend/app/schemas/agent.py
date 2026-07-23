"""Pydantic schemas for agent and collaboration API endpoints."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class AgentInfo(BaseModel):
    """Summary of one registered agent."""

    name: str = Field(description="Agent name")
    agent_type: str = Field(description="Agent type (blue_team, dfir, red_team, etc.)")
    version: str = Field(description="Agent version")
    capabilities: List[str] = Field(description="Agent capabilities")
    enabled: bool = Field(description="Whether the agent is enabled")
    healthy: bool = Field(description="Whether the agent is healthy")
    status: str = Field(description="Runtime status")
    tags: List[str] = Field(default_factory=list, description="Agent tags")


class AgentListResponse(BaseModel):
    """Response listing all registered agents."""

    agents: List[AgentInfo] = Field(description="List of agents")
    total: int = Field(description="Total count")


class AgentExecuteRequest(BaseModel):
    """Request to directly execute an agent."""

    task_type: str = Field(default="general", description="Type of task")
    description: str = Field(default="", description="Task description")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Agent parameters")


class AgentExecuteResponse(BaseModel):
    """Response from agent execution."""

    success: bool = Field(description="Whether execution succeeded")
    agent_name: str = Field(description="Agent that executed")
    agent_type: str = Field(description="Agent type")
    output: Dict[str, Any] = Field(default_factory=dict, description="Agent output")
    summary: str = Field(default="", description="Human-readable summary")
    confidence: float = Field(default=0.0, description="Confidence score")
    error: Optional[str] = Field(default=None, description="Error message if failed")
    execution_time_ms: Optional[float] = Field(default=None, description="Duration in ms")


class CollaborateRequest(BaseModel):
    """Request to run a multi-agent collaboration."""

    strategy: str = Field(description="Strategy: 'chain', 'fan_out', or 'consensus'")
    task_type: str = Field(default="investigation", description="Type of task")
    description: str = Field(default="", description="Task description")
    agent_names: List[str] = Field(description="Ordered list of agent names to involve")
    parameters: Dict[str, Any] = Field(default_factory=dict, description="Task parameters")


class AgentResultResponse(BaseModel):
    """Result from a single agent in a collaboration."""

    agent_name: str = Field(description="Agent name")
    agent_type: str = Field(description="Agent type")
    success: bool = Field(description="Whether the agent succeeded")
    summary: str = Field(default="", description="Agent summary")
    confidence: float = Field(default=0.0, description="Confidence score")
    error: Optional[str] = Field(default=None, description="Error if failed")
    execution_time_ms: float = Field(default=0.0, description="Duration in ms")


class CollaborateResponse(BaseModel):
    """Response from a multi-agent collaboration."""

    collaboration_id: str = Field(description="Collaboration ID for tracking")
    strategy: str = Field(description="Strategy used")
    status: str = Field(description="Status: completed/failed")
    results: List[AgentResultResponse] = Field(default_factory=list, description="Per-agent results")
    handoff: Optional[Dict[str, Any]] = Field(default=None, description="Accumulated handoff data")
    summary: str = Field(default="", description="Overall collaboration summary")
    created_at: datetime = Field(description="When the collaboration started")
    completed_at: Optional[datetime] = Field(default=None, description="When completed")


class CollaborationStatusResponse(BaseModel):
    """Status of an in-progress or completed collaboration."""

    collaboration_id: str = Field(description="Collaboration ID")
    strategy: str = Field(description="Strategy used")
    status: str = Field(description="Status: pending/running/completed/failed")
    results_count: int = Field(default=0, description="Number of completed agent results")
    total_agents: int = Field(default=0, description="Total number of agents")
    created_at: datetime = Field(description="When the collaboration started")
    completed_at: Optional[datetime] = Field(default=None, description="When completed")
