"""Assign admin@test.com to a default organization.

Run with: python assign_admin_org.py
Connects to the real PostgreSQL database via AsyncSessionLocal.
Creates a "Default Org" if it doesn't exist, then ensures
admin@test.com is a member of it.
"""
import asyncio
import sys
import os

# Ensure we can import from the app package
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


async def main():
    from app.db.session import AsyncSessionLocal
    from app.repositories import UserRepository, OrganizationRepository, OrganizationMemberRepository

    async with AsyncSessionLocal() as session:
        user_repo = UserRepository(session)
        org_repo = OrganizationRepository(session)
        om_repo = OrganizationMemberRepository(session)

        # Find admin user
        user = await user_repo.get_by_email("admin@test.com")
        if not user:
            print("ERROR: admin@test.com not found in database.")
            print("Register this user first via the frontend at http://localhost:3000/register")
            return

        print(f"Found user: {user.email} (id={user.id})")

        # Find or create Default Org
        from sqlalchemy import select
        from app.models.organization import Organization

        result = await session.execute(
            select(Organization).where(Organization.slug == "default-org")
        )
        org = result.scalars().first()

        if not org:
            from app.repositories import OrganizationRepository
            org_repo = OrganizationRepository(session)
            org = await org_repo.create({
                "name": "Default Org",
                "slug": "default-org",
                "description": "Default organization for development",
                "max_users": 1000,
                "max_teams": 50,
                "max_projects": 100,
            })
            print(f"Created Default Org (id={org.id})")
        else:
            print(f"Found Default Org (id={org.id})")

        # Resolve Organization Admin role + OrgRole binding
        from app.models.role import OrganizationRole, Role

        role_result = await session.execute(
            select(Role).where(Role.name == "Organization Admin")
        )
        admin_role = role_result.scalars().first()
        if not admin_role:
            admin_role = Role(
                name="Organization Admin",
                description="Organization administrator",
                is_system=True,
            )
            session.add(admin_role)
            await session.flush()

        org_role_result = await session.execute(
            select(OrganizationRole).where(
                OrganizationRole.organization_id == org.id,
                OrganizationRole.role_id == admin_role.id,
                OrganizationRole.deleted_at.is_(None),
            )
        )
        org_role = org_role_result.scalars().first()
        if not org_role:
            org_role = OrganizationRole(
                name="Organization Admin",
                organization_id=org.id,
                role_id=admin_role.id,
            )
            session.add(org_role)
            await session.flush()

        # Check membership
        from app.models.organization import OrganizationMember

        result = await session.execute(
            select(OrganizationMember).where(
                OrganizationMember.user_id == user.id,
                OrganizationMember.organization_id == org.id,
                OrganizationMember.deleted_at.is_(None),
            )
        )
        membership = result.scalars().first()

        if not membership:
            await om_repo.create({
                "user_id": user.id,
                "organization_id": org.id,
                "role_id": org_role.id,
            })
            print(f"Added {user.email} to Default Org with Organization Admin role")
        elif membership.role_id is None:
            membership.role_id = org_role.id
            await session.commit()
            print(f"Assigned Organization Admin role to {user.email} in Default Org")
        else:
            print(f"{user.email} is already a member of Default Org (role_id={membership.role_id})")

        # Also add a rules of engagement entry for development
        from app.models.rules_of_engagement import RuleOfEngagement
        result = await session.execute(
            select(RuleOfEngagement).where(
                RuleOfEngagement.organization_id == org.id,
                RuleOfEngagement.target == "10.0.0.0/8",
                RuleOfEngagement.deleted_at.is_(None),
            )
        )
        roe = result.scalars().first()
        if not roe:
            from app.repositories.rules_of_engagement import RuleOfEngagementRepository
            roe_repo = RuleOfEngagementRepository(session)
            await roe_repo.create_rule({
                "organization_id": org.id,
                "target": "10.0.0.0/8",
                "target_type": "cidr",
                "is_active": True,
            })
            print("Added Rules of Engagement entry: 10.0.0.0/8")
        else:
            print("Rules of Engagement entry already exists")

        print("\nAdmin user assigned to Default Org successfully")


if __name__ == "__main__":
    asyncio.run(main())
