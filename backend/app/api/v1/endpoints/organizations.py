"""Organization API routes."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationDetailResponse,
    OrganizationMemberResponse,
)
from app.dependencies import (
    get_db,
    get_auth_context,
    require_org_admin,
)
from app.repositories import OrganizationRepository, OrganizationMemberRepository
from app.models import Organization, OrganizationMember

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    org_data: OrganizationCreate,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """
    Create a new organization.

    Args:
        org_data: Organization creation data
        auth_context: Authentication context
        db: Database session

    Returns:
        Created organization
    """
    # Enforce org creation limits: superusers can create, regular users max 3
    if not auth_context.get("is_superuser"):
        repo_count = OrganizationRepository(db)
        user_orgs = await repo_count.get_by_user(auth_context["user_id"])
        if len(user_orgs) >= 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization creation limit reached (max 3 per user). Contact support to create more.",
            )

    repo = OrganizationRepository(db)

    # Check if slug is unique
    existing = await repo.get_by_slug(org_data.slug)
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Organization slug already exists",
        )

    org = await repo.create(org_data.dict())
    return OrganizationResponse.from_orm(org)


@router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: int,
    org_id_verified: int = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """
    Get organization details.

    Args:
        org_id: Organization ID
        org_id_verified: Verified organization ID (from dependency)
        db: Database session

    Returns:
        Organization details
    """
    if org_id != org_id_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    repo = OrganizationRepository(db)
    org = await repo.read(org_id)

    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    return OrganizationResponse.from_orm(org)


@router.get("/{org_id}/members", response_model=List[OrganizationMemberResponse])
async def list_organization_members(
    org_id: int,
    org_id_verified: int = Depends(require_org_admin),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> List[OrganizationMemberResponse]:
    """
    List organization members.

    Args:
        org_id: Organization ID
        org_id_verified: Verified organization ID (from dependency)
        skip: Skip count
        limit: Limit count
        db: Database session

    Returns:
        List of organization members
    """
    if org_id != org_id_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )

    repo = OrganizationMemberRepository(db)
    members = await repo.read_multi(
        skip=skip,
        limit=limit,
        filters={"organization_id": org_id},
    )

    return [OrganizationMemberResponse.from_orm(m) for m in members]
