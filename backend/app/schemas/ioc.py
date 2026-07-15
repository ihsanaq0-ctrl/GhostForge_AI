"""Pydantic schemas for IOC management."""

from typing import Optional, List, Union
from pydantic import BaseModel, Field, ConfigDict, field_validator
from datetime import datetime


class IOCIngestItem(BaseModel):
    """Single IOC in a bulk ingest request."""

    ioc_value: str = Field(..., description="IOC value (IP, domain, hash, etc.)", min_length=1)
    ioc_type: str = Field(..., description="IOC type: ipv4, domain, md5, sha256, url, email, etc.")
    description: Optional[str] = Field(None, description="IOC description")
    threat_actor: Optional[str] = Field(None, description="Associated threat actor")
    malware_family: Optional[str] = Field(None, description="Associated malware family")
    confidence: int = Field(default=50, ge=0, le=100, description="Confidence 0-100")
    severity: str = Field(default="medium", description="Severity: critical, high, medium, low, info")
    tlp_level: str = Field(default="amber", description="TLP level: white, green, amber, red")
    tags: Optional[List[str]] = Field(None, description="Tags/categories")
    kill_chain_phase: Optional[str] = Field(None, description="Kill chain phase")
    first_seen: Optional[str] = Field(None, description="First seen timestamp")
    last_seen: Optional[str] = Field(None, description="Last seen timestamp")
    source: str = Field(default="manual", description="Source: manual, feed, alert, enrichment")
    source_ref: Optional[str] = Field(None, description="Source reference")


class IOCIngestRequest(BaseModel):
    """Bulk IOC upload request."""

    iocs: List[IOCIngestItem] = Field(..., description="List of IOCs to ingest", max_length=10000)


class IOCIngestResponse(BaseModel):
    """IOC ingestion result."""

    ingestion_id: str
    total: int
    ingested: int
    duplicates: int
    errors: int
    processing_status: str
    error_details: Optional[List[str]] = None


class IOCEnrichRequest(BaseModel):
    """Request to enrich an IOC."""

    enrichment_source: str = Field(default="auto", description="Enrichment source: virustotal, alienvault, abuseipdb, etc.")
    force: bool = Field(default=False, description="Force re-enrichment even if already enriched")


class IOCCorrelateRequest(BaseModel):
    """Request to find related IOCs."""

    ioc_id: Optional[int] = Field(None, description="Find correlations for a specific IOC")
    ioc_value: Optional[str] = Field(None, description="Find correlations by IOC value")
    ioc_type: Optional[str] = Field(None, description="Filter by IOC type")
    relationship_types: Optional[List[str]] = Field(
        None, description="Relationship types to search: same_actor, same_malware, same_campaign"
    )
    min_confidence: float = Field(default=0.3, ge=0.0, le=1.0, description="Minimum confidence score")


class ThreatFeedSubscribeRequest(BaseModel):
    """Subscribe to a threat feed."""

    name: str = Field(..., description="Feed name", min_length=1, max_length=255)
    description: Optional[str] = Field(None, description="Feed description")
    feed_type: str = Field(..., description="Feed type: stix, taxii, csv, custom")
    url: str = Field(..., description="Feed URL", min_length=1, max_length=1000)
    api_key: Optional[str] = Field(None, description="API key")
    username: Optional[str] = Field(None, description="Username")
    password: Optional[str] = Field(None, description="Password")
    poll_interval_minutes: int = Field(default=60, ge=5, le=1440, description="Poll interval in minutes")
    filter_tlp_max: str = Field(default="red", description="Max TLP level to accept")
    filter_types: Optional[List[str]] = Field(None, description="IOC types to accept")


class ThreatFeedResponse(BaseModel):
    """Threat feed response."""

    id: int
    name: str
    description: Optional[str] = None
    feed_type: str
    url: str
    is_active: bool
    poll_interval_minutes: int
    last_polled_at: Optional[str] = None
    next_poll_at: Optional[str] = None
    total_ingested: int
    last_ingested_at: Optional[str] = None
    error_count: int
    last_error: Optional[str] = None
    created_at: str
    updated_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


# Response schemas

class IOCRelationshipResponse(BaseModel):
    """IOC relationship response."""

    id: int
    source_ioc_id: int
    target_ioc_id: int
    relationship_type: str
    confidence: float
    correlation_reason: Optional[str] = None
    discovered_by: Optional[str] = None
    created_at: str

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class IOCDetailResponse(BaseModel):
    """IOC detail response."""

    id: int
    ioc_value: str
    ioc_type: str
    description: Optional[str] = None
    threat_actor: Optional[str] = None
    malware_family: Optional[str] = None
    confidence: int
    severity: str
    tlp_level: str
    status: str
    source: str
    source_ref: Optional[str] = None
    tags: Optional[List[str]] = None
    kill_chain_phase: Optional[str] = None
    enrichment_data: Optional[dict] = None
    enrichment_source: Optional[str] = None
    enrichment_error: Optional[str] = None
    last_enriched_at: Optional[str] = None
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    related_alert_ids: Optional[List[int]] = None
    country: Optional[str] = None
    asn_number: Optional[int] = None
    asn_name: Optional[str] = None
    created_at: str
    updated_at: str

    # Relationships
    relationships: List[IOCRelationshipResponse] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", "updated_at", mode="before")
    @classmethod
    def validate_timestamps(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class IOCListResponse(BaseModel):
    """IOC list item response."""

    id: int
    ioc_value: str
    ioc_type: str
    description: Optional[str] = None
    threat_actor: Optional[str] = None
    malware_family: Optional[str] = None
    confidence: int
    severity: str
    tlp_level: str
    status: str
    source: str
    tags: Optional[List[str]] = None
    first_seen: Optional[str] = None
    last_seen: Optional[str] = None
    created_at: str
    relationship_count: int = Field(default=0, description="Number of related IOCs")

    model_config = ConfigDict(from_attributes=True)

    @field_validator("created_at", mode="before")
    @classmethod
    def validate_created_at(cls, value: Union[datetime, str]) -> str:
        if isinstance(value, datetime):
            return value.isoformat()
        return value


class IOCListPaginatedResponse(BaseModel):
    """Paginated IOC list."""

    iocs: List[IOCListResponse]
    total: int
    page: int
    limit: int
    pages: int


class IOCCorrelateResponse(BaseModel):
    """Correlation result response."""

    source_ioc: IOCListResponse
    related_iocs: List[IOCListResponse]
    relationships: List[IOCRelationshipResponse]
    total_related: int


class IOCStatsResponse(BaseModel):
    """IOC statistics response."""

    total: int
    by_type: dict
    by_severity: dict
    by_status: dict
    by_tlp: dict
    total_correlations: int
    active_feeds: int
