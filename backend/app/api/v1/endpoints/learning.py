"""REST API endpoints for Outcome Learning (Phase 3).

Provides:
- POST /feedback — Record analyst feedback on orchestration decisions
- GET /experiences — List past orchestration experiences
- GET /analytics — Aggregate outcome analytics
- GET /stats — Per-task-type learning stats (used by PlanningEngine)
"""

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.dependencies import get_experience_store, get_feedback_service, get_current_user
from app.schemas.experience import (
    FeedbackRequest,
    FeedbackResponse,
    ExperienceListResponse,
    ExperienceAnalyticsResponse,
    LearningStatsResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_200_OK)
async def record_feedback(
    request: FeedbackRequest,
    current_user: dict = Depends(get_current_user),
    feedback_service=Depends(get_feedback_service),
) -> FeedbackResponse:
    """Record analyst feedback on a past orchestration decision.

    Feedback helps the PlanningEngine adjust confidence scores and
    improves future orchestration decisions. Each decision can receive
    feedback once.

    Args:
        request: Feedback request with decision_id, feedback_type, score

    Returns:
        Confirmation with confidence adjustment info

    Raises:
        404: If decision_id not found
        400: If feedback_type is invalid
    """
    try:
        result = await feedback_service.record_feedback(
            decision_id=request.decision_id,
            feedback_type=request.feedback_type,
            score=request.score,
            notes=request.notes,
        )

        logger.info(
            "Feedback recorded via API",
            extra={
                "decision_id": request.decision_id,
                "feedback_type": request.feedback_type,
                "score": request.score,
            },
        )

        return FeedbackResponse(
            decision_id=result["decision_id"],
            feedback_type=result["feedback_type"],
            score=result["score"],
            previous_confidence=result["previous_confidence"],
            adjusted_confidence=result["adjusted_confidence"],
            message="Feedback recorded successfully",
        )

    except ValueError as e:
        if "not found" in str(e):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(e),
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )


@router.get("/experiences", response_model=ExperienceListResponse)
async def list_experiences(
    current_user: dict = Depends(get_current_user),
    task_type: Optional[str] = Query(None, description="Filter by task type"),
    limit: int = Query(50, ge=1, le=200, description="Max results"),
    offset: int = Query(0, ge=0, description="Pagination offset"),
    has_feedback: Optional[bool] = Query(None, description="Filter by feedback existence"),
    store=Depends(get_experience_store),
) -> ExperienceListResponse:
    """List past orchestration experiences with optional filters.

    Experiences are orchestration outcomes recorded by the coordinator.
    They may have analyst feedback attached.

    Args:
        task_type: Optional task type filter
        limit: Max results (1-200, default 50)
        offset: Pagination offset
        has_feedback: Filter by whether feedback exists

    Returns:
        Paginated list of experiences
    """
    records, total = await store.get_experiences(
        task_type=task_type,
        limit=limit,
        offset=offset,
        has_feedback=has_feedback,
    )

    items = [
        {
            "experience_id": r.id,
            "task_id": r.task_id,
            "decision_id": r.decision_id,
            "task_type": r.task_type,
            "task_title": r.task_title,
            "success": r.success,
            "confidence_score": r.confidence_score,
            "execution_time_ms": r.execution_time_ms,
            "error_message": r.error_message,
            "feedback_type": r.feedback_type,
            "feedback_score": r.feedback_score,
            "has_feedback": r.has_feedback,
            "created_at": r.created_at,
        }
        for r in records
    ]

    return ExperienceListResponse(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/analytics", response_model=ExperienceAnalyticsResponse)
async def get_analytics(
    current_user: dict = Depends(get_current_user),
    store=Depends(get_experience_store),
) -> ExperienceAnalyticsResponse:
    """Get aggregate outcome analytics across all task types.

    Shows success rates, average confidence, and feedback metrics
    broken down by task type.

    Returns:
        Aggregate analytics data
    """
    return await store.get_analytics()


@router.get("/stats", response_model=LearningStatsResponse)
async def get_learning_stats(
    current_user: dict = Depends(get_current_user),
    task_type: str = Query(..., description="Task type to get stats for"),
    store=Depends(get_experience_store),
) -> LearningStatsResponse:
    """Get learning stats for a specific task type.

    These stats are used by the PlanningEngine to adjust confidence
    scores based on historical performance.

    Args:
        task_type: Task type (e.g., 'investigation', 'alert')

    Returns:
        Learning stats including trend direction
    """
    stats = await store.get_learning_stats(task_type)

    return LearningStatsResponse(
        task_type=stats["task_type"],
        total_count=stats["total_count"],
        success_rate=stats["success_rate"],
        avg_confidence=stats["avg_confidence"],
        trend=stats["trend"],
    )
