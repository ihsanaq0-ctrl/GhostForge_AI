"""Pydantic schemas for Organization model."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class OrganizationBase(BaseModel):
    """Base organization schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=1000)


class OrganizationCreate(OrganizationBase):
    """Organization creation schema."""

    logo_url: Optional[str] = None
    website: Optional[str] = None


class OrganizationUpdate(BaseModel):
    """Organization update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    logo_url: Optional[str] = None
    website: Optional[str] = None


class OrganizationResponse(OrganizationBase):
    """Organization response schema."""

    id: int
    logo_url: Optional[str] = None
    website: Optional[str] = None
    max_users: int
    max_teams: int
    max_projects: int
    max_api_keys: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationDetailResponse(OrganizationResponse):
    """Detailed organization response."""

    members_count: Optional[int] = None
    teams_count: Optional[int] = None
    projects_count: Optional[int] = None


class OrganizationMemberResponse(BaseModel):
    """Organization member response schema."""

    id: int
    user_id: int
    organization_id: int
    role_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationMemberDetailResponse(OrganizationMemberResponse):
    """Detailed organization member response."""

    user_email: Optional[str] = None
    user_full_name: Optional[str] = None
    role_name: Optional[str] = None
