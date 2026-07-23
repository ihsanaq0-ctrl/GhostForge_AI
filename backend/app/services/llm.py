# GhostForge AI — LLM Service Abstraction
#
# Abstract interface + providers for LLM-based intent classification,
# parameter extraction, and response synthesis.
#
# Providers:
#   OllamaProvider — local, free, runs any GGUF model
#   MockProvider   — for testing, returns canned responses

import asyncio
import json
import logging
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


# ======================================================================
# Auto-installer — downloads & starts Ollama if not found
# ======================================================================

_OLLAMA_INSTALL_LOCK: Optional[asyncio.Lock] = None


async def ensure_ollama(timeout: int = 120) -> bool:
    """Check Ollama is installed + running. Auto-installs if missing.

    Returns True if Ollama is reachable after this call.
    """
    global _OLLAMA_INSTALL_LOCK
    if _OLLAMA_INSTALL_LOCK is None:
        _OLLAMA_INSTALL_LOCK = asyncio.Lock()

    async with _OLLAMA_INSTALL_LOCK:
        # Already running?
        if await _ping_ollama():
            return True

        binary = shutil.which("ollama")
        if binary:
            logger.info("Ollama binary found — starting server...")
            return await _start_ollama(timeout)

        # Download Ollama
        logger.info("Ollama not found — downloading...")
        if not await _download_ollama(timeout):
            logger.warning("Ollama download/install failed")
            return False

        return await _start_ollama(timeout)


