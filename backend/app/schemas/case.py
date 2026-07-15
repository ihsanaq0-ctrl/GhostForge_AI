"""Pydantic schemas for case management."""

from typing import Optional, List, Union
from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import datetime


class CaseCreateRequest(BaseModel):
    """Create case request."""

    title: str = Field(..., description="Case title", min_length=1, max_length=500)
    description: Optional[str] = Field(None, description="Case description")
    severity: str = Field(default="medium", description="Severity: critical, high, medium, low")
    organization_id: Optional[int] = Field(None, description="Organization ID")
    mitre_tactics: Optional[List[str]] = Field(None, description="MITRE ATT&CK tactics")
    mitre_techniques: Optional[List[str]] = Field(None, description="MITRE ATT&CK techniques")


class CaseStatusUpdateRequest(BaseModel):
    """Update case status request."""

    status: str = Field(
        ...,
        description="New status: new, investigating, contained, resolved",
    )


class CaseAssignRequest(BaseModel):
    """Assign case to user request."""

    assigned_to: Optional[int] = Field(None, description="User ID to assign to")


class CaseAlertLinkRequest(BaseModel):
    """Link alert to case request."""

    alert_id: int = Field(..., description="Alert ID to link")
    link_reason: Optional[str] = Field(None, description="Reason for linking", max_length=500)


class CaseNoteAddRequest(BaseModel):
    """Add note to case request."""

    content: str = Field(..., description="Note content", min_length=1)
    note_type: str = Field(default="investigation", description="Note type: investigation, technical, action, summary")
    is_internal: bool = Field(default=False, description="Internal note (not visible to client)")


class CaseEvidenceRequest(BaseModel):
    """Register evidence on case request."""

    file_name: str = Field(..., description="File name", min_length=1, max_length=500)
    file_path: str = Field(..., description="File path", min_length=1, max_length=1000)
    file_size: int = Field(..., description="File size in bytes", ge=0)
    mime_type: str = Field(..., description="MIME type")
    description: Optional[str] = Field(None, description="Evidence description")
    evidence_type: str = Field(default="file", description="Evidence type: file, memory_dump, packet_capture, screenshot, other")
    hash_sha256: Optional[str] = Field(None, description="SHA256 hash of file", max_length=64)


# Response schemas

class CaseAlertResponse(BaseModel):
    """Case-alert link response."""

    id: int
    case_id: int
    alert_id: int
    link_reason: Optional[str] = None
    linked_by: Optional[int] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseNoteResponse(BaseModel):
    """Case note response."""

    id: int
    case_id: int
    author_id: int
    content: str
    note_type: str
    is_internal: bool
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseTimelineResponse(BaseModel):
    """Timeline entry response."""

    id: int
    case_id: int
    actor_id: Optional[int] = None
    action: str
    description: Optional[str] = None
    entry_type: str
    related_entity_type: Optional[str] = None
    related_entity_id: Optional[int] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseEvidenceResponse(BaseModel):
    """Evidence response."""

    id: int
    case_id: int
    uploaded_by: int
    file_name: str
    file_path: str
    file_size: int
    mime_type: str
    description: Optional[str] = None
    evidence_type: str
    hash_sha256: Optional[str] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseDetailResponse(BaseModel):
    """Case detail response."""

    id: int
    title: str
    description: Optional[str] = None
    status: str
    severity: str
    assigned_to: Optional[int] = None
    created_by: int
    organization_id: Optional[int] = None
    mitre_tactics: Optional[List[str]] = None
    mitre_techniques: Optional[List[str]] = None
    threat_actors: Optional[List[str]] = None
    ioc_count: int
    created_at: str
    updated_at: str

    # Relationships
    alerts: List[CaseAlertResponse] = Field(default_factory=list)
    notes: List[CaseNoteResponse] = Field(default_factory=list)
    timeline: List[CaseTimelineResponse] = Field(default_factory=list)
    evidence: List[CaseEvidenceResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseListResponse(BaseModel):
    """Case list item response."""

    id: int
    title: str
    status: str
    severity: str
    assigned_to: Optional[int] = None
    created_by: int
    ioc_count: int
    created_at: str
    updated_at: str
    alert_count: int = Field(default=0, description="Number of linked alerts")
    note_count: int = Field(default=0, description="Number of notes")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class CaseListPaginatedResponse(BaseModel):
    """Paginated case list response."""

    cases: List[CaseListResponse]
    total: int
    page: int
    limit: int
    pages: int


class CaseStatsResponse(BaseModel):
    """Case statistics response."""

    total: int
    by_status: dict
    by_severity: dict
    active_cases: int
    avg_resolution_time_hours: Optional[float] = None


class TimelineEntryResponse(BaseModel):
    """Single timeline entry response."""

    id: int
    case_id: int
    actor_id: Optional[int] = None
    action: str
    description: Optional[str] = None
    entry_type: str
    related_entity_type: Optional[str] = None
    related_entity_id: Optional[int] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class TimelinePaginatedResponse(BaseModel):
    """Paginated timeline response."""

    entries: List[TimelineEntryResponse]
    total: int
    page: int
    limit: int
    pages: int
