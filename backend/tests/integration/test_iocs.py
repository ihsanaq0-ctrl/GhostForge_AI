"""Integration tests for IOC management endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ioc import IOCType, IOCStatus
from app.services.ioc import IOCService


@pytest.mark.asyncio
class TestIOCEndpoints:
    """Integration tests for /api/v1/iocs endpoints."""

    async def test_ingest_iocs_success(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test successful IOC ingestion."""
        response = await client.post(
            "/api/v1/iocs/ingest",
            json={
                "iocs": [
                    {
                        "ioc_value": "192.168.1.100",
                        "ioc_type": "ipv4",
                        "description": "Suspicious C2 server",
                        "threat_actor": "APT29",
                        "confidence": 85,
                        "severity": "high",
                        "tlp_level": "amber",
                        "tags": ["c2", "malware"],
                    }
                ]
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["total"] == 1
        assert data["ingested"] == 1
        assert data["duplicates"] == 0
        assert data["errors"] == 0
        assert data["processing_status"] == "completed"

    async def test_ingest_iocs_deduplication(
        self, client: AsyncClient, access_token: str
    ):
        """Test that duplicate IOCs are skipped."""
        ioc_data = {
            "ioc_value": "malware.example.com",
            "ioc_type": "domain",
            "confidence": 70,
            "severity": "medium",
        }

        # First ingestion
        r1 = await client.post(
            "/api/v1/iocs/ingest",
            json={"iocs": [ioc_data]},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert r1.json()["ingested"] == 1

        # Second ingestion (same IOC)
        r2 = await client.post(
            "/api/v1/iocs/ingest",
            json={"iocs": [ioc_data]},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        data = r2.json()
        assert data["ingested"] == 0
        assert data["duplicates"] == 1

    async def test_ingest_iocs_invalid_type(
        self, client: AsyncClient, access_token: str
    ):
        """Test that invalid IOC type returns error."""
        response = await client.post(
            "/api/v1/iocs/ingest",
            json={
                "iocs": [
                    {
                        "ioc_value": "test",
                        "ioc_type": "invalid_type_xyz",
                    }
                ]
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 202
        data = response.json()
        assert data["errors"] == 1
        assert data["processing_status"] == "partial_error"

    async def test_list_iocs_success(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test listing IOCs with pagination."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "10.0.0.1", "ioc_type": "ipv4", "confidence": 50},
            {"ioc_value": "evil.com", "ioc_type": "domain", "confidence": 80},
            {"ioc_value": "d41d8cd98f00b204e9800998ecf8427e", "ioc_type": "md5", "confidence": 60},
        ], organization_id=1)

        response = await client.get(
            "/api/v1/iocs?page=1&limit=50",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "iocs" in data
        assert "total" in data
        assert data["total"] >= 3

    async def test_list_iocs_filtering_type(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test filtering IOCs by type."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "10.0.0.2", "ioc_type": "ipv4", "confidence": 50},
            {"ioc_value": "phishing.net", "ioc_type": "domain", "confidence": 70},
        ], organization_id=1)
        response = await client.get(
            "/api/v1/iocs?type=domain",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        for ioc in data["iocs"]:
            assert ioc["ioc_type"] == "domain"

    async def test_get_ioc_detail(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test getting IOC detail."""
        service = IOCService(db)
        result = await service.ingest_iocs([
            {"ioc_value": "8.8.8.8", "ioc_type": "ipv4", "confidence": 90},
        ], organization_id=1)
        # Get the created IOC
        iocs, _ = await service.list_iocs(organization_id=1, search="8.8.8.8")
        assert len(iocs) > 0
        ioc_id = iocs[0].id

        response = await client.get(
            f"/api/v1/iocs/{ioc_id}",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["ioc_value"] == "8.8.8.8"
        assert data["ioc_type"] == "ipv4"
        assert "relationships" in data

    async def test_get_ioc_detail_not_found(
        self, client: AsyncClient, access_token: str
    ):
        """Test getting non-existent IOC returns 404."""
        response = await client.get(
            "/api/v1/iocs/99999",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response.status_code == 404

    async def test_enrich_ioc(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test enriching an IOC."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "45.33.32.156", "ioc_type": "ipv4", "confidence": 75},
        ], organization_id=1)
        iocs, _ = await service.list_iocs(organization_id=1, search="45.33.32.156")
        ioc_id = iocs[0].id

        response = await client.post(
            f"/api/v1/iocs/{ioc_id}/enrich",
            json={"enrichment_source": "test", "force": True},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ("enriched", "active")
        assert "enrichment_data" in data

    async def test_correlate_ioc(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test IOC correlation."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "91.121.87.34", "ioc_type": "ipv4", "confidence": 85, "threat_actor": "APT29"},
            {"ioc_value": "apt29-c2.evil.com", "ioc_type": "domain", "confidence": 80, "threat_actor": "APT29"},
        ], organization_id=1)
        iocs, _ = await service.list_iocs(organization_id=1, search="91.121.87.34")
        ioc_id = iocs[0].id

        response = await client.post(
            "/api/v1/iocs/correlate",
            json={"ioc_id": ioc_id},
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "source_ioc" in data
        assert "related_iocs" in data

    async def test_lookup_ioc(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test IOC lookup by value."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "test-lookup-value.com", "ioc_type": "domain", "confidence": 65},
        ], organization_id=1)
        response = await client.get(
            "/api/v1/iocs/lookup?value=test-lookup-value.com",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "test-lookup-value" in data["ioc_value"]

    async def test_lookup_ioc_not_found(
        self, client: AsyncClient, access_token: str
    ):
        """Test lookup returns 404 for non-existent value."""
        response = await client.get(
            "/api/v1/iocs/lookup?value=nonexistent_value_xyz_123",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert response.status_code == 404

    async def test_subscribe_threat_feed(
        self, client: AsyncClient, access_token: str
    ):
        """Test subscribing to a threat feed."""
        response = await client.post(
            "/api/v1/iocs/feed-subscribe",
            json={
                "name": "AlienVault OTX",
                "feed_type": "stix",
                "url": "https://otx.alienvault.com/api/v1/indicators",
                "api_key": "test-key-12345",
                "poll_interval_minutes": 120,
                "filter_tlp_max": "green",
                "filter_types": ["ipv4", "domain"],
            },
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "AlienVault OTX"
        assert data["feed_type"] == "stix"
        assert data["is_active"] is True

    async def test_get_ioc_stats(
        self, client: AsyncClient, access_token: str, db: AsyncSession
    ):
        """Test getting IOC statistics."""
        service = IOCService(db)
        await service.ingest_iocs([
            {"ioc_value": "10.0.0.99", "ioc_type": "ipv4", "confidence": 50},
        ], organization_id=1)
        response = await client.get(
            "/api/v1/iocs/summary",
            headers={"Authorization": f"Bearer {access_token}"},
        )

        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "by_type" in data
        assert "by_severity" in data


@pytest.mark.asyncio
class TestIOCService:
    """Unit tests for IOCService."""

    async def test_calculate_hash_deterministic(self):
        """Test that IOC hashing is deterministic."""
        from app.services.ioc import calculate_ioc_hash
        hash1 = calculate_ioc_hash("ipv4", "192.168.1.1")
        hash2 = calculate_ioc_hash("ipv4", "192.168.1.1")
        assert hash1 == hash2

    async def test_calculate_hash_normalization(self):
        """Test that IOC hashing normalizes case."""
        from app.services.ioc import calculate_ioc_hash
        hash1 = calculate_ioc_hash("domain", "Evil.com")
        hash2 = calculate_ioc_hash("domain", "evil.com")
        assert hash1 == hash2

    async def test_ingest_validation(self, db: AsyncSession):
        """Test IOCService validation."""
        service = IOCService(db)
        result = await service.ingest_iocs([], organization_id=1)
        assert result["total"] == 0
        assert result["ingested"] == 0
