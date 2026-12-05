"""Payload Generator Agent — Security assessment payloads for authorized testing.

The Payload Generator Agent handles:
- Generate obfuscated PowerShell, VBA, HTA, and other payloads
- Payload encoding (base64, XOR, AES)
- AMSI/EDR evasion research
- Sandbox detection checks
"""

import logging
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.tools.registry.registry import ToolRegistry
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

PAYLOAD_TEMPLATES = {
    "powershell": {
        "extension": ".ps1",
        "description": "PowerShell one-liner or script",
        "default_evasion": ["amsi_bypass", "string_obfuscation"],
    },
    "vba": {
        "extension": ".vba",
        "description": "VBA macro for Office documents",
        "default_evasion": ["variable_obfuscation", "dead_code"],
    },
    "hta": {
        "extension": ".hta",
        "description": "HTML Application payload",
        "default_evasion": ["html_encoding", "js_obfuscation"],
    },
    "shellcode": {
        "extension": ".bin",
        "description": "Position-independent shellcode",
        "default_evasion": ["xor_encoder", "insert_noop"],
    },
    "exe": {
        "extension": ".exe",
        "description": "Windows Portable Executable",
        "default_evasion": ["packer", "section_encryption"],
    },
    "dll": {
        "extension": ".dll",
        "description": "DLL payload for sideloading",
        "default_evasion": ["export_obfuscation", "checksum_bypass"],
    },
    "macro": {
        "extension": ".bas",
        "description": "Office macro (VBA project)",
        "default_evasion": ["variable_obfuscation", "dead_code", "splitting"],
    },
}


