"""Pydantic schemas for API Key model."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class APIKeyBase(BaseModel):
    """Base API key schema."""

    name: str = Field(..., min_length=1, max_length=255)


class APIKeyCreate(APIKeyBase):
    """API key creation schema."""

    scopes: str = Field(..., min_length=1, max_length=1000)
    expires_at: Optional[str] = None


class APIKeyUpdate(BaseModel):
    """API key update schema."""

    name: Optional[str] = Field(None, min_length=1, max_length=255)
    is_active: Optional[bool] = None


class APIKeyResponse(APIKeyBase):
    """API key response schema."""

    id: int
    user_id: int
    key_prefix: str
    is_active: bool
    expires_at: Optional[str] = None
    last_used_at: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class APIKeyCreateResponse(APIKeyBase):
    """API key creation response (includes actual key)."""

    id: int
    key: str  # Only returned on creation
    key_prefix: str
    user_id: int
    scopes: str
    is_active: bool
    expires_at: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class APIKeyListResponse(APIKeyBase):
    """API key list response."""

    id: int
    key_prefix: str
    is_active: bool
    expires_at: Optional[str] = None
    last_used_at: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
