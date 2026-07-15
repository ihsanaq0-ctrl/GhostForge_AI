"""Orchestration endpoints for GhostForge AI API v1."""

import logging
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_orchestrator, get_current_user
from app.orchestrator import (
    Orchestrator,
    OrchestrationTask,
    SubmitTaskRequest,
    TaskStatusResponse,
    TaskResultResponse,
    OrchestratorStatsResponse,
    OrchestratorHealthResponse,
)
from app.orchestrator.base.types import TaskStatus, TaskType
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/tasks", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def submit_task(
    request: SubmitTaskRequest,
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    """Submit a task for orchestration.

    Args:
        request: Task submission request
        orchestrator: Orchestrator instance (injected)

    Returns:
        Task submission response with task_id, decision_id, status

    Raises:
        HTTPException: If task submission fails
    """
    try:
        task = OrchestrationTask(
            task_type=request.task_type,
            title=request.title,
            description=request.description,
            organization_id=request.organization_id,
            priority=request.priority,
            context=request.context,
        )

        result = await orchestrator.submit_task(task)

        logger.info(
            "Task submitted via API",
            extra={
                "task_id": str(task.task_id),
                "decision_id": str(result.decision_id),
                "component": "orchestrator.api",
            },
        )

        return {
            "task_id": str(task.task_id),
            "decision_id": str(result.decision_id),
            "status": result.status.value,
            "created_at": task.created_at.isoformat(),
        }

    except Exception as e:
        logger.error(
            f"Task submission failed: {e}",
            extra={
                "error_type": type(e).__name__,
                "component": "orchestrator.api",
            },
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task submission failed: {str(e)}",
        )


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(
    task_id: UUID,
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> TaskStatusResponse:
    """Get task status.

    Args:
        task_id: Task ID
        orchestrator: Orchestrator instance (injected)

    Returns:
        Task status information

    Raises:
        HTTPException: If task not found
    """
    task = await orchestrator.get_task(task_id)

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    return TaskStatusResponse(
        task_id=task.task_id,
        status=task.status,
        task_type=task.task_type,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("/tasks/{task_id}/result", response_model=TaskResultResponse)
async def get_task_result(
    task_id: UUID,
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> TaskResultResponse:
    """Get task execution result.

    Args:
        task_id: Task ID
        orchestrator: Orchestrator instance (injected)

    Returns:
        Task execution result

    Raises:
        HTTPException: If task not found or not completed
    """
    result = await orchestrator.get_task_result(task_id)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task result for {task_id} not found or task still executing",
        )

    return TaskResultResponse(
        task_id=result.task_id,
        decision_id=result.decision_id,
        status=result.status,
        success=result.success,
        summary=result.summary,
        findings=result.findings,
        recommendations=result.recommendations,
        confidence_score=result.confidence_score,
        tool_execution_ids=result.tool_execution_ids,
        memory_ids=result.memory_ids,
        completed_at=result.completed_at,
    )


@router.post("/tasks/{task_id}/cancel", response_model=Dict[str, Any])
async def cancel_task(
    task_id: UUID,
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    """Cancel a task.

    Args:
        task_id: Task ID
        orchestrator: Orchestrator instance (injected)

    Returns:
        Cancellation result

    Raises:
        HTTPException: If task cannot be cancelled
    """
    cancelled = await orchestrator.cancel_task(task_id)

    if not cancelled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task {task_id} cannot be cancelled (not found or already completed)",
        )

    logger.info(
        "Task cancelled via API",
        extra={
            "task_id": str(task_id),
            "component": "orchestrator.api",
        },
    )

    return {
        "task_id": str(task_id),
        "cancelled": True,
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/stats", response_model=OrchestratorStatsResponse)
async def get_stats(
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> OrchestratorStatsResponse:
    """Get orchestrator statistics.

    Args:
        orchestrator: Orchestrator instance (injected)

    Returns:
        Orchestrator statistics
    """
    stats = await orchestrator.get_stats()

    return OrchestratorStatsResponse(
        total_tasks=stats.get("total_tasks", 0),
        completed_tasks=stats.get("completed_tasks", 0),
        failed_tasks=stats.get("failed_tasks", 0),
        cancelled_tasks=stats.get("cancelled_tasks", 0),
        active_tasks=stats.get("active_tasks", 0),
        pending_tasks=stats.get("pending_tasks", 0),
        timestamp=datetime.utcnow(),
    )


@router.get("/health", response_model=OrchestratorHealthResponse)
async def health_check(
    current_user: dict = Depends(get_current_user),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> OrchestratorHealthResponse:
    """Health check orchestrator.

    Args:
        orchestrator: Orchestrator instance (injected)

    Returns:
        Orchestrator health status
    """
    health = await orchestrator.health_check()
    stats_dict = health.get("statistics", {})

    return OrchestratorHealthResponse(
        status=health.get("status", "unknown"),
        timestamp=datetime.fromisoformat(health.get("timestamp", datetime.utcnow().isoformat())),
        statistics=OrchestratorStatsResponse(
            total_tasks=stats_dict.get("total_tasks", 0),
            completed_tasks=stats_dict.get("completed_tasks", 0),
            failed_tasks=stats_dict.get("failed_tasks", 0),
            cancelled_tasks=stats_dict.get("cancelled_tasks", 0),
            active_tasks=stats_dict.get("active_tasks", 0),
            pending_tasks=stats_dict.get("pending_tasks", 0),
            timestamp=datetime.utcnow(),
        ),
        error=health.get("error"),
    )
