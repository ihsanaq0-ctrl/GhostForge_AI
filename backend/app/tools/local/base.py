# GhostForge AI — LocalTool base class
#
# Base for tools that run as subprocesses on the platform machine
# (Nmap, Nuclei, YARA, Volatility, etc.). Provides subprocess management,
# timeout enforcement, and health checks via shutil.which().

import asyncio
import ipaddress
import logging
import re
import shutil
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any, ClassVar, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult, ToolMetadata, ToolHealthReport
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus, ToolStatus

logger = logging.getLogger(__name__)


# ── Shared parameter validators ────────────────────────────────────────


def _validate_ip(value: str, name: str = "target") -> str:
    """Validate an IP address (v4 or v6). Returns the value on success."""
    try:
        ipaddress.ip_address(value)
    except ValueError:
        raise ValueError(f"Invalid IP address for '{name}': {value}")
    return value


def _validate_cidr(value: str, name: str = "target") -> str:
    """Validate a CIDR notation (e.g. 10.0.0.0/24). Returns the value."""
    try:
        ipaddress.ip_network(value, strict=False)
    except ValueError:
        raise ValueError(f"Invalid CIDR for '{name}': {value}")
    return value


def _validate_hostname(value: str, name: str = "target") -> str:
    """Validate a hostname, IP address, CIDR, or safe HTTP(S) URL. Returns the value on success."""
    if (
        not isinstance(value, str)
        or not value
        or value.startswith("-")
        or any(ch.isspace() or ord(ch) < 32 for ch in value)
    ):
        raise ValueError(f"Invalid hostname/IP for '{name}': {value}")

    # IP address
    try:
        ipaddress.ip_address(value)
        return value
    except ValueError:
        pass
    # CIDR
    try:
        ipaddress.ip_network(value, strict=False)
        return value
    except ValueError:
        pass
    # Hostname — strict RFC-style check
    hostname_re = re.compile(
        r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$"
    )
    if hostname_re.match(value) and len(value) <= 253:
        return value
    # HTTP(S) URL — validate parsed scheme + netloc/hostname cleanly
    parsed = urlparse(value)
    if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username and not parsed.password:
        _validate_hostname(parsed.hostname.strip("[]"), name)
        return value
    raise ValueError(f"Invalid hostname/IP for '{name}': {value}")


def _validate_hash(value: str, name: str = "hash") -> str:
    """Validate a hex hash (MD5, SHA1, SHA256). Returns the value."""
    if not re.match(r"^[a-fA-F0-9]{32,64}$", value):
        raise ValueError(f"Invalid hash value for '{name}' (expected 32-64 hex chars): {value[:20]}...")
    return value


def _validate_file_path(value: str, name: str = "file") -> str:
    """Validate a file path is not obviously malicious.

    Blocks path traversal and null bytes. Does NOT guarantee the file
    exists or is safe to read — that's the caller's responsibility.
    """
    if "\0" in value:
        raise ValueError(f"Null byte detected in '{name}' path")
    if ".." in value.split("/") or ".." in value.split("\\"):
        raise ValueError(f"Path traversal detected in '{name}': {value}")
    return value


def _validate_pid(value: str, name: str = "pid") -> str:
    """Validate a PID is a positive integer."""
    try:
        pid = int(value)
        if pid <= 0:
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError(f"Invalid PID for '{name}': {value}")
    return value


def _validate_port(value: int, name: str = "port") -> int:
    """Validate a TCP/UDP port number."""
    if not (1 <= value <= 65535):
        raise ValueError(f"Invalid port for '{name}': {value} (must be 1-65535)")
    return value


