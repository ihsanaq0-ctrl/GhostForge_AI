"""Alert management API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_delete_pattern, cached
from app.schemas.alert import (
    AlertIngestRequestList,
    AlertIngestResponse,
    AlertDetailResponse,
    AlertListPaginatedResponse,
    AlertListResponse,
    AlertStatusUpdateRequest,
    AlertNoteAddRequest,
    AlertFalsePositiveRequest,
    AlertStatsResponse,
)
from app.services.alert import AlertService
from app.dependencies import get_db, get_auth_context
from app.dependencies.auth import AuthContext

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.post("/ingest", response_model=AlertIngestResponse, status_code=http_status.HTTP_202_ACCEPTED)
async def ingest_alerts(
    request: AlertIngestRequestList,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertIngestResponse:
    """
    Ingest bulk alerts from external sources.

    Performs deduplication, enrichment, and MITRE ATT&CK mapping.

    Args:
        request: Bulk alert ingestion request
        auth_context: Authenticated user + organization context
        db: Database session

    Returns:
        Ingestion result with counts

    Permissions:
        - alerts:create (for ingestion)
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)

        # Convert Pydantic models to dicts
        alerts_data = [alert.model_dump() for alert in request.alerts]

        # Ingest alerts
        result = await alert_service.ingest_alerts(alerts_data, organization_id)
        await cache_delete_pattern("alert_stats*")

        logger.info(
            f"Alerts ingested by user {user_id}",
            extra={
                "user_id": user_id,
                "ingestion_id": result["ingestion_id"],
                "count": result["ingested"],
            },
        )

        return AlertIngestResponse(**result)

    except Exception as e:
        logger.error(f"Alert ingestion failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Alert ingestion failed",
        )


