"""Organization Role management API routes."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.schemas.role import (
    OrganizationRoleCreate, OrganizationRoleUpdate,
    OrganizationRoleResponse, OrganizationRoleDetailResponse,
    RoleResponse, RoleDetailResponse, PermissionResponse,
)
from app.dependencies import (
    get_db,
    require_path_org_access,
    require_path_org_admin,
)
from app.dependencies.auth import AuthContext
from app.models import OrganizationRole, Role, Permission
from app.repositories import BaseRepository, RoleRepository, PermissionRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations/{org_id}/roles", tags=["organization-roles"])


def _to_org_role_detail(r: OrganizationRole) -> OrganizationRoleDetailResponse:
    return OrganizationRoleDetailResponse(
        id=r.id,
        name=r.name,
        description=r.description,
        organization_id=r.organization_id,
        role_id=r.role_id,
        created_at=r.created_at,
        role_name=r.role.name if r.role else None,
        permissions=[
            PermissionResponse.model_validate(p)
            for p in r.role.permissions
            if p.deleted_at is None
        ] if r.role and r.role.permissions else None,
    )


@router.get("", response_model=List[OrganizationRoleDetailResponse])
async def list_org_roles(
    org_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> List[OrganizationRoleDetailResponse]:
    """List roles in an organization."""
    stmt = (
        select(OrganizationRole)
        .options(selectinload(OrganizationRole.role).selectinload(Role.permissions))
        .where(
            and_(
                OrganizationRole.organization_id == org_id,
                OrganizationRole.deleted_at.is_(None),
            )
        )
    )
    roles = (await db.execute(stmt)).scalars().all()
    return [_to_org_role_detail(r) for r in roles]


@router.post("", response_model=OrganizationRoleResponse, status_code=status.HTTP_201_CREATED)
async def create_org_role(
    org_id: int,
    role_data: OrganizationRoleCreate,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRoleResponse:
    """Create a new role binding in an organization."""
    base_role = await RoleRepository(db).read(role_data.role_id)
    if not base_role:
        raise HTTPException(status_code=404, detail="System role not found")

    existing = (
        await db.execute(
            select(OrganizationRole).where(
                and_(
                    OrganizationRole.organization_id == org_id,
                    OrganizationRole.role_id == role_data.role_id,
                    OrganizationRole.deleted_at.is_(None),
                )
            )
        )
    ).scalars().first()
    if existing:
        raise HTTPException(status_code=400, detail="Role already bound to this organization")

    repo = BaseRepository(db, OrganizationRole)
    role = await repo.create({
        "name": role_data.name,
        "description": role_data.description,
        "organization_id": org_id,
        "role_id": role_data.role_id,
    })
    return OrganizationRoleResponse.model_validate(role)


# ── System Roles & Permissions (must be registered BEFORE /{role_id}) ───


@router.get("/system-roles", response_model=List[RoleDetailResponse])
async def list_system_roles(
    org_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> List[RoleDetailResponse]:
    """List all system roles."""
    stmt = (
        select(Role)
        .options(selectinload(Role.permissions))
        .where(Role.deleted_at.is_(None))
    )
    roles = (await db.execute(stmt)).scalars().all()
    return [
        RoleDetailResponse(
            id=r.id,
            name=r.name,
            description=r.description,
            is_system=r.is_system,
            is_default=r.is_default,
            created_at=r.created_at,
            permissions=[
                PermissionResponse.model_validate(p)
                for p in r.permissions
                if p.deleted_at is None
            ] if r.permissions else None,
        )
        for r in roles
    ]


@router.get("/permissions", response_model=List[PermissionResponse])
async def list_permissions(
    org_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> List[PermissionResponse]:
    """List all available permissions."""
    repo = PermissionRepository(db)
    permissions = await repo.read_multi()
    return [PermissionResponse.model_validate(p) for p in permissions]


@router.get("/{role_id}", response_model=OrganizationRoleDetailResponse)
async def get_org_role(
    org_id: int,
    role_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRoleDetailResponse:
    """Get organization role details."""
    stmt = (
        select(OrganizationRole)
        .options(selectinload(OrganizationRole.role).selectinload(Role.permissions))
        .where(
            and_(
                OrganizationRole.id == role_id,
                OrganizationRole.organization_id == org_id,
                OrganizationRole.deleted_at.is_(None),
            )
        )
    )
    role = (await db.execute(stmt)).scalars().first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    return _to_org_role_detail(role)


@router.patch("/{role_id}", response_model=OrganizationRoleResponse)
async def update_org_role(
    org_id: int,
    role_id: int,
    role_data: OrganizationRoleUpdate,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRoleResponse:
    """Update an organization role."""
    repo = BaseRepository(db, OrganizationRole)
    role = await repo.read(role_id)
    if not role or role.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Role not found")
    updated = await repo.update(role_id, role_data.model_dump(exclude_none=True))
    return OrganizationRoleResponse.model_validate(updated)


@router.delete("/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_org_role(
    org_id: int,
    role_id: int,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an organization role."""
    repo = BaseRepository(db, OrganizationRole)
    role = await repo.read(role_id)
    if not role or role.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Role not found")
    await repo.delete(role_id)
