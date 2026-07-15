"""Enumerations and constants for the Agent Registry system."""

from enum import Enum


class AgentType(str, Enum):
    """Agent types in the GhostForge AI-SOC platform."""

    ORCHESTRATOR = "orchestrator"
    RED_TEAM = "red_team"
    BLUE_TEAM = "blue_team"
    DFIR = "dfir"
    THREAT_INTEL = "threat_intel"
    REPORTING = "reporting"


class AgentCapability(str, Enum):
    """Fine-grained agent capabilities for task routing."""

    RECON = "recon"
    VULNERABILITY_SCAN = "vulnerability_scan"
    THREAT_HUNTING = "threat_hunting"
    INCIDENT_RESPONSE = "incident_response"
    IOC_ENRICHMENT = "ioc_enrichment"
    REPORT_GENERATION = "report_generation"
    LOG_ANALYSIS = "log_analysis"
    FORENSICS = "forensics"
    ATTACK_SURFACE = "attack_surface"
    ORCHESTRATION = "orchestration"
    BROWSER_AUTOMATION = "browser_automation"
    EVIDENCE_COLLECTION = "evidence_collection"

    # Red Team capabilities (Phase 3+)
    VULNERABILITY_VERIFICATION = "vulnerability_verification"
    EXPLOITATION = "exploitation"
    PHISHING = "phishing"
    PAYLOAD_GENERATION = "payload_generation"
    C2_OPERATIONS = "c2_operations"
    PURPLE_COORDINATION = "purple_coordination"
    SOCIAL_ENGINEERING = "social_engineering"


class AgentStatus(str, Enum):
    """Runtime status of an agent."""

    INITIALIZING = "initializing"
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"
    DISABLED = "disabled"
    SHUTDOWN = "shutdown"


class ExecutionStatus(str, Enum):
    """Status of a task execution."""

    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"
