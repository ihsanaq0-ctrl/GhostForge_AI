"""Phase B1 regression tests: Alerts, IOCs, Cases, Memory, Metasploit/Sliver, and Agents."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import msgpack
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.models import AgentExecutionContext
from app.agents.base.types import AgentCapability
from app.agents.payload_generator_agent import PayloadGeneratorAgent
from app.agents.phishing_simulation_agent import PhishingSimulationAgent
from app.agents.purple_team_coordinator import PurpleTeamCoordinator
from app.agents.recon_agent import ReconAgent
from app.models.alert import Alert, AlertMitreMapping, AlertNote, AlertSeverity, AlertStatus
from app.models.ioc import IOC, IOCStatus, IOCType, ThreatFeed
from app.services.alert import AlertService
from app.services.case import CaseService
from app.services.ioc import IOCService
from app.tools.base.types import CredentialType, ExecutionStatus
from app.tools.integrations.red_team import MetasploitTool, SliverC2Tool


@pytest.mark.asyncio
async def test_alert_service_propagates_org_id_to_notes_and_mitre(db: AsyncSession):
    service = AlertService(db)
    res = await service.ingest_alerts(
        [
            {
                "source": "wazuh",
                "source_id": "b1-evt-1",
                "timestamp": "2026-12-01T00:00:00Z",
                "severity": "high",
                "title": "MITRE test alert",
                "mitre_tactics": ["Execution"],
                "mitre_techniques": ["T1059.001"],
            }
        ],
        organization_id=1,
    )
    assert res["ingested"] == 1

    alert_res = await db.execute(select(Alert).where(Alert.source_id == "b1-evt-1"))
    alert = alert_res.scalars().one()

    mitre_res = await db.execute(
        select(AlertMitreMapping).where(AlertMitreMapping.alert_id == alert.id)
    )
    assert mitre_res.scalars().one().organization_id == 1

    updated = await service.add_note(
        alert.id, author_id=1, content="Investigating", organization_id=1
    )
    assert updated is not None
    note_res = await db.execute(select(AlertNote).where(AlertNote.alert_id == alert.id))
    assert note_res.scalars().one().organization_id == 1


@pytest.mark.asyncio
async def test_ioc_get_feeds_does_not_overwrite_encrypted_db_columns(db: AsyncSession):
    service = IOCService(db)
    feed, err = await service.subscribe_feed(
        {
            "name": "Secure Feed",
            "feed_type": "csv",
            "url": "https://feeds.example.org/iocs.csv",
            "api_key": "super-secret-api-key",
            "password": "super-secret-password",
        },
        organization_id=1,
    )
    assert err is None and feed is not None
    stored_ciphertext_key = feed.api_key
    assert stored_ciphertext_key != "super-secret-api-key"

    feeds = await service.get_feeds(organization_id=1)
    assert len(feeds) == 1
    assert feeds[0].api_key == "super-secret-api-key"

    # Commit in the same session MUST NOT persist plaintext back into DB
    await db.commit()
    fresh = (
        await db.execute(select(ThreatFeed).where(ThreatFeed.id == feed.id))
    ).scalars().one()
    assert fresh.api_key == stored_ciphertext_key


@pytest.mark.asyncio
async def test_ioc_enrich_honest_when_unconfigured_and_real_when_configured(db: AsyncSession):
    service = IOCService(db)
    await service.ingest_iocs(
        [{"ioc_value": "198.51.100.77", "ioc_type": "ipv4", "confidence": 60}],
        organization_id=1,
    )
    iocs, _ = await service.list_iocs(organization_id=1, search="198.51.100.77")
    ioc = iocs[0]

    fake_registry = MagicMock()
    fake_registry.get_tool_by_name = AsyncMock(side_effect=LookupError("not registered"))
    with patch("app.tools.registry.registry.ToolRegistry.get_instance", AsyncMock(return_value=fake_registry)):
        enriched, err = await service.enrich_ioc(ioc.id, organization_id=1, force=True)

    assert err is None and enriched is not None
    assert enriched.status == IOCStatus.ACTIVE
    assert enriched.enrichment_data["configured"] is False
    assert enriched.asn_number is None

    # Configured provider path
    mock_tool = MagicMock()
    mock_tool._config_ok = True
    mock_tool.execute = AsyncMock(
        return_value=MagicMock(
            status=ExecutionStatus.SUCCESS,
            normalized_output={
                "country": "DE",
                "asn_number": 24940,
                "asn_name": "Hetzner",
                "abuseConfidenceScore": 90,
                "tags": ["scanner"],
            },
        )
    )
    fake_registry.get_tool_by_name = AsyncMock(return_value=mock_tool)
    with patch("app.tools.registry.registry.ToolRegistry.get_instance", AsyncMock(return_value=fake_registry)):
        enriched2, err2 = await service.enrich_ioc(
            ioc.id, organization_id=1, enrichment_source="abuseipdb", force=True
        )
    assert err2 is None and enriched2 is not None
    assert enriched2.status == IOCStatus.ENRICHED
    assert enriched2.country == "DE"
    assert enriched2.asn_number == 24940


@pytest.mark.asyncio
async def test_case_add_evidence_does_not_mutate_ioc_count(db: AsyncSession):
    service = CaseService(db)
    case, err = await service.create_case(
        {"title": "Evidence Case", "severity": "medium", "organization_id": 1},
        created_by=1,
    )
    assert err is None and case is not None
    assert case.ioc_count == 0

    ev, err = await service.add_evidence(
        case_id=case.id,
        evidence_data={
            "file_name": "sample.bin",
            "file_path": "/evidence/sample.bin",
            "mime_type": "application/octet-stream",
        },
        uploaded_by=1,
        organization_id=1,
    )
    assert err is None and ev is not None
    refreshed = await service.get_case(case.id, organization_id=1)
    assert refreshed.ioc_count == 0


@pytest.mark.asyncio
async def test_metasploit_and_sliver_tools():
    msf = MetasploitTool(host="127.0.0.1", port=55553, password="secret")
    assert msf.metadata.credential_type == CredentialType.USERNAME_PASSWORD

    # Oversized length prefix (>16 MiB) must abort cleanly
    reader = asyncio.StreamReader()
    reader.feed_data((32 * 1024 * 1024).to_bytes(4, "big"))
    writer = MagicMock()
    writer.write = MagicMock()
    writer.drain = AsyncMock()
    writer.close = MagicMock()
    writer.wait_closed = AsyncMock()

    with patch("asyncio.open_connection", AsyncMock(return_value=(reader, writer))):
        res = await msf._fetch_impl("list_sessions", {})
    assert res.success is False

    # Valid auth + token forwarding on list_sessions
    reader2 = asyncio.StreamReader()
    auth_frame = msgpack.packb({b"result": b"success", b"token": b"tok-123"})
    sess_frame = msgpack.packb({1: {"type": "meterpreter"}})
    reader2.feed_data(len(auth_frame).to_bytes(4, "big") + auth_frame)
    reader2.feed_data(len(sess_frame).to_bytes(4, "big") + sess_frame)
    reader2.feed_eof()
    written = []
    writer2 = MagicMock()
    writer2.write = lambda b: written.append(msgpack.unpackb(b))
    writer2.drain = AsyncMock()
    writer2.close = MagicMock()
    writer2.wait_closed = AsyncMock()

    with patch("asyncio.open_connection", AsyncMock(return_value=(reader2, writer2))):
        ok_res = await msf._fetch_impl("list_sessions", {})
    assert ok_res.success is True
    assert written[1].get("token") == "tok-123"

    sliver = SliverC2Tool(host="127.0.0.1", port=31337)
    assert sliver._config_ok is False


@pytest.mark.asyncio
async def test_agents_no_fabricated_metrics_or_ips():
    recon = ReconAgent()
    deep = await recon._deepen_recon({"affected_hosts": ["web-01.example.org"]})
    assert deep["affected_hosts"] == ["web-01.example.org"]
    assert deep["findings"]["additional_assets"] == []

    phish = PhishingSimulationAgent()
    report = await phish._generate_report({})
    assert report["status"] == "unavailable"
    assert report["total_targets"] == 0

    purple = PurpleTeamCoordinator()
    ctx = AgentExecutionContext(
        task_id=str(uuid4()),
        capability=AgentCapability.PURPLE_COORDINATION,
        correlation_id=str(uuid4()),
        organization_id=0,
        user_id=1,
        payload={"task_type": "exercise", "parameters": {"scenario_name": "phishing_to_beacon"}},
    )
    res = await purple.execute(ctx)
    assert res.output["telemetry_source"] == "unavailable"
    assert res.output["coverage_rate"] == 0.0

    gen = PayloadGeneratorAgent()
    xor_out = await gen._encode_payload({"encoding": "xor", "payload_data": "AB", "xor_key": 0x01})
    assert xor_out["status"] == "encoded"
    assert xor_out["result"]["ciphertext_hex"] == "4043"
    aes_out = await gen._encode_payload({"encoding": "aes", "payload_data": "AB"})
    assert aes_out["status"] == "unavailable"
