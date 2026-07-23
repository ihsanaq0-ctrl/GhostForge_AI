"""RBAC and authorization utilities."""

import logging
from typing import Optional, Set, List
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, join, and_

from app.models import User, Organization, OrganizationMember, OrganizationRole, Permission, Role
from app.repositories.role import RoleRepository, PermissionRepository

logger = logging.getLogger(__name__)


class RBACManager:
    """Manager for role-based access control with database queries."""

    @staticmethod
    async def get_user_permissions(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
    ) -> Set[str]:
        """
        Get all permissions for a user in an organization.

        Query flow:
        - Get user's organization membership
        - Get user's role in that org
        - Aggregate all permissions from that role

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID

        Returns:
            Set of permission names (e.g., {"alerts:read", "projects:create"})
        """
        try:
            # Query: OrganizationMember.role_id -> Role.permissions
            stmt = select(Permission.action).join(
                Role, Role.id == OrganizationMember.role_id
            ).join(
                Permission, Role.permissions.contains(Permission)
            ).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.organization_id == organization_id,
                )
            )

            result = await session.execute(stmt)
            permissions = result.scalars().all()

            logger.debug(
                f"User {user_id} in org {organization_id} has permissions: {permissions}",
                extra={"user_id": user_id, "org_id": organization_id},
            )

            return set(permissions) if permissions else set()
        except Exception as e:
            logger.error(
                f"Error getting user permissions: {str(e)}",
                extra={"user_id": user_id, "org_id": organization_id},
            )
            return set()

    @staticmethod
    async def check_permission(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
        required_permission: str,
    ) -> bool:
        """
        Check if a user has a specific permission in an organization.

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID
            required_permission: The required permission (e.g., "alerts:create")

        Returns:
            True if user has permission, False otherwise
        """
        permissions = await RBACManager.get_user_permissions(
            session, user_id, organization_id
        )

        # Check exact match or wildcard (*:*)
        return required_permission in permissions or "*:*" in permissions

    @staticmethod
    async def check_role(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
        required_role: str,
    ) -> bool:
        """
        Check if a user has a specific role in an organization.

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID
            required_role: The required role name

        Returns:
            True if user has role, False otherwise
        """
        try:
            # Join chain: OrganizationMember.role_id → OrganizationRole.id
            #             → OrganizationRole.role_id → Role.id → Role.name
            stmt = select(Role.name).join(
                OrganizationRole, OrganizationRole.role_id == Role.id
            ).join(
                OrganizationMember, OrganizationMember.role_id == OrganizationRole.id
            ).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.organization_id == organization_id,
                )
            )

            result = await session.execute(stmt)
            role_name = result.scalars().first()

            return role_name == required_role
        except Exception as e:
            logger.error(
                f"Error checking role: {str(e)}",
                extra={"user_id": user_id, "org_id": organization_id, "role": required_role},
            )
            return False

    @staticmethod
    async def check_org_membership(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
    ) -> bool:
        """
        Check if a user is a member of an organization.

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID

        Returns:
            True if user is member, False otherwise
        """
        try:
            stmt = select(OrganizationMember).where(
                and_(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.deleted_at.is_(None),
                )
            )

            result = await session.execute(stmt)
            membership = result.scalars().first()

            return membership is not None
        except Exception as e:
            logger.error(
                f"Error checking org membership: {str(e)}",
                extra={"user_id": user_id, "org_id": organization_id},
            )
            return False

    @staticmethod
    async def is_organization_admin(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
    ) -> bool:
        """
        Check if a user is an admin of an organization.

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID

        Returns:
            True if user is organization admin, False otherwise
        """
        return await RBACManager.check_role(
            session, user_id, organization_id, "Organization Admin"
        )

    @staticmethod
    def is_superuser(user: User) -> bool:
        """
        Check if a user is a superuser.

        Args:
            user: The user object

        Returns:
            True if user is superuser, False otherwise
        """
        return user.is_superuser if user else False


