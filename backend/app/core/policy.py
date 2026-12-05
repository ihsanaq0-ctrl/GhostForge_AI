"""Policy action classes, risk levels, and approval requirements.

Every high-risk operation must declare its action class. The risk level
determines whether a human approval is required before execution.
"""

import enum
import hashlib
import json
from typing import Optional


class ActionClass(str, enum.Enum):
    """Categorisation of security operations by intent."""

    RECON = "recon"            # Passive reconnaissance
    SCAN = "scan"              # Active scanning (nmap, nuclei)
    EXPLOIT = "exploit"        # Vulnerability exploitation
    PAYLOAD = "payload"        # Payload generation
    C2 = "c2"                  # C2 deployment / management
    COLLECTION = "collection"  # Data collection / exfiltration
    TEARDOWN = "teardown"      # Infrastructure teardown


class RiskLevel(str, enum.Enum):
    """Risk tiers — determines approval requirements."""

    LOW = "low"           # Info gathering, passive
    MEDIUM = "medium"     # Active scanning
    HIGH = "high"         # Exploitation, payloads
    CRITICAL = "critical" # C2 deployment, data collection


# Canonical mapping — action class → risk level
ACTION_RISK_MAP: dict[ActionClass, RiskLevel] = {
    ActionClass.RECON: RiskLevel.LOW,
    ActionClass.SCAN: RiskLevel.MEDIUM,
    ActionClass.EXPLOIT: RiskLevel.HIGH,
    ActionClass.PAYLOAD: RiskLevel.HIGH,
    ActionClass.C2: RiskLevel.CRITICAL,
    ActionClass.COLLECTION: RiskLevel.CRITICAL,
    ActionClass.TEARDOWN: RiskLevel.HIGH,
}

# Risk levels that require human approval (configurable threshold)
APPROVAL_REQUIRED_LEVELS = frozenset({RiskLevel.HIGH, RiskLevel.CRITICAL})


def get_risk_level(action_class: ActionClass) -> RiskLevel:
    """Return the risk level for an action class."""
    return ACTION_RISK_MAP[action_class]


def requires_approval(action_class: ActionClass) -> bool:
    """Return True if the action class requires human approval."""
    return get_risk_level(action_class) in APPROVAL_REQUIRED_LEVELS


def compute_scope_hash(
    organization_id: int,
    target: str,
    target_type: str,
    action_class: str,
    tool_name: Optional[str] = None,
    tool_action: Optional[str] = None,
) -> str:
    """Compute a deterministic SHA-256 scope hash.

    This hash uniquely identifies what an approval covers. It is stored
    on the ApprovalRequest and re-computed at execution time to verify
    the scope has not been tampered with.

    Args:
        organization_id: Tenant scope
        target: Target string (IP, CIDR, domain)
        target_type: Target type (ip, cidr, domain)
        action_class: ActionClass value
        tool_name: Optional tool being authorized
        tool_action: Optional action on that tool

    Returns:
        Hex-encoded SHA-256 hash string
    """
    payload = json.dumps(
        {
            "organization_id": organization_id,
            "target": target,
            "target_type": target_type,
            "action_class": action_class,
            "tool_name": tool_name or "",
            "tool_action": tool_action or "",
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()
