"""Organization model - root tenant container."""

from typing import List, Optional

from sqlalchemy import String, Integer, Index, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Organization(BaseModel):
    """Organization (tenant) root container."""

    __tablename__ = "organizations"

    # Basic info
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Metadata
    logo_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Limits
    max_users: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    max_teams: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    max_projects: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    max_api_keys: Mapped[int] = mapped_column(Integer, default=1000, nullable=False)

    # Relationships
    members: Mapped[List["OrganizationMember"]] = relationship(
        "OrganizationMember",
        back_populates="organization",
        cascade="all, delete-orphan",
    )
    teams: Mapped[List["Team"]] = relationship(
        "Team",
        back_populates="organization",
        cascade="all, delete-orphan",
    )
    projects: Mapped[List["Project"]] = relationship(
        "Project",
        back_populates="organization",
        cascade="all, delete-orphan",
    )
    roles: Mapped[List["OrganizationRole"]] = relationship(
        "OrganizationRole",
        back_populates="organization",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_organization_slug_active", "slug", "deleted_at"),
        Index("idx_organization_name", "name"),
    )

    def __repr__(self) -> str:
        return f"<Organization(id={self.id}, name={self.name}, slug={self.slug})>"


class OrganizationMember(BaseModel):
    """User membership in an organization."""

    __tablename__ = "organization_members"

    # Foreign keys
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    role_id: Mapped[Optional[int]] = mapped_column(ForeignKey("organization_roles.id"), index=True, nullable=True)

    # Relationships
    user: Mapped["User"] = relationship("User", back_populates="org_memberships")
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="members"
    )
    role: Mapped[Optional["OrganizationRole"]] = relationship(
        "OrganizationRole", back_populates="members"
    )

    # Indexes
    __table_args__ = (
        Index("idx_org_member_user_org", "user_id", "organization_id", unique=True),
        Index("idx_org_member_org", "organization_id"),
    )

    def __repr__(self) -> str:
        return f"<OrganizationMember(user_id={self.user_id}, org_id={self.organization_id})>"
