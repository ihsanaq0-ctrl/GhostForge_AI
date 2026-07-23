"""Projects API routes — CRUD + environment management."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.project import (
    ProjectCreate, ProjectUpdate, ProjectResponse, ProjectDetailResponse,
    EnvironmentCreate, EnvironmentUpdate, EnvironmentResponse, EnvironmentDetailResponse,
)
from app.dependencies import get_db, get_auth_context, require_org_admin, require_org_access
from app.models import Project, Environment
from app.repositories import BaseRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations/{org_id}/projects", tags=["projects"])


@router.get("", response_model=List[ProjectResponse])
async def list_projects(
    org_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    status: str = Query("", description="Filter by status: active, archived, inactive"),
) -> List[ProjectResponse]:
    """List projects in an organization."""
    filters: dict = {"organization_id": org_id}
    if status:
        filters["status"] = status
    repo = BaseRepository(db, Project)
    projects = await repo.read_multi(skip=skip, limit=limit, filters=filters)
    return [ProjectResponse.model_validate(p) for p in projects]


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    org_id: int,
    project_data: ProjectCreate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Create a new project in an organization."""
    repo = BaseRepository(db, Project)
    project = await repo.create({**project_data.model_dump(), "organization_id": org_id})
    return ProjectResponse.model_validate(project)


@router.get("/{project_id}", response_model=ProjectDetailResponse)
async def get_project(
    org_id: int,
    project_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> ProjectDetailResponse:
    """Get project details with environment count."""
    repo = BaseRepository(db, Project)
    project = await repo.read(project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")
    return ProjectDetailResponse(
        id=project.id, name=project.name, slug=project.slug,
        description=project.description, organization_id=project.organization_id,
        team_id=project.team_id, project_type=project.project_type,
        status=project.status, created_at=project.created_at,
        environments_count=len(project.environments) if hasattr(project, 'environments') else 0,
    )


@router.patch("/{project_id}", response_model=ProjectResponse)
async def update_project(
    org_id: int,
    project_id: int,
    project_data: ProjectUpdate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    """Update a project."""
    repo = BaseRepository(db, Project)
    project = await repo.read(project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")
    updated = await repo.update(project_id, project_data.model_dump(exclude_none=True))
    return ProjectResponse.model_validate(updated)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    org_id: int,
    project_id: int,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a project."""
    repo = BaseRepository(db, Project)
    project = await repo.read(project_id)
    if not project or project.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Project not found")
    await repo.soft_delete(project_id)


# ── Environments ────────────────────────────────────────────────────────


@router.get("/{project_id}/environments", response_model=List[EnvironmentResponse])
async def list_environments(
    org_id: int,
    project_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[EnvironmentResponse]:
    """List environments for a project."""
    repo = BaseRepository(db, Environment)
    envs = await repo.read_multi(filters={"project_id": project_id})
    return [EnvironmentResponse.model_validate(e) for e in envs]


@router.post("/{project_id}/environments", response_model=EnvironmentResponse, status_code=status.HTTP_201_CREATED)
async def create_environment(
    org_id: int,
    project_id: int,
    env_data: EnvironmentCreate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> EnvironmentResponse:
    """Create a new environment for a project."""
    repo = BaseRepository(db, Environment)
    env = await repo.create({**env_data.model_dump(), "project_id": project_id})
    return EnvironmentResponse.model_validate(env)


@router.patch("/{project_id}/environments/{env_id}", response_model=EnvironmentResponse)
async def update_environment(
    org_id: int,
    project_id: int,
    env_id: int,
    env_data: EnvironmentUpdate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> EnvironmentResponse:
    """Update an environment."""
    repo = BaseRepository(db, Environment)
    env = await repo.read(env_id)
    if not env or env.project_id != project_id:
        raise HTTPException(status_code=404, detail="Environment not found")
    updated = await repo.update(env_id, env_data.model_dump(exclude_none=True))
    return EnvironmentResponse.model_validate(updated)


@router.delete("/{project_id}/environments/{env_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_environment(
    org_id: int,
    project_id: int,
    env_id: int,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete an environment."""
    repo = BaseRepository(db, Environment)
    env = await repo.read(env_id)
    if not env or env.project_id != project_id:
        raise HTTPException(status_code=404, detail="Environment not found")
    await repo.soft_delete(env_id)
