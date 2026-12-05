"""Pydantic v2 models for orchestration."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.orchestrator.base.types import ExecutionStrategy, TaskStatus, TaskType


class OrchestrationTask(BaseModel):
    """Represents a task for orchestration."""

    task_id: UUID = Field(default_factory=uuid4)
    task_type: TaskType
    title: str = Field(min_length=1, max_length=256)
    description: str = Field(max_length=2048)
    organization_id: Optional[int] = None
    priority: int = Field(ge=0, le=100, default=50)
    status: TaskStatus = TaskStatus.PENDING
    context: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(use_enum_values=False)


class PlanStep(BaseModel):
    """A single step in an execution plan."""

    step_id: UUID = Field(default_factory=uuid4)
    agent_id: UUID
    agent_type: str = Field(min_length=1, max_length=50)
    description: str = Field(max_length=512)
    required_tools: List[str] = Field(default_factory=list)
    depends_on: List[UUID] = Field(default_factory=list)
    parameters: Dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(ge=1, le=3600, default=300)

    model_config = ConfigDict(use_enum_values=False)


class ExecutionPlan(BaseModel):
    """Plan for orchestrating a task."""

    plan_id: UUID = Field(default_factory=uuid4)
    decision_id: UUID
    task_id: UUID
    selected_agents: List[UUID] = Field(min_length=1)
    execution_strategy: ExecutionStrategy = ExecutionStrategy.SEQUENTIAL
    steps: List[PlanStep] = Field(min_length=1)
    estimated_duration_seconds: int = Field(ge=1, le=86400, default=300)
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    context_relevance: float = Field(ge=0.0, le=1.0, default=0.0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(use_enum_values=False)


class OrchestrationResult(BaseModel):
    """Result of orchestrating a task."""

    task_id: UUID
    decision_id: UUID
    plan_id: UUID
    tool_execution_ids: List[UUID] = Field(default_factory=list)
    memory_ids: List[UUID] = Field(default_factory=list)
    embedding_ids: List[UUID] = Field(default_factory=list)
    success: bool = False
    status: TaskStatus = TaskStatus.COMPLETED
    summary: str = Field(max_length=1024, default="")
    findings: Dict[str, Any] = Field(default_factory=dict)
    recommendations: List[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    confidence_score: float = Field(ge=0.0, le=1.0, default=0.0)
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(use_enum_values=False)
