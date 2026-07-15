# GhostForge AI — LocalTool base class
#
# Base for tools that run as subprocesses on the platform machine
# (Nmap, Nuclei, YARA, Volatility, etc.). Provides subprocess management,
# timeout enforcement, and health checks via shutil.which().

import asyncio
import logging
import shutil
from abc import ABC, abstractmethod
from typing import Any, ClassVar, Dict, List, Optional, Tuple

from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult, ToolMetadata, ToolHealthReport
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus, ToolStatus

logger = logging.getLogger(__name__)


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
        started_at = __import__("datetime").datetime.utcnow()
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
            checked_at=dt.utcnow(),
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
        completed = dt.utcnow()
        duration = int((completed - started_at).total_seconds() * 1000) if started_at else 0
        return ToolExecutionResult(
            tool_execution_id=request.tool_execution_id,
            tool_name=request.tool_name,
            action=request.action,
            status=status,
            raw_output=raw_output or {},
            normalized_output=normalized_output or {},
            error=error,
            duration_ms=duration,
            started_at=started_at or completed,
            completed_at=completed,
        )
