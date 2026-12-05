"""Pydantic schemas for Audit Log model."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuditLogBase(BaseModel):
    """Base audit log schema."""

    action: str = Field(..., min_length=1, max_length=100)
    resource_type: str = Field(..., min_length=1, max_length=100)


class AuditLogCreate(AuditLogBase):
    """Audit log creation schema."""

    user_id: Optional[int] = None
    organization_id: Optional[int] = None
    resource_id: Optional[int] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    status: str = Field(default="success", pattern="^(success|failure)$")
    error_message: Optional[str] = None
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None


class AuditLogResponse(AuditLogBase):
    """Audit log response schema."""

    id: int
    user_id: Optional[int] = None
    organization_id: Optional[int] = None
    resource_id: Optional[int] = None
    status: str
    ip_address: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AuditLogDetailResponse(AuditLogResponse):
    """Detailed audit log response."""

    old_value: Optional[str] = None
    new_value: Optional[str] = None
    error_message: Optional[str] = None
    user_email: Optional[str] = None
    user_full_name: Optional[str] = None


class AuditLogListResponse(BaseModel):
    """Audit log list response."""

    id: int
    action: str
    resource_type: str
    resource_id: Optional[int] = None
    status: str
    user_id: Optional[int] = None
    organization_id: Optional[int] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
