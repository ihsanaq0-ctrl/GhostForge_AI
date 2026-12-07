"""Integration tests for case management endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Case, CaseStatus, User
from app.services.case import CaseService


@pytest.mark.asyncio
class TestCaseEndpoints:
    """Integration tests for /api/v1/cases endpoints."""

    async def test_create_case_success(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test successful case creation."""
        response = await client.post(
            "/api/v1/cases",
            json={
                "title": "Suspicious Activity Investigation",
                "description": "Investigating suspicious network activity across multiple hosts",
                "severity": "high",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["title"] == "Suspicious Activity Investigation"
        assert data["status"] == "new"
        assert data["severity"] == "high"
        assert "id" in data
        assert "created_at" in data

    async def test_create_case_missing_title(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Test case creation fails without title."""
        response = await client.post(
            "/api/v1/cases",
            json={
                "description": "Missing title",
                "severity": "medium",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 422  # Pydantic validation error

    async def test_list_cases_success(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test listing cases with pagination."""
        # Create test cases
        case_service = CaseService(db)
        await case_service.create_case(
            {"title": "Case 1", "severity": "high", "organization_id": 1}, created_by=1
        )
        await case_service.create_case(
            {"title": "Case 2", "severity": "critical", "organization_id": 1}, created_by=1
        )

        response = await client.get(
            "/api/v1/cases?page=1&limit=50",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "cases" in data
        assert "total" in data
        assert "page" in data
        assert "limit" in data
        assert "pages" in data
        assert data["page"] == 1
        assert data["limit"] == 50

    async def test_list_cases_filtering_status(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test filtering cases by status."""
        case_service = CaseService(db)

        # Create cases with different statuses
        case1, _ = await case_service.create_case(
            {"title": "Active Case", "severity": "high", "organization_id": 1}, created_by=1
        )
        await case_service.update_case_status(case1.id, "resolved", actor_id=1, organization_id=1)

        response = await client.get(
            "/api/v1/cases?status=resolved",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for case in data["cases"]:
            assert case["status"] == "resolved"

    async def test_get_case_detail_success(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test getting case detail with all related data."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Detail Test Case", "severity": "medium", "organization_id": 1}, created_by=1
        )

        response = await client.get(
            f"/api/v1/cases/{case.id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == case.id
        assert data["title"] == "Detail Test Case"
        assert "alerts" in data
        assert "notes" in data
        assert "timeline" in data
        assert "evidence" in data

    async def test_get_case_detail_not_found(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Test getting non-existent case returns 404."""
        response = await client.get(
            "/api/v1/cases/99999",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    async def test_update_case_status_success(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test updating case status."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Status Update Test", "severity": "high", "organization_id": 1}, created_by=1
        )

        response = await client.patch(
            f"/api/v1/cases/{case.id}",
            json={"status": "investigating"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "investigating"

    async def test_update_case_status_invalid_transition(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test invalid status transition is rejected."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Invalid Transition Test", "severity": "medium", "organization_id": 1}, created_by=1
        )

        # Try to jump from new to resolved (not allowed directly)
        response = await client.patch(
            f"/api/v1/cases/{case.id}",
            json={"status": "resolved"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 400
        assert "Invalid status transition" in response.json()["detail"]

    async def test_link_alert_to_case(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
        db: AsyncSession,
    ):
        """Test linking an alert to a case."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Alert Linking Test", "severity": "high", "organization_id": 1}, created_by=1
        )

        alert_id = test_alerts[0].id

        response = await client.post(
            f"/api/v1/cases/{case.id}/alerts",
            json={
                "alert_id": alert_id,
                "link_reason": "Related to same incident",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["case_id"] == case.id
        assert data["alert_id"] == alert_id

        # Regression: fetching case detail with linked alerts must not trigger
        # async lazy-load MissingGreenlet errors.
        detail_response = await client.get(
            f"/api/v1/cases/{case.id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert detail_response.status_code == 200
        detail_data = detail_response.json()
        assert detail_data["id"] == case.id
        assert len(detail_data["alerts"]) == 1
        assert detail_data["alerts"][0]["alert_id"] == alert_id

    async def test_add_note_to_case(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test adding an investigation note to a case."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Note Test Case", "severity": "low", "organization_id": 1}, created_by=1
        )

        response = await client.post(
            f"/api/v1/cases/{case.id}/notes",
            json={
                "content": "Initial investigation findings...",
                "note_type": "investigation",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["case_id"] == case.id
        assert "Initial investigation" in data["content"]
        assert data["note_type"] == "investigation"

    async def test_get_case_timeline(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test getting case timeline."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Timeline Test Case", "severity": "medium", "organization_id": 1}, created_by=1
        )

        # Update status to generate timeline entries
        await case_service.update_case_status(case.id, "investigating", actor_id=1, organization_id=1)

        response = await client.get(
            f"/api/v1/cases/{case.id}/timeline?page=1&limit=50",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "entries" in data
        assert "total" in data
        assert "page" in data
        assert data["total"] > 0
        assert len(data["entries"]) > 0

    async def test_add_evidence_to_case(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test registering evidence on a case."""
        case_service = CaseService(db)
        case, _ = await case_service.create_case(
            {"title": "Evidence Test Case", "severity": "high", "organization_id": 1}, created_by=1
        )

        response = await client.post(
            f"/api/v1/cases/{case.id}/evidence",
            json={
                "file_name": "suspicious_script.ps1",
                "file_path": "/evidence/case_1/suspicious_script.ps1",
                "file_size": 1024,
                "mime_type": "text/plain",
                "description": "Suspicious PowerShell script found on workstation-01",
                "evidence_type": "file",
                "hash_sha256": "a" * 64,
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["case_id"] == case.id
        assert data["file_name"] == "suspicious_script.ps1"
        assert data["evidence_type"] == "file"

    async def test_get_case_stats(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test getting case statistics."""
        case_service = CaseService(db)
        await case_service.create_case(
            {"title": "Stats Case", "severity": "critical", "organization_id": 1}, created_by=1
        )

        response = await client.get(
            "/api/v1/cases/summary",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "by_status" in data
        assert "by_severity" in data
        assert data["total"] > 0


@pytest.mark.asyncio
class TestCaseService:
    """Unit tests for CaseService."""

    async def test_create_case_validation(self, db: AsyncSession):
        """Test CaseService creation validation."""
        service = CaseService(db)

        # Invalid severity
        case, error = await service.create_case(
            {"title": "Test", "severity": "invalid", "organization_id": 1}, created_by=1
        )
        assert case is None
        assert error is not None

    async def test_update_case_status_validation(self, db: AsyncSession):
        """Test CaseService status transition validation."""
        service = CaseService(db)
        case, _ = await service.create_case(
            {"title": "Status Test", "severity": "medium", "organization_id": 1}, created_by=1
        )

        # Valid transition: new → investigating
        result, error = await service.update_case_status(case.id, "investigating", actor_id=1, organization_id=1)
        assert result is not None
        assert result.status == CaseStatus.INVESTIGATING

        # Valid transition: investigating → resolved
        result, error = await service.update_case_status(case.id, "resolved", actor_id=1, organization_id=1)
        assert result is not None
        assert result.status == CaseStatus.RESOLVED

        # Invalid transition: resolved → investigating (terminal state)
        result, error = await service.update_case_status(case.id, "investigating", actor_id=1, organization_id=1)
        assert result is None
        assert error is not None
        assert "Invalid status transition" in error

    async def test_link_alert_to_case(self, db: AsyncSession, test_alerts):
        """Test CaseService alert linking."""
        from app.services.case import CaseService
        service = CaseService(db)

        # Create a case
        case, _ = await service.create_case(
            {"title": "Link Test", "severity": "high", "organization_id": 1}, created_by=1
        )

        # Link alert
        alert_id = test_alerts[0].id
        link, error = await service.link_alert_to_case(
            case.id, alert_id, linked_by=1, link_reason="Related"
        )
        assert link is not None
        assert error is None

        # Verify timeline was created
        timeline, total = await service.get_timeline(case.id)
        assert total > 0
