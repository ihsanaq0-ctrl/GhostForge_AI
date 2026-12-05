"""Alert models for security event management."""

from typing import Optional, List
from sqlalchemy import String, Integer, Index, JSON, Enum as SQLEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.models.base import BaseModel


class AlertSeverity(str, enum.Enum):
    """Alert severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AlertStatus(str, enum.Enum):
    """Alert status workflow."""
    NEW = "new"
    INVESTIGATING = "investigating"
    DISMISSED = "dismissed"
    ESCALATED = "escalated"
    RESOLVED = "resolved"


class Alert(BaseModel):
    """Security alert model."""

    __tablename__ = "alerts"

    # Alert identity and source
    alert_hash: Mapped[str] = mapped_column(String(255), nullable=False, index=True)  # For deduplication
    source: Mapped[str] = mapped_column(String(100), nullable=False, index=True)  # e.g., "wazuh", "velociraptor"
    source_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # External alert ID

    # Alert severity and status
    # NOTE: Using String columns to match DB schema (migration created String, not Postgres enum types)
    severity: Mapped[AlertSeverity] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        default=AlertSeverity.MEDIUM,
    )
    status: Mapped[AlertStatus] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        default=AlertStatus.NEW,
    )

    # Alert details
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(2000), nullable=True)

    # Event data (JSON)
    event_data: Mapped[dict] = mapped_column(JSON, nullable=False)  # Raw event details

    # MITRE ATT&CK mapping
    mitre_tactics: Mapped[List[str]] = mapped_column(JSON, nullable=True, default=[])  # ["Execution", "Defense Evasion"]
    mitre_techniques: Mapped[List[str]] = mapped_column(JSON, nullable=True, default=[])  # ["T1059.001"]

    # Assignment and case management
    assigned_to: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)  # User ID
    case_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)  # Case ID

    # Confidence score (0-100)
    confidence: Mapped[int] = mapped_column(Integer, default=50, nullable=False)

    # False positive tracking
    is_false_positive: Mapped[bool] = mapped_column(default=False, nullable=False, index=True)
    fp_reason: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    fp_feedback: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Event timestamp from source
    event_timestamp: Mapped[str] = mapped_column(String(255), nullable=False, index=True)

    # Relationships
    notes: Mapped[List["AlertNote"]] = relationship(
        "AlertNote",
        back_populates="alert",
        cascade="all, delete-orphan",
    )
    mitre_mappings: Mapped[List["AlertMitreMapping"]] = relationship(
        "AlertMitreMapping",
        back_populates="alert",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_alert_source_timestamp", "source", "event_timestamp"),
        Index("idx_alert_severity_status", "severity", "status"),
        Index("idx_alert_assigned_case", "assigned_to", "case_id"),
        Index("idx_alert_fp", "is_false_positive", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Alert(id={self.id}, source={self.source}, severity={self.severity}, status={self.status})>"


class AlertNote(BaseModel):
    """Notes on an alert for investigation tracking."""

    __tablename__ = "alert_notes"

    # Foreign keys
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True, nullable=False)
    author_id: Mapped[int] = mapped_column(index=True, nullable=False)  # User ID

    # Content
    content: Mapped[str] = mapped_column(String(2000), nullable=False)
    note_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="investigation",
    )  # "investigation", "technical", "action"

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Relationships
    alert: Mapped["Alert"] = relationship("Alert", back_populates="notes")

    # Indexes
    __table_args__ = (
        Index("idx_alert_note_alert", "alert_id", "created_at"),
        Index("idx_alert_note_author", "author_id"),
    )

    def __repr__(self) -> str:
        return f"<AlertNote(id={self.id}, alert_id={self.alert_id}, author_id={self.author_id})>"


class AlertMitreMapping(BaseModel):
    """MITRE ATT&CK technique mapping for alerts."""

    __tablename__ = "alert_mitre_mappings"

    # Foreign keys
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id"), index=True, nullable=False)

    # MITRE info
    tactic: Mapped[str] = mapped_column(String(100), nullable=False)  # e.g., "Execution"
    technique_id: Mapped[str] = mapped_column(String(20), nullable=False)  # e.g., "T1059.001"
    technique_name: Mapped[str] = mapped_column(String(255), nullable=False)  # e.g., "Command and Scripting Interpreter"

    # Confidence in mapping
    confidence: Mapped[int] = mapped_column(Integer, default=50, nullable=False)  # 0-100

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Relationships
    alert: Mapped["Alert"] = relationship("Alert", back_populates="mitre_mappings")

    # Indexes
    __table_args__ = (
        Index("idx_mitre_alert_tactic", "alert_id", "tactic"),
        Index("idx_mitre_technique", "technique_id"),
    )

    def __repr__(self) -> str:
        return f"<AlertMitreMapping(alert_id={self.alert_id}, technique={self.technique_id})>"
