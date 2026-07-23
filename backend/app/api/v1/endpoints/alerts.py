"""Alert management API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query
from fastapi import status as http_status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cached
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
from app.dependencies import get_db, get_current_user, require_permission

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.post("/ingest", response_model=AlertIngestResponse, status_code=http_status.HTTP_202_ACCEPTED)
async def ingest_alerts(
    request: AlertIngestRequestList,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertIngestResponse:
    """
    Ingest bulk alerts from external sources.

    Performs deduplication, enrichment, and MITRE ATT&CK mapping.

    Args:
        request: Bulk alert ingestion request
        current_user: Current user from JWT
        db: Database session

    Returns:
        Ingestion result with counts

    Permissions:
        - alerts:create (for ingestion)
    """
    user_id = current_user.get("sub")

    try:
        alert_service = AlertService(db)

        # Convert Pydantic models to dicts
        alerts_data = [alert.model_dump() for alert in request.alerts]

        # Ingest alerts
        result = await alert_service.ingest_alerts(alerts_data)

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
    current_user: dict = Depends(get_current_user),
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
    user_id = current_user.get("sub")

    try:
        alert_service = AlertService(db)

        # Get alerts
        alerts, total = await alert_service.get_alerts(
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


@router.get("/{alert_id}", response_model=AlertDetailResponse)
async def get_alert_detail(
    alert_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Get full alert details including notes and MITRE mappings.

    Args:
        alert_id: Alert ID
        current_user: Current user from JWT
        db: Database session

    Returns:
        Alert detail response

    Permissions:
        - alerts:read
    """
    user_id = current_user.get("sub")

    try:
        alert_service = AlertService(db)

        # Get alert with details
        alert = await alert_service.get_alert_detail(alert_id)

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


@router.patch("/{alert_id}", response_model=AlertDetailResponse)
async def update_alert_status(
    alert_id: int,
    request: AlertStatusUpdateRequest,
    current_user: dict = Depends(get_current_user),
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
        current_user: Current user from JWT
        db: Database session

    Returns:
        Updated alert

    Permissions:
        - alerts:update
    """
    user_id = current_user.get("sub")

    try:
        alert_service = AlertService(db)

        # Parse status enum
        from app.models.alert import AlertStatus
        new_status = AlertStatus(request.status.lower())

        # Update status
        alert = await alert_service.update_alert_status(alert_id, new_status)

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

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


@router.post("/{alert_id}/false-positive", response_model=AlertDetailResponse)
async def mark_false_positive(
    alert_id: int,
    request: AlertFalsePositiveRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AlertDetailResponse:
    """
    Mark an alert as false positive.

    Stores feedback for ML training and marks status as dismissed.

    Args:
        alert_id: Alert ID
        request: FP request with reason and feedback
        current_user: Current user from JWT
        db: Database session

    Returns:
        Updated alert

    Permissions:
        - alerts:update
    """
    user_id = current_user.get("sub")

    try:
        alert_service = AlertService(db)

        # Mark as FP
        alert = await alert_service.mark_false_positive(
            alert_id,
            reason=request.reason,
            feedback=request.feedback,
        )

        if not alert:
            raise HTTPException(
                status_code=http_status.HTTP_404_NOT_FOUND,
                detail="Alert not found",
            )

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


@router.get("/stats/overview", response_model=AlertStatsResponse)
@cached(ttl_seconds=60, key_prefix="alert_stats")
async def get_alert_stats(
    current_user: dict = Depends(get_current_user),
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

        stats = await alert_service.get_stats()

        return AlertStatsResponse(**stats)

    except Exception as e:
        logger.error(f"Failed to get alert stats: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve statistics",
        )
