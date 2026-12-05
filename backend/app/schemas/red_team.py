"""Red Team schemas for GhostForge AI."""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class CampaignCreate(BaseModel):
    """Schema for creating a red team campaign."""
    name: str = Field(..., min_length=1, max_length=200)
    target: str = Field(..., min_length=1, max_length=500, description="Target IP, hostname, or URL")
    target_type: str = Field(default="ip", pattern=r"^(ip|cidr|domain)$", description="Target type")
    phases: List[str] = Field(default=["reconnaissance", "exploitation", "post_exploitation"], max_length=10)
    description: Optional[str] = Field(default=None, max_length=2000)
    rules_of_engagement_id: Optional[str] = Field(default=None)
    # Phase 2 — approval binding
    approval_id: Optional[int] = Field(default=None, description="Approved approval request ID")

    @field_validator("phases")
    @classmethod
    def validate_phases(cls, v):
        allowed = {"reconnaissance", "scanning", "exploitation", "post_exploitation",
                   "lateral_movement", "privilege_escalation", "exfiltration", "cleanup"}
        for phase in v:
            if phase not in allowed:
                raise ValueError(f"Invalid phase: {phase}. Allowed: {allowed}")
        return v


class PayloadGenerate(BaseModel):
    """Schema for payload generation request."""
    payload_type: str = Field(..., min_length=1, max_length=50)
    target: str = Field(default="unknown", description="Target for scope check")
    target_type: str = Field(default="ip", pattern=r"^(ip|cidr|domain)$")
    target_os: str = Field(default="windows")
    encoding: Optional[str] = Field(default=None)
    options: Dict[str, Any] = Field(default={})
    approval_id: Optional[int] = Field(default=None, description="Approved approval request ID")


class C2ConfigCreate(BaseModel):
    """Schema for C2 infrastructure configuration."""
    listener_type: str = Field(..., min_length=1, max_length=50)
    host: str = Field(default="0.0.0.0")
    port: int = Field(ge=1, le=65535)
    options: Dict[str, Any] = Field(default={})
    approval_id: Optional[int] = Field(default=None, description="Approved approval request ID")


class PurpleTeamExerciseCreate(BaseModel):
    """Schema for purple team exercise coordination."""
    name: str = Field(..., min_length=1, max_length=200)
    target: str = Field(default="unknown", description="Target for scope check")
    target_type: str = Field(default="ip", pattern=r"^(ip|cidr|domain)$")
    attack_scenario: str = Field(..., min_length=1, max_length=1000)
    blue_team_agents: List[str] = Field(default=[])
    red_team_agents: List[str] = Field(default=[])
    duration_minutes: Optional[int] = Field(default=60, ge=1, le=480)
    approval_id: Optional[int] = Field(default=None, description="Approved approval request ID")
