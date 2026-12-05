"""Pydantic schemas for alert endpoints."""

from typing import Optional, List, Union
from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import datetime


class AlertIngestRequest(BaseModel):
    """Alert ingestion request schema."""

    source: str = Field(..., description="Alert source (e.g., wazuh, velociraptor)")
    source_id: str = Field(..., description="Unique ID from source")
    timestamp: str = Field(..., description="Event timestamp (ISO format)")
    severity: str = Field(
        default="medium",
        description="Severity: critical, high, medium, low, info",
    )
    title: str = Field(..., description="Alert title")
    description: Optional[str] = Field(None, description="Alert description")
    event_data: dict = Field(default_factory=dict, description="Raw event details")
    mitre_tactics: Optional[List[str]] = Field(None, description="MITRE ATT&CK tactics")
    mitre_techniques: Optional[List[str]] = Field(None, description="MITRE ATT&CK techniques")


class AlertIngestRequestList(BaseModel):
    """Bulk alert ingestion request."""

    alerts: List[AlertIngestRequest] = Field(..., description="List of alerts to ingest")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "alerts": [
                    {
                        "source": "wazuh",
                        "source_id": "12345",
                        "timestamp": "2026-06-29T10:00:00Z",
                        "severity": "high",
                        "title": "Suspicious Process Execution",
                        "description": "Detected suspicious process",
                        "event_data": {
                            "host": "workstation-01",
                            "process_name": "powershell.exe",
                            "command_line": "powershell.exe -Command ...",
                        },
                        "mitre_tactics": ["Execution"],
                        "mitre_techniques": ["T1059.001"],
                    }
                ]
            }
        }
    )


class AlertIngestResponse(BaseModel):
    """Alert ingestion response."""

    ingestion_id: str = Field(..., description="Unique ingestion ID")
    total: int = Field(..., description="Total alerts submitted")
    ingested: int = Field(..., description="New alerts created")
    duplicates: int = Field(..., description="Duplicate alerts skipped")
    errors: int = Field(..., description="Failed to ingest")
    processing_status: str = Field(..., description="completed or partial_error")
    error_details: Optional[List[str]] = Field(None, description="First 10 errors")


class AlertMitreMappingResponse(BaseModel):
    """MITRE ATT&CK mapping response."""

    tactic: str = Field(..., description="MITRE tactic")
    technique_id: str = Field(..., description="MITRE technique ID")
    technique_name: str = Field(..., description="Technique name")
    confidence: int = Field(..., description="Confidence 0-100")

    model_config = ConfigDict(from_attributes=True)


class AlertNoteResponse(BaseModel):
    """Alert note response."""

    id: int = Field(..., description="Note ID")
    author_id: int = Field(..., description="Author user ID")
    content: str = Field(..., description="Note content")
    note_type: str = Field(..., description="Note type: investigation, technical, action")
    created_at: str = Field(..., description="Creation timestamp")

    model_config = ConfigDict(from_attributes=True, ser_json_timedelta="float")

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        """Convert datetime to ISO format string."""
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class AlertDetailResponse(BaseModel):
    """Alert detail response."""

    id: int = Field(..., description="Alert ID")
    source: str = Field(..., description="Alert source")
    source_id: Optional[str] = Field(None, description="Source alert ID")
    severity: str = Field(..., description="Severity level")
    status: str = Field(..., description="Alert status")
    title: str = Field(..., description="Alert title")
    description: Optional[str] = Field(None, description="Alert description")
    event_data: dict = Field(..., description="Raw event data")
    event_timestamp: str = Field(..., description="Event timestamp")
    created_at: str = Field(..., description="Created timestamp")
    updated_at: str = Field(..., description="Updated timestamp")
    assigned_to: Optional[int] = Field(None, description="Assigned user ID")
    case_id: Optional[int] = Field(None, description="Case ID")
    confidence: int = Field(..., description="Confidence 0-100")
    is_false_positive: bool = Field(..., description="Is false positive")
    fp_reason: Optional[str] = Field(None, description="FP reason")
    fp_feedback: Optional[str] = Field(None, description="FP feedback")
    notes: List[AlertNoteResponse] = Field(default_factory=list, description="Notes")
    mitre_mappings: List[AlertMitreMappingResponse] = Field(
        default_factory=list,
        description="MITRE mappings",
    )

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        """Convert datetime to ISO format string."""
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class AlertListResponse(BaseModel):
    """Alert list item response."""

    id: int = Field(..., description="Alert ID")
    source: str = Field(..., description="Alert source")
    severity: str = Field(..., description="Severity level")
    status: str = Field(..., description="Alert status")
    title: str = Field(..., description="Alert title")
    event_timestamp: str = Field(..., description="Event timestamp")
    created_at: str = Field(..., description="Created timestamp")
    assigned_to: Optional[int] = Field(None, description="Assigned user ID")
    case_id: Optional[int] = Field(None, description="Case ID")
    is_false_positive: bool = Field(..., description="Is false positive")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        """Convert datetime to ISO format string."""
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class AlertListPaginatedResponse(BaseModel):
    """Paginated alert list response."""

    alerts: List[AlertListResponse] = Field(..., description="List of alerts")
    total: int = Field(..., description="Total alert count")
    page: int = Field(..., description="Current page")
    limit: int = Field(..., description="Items per page")
    pages: int = Field(..., description="Total pages")


class AlertStatusUpdateRequest(BaseModel):
    """Alert status update request."""

    status: str = Field(
        ...,
        description="New status: new, investigating, dismissed, escalated, resolved",
    )


class AlertNoteAddRequest(BaseModel):
    """Add note to alert request."""

    content: str = Field(..., description="Note content", min_length=1, max_length=2000)
    note_type: str = Field(
        default="investigation",
        description="Note type: investigation, technical, action",
    )


class AlertFalsePositiveRequest(BaseModel):
    """Mark alert as false positive request."""

    reason: str = Field(..., description="FP reason", min_length=1, max_length=255)
    feedback: Optional[str] = Field(
        None,
        description="Feedback for ML training",
        max_length=1000,
    )


class AlertStatsResponse(BaseModel):
    """Alert statistics response."""

    total: int = Field(..., description="Total alerts")
    by_severity: dict = Field(..., description="Count by severity")
    by_status: dict = Field(..., description="Count by status")
