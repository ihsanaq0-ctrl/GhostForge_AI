"""Enumerations for orchestration."""

from enum import Enum


class TaskType(str, Enum):
    """Supported task types in GhostForge orchestration."""

    ALERT = "alert"
    INVESTIGATION = "investigation"
    THREAT_HUNT = "threat_hunt"
    INCIDENT_RESPONSE = "incident_response"
    FORENSICS = "forensics"
    THREAT_INTEL = "threat_intel"
    RED_TEAM = "red_team"
    VULNERABILITY_ASSESSMENT = "vulnerability_assessment"


class TaskStatus(str, Enum):
    """Status of an orchestration task."""

    PENDING = "pending"
    PLANNED = "planned"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ExecutionStrategy(str, Enum):
    """Strategy for executing plan steps."""

    SEQUENTIAL = "sequential"
    PARALLEL = "parallel"
    HYBRID = "hybrid"