class TenantIsolationManager:
    """Manager for enforcing tenant isolation."""

    @staticmethod
    async def verify_org_access(
        session: AsyncSession,
        user_id: int,
        organization_id: int,
    ) -> bool:
        """
        Verify that a user has access to an organization.

        Args:
            session: Database session
            user_id: The user ID
            organization_id: The organization ID

        Returns:
            True if user has access, False otherwise
        """
        return await RBACManager.check_org_membership(session, user_id, organization_id)

    @staticmethod
    async def verify_resource_ownership(
        session: AsyncSession,
        user_id: int,
        resource_organization_id: int,
    ) -> bool:
        """
        Verify that a user's organization owns a resource.

        Args:
            session: Database session
            user_id: The user ID
            resource_organization_id: The resource's organization ID

        Returns:
            True if user's org owns resource, False otherwise
        """
        return await TenantIsolationManager.verify_org_access(
            session,
            user_id,
            resource_organization_id,
        )


# System roles
SYSTEM_ROLES = {
    "Super Admin": {
        "description": "Platform super administrator",
        "permissions": {"*:*"},
    },
    "Organization Admin": {
        "description": "Organization administrator",
        "permissions": {
            "organizations:manage",
            "users:invite",
            "users:manage",
            "teams:manage",
            "projects:manage",
            "roles:manage",
            "audit:view",
        },
    },
    "SOC Manager": {
        "description": "SOC operations manager",
        "permissions": {
            "alerts:read",
            "alerts:triage",
            "incidents:create",
            "incidents:manage",
            "agents:view",
            "reports:create",
        },
    },
    "Security Analyst": {
        "description": "Security operations analyst",
        "permissions": {
            "alerts:read",
            "incidents:read",
            "indicators:read",
            "reports:view",
        },
    },
    "DFIR Analyst": {
        "description": "Digital forensics and incident response analyst",
        "permissions": {
            "incidents:create",
            "incidents:manage",
            "forensics:execute",
            "evidence:collect",
            "reports:create",
        },
    },
    "Red Team Operator": {
        "description": "Red team operations operator",
        "permissions": {
            "simulations:create",
            "simulations:manage",
            "reconnaissance:execute",
            "attacks:execute",
            "reports:create",
        },
    },
    "Read Only": {
        "description": "Read-only access",
        "permissions": {
            "alerts:read",
            "incidents:read",
            "reports:view",
            "audit:view",
        },
    },
}


# Permission definitions
PERMISSIONS_REGISTRY = {
    # Alerts
    "alerts:create": "Create new alert",
    "alerts:read": "View alerts",
    "alerts:update": "Update alert",
    "alerts:delete": "Delete alert",
    "alerts:triage": "Triage and assign alerts",
    # Incidents
    "incidents:create": "Create new incident",
    "incidents:read": "View incidents",
    "incidents:update": "Update incident",
    "incidents:manage": "Manage incidents (assign, escalate)",
    "incidents:close": "Close incident",
    # Indicators
    "indicators:create": "Create indicator",
    "indicators:read": "View indicators",
    "indicators:manage": "Manage indicators",
    # Projects
    "projects:create": "Create project",
    "projects:read": "View project",
    "projects:update": "Update project",
    "projects:delete": "Delete project",
    "projects:manage": "Manage project members",
    # Organizations
    "organizations:read": "View organization",
    "organizations:manage": "Manage organization",
    # Users
    "users:invite": "Invite users to organization",
    "users:manage": "Manage users",
    "users:disable": "Disable user accounts",
    # Teams
    "teams:create": "Create team",
    "teams:manage": "Manage teams",
    "teams:delete": "Delete team",
    # Roles
    "roles:create": "Create role",
    "roles:manage": "Manage roles",
    "roles:delete": "Delete role",
    # Audit
    "audit:view": "View audit logs",
    "audit:export": "Export audit logs",
    # Agents
    "agents:view": "View agents",
    "agents:manage": "Manage agents",
    "agents:execute": "Execute agent tasks",
    # Reports
    "reports:create": "Create reports",
    "reports:view": "View reports",
    "reports:delete": "Delete reports",
    # Forensics
    "forensics:execute": "Execute forensic operations",
    "evidence:collect": "Collect evidence",
    # Simulations
    "simulations:create": "Create simulations",
    "simulations:manage": "Manage simulations",
    "simulations:execute": "Execute simulations",
    # Reconnaissance
    "reconnaissance:execute": "Execute reconnaissance",
    # Attacks
    "attacks:execute": "Execute authorized attacks",
}
