"""Teams API routes — CRUD + member management."""

import logging
from typing import List

from fastapi import APIRouter, HTTPException, status, Depends, Query
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.schemas.team import (
    TeamCreate, TeamUpdate, TeamResponse, TeamDetailResponse,
    TeamMemberResponse, TeamMemberDetailResponse, TeamMemberAddRequest, TeamMemberUpdateRequest,
)
from app.dependencies import (
    get_db,
    require_path_org_access,
    require_path_org_admin,
)
from app.dependencies.auth import AuthContext
from app.models import Team, TeamMember, User, OrganizationMember
from app.repositories import BaseRepository

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/organizations/{org_id}/teams", tags=["teams"])


async def _get_org_team(db: AsyncSession, org_id: int, team_id: int) -> Team:
    """Fetch an active team scoped to ``org_id`` or raise 404."""
    repo = BaseRepository(db, Team)
    team = await repo.read(team_id)
    if not team or team.organization_id != org_id:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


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
    ctx: AuthContext = Depends(require_path_org_access),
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
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamResponse:
    """Create a new team in an organization."""
    existing = (
        await db.execute(
            select(Team).where(
                and_(
                    Team.organization_id == org_id,
                    Team.slug == team_data.slug,
                    Team.deleted_at.is_(None),
                )
            )
        )
    ).scalars().first()
    if existing:
        raise HTTPException(status_code=400, detail="Team slug already exists in organization")

    repo = BaseRepository(db, Team)
    team = await repo.create({**team_data.model_dump(), "organization_id": org_id})
    return TeamResponse.model_validate(team)


@router.get("/{team_id}", response_model=TeamDetailResponse)
async def get_team(
    org_id: int,
    team_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> TeamDetailResponse:
    """Get team details with member count."""
    stmt = (
        select(Team)
        .options(selectinload(Team.members))
        .where(
            and_(
                Team.id == team_id,
                Team.organization_id == org_id,
                Team.deleted_at.is_(None),
            )
        )
    )
    team = (await db.execute(stmt)).scalars().first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    active_members = [m for m in team.members if m.deleted_at is None]
    return _team_to_detail(team, members_count=len(active_members))


@router.patch("/{team_id}", response_model=TeamResponse)
async def update_team(
    org_id: int,
    team_id: int,
    team_data: TeamUpdate,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamResponse:
    """Update a team."""
    await _get_org_team(db, org_id, team_id)
    repo = BaseRepository(db, Team)
    updated = await repo.update(team_id, team_data.model_dump(exclude_none=True))
    return TeamResponse.model_validate(updated)


@router.delete("/{team_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_team(
    org_id: int,
    team_id: int,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a team."""
    await _get_org_team(db, org_id, team_id)
    repo = BaseRepository(db, Team)
    await repo.delete(team_id)


# ── Team Members ────────────────────────────────────────────────────────


@router.get("/{team_id}/members", response_model=List[TeamMemberDetailResponse])
async def list_team_members(
    org_id: int,
    team_id: int,
    ctx: AuthContext = Depends(require_path_org_access),
    db: AsyncSession = Depends(get_db),
) -> List[TeamMemberDetailResponse]:
    """List members of a team."""
    await _get_org_team(db, org_id, team_id)
    stmt = (
        select(TeamMember, User)
        .outerjoin(User, and_(User.id == TeamMember.user_id, User.deleted_at.is_(None)))
        .where(
            and_(
                TeamMember.team_id == team_id,
                TeamMember.deleted_at.is_(None),
            )
        )
    )
    rows = (await db.execute(stmt)).all()
    return [
        TeamMemberDetailResponse(
            id=m.id,
            user_id=m.user_id,
            team_id=m.team_id,
            role=m.role,
            created_at=m.created_at,
            user_email=user.email if user else None,
            user_full_name=user.full_name if user else None,
        )
        for m, user in rows
    ]


@router.post("/{team_id}/members", response_model=TeamMemberResponse, status_code=status.HTTP_201_CREATED)
async def add_team_member(
    org_id: int,
    team_id: int,
    member_data: TeamMemberAddRequest,
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    """Add a member to a team."""
    await _get_org_team(db, org_id, team_id)

    # Target user must be an active member of this organization
    org_member = (
        await db.execute(
            select(OrganizationMember).where(
                and_(
                    OrganizationMember.user_id == member_data.user_id,
                    OrganizationMember.organization_id == org_id,
                    OrganizationMember.deleted_at.is_(None),
                )
            )
        )
    ).scalars().first()
    if not org_member:
        raise HTTPException(status_code=404, detail="User is not a member of this organization")

    repo = BaseRepository(db, TeamMember)
    existing = await repo.read_multi(filters={"team_id": team_id, "user_id": member_data.user_id})
    if existing:
        raise HTTPException(status_code=400, detail="User is already a member of this team")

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
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> TeamMemberResponse:
    """Update a team member's role."""
    await _get_org_team(db, org_id, team_id)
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
    _org_id_verified: int = Depends(require_path_org_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove a member from a team."""
    await _get_org_team(db, org_id, team_id)
    repo = BaseRepository(db, TeamMember)
    members = await repo.read_multi(filters={"team_id": team_id, "user_id": user_id})
    if not members:
        raise HTTPException(status_code=404, detail="Member not found")
    await repo.delete(members[0].id)
