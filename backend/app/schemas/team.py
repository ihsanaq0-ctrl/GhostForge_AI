"""Pydantic schemas for Team model."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TeamBase(BaseModel):
    """Base team schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=1000)


class TeamCreate(TeamBase):
    """Team creation schema."""

    organization_id: int


class TeamUpdate(BaseModel):
    """Team update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class TeamResponse(TeamBase):
    """Team response schema."""

    id: int
    organization_id: int
    max_members: int
    is_default: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TeamDetailResponse(TeamResponse):
    """Detailed team response."""

    members_count: Optional[int] = None


class TeamMemberResponse(BaseModel):
    """Team member response schema."""

    id: int
    user_id: int
    team_id: int
    role: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TeamMemberDetailResponse(TeamMemberResponse):
    """Detailed team member response."""

    user_email: Optional[str] = None
    user_full_name: Optional[str] = None


class TeamMemberAddRequest(BaseModel):
    """Add member to team request."""

    user_id: int
    role: str = Field(default="member", pattern="^(owner|manager|member)$")


class TeamMemberUpdateRequest(BaseModel):
    """Update team member request."""

    role: str = Field(..., pattern="^(owner|manager|member)$")
