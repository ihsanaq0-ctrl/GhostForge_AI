"""Purple Team Coordination Engine.

Coordinates simultaneous red-team attack and blue-team detection exercises.
Measures detection coverage gaps and generates exercise reports.

Pipeline:
1. Schedule: Define attack-detection cycles (e.g., T1059.001 → detect PowerShell abuse)
2. Execute: Launch red action, monitor blue detection simultaneously
3. Measure: Cross-reference red actions with blue detections
4. Report: Coverage gaps, detection lag, improvement recommendations
"""

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.agents.base.agent import BaseAgent
from app.agents.base.models import AgentExecutionContext, AgentExecutionResult, AgentHealthReport, AgentMetadata
from app.agents.base.types import AgentCapability, AgentType, ExecutionStatus
from app.db.session import AsyncSessionLocal
from app.repositories.report import AfterActionReportRepository

logger = logging.getLogger(__name__)

# Pre-defined purple team exercise scenarios
SCENARIOS = {
    "phishing_to_beacon": {
        "title": "Phishing → C2 Beacon",
        "red_actions": [
            {"technique": "T1566.001", "description": "Send spearphish with macro payload"},
            {"technique": "T1059.001", "description": "PowerShell download cradle executes"},
            {"technique": "T1071.001", "description": "C2 beacon over HTTPS"},
        ],
        "blue_detections": [
            {"technique": "T1566.001", "detection": "Email gateway sandbox analysis"},
            {"technique": "T1059.001", "detection": "PowerShell logging / AMSI"},
            {"technique": "T1071.001", "detection": "Network proxy / SSL inspection"},
        ],
    },
    "lateral_movement": {
        "title": "Lateral Movement via WMI",
        "red_actions": [
            {"technique": "T1047", "description": "WMI remote process creation"},
            {"technique": "T1021.006", "description": "PowerShell remoting"},
            {"technique": "T1550.002", "description": "Pass-the-hash authentication"},
        ],
        "blue_detections": [
            {"technique": "T1047", "detection": "WMI event collection / Sysmon 19"},
            {"technique": "T1021.006", "detection": "PowerShell operational log 4104"},
            {"technique": "T1550.002", "detection": "Kerberos TGS anomalous requests"},
        ],
    },
    "credential_access": {
        "title": "Credential Dumping",
        "red_actions": [
            {"technique": "T1003.001", "description": "LSASS memory dump via procdump"},
            {"technique": "T1003.002", "description": "SAM registry hive copy"},
            {"technique": "T1555.003", "description": "Browser credential extraction"},
        ],
        "blue_detections": [
            {"technique": "T1003.001", "detection": "LSASS access auditing (4663)"},
            {"technique": "T1003.002", "detection": "Registry auditing (4657)"},
            {"technique": "T1555.003", "detection": "Web browser telemetry"},
        ],
    },
}


