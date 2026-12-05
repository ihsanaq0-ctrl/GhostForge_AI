"""Pydantic schemas for the Outcome Learning API.

Provides request/response schemas for:
- Recording analyst feedback on orchestration decisions
- Querying past experiences
- Aggregate analytics and learning stats
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class FeedbackRequest(BaseModel):
    """Request to record analyst feedback on a past orchestration decision."""

    decision_id: str = Field(description="Decision ID from the orchestration result")
    feedback_type: str = Field(
        description="Type: 'helpful', 'incorrect', or 'correction'",
        pattern=r"^(helpful|incorrect|correction)$",
    )
    score: float = Field(
        ge=-1.0, le=1.0, default=0.0,
        description="Rating: 1.0 = perfect, 0.0 = neutral, -1.0 = completely wrong",
    )
    notes: Optional[str] = Field(default=None, max_length=1024, description="Analyst notes")


class FeedbackResponse(BaseModel):
    """Confirmation that feedback was recorded."""

    decision_id: str
    feedback_type: str
    score: float
    previous_confidence: Optional[float] = None
    adjusted_confidence: Optional[float] = None
    message: str = "Feedback recorded successfully"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ExperienceItem(BaseModel):
    """A single orchestration experience record (API-facing)."""

    experience_id: int
    task_id: str
    decision_id: str
    task_type: str
    task_title: str
    success: bool
    confidence_score: float
    execution_time_ms: Optional[float] = None
    error_message: Optional[str] = None
    feedback_type: Optional[str] = None
    feedback_score: Optional[float] = None
    has_feedback: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExperienceListResponse(BaseModel):
    """Paginated list of experiences."""

    items: List[ExperienceItem]
    total: int
    limit: int
    offset: int


class TaskTypeAnalytics(BaseModel):
    """Analytics for a single task type."""

    task_type: str
    total_count: int
    success_count: int
    failure_count: int
    success_rate: float
    avg_confidence: float
    avg_execution_time_ms: Optional[float] = None
    feedback_count: int
    avg_feedback_score: Optional[float] = None


class ExperienceAnalyticsResponse(BaseModel):
    """Aggregate analytics across all task types."""

    total_experiences: int
    total_successes: int
    total_failures: int
    overall_success_rate: float
    by_task_type: List[TaskTypeAnalytics]
    by_feedback_type: Dict[str, int]


class LearningStatsResponse(BaseModel):
    """Per-task-type learning stats used by PlanningEngine."""

    task_type: str
    total_count: int
    success_rate: float
    avg_confidence: float
    trend: str  # "improving", "declining", "stable", "insufficient_data"
