"""Pydantic schemas for Role and Permission models."""

from typing import Optional, List
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PermissionBase(BaseModel):
    """Base permission schema."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., max_length=1000)
    resource: str = Field(..., min_length=1, max_length=100)
    action: str = Field(..., min_length=1, max_length=100)


class PermissionCreate(PermissionBase):
    """Permission creation schema."""

    pass


class PermissionResponse(PermissionBase):
    """Permission response schema."""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RoleBase(BaseModel):
    """Base role schema."""

    name: str = Field(..., min_length=1, max_length=255)
    description: str = Field(..., max_length=1000)


class RoleCreate(RoleBase):
    """Role creation schema."""

    permission_ids: Optional[List[int]] = None


class RoleUpdate(BaseModel):
    """Role update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)
    permission_ids: Optional[List[int]] = None


class RoleResponse(RoleBase):
    """Role response schema."""

    id: int
    is_system: bool
    is_default: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RoleDetailResponse(RoleResponse):
    """Detailed role response."""

    permissions: Optional[List[PermissionResponse]] = None


class OrganizationRoleBase(BaseModel):
    """Base organization role schema."""

    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class OrganizationRoleCreate(OrganizationRoleBase):
    """Organization role creation schema."""

    role_id: int


class OrganizationRoleUpdate(BaseModel):
    """Organization role update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class OrganizationRoleResponse(OrganizationRoleBase):
    """Organization role response schema."""

    id: int
    organization_id: int
    role_id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationRoleDetailResponse(OrganizationRoleResponse):
    """Detailed organization role response."""

    role_name: Optional[str] = None
    permissions: Optional[List[PermissionResponse]] = None
