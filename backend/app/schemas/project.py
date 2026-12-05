"""Pydantic schemas for Project and Environment models."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ProjectBase(BaseModel):
    """Base project schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")
    description: Optional[str] = Field(None, max_length=1000)


class ProjectCreate(ProjectBase):
    """Project creation schema."""

    organization_id: int
    team_id: Optional[int] = None
    project_type: str = Field(default="purple_team", pattern="^(purple_team|red_team|blue_team)$")


class ProjectUpdate(BaseModel):
    """Project update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    status: Optional[str] = Field(None, pattern="^(active|archived|inactive)$")


class ProjectResponse(ProjectBase):
    """Project response schema."""

    id: int
    organization_id: int
    team_id: Optional[int] = None
    project_type: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectDetailResponse(ProjectResponse):
    """Detailed project response."""

    environments_count: Optional[int] = None


class EnvironmentBase(BaseModel):
    """Base environment schema."""

    name: str = Field(..., min_length=1, max_length=255)
    slug: str = Field(..., min_length=1, max_length=255, pattern="^[a-z0-9-]+$")


class EnvironmentCreate(EnvironmentBase):
    """Environment creation schema."""

    project_id: int
    environment_type: str = Field(
        default="development",
        pattern="^(development|staging|production)$",
    )
    config_data: Optional[str] = None


class EnvironmentUpdate(BaseModel):
    """Environment update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    config_data: Optional[str] = None


class EnvironmentResponse(EnvironmentBase):
    """Environment response schema."""

    id: int
    project_id: int
    environment_type: str
    secrets_encrypted: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EnvironmentDetailResponse(EnvironmentResponse):
    """Detailed environment response."""

    project_name: Optional[str] = None
    project_organization_id: Optional[int] = None
