"""Tests for red team agents and purple team coordinator."""

import pytest
from datetime import datetime
from uuid import UUID

from app.agents.base.models import AgentExecutionContext, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType
from app.agents.red_team_agent import RedTeamAgent
from app.agents.phishing_simulation_agent import PhishingSimulationAgent
from app.agents.c2_agent import C2Agent
from app.agents.payload_generator_agent import PayloadGeneratorAgent
from app.agents.purple_team_coordinator import PurpleTeamCoordinator


def make_context(task_type: str = "campaign", params: dict = None) -> AgentExecutionContext:
    return AgentExecutionContext(
        task_id="test-001",
        capability=AgentCapability.VULNERABILITY_VERIFICATION,
        payload={"task_type": task_type, "parameters": params or {}},
        organization_id=1,
        user_id=1,
        correlation_id="corr-001",
    )


class TestRedTeamAgent:
    """Tests for RedTeamAgent (Items 28, 33)."""

    @pytest.mark.asyncio
    async def test_initialize(self):
        agent = RedTeamAgent()
        await agent.initialize()
        assert agent.metadata.name == "red_team"
        assert agent.metadata.agent_type == AgentType.RED_TEAM

    @pytest.mark.asyncio
    async def test_execute_campaign(self):
        agent = RedTeamAgent()
        result = await agent.execute(make_context("campaign", {"target": "10.0.1.0/24"}))
        assert result.status.value == "success"
        assert result.output is not None
        assert "campaign_id" in result.output
        assert "phase_results" in result.output

    @pytest.mark.asyncio
    async def test_execute_verify(self):
        agent = RedTeamAgent()
        result = await agent.execute(make_context("verify", {
            "target": "web-01", "vuln_type": "sqli",
        }))
        assert result.status.value == "success"
        assert result.output.get("vulnerability_type") == "sqli"

    @pytest.mark.asyncio
    async def test_execute_exploit(self):
        agent = RedTeamAgent()
        result = await agent.execute(make_context("exploit", {
            "target": "web-01", "vuln_type": "rce",
        }))
        assert result.status.value == "success"
        assert result.output.get("exploitation_attempted") is False
        assert result.output.get("status") == "unavailable"

    @pytest.mark.asyncio
    async def test_handoff(self):
        agent = RedTeamAgent()
        result = await agent.execute(make_context("unknown", {"handoff": {
            "source_agent": "soc", "findings": {"severity": "high"},
            "iocs": ["10.0.0.1"],
        }}))
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_health_check(self):
        agent = RedTeamAgent()
        await agent.initialize()
        health = await agent.health_check()
        assert health.healthy is True


class TestPhishingSimulationAgent:
    """Tests for PhishingSimulationAgent (Item 29)."""

    @pytest.mark.asyncio
    async def test_initialize(self):
        agent = PhishingSimulationAgent()
        await agent.initialize()
        assert agent.metadata.name == "phishing_sim"
        assert AgentCapability.PHISHING in agent.metadata.capabilities

    @pytest.mark.asyncio
    async def test_launch_campaign(self):
        agent = PhishingSimulationAgent()
        result = await agent.execute(make_context("campaign", {
            "targets": ["user1@test.com", "user2@test.com"],
            "template": "credential_harvest",
        }))
        assert result.status.value == "success"
        assert "campaign_id" in result.output
        assert result.output.get("targets_count") == 2

    @pytest.mark.asyncio
    async def test_track_campaign(self):
        agent = PhishingSimulationAgent()
        result = await agent.execute(make_context("track", {"campaign_id": "PHISH-001"}))
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_health_check(self):
        agent = PhishingSimulationAgent()
        await agent.initialize()
        health = await agent.health_check()
        assert health.healthy is True


