"""Integration tests for RBAC — specifically is_organization_admin / check_role.

These tests verify the corrected 3-table join in check_role() after the bug fix:
the old code joined OrganizationMember.role_id == Role.id directly, skipping
OrganizationRole. These tests prove the corrected join actually resolves roles.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert

from app.core.rbac import RBACManager
from app.models import User, Organization, Role, OrganizationRole, OrganizationMember


@pytest.mark.asyncio
class TestRBAC:
    """Tests for RBACManager.check_role() and is_organization_admin()."""

    async def _create_admin_chain(self, db: AsyncSession, user: User) -> tuple:
        """Create a full Organization → Role → OrganizationRole → OrganizationMember chain.

        Args:
            db: Database session
            user: The user to link (must already be in the DB)

        Returns:
            (org_id, role_name)
        """
        from app.repositories import OrganizationRepository, RoleRepository

        org = await OrganizationRepository(db).create({
            "name": "RBAC Test Org",
            "slug": "rbac-test-org",
            "description": "Org for RBAC testing",
            "max_users": 100,
        })

        admin_role = await RoleRepository(db).create({
            "name": "Organization Admin",
            "description": "Can manage org settings",
        })

        await db.execute(
            insert(OrganizationRole).values(
                name="Organization Admin",
                description="Org role for Organization Admin",
                organization_id=org.id,
                role_id=admin_role.id,
            )
        )
        await db.commit()

        result = await db.execute(
            select(OrganizationRole).where(
                OrganizationRole.organization_id == org.id,
                OrganizationRole.role_id == admin_role.id,
            )
        )
        org_role = result.scalars().first()

        member = OrganizationMember(
            user_id=user.id,
            organization_id=org.id,
            role_id=org_role.id,
        )
        db.add(member)
        await db.commit()

        return (org.id, "Organization Admin")

    async def _add_member_with_role(
        self, db: AsyncSession, user: User, org_id: int, role_name: str
    ) -> None:
        """Add a user to an org with a given role name."""
        from app.repositories import RoleRepository

        role = await RoleRepository(db).create({
            "name": role_name,
            "description": f"Role {role_name}",
        })

        await db.execute(
            insert(OrganizationRole).values(
                name=role_name,
                description=f"Org role for {role_name}",
                organization_id=org_id,
                role_id=role.id,
            )
        )
        await db.commit()

        result = await db.execute(
            select(OrganizationRole).where(
                OrganizationRole.organization_id == org_id,
                OrganizationRole.role_id == role.id,
            )
        )
        org_role = result.scalars().first()

        member = OrganizationMember(
            user_id=user.id,
            organization_id=org_id,
            role_id=org_role.id,
        )
        db.add(member)
        await db.commit()

    async def test_is_organization_admin_returns_true(
        self, db: AsyncSession, test_user: User
    ):
        """Prove the corrected join resolves an org admin correctly."""
        org_id, _ = await self._create_admin_chain(db, test_user)

        is_admin = await RBACManager.is_organization_admin(db, test_user.id, org_id)
        assert is_admin is True, (
            f"User with role 'Organization Admin' should be admin. Got {is_admin}"
        )

    async def test_is_organization_admin_returns_false_for_non_admin(
        self, db: AsyncSession, test_user: User
    ):
        """A user with a non-admin role should NOT be admin.

        Uses the same org that has an admin, but test_user gets 'Analyst'
        instead.
        """
        # First create the org and an admin member (different user)
        from app.repositories import UserRepository

        admin_user = await UserRepository(db).create({
            "email": "admin2@test.com",
            "username": "admin2",
            "full_name": "Admin Two",
            "is_active": True,
            "password_hash": "hash",
        })

        org_id, _ = await self._create_admin_chain(db, admin_user)

        # Now add test_user to the same org with role "Analyst"
        await self._add_member_with_role(db, test_user, org_id, "Analyst")

        # Admin user should still be admin
        is_admin = await RBACManager.is_organization_admin(db, admin_user.id, org_id)
        assert is_admin is True, "Admin user should still be admin"

        # test_user (Analyst) should NOT be admin
        is_analyst_admin = await RBACManager.is_organization_admin(db, test_user.id, org_id)
        assert is_analyst_admin is False, (
            f"Analyst should not be admin. Got {is_analyst_admin}"
        )

    async def test_is_organization_admin_no_membership(
        self, db: AsyncSession, test_user: User
    ):
        """A user with no org membership at all should not be admin."""
        from app.repositories import OrganizationRepository

        org = await OrganizationRepository(db).create({
            "name": "Empty Org",
            "slug": "empty-org",
            "max_users": 100,
        })

        # test_user is not a member of this org
        is_admin = await RBACManager.is_organization_admin(db, test_user.id, org.id)
        assert is_admin is False

    async def test_check_role_correct_resolution(
        self, db: AsyncSession
    ):
        """Direct test of check_role() with the corrected 3-table join."""
        from app.repositories import UserRepository, OrganizationRepository, RoleRepository

        user = await UserRepository(db).create({
            "email": "soclead@test.com",
            "username": "socleadrole",
            "full_name": "SOC Lead",
            "is_active": True,
            "password_hash": "hash",
        })

        org = await OrganizationRepository(db).create({
            "name": "SOC Org",
            "slug": "soc-org",
            "max_users": 100,
        })

        soc_role = await RoleRepository(db).create({
            "name": "SOC Lead",
            "description": "SOC team lead",
        })

        await db.execute(
            insert(OrganizationRole).values(
                name="SOC Lead",
                description="Org role",
                organization_id=org.id,
                role_id=soc_role.id,
            )
        )
        await db.commit()

        result = await db.execute(
            select(OrganizationRole).where(
                OrganizationRole.organization_id == org.id,
                OrganizationRole.role_id == soc_role.id,
            )
        )
        org_role = result.scalars().first()

        db.add(OrganizationMember(
            user_id=user.id,
            organization_id=org.id,
            role_id=org_role.id,
        ))
        await db.commit()

        # Now test check_role directly
        has_role = await RBACManager.check_role(db, user.id, org.id, "SOC Lead")
        assert has_role is True, f"check_role should return True for SOC Lead, got {has_role}"

        has_wrong_role = await RBACManager.check_role(db, user.id, org.id, "Analyst")
        assert has_wrong_role is False, f"check_role should return False for Analyst, got {has_wrong_role}"