@router.get("", response_model=AlertListPaginatedResponse)
async def list_alerts(
    severity: Optional[str] = Query(None, description="Filter by severity"),
    source: Optional[str] = Query(None, description="Filter by source"),
    status: Optional[str] = Query(None, description="Filter by status"),
    assigned_to: Optional[int] = Query(None, description="Filter by assignee"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(50, ge=1, le=100, description="Items per page"),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertListPaginatedResponse:
    """
    List alerts with filtering and pagination.

    Query Parameters:
        - severity: critical, high, medium, low, info
        - source: wazuh, velociraptor, etc.
        - status: new, investigating, dismissed, escalated, resolved
        - assigned_to: user ID
        - page: page number (1-indexed)
        - limit: items per page (1-100)

    Returns:
        Paginated alert list

    Permissions:
        - alerts:read
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)

        # Get alerts
        alerts, total = await alert_service.get_alerts(
            organization_id=organization_id,
            severity=severity,
            source=source,
            status=status,
            assigned_to=assigned_to,
            page=page,
            limit=limit,
        )

        # Convert to response models
        alert_list = [AlertListResponse.model_validate(alert) for alert in alerts]

        # Calculate pages
        pages = (total + limit - 1) // limit

        logger.debug(
            f"Alerts listed by user {user_id}",
            extra={
                "user_id": user_id,
                "count": len(alerts),
                "total": total,
            },
        )

        return AlertListPaginatedResponse(
            alerts=alert_list,
            total=total,
            page=page,
            limit=limit,
            pages=pages,
        )

    except Exception as e:
        logger.error(f"Failed to list alerts: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve alerts",
        )


@router.get("/{alert_id:int}", response_model=AlertDetailResponse)
async def get_alert_detail(
    alert_id: int,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Get full alert details including notes and MITRE mappings.

    Args:
        alert_id: Alert ID
        auth_context: Authenticated user + organization context
        db: Database session

    Returns:
        Alert detail response

    Permissions:
        - alerts:read
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)

        # Get alert with details
        alert = await alert_service.get_alert_detail(alert_id, organization_id)

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

        logger.debug(
            f"Alert viewed by user {user_id}",
            extra={"user_id": user_id, "alert_id": alert_id},
        )

        return AlertDetailResponse.model_validate(alert)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get alert {alert_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve alert",
        )


@router.patch("/{alert_id:int}", response_model=AlertDetailResponse)
async def update_alert_status(
    alert_id: int,
    request: AlertStatusUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Update alert status.

    Status transitions:
        - new → investigating, dismissed, escalated
        - investigating → dismissed, escalated, resolved
        - dismissed → investigating (reopen)
        - escalated → investigating, resolved
        - resolved → (terminal)

    Args:
        alert_id: Alert ID
        request: Status update request
        auth_context: Authenticated user + organization context
        db: Database session

    Returns:
        Updated alert

    Permissions:
        - alerts:update
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)

        # Parse status enum
        from app.models.alert import AlertStatus
        new_status = AlertStatus(request.status.lower())

        # Update status
        alert = await alert_service.update_alert_status(alert_id, new_status, organization_id)

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

        await cache_delete_pattern("alert_stats*")

        logger.info(
            f"Alert {alert_id} status updated to {request.status}",
            extra={
                "user_id": user_id,
                "alert_id": alert_id,
                "new_status": request.status,
            },
        )

        return AlertDetailResponse.model_validate(alert)

    except ValueError as e:
        raise HTTPException(
            status_code=http_status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update alert {alert_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update alert",
        )


@router.post(
    "/{alert_id:int}/notes",
    response_model=AlertDetailResponse,
    status_code=http_status.HTTP_201_CREATED,
)
async def add_alert_note(
    alert_id: int,
    request: AlertNoteAddRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Add an investigation, technical, or action note to an alert.

    Permissions:
        - alerts:update
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)
        alert = await alert_service.add_note(
            alert_id=alert_id,
            author_id=user_id,
            content=request.content,
            organization_id=organization_id,
            note_type=request.note_type,
        )

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

        await cache_delete_pattern("alert_stats*")

        logger.info(
            f"Note added to alert {alert_id}",
            extra={"user_id": user_id, "alert_id": alert_id, "note_type": request.note_type},
        )

        return AlertDetailResponse.model_validate(alert)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add note to alert {alert_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add note to alert",
        )


@router.post("/{alert_id:int}/false-positive", response_model=AlertDetailResponse)
async def mark_false_positive(
    alert_id: int,
    request: AlertFalsePositiveRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Mark an alert as false positive.

    Stores feedback for ML training and marks status as dismissed.

    Args:
        alert_id: Alert ID
        request: FP request with reason and feedback
        auth_context: Authenticated user + organization context
        db: Database session

    Returns:
        Updated alert

    Permissions:
        - alerts:update
    """
    user_id = ctx.user_id
    organization_id = ctx.organization_id

    try:
        alert_service = AlertService(db)

        # Mark as FP
        alert = await alert_service.mark_false_positive(
            alert_id,
            reason=request.reason,
            organization_id=organization_id,
            feedback=request.feedback,
        )

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

        await cache_delete_pattern("alert_stats*")

        logger.info(
            f"Alert {alert_id} marked as false positive",
            extra={
                "user_id": user_id,
                "alert_id": alert_id,
                "reason": request.reason,
            },
        )

        return AlertDetailResponse.model_validate(alert)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to mark alert as FP: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to mark alert as false positive",
        )


@router.get("/summary", response_model=AlertStatsResponse)
@cached(ttl_seconds=60, key_prefix="alert_stats")
async def get_alert_stats(
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> AlertStatsResponse:
    """
    Get alert statistics (total, by severity, by status).

    Returns:
        Alert statistics

    Permissions:
        - alerts:read
    """
    try:
        alert_service = AlertService(db)
        organization_id = ctx.organization_id

        stats = await alert_service.get_stats(organization_id)

        return AlertStatsResponse(**stats)

    except Exception as e:
        logger.error(f"Failed to get alert stats: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve statistics",
        )
