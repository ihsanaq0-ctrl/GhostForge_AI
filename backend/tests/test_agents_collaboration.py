"""Unit tests for Phase 4.3: Multi-Agent Collaboration.

Tests cover:
- SOCAgent: alert triage, investigation
- DFIRAgent: evidence collection, timeline
- ReconAgent: asset discovery
- ThreatHunterAgent: IOC enrichment
- CollaborationPipeline: chain, fan_out, consensus
- Agent API listing
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.agents.base.models import AgentExecutionContext
from app.agents.collaboration.models import (
    AgentHandoff,
    AgentResult,
    CollaborativeTask,
    CollaborationStrategy,
)
from app.agents.collaboration.pipeline import CollaborationPipeline


# ====== Fixtures ======


@pytest.fixture
def exec_context():
    """Base AgentExecutionContext for tests."""
    return AgentExecutionContext(
        task_id=str(uuid4()),
        capability="threat_hunting",
        payload={
            "task_type": "alert",
            "description": "Test investigation",
            "parameters": {
                "severity": "high",
                "title": "Suspicious Login",
                "source": "wazuh",
                "mitre_tactics": ["initial_access", "persistence"],
                "event_data": {"host": "workstation-01", "source_ip": "10.0.0.5"},
            },
        },
        organization_id=1,
        user_id=1,
        correlation_id="test-correlation",
    )


# ====== SOCAgent Tests ======


class TestSOCAgent:
    """Test SOC Agent alert triage and investigation."""

    @pytest.mark.asyncio
    async def test_soc_triage_alert(self, exec_context):
        """Test SOC agent triages a high-severity alert."""
        from app.agents.soc_agent import SOCAgent

        agent = SOCAgent()
        result = await agent.execute(exec_context)

        assert result.status == ExecutionStatus.SUCCESS
        output = result.output or {}
        assert "summary" in output
        assert output.get("confidence", 0) > 0.5
        assert "iocs" in output
        assert "recommendations" in output.get("findings", {})

    @pytest.mark.asyncio
    async def test_soc_triage_critical_escalates(self):
        """Critical alerts should recommend escalation."""
        from app.agents.soc_agent import SOCAgent

        agent = SOCAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="threat_hunting",
            payload={
                "task_type": "alert",
                "description": "Critical alert test",
                "parameters": {
                    "severity": "critical",
                    "title": "Ransomware Detected",
                    "source": "wazuh",
                    "mitre_tactics": ["impact", "defense_evasion"],
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        output = result.output or {}
        findings = output.get("findings", {})
        assert findings.get("needs_escalation", False) is True

    @pytest.mark.asyncio
    async def test_soc_continue_investigation_with_handoff(self):
        """Test SOC handles handoff from another agent."""
        from app.agents.soc_agent import SOCAgent

        agent = SOCAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="threat_hunting",
            payload={
                "task_type": "investigation",
                "description": "Continue from DFIR",
                "handoff": {
                    "source_agent": "dfir",
                    "findings": {"evidence": ["file_1", "file_2"]},
                    "iocs": ["203.0.113.5"],
                    "affected_hosts": ["workstation-01"],
                    "summary": "DFIR collected evidence",
                    "confidence": 0.8,
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_soc_metadata(self):
        """Test SOC agent metadata is correct."""
        from app.agents.soc_agent import SOCAgent

        agent = SOCAgent()
        assert agent.metadata.name == "soc"
        assert agent.AGENT_TYPE == AgentType.BLUE_TEAM
        assert AgentCapability.THREAT_HUNTING in agent.AGENT_CAPABILITIES


# ====== DFIRAgent Tests ======


class TestDFIRAgent:
    """Test DFIR Agent evidence collection."""

    @pytest.mark.asyncio
    async def test_dfir_collect_evidence(self):
        """Test DFIR collects forensic evidence."""
        from app.agents.dfir_agent import DFIRAgent

        agent = DFIRAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="forensics",
            payload={
                "task_type": "incident_response",
                "description": "Investigate host",
                "parameters": {
                    "host": "workstation-01",
                    "severity": "high",
                    "artifacts": ["processes", "connections", "registry"],
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        assert result.status == ExecutionStatus.SUCCESS
        output = result.output or {}
        assert "affected_hosts" in output
        assert "timeline" in output
        assert len(output.get("affected_hosts", [])) > 0
        assert output.get("confidence", 0) > 0.5

    @pytest.mark.asyncio
    async def test_dfir_handoff(self):
        """Test DFIR continues from SOC handoff."""
        from app.agents.dfir_agent import DFIRAgent

        agent = DFIRAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="forensics",
            payload={
                "task_type": "incident_response",
                "description": "Continue from SOC",
                "handoff": {
                    "source_agent": "soc",
                    "iocs": ["203.0.113.5"],
                    "affected_hosts": ["workstation-01"],
                    "summary": "SOC triage completed",
                    "confidence": 0.7,
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        assert result.status == ExecutionStatus.SUCCESS

    @pytest.mark.asyncio
    async def test_dfir_metadata(self):
        """Test DFIR agent metadata."""
        from app.agents.dfir_agent import DFIRAgent

        agent = DFIRAgent()
        assert agent.metadata.name == "dfir"
        assert agent.AGENT_TYPE == AgentType.DFIR
        assert AgentCapability.FORENSICS in agent.AGENT_CAPABILITIES


# ====== ReconAgent Tests ======


class TestReconAgent:
    """Test Recon Agent asset discovery."""

    @pytest.mark.asyncio
    async def test_recon_discover_assets(self):
        """Test Recon discovers assets when approved by RoE and nmap returns hosts."""
        from unittest.mock import AsyncMock, MagicMock, patch
        from app.agents.recon_agent import ReconAgent
        from app.tools.base.types import ExecutionStatus

        agent = ReconAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="recon",
            payload={
                "task_type": "red_team",
                "description": "Discover assets",
                "parameters": {
                    "target": "example.com",
                    "scope": "internal",
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        mock_nmap = MagicMock()
        mock_nmap.execute = AsyncMock(
            return_value=MagicMock(
                status=ExecutionStatus.SUCCESS,
                normalized_output={"hosts": [{"host": "example.com"}], "open_ports": [443]},
            )
        )
        mock_registry = MagicMock()
        mock_registry.get_tool_by_name = AsyncMock(side_effect=[mock_nmap, LookupError("no nuclei")])

        with (
            patch(
                "app.repositories.rules_of_engagement.RuleOfEngagementRepository.is_target_approved",
                new_callable=AsyncMock,
                return_value=True,
            ),
            patch("app.agents.recon_agent.ToolRegistry.get_instance", new_callable=AsyncMock, return_value=mock_registry),
        ):
            result = await agent.execute(context)

        assert result.status == ExecutionStatus.SUCCESS
        output = result.output or {}
        assert "discovered_assets" in output
        assert output.get("discovered_assets") == ["example.com"]
        assert output.get("open_ports") == [443]

    @pytest.mark.asyncio
    async def test_recon_metadata(self):
        """Test Recon agent metadata."""
        from app.agents.recon_agent import ReconAgent

        agent = ReconAgent()
        assert agent.metadata.name == "recon"
        assert agent.AGENT_TYPE == AgentType.RED_TEAM
        assert AgentCapability.RECON in agent.AGENT_CAPABILITIES


# ====== ThreatHunterAgent Tests ======


class TestThreatHunterAgent:
    """Test Threat Hunter Agent IOC enrichment."""

    @pytest.mark.asyncio
    async def test_threat_hunter_enrich(self):
        """Test Threat Hunter enriches IOCs with fallback (no tools = returns summary)."""
        from app.agents.threat_hunter import ThreatHunterAgent

        agent = ThreatHunterAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="ioc_enrichment",
            payload={
                "task_type": "threat_hunt",
                "description": "Enrich indicators",
                "parameters": {
                    "iocs": ["203.0.113.5", "malware.example.com"],
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        assert result.status == ExecutionStatus.SUCCESS
        output = result.output or {}
        assert "summary" in output
        assert "iocs" in output

    @pytest.mark.asyncio
    async def test_threat_hunter_handoff(self):
        """Test Threat Hunter continues from DFIR handoff."""
        from app.agents.threat_hunter import ThreatHunterAgent

        agent = ThreatHunterAgent()
        context = AgentExecutionContext(
            task_id=str(uuid4()),
            capability="ioc_enrichment",
            payload={
                "task_type": "threat_hunt",
                "description": "Hunt from DFIR evidence",
                "handoff": {
                    "source_agent": "dfir",
                    "iocs": ["203.0.113.5", "malware.exe"],
                    "affected_hosts": ["workstation-01"],
                    "summary": "DFIR completed evidence collection",
                    "confidence": 0.75,
                },
            },
            organization_id=1,
            user_id=1,
            correlation_id="test",
        )

        result = await agent.execute(context)
        assert result.status == ExecutionStatus.SUCCESS
        assert "enriched_iocs" in ((result.output or {}).get("findings", {})) or "enriched_iocs" in (result.output or {})

    @pytest.mark.asyncio
    async def test_threat_hunter_metadata(self):
        """Test Threat Hunter metadata."""
        from app.agents.threat_hunter import ThreatHunterAgent

        agent = ThreatHunterAgent()
        assert agent.metadata.name == "threat_hunter"
        assert agent.AGENT_TYPE == AgentType.THREAT_INTEL


# ====== Collaboration Models Tests ======


class TestCollaborationModels:
    """Test collaboration Pydantic models."""

    def test_agent_result_defaults(self):
        r = AgentResult(agent_name="soc", agent_type="blue_team", success=True)
        assert r.confidence == 0.5
        assert r.execution_time_ms == 0.0
        assert r.tool_calls == 0
        assert r.error is None

    def test_agent_handoff_defaults(self):
        h = AgentHandoff(source_agent="soc", task_type="alert")
        assert h.iocs == []
        assert h.affected_hosts == []
        assert h.timeline == []
        assert h.confidence == 0.5

    def test_collaboration_strategy_values(self):
        assert CollaborationStrategy.CHAIN == "chain"
        assert CollaborationStrategy.FAN_OUT == "fan_out"
        assert CollaborationStrategy.CONSENSUS == "consensus"


# ====== CollaborationPipeline Tests ======


class TestCollaborationPipeline:
    """Test multi-agent collaboration pipeline."""

    @pytest.mark.asyncio
    async def test_chain_collaboration(self):
        """Test chain (SOC -> DFIR -> Threat Hunter) collaboration."""
        from app.agents.soc_agent import SOCAgent
        from app.agents.dfir_agent import DFIRAgent
        from app.agents.threat_hunter import ThreatHunterAgent

        pipeline = CollaborationPipeline()
        task = CollaborativeTask(
            strategy=CollaborationStrategy.CHAIN,
            task_type="investigation",
            description="Investigate suspicious login alert",
            agent_names=["soc", "dfir", "threat_hunter"],
            organization_id=1,
            user_id=1,
            parameters={
                "severity": "high",
                "title": "Suspicious Login",
                "initial_iocs": ["203.0.113.5"],
                "initial_hosts": ["workstation-01"],
            },
        )

        agents = {
            "soc": SOCAgent(),
            "dfir": DFIRAgent(),
            "threat_hunter": ThreatHunterAgent(),
        }

        result = await pipeline.run(task, agents)

        assert result.status == "completed"
        assert len(result.results) == 3
        assert result.handoff is not None

        # All agents should have succeeded
        for r in result.results:
            assert r.success, f"Agent {r.agent_name} failed: {r.error}"

        # Handoff should have accumulated data
        assert len(result.handoff.iocs) > 0 or len(result.handoff.findings) > 0

    @pytest.mark.asyncio
    async def test_fan_out_collaboration(self):
        """Test fan-out parallel collaboration."""
        from app.agents.soc_agent import SOCAgent
        from app.agents.dfir_agent import DFIRAgent
        from app.agents.recon_agent import ReconAgent

        pipeline = CollaborationPipeline()
        task = CollaborativeTask(
            strategy=CollaborationStrategy.FAN_OUT,
            task_type="investigation",
            description="Parallel investigation",
            agent_names=["soc", "dfir", "recon"],
            organization_id=1,
            user_id=1,
        )

        agents = {
            "soc": SOCAgent(),
            "dfir": DFIRAgent(),
            "recon": ReconAgent(),
        }

        result = await pipeline.run(task, agents)

        assert result.status == "completed"
        assert len(result.results) == 3
        assert all(r.success for r in result.results)

    @pytest.mark.asyncio
    async def test_consensus_collaboration(self):
        """Test consensus voting collaboration."""
        from app.agents.soc_agent import SOCAgent
        from app.agents.dfir_agent import DFIRAgent
        from app.agents.recon_agent import ReconAgent

        pipeline = CollaborationPipeline()
        task = CollaborativeTask(
            strategy=CollaborationStrategy.CONSENSUS,
            task_type="verdict",
            description="Determine if alert is true positive",
            agent_names=["soc", "dfir", "recon"],
            organization_id=1,
            user_id=1,
        )

        agents = {
            "soc": SOCAgent(),
            "dfir": DFIRAgent(),
            "recon": ReconAgent(),
        }

        result = await pipeline.run(task, agents)

        assert result.status == "completed"
        assert len(result.results) == 3
        assert result.handoff is not None

        # Consensus should have voting data
        findings = result.handoff.findings
        assert "consensus_confidence" in findings
        assert "verdict" in findings

    @pytest.mark.asyncio
    async def test_missing_agent(self):
        """Test pipeline handles missing agent gracefully."""
        pipeline = CollaborationPipeline()
        task = CollaborativeTask(
            strategy=CollaborationStrategy.CHAIN,
            task_type="test",
            description="Missing agent",
            agent_names=["nonexistent_agent"],
            organization_id=1,
            user_id=1,
        )

        result = await pipeline.run(task, {})

        assert result.status == "completed"
        assert len(result.results) == 1
        assert result.results[0].success is False
        assert "not found" in (result.results[0].error or "").lower()


# ====== Agent Base Types ======


class TestAgentTypes:
    """Test agent enum enhancements."""

    def test_browser_automation_capability(self):
        """BROWSER_AUTOMATION capability should exist."""
        assert hasattr(AgentCapability, "BROWSER_AUTOMATION")
        assert AgentCapability.BROWSER_AUTOMATION == "browser_automation"

    def test_evidence_collection_capability(self):
        """EVIDENCE_COLLECTION capability should exist."""
        assert hasattr(AgentCapability, "EVIDENCE_COLLECTION")
        assert AgentCapability.EVIDENCE_COLLECTION == "evidence_collection"
