"""Learning-enabled base agent with RL capabilities."""

import logging
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID, uuid4

import torch
import numpy as np

from app.agents.base.agent import BaseAgent
from app.agents.base.models import (
    AgentExecutionContext,
    AgentExecutionResult,
    AgentMetadata,
)
from app.agents.base.types import ExecutionStatus

from app.agents.learning.schemas import (
    RLAction,
    AnalystFeedback,
)
from app.agents.learning.state_builder import StateBuilder
from app.agents.learning.policy_network import PolicyNetwork
from app.agents.learning.reward_calculator import get_reward_calculator
from app.agents.learning.safety_filter import SafetyFilter

from app.db.session import AsyncSessionLocal
from app.models.rl_experience import RlExperience

logger = logging.getLogger(__name__)


class LearningBaseAgent(BaseAgent):
    """
    BaseAgent extended with self-learning capabilities.

    Learns from analyst feedback and detection outcomes to improve
    decision-making over time. Uses policy network for action selection
    and safety filter to prevent policy violations.

    Key features:
    - State representation from context
    - Action selection via policy network
    - Safety constraint enforcement
    - Experience storage for training
    - Analyst feedback incorporation
    """

    def __init__(
        self,
        metadata: AgentMetadata,
        policy_network: Optional[PolicyNetwork] = None,
        state_builder: Optional[StateBuilder] = None,
        safety_filter: Optional[SafetyFilter] = None,
    ):
        """
        Initialize learning agent.

        Args:
            metadata: Agent identity and capabilities
            policy_network: RL policy network (creates new if None)
            state_builder: State vector builder (creates new if None)
            safety_filter: Safety constraint enforcer (creates new if None)
        """
        super().__init__(metadata)

        # RL components
        self.policy_network = policy_network or PolicyNetwork(
            state_dim=64, action_dim=256
        )
        self.state_builder = state_builder or StateBuilder()
        self.safety_filter = safety_filter or SafetyFilter()
        self.reward_calculator = get_reward_calculator()

        # Action space (defined by subclass or default)
        self.action_space = self._define_action_space()

        logger.info(
            f"Learning agent {metadata.name} initialized with RL capabilities"
        )

    def _define_action_space(self) -> list[RLAction]:
        """
        Define available actions for this agent.

        Subclasses override to define domain-specific actions.
        Default is generic actions.

        Returns:
            List of RLAction objects representing all possible actions
        """
        return []  # Subclass responsibility

    def _make_result(
        self,
        context: AgentExecutionContext,
        status: ExecutionStatus,
        *,
        decision_id: Optional[str] = None,
        output: Optional[dict] = None,
        error: Optional[str] = None,
        started_at: Optional[datetime] = None,
    ) -> AgentExecutionResult:
        """Build a valid AgentExecutionResult carrying timing and decision linkage."""
        start = started_at or datetime.now(timezone.utc).replace(tzinfo=None)
        if start.tzinfo is not None:
            start = start.replace(tzinfo=None)
        end = datetime.now(timezone.utc).replace(tzinfo=None)
        duration_ms = max(0, int((end - start).total_seconds() * 1000))
        return AgentExecutionResult(
            task_id=str(context.task_id),
            agent_id=self.metadata.agent_id,
            status=status,
            output=output,
            error=error,
            started_at=start,
            completed_at=end,
            duration_ms=duration_ms,
            decision_id=decision_id,
        )

    @staticmethod
    def _ctx_value(context: AgentExecutionContext, field: str, default: Any) -> Any:
        """Read RBAC/RL attribute from context attr, metadata, or payload."""
        val = getattr(context, field, None)
        if val is not None:
            return val
        meta = context.metadata if isinstance(context.metadata, dict) else {}
        if field in meta and meta[field] is not None:
            return meta[field]
        payload = context.payload if isinstance(context.payload, dict) else {}
        if field in payload and payload[field] is not None:
            return payload[field]
        return default

    async def execute(
        self, context: AgentExecutionContext
    ) -> AgentExecutionResult:
        """
        Execute agent with learned policy.

        1. Build state from context
        2. Get action from policy network
        3. Apply safety filter
        4. Execute action
        5. Store experience for learning
        """
        started_at = datetime.now(timezone.utc).replace(tzinfo=None)
        decision_id = str(uuid4())

        try:
            # 1. Build state from context
            agent_state = self.state_builder.build_state(context)
            state_vector = self.state_builder.to_vector(agent_state)

            logger.info(
                f"Agent {self.metadata.name} executing task",
                extra={"decision_id": decision_id, "severity": agent_state.severity_level},
            )

            # 2. Get action from policy network
            action = await self._select_action(state_vector, context)

            if action is None:
                return self._make_result(
                    context,
                    ExecutionStatus.FAILED,
                    decision_id=decision_id,
                    error="No valid action selected by policy",
                    started_at=started_at,
                )

            # 3. Apply safety filter
            safe_action = self.safety_filter.enforce(
                action,
                self.metadata.agent_id,
                self._ctx_value(context, "analyst_role", "analyst"),
                list(self._ctx_value(context, "approved_targets", [])),
                list(self._ctx_value(context, "allowed_tools", [])),
                bool(self._ctx_value(context, "can_approve_high_risk", False)),
            )

            if safe_action is None:
                logger.warning(
                    "Action blocked by safety filter",
                    extra={
                        "decision_id": decision_id,
                        "original_action": str(action.action_type),
                    },
                )
                return self._make_result(
                    context,
                    ExecutionStatus.FAILED,
                    decision_id=decision_id,
                    error="Action violates safety constraints",
                    started_at=started_at,
                )

            # 4. Execute action (delegate to subclass)
            result = await self._execute_action(safe_action, context)

            # 5. Store experience for later training
            await self._store_experience(
                state_vector,
                action,
                result,
                context,
            )

            logger.info(
                f"Agent {self.metadata.name} completed task",
                extra={"decision_id": decision_id, "status": str(result.status)},
            )

            return result

        except Exception as e:
            logger.error(f"Agent execution failed: {str(e)}", exc_info=True)
            return self._make_result(
                context,
                ExecutionStatus.FAILED,
                decision_id=decision_id,
                error=f"Execution error: {str(e)}",
                started_at=started_at,
            )

    async def _select_action(
        self,
        state_vector: np.ndarray,
        context: AgentExecutionContext,
    ) -> Optional[RLAction]:
        """
        Select action from policy network.

        Samples from policy network based on state, then
        maps to concrete action from action space.

        Args:
            state_vector: Normalized state vector
            context: Execution context

        Returns:
            Selected RLAction or None if selection fails
        """

        try:
            # Convert to tensor
            state_tensor = torch.tensor(state_vector, dtype=torch.float32).unsqueeze(0)

            # Get action probabilities from policy
            with torch.no_grad():
                action_id, log_prob = self.policy_network.get_action(state_tensor)

            # Map action ID to concrete action
            if action_id < len(self.action_space):
                return self.action_space[action_id]

            logger.warning(f"Invalid action ID from policy: {action_id}")
            return None

        except Exception as e:
            logger.error(f"Action selection failed: {str(e)}")
            return None

    async def _execute_action(
        self,
        action: RLAction,
        context: AgentExecutionContext,
    ) -> AgentExecutionResult:
        """
        Execute the selected action.

        Subclasses implement domain-specific logic.

        Args:
            action: RLAction to execute
            context: Execution context

        Returns:
            AgentExecutionResult with outcome
        """
        # Placeholder - subclasses override
        raise NotImplementedError(
            "Subclasses must implement _execute_action()"
        )

    async def _store_experience(
        self,
        state_vector: np.ndarray,
        action: RLAction,
        result: AgentExecutionResult,
        context: AgentExecutionContext,
    ) -> None:
        """
        Store experience for offline training.

        Experiences are stored in PostgreSQL for later training.

        Args:
            state_vector: State that was executed
            action: Action that was taken
            result: Execution result
            context: Execution context
        """

        try:
            import numpy as np

            async with AsyncSessionLocal() as session:
                experience = RlExperience(
                    agent_id=str(self.metadata.agent_id),
                    decision_id=getattr(result, "decision_id", str(uuid4())),
                    state_vector=np.array(state_vector, dtype=np.float32).tobytes(),
                    action_id=hash(action.action_type) % 100000,
                    action_type=action.action_type.value,
                    action_rationale=action.rationale,
                    action_risk_level=action.risk_level.value,
                    reward=0.0,
                    execution_status=result.status.value if hasattr(result.status, 'value') else str(result.status),
                    error_message=result.error if result.status != ExecutionStatus.SUCCESS else None,
                    policy_version=self.get_policy_version(),
                )
                session.add(experience)
                await session.commit()

            logger.info(
                f"Experience stored for agent {self.metadata.name}",
                extra={"action": str(action.action_type)},
            )

        except Exception as e:
            logger.error(f"Failed to store experience: {str(e)}")

    async def receive_analyst_feedback(
        self,
        decision_id: str,
        feedback: AnalystFeedback,
    ) -> None:
        """
        Receive analyst feedback on a previous decision.

        Updates experience record with feedback, allowing
        reward calculation during training.

        Args:
            decision_id: Decision ID from agent execution
            feedback: AnalystFeedback (helpful, incorrect, correction)
        """

        try:
            async with AsyncSessionLocal() as session:
                from sqlalchemy import select

                result = await session.execute(
                    select(RlExperience).where(RlExperience.decision_id == decision_id)
                )
                experience = result.scalar_one_or_none()
                if experience:
                    experience.feedback_was_helpful = feedback.was_helpful
                    experience.feedback_was_incorrect = feedback.was_incorrect
                    experience.feedback_correction = feedback.correction
                    experience.feedback_notes = feedback.notes
                    experience.has_feedback = True
                    await session.commit()

            logger.info(
                f"Analyst feedback recorded for decision {decision_id}",
                extra={
                    "helpful": feedback.was_helpful,
                    "incorrect": feedback.was_incorrect,
                },
            )

        except Exception as e:
            logger.error(f"Failed to record analyst feedback: {str(e)}")

    def get_policy_version(self) -> int:
        """Get current policy network version."""
        return getattr(self.metadata, "policy_version", 1)

    def get_safety_statistics(self) -> dict:
        """Get safety filter statistics."""
        return self.safety_filter.get_statistics()

    async def health_check(self) -> dict:
        """
        Health check including policy network status.

        Overrides BaseAgent.health_check() to add RL-specific info.
        """

        base_health = await super().health_check()
        base_dict = base_health.model_dump() if hasattr(base_health, "model_dump") else dict(base_health)

        return {
            **base_dict,
            "policy_version": self.get_policy_version(),
            "safety_violations_detected": self.get_safety_statistics()[
                "violations_detected"
            ],
            "safety_violations_blocked": self.get_safety_statistics()[
                "violations_blocked"
            ],
        }
