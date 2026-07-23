"""Case management API endpoints."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cached
from app.schemas.case import (
    CaseCreateRequest,
    CaseStatusUpdateRequest,
    CaseAssignRequest,
    CaseAlertLinkRequest,
    CaseNoteAddRequest,
    CaseEvidenceRequest,
    CaseDetailResponse,
    CaseListPaginatedResponse,
    CaseListResponse,
    CaseAlertResponse,
    CaseNoteResponse,
    CaseEvidenceResponse,
    CaseStatsResponse,
    TimelinePaginatedResponse,
    TimelineEntryResponse,
)
from app.services.case import CaseService
from app.dependencies import get_db, get_current_user, require_permission

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/cases", tags=["cases"])


def _get_case_service(db: AsyncSession) -> CaseService:
    """Create a CaseService instance."""
    return CaseService(db)


@router.post("", response_model=CaseDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_case(
    request: CaseCreateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseDetailResponse:
    """
    Create a new investigation case.

    Aggregates alerts into an incident for investigation.

    Args:
        request: Case creation data
        current_user: Current user from JWT
        db: Database session

    Returns:
        Created case details

    Permissions:
        - cases:create
    """
    user_id = int(current_user.get("sub", 0))

    try:
        case_service = CaseService(db)
        case, error = await case_service.create_case(
            case_data=request.model_dump(),
            created_by=user_id,
        )

        if error:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        # Fetch with full details
        case = await case_service.get_case(case.id)
        return CaseDetailResponse.model_validate(case)

    except Exception as e:
        logger.error(f"Failed to create case: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create case",
        )


@router.get("", response_model=CaseListPaginatedResponse)
async def list_cases(
    status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
    severity: Optional[str] = Query(None, description="Filter by severity"),
    assigned_to: Optional[int] = Query(None, description="Filter by assignee"),
    created_by: Optional[int] = Query(None, description="Filter by creator"),
    search: Optional[str] = Query(None, description="Search in title/description"),
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(50, ge=1, le=100, description="Items per page"),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseListPaginatedResponse:
    """
    List cases with filtering and pagination.

    Args:
        status_filter: Filter by status
        severity: Filter by severity
        assigned_to: Filter by assignee
        created_by: Filter by creator
        search: Search in title/description
        page: Page number (1-indexed)
        limit: Items per page (1-100)
        current_user: Current user from JWT
        db: Database session

    Returns:
        Paginated case list
    """
    try:
        case_service = CaseService(db)

        cases, total = await case_service.get_cases(
            status=status_filter,
            severity=severity,
            assigned_to=assigned_to,
            created_by=created_by,
            search=search,
            page=page,
            limit=limit,
        )

        # Convert to response models with counts
        case_list = []
        for case in cases:
            case_list.append(CaseListResponse(
                id=case.id,
                title=case.title,
                status=case.status.value if hasattr(case.status, "value") else str(case.status),
                severity=case.severity.value if hasattr(case.severity, "value") else str(case.severity),
                assigned_to=case.assigned_to,
                created_by=case.created_by,
                ioc_count=case.ioc_count,
                created_at=case.created_at.isoformat() if hasattr(case.created_at, "isoformat") else str(case.created_at),
                updated_at=case.updated_at.isoformat() if hasattr(case.updated_at, "isoformat") else str(case.updated_at),
                alert_count=len(case.alerts) if hasattr(case, "alerts") else 0,
                note_count=len(case.notes) if hasattr(case, "notes") else 0,
            ))

        pages = (total + limit - 1) // limit

        return CaseListPaginatedResponse(
            cases=case_list,
            total=total,
            page=page,
            limit=limit,
            pages=pages,
        )

    except Exception as e:
        logger.error(f"Failed to list cases: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve cases",
        )


@router.get("/{case_id}", response_model=CaseDetailResponse)
async def get_case_detail(
    case_id: int,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseDetailResponse:
    """
    Get full case details including alerts, notes, timeline, and evidence.

    Args:
        case_id: Case ID
        current_user: Current user from JWT
        db: Database session

    Returns:
        Case detail response
    """
    try:
        case_service = CaseService(db)
        case = await case_service.get_case(case_id)

        if not case:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Case not found",
            )

        return CaseDetailResponse.model_validate(case)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get case {case_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve case",
        )


@router.patch("/{case_id}", response_model=CaseDetailResponse)
async def update_case_status(
    case_id: int,
    request: CaseStatusUpdateRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseDetailResponse:
    """
    Update case status.

    Status transitions:
        - new → investigating, contained, resolved
        - investigating → contained, resolved
        - contained → resolved, investigating
        - resolved → (terminal)

    Args:
        case_id: Case ID
        request: Status update request
        current_user: Current user from JWT
        db: Database session

    Returns:
        Updated case
    """
    user_id = int(current_user.get("sub", 0))

    try:
        case_service = CaseService(db)
        case, error = await case_service.update_case_status(
            case_id=case_id,
            new_status=request.status,
            actor_id=user_id,
        )

        if not case and error:
            if "not found" in error.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=error,
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        return CaseDetailResponse.model_validate(case)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update case {case_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update case",
        )


@router.post("/{case_id}/alerts", response_model=CaseAlertResponse)
async def link_alert_to_case(
    case_id: int,
    request: CaseAlertLinkRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseAlertResponse:
    """
    Link an alert to a case.

    Alerts linked to a case are grouped under that investigation.

    Args:
        case_id: Case ID
        request: Alert link request
        current_user: Current user from JWT
        db: Database session

    Returns:
        Case-alert link details
    """
    user_id = int(current_user.get("sub", 0))

    try:
        case_service = CaseService(db)
        link, error = await case_service.link_alert_to_case(
            case_id=case_id,
            alert_id=request.alert_id,
            linked_by=user_id,
            link_reason=request.link_reason,
        )

        if error:
            if "not found" in error.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=error,
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        return CaseAlertResponse.model_validate(link)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to link alert to case: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to link alert to case",
        )


@router.post("/{case_id}/notes", response_model=CaseNoteResponse, status_code=status.HTTP_201_CREATED)
async def add_case_note(
    case_id: int,
    request: CaseNoteAddRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseNoteResponse:
    """
    Add an investigation note to a case.

    Args:
        case_id: Case ID
        request: Note content
        current_user: Current user from JWT
        db: Database session

    Returns:
        Created note
    """
    user_id = int(current_user.get("sub", 0))

    try:
        case_service = CaseService(db)
        note, error = await case_service.add_note(
            case_id=case_id,
            content=request.content,
            author_id=user_id,
            note_type=request.note_type,
            is_internal=request.is_internal,
        )

        if error:
            if "not found" in error.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=error,
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        return CaseNoteResponse.model_validate(note)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add note to case {case_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add note",
        )


@router.get("/{case_id}/timeline", response_model=TimelinePaginatedResponse)
async def get_case_timeline(
    case_id: int,
    page: int = Query(1, ge=1, description="Page number"),
    limit: int = Query(50, ge=1, le=100, description="Items per page"),
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TimelinePaginatedResponse:
    """
    Get activity timeline for a case.

    Args:
        case_id: Case ID
        page: Page number
        limit: Items per page
        current_user: Current user from JWT
        db: Database session

    Returns:
        Paginated timeline entries
    """
    try:
        case_service = CaseService(db)
        entries, total = await case_service.get_timeline(
            case_id=case_id,
            page=page,
            limit=limit,
        )

        entry_responses = [
            TimelineEntryResponse.model_validate(entry) for entry in entries
        ]

        pages = (total + limit - 1) // limit

        return TimelinePaginatedResponse(
            entries=entry_responses,
            total=total,
            page=page,
            limit=limit,
            pages=pages,
        )

    except Exception as e:
        logger.error(f"Failed to get timeline for case {case_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve timeline",
        )


@router.post("/{case_id}/evidence", response_model=CaseEvidenceResponse, status_code=status.HTTP_201_CREATED)
async def add_case_evidence(
    case_id: int,
    request: CaseEvidenceRequest,
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseEvidenceResponse:
    """
    Register evidence on a case.

    Args:
        case_id: Case ID
        request: Evidence details
        current_user: Current user from JWT
        db: Database session

    Returns:
        Registered evidence
    """
    user_id = int(current_user.get("sub", 0))

    try:
        case_service = CaseService(db)
        evidence, error = await case_service.add_evidence(
            case_id=case_id,
            evidence_data=request.model_dump(),
            uploaded_by=user_id,
        )

        if error:
            if "not found" in error.lower():
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=error,
                )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error,
            )

        return CaseEvidenceResponse.model_validate(evidence)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to add evidence to case {case_id}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to add evidence",
        )


@router.get("/stats/overview", response_model=CaseStatsResponse)
@cached(ttl_seconds=60, key_prefix="case_stats")
async def get_case_stats(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CaseStatsResponse:
    """
    Get case statistics overview.

    Args:
        current_user: Current user from JWT
        db: Database session

    Returns:
        Case statistics
    """
    try:
        case_service = CaseService(db)
        stats = await case_service.get_stats()

        return CaseStatsResponse(**stats)

    except Exception as e:
        logger.error(f"Failed to get case stats: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve case statistics",
        )
