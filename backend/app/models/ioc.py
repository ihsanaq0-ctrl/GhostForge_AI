"""IOC and Threat Intelligence models."""

from typing import Optional, List
from sqlalchemy import String, Integer, Index, Text, ForeignKey, JSON, Enum as SQLEnum, Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
import enum

from app.models.base import BaseModel


class IOCType(str, enum.Enum):
    """IOC types."""
    IPV4 = "ipv4"
    IPV6 = "ipv6"
    DOMAIN = "domain"
    URL = "url"
    MD5 = "md5"
    SHA1 = "sha1"
    SHA256 = "sha256"
    EMAIL = "email"
    FILE_PATH = "file_path"
    REGISTRY_KEY = "registry_key"
    MUTEX = "mutex"
    YARA_RULE = "yara_rule"


class IOCStatus(str, enum.Enum):
    """IOC lifecycle status."""
    NEW = "new"
    ACTIVE = "active"
    ENRICHED = "enriched"
    EXPIRED = "expired"
    FALSE_POSITIVE = "false_positive"
    RETIRED = "retired"


class IOCSource(str, enum.Enum):
    """IOC sourcing method."""
    MANUAL = "manual"
    FEED = "feed"
    ALERT = "alert"
    ENRICHMENT = "enrichment"
    CORRELATION = "correlation"


class IOC(BaseModel):
    """Indicators of Compromise model."""

    __tablename__ = "iocs"

    # IOC value and type
    ioc_value: Mapped[str] = mapped_column(
        String(1000), nullable=False, index=True
    )
    # NOTE: Using String columns to match DB schema (migration created String, not Postgres enum types)
    ioc_type: Mapped[IOCType] = mapped_column(
        String(50), nullable=False, index=True
    )
    ioc_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # SHA256(ioc_type:normalized_value) for per-org dedup

    # Label and description
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    threat_actor: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    malware_family: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Confidence and severity
    confidence: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    severity: Mapped[str] = mapped_column(String(50), default="medium", nullable=False)
    tlp_level: Mapped[str] = mapped_column(
        String(10), default="amber", nullable=False
    )  # white, green, amber, red

    # Status and lifecycle
    status: Mapped[IOCStatus] = mapped_column(
        String(20), nullable=False, index=True, default=IOCStatus.NEW
    )
    source: Mapped[IOCSource] = mapped_column(
        String(50), nullable=False, default=IOCSource.MANUAL
    )
    source_ref: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True
    )  # e.g., feed name, alert ID, URL

    # Tags and categories
    tags: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True, default=[])
    kill_chain_phase: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )  # Lockheed Martin kill chain phase

    # Enrichment data (filled by external lookups)
    enrichment_data: Mapped[Optional[dict]] = mapped_column(
        JSON, nullable=True, default=None
    )
    enrichment_source: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )
    enrichment_error: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True
    )
    last_enriched_at: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True
    )

    # Context
    first_seen: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    last_seen: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    related_alert_ids: Mapped[Optional[List[int]]] = mapped_column(
        JSON, nullable=True, default=[]
    )

    # Normalized metadata
    country: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    asn_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    asn_name: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Relationships
    relationships: Mapped[List["IOCRelationship"]] = relationship(
        "IOCRelationship",
        foreign_keys="IOCRelationship.source_ioc_id",
        back_populates="source_ioc",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_ioc_org_hash", "organization_id", "ioc_hash", unique=True),
        Index("idx_ioc_type_value", "ioc_type", "ioc_value"),
        Index("idx_ioc_status_type", "status", "ioc_type"),
        Index("idx_ioc_severity_confidence", "severity", "confidence"),
        Index("idx_ioc_threat_actor", "threat_actor"),
        Index("idx_ioc_malware", "malware_family"),
    )

    def __repr__(self) -> str:
        return f"<IOC(id={self.id}, type={self.ioc_type}, value={self.ioc_value[:50]})>"


class IOCRelationship(BaseModel):
    """Relationship between IOCs for correlation."""

    __tablename__ = "ioc_relationships"

    # Foreign keys
    source_ioc_id: Mapped[int] = mapped_column(
        ForeignKey("iocs.id"), index=True, nullable=False
    )
    target_ioc_id: Mapped[int] = mapped_column(
        ForeignKey("iocs.id"), index=True, nullable=False
    )

    # Relationship metadata
    relationship_type: Mapped[str] = mapped_column(
        String(50), nullable=False, default="related"
    )  # "related", "same_campaign", "same_actor", "same_malware"
    confidence: Mapped[float] = mapped_column(
        Float, default=0.5, nullable=False
    )  # 0.0 to 1.0
    correlation_reason: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True
    )
    discovered_by: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True
    )

    # Relationships
    source_ioc: Mapped["IOC"] = relationship(
        "IOC", foreign_keys=[source_ioc_id], back_populates="relationships"
    )
    target_ioc: Mapped["IOC"] = relationship(
        "IOC", foreign_keys=[target_ioc_id]
    )

    __table_args__ = (
        Index("idx_ioc_rel_pair", "source_ioc_id", "target_ioc_id", unique=True),
    )

    def __repr__(self) -> str:
        return f"<IOCRel({self.source_ioc_id} → {self.target_ioc_id})>"


class ThreatFeed(BaseModel):
    """External threat feed subscription."""

    __tablename__ = "threat_feeds"

    # Feed identity
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    feed_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # "stix", "taxii", "csv", "custom"

    # Connection details
    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    api_key: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    username: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    password_encrypted: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Schedule
    poll_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    last_polled_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    next_poll_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Filtering
    filter_tlp_max: Mapped[str] = mapped_column(
        String(10), default="red", nullable=False
    )
    filter_types: Mapped[Optional[List[str]]] = mapped_column(
        JSON, nullable=True, default=None
    )  # None = all types

    # Organization context
    organization_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("organizations.id"), nullable=True, index=True
    )

    # Statistics
    total_ingested: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_ingested_at: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("idx_feed_active_type", "is_active", "feed_type"),
    )

    def __repr__(self) -> str:
        return f"<ThreatFeed(id={self.id}, name={self.name}, type={self.feed_type})>"
