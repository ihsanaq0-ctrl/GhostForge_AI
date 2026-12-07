"""IOC management API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query, status
from app.dependencies.auth import AuthContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_pattern, cached
from app.schemas.ioc import (
    IOCIngestRequest,
    IOCIngestResponse,
    IOCDetailResponse,
    IOCListPaginatedResponse,
    IOCListResponse,
    IOCEnrichRequest,
    IOCCorrelateRequest,
    IOCCorrelateResponse,
    ThreatFeedSubscribeRequest,
    ThreatFeedResponse,
    IOCStatsResponse,
    IOCRelationshipResponse,
)
from app.services.ioc import IOCService
from app.dependencies import get_db, get_auth_context
from app.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/iocs", tags=["iocs"])


@router.post("/ingest", response_model=IOCIngestResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_iocs(
    request: IOCIngestRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCIngestResponse:
    """Bulk ingest IOCs with deduplication."""
    try:
        service = IOCService(db)
        result = await service.ingest_iocs(
            [item.model_dump() for item in request.iocs],
            organization_id=ctx.organization_id,
        )
        await cache_delete_pattern("ioc_stats*")
        return IOCIngestResponse(**result)
    except Exception as e:
        logger.error(f"IOC ingestion failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="IOC ingestion failed",
        )


@router.get("", response_model=IOCListPaginatedResponse)
async def list_iocs(
    ioc_type: Optional[str] = Query(None, alias="type", description="Filter by IOC type"),
    severity: Optional[str] = Query(None, description="Filter by severity"),
    status: Optional[str] = Query(None, description="Filter by status"),
    tlp_level: Optional[str] = Query(None, description="Filter by TLP level"),
    threat_actor: Optional[str] = Query(None, description="Filter by threat actor"),
    malware_family: Optional[str] = Query(None, description="Filter by malware family"),
    search: Optional[str] = Query(None, description="Search across IOC values"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(50, ge=1, le=200, description="Items per page"),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCListPaginatedResponse:
    """List IOCs with filtering and pagination."""
    try:
        service = IOCService(db)
        iocs, total = await service.list_iocs(
            organization_id=ctx.organization_id,
            ioc_type=ioc_type,
            severity=severity,
            status=status,
            tlp_level=tlp_level,
            threat_actor=threat_actor,
            malware_family=malware_family,
            search=search,
            page=page,
            limit=limit,
        )

        ioc_list = []
        for ioc in iocs:
            ioc_list.append(IOCListResponse(
                id=ioc.id,
                ioc_value=ioc.ioc_value,
                ioc_type=ioc.ioc_type.value if hasattr(ioc.ioc_type, "value") else str(ioc.ioc_type),
                description=ioc.description,
                threat_actor=ioc.threat_actor,
                malware_family=ioc.malware_family,
                confidence=ioc.confidence,
                severity=ioc.severity,
                tlp_level=ioc.tlp_level,
                status=ioc.status.value if hasattr(ioc.status, "value") else str(ioc.status),
                source=ioc.source.value if hasattr(ioc.source, "value") else str(ioc.source),
                tags=ioc.tags,
                first_seen=ioc.first_seen,
                last_seen=ioc.last_seen,
                relationship_count=0,
                created_at=ioc.created_at.isoformat() if hasattr(ioc.created_at, "isoformat") else str(ioc.created_at),
            ))

        pages = (total + limit - 1) // limit
        return IOCListPaginatedResponse(iocs=ioc_list, total=total, page=page, limit=limit, pages=pages)

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to list IOCs: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to list IOCs")


@router.get("/lookup", response_model=IOCDetailResponse)
async def lookup_ioc(
    value: str = Query(..., description="IOC value to look up"),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCDetailResponse:
    """Lookup an IOC by value."""
    try:
        service = IOCService(db)
        org_id = ctx.organization_id
        results = await service.lookup_ioc(value, org_id)
        if not results:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="IOC not found")
        ioc = await service.get_ioc(results[0].id, org_id)
        return IOCDetailResponse.model_validate(ioc)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to lookup IOC: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to lookup IOC")


@router.get("/{ioc_id:int}", response_model=IOCDetailResponse)
async def get_ioc_detail(
    ioc_id: int,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCDetailResponse:
    """Get IOC full details with relationships."""
    try:
        service = IOCService(db)
        ioc = await service.get_ioc(ioc_id, ctx.organization_id)
        if not ioc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="IOC not found")
        return IOCDetailResponse.model_validate(ioc)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get IOC {ioc_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve IOC")


@router.post("/{ioc_id:int}/enrich", response_model=IOCDetailResponse)
async def enrich_ioc(
    ioc_id: int,
    request: IOCEnrichRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCDetailResponse:
    """Enrich an IOC with external threat intelligence."""
    try:
        service = IOCService(db)
        ioc, error = await service.enrich_ioc(
            ioc_id,
            organization_id=ctx.organization_id,
            enrichment_source=request.enrichment_source,
            force=request.force,
        )
        if not ioc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND if "not found" in (error or "").lower() else status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=error or "Enrichment failed",
            )
        await cache_delete_pattern("ioc_stats*")
        return IOCDetailResponse.model_validate(ioc)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to enrich IOC {ioc_id}: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to enrich IOC")


@router.post("/correlate", response_model=IOCCorrelateResponse)
async def correlate_iocs(
    request: IOCCorrelateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCCorrelateResponse:
    """Find IOCs correlated to the given IOC by shared attributes."""
    try:
        service = IOCService(db)
        result, error = await service.correlate_ioc(
            organization_id=ctx.organization_id,
            ioc_id=request.ioc_id,
            ioc_value=request.ioc_value,
            ioc_type=request.ioc_type,
            relationship_types=request.relationship_types,
            min_confidence=request.min_confidence,
        )
        if not result:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=error or "IOC not found")

        # Build response
        src = result["source_ioc"]
        source_resp = IOCListResponse(
            id=src.id, ioc_value=src.ioc_value,
            ioc_type=src.ioc_type.value if hasattr(src.ioc_type, "value") else str(src.ioc_type),
            description=src.description, threat_actor=src.threat_actor,
            malware_family=src.malware_family, confidence=src.confidence,
            severity=src.severity, tlp_level=src.tlp_level,
            status=src.status.value if hasattr(src.status, "value") else str(src.status),
            source=src.source.value if hasattr(src.source, "value") else str(src.source),
            tags=src.tags, first_seen=src.first_seen, last_seen=src.last_seen,
            relationship_count=len(result["related_iocs"]),
            created_at=src.created_at.isoformat() if hasattr(src.created_at, "isoformat") else str(src.created_at),
        )

        related_responses = []
        for rioc in result["related_iocs"]:
            related_responses.append(IOCListResponse(
                id=rioc.id, ioc_value=rioc.ioc_value,
                ioc_type=rioc.ioc_type.value if hasattr(rioc.ioc_type, "value") else str(rioc.ioc_type),
                description=rioc.description, threat_actor=rioc.threat_actor,
                malware_family=rioc.malware_family, confidence=rioc.confidence,
                severity=rioc.severity, tlp_level=rioc.tlp_level,
                status=rioc.status.value if hasattr(rioc.status, "value") else str(rioc.status),
                source=rioc.source.value if hasattr(rioc.source, "value") else str(rioc.source),
                tags=rioc.tags, first_seen=rioc.first_seen, last_seen=rioc.last_seen,
                relationship_count=0,
                created_at=rioc.created_at.isoformat() if hasattr(rioc.created_at, "isoformat") else str(rioc.created_at),
            ))

        await cache_delete_pattern("ioc_stats*")
        return IOCCorrelateResponse(
            source_ioc=source_resp,
            related_iocs=related_responses,
            relationships=result["relationships"],
            total_related=result["total_related"],
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to correlate IOCs: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to correlate IOCs")


@router.post("/feed-subscribe", response_model=ThreatFeedResponse, status_code=status.HTTP_201_CREATED)
async def subscribe_threat_feed(
    request: ThreatFeedSubscribeRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ThreatFeedResponse:
    """Subscribe to an external threat feed."""
    try:
        service = IOCService(db)
        feed, error = await service.subscribe_feed(
            request.model_dump(),
            organization_id=ctx.organization_id,
        )
        if error:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=error)
        return ThreatFeedResponse.model_validate(feed)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to subscribe to feed: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to subscribe to feed")


@router.get("/summary", response_model=IOCStatsResponse)
@cached(ttl_seconds=60, key_prefix="ioc_stats")
async def get_ioc_stats(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> IOCStatsResponse:
    """Get IOC statistics overview."""
    try:
        service = IOCService(db)
        stats = await service.get_stats(ctx.organization_id)
        return IOCStatsResponse(**stats)
    except Exception as e:
        logger.error(f"Failed to get IOC stats: {str(e)}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to retrieve statistics")
