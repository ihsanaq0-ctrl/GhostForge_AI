"""Orchestration endpoints for GhostForge AI API v1."""

import logging
from typing import Any, Dict, Optional

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_orchestrator, get_auth_context
from app.dependencies.auth import AuthContext
from app.orchestrator import (
    Orchestrator,
    OrchestrationTask,
    SubmitTaskRequest,
    TaskListItem,
    TaskListResponse,
    TaskStatusResponse,
    TaskResultResponse,
    OrchestratorStatsResponse,
    OrchestratorHealthResponse,
)
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/tasks", response_model=Dict[str, Any], status_code=status.HTTP_201_CREATED)
async def submit_task(
    request: SubmitTaskRequest,
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    """Submit a task for orchestration.

    Organization scope is derived from the authenticated context — never
    from the request body.
    """
    try:
        task = OrchestrationTask(
            task_type=request.task_type,
            title=request.title,
            description=request.description,
            organization_id=ctx.organization_id,
            priority=request.priority,
            context=request.context,
        )

        result = await orchestrator.submit_task(task)

        logger.info(
            "Task submitted via API",
            extra={
                "task_id": str(task.task_id),
                "decision_id": str(result.decision_id),
                "organization_id": ctx.organization_id,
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
        ) from e


@router.get("/tasks", response_model=TaskListResponse)
async def list_tasks(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> TaskListResponse:
    """List orchestration tasks scoped to the caller's organization."""
    org_scope = None if (ctx.is_superuser and ctx.organization_id is None) else ctx.organization_id
    tasks, total = await orchestrator.list_tasks(
        organization_id=org_scope,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    items = [
        TaskListItem(
            task_id=t.task_id,
            status=t.status,
            task_type=t.task_type,
            title=t.title,
            target=(t.context or {}).get("target"),
            created_at=t.created_at,
            updated_at=t.updated_at,
        )
        for t in tasks
    ]
    return TaskListResponse(tasks=items, total=total)


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(
    task_id: UUID,
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> TaskStatusResponse:
    """Get task status — scoped to the caller's organization."""
    task = await orchestrator.get_task(task_id)

    if not task:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Task {task_id} not found",
        )

    # Tenant isolation: fail closed unless superuser with no org filter
    task_org = getattr(task, "organization_id", None)
    if not (ctx.is_superuser and ctx.organization_id is None):
        if task_org is None or int(task_org) != ctx.organization_id:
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
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> TaskResultResponse:
    """Get task execution result — scoped to the caller's organization."""
    # First verify task ownership via org check (fail closed)
    task = await orchestrator.get_task(task_id)
    if task:
        task_org = getattr(task, "organization_id", None)
        if not (ctx.is_superuser and ctx.organization_id is None):
            if task_org is None or int(task_org) != ctx.organization_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Task result for {task_id} not found or task still executing",
                )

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
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> Dict[str, Any]:
    """Cancel a task — scoped to the caller's organization."""
    # Verify task ownership (fail closed)
    task = await orchestrator.get_task(task_id)
    if task:
        task_org = getattr(task, "organization_id", None)
        if not (ctx.is_superuser and ctx.organization_id is None):
            if task_org is None or int(task_org) != ctx.organization_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Task {task_id} not found",
                )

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
            "user_id": ctx.user_id,
            "organization_id": ctx.organization_id,
            "component": "orchestrator.api",
        },
    )

    return {
        "task_id": str(task_id),
        "cancelled": True,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/summary", response_model=OrchestratorStatsResponse)
async def get_stats(
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> OrchestratorStatsResponse:
    """Get orchestrator statistics scoped to caller's organization."""
    stats = await orchestrator.get_stats(organization_id=ctx.organization_id)

    return OrchestratorStatsResponse(
        total_tasks=stats.get("total_tasks", 0),
        completed_tasks=stats.get("completed_tasks", 0),
        failed_tasks=stats.get("failed_tasks", 0),
        cancelled_tasks=stats.get("cancelled_tasks", 0),
        active_tasks=stats.get("active_tasks", 0),
        pending_tasks=stats.get("pending_tasks", 0),
        timestamp=datetime.now(timezone.utc),
    )


@router.get("/health", response_model=OrchestratorHealthResponse)
async def health_check(
    ctx: AuthContext = Depends(get_auth_context),
    orchestrator: Orchestrator = Depends(get_orchestrator),
) -> OrchestratorHealthResponse:
    """Health check orchestrator."""
    health = await orchestrator.health_check()
    stats_dict = health.get("statistics", {})

    return OrchestratorHealthResponse(
        status=health.get("status", "unknown"),
        timestamp=datetime.fromisoformat(health.get("timestamp", datetime.now(timezone.utc).isoformat())),
        statistics=OrchestratorStatsResponse(
            total_tasks=stats_dict.get("total_tasks", 0),
            completed_tasks=stats_dict.get("completed_tasks", 0),
            failed_tasks=stats_dict.get("failed_tasks", 0),
            cancelled_tasks=stats_dict.get("cancelled_tasks", 0),
            active_tasks=stats_dict.get("active_tasks", 0),
            pending_tasks=stats_dict.get("pending_tasks", 0),
            timestamp=datetime.now(timezone.utc),
        ),
        error=health.get("error"),
    )
