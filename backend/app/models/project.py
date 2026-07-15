"""Project and Environment models for organizing work."""

from typing import List, Optional

from sqlalchemy import String, Integer, Index, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Project(BaseModel):
    """Project model for organizing security work."""

    __tablename__ = "projects"

    # Project identity
    name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Organization and team relationship
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id"), index=True, nullable=True)

    # Project properties
    project_type: Mapped[str] = mapped_column(
        String(50),
        default="purple_team",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(String(50), default="active", nullable=False, index=True)

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="projects"
    )
    team: Mapped[Optional["Team"]] = relationship("Team", back_populates="projects")
    environments: Mapped[List["Environment"]] = relationship(
        "Environment",
        back_populates="project",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_project_org_slug", "organization_id", "slug", unique=True),
        Index("idx_project_organization", "organization_id"),
        Index("idx_project_team", "team_id"),
        Index("idx_project_status", "status"),
    )

    def __repr__(self) -> str:
        return f"<Project(id={self.id}, name={self.name}, org_id={self.organization_id})>"


class Environment(BaseModel):
    """Environment model for deployment targets."""

    __tablename__ = "environments"

    # Environment identity
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)

    # Project relationship
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True, nullable=False)

    # Environment properties
    environment_type: Mapped[str] = mapped_column(
        String(50),
        default="development",
        nullable=False,
    )

    # Configuration
    config_data: Mapped[Optional[str]] = mapped_column(String(5000), nullable=True)
    secrets_encrypted: Mapped[bool] = mapped_column(default=True, nullable=False)

    # Relationships
    project: Mapped["Project"] = relationship(
        "Project", back_populates="environments"
    )

    # Indexes
    __table_args__ = (
        Index("idx_environment_project_slug", "project_id", "slug", unique=True),
        Index("idx_environment_project", "project_id"),
        Index("idx_environment_type", "environment_type"),
    )

    def __repr__(self) -> str:
        return f"<Environment(id={self.id}, name={self.name}, project_id={self.project_id})>"
