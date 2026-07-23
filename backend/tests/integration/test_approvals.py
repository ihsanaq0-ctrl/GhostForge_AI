"""Integration tests for approval workflow endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, insert

from app.services.approval import ApprovalService
from app.core.security import jwt_manager
from app.models import Organization, Role, OrganizationRole, OrganizationMember


@pytest.mark.asyncio
class SharedFixtures:
    """Shared helper methods for approval tests — NOT a test class."""

    async def _create_org_role_chain(
        self, db: AsyncSession, user_id: int, role_name: str, suffix: str
    ) -> tuple:
        """Create the full Organization → Role → OrganizationRole → OrganizationMember chain.

        Returns (org_id, role_name) for use with approve/deny calls.
        """
        from app.repositories import OrganizationRepository, RoleRepository

        org = await OrganizationRepository(db).create({
            "name": f"Org-{suffix}",
            "slug": f"org-{suffix}",
            "description": f"Test org for {suffix}",
            "max_users": 100,
        })

        role = await RoleRepository(db).create({
            "name": role_name,
            "description": f"Test role {role_name}",
        })

        # Create OrganizationRole linking org + role
        await db.execute(
            insert(OrganizationRole).values(
                name=role_name,
                description=f"Org role for {role_name}",
                organization_id=org.id,
                role_id=role.id,
            )
        )
        await db.commit()

        result = await db.execute(
            select(OrganizationRole).where(
                OrganizationRole.organization_id == org.id,
                OrganizationRole.role_id == role.id,
            )
        )
        org_role = result.scalars().first()

        # Create OrganizationMember
        member = OrganizationMember(
            user_id=user_id,
            organization_id=org.id,
            role_id=org_role.id,
        )
        db.add(member)
        await db.commit()

        return (org.id, role.name)

    def _make_token_with_org(self, user_id: int, org_id: int, is_superuser: bool = False) -> str:
        """Create a JWT token that includes org_id (as the auth service does on login)."""
        return jwt_manager.create_access_token({
            "sub": str(user_id),
            "org_id": str(org_id),
            "is_superuser": is_superuser,
        })


@pytest.mark.asyncio
class TestApprovalEndpoints(SharedFixtures):
    """Integration tests for /api/v1/approvals endpoints."""

    async def test_request_approval_success(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test creating an approval request."""
        service = ApprovalService(db)
        await service.initialize_workflows()

        response = await client.post(
            "/api/v1/approvals/request",
            json={
                "title": "Emergency firewall rule change",
                "description": "Need to block outbound traffic to known C2 infrastructure",
                "action_type": "high_risk_action",
                "target_type": "rule",
                "target_id": 42,
                "risk_justification": "Active threat detected, immediate action required",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Emergency firewall rule change"
        assert data["status"] == "pending"
        assert data["required_votes"] > 0
        assert "id" in data

    async def test_request_approval_missing_title(
        self, client: AsyncClient, access_token: str
    ):
        """Test request fails without title."""
        response = await client.post(
            "/api/v1/approvals/request",
            json={
                "description": "Missing title",
                "action_type": "high_risk_action",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response.status_code == 422

    async def test_list_approvals(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test listing approval requests."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval("Test 1", "Description", "high_risk_action", 1)
        await service.request_approval("Test 2", "Description", "detection_rule_change", 1)

        response = await client.get(
            "/api/v1/approvals?page=1&limit=50",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "approvals" in data
        assert data["total"] >= 2

    async def test_list_approvals_filtering(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test filtering approvals by status."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval("Filter Test", "Desc", "high_risk_action", 1)

        response = await client.get(
            "/api/v1/approvals?status=pending",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for a in data["approvals"]:
            assert a["status"] == "pending"

    async def test_get_approval_status(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test getting approval request detail."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval("Detail Test", "Desc", "high_risk_action", 1)

        response = await client.get(
            f"/api/v1/approvals/{req.id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == req.id
        assert data["title"] == "Detail Test"
        assert "votes" in data

    async def test_get_approval_not_found(
        self, client: AsyncClient, access_token: str
    ):
        """Test getting non-existent approval returns 404."""
        response = await client.get(
            "/api/v1/approvals/99999",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response.status_code == 404

    async def test_approve_request(
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        """Test approving a request with a valid org role."""
        # Build real org/role chain so the token has org_id context
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-approve-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        # Create with different user so self-approval check passes
        req, _ = await service.request_approval(
            "Approve Test", "Desc", "high_risk_action", 999
        )

        response = await client.post(
            f"/api/v1/approvals/{req.id}/approve",
            json={"vote": "approve", "reason": "Approved - legitimate action"},
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "votes" in data

    async def test_deny_request(
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        """Test denying a request with a valid org role."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-deny-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval(
            "Deny Test", "Desc", "high_risk_action", 999
        )

        response = await client.post(
            f"/api/v1/approvals/{req.id}/deny",
            json={"vote": "deny", "reason": "Insufficient evidence"},
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "votes" in data

    async def test_approve_nonexistent_request(
        self, client: AsyncClient, access_token: str
    ):
        """Test approving non-existent request returns 404.

        Uses a regular access_token (no org context) but the 404 check
        happens before the role check — not-found errors come first.
        """
        response = await client.post(
            "/api/v1/approvals/99999/approve",
            json={"vote": "approve"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response.status_code == 404

    async def test_get_approval_stats(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test getting approval statistics."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval("Stats Test 1", "Desc", "high_risk_action", 1)
        await service.request_approval("Stats Test 2", "Desc", "detection_rule_change", 1)

        response = await client.get(
            "/api/v1/approvals/stats/overview",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "pending" in data
        assert "by_type" in data

    async def test_vote_no_org_context_rejected(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test that a token without org_id cannot vote (regression test for fail-closed)."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval(
            "No Org Vote", "Desc", "high_risk_action", 999
        )

        # access_token fixture has no org_id → should be rejected with 403
        response = await client.post(
            f"/api/v1/approvals/{req.id}/approve",
            json={"vote": "approve", "reason": "No org"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 403
        data = response.json()
        assert "organization membership" in data["detail"].lower()


@pytest.mark.asyncio
class TestApprovalService(SharedFixtures):
    """Unit tests for ApprovalService."""

    async def test_request_validation(self, db: AsyncSession):
        """Test approval request validation."""
        service = ApprovalService(db)
        req, error = await service.request_approval(
            "Test", "Desc", "invalid_action_type", 1
        )
        assert req is None
        assert error is not None
        assert "Invalid action type" in error

    async def test_self_approval_prevented(self, db: AsyncSession, test_user):
        """Test that self-approval is prevented."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "self-approve"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval(
            "Self Test", "Desc", "high_risk_action", test_user.id
        )

        # Voter is the requestor — self-approval should be caught before role check
        result, error = await service.approve_request(
            req.id, voter_id=test_user.id, org_id=org_id,
        )
        assert result is None
        assert error is not None
        assert "self" in error.lower() or "own" in error.lower()

    async def test_vote_on_completed_request(self, db: AsyncSession, test_user):
        """Test voting on already-completed request.

        A high_risk_action requires 3 votes. With 2 votes it's still pending.
        The same voter cannot vote twice.
        """
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "double-vote"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()

        # Create by user 999 so test_user (voter) is not the requestor
        req, _ = await service.request_approval(
            "Double Vote", "Desc", "high_risk_action", 999
        )

        # First vote — Analyst is in high_risk_action's required_roles
        result, error = await service.deny_request(
            req.id, voter_id=test_user.id, org_id=org_id,
        )
        assert result is not None
        assert error is None

        # Same voter votes again — should be rejected
        result, error = await service.deny_request(
            req.id, voter_id=test_user.id, org_id=org_id,
        )
        assert result is None
        assert "already" in (error or "").lower()

    async def test_initialize_workflows(self, db: AsyncSession):
        """Test seeding default workflows."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        # Running twice should not create duplicates
        await service.initialize_workflows()

        pending, _ = await service.list_requests(status="pending")
        assert len(pending) == 0  # No requests yet, just workflows seeded

    async def test_vote_rejected_wrong_role(self, db: AsyncSession, test_user):
        """Test that a user WITHOUT the required role cannot vote via real RBAC join.

        The detection_rule_change workflow requires [Detection Engineer, SOC Lead].
        The test user has role 'Analyst' — rejected.
        """
        org_id, role_name = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "wrong-role-reject"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()

        # Create by user 999 so test_user (voter) is not the requestor
        req, _ = await service.request_approval(
            "Wrong Role Test", "Desc", "detection_rule_change", 999
        )
        assert req is not None
        assert req.required_roles == ["Detection Engineer", "SOC Lead"]

        # "Analyst" is not in required_roles → rejected via real DB join
        result, error = await service.approve_request(
            req.id, voter_id=test_user.id, reason="Trying anyway", org_id=org_id,
        )
        assert result is None
        assert error is not None
        assert "Access denied" in error
        assert "Analyst" in error

    async def test_vote_accepted_correct_role(self, db: AsyncSession, test_user):
        """Test that a user WITH the required role can vote via real RBAC join.

        The high_risk_action workflow requires [SOC Lead, Analyst, Analyst].
        The test user has role 'Analyst' — accepted.
        """
        org_id, role_name = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "correct-role-accept"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()

        # Create by user 999 so test_user (voter) is not the requestor
        req, _ = await service.request_approval(
            "Correct Role Test", "Desc", "high_risk_action", 999
        )
        assert req is not None

        # "Analyst" IS in [SOC Lead, Analyst, Analyst] → accepted
        result, error = await service.approve_request(
            req.id, voter_id=test_user.id, reason="I am authorized", org_id=org_id,
        )
        assert result is not None
        assert error is None
        assert result.approved_votes == 1

    async def test_vote_no_org_id_rejected(self, db: AsyncSession, test_user):
        """Test that voting without org_id is rejected with a clear error."""
        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "No Org Test", "Desc", "high_risk_action", 999
        )

        # No org_id passed — fail closed
        result, error = await service.approve_request(
            req.id, voter_id=test_user.id, reason="No org context",
        )
        assert result is None
        assert error is not None
        assert "organization membership" in error.lower()

    async def test_real_rbac_join_correct_role(self, db: AsyncSession):
        """Test that _get_user_role_name() resolves a real OrganizationMember→Role chain correctly.

        Creates the full FK chain and confirms a user with a matching role
        (SOC Lead) can vote on a high_risk_action.
        """
        from app.repositories import UserRepository

        user = await UserRepository(db).create({
            "email": "soclead@test.com",
            "username": "soclead",
            "full_name": "SOC Lead User",
            "password_hash": "hash",
            "is_active": True,
        })

        org_id, role_name = await self._create_org_role_chain(
            db, user.id, "SOC Lead", "rbac-soclead"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Real RBAC Test - Allowed", "Desc", "high_risk_action", 99
        )
        assert req is not None

        # User has SOC Lead role via real DB chain
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="I am a real SOC Lead",
            org_id=org_id,
        )
        assert error is None, f"Vote should be accepted, got error: {error}"
        assert result is not None
        assert result.approved_votes == 1

    async def test_real_rbac_join_wrong_role(self, db: AsyncSession):
        """Test that a user whose role is NOT in required_roles is rejected via real RBAC join."""
        from app.repositories import UserRepository

        user = await UserRepository(db).create({
            "email": "viewer@test.com",
            "username": "viewer",
            "full_name": "Viewer User",
            "password_hash": "hash",
            "is_active": True,
        })

        org_id, role_name = await self._create_org_role_chain(
            db, user.id, "Viewer", "rbac-viewer"
        )

        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Real RBAC Test - Denied", "Desc", "high_risk_action", 99
        )
        assert req is not None

        # Viewer role is NOT in [SOC Lead, Analyst, Analyst] → rejected
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="I shouldn't be able to",
            org_id=org_id,
        )
        assert result is None, f"Vote should be rejected, got result: {result}"
        assert error is not None
        assert "Access denied" in error
        assert "Viewer" in error

    async def test_superuser_bypasses_role_check(self, db: AsyncSession):
        """Test that a superuser with no org context can vote regardless of required_roles.

        The high_risk_action requires [SOC Lead, Analyst, Analyst] but the
        superuser has no org/role at all. The vote should succeed because
        is_superuser=True bypasses the role check.
        """
        from app.repositories import UserRepository
        user = await UserRepository(db).create({
            "email": "super@test.com",
            "username": "superuser",
            "full_name": "Super User",
            "password_hash": "hash",
            "is_active": True,
            "is_superuser": True,
        })

        service = ApprovalService(db)
        await service.initialize_workflows()

        # Request requires [SOC Lead, Analyst, Analyst]
        req, _ = await service.request_approval(
            "Superuser Test", "Desc", "high_risk_action", 999
        )
        assert req is not None

        # Superuser — no org_id, is_superuser=True — vote should be accepted
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="Superuser action",
            is_superuser=True,
        )
        assert error is None, f"Superuser vote should be accepted, got error: {error}"
        assert result is not None
        assert result.approved_votes == 1

    async def test_superuser_still_blocked_by_self_approval(self, db: AsyncSession):
        """Superuser bypass skips ROLE check only — self-approval is still enforced."""
        from app.repositories import UserRepository
        user = await UserRepository(db).create({
            "email": "super2@test.com",
            "username": "super2",
            "full_name": "Super Two",
            "password_hash": "hash",
            "is_active": True,
            "is_superuser": True,
        })

        service = ApprovalService(db)
        await service.initialize_workflows()

        # Request created BY the superuser themselves
        req, _ = await service.request_approval(
            "Super Self-Approve", "Desc", "high_risk_action", user.id
        )
        assert req is not None

        # Superuser votes on their own request — self-approval should block
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="My own request",
            is_superuser=True,
        )
        assert result is None
        assert error is not None
        assert "self" in error.lower() or "own" in error.lower()

    async def test_superuser_still_blocked_by_double_vote(self, db: AsyncSession):
        """Superuser bypass skips ROLE check only — double-vote is still enforced."""
        from app.repositories import UserRepository
        user = await UserRepository(db).create({
            "email": "super3@test.com",
            "username": "super3",
            "full_name": "Super Three",
            "password_hash": "hash",
            "is_active": True,
            "is_superuser": True,
        })

        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Super Double-Vote", "Desc", "high_risk_action", 999
        )
        assert req is not None

        # First vote — should work
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="First vote",
            is_superuser=True,
        )
        assert result is not None
        assert error is None

        # Second vote — should be blocked by duplicate check
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="Second vote",
            is_superuser=True,
        )
        assert result is None
        assert error is not None
        assert "already" in (error or "").lower()

    async def test_vote_rejected_org_present_no_role(self, db: AsyncSession):
        """Test that a user with org_id but no OrganizationMember row gets rejected.

        This verifies the fail-closed behavior when the user has an org context
        in their token but the DB has no membership record for them — they should
        get the same error as someone without any org_id at all.
        """
        from app.repositories import UserRepository
        user = await UserRepository(db).create({
            "email": "orphan@test.com",
            "username": "orphan",
            "full_name": "Orphan User",
            "password_hash": "hash",
            "is_active": True,
        })

        # Create an org but DON'T add the user as a member
        from app.repositories import OrganizationRepository
        org = await OrganizationRepository(db).create({
            "name": "Orphan Org",
            "slug": "orphan-org",
            "max_users": 100,
        })

        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Orphan Vote", "Desc", "high_risk_action", 999
        )
        assert req is not None

        # User has org_id but no OrganizationMember → role lookup returns None → rejected
        result, error = await service.approve_request(
            req.id, voter_id=user.id, reason="I exist but have no role",
            org_id=org.id,
        )
        assert result is None
        assert error is not None
        assert "organization membership" in error.lower()
