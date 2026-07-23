"""Teams API routes — CRUD + member management."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.team import (
    TeamCreate, TeamUpdate, TeamResponse, TeamDetailResponse,
    TeamMemberResponse, TeamMemberDetailResponse, TeamMemberAddRequest, TeamMemberUpdateRequest,
)
from app.dependencies import get_db, get_auth_context, require_org_admin, require_org_access
from app.models import Team, TeamMember, User
from app.repositories import BaseRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations/{org_id}/teams", tags=["teams"])


def _team_to_detail(team: Team, members_count: int = 0) -> TeamDetailResponse:
    return TeamDetailResponse(
        id=team.id, name=team.name, slug=team.slug,
        description=team.description, organization_id=team.organization_id,
        max_members=team.max_members, is_default=team.is_default,
        created_at=team.created_at, members_count=members_count,
    )


@router.get("", response_model=List[TeamResponse])
async def list_teams(
    org_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
) -> List[TeamResponse]:
    """List teams in an organization."""
    repo = BaseRepository(db, Team)
    teams = await repo.read_multi(skip=skip, limit=limit, filters={"organization_id": org_id})
    return [TeamResponse.model_validate(t) for t in teams]


@router.post("", response_model=TeamResponse, status_code=status.HTTP_201_CREATED)
async def create_team(
    org_id: int,
    team_data: TeamCreate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamResponse:
    """Create a new team in an organization."""
    repo = BaseRepository(db, Team)
    team = await repo.create({**team_data.model_dump(), "organization_id": org_id})
    return TeamResponse.model_validate(team)


@router.get("/{team_id}", response_model=TeamDetailResponse)
async def get_team(
    org_id: int,
    team_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> TeamDetailResponse:
    """Get team details with member count."""
    repo = BaseRepository(db, Team)
    team = await repo.read(team_id)
    if not team or team.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Team not found")
    return _team_to_detail(team, members_count=len(team.members) if hasattr(team, 'members') else 0)


@router.patch("/{team_id}", response_model=TeamResponse)
async def update_team(
    org_id: int,
    team_id: int,
    team_data: TeamUpdate,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamResponse:
    """Update a team."""
    repo = BaseRepository(db, Team)
    team = await repo.read(team_id)
    if not team or team.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Team not found")
    updated = await repo.update(team_id, team_data.model_dump(exclude_none=True))
    return TeamResponse.model_validate(updated)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    org_id: int,
    team_id: int,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a team."""
    repo = BaseRepository(db, Team)
    team = await repo.read(team_id)
    if not team or team.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Team not found")
    await repo.soft_delete(team_id)


# ── Team Members ────────────────────────────────────────────────────────


@router.get("/{team_id}/members", response_model=List[TeamMemberDetailResponse])
async def list_team_members(
    org_id: int,
    team_id: int,
    auth_context: dict = Depends(get_auth_context),
    db: AsyncSession = Depends(get_db),
) -> List[TeamMemberDetailResponse]:
    """List members of a team."""
    repo = BaseRepository(db, TeamMember)
    members = await repo.read_multi(filters={"team_id": team_id})
    results = []
    for m in members:
        user_repo = BaseRepository(db, User)
        user = await user_repo.read(m.user_id)
        results.append(TeamMemberDetailResponse(
            id=m.id, user_id=m.user_id, team_id=m.team_id,
            role=m.role, created_at=m.created_at,
            user_email=user.email if user else None,
            user_full_name=user.full_name if user else None,
        ))
    return results


@router.post("/{team_id}/members", response_model=TeamMemberResponse, status_code=status.HTTP_201_CREATED)
async def add_team_member(
    org_id: int,
    team_id: int,
    member_data: TeamMemberAddRequest,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    """Add a member to a team."""
    repo = BaseRepository(db, TeamMember)
    member = await repo.create({
        "user_id": member_data.user_id,
        "team_id": team_id,
        "role": member_data.role,
    })
    return TeamMemberResponse.model_validate(member)


@router.patch("/{team_id}/members/{user_id}", response_model=TeamMemberResponse)
async def update_team_member(
    org_id: int,
    team_id: int,
    user_id: int,
    member_data: TeamMemberUpdateRequest,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    """Update a team member's role."""
    repo = BaseRepository(db, TeamMember)
    members = await repo.read_multi(filters={"team_id": team_id, "user_id": user_id})
    if not members:
        raise HTTPException(status_code=404, detail="Member not found")
    updated = await repo.update(members[0].id, {"role": member_data.role})
    return TeamMemberResponse.model_validate(updated)


@router.delete("/{team_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_team_member(
    org_id: int,
    team_id: int,
    user_id: int,
    auth_context: dict = Depends(require_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a member from a team."""
    repo = BaseRepository(db, TeamMember)
    members = await repo.read_multi(filters={"team_id": team_id, "user_id": user_id})
    if not members:
        raise HTTPException(status_code=404, detail="Member not found")
    await repo.soft_delete(members[0].id)
