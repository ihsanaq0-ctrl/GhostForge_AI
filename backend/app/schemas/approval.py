"""Pydantic schemas for approval workflow."""

from datetime import datetime
from typing import List, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ApprovalRequestCreate(BaseModel):
    """Create approval request."""

    title: str = Field(..., description="Request title", min_length=1, max_length=500)
    description: str = Field(..., description="Request details", min_length=1)
    action_type: str = Field(..., description="Action type requiring approval")
    target_type: Optional[str] = Field(None, description="Target entity type: case, ioc, rule, config")
    target_id: Optional[int] = Field(None, description="Target entity ID")
    context_data: Optional[dict] = Field(None, description="Additional context for reviewers")
    risk_justification: Optional[str] = Field(None, description="Risk justification")
    # Phase 2 — scope-hash binding
    tool_name: Optional[str] = Field(None, description="Tool being authorised")
    tool_action: Optional[str] = Field(None, description="Action on that tool")
    risk_level: Optional[str] = Field(None, description="Risk level (low/medium/high/critical)")
    roe_id: Optional[int] = Field(None, description="RoE that covers this request")
    target: Optional[str] = Field(None, description="Actual target (IP/CIDR/domain) for scope hash")
    action_class: Optional[str] = Field(None, description="Action class for scope hash")


class ApprovalVoteRequest(BaseModel):
    """Cast a vote on an approval request."""

    vote: str = Field(..., description="Vote: approve or deny", pattern="^(approve|deny)$")
    reason: Optional[str] = Field(None, description="Reason for vote", max_length=2000)


class ApprovalVoteResponse(BaseModel):
    """Vote response."""

    id: int
    approval_request_id: int
    voter_id: int
    vote: str
    reason: Optional[str] = None
    voter_role: str
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class ApprovalDetailResponse(BaseModel):
    """Approval request detail response."""

    id: int
    title: str
    description: str
    action_type: str
    status: str
    requested_by: int
    workflow_id: Optional[int] = None
    target_type: Optional[str] = None
    target_id: Optional[int] = None
    context_data: Optional[dict] = None
    risk_justification: Optional[str] = None
    required_votes: int
    required_roles: List[str] = []
    approved_votes: int
    denied_votes: int
    organization_id: Optional[int] = None
    # Phase 2
    scope_hash: Optional[str] = None
    tool_name: Optional[str] = None
    tool_action: Optional[str] = None
    risk_level: Optional[str] = None
    roe_id: Optional[int] = None
    #
    expires_at: Optional[str] = None
    decided_at: Optional[str] = None
    decided_by: Optional[int] = None
    created_at: str
    updated_at: str

    # Relationships
    votes: List[ApprovalVoteResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class ApprovalListResponse(BaseModel):
    """Approval list item response."""

    id: int
    title: str
    action_type: str
    status: str
    requested_by: int
    required_votes: int
    approved_votes: int
    denied_votes: int
    expires_at: Optional[str] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class ApprovalListPaginatedResponse(BaseModel):
    """Paginated approval list."""

    approvals: List[ApprovalListResponse]
    total: int
    page: int
    limit: int
    pages: int


class ApprovalStatsResponse(BaseModel):
    """Approval statistics response."""

    total: int
    pending: int
    approved: int
    denied: int
    expired: int
    by_type: dict
    approval_rate: Optional[float] = None
    avg_decision_hours: Optional[float] = None
