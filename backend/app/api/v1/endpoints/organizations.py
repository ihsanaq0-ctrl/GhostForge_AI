"""Organization API routes."""

import logging
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.organization import (
    OrganizationCreate,
    OrganizationResponse,
    OrganizationMemberResponse,
)
from app.dependencies import (
    get_db,
    get_auth_context,
    require_path_org_admin,
)
from app.dependencies.auth import AuthContext
from app.repositories import OrganizationRepository, OrganizationMemberRepository
from app.models import Organization, OrganizationMember, OrganizationRole, Role, User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=Dict[str, Any])
async def list_organizations(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """List organizations visible to the caller plus summary user counts."""
    base_filter = [Organization.deleted_at.is_(None)]
    is_global_super = bool(ctx.is_superuser and ctx.organization_id is None)

    if not is_global_super:
        member_org_ids = select(OrganizationMember.organization_id).where(
            OrganizationMember.user_id == ctx.user_id,
            OrganizationMember.deleted_at.is_(None),
        )
        if ctx.organization_id is not None:
            base_filter.append(
                or_(
                    Organization.id == ctx.organization_id,
                    Organization.id.in_(member_org_ids),
                )
            )
        else:
            base_filter.append(Organization.id.in_(member_org_ids))

    total = (
        await db.execute(select(func.count(Organization.id)).where(*base_filter))
    ).scalar() or 0

    orgs_result = await db.execute(
        select(Organization)
        .where(*base_filter)
        .order_by(Organization.id.asc())
        .offset(skip)
        .limit(limit)
    )
    orgs = list(orgs_result.scalars().all())

    if is_global_super:
        total_users = (
            await db.execute(select(func.count(User.id)).where(User.deleted_at.is_(None)))
        ).scalar() or 0
    else:
        org_ids = [o.id for o in orgs]
        if ctx.organization_id is not None and ctx.organization_id not in org_ids:
            org_ids.append(ctx.organization_id)
        if org_ids:
            total_users = (
                await db.execute(
                    select(func.count(func.distinct(OrganizationMember.user_id))).where(
                        OrganizationMember.organization_id.in_(org_ids),
                        OrganizationMember.deleted_at.is_(None),
                    )
                )
            ).scalar() or 0
        else:
            total_users = 0

    return {
        "organizations": [
            OrganizationResponse.model_validate(o).model_dump() for o in orgs
        ],
        "total": total,
        "total_users": total_users,
    }


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    org_data: OrganizationCreate,
    ctx: AuthContext = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrganizationResponse:
    """
    Create a new organization.

    Args:
        org_data: Organization creation data
        ctx: Authentication context
        db: Database session

    Returns:
        Created organization
    """
    # Enforce org creation limits: superusers can create, regular users max 3
    if not ctx.is_superuser:
        repo_count = OrganizationRepository(db)
        user_orgs = await repo_count.get_by_user(ctx.user_id)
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

    org = await repo.create(org_data.model_dump())

    # Provision an Organization Admin membership for the creator
    admin_role = (
        await db.execute(select(Role).where(Role.name == "Organization Admin"))
    ).scalars().first()
    if admin_role is None:
        admin_role = Role(
            name="Organization Admin",
            description="Organization administrator",
            is_system=True,
        )
        db.add(admin_role)
        await db.flush()

    org_role = OrganizationRole(
        name="Organization Admin",
        organization_id=org.id,
        role_id=admin_role.id,
    )
    db.add(org_role)
    await db.flush()

    db.add(
        OrganizationMember(
            user_id=ctx.user_id,
            organization_id=org.id,
            role_id=org_role.id,
        )
    )
    await db.commit()
    await db.refresh(org)

    return OrganizationResponse.model_validate(org)


@router.get("/{org_id}", response_model=OrganizationResponse)
async def get_organization(
    org_id: int,
    org_id_verified: int = Depends(require_path_org_admin),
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
    repo = OrganizationRepository(db)
    org = await repo.read(org_id_verified)

    if not org:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    return OrganizationResponse.model_validate(org)


@router.get("/{org_id}/members", response_model=List[OrganizationMemberResponse])
async def list_organization_members(
    org_id: int,
    org_id_verified: int = Depends(require_path_org_admin),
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
    repo = OrganizationMemberRepository(db)
    members = await repo.read_multi(
        skip=skip,
        limit=limit,
        filters={"organization_id": org_id_verified},
    )

    return [OrganizationMemberResponse.model_validate(m) for m in members]
