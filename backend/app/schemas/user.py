"""Pydantic schemas for User model."""

from typing import Optional
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, EmailStr


class UserBase(BaseModel):
    """Base user schema."""

    email: EmailStr
    username: str = Field(..., min_length=3, max_length=255)
    full_name: str = Field(..., min_length=1, max_length=255)


class UserCreate(UserBase):
    """User creation schema."""

    password: str = Field(..., min_length=8, max_length=255)


class UserUpdate(BaseModel):
    """User update schema."""

    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=1, max_length=255)
    password: Optional[str] = Field(None, min_length=8, max_length=255)


class UserPasswordReset(BaseModel):
    """Password reset schema."""

    current_password: str
    new_password: str = Field(..., min_length=8, max_length=255)


class UserResponse(UserBase):
    """User response schema."""

    id: int
    is_active: bool
    is_verified: bool
    is_superuser: bool
    mfa_enabled: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserDetailResponse(UserResponse):
    """Detailed user response schema."""

    last_login_at: Optional[str] = None
    last_login_ip: Optional[str] = None
    failed_login_attempts: int
    mfa_enabled: bool


class UserListResponse(BaseModel):
    """User list response schema."""

    id: int
    email: str
    username: str
    full_name: str
    is_active: bool
    is_superuser: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
