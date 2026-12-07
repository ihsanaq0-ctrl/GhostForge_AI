"""Integration tests for alert management endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Alert, AlertSeverity, AlertStatus
from app.repositories import AlertRepository
from app.services.alert import AlertService


@pytest.mark.asyncio
class TestAlertEndpoints:
    """Integration tests for /api/v1/alerts endpoints."""

    async def test_ingest_alerts_success(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test successful alert ingestion."""
        response = await client.post(
            "/api/v1/alerts/ingest",
            json={
                "alerts": [
                    {
                        "source": "wazuh",
                        "source_id": "12345",
                        "timestamp": "2026-06-29T10:00:00Z",
                        "severity": "high",
                        "title": "Suspicious Process Execution",
                        "description": "Detected suspicious process",
                        "event_data": {
                            "host": "workstation-01",
                            "process_name": "powershell.exe",
                            "command_line": "powershell.exe -Command ...",
                            "user": "domain\\user",
                        },
                        "mitre_tactics": ["Execution"],
                        "mitre_techniques": ["T1059.001"],
                    }
                ]
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 202
        data = response.json()
        assert "ingestion_id" in data
        assert data["total"] == 1
        assert data["ingested"] == 1
        assert data["duplicates"] == 0
        assert data["errors"] == 0
        assert data["processing_status"] == "completed"

    async def test_ingest_alerts_deduplication(
        self,
        client: AsyncClient,
        access_token: str,
        db: AsyncSession,
    ):
        """Test that duplicate alerts are skipped."""
        alert_data = {
            "source": "wazuh",
            "source_id": "12345",
            "timestamp": "2026-06-29T10:00:00Z",
            "severity": "high",
            "title": "Suspicious Process",
            "event_data": {"host": "workstation-01"},
        }

        # First ingestion
        response1 = await client.post(
            "/api/v1/alerts/ingest",
            json={"alerts": [alert_data]},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response1.status_code == 202
        assert response1.json()["ingested"] == 1

        # Second ingestion (same alert)
        response2 = await client.post(
            "/api/v1/alerts/ingest",
            json={"alerts": [alert_data]},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response2.status_code == 202
        data = response2.json()
        assert data["ingested"] == 0
        assert data["duplicates"] == 1

    async def test_ingest_alerts_mitre_mapping(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Test MITRE ATT&CK mapping during ingestion."""
        response = await client.post(
            "/api/v1/alerts/ingest",
            json={
                "alerts": [
                    {
                        "source": "velociraptor",
                        "source_id": "evt001",
                        "timestamp": "2026-06-29T11:00:00Z",
                        "severity": "critical",
                        "title": "Command Execution Detected",
                        "event_data": {},
                        "mitre_tactics": ["Execution", "Defense Evasion"],
                        "mitre_techniques": ["T1059.001", "T1140"],
                    }
                ]
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["ingested"] == 1

    async def test_list_alerts_success(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,  # Fixture to create test alerts
    ):
        """Test listing alerts with pagination."""
        response = await client.get(
            "/api/v1/alerts?page=1&limit=50",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "alerts" in data
        assert "total" in data
        assert "page" in data
        assert "limit" in data
        assert "pages" in data
        assert data["page"] == 1
        assert data["limit"] == 50

    async def test_list_alerts_filtering_severity(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test filtering alerts by severity."""
        response = await client.get(
            "/api/v1/alerts?severity=critical",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for alert in data["alerts"]:
            assert alert["severity"] == "critical"

    async def test_list_alerts_filtering_status(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test filtering alerts by status."""
        response = await client.get(
            "/api/v1/alerts?status=new",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for alert in data["alerts"]:
            assert alert["status"] == "new"

    async def test_get_alert_detail_success(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test getting alert detail with all related data."""
        alert_id = test_alerts[0].id

        response = await client.get(
            f"/api/v1/alerts/{alert_id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == alert_id
        assert "source" in data
        assert "severity" in data
        assert "status" in data
        assert "notes" in data
        assert "mitre_mappings" in data

    async def test_get_alert_detail_not_found(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Test getting non-existent alert returns 404."""
        response = await client.get(
            "/api/v1/alerts/99999",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 404
        assert "Alert not found" in response.json()["detail"]

    async def test_update_alert_status_success(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test updating alert status."""
        alert_id = test_alerts[0].id

        response = await client.patch(
            f"/api/v1/alerts/{alert_id}",
            json={"status": "investigating"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "investigating"

    async def test_update_alert_status_invalid_transition(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test invalid status transition is rejected."""
        alert_id = test_alerts[0].id

        # Try to transition from new → resolved (not allowed)
        response = await client.patch(
            f"/api/v1/alerts/{alert_id}",
            json={"status": "resolved"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 400
        assert "Invalid status transition" in response.json()["detail"]

    async def test_mark_false_positive_success(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test marking alert as false positive."""
        alert_id = test_alerts[0].id

        response = await client.post(
            f"/api/v1/alerts/{alert_id}/false-positive",
            json={
                "reason": "test event",
                "feedback": "not a real threat, was testing system",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["is_false_positive"] is True
        assert data["fp_reason"] == "test event"
        assert data["status"] == "dismissed"

    async def test_mark_false_positive_not_found(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Test marking non-existent alert as FP returns 404."""
        response = await client.post(
            "/api/v1/alerts/99999/false-positive",
            json={"reason": "test"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 404

    async def test_get_alert_stats(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test getting alert statistics."""
        response = await client.get(
            "/api/v1/alerts/summary",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "by_severity" in data
        assert "by_status" in data
        assert data["total"] > 0

    async def test_add_alert_note_success(
        self,
        client: AsyncClient,
        access_token: str,
        test_alerts,
    ):
        """Test adding an investigation note to an alert."""
        alert_id = test_alerts[0].id

        response = await client.post(
            f"/api/v1/alerts/{alert_id}/notes",
            json={
                "content": "Verified encoded command decoded to reconnaissance script.",
                "note_type": "investigation",
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["id"] == alert_id
        assert len(data["notes"]) == 1
        assert data["notes"][0]["content"] == "Verified encoded command decoded to reconnaissance script."
        assert data["notes"][0]["note_type"] == "investigation"

    async def test_add_alert_note_not_found(
        self,
        client: AsyncClient,
        access_token: str,
    ):
        """Adding a note to an unknown alert returns 404."""
        response = await client.post(
            "/api/v1/alerts/999999/notes",
            json={"content": "Orphan note", "note_type": "investigation"},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 404


@pytest.mark.asyncio
class TestAlertService:
    """Unit tests for AlertService."""

    ORG_ID = 1

    async def test_ingest_alerts_deduplication(self, db: AsyncSession):
        """Test AlertService deduplication logic."""
        service = AlertService(db)

        alerts_data = [
            {
                "source": "wazuh",
                "source_id": "evt001",
                "timestamp": "2026-06-29T10:00:00Z",
                "severity": "high",
                "title": "Alert 1",
                "event_data": {},
            }
        ]

        # First ingestion
        result1 = await service.ingest_alerts(alerts_data, self.ORG_ID)
        assert result1["ingested"] == 1
        assert result1["duplicates"] == 0

        # Second ingestion (same alert)
        result2 = await service.ingest_alerts(alerts_data, self.ORG_ID)
        assert result2["ingested"] == 0
        assert result2["duplicates"] == 1

    async def test_update_alert_status_validation(
        self,
        db: AsyncSession,
        test_alerts,
    ):
        """Test AlertService status transition validation."""
        service = AlertService(db)
        alert_id = test_alerts[0].id

        # Valid transition: new → investigating
        result = await service.update_alert_status(
            alert_id, AlertStatus.INVESTIGATING, self.ORG_ID,
        )
        assert result.status == AlertStatus.INVESTIGATING

        # Valid transition: investigating → resolved
        result = await service.update_alert_status(
            alert_id, AlertStatus.RESOLVED, self.ORG_ID,
        )
        assert result.status == AlertStatus.RESOLVED

        # Invalid transition: resolved → investigating (terminal state)
        with pytest.raises(ValueError):
            await service.update_alert_status(
                alert_id, AlertStatus.INVESTIGATING, self.ORG_ID,
            )

    async def test_mark_false_positive(
        self,
        db: AsyncSession,
        test_alerts,
    ):
        """Test AlertService false positive marking."""
        service = AlertService(db)
        alert_id = test_alerts[0].id

        result = await service.mark_false_positive(
            alert_id, reason="test event",
            organization_id=self.ORG_ID, feedback="not a real threat",
        )

        assert result.is_false_positive is True
        assert result.fp_reason == "test event"
        assert result.fp_feedback == "not a real threat"
        assert result.status == AlertStatus.DISMISSED
