# GhostForge AI — DeployerTool
#
# Wraps DockerDeployer as a BaseTool so the chatbot can deploy/teardown/
# monitor services through the same tool-invocation interface as everything else.
#
# Actions:
#   deploy          — Deploy a service (wazuh, velociraptor, misp, etc.)
#   teardown        — Stop + remove a deployed service
#   status          — Check a service's health and logs
#   list            — List all active deployments
#   logs            — Get recent logs from a deployed container

from datetime import datetime as dt, timezone
from typing import Any, ClassVar, Dict, List

from app.core.config import settings
from app.services.deployer import get_deployer
from app.tools.base.models import ToolExecutionRequest, ToolExecutionResult, ToolMetadata, ToolHealthReport
from app.tools.base.tool import BaseTool
from app.tools.base.types import ExecutionStatus, ToolStatus, ToolType


class DeployerTool(BaseTool):
    """Tool for deploying, monitoring, and tearing down Docker services."""

    TOOL_TYPE = ToolType.UTILITY
    SUPPORTED_ACTIONS: ClassVar[List[str]] = ["deploy", "teardown", "status", "list", "logs"]
    TOOL_VERSION = "1.0.0"
    REQUIRES_CREDENTIALS = False

    def __init__(self) -> None:
        metadata = ToolMetadata(
            name="deployer",
            description="Deploy, monitor, and tear down Docker-based security services",
            version=self.TOOL_VERSION,
            tool_type=self.TOOL_TYPE,
            requires_credentials=False,
            supported_actions=self.SUPPORTED_ACTIONS,
            tags=["utility", "deployment", "docker"],
        )
        super().__init__(metadata)
        self._deployer = get_deployer()

    async def initialize(self) -> None:
        """Initialize the DeployerTool only when UNSAFE_FEATURES_ENABLED is True."""
        if not settings.UNSAFE_FEATURES_ENABLED:
            self._config_ok = False
            self._logger.info("DeployerTool disabled — UNSAFE_FEATURES_ENABLED=False")
            return
        try:
            await self._deployer.start()
            self._config_ok = True
            self._logger.info("DeployerTool initialized")
        except Exception as e:
            self._logger.warning(f"Docker not available — deployer disabled: {e}")

    async def execute(self, request: ToolExecutionRequest) -> ToolExecutionResult:
        """Execute a deployer action."""
        from datetime import datetime as dt
        started_at = dt.now(timezone.utc)
        self._mark_busy(str(request.tool_execution_id))

        try:
            if not settings.UNSAFE_FEATURES_ENABLED:
                return self._build_result(
                    request,
                    ExecutionStatus.FAILED,
                    error="DeployerTool is disabled until UNSAFE_FEATURES_ENABLED is true.",
                    started_at=started_at,
                )

            try:
                self._validate_action(request.action)
            except ValueError as e:
                return self._build_result(request, ExecutionStatus.FAILED, error=str(e), started_at=started_at)

            action = request.action
            params = request.parameters
            service = params.get("service", params.get("name", ""))

            if action == "deploy":
                if not service:
                    raise ValueError("No service specified. Usage: deploy(name='wazuh')")
                success, msg = await self._deployer.deploy(service, params.get("config"))
                return self._build_result(
                    request, ExecutionStatus.SUCCESS if success else ExecutionStatus.FAILED,
                    normalized_output={"success": success, "message": msg, "service": service},
                    error=None if success else msg,
                    started_at=started_at,
                )

            if action == "teardown":
                if not service:
                    raise ValueError("No service specified")
                success, msg = await self._deployer.teardown(service)
                return self._build_result(
                    request, ExecutionStatus.SUCCESS if success else ExecutionStatus.FAILED,
                    normalized_output={"success": success, "message": msg, "service": service},
                    error=None if success else msg,
                    started_at=started_at,
                )

            if action == "status":
                if not service:
                    deployments = await self._deployer.list_deployments()
                    msg = f"Active deployments: {len(deployments)}" if deployments else "No active deployments"
                    return self._build_result(
                        request, ExecutionStatus.SUCCESS,
                        normalized_output={"deployments": deployments, "message": msg},
                        started_at=started_at,
                    )
                status = await self._deployer.get_status(service)
                return self._build_result(
                    request, ExecutionStatus.SUCCESS,
                    normalized_output=status,
                    started_at=started_at,
                )

            if action == "list":
                deployments = await self._deployer.list_deployments()
                msg = f"{len(deployments)} active deployment(s)"
                return self._build_result(
                    request, ExecutionStatus.SUCCESS,
                    normalized_output={"deployments": deployments, "total": len(deployments), "message": msg},
                    started_at=started_at,
                )

            if action == "logs":
                if not service:
                    raise ValueError("No service specified")
                status = await self._deployer.get_status(service)
                return self._build_result(
                    request, ExecutionStatus.SUCCESS,
                    normalized_output={"logs": status.get("recent_logs", ""), "service": service},
                    started_at=started_at,
                )

            return self._build_result(
                request, ExecutionStatus.FAILED,
                error=f"Unknown action: {action}",
                started_at=started_at,
            )

        except Exception as e:
            self._logger.error(f"DeployerTool error: {e}")
            return self._build_result(
                request, ExecutionStatus.FAILED,
                error=str(e),
                started_at=started_at,
            )
        finally:
            self._mark_ready()

    async def health_check(self) -> "ToolHealthReport":
        """Check Docker daemon is reachable."""
        from datetime import datetime as dt
        health = await self._deployer.health_check()
        return ToolHealthReport(
            tool_id=self.tool_id,
            healthy=health.get("healthy", False),
            status=ToolStatus.READY if health.get("healthy") else ToolStatus.ERROR,
            checks={"docker_ping": health.get("healthy", False)},
            message=health.get("docker_version", "Docker not available"),
            checked_at=dt.now(timezone.utc),
        )

    def _build_result(
        self, request: ToolExecutionRequest, status: ExecutionStatus,
        raw_output: Dict = None, normalized_output: Dict = None,
        error: str = None, started_at: Any = None,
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

    async def shutdown(self) -> None:
        """Stop the deployer."""
        await self._deployer.stop()
        await super().shutdown()
