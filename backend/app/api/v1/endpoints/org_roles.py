"""Organization Role management API routes."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.role import (
    OrganizationRoleCreate, OrganizationRoleUpdate,
    OrganizationRoleResponse, OrganizationRoleDetailResponse,
    RoleResponse, RoleDetailResponse, PermissionResponse,
)
from app.dependencies import get_db, get_auth_context, require_org_admin
from app.models import OrganizationRole, Role, Permission
from app.repositories import BaseRepository, RoleRepository, PermissionRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations/{org_id}/roles", tags=["organization-roles"])


@router.get("", response_model=List[OrganizationRoleDetailResponse])
async def list_org_roles(
    org_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[OrganizationRoleDetailResponse]:
    """List roles in an organization."""
    repo = BaseRepository(db, OrganizationRole)
    roles = await repo.read_multi(filters={"organization_id": org_id})
    results = []
    for r in roles:
        results.append(OrganizationRoleDetailResponse(
            id=r.id, name=r.name, description=r.description,
            organization_id=r.organization_id, role_id=r.role_id,
            created_at=r.created_at,
            role_name=r.role.name if r.role else None,
            permissions=[PermissionResponse.model_validate(p) for p in r.role.permissions] if r.role and r.role.permissions else None,
        ))
    return results


@router.post("", response_model=OrganizationRoleResponse, status_code=status.HTTP_201_CREATED)
async def create_org_role(
    org_id: int,
    role_data: OrganizationRoleCreate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRoleResponse:
    """Create a new role binding in an organization."""
    repo = BaseRepository(db, OrganizationRole)
    role = await repo.create({
        "name": role_data.name,
        "description": role_data.description,
        "organization_id": org_id,
        "role_id": role_data.role_id,
    })
    return OrganizationRoleResponse.model_validate(role)


@router.get("/{role_id}", response_model=OrganizationRoleDetailResponse)
async def get_org_role(
    org_id: int,
    role_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> OrganizationRoleDetailResponse:
    """Get organization role details."""
    repo = BaseRepository(db, OrganizationRole)
    role = await repo.read(role_id)
    if not role or role.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Role not found")
    return OrganizationRoleDetailResponse(
        id=role.id, name=role.name, description=role.description,
        organization_id=role.organization_id, role_id=role.role_id,
        created_at=role.created_at,
        role_name=role.role.name if role.role else None,
        permissions=[PermissionResponse.model_validate(p) for p in role.role.permissions] if role.role and role.role.permissions else None,
    )


@router.patch("/{role_id}", response_model=OrganizationRoleResponse)
async def update_org_role(
    org_id: int,
    role_id: int,
    role_data: OrganizationRoleUpdate,
    auth_context: dict = Depends(require_org_admin),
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
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an organization role."""
    repo = BaseRepository(db, OrganizationRole)
    role = await repo.read(role_id)
    if not role or role.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Role not found")
    await repo.soft_delete(role_id)


# ── System Roles (for superusers) ───────────────────────────────────────


@router.get("/system-roles", response_model=List[RoleDetailResponse])
async def list_system_roles(
    org_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[RoleDetailResponse]:
    """List all system roles."""
    repo = RoleRepository(db)
    roles = await repo.read_multi()
    results = []
    for r in roles:
        results.append(RoleDetailResponse(
            id=r.id, name=r.name, description=r.description,
            is_system=r.is_system, is_default=r.is_default,
            created_at=r.created_at,
            permissions=[PermissionResponse.model_validate(p) for p in r.permissions] if r.permissions else None,
        ))
    return results


# ── Permissions ─────────────────────────────────────────────────────────


@router.get("/permissions", response_model=List[PermissionResponse])
async def list_permissions(
    org_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[PermissionResponse]:
    """List all available permissions."""
    repo = PermissionRepository(db)
    permissions = await repo.read_multi()
    return [PermissionResponse.model_validate(p) for p in permissions]
