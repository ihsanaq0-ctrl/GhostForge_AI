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

        role = (
            await db.execute(select(Role).where(Role.name == role_name))
        ).scalars().first()
        if not role:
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
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test creating an approval request."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-req-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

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
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Emergency firewall rule change"
        assert data["status"] == "pending"
        assert data["organization_id"] == org_id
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
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test listing approval requests."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-list-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval(
            "Test 1", "Description", "high_risk_action", 1, organization_id=org_id
        )
        await service.request_approval(
            "Test 2", "Description", "detection_rule_change", 1, organization_id=org_id
        )

        response = await client.get(
            "/api/v1/approvals?page=1&limit=50",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "approvals" in data
        assert data["total"] >= 2

    async def test_list_approvals_filtering(
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test filtering approvals by status."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-filter-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval(
            "Filter Test", "Desc", "high_risk_action", 1, organization_id=org_id
        )

        response = await client.get(
            "/api/v1/approvals?status=pending",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for a in data["approvals"]:
            assert a["status"] == "pending"

    async def test_get_approval_status(
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test getting approval request detail."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-detail-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval(
            "Detail Test", "Desc", "high_risk_action", 1, organization_id=org_id
        )

        response = await client.get(
            f"/api/v1/approvals/{req.id}",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == req.id
        assert data["title"] == "Detail Test"
        assert "votes" in data

    async def test_get_approval_not_found(
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test getting non-existent approval returns 404."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-notfound-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        response = await client.get(
            "/api/v1/approvals/99999",
            headers={"Authorization": f"Bearer {token}"},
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
            "Approve Test", "Desc", "high_risk_action", 999, organization_id=org_id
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
            "Deny Test", "Desc", "high_risk_action", 999, organization_id=org_id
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
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        """Test approving non-existent request returns 404."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-approve-404"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        response = await client.post(
            "/api/v1/approvals/99999/approve",
            json={"vote": "approve"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 404

    async def test_get_approval_stats(
        self, client: AsyncClient, test_user, db: AsyncSession
    ):
        """Test getting approval statistics."""
        org_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Analyst", "ep-stats-org"
        )
        token = self._make_token_with_org(test_user.id, org_id)

        service = ApprovalService(db)
        await service.initialize_workflows()
        await service.request_approval(
            "Stats Test 1", "Desc", "high_risk_action", 1, organization_id=org_id
        )
        await service.request_approval(
            "Stats Test 2", "Desc", "detection_rule_change", 1, organization_id=org_id
        )

        response = await client.get(
            "/api/v1/approvals/summary",
            headers={"Authorization": f"Bearer {token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "pending" in data
        assert "by_type" in data

    async def test_vote_no_org_context_rejected(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test that a caller with no org membership cannot vote (fail-closed)."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval(
            "No Org Vote", "Desc", "high_risk_action", 999, organization_id=1
        )

        # User 1 has no OrganizationMember in org 1 → should be rejected with 403
        response = await client.post(
            f"/api/v1/approvals/{req.id}/approve",
            json={"vote": "approve", "reason": "No org"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 403
        data = response.json()
        assert "organization membership" in data["detail"].lower()

    async def test_no_org_context_rejected_all_endpoints(
        self, client: AsyncClient, access_token: str
    ):
        """Tokens without org_id fail closed with 403 on all approval endpoints."""
        from app.main import app
        from app.dependencies import get_auth_context

        saved_override = app.dependency_overrides.pop(get_auth_context, None)
        try:
            headers = {"Authorization": f"Bearer {access_token}"}
            r_req = await client.post(
                "/api/v1/approvals/request",
                json={
                    "title": "No Org Request",
                    "description": "Should fail",
                    "action_type": "high_risk_action",
                },
                headers=headers,
            )
            assert r_req.status_code == 403

            for path in (
                "/api/v1/approvals",
                "/api/v1/approvals/summary",
                "/api/v1/approvals/1",
            ):
                r = await client.get(path, headers=headers)
                assert r.status_code == 403, f"Expected 403 on {path}, got {r.status_code}"
        finally:
            if saved_override is not None:
                app.dependency_overrides[get_auth_context] = saved_override

    async def test_cross_tenant_approval_isolation(
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        """Org B cannot list, view, summarize, approve, or deny Org A approvals."""
        from app.main import app
        from app.dependencies import get_auth_context
        from app.repositories import UserRepository

        user_b = await UserRepository(db).create({
            "email": "orgb-approver@test.com",
            "username": "orgb_approver",
            "full_name": "Org B Approver",
            "password_hash": "hash",
            "is_active": True,
        })
        org_a_id, _ = await self._create_org_role_chain(
            db, test_user.id, "SOC Lead", "xt-org-a"
        )
        org_b_id, _ = await self._create_org_role_chain(
            db, user_b.id, "SOC Lead", "xt-org-b"
        )
        token_a = self._make_token_with_org(test_user.id, org_a_id)
        token_b = self._make_token_with_org(user_b.id, org_b_id)

        service = ApprovalService(db)
        await service.initialize_workflows()

        saved_override = app.dependency_overrides.pop(get_auth_context, None)
        try:
            # Org A creates approval with scope hash fields
            resp_create = await client.post(
                "/api/v1/approvals/request",
                json={
                    "title": "Org A Campaign",
                    "description": "Sensitive action",
                    "action_type": "campaign_launch",
                    "target": "10.10.0.1",
                    "target_type": "ip",
                    "action_class": "exploit",
                    "tool_name": "red_team",
                    "tool_action": "campaign",
                },
                headers={"Authorization": f"Bearer {token_a}"},
            )
            assert resp_create.status_code == 201
            created = resp_create.json()
            assert created["organization_id"] == org_a_id
            assert created["scope_hash"] is not None
            assert created["required_votes"] >= 2
            req_id = created["id"]

            headers_b = {"Authorization": f"Bearer {token_b}"}
            # Org B list & summary do not see Org A approval
            list_b = await client.get("/api/v1/approvals", headers=headers_b)
            assert list_b.status_code == 200
            assert all(item["id"] != req_id for item in list_b.json()["approvals"])

            summary_b = await client.get("/api/v1/approvals/summary", headers=headers_b)
            assert summary_b.status_code == 200
            assert summary_b.json()["total"] == 0

            # Org B cannot fetch, approve, or deny Org A approval
            assert (await client.get(f"/api/v1/approvals/{req_id}", headers=headers_b)).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/approvals/{req_id}/approve",
                    json={"vote": "approve"},
                    headers=headers_b,
                )
            ).status_code == 404
            assert (
                await client.post(
                    f"/api/v1/approvals/{req_id}/deny",
                    json={"vote": "deny"},
                    headers=headers_b,
                )
            ).status_code == 404
        finally:
            if saved_override is not None:
                app.dependency_overrides[get_auth_context] = saved_override

    async def test_cross_tenant_roe_reference_rejected(
        self, client: AsyncClient, db: AsyncSession, test_user
    ):
        """Org A cannot bind an approval request to Org B's RoE."""
        from app.repositories import OrganizationRepository, UserRepository
        from app.repositories.rules_of_engagement import RuleOfEngagementRepository

        org_a_id, _ = await self._create_org_role_chain(
            db, test_user.id, "Organization Admin", "roe-bind-a"
        )
        org_b = await OrganizationRepository(db).create({
            "name": "RoE Owner B",
            "slug": "roe-owner-b",
            "max_users": 50,
        })
        roe_b = await RuleOfEngagementRepository(db).create_rule({
            "organization_id": org_b.id,
            "target": "10.0.0.1",
            "target_type": "ip",
            "action_classes": ["exploit"],
            "is_active": True,
        })
        await db.commit()

        token_a = self._make_token_with_org(test_user.id, org_a_id)
        resp = await client.post(
            "/api/v1/approvals/request",
            json={
                "title": "Cross-Org RoE Bind",
                "description": "Must fail",
                "action_type": "campaign_launch",
                "roe_id": roe_b.id,
            },
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert resp.status_code == 400
        assert "rule of engagement" in resp.json()["detail"].lower()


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
            "Self Test", "Desc", "high_risk_action", test_user.id, organization_id=org_id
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
            "Double Vote", "Desc", "high_risk_action", 999, organization_id=org_id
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
            "Wrong Role Test", "Desc", "detection_rule_change", 999, organization_id=org_id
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
            "Correct Role Test", "Desc", "high_risk_action", 999, organization_id=org_id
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
            "Real RBAC Test - Allowed", "Desc", "high_risk_action", 99, organization_id=org_id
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
            "Real RBAC Test - Denied", "Desc", "high_risk_action", 99, organization_id=org_id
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
            "Orphan Vote", "Desc", "high_risk_action", 999, organization_id=org.id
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

    async def test_red_team_workflows_require_multi_vote(self, db: AsyncSession):
        """Red-team and destructive workflows require >=2 privileged votes."""
        from app.repositories import OrganizationRepository, UserRepository

        org = await OrganizationRepository(db).create({
            "name": "MultiVote Org",
            "slug": "multivote-org",
            "max_users": 50,
        })
        requester = await UserRepository(db).create({
            "email": "mv-req@test.com",
            "username": "mv_req",
            "full_name": "MV Req",
            "password_hash": "hash",
            "is_active": True,
        })
        voter = await UserRepository(db).create({
            "email": "mv-voter@test.com",
            "username": "mv_voter",
            "full_name": "MV Voter",
            "password_hash": "hash",
            "is_active": True,
        })
        # Give voter Organization Admin in org
        from app.models import OrganizationMember, OrganizationRole
        from app.repositories import RoleRepository
        from sqlalchemy import insert

        role = await RoleRepository(db).create({
            "name": "Organization Admin",
            "description": "Org admin",
        })
        await db.execute(
            insert(OrganizationRole).values(
                name="Organization Admin",
                description="Org admin",
                organization_id=org.id,
                role_id=role.id,
            )
        )
        await db.commit()
        org_role = (
            await db.execute(
                select(OrganizationRole).where(
                    OrganizationRole.organization_id == org.id,
                    OrganizationRole.role_id == role.id,
                )
            )
        ).scalars().first()
        db.add(OrganizationMember(user_id=voter.id, organization_id=org.id, role_id=org_role.id))
        await db.commit()

        service = ApprovalService(db)
        await service.initialize_workflows()

        for action_type in (
            "campaign_launch",
            "payload_generation",
            "c2_deployment",
            "c2_teardown",
            "purple_exercise",
        ):
            req, err = await service.request_approval(
                f"Test {action_type}",
                "Requires multi-vote",
                action_type,
                requester.id,
                organization_id=org.id,
            )
            assert err is None and req is not None
            assert req.required_votes >= 2
            assert len(req.required_roles) >= 1

        # Single vote on campaign_launch keeps it pending
        req, _ = await service.request_approval(
            "Single Vote Check",
            "Should stay pending after 1 vote",
            "campaign_launch",
            requester.id,
            organization_id=org.id,
        )
        updated, err = await service.approve_request(req.id, voter_id=voter.id, org_id=org.id)
        assert err is None and updated is not None
        assert updated.approved_votes == 1
        assert (updated.status.value if hasattr(updated.status, "value") else updated.status) == "pending"
