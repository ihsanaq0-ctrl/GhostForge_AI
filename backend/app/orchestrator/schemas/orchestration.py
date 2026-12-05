"""Orchestration request/response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.orchestrator.base.models import (
    ExecutionPlan,
    OrchestrationResult,
    OrchestrationTask,
)
from app.orchestrator.base.types import TaskStatus, TaskType


class SubmitTaskRequest(BaseModel):
    """Request to submit an orchestration task."""

    task_type: TaskType
    title: str = Field(min_length=1, max_length=256)
    description: str = Field(max_length=2048)
    priority: int = Field(ge=0, le=100, default=50)
    organization_id: Optional[int] = None
    context: Dict[str, Any] = Field(default_factory=dict)

    model_config = ConfigDict(use_enum_values=False)


class TaskStatusResponse(BaseModel):
    """Response with task status."""

    task_id: UUID
    status: TaskStatus
    task_type: TaskType
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(use_enum_values=False)


class TaskListItem(BaseModel):
    """Summary entry for task list responses."""

    task_id: UUID
    status: TaskStatus
    task_type: TaskType
    title: str
    target: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(use_enum_values=False)


class TaskListResponse(BaseModel):
    """Paginated/filtered list of orchestration tasks."""

    tasks: List[TaskListItem]
    total: int


class TaskResultResponse(BaseModel):
    """Response with task execution result."""

    task_id: UUID
    decision_id: UUID
    status: TaskStatus
    success: bool
    summary: str
    findings: Dict[str, Any]
    recommendations: List[str]
    confidence_score: float
    tool_execution_ids: List[UUID]
    memory_ids: List[UUID]
    completed_at: datetime

    model_config = ConfigDict(use_enum_values=False)


class OrchestratorStatsResponse(BaseModel):
    """Response with orchestrator statistics."""

    total_tasks: int
    completed_tasks: int
    failed_tasks: int
    cancelled_tasks: int
    active_tasks: int
    pending_tasks: int
    timestamp: datetime


class OrchestratorHealthResponse(BaseModel):
    """Response with orchestrator health status."""

    status: str
    timestamp: datetime
    statistics: OrchestratorStatsResponse
    error: Optional[str] = None
