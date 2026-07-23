"""Case model for incident/case management."""

from typing import List, Optional
from sqlalchemy import String, Integer, Index, Text, ForeignKey, JSON, Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.models.base import BaseModel


class CaseStatus(str, enum.Enum):
    """Case status workflow."""
    NEW = "new"
    INVESTIGATING = "investigating"
    CONTAINED = "contained"
    RESOLVED = "resolved"


class CaseSeverity(str, enum.Enum):
    """Case severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Case(BaseModel):
    """Investigation case model - groups alerts into incidents."""

    __tablename__ = "cases"

    # Case identity
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Status and severity
    # NOTE: Using String columns to match DB schema (migration created String, not Postgres enum types)
    status: Mapped[CaseStatus] = mapped_column(
        String(20),
        nullable=False,
        index=True,
        default=CaseStatus.NEW,
    )
    severity: Mapped[CaseSeverity] = mapped_column(
        String(20),
        nullable=False,
        default=CaseSeverity.MEDIUM,
    )

    # Assignment
    assigned_to: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=True
    )
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), index=True, nullable=True
    )

    # MITRE ATT&CK (aggregated from linked alerts)
    mitre_tactics: Mapped[Optional[List[str]]] = mapped_column(
        JSON, nullable=True, default=[]
    )
    mitre_techniques: Mapped[Optional[List[str]]] = mapped_column(
        JSON, nullable=True, default=[]
    )

    # TTP summary
    threat_actors: Mapped[Optional[List[str]]] = mapped_column(
        JSON, nullable=True, default=[]
    )
    ioc_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Relationships
    alerts: Mapped[List["CaseAlert"]] = relationship(
        "CaseAlert",
        back_populates="case",
        cascade="all, delete-orphan",
    )
    notes: Mapped[List["CaseNote"]] = relationship(
        "CaseNote",
        back_populates="case",
        cascade="all, delete-orphan",
    )
    timeline: Mapped[List["CaseTimelineEntry"]] = relationship(
        "CaseTimelineEntry",
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CaseTimelineEntry.created_at",
    )
    evidence: Mapped[List["CaseEvidence"]] = relationship(
        "CaseEvidence",
        back_populates="case",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_case_status_severity", "status", "severity"),
        Index("idx_case_assigned_org", "assigned_to", "organization_id"),
        Index("idx_case_created_by", "created_by"),
    )

    def __repr__(self) -> str:
        return f"<Case(id={self.id}, title={self.title}, status={self.status})>"


class CaseAlert(BaseModel):
    """Junction model linking cases to alerts."""

    __tablename__ = "case_alerts"

    # Foreign keys
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"), index=True, nullable=False
    )
    alert_id: Mapped[int] = mapped_column(
        ForeignKey("alerts.id"), index=True, nullable=False
    )

    # Reason for linking
    link_reason: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    linked_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="alerts")
    alert: Mapped["Alert"] = relationship("Alert")

    __table_args__ = (
        Index("idx_case_alert_unique", "case_id", "alert_id", unique=True),
    )

    def __repr__(self) -> str:
        return f"<CaseAlert(case_id={self.case_id}, alert_id={self.alert_id})>"


class CaseNote(BaseModel):
    """Investigation note on a case."""

    __tablename__ = "case_notes"

    # Foreign keys
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"), index=True, nullable=False
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), index=True, nullable=False
    )

    # Content
    content: Mapped[str] = mapped_column(Text, nullable=False)
    note_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="investigation"
    )
    is_internal: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="notes")
    author: Mapped["User"] = relationship("User")

    __table_args__ = (
        Index("idx_case_note_case_author", "case_id", "author_id"),
    )

    def __repr__(self) -> str:
        return f"<CaseNote(id={self.id}, case_id={self.case_id})>"


class CaseTimelineEntry(BaseModel):
    """Timeline entry for case activity log."""

    __tablename__ = "case_timeline"

    # Foreign keys
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"), index=True, nullable=False
    )
    actor_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id"), nullable=True
    )

    # Entry details
    action: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    entry_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="system"
    )

    # Related entity (optional)
    related_entity_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )
    related_entity_id: Mapped[Optional[int]] = mapped_column(nullable=True)

    # Metadata
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="timeline")
    actor: Mapped["User"] = relationship("User")

    __table_args__ = (
        Index("idx_timeline_case_action", "case_id", "action"),
        Index("idx_timeline_case_type", "case_id", "entry_type"),
    )

    def __repr__(self) -> str:
        return f"<TimelineEntry(id={self.id}, case_id={self.case_id}, action={self.action})>"


class CaseEvidence(BaseModel):
    """Evidence attachment on a case."""

    __tablename__ = "case_evidence"

    # Foreign keys
    case_id: Mapped[int] = mapped_column(
        ForeignKey("cases.id"), index=True, nullable=False
    )
    uploaded_by: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )

    # File info
    file_name: Mapped[str] = mapped_column(String(500), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)

    # Evidence metadata
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="file"
    )
    hash_sha256: Mapped[Optional[str]] = mapped_column(
        String(64), nullable=True
    )

    # Relationships
    case: Mapped["Case"] = relationship("Case", back_populates="evidence")

    __table_args__ = (
        Index("idx_evidence_case", "case_id"),
        Index("idx_evidence_type", "evidence_type"),
    )

    def __repr__(self) -> str:
        return f"<CaseEvidence(id={self.id}, case_id={self.case_id}, file={self.file_name})>"
