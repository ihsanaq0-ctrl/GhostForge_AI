"""Orchestration request/response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field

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
    organization_id: Optional[UUID] = None
    priority: int = Field(ge=0, le=100, default=50)
    context: Dict[str, Any] = Field(default_factory=dict)

    class Config:
        use_enum_values = False


class TaskStatusResponse(BaseModel):
    """Response with task status."""

    task_id: UUID
    status: TaskStatus
    task_type: TaskType
    created_at: datetime
    updated_at: datetime

    class Config:
        use_enum_values = False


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

    class Config:
        use_enum_values = False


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