class TestC2Agent:
    """Tests for C2Agent (Item 30)."""

    @pytest.mark.asyncio
    async def test_initialize(self):
        agent = C2Agent()
        await agent.initialize()
        assert agent.metadata.name == "c2-agent"
        assert AgentCapability.C2_OPERATIONS in agent.metadata.capabilities

    @pytest.mark.asyncio
    async def test_deploy(self):
        agent = C2Agent()
        result = await agent.execute(make_context("deploy", {
            "framework": "sliver", "domain": "test.ghostforge.io",
        }))
        assert result.status.value == "success"
        assert result.output.get("status") == "unavailable"

    @pytest.mark.asyncio
    async def test_teardown(self):
        agent = C2Agent()
        result = await agent.execute(make_context("teardown", {
            "framework": "sliver", "deployment_id": "dep-001",
        }))
        assert result.status.value == "success"
        assert result.output.get("status") == "unavailable"

    @pytest.mark.asyncio
    async def test_generate_payload(self):
        agent = C2Agent()
        result = await agent.execute(make_context("payload", {
            "format": "exe", "target_os": "windows",
        }))
        assert result.status.value == "success"
        assert result.output.get("status") == "unavailable"

    @pytest.mark.asyncio
    async def test_monitor_beacons(self):
        agent = C2Agent()
        result = await agent.execute(make_context("beacons", {
            "framework": "sliver", "deployment_id": "dep-001",
        }))
        assert result.status.value == "success"
        assert result.output.get("beacon_details") == []
        assert result.output.get("status") == "unavailable"

    @pytest.mark.asyncio
    async def test_opsec(self):
        agent = C2Agent()
        result = await agent.execute(make_context("opsec", {}))
        assert result.status.value == "success"
        assert result.output.get("overall_status") == "unavailable"

    @pytest.mark.asyncio
    async def test_health_check(self):
        agent = C2Agent()
        await agent.initialize()
        health = await agent.health_check()
        assert health.healthy is True


class TestPayloadGeneratorAgent:
    """Tests for PayloadGeneratorAgent (Item 31)."""

    @pytest.mark.asyncio
    async def test_initialize(self):
        agent = PayloadGeneratorAgent()
        await agent.initialize()
        assert agent.metadata.name == "payload_generator"

    @pytest.mark.asyncio
    async def test_generate_powershell(self):
        agent = PayloadGeneratorAgent()
        result = await agent.execute(make_context("generate", {
            "format": "powershell", "lhost": "10.0.0.1", "lport": 4444,
        }))
        assert result.status.value == "success"
        assert result.output.get("format") == "powershell"

    @pytest.mark.asyncio
    async def test_encode(self):
        agent = PayloadGeneratorAgent()
        result = await agent.execute(make_context("encode", {
            "encoding": "base64", "payload_data": "test",
        }))
        assert result.status.value == "success"
        assert result.output.get("result") == "dGVzdA=="
        assert result.output.get("status") == "encoded"

    @pytest.mark.asyncio
    async def test_evasion_check(self):
        agent = PayloadGeneratorAgent()
        result = await agent.execute(make_context("evasion_check", {
            "techniques": ["amsi_bypass", "string_obfuscation"],
        }))
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_sandbox_check(self):
        agent = PayloadGeneratorAgent()
        result = await agent.execute(make_context("sandbox_check", {}))
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_health_check(self):
        agent = PayloadGeneratorAgent()
        await agent.initialize()
        health = await agent.health_check()
        assert health.healthy is True


class TestPurpleTeamCoordinator:
    """Tests for PurpleTeamCoordinator (Item 32)."""

    @pytest.mark.asyncio
    async def test_initialize(self):
        coord = PurpleTeamCoordinator()
        await coord.initialize()
        assert coord.metadata.name == "purple_team"

    @pytest.mark.asyncio
    async def test_run_exercise(self):
        coord = PurpleTeamCoordinator()
        result = await coord.execute(make_context("exercise", {
            "scenario_name": "phishing_to_beacon",
        }))
        assert result.status.value == "success"
        assert result.output.get("total_techniques") == 3
        assert "coverage_rate" in result.output

    @pytest.mark.asyncio
    async def test_generate_report(self):
        coord = PurpleTeamCoordinator()
        result = await coord.execute(make_context("report", {
            "exercise_ids": ["ex-001"],
        }))
        assert result.status.value == "success"

    @pytest.mark.asyncio
    async def test_get_scenario(self):
        coord = PurpleTeamCoordinator()
        result = await coord.execute(make_context("scenario", {
            "scenario_name": "lateral_movement",
        }))
        assert result.status.value == "success"
        assert result.output.get("scenario_name") == "lateral_movement"

    @pytest.mark.asyncio
    async def test_health_check(self):
        coord = PurpleTeamCoordinator()
        await coord.initialize()
        health = await coord.health_check()
        assert health.healthy is True