class PayloadGeneratorAgent(BaseAgent):
    """Payload Generator Agent — Generate assessment payloads."""

    AGENT_TYPE = AgentType.RED_TEAM
    AGENT_CAPABILITIES = [
        AgentCapability.PAYLOAD_GENERATION,
    ]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Payload Generator Agent."""
        metadata = AgentMetadata(
            name="payload_generator",
            description="PayloadGeneratorAgent — generates obfuscated security assessment payloads",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["red_team", "payload", "obfuscation", "evasion"],
        )
        super().__init__(metadata)

    async def initialize(self) -> None:
        """Initialize Payload Generator resources."""
        logger.info("Payload Generator Agent initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute payload generation task.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with payload output
        """
        self._mark_busy(str(context.task_id))
        started_at = datetime.now(timezone.utc)

        try:
            payload = context.payload or {}
            task_type = payload.get("task_type", "generate")
            params = payload.get("parameters", {})

            if task_type == "generate":
                output = await self._generate_payload(params)
            elif task_type == "encode":
                output = await self._encode_payload(params)
            elif task_type == "evasion_check":
                output = await self._check_evasion(params)
            elif task_type == "sandbox_check":
                output = await self._check_sandbox_detection(params)
            else:
                output = await self._generate_payload(params)

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Payload Generator execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                error=str(e),
            )

    async def _generate_payload(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a payload in the specified format.

        Args:
            parameters: format, target_os, lhost, lport, evasion

        Returns:
            Payload generation results
        """
        fmt = parameters.get("format", "powershell")
        target_os = parameters.get("target_os", "windows")
        lhost = parameters.get("lhost", "127.0.0.1")
        lport = parameters.get("lport", 4444)
        evasion = parameters.get("evasion", [])

        template = PAYLOAD_TEMPLATES.get(fmt, PAYLOAD_TEMPLATES["powershell"])
        if not evasion:
            evasion = template["default_evasion"]

        # Try ToolRegistry for real payload generation
        try:
            registry = await ToolRegistry.get_instance()
            tool = await registry.get_tool_by_name("payload_generator")
            req = self._make_tool_request("payload_generator", "generate", {
                "format": fmt,
                "os": target_os,
                "lhost": lhost,
                "lport": lport,
                "evasion": evasion,
            })
            result = await tool.execute(req)
            tool_output = result.normalized_output if hasattr(result, 'normalized_output') else {}
        except Exception:
            tool_output = {}

        if not tool_output:
            return {
                "format": fmt,
                "target_os": target_os,
                "evasion_techniques": evasion,
                "status": "unavailable",
                "summary": "Payload generation unavailable: tool is not configured or reachable.",
                "confidence": 0.0,
            }

        return {
            "format": fmt,
            "target_os": target_os,
            "extension": template["extension"],
            "lhost": lhost,
            "lport": lport,
            "evasion_techniques": evasion,
            "status": "generated",
            "tool_output": tool_output,
            "summary": f"Payload generated: {fmt} for {target_os} ({len(evasion)} evasion technique(s))",
            "confidence": 0.85,
        }

    async def _encode_payload(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Encode an existing payload using real stdlib base64 or XOR encoding.

        Args:
            parameters: encoding (base64, xor), payload_data, xor_key (optional int)

        Returns:
            Encoded payload metadata and output
        """
        import base64

        encoding = str(parameters.get("encoding", "base64")).strip().lower()
        payload_data = str(parameters.get("payload_data", ""))
        raw_bytes = payload_data.encode("utf-8")

        if encoding == "base64":
            encoded_val = base64.b64encode(raw_bytes).decode("ascii")
            return {
                "encoding": "base64",
                "result": encoded_val,
                "original_size_bytes": len(raw_bytes),
                "encoded_size_bytes": len(encoded_val),
                "status": "encoded",
                "summary": f"Payload encoded with base64 ({len(raw_bytes)} -> {len(encoded_val)} bytes)",
            }

        if encoding == "xor":
            xor_key = int(parameters.get("xor_key", 0xAB)) & 0xFF
            xored_hex = bytes(b ^ xor_key for b in raw_bytes).hex()
            return {
                "encoding": "xor",
                "result": {"key": hex(xor_key), "ciphertext_hex": xored_hex},
                "original_size_bytes": len(raw_bytes),
                "encoded_size_bytes": len(raw_bytes),
                "status": "encoded",
                "summary": f"Payload XOR-encoded with key {hex(xor_key)} ({len(raw_bytes)} bytes)",
            }

        return {
            "encoding": encoding,
            "result": None,
            "original_size_bytes": len(raw_bytes),
            "encoded_size_bytes": 0,
            "status": "unavailable",
            "summary": f"Encoding '{encoding}' is unavailable without managed key provisioning.",
        }

    async def _check_evasion(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Check evasion effectiveness against simulated detections.

        Args:
            parameters: payload_hash, techniques

        Returns:
            Evasion check results
        """
        # No real evasion testing tooling is wired — return unavailable.
        techniques = parameters.get("techniques", ["amsi_bypass", "string_obfuscation"])
        return {
            "techniques_tested": techniques,
            "detection_results": [],
            "overall_detection_rate": "unavailable",
            "status": "unavailable",
            "summary": "Evasion check unavailable: no evasion testing tool is configured (Phase 4 required).",
        }

    async def _check_sandbox_detection(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Check if payload has sandbox detection built in.

        Args:
            parameters: payload_type

        Returns:
            Sandbox detection capabilities
        """
        # No real sandbox testing tooling is wired — return unavailable.
        return {
            "checks": [],
            "sandbox_evasion_score": 0.0,
            "status": "unavailable",
            "summary": "Sandbox detection check unavailable: no tool is configured (Phase 4 required).",
        }

    @staticmethod
    def _sample_command(fmt: str, lhost: str, lport: int) -> str:
        """Generate a sample command for the payload format.

        Args:
            fmt: Payload format
            lhost: Listener host
            lport: Listener port

        Returns:
            Sample command string
        """
        samples = {
            "powershell": f'powershell -enc SQBFAFgAIABOAEUAVwAtAE8AQgBKAEUAQwBUAC...',
            "vba": "Sub AutoOpen()\n    Shell \"powershell -enc ...\"\nEnd Sub",
            "hta": f'<script>var r=new ActiveXObject("WScript.Shell");r.Run("powershell -enc ...")</script>',
        }
        return samples.get(fmt, f"# {fmt} payload for {lhost}:{lport}")

    @staticmethod
    def _make_tool_request(tool_name: str, action: str, params: Dict) -> Any:
        """Create a ToolExecutionRequest for tool calls."""
        from app.tools.base.models import ToolExecutionRequest

        return ToolExecutionRequest(
            tool_name=tool_name,
            action=action,
            parameters=params,
        )

    async def health_check(self) -> "AgentHealthReport":
        """Health check."""
        from app.agents.base.models import AgentHealthReport

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="Payload Generator Agent ready",
            checked_at=datetime.now(timezone.utc),
        )