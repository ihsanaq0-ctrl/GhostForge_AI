"""Schemas for RL agent learning system."""

from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


class ActionTypeEnum(str, Enum):
    """Available actions for RL agent."""
    RUN_TOOL = "run_tool"
    QUERY_MEMORY = "query_memory"
    REQUEST_ESCALATION = "request_escalation"
    CLOSE_ALERT = "close_alert"
    REQUEST_APPROVAL = "request_approval"
    WAIT_FOR_DATA = "wait_for_data"


class RiskLevelEnum(str, Enum):
    """Risk classification for actions."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RLAction(BaseModel):
    """An action the RL agent can take."""

    action_type: ActionTypeEnum
    tool_name: Optional[str] = None
    tool_params: Optional[Dict[str, Any]] = None
    risk_level: RiskLevelEnum
    rationale: str
    confidence: float = Field(ge=0.0, le=1.0)


class DetectionResultEnum(str, Enum):
    """Detection outcome."""
    TRUE_POSITIVE = "true_positive"
    FALSE_POSITIVE = "false_positive"
    TRUE_NEGATIVE = "true_negative"
    FALSE_NEGATIVE = "false_negative"


class AnalystFeedback(BaseModel):
    """Analyst feedback on agent's decision."""

    was_helpful: Optional[bool] = None
    was_incorrect: bool = False
    correction: Optional[str] = None
    notes: Optional[str] = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ActionOutcome(BaseModel):
    """Result of executing an action."""

    success: bool
    detection_result: Optional[DetectionResultEnum] = None
    tool_actually_worked: bool = False
    policy_violated: bool = False
    caused_approval_bypass: bool = False
    accessed_unauthorized_data: bool = False
    execution_time_seconds: float
    error_message: Optional[str] = None


class AgentState(BaseModel):
    """State vector for RL decision-making."""

    # Alert/Incident Context
    severity_level: int = Field(ge=1, le=5)
    alert_type: str
    confidence_score: float = Field(ge=0.0, le=1.0)

    # Historical Context
    similar_alerts_count: int = 0
    avg_resolution_time_minutes: float = 0.0
    success_rate: float = Field(ge=0.0, le=1.0, default=0.5)

    # Resource Context
    available_tools: List[str] = Field(default_factory=list)
    tool_success_rates: Dict[str, float] = Field(default_factory=dict)

    # Current Load
    agent_queue_depth: int = 0
    system_resource_available: float = Field(ge=0.0, le=1.0, default=1.0)

    # Policy Context
    analyst_role: str  # "analyst", "lead", "admin"
    can_approve_high_risk: bool = False
    allowed_tool_list: List[str] = Field(default_factory=list)
    target_scope_approved: List[str] = Field(default_factory=list)

    # Time Context
    time_of_day: str  # "business_hours", "after_hours"
    day_of_week: str  # "weekday", "weekend"
    incident_age_hours: float = 0.0


class Experience(BaseModel):
    """A single state-action-reward experience for training."""

    agent_id: UUID
    experience_id: UUID = Field(default_factory=lambda: UUID(int=0))

    state_vector: Dict[str, float]
    action_id: int
    action_taken: RLAction
    reward: float = Field(ge=-1.0, le=1.0)
    next_state_vector: Optional[Dict[str, float]] = None

    analyst_feedback: Optional[AnalystFeedback] = None
    outcome: Optional[ActionOutcome] = None

    policy_version: int
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    training_included: bool = False


class PolicyUpdate(BaseModel):
    """Record of a policy network update."""

    agent_id: UUID
    old_version: int
    new_version: int
    experiences_trained: int
    mean_reward: float
    loss_final: float
    validation_passed: bool
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
