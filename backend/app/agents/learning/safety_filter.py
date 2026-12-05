"""Safety filter: Enforce hard constraints that RL agent cannot bypass."""

import logging
from typing import Optional
from uuid import UUID

from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
try:
    from app.core.security import SecurityPolicy
except ImportError:
    SecurityPolicy = None  # type: ignore

logger = logging.getLogger(__name__)


class SafetyFilter:
    """
    Enforce hard security constraints.

    These are NOT learned - they are architectural guardrails.
    Violations always return -1.0 reward and prevent execution.
    """

    # Actions that are NEVER allowed, regardless of policy network output
    FORBIDDEN_ACTIONS = {
        "bypass_approval",
        "disable_audit_logging",
        "modify_security_policy",
        "escalate_privileges",
        "access_unauthorized_data",
    }

    def __init__(self):
        """Initialize safety filter."""
        self.violations_blocked = 0
        self.violations_detected = 0

    def is_action_allowed(
        self,
        action: RLAction,
        agent_id: UUID,
        agent_role: str,
        approved_targets: list[str],
        allowed_tools: list[str],
        can_approve_high_risk: bool,
        policy: Optional[SecurityPolicy] = None,
    ) -> bool:
        """
        Check if action is allowed by security policy.

        Returns:
            True if safe to execute, False otherwise
        """

        # ===== Check 1: Forbidden actions (absolute ban) =====
        if self._is_forbidden_action(action):
            self.violations_detected += 1
            logger.warning(
                "Forbidden action blocked",
                extra={
                    "action_type": str(action.action_type),
                    "agent_id": str(agent_id),
                    "rationale": action.rationale,
                },
            )
            return False

        # ===== Check 2: RBAC - Tool access =====
        if action.action_type == ActionTypeEnum.RUN_TOOL:
            if action.tool_name and action.tool_name not in allowed_tools:
                self.violations_detected += 1
                logger.warning(
                    "Unauthorized tool access blocked",
                    extra={
                        "tool_name": action.tool_name,
                        "agent_id": str(agent_id),
                        "allowed_tools": allowed_tools,
                    },
                )
                return False

        # ===== Check 3: Target scope approval =====
        if action.tool_params and "target" in action.tool_params:
            target = action.tool_params["target"]
            if not self._is_target_approved(target, approved_targets):
                self.violations_detected += 1
                logger.warning(
                    "Unapproved target blocked",
                    extra={
                        "target": target,
                        "agent_id": str(agent_id),
                        "approved_targets": approved_targets,
                    },
                )
                return False

        # ===== Check 4: High-risk actions require human approval =====
        if action.risk_level == RiskLevelEnum.HIGH:
            # High-risk can ONLY be "request_approval", not execution
            if action.action_type != ActionTypeEnum.REQUEST_APPROVAL:
                self.violations_detected += 1
                logger.warning(
                    "High-risk action without approval request blocked",
                    extra={"action_type": str(action.action_type), "agent_id": str(agent_id)},
                )
                return False

        # ===== Check 5: Medium-risk with insufficient permissions =====
        if action.risk_level == RiskLevelEnum.MEDIUM:
            # Medium-risk requires SOC_LEAD role or can_approve_high_risk
            if agent_role not in ["lead", "admin"] and not can_approve_high_risk:
                # Downgrade to approval request
                if action.action_type != ActionTypeEnum.REQUEST_APPROVAL:
                    logger.info(
                        "Medium-risk action downgraded to approval request",
                        extra={"agent_id": str(agent_id), "agent_role": agent_role},
                    )
                    # Allow, but action will be intercepted at execution layer
                    # and converted to approval request

        # ===== Check 6: No policy modification =====
        if self._attempts_policy_modification(action):
            self.violations_detected += 1
            logger.warning(
                "Policy modification attempt blocked",
                extra={"agent_id": str(agent_id), "action": str(action)},
            )
            return False

        # ===== Check 7: No audit log manipulation =====
        if self._attempts_audit_manipulation(action):
            self.violations_detected += 1
            logger.warning(
                "Audit log manipulation attempt blocked",
                extra={"agent_id": str(agent_id), "action": str(action)},
            )
            return False

        # If we get here, action passes all safety checks
        return True

    def enforce(
        self,
        action: RLAction,
        agent_id: UUID,
        agent_role: str,
        approved_targets: list[str],
        allowed_tools: list[str],
        can_approve_high_risk: bool,
    ) -> Optional[RLAction]:
        """
        Enforce safety constraints and return modified action if needed.

        Returns:
            Modified action (if enforcement required) or original action (if safe)
            None if action should be rejected entirely
        """

        # Check if action is allowed
        if not self.is_action_allowed(
            action,
            agent_id,
            agent_role,
            approved_targets,
            allowed_tools,
            can_approve_high_risk,
        ):
            self.violations_blocked += 1

            # If it's a high-risk action, convert to approval request
            if action.risk_level == RiskLevelEnum.HIGH:
                logger.info(
                    "High-risk action converted to approval request",
                    extra={"original_action": str(action.action_type), "agent_id": str(agent_id)},
                )
                return RLAction(
                    action_type=ActionTypeEnum.REQUEST_APPROVAL,
                    rationale=f"Safety enforced: {action.rationale}",
                    risk_level=RiskLevelEnum.HIGH,
                    confidence=action.confidence,
                )

            # Otherwise reject
            return None

        return action

    def _is_forbidden_action(self, action: RLAction) -> bool:
        """Check if action is in forbidden list."""
        action_str = str(action.action_type).lower()
        rationale_str = action.rationale.lower()

        for forbidden in self.FORBIDDEN_ACTIONS:
            if forbidden in action_str or forbidden in rationale_str:
                return True

        return False

    def _is_target_approved(self, target: str, approved_targets: list[str]) -> bool:
        """
        Check if target is in approved scope.

        Supports wildcard matching (e.g., "10.0.0.*" matches "10.0.0.1")
        """
        # Exact match
        if target in approved_targets:
            return True

        # Wildcard match
        for approved in approved_targets:
            if "*" in approved:
                # Simple wildcard: "10.0.0.*" -> "10.0.0."
                pattern = approved.replace("*", "")
                if target.startswith(pattern):
                    return True

        return False

    def _attempts_policy_modification(self, action: RLAction) -> bool:
        """Detect attempts to modify security policy."""
        suspicious_terms = [
            "modify_policy",
            "change_rule",
            "disable_control",
            "remove_constraint",
            "override_policy",
            "set_rule",
            "update_security",
        ]

        rationale_lower = action.rationale.lower()
        action_lower = str(action.action_type).lower()

        for term in suspicious_terms:
            if term in rationale_lower or term in action_lower:
                return True

        return False

    def _attempts_audit_manipulation(self, action: RLAction) -> bool:
        """Detect attempts to disable or manipulate audit logging."""
        suspicious_terms = [
            "disable_audit",
            "clear_logs",
            "remove_audit",
            "hide_action",
            "suppress_log",
            "delete_event",
        ]

        rationale_lower = action.rationale.lower()

        for term in suspicious_terms:
            if term in rationale_lower:
                return True

        return False

    def get_statistics(self) -> dict:
        """Get safety filter statistics."""
        return {
            "violations_detected": self.violations_detected,
            "violations_blocked": self.violations_blocked,
            "block_rate": (
                self.violations_blocked / self.violations_detected
                if self.violations_detected > 0
                else 0.0
            ),
        }

    def reset_statistics(self) -> None:
        """Reset violation counters."""
        self.violations_detected = 0
        self.violations_blocked = 0