class LocalTool(BaseTool, ABC):
    """Base for tools that execute as local subprocesses.

    Subclasses set:
        EXECUTABLE_NAME: str — binary name (e.g. "nmap")
        SUPPORTED_ACTIONS: list[str]
    """

    EXECUTABLE_NAME: ClassVar[str] = ""
    REQUIRES_CREDENTIALS = False

    def __init__(self, metadata: ToolMetadata) -> None:
        super().__init__(metadata)
        self._executable_path: Optional[str] = None
        self._config_ok = False

    async def initialize(self) -> None:
        """Check the executable is available on the system."""
        self._executable_path = shutil.which(self.EXECUTABLE_NAME)
        self._config_ok = self._executable_path is not None
        if self._config_ok:
            logger.info(f"{self.EXECUTABLE_NAME} found at {self._executable_path}")
        else:
            logger.warning(f"{self.EXECUTABLE_NAME} not found on PATH — tool will be unavailable")

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute a tool action — runs the local binary as a subprocess."""
        started_at = datetime.now(timezone.utc)
        self._mark_busy(str(request.tool_execution_id))

        try:
            self._validate_action(request.action)
        except ValueError as e:
            result = self._build_result(request, ExecutionStatus.FAILED, error=str(e), started_at=started_at)
            self._mark_ready()
            return result

        if not self._config_ok:
            result = self._build_result(
                request, ExecutionStatus.FAILED,
                error=f"{self.EXECUTABLE_NAME} not installed. Install it and restart.",
                started_at=started_at,
            )
            self._mark_ready()
            return result

        try:
            cmd = self._build_command(request.action, request.parameters)
            self._logger.info(f"Running: {' '.join(cmd)}")

            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            timeout = request.parameters.get("timeout", 300)
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
            except asyncio.TimeoutError:
                proc.kill()
                result = self._build_result(
                    request, ExecutionStatus.TIMEOUT,
                    error=f"Command timed out after {timeout}s",
                    started_at=started_at,
                )
                self._mark_ready()
                return result

            stdout_str = stdout.decode("utf-8", errors="replace")
            stderr_str = stderr.decode("utf-8", errors="replace")

            parsed = await self._parse_output(request.action, stdout_str, stderr_str, proc.returncode or 0)

            result = self._build_result(
                request,
                ExecutionStatus.SUCCESS if proc.returncode == 0 else ExecutionStatus.FAILED,
                raw_output={"stdout": stdout_str[:10000], "stderr": stderr_str[:2000]},
                normalized_output=parsed,
                error=stderr_str[:500] if proc.returncode != 0 else None,
                started_at=started_at,
            )
            self._increment_execution_count()
            self._mark_ready()
            return result

        except Exception as e:
            self._logger.error(f"{self.EXECUTABLE_NAME} execution failed: {e}")
            result = self._build_result(request, ExecutionStatus.FAILED, error=str(e), started_at=started_at)
            self._mark_ready()
            return result

    @abstractmethod
    def _build_command(self, action: str, params: Dict[str, Any]) -> List[str]:
        """Build the subprocess command from action + params."""
        ...

    @abstractmethod
    async def _parse_output(self, action: str, stdout: str, stderr: str, returncode: int) -> Dict[str, Any]:
        """Parse command output into structured normalized_output."""
        ...

    async def health_check(self) -> "ToolHealthReport":
        """Check the binary is still present."""
        from datetime import datetime as dt
        healthy = shutil.which(self.EXECUTABLE_NAME) is not None
        return ToolHealthReport(
            tool_id=self.tool_id,
            healthy=healthy,
            status=ToolStatus.READY if healthy else ToolStatus.ERROR,
            checks={"binary_exists": healthy},
            message=f"{self.EXECUTABLE_NAME} is {'available' if healthy else 'not found'}",
            checked_at=dt.now(timezone.utc),
        )

    def _build_result(
        self,
        request: ToolExecutionRequest,
        status: ExecutionStatus,
        raw_output: Optional[Dict] = None,
        normalized_output: Optional[Dict] = None,
        error: Optional[str] = None,
        started_at: Any = None,
    ) -> ToolExecutionResult:
        from datetime import datetime as dt
        completed = dt.now(timezone.utc)
        duration = int((completed - started_at).total_seconds() * 1000) if started_at else 0
        return ToolExecutionResult(
            tool_execution_id=request.tool_execution_id,
            tool_name=request.tool_name,
            action=request.action,
            status=status,
            raw_output=raw_output or {},
            normalized_output=normalized_output or {},
            error=error,
                        execution_time_ms=float(duration),
            started_at=started_at or completed,
            completed_at=completed,
        )
