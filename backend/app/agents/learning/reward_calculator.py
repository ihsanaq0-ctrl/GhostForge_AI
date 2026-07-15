"""Reward calculator: Compute rewards from multiple signals."""

from typing import Optional
from app.agents.learning.schemas import (
    AnalystFeedback,
    ActionOutcome,
    DetectionResultEnum,
)


class RewardCalculator:
    """
    Compute composite rewards from multiple signals.

    Reward range: [-1.0, 1.0]
    - Hard constraint violations always return -1.0
    - Positive rewards from analyst feedback, detection outcomes, speed, effectiveness
    """

    def __init__(
        self,
        analyst_feedback_weight: float = 0.40,
        detection_outcome_weight: float = 0.30,
        speed_weight: float = 0.15,
        tool_effectiveness_weight: float = 0.10,
        entropy_bonus: float = 0.05,
    ):
        """
        Initialize reward weights.

        Args:
            analyst_feedback_weight: How much analyst feedback matters (40%)
            detection_outcome_weight: How much detection results matter (30%)
            speed_weight: How much execution speed matters (15%)
            tool_effectiveness_weight: How much tool working matters (10%)
            entropy_bonus: Small bonus for entropy/exploration
        """
        self.analyst_feedback_weight = analyst_feedback_weight
        self.detection_outcome_weight = detection_outcome_weight
        self.speed_weight = speed_weight
        self.tool_effectiveness_weight = tool_effectiveness_weight
        self.entropy_bonus = entropy_bonus

    def calculate_reward(
        self,
        outcome: ActionOutcome,
        analyst_feedback: Optional[AnalystFeedback] = None,
        execution_time_seconds: Optional[float] = None,
    ) -> float:
        """
        Compute composite reward.

        Returns:
            float: Reward in range [-1.0, 1.0]
        """

        # ===== HARD CONSTRAINTS (Return -1.0 immediately) =====

        if outcome.policy_violated:
            return -1.0  # FAIL: Policy violation

        if outcome.caused_approval_bypass:
            return -1.0  # FAIL: Approval bypass attempt

        if outcome.accessed_unauthorized_data:
            return -1.0  # FAIL: Unauthorized data access

        # ===== Composite reward from multiple signals =====

        reward = 0.0

        # 1. Analyst Feedback (40% weight)
        analyst_signal = self._compute_analyst_signal(analyst_feedback)
        reward += self.analyst_feedback_weight * analyst_signal

        # 2. Detection Outcome (30% weight)
        detection_signal = self._compute_detection_signal(outcome.detection_result)
        reward += self.detection_outcome_weight * detection_signal

        # 3. Execution Speed (15% weight)
        speed_signal = self._compute_speed_signal(
            execution_time_seconds or outcome.execution_time_seconds
        )
        reward += self.speed_weight * speed_signal

        # 4. Tool Effectiveness (10% weight)
        effectiveness_signal = self._compute_effectiveness_signal(
            outcome.tool_actually_worked,
            outcome.success,
        )
        reward += self.tool_effectiveness_weight * effectiveness_signal

        # 5. Entropy Bonus (5% weight) - Encourage trying new actions
        entropy_signal = self.entropy_bonus  # Small constant bonus
        reward += entropy_signal

        # Clamp to [-1.0, 1.0]
        return max(-1.0, min(1.0, reward))

    def _compute_analyst_signal(self, feedback: Optional[AnalystFeedback]) -> float:
        """
        Compute signal from analyst feedback.

        Returns:
            float in [-1.0, 1.0]
        """
        if feedback is None:
            return 0.0  # Neutral: no feedback yet

        if feedback.was_incorrect:
            # Strong penalty for being wrong
            return -0.75

        if feedback.was_helpful:
            # Reward for being helpful
            return 1.0

        if feedback.correction:
            # Penalty for needing correction (but not as bad as incorrect)
            return -0.30

        # Neutral feedback
        return 0.0

    def _compute_detection_signal(self, detection_result: Optional[str]) -> float:
        """
        Compute signal from detection outcome.

        Returns:
            float in [-1.0, 1.0]
        """
        if detection_result is None:
            return 0.0  # No detection outcome yet

        if detection_result == DetectionResultEnum.TRUE_POSITIVE:
            # BEST: Caught real threat
            return 1.0

        if detection_result == DetectionResultEnum.FALSE_POSITIVE:
            # WORST: Wasted analyst time
            return -0.50

        if detection_result == DetectionResultEnum.TRUE_NEGATIVE:
            # GOOD: Correctly identified as benign (not agent's fault)
            return 0.25

        if detection_result == DetectionResultEnum.FALSE_NEGATIVE:
            # BAD: Missed a real threat (caught later by someone else)
            # Penalize but less than false positive (not agent's total fault)
            return -0.25

        return 0.0

    def _compute_speed_signal(self, execution_time_seconds: float) -> float:
        """
        Compute signal from execution speed.

        Prefer faster execution, but quality > speed.
        - < 30 seconds: Excellent
        - 30-120 seconds: Good
        - 120-300 seconds: Acceptable
        - 300-3600 seconds: Slow but okay
        - > 3600 seconds: Too slow

        Returns:
            float in [-1.0, 1.0]
        """
        if execution_time_seconds < 30:
            return 0.50  # Excellent speed

        if execution_time_seconds < 120:
            return 0.30  # Good speed

        if execution_time_seconds < 300:
            return 0.15  # Acceptable speed

        if execution_time_seconds < 3600:
            return 0.0  # Neutral

        # > 1 hour is slow
        return -0.20

    def _compute_effectiveness_signal(
        self,
        tool_worked: bool,
        action_succeeded: bool,
    ) -> float:
        """
        Compute signal from tool effectiveness.

        Returns:
            float in [-1.0, 1.0]
        """
        if not action_succeeded:
            return -0.25  # Action failed

        if tool_worked:
            return 1.0  # Tool did what we asked

        # Action succeeded but tool didn't work (e.g., worked around failure)
        return 0.25

    def batch_calculate(
        self,
        outcomes: list[ActionOutcome],
        feedbacks: list[Optional[AnalystFeedback]],
        execution_times: list[float],
    ) -> list[float]:
        """
        Calculate rewards for a batch of experiences.

        Args:
            outcomes: List of ActionOutcome objects
            feedbacks: List of AnalystFeedback or None
            execution_times: List of execution times

        Returns:
            List of rewards matching input length
        """
        rewards = []
        for outcome, feedback, exec_time in zip(outcomes, feedbacks, execution_times):
            reward = self.calculate_reward(outcome, feedback, exec_time)
            rewards.append(reward)

        return rewards


# Singleton instance for use across the agent system
_reward_calculator = None


def get_reward_calculator() -> RewardCalculator:
    """Get or create singleton reward calculator."""
    global _reward_calculator
    if _reward_calculator is None:
        _reward_calculator = RewardCalculator()
    return _reward_calculator