class PurpleTeamCoordinator(BaseAgent):
    """Purple Team Exercise Coordinator — measure detection coverage."""

    AGENT_TYPE = AgentType.ORCHESTRATOR
    AGENT_CAPABILITIES = [AgentCapability.PURPLE_COORDINATION]
    AGENT_VERSION = "1.0.0"

    def __init__(self) -> None:
        """Initialize Purple Team Coordinator."""
        metadata = AgentMetadata(
            name="purple_team",
            description="PurpleTeamCoordinator — coordinates red-blue exercises, measures detection gaps",
            version=self.AGENT_VERSION,
            agent_type=self.AGENT_TYPE,
            capabilities=self.AGENT_CAPABILITIES,
            tags=["purple_team", "coordination", "detection_gap", "exercise"],
        )
        super().__init__(metadata)
        self.exercise_history: List[Dict[str, Any]] = []

    async def initialize(self) -> None:
        """Initialize Purple Team resources."""
        logger.info("Purple Team Coordinator initialized", extra={"agent_id": str(self.agent_id)})

    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute purple team exercise.

        Args:
            context: Execution context with task parameters

        Returns:
            AgentExecutionResult with exercise results
        """
        self._mark_busy(str(context.task_id))
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)

        try:
            payload = context.payload or {}
            task_type = payload.get("task_type", "exercise")
            params = dict(payload.get("parameters", {}))
            params.setdefault("organization_id", context.organization_id)

            if task_type == "exercise":
                output = await self._run_exercise(params)
            elif task_type == "report":
                output = await self._generate_report(params)
            elif task_type == "scenario":
                output = await self._get_scenario(params)
            else:
                output = await self._run_exercise(params)

            self._increment_task_count()
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.SUCCESS,
                output=output,
            )

        except Exception as e:
            logger.error(f"Purple Team execution failed: {e}")
            self._mark_idle()
            return self._build_result(
                context=context,
                status=ExecutionStatus.FAILED,
                error=str(e),
            )

    async def _run_exercise(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Run a purple team exercise cycle backed by real SIEM alert telemetry.

        Args:
            parameters: scenario_name, organization_id

        Returns:
            Exercise results with real telemetry-based detection coverage
        """
        from sqlalchemy import select
        from app.models.alert import Alert

        scenario_name = parameters.get("scenario_name", "phishing_to_beacon")
        scenario = SCENARIOS.get(scenario_name, SCENARIOS["phishing_to_beacon"])
        org_id = parameters.get("organization_id")

        observed_techniques: set[str] = set()
        telemetry_source = "unavailable"

        if org_id:
            try:
                async with AsyncSessionLocal() as session:
                    stmt = select(Alert.mitre_techniques).where(
                        Alert.organization_id == int(org_id),
                        Alert.deleted_at.is_(None),
                    )
                    res = await session.execute(stmt)
                    for row in res.scalars().all():
                        if isinstance(row, list):
                            observed_techniques.update(str(t) for t in row if t)
                telemetry_source = "database_alerts"
            except Exception as e:
                logger.debug(f"Purple Team DB alert lookup unavailable: {e}")

        exercise_id = str(uuid4())[:8]
        cycles = []

        for i, red_action in enumerate(scenario["red_actions"]):
            technique = red_action["technique"]
            blue_detection = scenario["blue_detections"][i] if i < len(scenario["blue_detections"]) else None

            if telemetry_source == "database_alerts":
                detected = technique in observed_techniques
                coverage_status = "covered" if detected else "gap"
            else:
                detected = False
                coverage_status = "unverified"

            cycles.append({
                "cycle": i + 1,
                "technique": technique,
                "red_action": red_action["description"],
                "blue_detection": blue_detection["detection"] if blue_detection else "No detection mapped",
                "detected": detected,
                "detection_lag_seconds": None,
                "coverage_status": coverage_status,
            })

        # Append to exercise history for reporting
        self.exercise_history.extend(cycles)

        # Aggregate
        total = len(cycles)
        covered = sum(1 for c in cycles if c["detected"])
        gaps = total - covered
        coverage_rate = covered / total if total > 0 else 0.0

        return {
            "exercise_id": exercise_id,
            "scenario": scenario["title"],
            "scenario_name": scenario_name,
            "telemetry_source": telemetry_source,
            "total_techniques": total,
            "techniques_covered": covered,
            "technique_gaps": gaps,
            "coverage_rate": round(coverage_rate, 2),
            "detection_coverage": {
                "covered": [c["technique"] for c in cycles if c["detected"]],
                "gaps": [c["technique"] for c in cycles if not c["detected"]],
            },
            "cycles": cycles,
            "summary": (
                f"Purple Team exercise {exercise_id}: {covered}/{total} techniques verified "
                f"({coverage_rate:.0%} coverage; telemetry={telemetry_source})"
            ),
            "confidence": 1.0 if telemetry_source == "database_alerts" else 0.0,
        }

    async def _generate_report(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Generate a real after-action report based on actual exercise history.

        Args:
            parameters: exercise_ids, org_id

        Returns:
            Comprehensive exercise report
        """
        exercises = self.exercise_history

        if not exercises:
            return {
                "status": "error",
                "message": "No exercise data available to generate report.",
            }

        total_exercises = len(exercises)
        detected_count = sum(1 for ex in exercises if ex.get("detected"))
        coverage_rate = detected_count / total_exercises if total_exercises > 0 else 0

        gaps = [ex.get("technique") for ex in exercises if not ex.get("detected")]
        covered = [ex.get("technique") for ex in exercises if ex.get("detected")]

        report_data = {
            "total_exercises": total_exercises,
            "overall_coverage_rate": round(coverage_rate, 2),
            "detection_gaps": gaps,
            "detection_covered": covered,
            "recommendations": [
                f"Improve detection capabilities for MITRE technique {gap}." for gap in gaps
            ],
            "audit_trail": exercises,
        }

        # Persist to database
        org_id = parameters.get("org_id")
        if org_id:
            try:
                async with AsyncSessionLocal() as session:
                    repo = AfterActionReportRepository(session)
                    await repo.create_report(
                        org_id=org_id,
                        report_data=report_data,
                        campaign_id=None,
                    )
                    await session.commit()
            except Exception as e:
                logger.error(f"Failed to persist AAR to database: {e}")

        return report_data

    async def _get_scenario(self, parameters: Dict[str, Any]) -> Dict[str, Any]:
        """Get details about a specific exercise scenario.

        Args:
            parameters: scenario_name

        Returns:
            Scenario details
        """
        scenario_name = parameters.get("scenario_name", "phishing_to_beacon")
        scenario = SCENARIOS.get(scenario_name, SCENARIOS["phishing_to_beacon"])
        return {
            "scenario_name": scenario_name,
            "title": scenario["title"],
            "red_actions": scenario["red_actions"],
            "blue_detections": scenario["blue_detections"],
            "description": f"Purple Team exercise: {scenario['title']}",
        }

    async def health_check(self) -> "AgentHealthReport":
        """Health check."""
        from app.agents.base.models import AgentHealthReport

        return AgentHealthReport(
            agent_id=self.agent_id,
            healthy=True,
            status=self.runtime.status,
            checks={"initialized": True},
            message="Purple Team Coordinator ready",
            checked_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
