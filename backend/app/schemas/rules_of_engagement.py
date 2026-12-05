"""Pydantic schemas for Rules of Engagement."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class RuleOfEngagementCreate(BaseModel):
    """Schema for creating a new approved target rule."""

    target: str = Field(
        ..., min_length=1, max_length=500,
        description="Approved target (IP, CIDR range, or domain name)",
    )
    target_type: str = Field(
        ..., pattern=r"^(ip|cidr|domain)$",
        description="Target type: 'ip', 'cidr', or 'domain'",
    )
    action_classes: List[str] = Field(
        ..., min_length=1,
        description="Action classes authorised: recon, scan, exploit, payload, c2, collection, teardown",
    )
    valid_from: Optional[datetime] = Field(
        None, description="Start of validity window (UTC). Defaults to now."
    )
    valid_until: Optional[datetime] = Field(
        None, description="End of validity window (UTC). Defaults to no expiry."
    )
    description: Optional[str] = Field(
        None, max_length=2000,
        description="Human-readable justification for this rule",
    )


class RuleOfEngagementResponse(BaseModel):
    """Schema for returning a Rules of Engagement entry."""

    id: int
    organization_id: int
    target: str
    target_type: str
    action_classes: List[str] = []
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    is_active: bool
    created_by: Optional[int] = None
    description: Optional[str] = None
    scope_hash: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class RoECheckRequest(BaseModel):
    """Check whether an active RoE covers a target + action class."""

    target: str = Field(..., description="Target to check")
    target_type: str = Field(..., pattern=r"^(ip|cidr|domain)$")
    action_class: str = Field(..., description="Action class to check")


class RoECheckResponse(BaseModel):
    """Result of an RoE coverage check."""

    covered: bool
    roe_id: Optional[int] = None
    message: str