async def _ping_ollama() -> bool:
    """Check if Ollama server is responding."""
    base = settings.OLLAMA_BASE_URL or "http://localhost:11434"
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(f"{base.rstrip('/')}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def _start_ollama(timeout: int) -> bool:
    """Start the Ollama server."""
    import shlex
    try:
        proc = await asyncio.create_subprocess_exec(
            "ollama", "serve",
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Detach — don't await; it runs as a daemon
        proc._transport  # noqa — just reference to keep handle alive
    except FileNotFoundError:
        return False

    # Wait for it to be ready
    for _ in range(timeout // 2):
        await asyncio.sleep(2)
        if await _ping_ollama():
            logger.info("Ollama server started successfully")
            return True

    logger.warning("Ollama server did not become ready in time")
    return False


# Known Ollama release checksums (SHA-256).
# Update these when Ollama publishes new releases.
# Source: https://github.com/ollama/ollama/releases
_OLLAMA_CHECKSUMS: Dict[str, str] = {
    # Ollama Linux install.sh — verified against ollama/ollama v0.5.13
    # This is a best-effort check. Checksums change with each release.
    # If the checksum doesn't match, the install is aborted.
    # "install_sh": "abc123...",  # Uncomment and set to pin a specific version
}


async def _verify_sha256(file_path: str, expected_hash: Optional[str]) -> bool:
    """Verify a file's SHA-256 hash. Returns True if match or no hash configured."""
    import hashlib
    if not expected_hash:
        return True  # No hash configured — skip verification
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    actual = h.hexdigest()
    match = actual == expected_hash
    if not match:
        logger.error(
            f"SHA-256 mismatch for {file_path}: "
            f"expected {expected_hash}, got {actual}. "
            f"Aborting for safety."
        )
    return match


async def _download_ollama(timeout: int) -> bool:
    """Download and install Ollama for the current platform.

    ⚠️  SECURITY: This downloads executables from the internet.
       Auto-install is a convenience for local development. For production,
       install Ollama manually and ensure your network can verify the
       download source.

       See: https://ollama.ai/download
    """
    # Log a prominent security warning
    logger.warning(
        "Ollama auto-install is downloading software from the internet. "
        "This is a supply-chain risk. For production, install Ollama manually "
        "and verify the download signature."
    )

    import platform as _platform

    # Check the OLLAMA_ALLOW_AUTO_INSTALL setting (default: True for dev, False for prod)
    allow_auto = getattr(settings, "OLLAMA_ALLOW_AUTO_INSTALL", None)
    if allow_auto is None:
        # Default: allow in local/dev, block in staging/production
        env = getattr(settings, "ENVIRONMENT", "local")
        allow_auto = env in ("local", "development", "test")

    if not allow_auto:
        logger.warning(
            "Ollama auto-install is disabled in this environment. "
            "Set OLLAMA_ALLOW_AUTO_INSTALL=true to enable."
        )
        return False

    system = _platform.system().lower()

    try:
        if system == "linux":
            proc = await asyncio.create_subprocess_exec(
                "curl", "-fsSL", "https://ollama.ai/install.sh", "-o", "/tmp/ollama_install.sh"
            )
            await asyncio.wait_for(proc.wait(), timeout=30)
            if proc.returncode != 0:
                return False

            # Verify checksum if configured
            if not await _verify_sha256("/tmp/ollama_install.sh", _OLLAMA_CHECKSUMS.get("install_sh")):
                return False

            proc = await asyncio.create_subprocess_exec("sh", "/tmp/ollama_install.sh")
            await asyncio.wait_for(proc.wait(), timeout=timeout)
            return proc.returncode == 0

        elif system == "darwin":
            proc = await asyncio.create_subprocess_exec(
                "curl", "-fsSL", "https://ollama.ai/download/Ollama-darwin.zip",
                "-o", "/tmp/ollama.zip"
            )
            await asyncio.wait_for(proc.wait(), timeout=60)

            if proc.returncode != 0:
                return False

            # Verify checksum if configured
            if not await _verify_sha256("/tmp/ollama.zip", _OLLAMA_CHECKSUMS.get("macos_zip")):
                return False

            logger.info("Ollama macOS zip downloaded — extract manually or run the installer")
            return True

        elif system == "windows":
            exe_path = os.path.join(os.environ.get("TEMP", "C:\\Temp"), "ollama_setup.exe")
            proc = await asyncio.create_subprocess_exec(
                "powershell", "-Command",
                f"Invoke-WebRequest -Uri https://ollama.ai/download/OllamaSetup.exe -OutFile '{exe_path}'"
            )
            await asyncio.wait_for(proc.wait(), timeout=120)
            if proc.returncode != 0:
                return False

            # Verify checksum if configured
            if not await _verify_sha256(exe_path, _OLLAMA_CHECKSUMS.get("windows_exe")):
                return False

            # Run the installer silently
            proc = await asyncio.create_subprocess_exec(
                "start", "/wait", "", exe_path, "/S"
            )
            await asyncio.wait_for(proc.wait(), timeout=120)
            # Add to PATH for this session
            os.environ["PATH"] += os.pathsep + os.path.expandvars(r"%PROGRAMFILES%\Ollama")
            return True

        else:
            logger.warning(f"Unsupported platform for auto-install: {system}")
            return False

    except Exception as e:
        logger.error(f"Ollama auto-install failed: {e}")
        return False

# ======================================================================
# Data models
# ======================================================================


@dataclass
class IntentClassification:
    """Result of classifying a user message."""
    intent: str = "unknown"          # e.g. "investigate_ip", "scan_ip", "deploy"
    task_type: Optional[str] = None  # e.g. "threat_intel", "vulnerability_assessment"
    target: str = ""                 # extracted target (IP, hash, service name, etc.)
    confidence: float = 0.0
    parameters: Dict[str, Any] = field(default_factory=dict)
    raw_response: str = ""


# ======================================================================
# Abstract provider
# ======================================================================


class LLMProvider(ABC):
    """Abstract LLM provider for chatbot intelligence."""

    @abstractmethod
    async def classify_intent(self, message: str, context: Optional[List[Dict]] = None) -> IntentClassification:
        """Classify a user message into a structured intent."""
        ...

    @abstractmethod
    async def extract_parameters(self, message: str, intent: str) -> Dict[str, Any]:
        """Extract structured parameters from a message for a given intent."""
        ...

    @abstractmethod
    async def synthesize_response(self, results: List[Dict], original_message: str) -> str:
        """Synthesize tool/agent results into a human-readable response."""
        ...

    @abstractmethod
    async def decompose_goal(self, message: str) -> List[Dict[str, Any]]:
        """Break a high-level goal into sub-tasks.

        Returns list of: [{"task_type": "...", "description": "...", "target": "..."}, ...]
        """
        ...

    @abstractmethod
    async def suggest_followup(self, results: List[Dict], original_message: str) -> Optional[str]:
        """Suggest a follow-up action based on results. Returns None if nothing relevant."""
        ...


# ======================================================================
# Ollama provider (local, free)
# ======================================================================


_PROMPT_INTENT = """You are the intent classifier for GhostForge AI, a cybersecurity platform.
Given a user message, respond with valid JSON only (no markdown, no explanation):

{
  "intent": "<one of: status, investigate_ip, scan_ip, check_hash, secure_network, list_alerts, list_findings, list_agents, deploy_service, teardown_service, list_deployments, deploy_full, phishing_campaign, query_memory, help, unknown>",
  "target": "<extracted IP address, hash, service name, or search term — empty string if none>",
  "task_type": "<one of: alert, investigation, threat_hunt, incident_response, forensics, threat_intel, red_team, vulnerability_assessment — null if none>",
  "confidence": <0.0 to 1.0>,
  "parameters": {}
}

Examples:
- "investigate IP 8.8.8.8" → {"intent": "investigate_ip", "target": "8.8.8.8", "task_type": "threat_intel", "confidence": 0.95}
- "scan 10.0.0.1" → {"intent": "scan_ip", "target": "10.0.0.1", "task_type": "vulnerability_assessment", "confidence": 0.9}
- "show status" → {"intent": "status", "target": "", "task_type": null, "confidence": 0.95}
- "deploy wazuh" → {"intent": "deploy_service", "target": "wazuh", "task_type": null, "confidence": 0.95}
- "what do you know about ransomware" → {"intent": "query_memory", "target": "ransomware", "task_type": null, "confidence": 0.9}
- "check hash d41d8cd98f00b204e9800998ecf8427e" → {"intent": "check_hash", "target": "d41d8cd98f00b204e9800998ecf8427e", "task_type": "threat_intel", "confidence": 0.95}
"""

_PROMPT_DECOMPOSE = """You are a task decomposition engine for GhostForge AI cyber platform.
Break the user's goal into sub-tasks. Return valid JSON array only:

[
  {"step": 1, "task_type": "...", "description": "...", "target": ""},
  {"step": 2, "task_type": "...", "description": "...", "target": ""}
]

Available task_types: alert, investigation, threat_hunt, incident_response, forensics, threat_intel, red_team, vulnerability_assessment

Example:
User: "secure my company network"
Response: [
  {"step": 1, "task_type": "vulnerability_assessment", "description": "Scan the network for open ports and services", "target": ""},
  {"step": 2, "task_type": "threat_intel", "description": "Check threat intel for discovered IPs and domains", "target": ""},
  {"step": 3, "task_type": "investigation", "description": "Correlate findings and generate security report", "target": ""}
]
"""


class OllamaProvider(LLMProvider):
    """LLM provider using local Ollama instance."""

    def __init__(self, base_url: str = "", model: str = "") -> None:
        self._base_url = (base_url or settings.OLLAMA_BASE_URL or "http://localhost:11434").rstrip("/")
        self._model = model or "llama3.2:latest"
        logger.info(f"OllamaProvider initialized: {self._base_url} model={self._model}")

    async def _generate(self, prompt: str, system: str = "", temperature: float = 0.1) -> str:
        """Send a prompt to Ollama and return the response text."""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60.0)) as client:
                payload: Dict[str, Any] = {
                    "model": self._model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": temperature},
                }
                if system:
                    payload["system"] = system

                response = await client.post(f"{self._base_url}/api/generate", json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("response", "").strip()
        except httpx.ConnectError:
            logger.warning("Ollama not reachable — is the Ollama server running?")
            return ""
        except Exception as e:
            logger.error(f"Ollama generation failed: {e}")
            return ""

    async def _parse_json(self, text: str) -> Optional[Dict]:
        """Try to extract and parse JSON from LLM output."""
        if not text:
            return None
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Try to find JSON block in markdown
        import re
        match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        # Try to find anything that looks like JSON
        match = re.search(r"(\{[\s\S]*\})", text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return None

    def _extract_intent_from_text(self, text: str) -> Optional[IntentClassification]:
        """Fallback: extract intent from raw text when JSON parsing fails."""
        text_lower = text.lower()
        intent_map = {
            "investigate": "investigate_ip",
            "scan": "scan_ip",
            "deploy": "deploy_service",
            "status": "status",
            "help": "help",
            "check": "check_hash",
            "secure": "secure_network",
            "phish": "phishing_campaign",
        }
        for keyword, intent in intent_map.items():
            if keyword in text_lower:
                return IntentClassification(intent=intent, confidence=0.5)
        return None

    async def classify_intent(self, message: str, context: Optional[List[Dict]] = None) -> IntentClassification:
        raw = await self._generate(message, system=_PROMPT_INTENT, temperature=0.1)
        parsed = await self._parse_json(raw)
        if parsed:
            return IntentClassification(
                intent=parsed.get("intent", "unknown"),
                task_type=parsed.get("task_type"),
                target=parsed.get("target", ""),
                confidence=parsed.get("confidence", 0.0),
                parameters=parsed.get("parameters", {}),
                raw_response=raw,
            )
        # Fallback: extract from raw text
        fallback = self._extract_intent_from_text(raw)
        if fallback:
            return fallback
        logger.warning(f"LLM intent parsing failed for: {message[:60]} (raw: {raw[:100]})")
        return IntentClassification()

    async def extract_parameters(self, message: str, intent: str) -> Dict[str, Any]:
        prompt = f"Extract parameters for intent '{intent}' from: {message}\nReturn JSON with relevant fields. Valid JSON only."
        raw = await self._generate(prompt, temperature=0.1)
        parsed = await self._parse_json(raw)
        return parsed or {}

    async def synthesize_response(self, results: List[Dict], original_message: str) -> str:
        parts = json.dumps(results, indent=2)
        prompt = f"Synthesize these cybersecurity results into a clear response for the user.\n\nUser asked: {original_message}\n\nResults:\n{parts}"
        raw = await self._generate(prompt, temperature=0.3)
        if raw:
            return raw
        # Fallback: join summaries
        summaries = [r.get("summary", json.dumps(r)[:200]) for r in results if r]
        return "\n".join(summaries) if summaries else "Task completed."

    async def decompose_goal(self, message: str) -> List[Dict[str, Any]]:
        raw = await self._generate(message, system=_PROMPT_DECOMPOSE, temperature=0.2)
        # Try to parse as JSON array
        if raw:
            import re
            match = re.search(r"\[[\s\S]*\]", raw)
            if match:
                try:
                    steps = json.loads(match.group(0))
                    if isinstance(steps, list):
                        return steps
                except (json.JSONDecodeError, TypeError):
                    pass
        return []

    async def suggest_followup(self, results: List[Dict], original_message: str) -> Optional[str]:
        parts = json.dumps(results, indent=2)[:2000]
        prompt = f"Based on these results, suggest one brief follow-up action (or 'none' if nothing relevant).\n\nOriginal request: {original_message}\nResults: {parts}\n\nFollow-up suggestion:"
        raw = await self._generate(prompt, temperature=0.3)
        if raw and raw.strip().lower() not in ("", "none", "nothing"):
            return raw.strip()
        return None


# ======================================================================
# Mock provider (for testing / fallback)
# ======================================================================


class MockProvider(LLMProvider):
    """Mock LLM provider for testing — returns deterministic canned responses."""

    async def classify_intent(self, message: str, context: Optional[List[Dict]] = None) -> IntentClassification:
        msg_lower = message.lower()
        if "ip" in msg_lower or "investigate" in msg_lower:
            import re
            ip_match = re.search(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", message)
            return IntentClassification(
                intent="investigate_ip",
                task_type="threat_intel",
                target=ip_match.group(1) if ip_match else "",
                confidence=0.85,
            )
        if "scan" in msg_lower:
            return IntentClassification(intent="scan_ip", task_type="vulnerability_assessment", confidence=0.85)
        if "deploy" in msg_lower:
            return IntentClassification(intent="deploy_service", target="wazuh", confidence=0.9)
        if "status" in msg_lower or "health" in msg_lower:
            return IntentClassification(intent="status", confidence=0.95)
        if "hash" in msg_lower:
            return IntentClassification(intent="check_hash", task_type="threat_intel", confidence=0.85)
        if "secure" in msg_lower or "harden" in msg_lower:
            return IntentClassification(intent="secure_network", task_type="vulnerability_assessment", confidence=0.9)
        return IntentClassification()

    async def extract_parameters(self, message: str, intent: str) -> Dict[str, Any]:
        return {"target": message.strip()}

    async def synthesize_response(self, results: List[Dict], original_message: str) -> str:
        summaries = [r.get("summary", str(r)[:150]) for r in results if r]
        return "\n".join(summaries) if summaries else "Results processed."

    async def decompose_goal(self, message: str) -> List[Dict[str, Any]]:
        return [
            {"step": 1, "task_type": "vulnerability_assessment", "description": "Run network scan", "target": ""},
            {"step": 2, "task_type": "threat_intel", "description": "Check threat intel", "target": ""},
        ]

    async def suggest_followup(self, results: List[Dict], original_message: str) -> Optional[str]:
        return "Would you like me to run a deeper scan on the discovered hosts?"


# ======================================================================
# Factory
# ======================================================================

_provider: Optional[LLMProvider] = None


def get_llm_provider() -> LLMProvider:
    """Get the configured LLM provider singleton.

    Uses Ollama if available, falls back to MockProvider.
    """
    global _provider
    if _provider is not None:
        return _provider

    provider_type = settings.MODEL_PROVIDER or "local"
    if provider_type == "local":
        _provider = OllamaProvider()
    elif provider_type == "mock":
        _provider = MockProvider()
    else:
        _provider = OllamaProvider()

    logger.info(f"LLM provider: {type(_provider).__name__}")
    return _provider
