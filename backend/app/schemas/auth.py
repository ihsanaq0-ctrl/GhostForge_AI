"""Pydantic schemas for authentication."""

from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TokenPair(BaseModel):
    """JWT token pair response."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class MFAChallengeResponse(BaseModel):
    """Response returned when login requires MFA verification."""

    mfa_required: bool = True
    mfa_token: str
    token_type: str = "mfa_challenge"
    message: str = "MFA verification required"


class TokenResponse(BaseModel):
    """Token response."""

    access_token: str
    token_type: str = "bearer"


class LoginRequest(BaseModel):
    """Login request schema."""

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=255)
    mfa_code: Optional[str] = Field(None, min_length=6, max_length=6, pattern="^[0-9]{6}$")


class RefreshTokenRequest(BaseModel):
    """Refresh token request schema."""

    refresh_token: str


class LogoutRequest(BaseModel):
    """Optional logout request body allowing refresh token revocation."""

    refresh_token: Optional[str] = None


class PasswordResetRequest(BaseModel):
    """Password reset request schema."""

    email: EmailStr


class PasswordResetConfirm(BaseModel):
    """Password reset confirmation schema."""

    token: str
    new_password: str = Field(..., min_length=8, max_length=255)


class MFASetupResponse(BaseModel):
    """MFA setup response."""

    secret: str
    qr_code_url: str


class MFAVerifyRequest(BaseModel):
    """MFA verification request."""

    code: str = Field(..., min_length=6, max_length=6, pattern="^[0-9]{6}$")
    email: Optional[str] = None
    password: Optional[str] = None
    mfa_token: Optional[str] = None

class CurrentUserResponse(BaseModel):
    """Current user response."""

    id: int
    email: str
    username: str
    full_name: str
    is_active: bool
    is_verified: bool
    is_superuser: bool
    mfa_enabled: bool

    model_config = ConfigDict(from_attributes=True)
