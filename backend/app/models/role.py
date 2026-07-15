"""Role and Permission models for RBAC."""

from typing import List, Optional

from sqlalchemy import String, Enum, Index, Table, Column, ForeignKey, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


# Association table for role-permission relationship
role_permission_association = Table(
    "role_permission_associations",
    BaseModel.metadata,
    Column("role_id", Integer, ForeignKey("roles.id"), primary_key=True),
    Column("permission_id", Integer, ForeignKey("permissions.id"), primary_key=True),
    Index("idx_role_permission", "role_id", "permission_id"),
)


class Permission(BaseModel):
    """Permission model for fine-grained access control."""

    __tablename__ = "permissions"

    # Permission identity
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)

    # Resource and action (e.g., "alerts:create", "projects:delete")
    resource: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)

    # Relationships
    roles: Mapped[List["Role"]] = relationship(
        "Role",
        secondary=role_permission_association,
        back_populates="permissions",
    )

    # Indexes
    __table_args__ = (
        Index("idx_permission_resource_action", "resource", "action", unique=True),
    )

    def __repr__(self) -> str:
        return f"<Permission(id={self.id}, name={self.name}, resource={self.resource})>"


class Role(BaseModel):
    """Role model for RBAC."""

    __tablename__ = "roles"

    # Role identity
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    description: Mapped[str] = mapped_column(String(1000), nullable=False)

    # Role type
    is_system: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_default: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Relationships
    permissions: Mapped[List["Permission"]] = relationship(
        "Permission",
        secondary=role_permission_association,
        back_populates="roles",
    )
    org_roles: Mapped[List["OrganizationRole"]] = relationship(
        "OrganizationRole",
        back_populates="role",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Role(id={self.id}, name={self.name})>"


class OrganizationRole(BaseModel):
    """Organization-specific role assignment."""

    __tablename__ = "organization_roles"

    # Role identity
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Foreign keys
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True, nullable=False)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True, nullable=False)

    # Relationships
    organization: Mapped["Organization"] = relationship(
        "Organization", back_populates="roles"
    )
    role: Mapped["Role"] = relationship("Role", back_populates="org_roles")
    members: Mapped[List["OrganizationMember"]] = relationship(
        "OrganizationMember",
        back_populates="role",
        cascade="all, delete-orphan",
    )

    # Indexes
    __table_args__ = (
        Index("idx_org_role_org_id", "organization_id"),
        Index("idx_org_role_organization_role", "organization_id", "role_id", unique=True),
    )

    def __repr__(self) -> str:
        return f"<OrganizationRole(id={self.id}, org_id={self.organization_id}, role_id={self.role_id})>"
