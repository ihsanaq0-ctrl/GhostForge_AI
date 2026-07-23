"""Integration tests for approval workflow endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.approval import ApprovalService


@pytest.mark.asyncio
class TestApprovalEndpoints:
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
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test approving a request."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        # Create with different user so self-approval check passes
        req, _ = await service.request_approval("Approve Test", "Desc", "high_risk_action", 999)

        response = await client.post(
            f"/api/v1/approvals/{req.id}/approve",
            json={"vote": "approve", "reason": "Approved - legitimate action"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "votes" in data

    async def test_deny_request(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test denying a request."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval("Deny Test", "Desc", "high_risk_action", 999)

        response = await client.post(
            f"/api/v1/approvals/{req.id}/deny",
            json={"vote": "deny", "reason": "Insufficient evidence"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "votes" in data

    async def test_approve_nonexistent_request(
        self, client: AsyncClient, access_token: str
    ):
        """Test approving non-existent request returns 404."""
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


@pytest.mark.asyncio
class TestApprovalService:
    """Unit tests for ApprovalService."""

    async def test_request_validation(self, db: AsyncSession):
        """Test approval request validation."""
        service = ApprovalService(db)
        req, error = await service.request_approval("Test", "Desc", "invalid_action_type", 1)
        assert req is None
        assert error is not None
        assert "Invalid action type" in error

    async def test_self_approval_prevented(self, db: AsyncSession):
        """Test that self-approval is prevented."""
        service = ApprovalService(db)
        await service.initialize_workflows()
        req, _ = await service.request_approval("Self Test", "Desc", "high_risk_action", 1)

        result, error = await service.approve_request(req.id, voter_id=1)
        assert result is None
        assert error is not None

    async def test_vote_on_completed_request(self, db: AsyncSession):
        """Test voting on already-completed request.

        A high_risk_action requires 3 votes. With 2 votes it's still pending.
        The same voter cannot vote twice.
        """
        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval("Double Vote", "Desc", "high_risk_action", 1)

        # First vote
        result, error = await service.deny_request(req.id, voter_id=2)
        assert result is not None
        assert error is None

        # Same voter votes again - should be rejected
        result, error = await service.deny_request(req.id, voter_id=2)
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

    async def test_vote_rejected_wrong_role(self, db: AsyncSession):
        """Test that a user WITHOUT the required role cannot vote.

        The detection_rule_change workflow requires [Detection Engineer, SOC Lead].
        User 2 has no org context, so role defaults to "Analyst" — which is NOT
        in the required list, so the vote must be rejected.
        """
        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Wrong Role Test", "Desc", "detection_rule_change", 1
        )
        assert req is not None
        assert req.required_roles == ["Detection Engineer", "SOC Lead"]

        # User 2 has no org context — role resolves to "Analyst" fallback.
        # "Analyst" is not in ["Detection Engineer", "SOC Lead"] — rejected.
        result, error = await service.approve_request(
            req.id, voter_id=2, reason="Trying anyway"
        )
        assert result is None
        assert error is not None
        assert "Access denied" in error
        assert "Analyst" in error
        assert "Detection Engineer" in error or "SOC Lead" in error

    async def test_vote_accepted_correct_role(self, db: AsyncSession):
        """Test that a user WITH the required role can vote.

        The high_risk_action workflow requires [SOC Lead, Analyst, Analyst].
        User 2 has no org context, so role defaults to "Analyst" — which IS
        in the required list, so the vote should be accepted.
        """
        service = ApprovalService(db)
        await service.initialize_workflows()

        req, _ = await service.request_approval(
            "Correct Role Test", "Desc", "high_risk_action", 1
        )
        assert req is not None

        # User 2 — role resolves to "Analyst" (fallback), which IS in
        # high_risk_action's required_roles = ["SOC Lead", "Analyst", "Analyst"]
        result, error = await service.approve_request(
            req.id, voter_id=2, reason="I am authorized"
        )
        assert result is not None
        assert error is None
        assert result.approved_votes == 1
