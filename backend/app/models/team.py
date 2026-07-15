"""Team model for group collaboration."""

from typing import List, Optional

from sqlalchemy import String, Integer, Index, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Team(BaseModel):
    """Team model for organizing users within an organization."""

    __tablename__ = "teams"

    # Team identity
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Organization relationship
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)

    # Team properties
    max_members: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="teams"
    )
    members: Mapped[List["TeamMember"]] = relationship(
        "TeamMember",
        back_populates="team",
        cascade="all, delete-orphan",
    )
    projects: Mapped[List["Project"]] = relationship(
        "Project",
        back_populates="team",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_team_org_slug", "organization_id", "slug", unique=True),
        Index("idx_team_organization", "organization_id"),
    )

    def __repr__(self) -> str:
        return f"<Team(id={self.id}, name={self.name}, org_id={self.organization_id})>"


class TeamMember(BaseModel):
    """User membership in a team."""

    __tablename__ = "team_members"

    # Foreign keys
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True, nullable=False)

    # Member role (owner, manager, member)
    role: Mapped[str] = mapped_column(String(50), default="member", nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="team_memberships")
    team: Mapped["Team"] = relationship("Team", back_populates="members")

    # Indexes
    __table_args__ = (
        Index("idx_team_member_user_team", "user_id", "team_id", unique=True),
        Index("idx_team_member_team", "team_id"),
    )

    def __repr__(self) -> str:
        return f"<TeamMember(user_id={self.user_id}, team_id={self.team_id})>"
