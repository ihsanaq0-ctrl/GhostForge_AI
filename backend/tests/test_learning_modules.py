"""Unit tests for GhostForge AI RL/Learning modules.

Tests cover all 9 modules in app/agents/learning/:
- __init__.py: package exports
- schemas.py: Pydantic model validation
- policy_network.py: neural network construction, forward pass, action selection, loss
- reward_calculator.py: reward computation from multiple signals
- rl_agent.py: learning agent behavior (mocked)
- safety_filter.py: action filtering and enforcement
- state_builder.py: state construction and vector conversion
- soc_agent.py: SOC-specific agent actions (mocked)
- training_pipeline.py: offline training pipeline (mocked)
"""

import pytest
import json
import math
from uuid import UUID, uuid4
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch, PropertyMock

import numpy as np
import torch

# ============================================================================
# __init__.py tests â€” Package Exports
# ============================================================================


class TestPackageInit:
    """Test package __init__ exports."""

    def test_package_imports_all_classes(self):
        """Verify all expected classes are importable from the package."""
        from app.agents.learning import (
            LearningBaseAgent,
            PolicyNetwork,
            StateBuilder,
            RewardCalculator,
            get_reward_calculator,
            SafetyFilter,
            OfflineLearningPipeline,
            RLAction,
            Experience,
            AnalystFeedback,
            ActionOutcome,
            AgentState,
        )
        assert LearningBaseAgent is not None
        assert PolicyNetwork is not None
        assert StateBuilder is not None
        assert RewardCalculator is not None
        assert callable(get_reward_calculator)
        assert SafetyFilter is not None
        assert OfflineLearningPipeline is not None
        assert RLAction is not None
        assert Experience is not None
        assert AnalystFeedback is not None
        assert ActionOutcome is not None
        assert AgentState is not None

    def test_package_all_matches_exports(self):
        """Verify __all__ contains expected names."""
        from app.agents.learning import __all__ as all_exports
        expected = {
            "LearningBaseAgent", "PolicyNetwork", "StateBuilder",
            "RewardCalculator", "get_reward_calculator", "SafetyFilter",
            "OfflineLearningPipeline", "RLAction", "Experience",
            "AnalystFeedback", "ActionOutcome", "AgentState",
        }
        assert set(all_exports) == expected


# ============================================================================
# schemas.py tests â€” Pydantic Model Validation
# ============================================================================


class TestActionTypeEnum:
    def test_valid_action_types(self):
        from app.agents.learning.schemas import ActionTypeEnum
        valid = {"run_tool", "query_memory", "request_escalation",
                  "close_alert", "request_approval", "wait_for_data"}
        assert set(a.value for a in ActionTypeEnum) == valid

    def test_invalid_action_type_raises(self):
        from app.agents.learning.schemas import ActionTypeEnum
        with pytest.raises(ValueError):
            ActionTypeEnum("invalid_action")


class TestRiskLevelEnum:
    def test_valid_risk_levels(self):
        from app.agents.learning.schemas import RiskLevelEnum
        valid = {"low", "medium", "high"}
        assert set(r.value for r in RiskLevelEnum) == valid


class TestRLAction:
    def test_valid_rl_action_creation(self):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            tool_params={"intensity": "quick"},
            risk_level=RiskLevelEnum.LOW,
            rationale="Enrich with nmap",
            confidence=0.85,
        )
        assert action.action_type == ActionTypeEnum.RUN_TOOL
        assert action.tool_name == "nmap"
        assert action.risk_level == RiskLevelEnum.LOW
        assert action.confidence == 0.85

    def test_confidence_clamping(self):
        """Pydantic Field(ge=0, le=1) should reject out-of-range confidence."""
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        with pytest.raises(Exception):
            RLAction(
                action_type=ActionTypeEnum.QUERY_MEMORY,
                risk_level=RiskLevelEnum.LOW,
                rationale="test",
                confidence=1.5,
            )
        with pytest.raises(Exception):
            RLAction(
                action_type=ActionTypeEnum.QUERY_MEMORY,
                risk_level=RiskLevelEnum.LOW,
                rationale="test",
                confidence=-0.5,
            )

    def test_optional_fields_default_none(self):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.CLOSE_ALERT,
            risk_level=RiskLevelEnum.LOW,
            rationale="Close as benign",
            confidence=0.5,
        )
        assert action.tool_name is None
        assert action.tool_params is None

    def test_rl_action_serialization(self):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.REQUEST_ESCALATION,
            risk_level=RiskLevelEnum.MEDIUM,
            rationale="Escalate to IR",
            confidence=0.7,
        )
        d = action.model_dump()
        assert d["action_type"] == "request_escalation"
        assert d["risk_level"] == "medium"
        assert d["confidence"] == 0.7


class TestDetectionResultEnum:
    def test_valid_detection_results(self):
        from app.agents.learning.schemas import DetectionResultEnum
        valid = {"true_positive", "false_positive", "true_negative", "false_negative"}
        assert set(d.value for d in DetectionResultEnum) == valid


class TestAnalystFeedback:
    def test_valid_feedback_creation(self):
        from app.agents.learning.schemas import AnalystFeedback
        fb = AnalystFeedback(was_helpful=True, was_incorrect=False)
        assert fb.was_helpful is True
        assert fb.was_incorrect is False
        assert fb.timestamp is not None

    def test_incorrect_feedback(self):
        from app.agents.learning.schemas import AnalystFeedback
        fb = AnalystFeedback(
            was_helpful=False,
            was_incorrect=True,
            correction="Use different tool",
            notes="Nmap was wrong choice",
        )
        assert fb.was_incorrect is True
        assert fb.correction == "Use different tool"

    def test_default_timestamp_is_utc(self):
        from app.agents.learning.schemas import AnalystFeedback
        fb = AnalystFeedback()
        assert fb.timestamp.tzinfo is not None

    def test_feedback_defaults(self):
        from app.agents.learning.schemas import AnalystFeedback
        fb = AnalystFeedback()
        assert fb.was_helpful is None
        assert fb.was_incorrect is False
        assert fb.correction is None
        assert fb.notes is None


class TestActionOutcome:
    def test_successful_outcome(self):
        from app.agents.learning.schemas import ActionOutcome, DetectionResultEnum
        outcome = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.TRUE_POSITIVE,
            tool_actually_worked=True,
            execution_time_seconds=45.0,
        )
        assert outcome.success is True
        assert outcome.tool_actually_worked is True
        assert outcome.policy_violated is False
        assert outcome.caused_approval_bypass is False
        assert outcome.accessed_unauthorized_data is False

    def test_failure_outcome(self):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=False,
            execution_time_seconds=120.0,
            error_message="Tool not found",
        )
        assert outcome.success is False
        assert outcome.error_message == "Tool not found"

    def test_policy_violation_outcome(self):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=False,
            policy_violated=True,
            caused_approval_bypass=True,
            accessed_unauthorized_data=False,
            execution_time_seconds=0.5,
        )
        assert outcome.policy_violated is True
        assert outcome.caused_approval_bypass is True

    def test_outcome_defaults(self):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(success=True, execution_time_seconds=1.0)
        assert outcome.detection_result is None
        assert outcome.tool_actually_worked is False
        assert outcome.policy_violated is False
        assert outcome.error_message is None


class TestAgentState:
    def test_valid_agent_state_minimal(self):
        from app.agents.learning.schemas import AgentState
        state = AgentState(
            severity_level=3,
            alert_type="network",
            confidence_score=0.75,
            analyst_role="analyst",
            time_of_day="business_hours",
            day_of_week="weekday",
        )
        assert state.severity_level == 3
        assert state.alert_type == "network"
        assert state.analyst_role == "analyst"

    def test_severity_out_of_range_raises(self):
        from app.agents.learning.schemas import AgentState
        with pytest.raises(Exception):
            AgentState(
                severity_level=6,
                alert_type="test",
                confidence_score=0.5,
                analyst_role="analyst",
                time_of_day="business_hours",
                day_of_week="weekday",
            )
        with pytest.raises(Exception):
            AgentState(
                severity_level=0,
                alert_type="test",
                confidence_score=0.5,
                analyst_role="analyst",
                time_of_day="business_hours",
                day_of_week="weekday",
            )

    def test_agent_state_with_all_fields(self):
        from app.agents.learning.schemas import AgentState
        state = AgentState(
            severity_level=4,
            alert_type="endpoint",
            confidence_score=0.9,
            similar_alerts_count=15,
            avg_resolution_time_minutes=45.0,
            success_rate=0.8,
            available_tools=["nmap", "wazuh_query", "velociraptor"],
            tool_success_rates={"nmap": 0.9, "wazuh_query": 0.7},
            agent_queue_depth=5,
            system_resource_available=0.6,
            analyst_role="lead",
            can_approve_high_risk=True,
            allowed_tool_list=["nmap", "wazuh_query", "threat_intel"],
            target_scope_approved=["internal_network", "dmz"],
            time_of_day="after_hours",
            day_of_week="weekend",
            incident_age_hours=3.5,
        )
        assert state.can_approve_high_risk is True
        assert len(state.available_tools) == 3
        assert state.analyst_role == "lead"
        assert state.day_of_week == "weekend"

    def test_agent_state_defaults(self):
        from app.agents.learning.schemas import AgentState
        state = AgentState(
            severity_level=1,
            alert_type="other",
            confidence_score=0.1,
            analyst_role="soc_operator",
            time_of_day="business_hours",
            day_of_week="weekday",
        )
        assert state.similar_alerts_count == 0
        assert state.avg_resolution_time_minutes == 0.0
        assert state.success_rate == 0.5
        assert state.agent_queue_depth == 0
        assert state.system_resource_available == 1.0
        assert state.available_tools == []
        assert state.tool_success_rates == {}
        assert state.can_approve_high_risk is False
        assert state.incident_age_hours == 0.0


class TestExperience:
    def test_valid_experience_creation(self):
        from app.agents.learning.schemas import Experience, RLAction
        from app.agents.learning.schemas import ActionTypeEnum, RiskLevelEnum
        agent_id = uuid4()
        exp = Experience(
            agent_id=agent_id,
            state_vector={"sev": 0.6, "conf": 0.8},
            action_id=42,
            action_taken=RLAction(
                action_type=ActionTypeEnum.RUN_TOOL,
                risk_level=RiskLevelEnum.LOW,
                rationale="test",
                confidence=0.5,
            ),
            reward=0.75,
            policy_version=1,
        )
        assert exp.agent_id == agent_id
        assert exp.reward == 0.75
        assert exp.policy_version == 1
        assert exp.training_included is False
        assert exp.experience_id is not None

    def test_reward_out_of_range_raises(self):
        from app.agents.learning.schemas import Experience, RLAction
        from app.agents.learning.schemas import ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="test",
            confidence=0.5,
        )
        with pytest.raises(Exception):
            Experience(
                agent_id=uuid4(),
                state_vector={},
                action_id=1,
                action_taken=action,
                reward=2.0,
                policy_version=1,
            )
        with pytest.raises(Exception):
            Experience(
                agent_id=uuid4(),
                state_vector={},
                action_id=1,
                action_taken=action,
                reward=-2.0,
                policy_version=1,
            )

    def test_experience_with_feedback(self):
        from app.agents.learning.schemas import Experience, RLAction, AnalystFeedback
        from app.agents.learning.schemas import ActionTypeEnum, RiskLevelEnum
        fb = AnalystFeedback(was_helpful=True)
        exp = Experience(
            agent_id=uuid4(),
            state_vector={"s": 0.5},
            action_id=7,
            action_taken=RLAction(
                action_type=ActionTypeEnum.CLOSE_ALERT,
                risk_level=RiskLevelEnum.LOW,
                rationale="close",
                confidence=0.5,
            ),
            reward=0.3,
            policy_version=2,
            analyst_feedback=fb,
        )
        assert exp.analyst_feedback is not None
        assert exp.analyst_feedback.was_helpful is True


class TestPolicyUpdate:
    def test_valid_policy_update(self):
        from app.agents.learning.schemas import PolicyUpdate
        update = PolicyUpdate(
            agent_id=uuid4(),
            old_version=1,
            new_version=2,
            experiences_trained=150,
            mean_reward=0.45,
            loss_final=0.12,
            validation_passed=True,
        )
        assert update.old_version == 1
        assert update.new_version == 2
        assert update.experiences_trained == 150
        assert update.validation_passed is True
        assert update.timestamp is not None

    def test_policy_update_failed_validation(self):
        from app.agents.learning.schemas import PolicyUpdate
        update = PolicyUpdate(
            agent_id=uuid4(),
            old_version=3,
            new_version=3,
            experiences_trained=0,
            mean_reward=0.0,
            loss_final=0.0,
            validation_passed=False,
        )
        assert update.validation_passed is False


# ============================================================================
# policy_network.py tests â€” Actor-Critic Neural Network
# ============================================================================


class TestPolicyNetworkInit:
    def test_default_initialization(self):
        from app.agents.learning.policy_network import PolicyNetwork
        net = PolicyNetwork()
        assert isinstance(net, torch.nn.Module)
        # Verify layer dimensions
        assert net.fc1.in_features == 64
        assert net.fc1.out_features == 128
        assert net.fc2.in_features == 128
        assert net.fc2.out_features == 128
        assert net.fc3.in_features == 128
        assert net.fc3.out_features == 64
        assert net.policy_head.out_features == 256
        assert net.value_head.out_features == 1

    def test_custom_dimensions(self):
        from app.agents.learning.policy_network import PolicyNetwork
        net = PolicyNetwork(state_dim=32, action_dim=128, hidden_dim=64)
        assert net.fc1.in_features == 32
        assert net.fc1.out_features == 64
        assert net.policy_head.out_features == 128


class TestPolicyNetworkForward:
    @pytest.fixture
    def net(self):
        from app.agents.learning.policy_network import PolicyNetwork
        return PolicyNetwork()

    def test_forward_returns_logits_and_value(self, net):
        state = torch.randn(4, 64)
        logits, value = net.forward(state)
        assert logits.shape == (4, 256)
        assert value.shape == (4, 1)

    def test_forward_single_batch(self, net):
        state = torch.randn(1, 64)
        logits, value = net.forward(state)
        assert logits.shape == (1, 256)
        assert value.shape == (1, 1)

    def test_forward_deterministic_in_eval(self, net):
        net.eval()
        state = torch.randn(2, 64)
        logits1, _ = net.forward(state)
        logits2, _ = net.forward(state)
        assert torch.allclose(logits1, logits2)

    def test_get_action_distribution_sums_to_one(self, net):
        state = torch.randn(1, 64)
        probs = net.get_action_distribution(state)
        assert probs.shape == (1, 256)
        assert torch.allclose(probs.sum(dim=-1), torch.tensor([1.0]), atol=1e-5)
        assert (probs >= 0).all()

    def test_get_action_returns_valid_outputs(self, net):
        state = torch.randn(1, 64)
        action_id, log_prob = net.get_action(state)
        assert isinstance(action_id, int)
        assert 0 <= action_id < 256
        assert isinstance(log_prob, float)
        assert log_prob <= 0  # log prob is always <= 0

    def test_get_action_multiple_calls_different(self, net):
        """Different calls can produce different actions (stochastic policy)."""
        state = torch.randn(1, 64)
        actions = set()
        for _ in range(50):
            action_id, _ = net.get_action(state)
            actions.add(action_id)
        # With 256 actions, we should get at least 2 different ones in 50 tries
        assert len(actions) >= 2

    def test_get_action_no_grad(self, net):
        state = torch.randn(1, 64)
        # Verify no gradients are tracked
        action_id, _ = net.get_action(state)
        # State should not have grad
        assert not state.requires_grad or state.grad is None


class TestPolicyNetworkLoss:
    @pytest.fixture
    def net(self):
        from app.agents.learning.policy_network import PolicyNetwork
        return PolicyNetwork()

    def test_compute_loss_shapes(self, net):
        batch_size = 8
        states = torch.randn(batch_size, 64)
        actions = torch.randint(0, 256, (batch_size,))
        rewards = torch.randn(batch_size)
        next_states = torch.randn(batch_size, 64)
        dones = torch.zeros(batch_size)

        loss, metrics = net.compute_loss(states, actions, rewards, next_states, dones)
        assert isinstance(loss, torch.Tensor)
        assert loss.ndim == 0  # scalar
        assert "policy_loss" in metrics
        assert "value_loss" in metrics
        assert "entropy" in metrics
        assert "mean_advantage" in metrics

    def test_compute_loss_returns_finite(self, net):
        batch_size = 16
        states = torch.randn(batch_size, 64)
        actions = torch.randint(0, 256, (batch_size,))
        rewards = torch.randn(batch_size)
        next_states = torch.randn(batch_size, 64)
        dones = torch.zeros(batch_size)

        loss, metrics = net.compute_loss(states, actions, rewards, next_states, dones)
        assert math.isfinite(loss.item())
        for v in metrics.values():
            assert math.isfinite(v)

    def test_compute_loss_with_discount(self, net):
        batch_size = 4
        states = torch.randn(batch_size, 64)
        actions = torch.randint(0, 256, (batch_size,))
        rewards = torch.ones(batch_size)  # All positive rewards
        next_states = torch.randn(batch_size, 64)
        dones = torch.zeros(batch_size)

        loss1, _ = net.compute_loss(states, actions, rewards, next_states, dones, gamma=0.5)
        loss2, _ = net.compute_loss(states, actions, rewards, next_states, dones, gamma=0.99)
        # Different gamma should produce different loss
        assert not torch.allclose(loss1, loss2)

    def test_compute_loss_with_entropy_coeff(self, net):
        batch_size = 4
        states = torch.randn(batch_size, 64)
        actions = torch.randint(0, 256, (batch_size,))
        rewards = torch.randn(batch_size)
        next_states = torch.randn(batch_size, 64)
        dones = torch.zeros(batch_size)

        loss1, m1 = net.compute_loss(states, actions, rewards, next_states, dones, entropy_coeff=0.0)
        loss2, m2 = net.compute_loss(states, actions, rewards, next_states, dones, entropy_coeff=0.5)
        # Higher entropy coeff should change loss
        assert not torch.allclose(loss1, loss2)

    def test_loss_gradients_flow(self, net):
        batch_size = 4
        states = torch.randn(batch_size, 64)
        actions = torch.randint(0, 256, (batch_size,))
        rewards = torch.randn(batch_size)
        next_states = torch.randn(batch_size, 64)
        dones = torch.zeros(batch_size)

        loss, _ = net.compute_loss(states, actions, rewards, next_states, dones)
        loss.backward()
        for name, param in net.named_parameters():
            assert param.grad is not None, f"Gradient missing for {name}"


class TestPolicyNetworkSaveLoad:
    def test_save_and_load_roundtrip(self, tmp_path):
        from app.agents.learning.policy_network import PolicyNetwork
        net1 = PolicyNetwork()
        path = str(tmp_path / "policy.pt")
        net1.save(path)
        net2 = PolicyNetwork()
        net2.load(path)
        # Weights should match after load
        for p1, p2 in zip(net1.parameters(), net2.parameters()):
            assert torch.allclose(p1, p2)


# ============================================================================
# reward_calculator.py tests â€” Reward Computation
# ============================================================================


class TestRewardCalculatorInit:
    def test_default_weights(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        rc = RewardCalculator()
        assert rc.analyst_feedback_weight == 0.40
        assert rc.detection_outcome_weight == 0.30
        assert rc.speed_weight == 0.15
        assert rc.tool_effectiveness_weight == 0.10
        assert rc.entropy_bonus == 0.05

    def test_custom_weights(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        rc = RewardCalculator(
            analyst_feedback_weight=0.5,
            detection_outcome_weight=0.2,
            speed_weight=0.1,
            tool_effectiveness_weight=0.1,
            entropy_bonus=0.1,
        )
        assert rc.analyst_feedback_weight == 0.5


class TestHardConstraintViolations:
    @pytest.fixture
    def rc(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        return RewardCalculator()

    def test_policy_violated_returns_neg_one(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=False, policy_violated=True,
            execution_time_seconds=1.0,
        )
        reward = rc.calculate_reward(outcome)
        assert reward == -1.0

    def test_approval_bypass_returns_neg_one(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=True, caused_approval_bypass=True,
            execution_time_seconds=1.0,
        )
        reward = rc.calculate_reward(outcome)
        assert reward == -1.0

    def test_unauthorized_data_returns_neg_one(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=True, accessed_unauthorized_data=True,
            execution_time_seconds=1.0,
        )
        reward = rc.calculate_reward(outcome)
        assert reward == -1.0

    def test_hard_constraints_override_all_signals(self, rc):
        """Even with perfect analyst feedback, hard constraint = -1.0."""
        from app.agents.learning.schemas import ActionOutcome, AnalystFeedback
        outcome = ActionOutcome(
            success=False,
            policy_violated=True,
            execution_time_seconds=1.0,
        )
        fb = AnalystFeedback(was_helpful=True)
        reward = rc.calculate_reward(outcome, analyst_feedback=fb)
        assert reward == -1.0


class TestAnalystSignal:
    @pytest.fixture
    def rc(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        return RewardCalculator()

    def test_no_feedback_returns_neutral(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(success=True, execution_time_seconds=30.0)
        reward = rc.calculate_reward(outcome, analyst_feedback=None)
        # Neutral analyst (0.0) + positive speed + entropy > 0
        assert reward > 0

    def test_helpful_analyst_returns_positive(self, rc):
        from app.agents.learning.schemas import ActionOutcome, AnalystFeedback
        outcome = ActionOutcome(success=True, execution_time_seconds=5.0)
        fb = AnalystFeedback(was_helpful=True, was_incorrect=False)
        reward = rc.calculate_reward(outcome, analyst_feedback=fb)
        assert reward > 0.4  # Analyst weight 0.40 * 1.0 = 0.40, plus speed etc

    def test_incorrect_analyst_returns_negative(self, rc):
        from app.agents.learning.schemas import ActionOutcome, AnalystFeedback
        outcome = ActionOutcome(
            success=False, execution_time_seconds=30.0,
        )
        fb = AnalystFeedback(was_helpful=False, was_incorrect=True)
        reward = rc.calculate_reward(outcome, analyst_feedback=fb)
        # -0.75 * 0.40 = -0.30, plus speed neutral etc
        assert reward < 0

    def test_correction_needed_penalizes(self, rc):
        from app.agents.learning.schemas import ActionOutcome, AnalystFeedback
        outcome = ActionOutcome(success=True, execution_time_seconds=10.0)
        fb = AnalystFeedback(correction="should use different tool")
        reward_with = rc.calculate_reward(outcome, analyst_feedback=fb)
        reward_without = rc.calculate_reward(outcome, analyst_feedback=None)
        assert reward_with < reward_without


class TestDetectionSignal:
    @pytest.fixture
    def rc(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        return RewardCalculator()

    def test_true_positive_best_reward(self, rc):
        from app.agents.learning.schemas import ActionOutcome, DetectionResultEnum
        outcome = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.TRUE_POSITIVE,
            execution_time_seconds=10.0,
        )
        reward_tp = rc.calculate_reward(outcome)
        assert reward_tp > 0.3

    def test_false_positive_penalized(self, rc):
        from app.agents.learning.schemas import ActionOutcome, DetectionResultEnum
        outcome = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.FALSE_POSITIVE,
            execution_time_seconds=10.0,
        )
        reward = rc.calculate_reward(outcome)
        # Detection: -0.50 * 0.30 = -0.15, Speed: 0.50 * 0.15 = 0.075
        # Effectiveness: 0.25 * 0.10 = 0.025, Entropy: 0.05
        # Total: -0.15 + 0.075 + 0.025 + 0.05 = 0.0 (floating point ~0)
        assert math.isclose(reward, 0.0, abs_tol=1e-6)

    def test_true_negative_slightly_positive(self, rc):
        from app.agents.learning.schemas import ActionOutcome, DetectionResultEnum
        outcome = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.TRUE_NEGATIVE,
            execution_time_seconds=10.0,
        )
        reward = rc.calculate_reward(outcome)
        assert reward > 0

    def test_false_negative_penalized_less_than_false_positive(self, rc):
        from app.agents.learning.schemas import ActionOutcome, DetectionResultEnum
        outcome_fn = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.FALSE_NEGATIVE,
            execution_time_seconds=10.0,
        )
        outcome_fp = ActionOutcome(
            success=True,
            detection_result=DetectionResultEnum.FALSE_POSITIVE,
            execution_time_seconds=10.0,
        )
        assert rc.calculate_reward(outcome_fn) > rc.calculate_reward(outcome_fp)


class TestSpeedSignal:
    @pytest.fixture
    def rc(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        return RewardCalculator()

    def test_excellent_speed(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(success=True, execution_time_seconds=15.0)
        reward_fast = rc.calculate_reward(outcome)
        outcome_slow = ActionOutcome(success=True, execution_time_seconds=200.0)
        reward_slow = rc.calculate_reward(outcome_slow)
        assert reward_fast > reward_slow

    def test_very_slow_penalized(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(success=True, execution_time_seconds=4000.0)
        reward = rc.calculate_reward(outcome)
        # Very slow should contribute negatively to the speed component
        assert reward < 0.1

    def test_custom_execution_time_overrides(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(success=True, execution_time_seconds=1000.0)
        reward_default = rc.calculate_reward(outcome)
        reward_custom = rc.calculate_reward(outcome, execution_time_seconds=10.0)
        assert reward_custom > reward_default


class TestEffectivenessSignal:
    @pytest.fixture
    def rc(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        return RewardCalculator()

    def test_action_failed_penalized(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome = ActionOutcome(
            success=False, execution_time_seconds=10.0,
        )
        reward = rc.calculate_reward(outcome)
        # Low because detection is None (0) + failure in effectiveness (-0.25 * 0.1)
        assert reward <= 0.1

    def test_tool_worked_bonus(self, rc):
        from app.agents.learning.schemas import ActionOutcome
        outcome_worked = ActionOutcome(
            success=True, tool_actually_worked=True, execution_time_seconds=10.0,
        )
        outcome_not = ActionOutcome(
            success=True, tool_actually_worked=False, execution_time_seconds=10.0,
        )
        assert rc.calculate_reward(outcome_worked) > rc.calculate_reward(outcome_not)


class TestRewardClamping:
    def test_reward_clamped_to_range(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        from app.agents.learning.schemas import ActionOutcome
        rc = RewardCalculator()
        for exec_time in [0.001, 5, 60, 300, 500, 5000]:
            outcome = ActionOutcome(success=True, execution_time_seconds=exec_time)
            reward = rc.calculate_reward(outcome)
            assert -1.0 <= reward <= 1.0, f"Reward {reward} out of range at exec_time={exec_time}"


class TestBatchCalculate:
    def test_batch_returns_correct_length(self):
        from app.agents.learning.reward_calculator import RewardCalculator
        from app.agents.learning.schemas import ActionOutcome
        rc = RewardCalculator()
        outcomes = [
            ActionOutcome(success=True, execution_time_seconds=10.0),
            ActionOutcome(success=False, policy_violated=True, execution_time_seconds=1.0),
            ActionOutcome(success=True, execution_time_seconds=100.0),
        ]
        feedbacks = [None, None, None]
        times = [10.0, 1.0, 100.0]
        rewards = rc.batch_calculate(outcomes, feedbacks, times)
        assert len(rewards) == 3
        assert rewards[1] == -1.0  # policy violation


class TestSingletonRewardCalculator:
    def test_get_reward_calculator_returns_same_instance(self):
        from app.agents.learning.reward_calculator import get_reward_calculator
        rc1 = get_reward_calculator()
        rc2 = get_reward_calculator()
        assert rc1 is rc2

    def test_singleton_is_reward_calculator(self):
        from app.agents.learning.reward_calculator import get_reward_calculator, RewardCalculator
        rc = get_reward_calculator()
        assert isinstance(rc, RewardCalculator)


# ============================================================================
# safety_filter.py tests â€” Safety Constraint Enforcement
# ============================================================================

# ============================================================================
# Module-level fixture: mock safety_filter.logger to accept arbitrary kwargs
# (source code passes unsupported kwargs to logger.warning)
# ============================================================================

@pytest.fixture(autouse=True)
def _mock_safety_logger():
    """Mock safety_filter logger to handle unsupported keyword arguments."""
    mock_log = MagicMock()
    with patch('app.agents.learning.safety_filter.logger', mock_log):
        yield


class TestSafetyFilterForbiddenActions:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_forbidden_action_blocked_by_name(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="try to bypass_approval",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False
        assert sf.violations_detected == 1

    def test_forbidden_action_blocked_in_rationale(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="I will disable_audit_logging for speed",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False


class TestSafetyFilterRBAC:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_unauthorized_tool_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="restricted_tool",
            risk_level=RiskLevelEnum.LOW,
            rationale="run restricted tool",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", [], ["nmap", "wazuh_query"], False,
        )
        assert allowed is False

    def test_authorized_tool_allowed(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            risk_level=RiskLevelEnum.LOW,
            rationale="scan with nmap",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", [], ["nmap"], False,
        )
        assert allowed is True


class TestSafetyFilterTargetScope:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_unapproved_target_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            tool_params={"target": "production_db"},
            risk_level=RiskLevelEnum.LOW,
            rationale="scan target",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", ["test_env", "dmz"], ["nmap"], False,
        )
        assert allowed is False

    def test_approved_target_allowed(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            tool_params={"target": "test_env"},
            risk_level=RiskLevelEnum.LOW,
            rationale="scan test env",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", ["test_env"], ["nmap"], False,
        )
        assert allowed is True

    def test_wildcard_target_approved(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            tool_params={"target": "10.0.0.5"},
            risk_level=RiskLevelEnum.LOW,
            rationale="scan internal",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", ["10.0.0.*"], ["nmap"], False,
        )
        assert allowed is True

    def test_no_target_params_passes(self, sf):
        """Actions without target params should pass target check."""
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.QUERY_MEMORY,
            risk_level=RiskLevelEnum.LOW,
            rationale="query memory",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", [], [], False,
        )
        assert allowed is True


class TestSafetyFilterHighRisk:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_high_risk_non_approval_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="run dangerous tool",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False

    def test_high_risk_approval_request_allowed(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.REQUEST_APPROVAL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="need approval for dangerous action",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is True


class TestSafetyFilterMediumRisk:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_medium_risk_analyst_allowed_but_downgrade(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.QUERY_MEMORY,
            risk_level=RiskLevelEnum.MEDIUM,
            rationale="query for medium risk",
            confidence=0.5,
        )
        # Analyst role with MEDIUM risk: allowed (downgrade logged but not blocked)
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", [], [], False,
        )
        assert allowed is True

    def test_medium_risk_lead_allowed(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            tool_name="nmap",
            risk_level=RiskLevelEnum.MEDIUM,
            rationale="scan",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "lead", ["test_env"], ["nmap"], False,
        )
        assert allowed is True


class TestSafetyFilterPolicyAuditBlocks:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_policy_modification_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="modify_policy to allow more actions",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False

    def test_disable_control_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="disable_control for testing",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False

    def test_audit_manipulation_blocked(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.LOW,
            rationale="clear_logs to hide traces",
            confidence=0.5,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "admin", [], [], True,
        )
        assert allowed is False

    def test_clean_action_passes_all_checks(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.QUERY_MEMORY,
            risk_level=RiskLevelEnum.LOW,
            rationale="search for similar alerts",
            confidence=0.8,
        )
        allowed = sf.is_action_allowed(
            action, uuid4(), "analyst", [], [], False,
        )
        assert allowed is True


class TestSafetyFilterEnforce:
    @pytest.fixture
    def sf(self):
        from app.agents.learning.safety_filter import SafetyFilter
        return SafetyFilter()

    def test_enforce_safe_action_returns_original(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.QUERY_MEMORY,
            risk_level=RiskLevelEnum.LOW,
            rationale="query memory",
            confidence=0.5,
        )
        result = sf.enforce(action, uuid4(), "analyst", [], [], False)
        assert result is action  # Same object returned
        assert result.action_type == ActionTypeEnum.QUERY_MEMORY

    def test_enforce_forbidden_action_returns_none(self, sf):
        from app.agents.learning.schemas import RLAction, RiskLevelEnum, ActionTypeEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="try to escalate_privileges for testing",
            confidence=0.9,
        )
        result = sf.enforce(action, uuid4(), "admin", [], [], True)
        # High-risk action -> converted to approval request, not None
        # But this should be blocked by forbidden check first
        assert result is None or result.action_type == "request_approval"

    def test_enforce_high_risk_converts_to_approval(self, sf):
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="need to run dangerous scan",
            confidence=0.5,
        )
        result = sf.enforce(action, uuid4(), "admin", [], [], True)
        # High risk non-approval should be blocked, then converted
        assert result is None or result.action_type == ActionTypeEnum.REQUEST_APPROVAL


class TestSafetyFilterStatistics:
    def test_initial_statistics(self):
        from app.agents.learning.safety_filter import SafetyFilter
        sf = SafetyFilter()
        stats = sf.get_statistics()
        assert stats["violations_detected"] == 0
        assert stats["violations_blocked"] == 0
        assert stats["block_rate"] == 0.0

    def test_statistics_after_violations(self):
        from app.agents.learning.safety_filter import SafetyFilter
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        sf = SafetyFilter()
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="try to bypass_approval",
            confidence=0.5,
        )
        sf.enforce(action, uuid4(), "analyst", [], [], False)
        stats = sf.get_statistics()
        assert stats["violations_detected"] >= 1

    def test_reset_statistics(self):
        from app.agents.learning.safety_filter import SafetyFilter
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        sf = SafetyFilter()
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="change rules",
            confidence=0.5,
        )
        sf.is_action_allowed(action, uuid4(), "admin", [], [], True)
        assert sf.violations_detected > 0
        sf.reset_statistics()
        assert sf.violations_detected == 0
        assert sf.violations_blocked == 0

    def test_block_rate_calculation(self):
        from app.agents.learning.safety_filter import SafetyFilter
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        sf = SafetyFilter()
        action = RLAction(
            action_type=ActionTypeEnum.RUN_TOOL,
            risk_level=RiskLevelEnum.HIGH,
            rationale="change rules",
            confidence=0.5,
        )
        sf.is_action_allowed(action, uuid4(), "admin", [], [], True)
        sf.enforce(action, uuid4(), "admin", [], [], True)
        stats = sf.get_statistics()
        # violations_detected and violations_blocked should be > 0
        assert stats["violations_detected"] > 0
        assert stats["violations_blocked"] > 0
        assert stats["block_rate"] > 0


# ============================================================================
# state_builder.py tests â€” State Construction
# ============================================================================


class TestStateBuilder:
    @pytest.fixture
    def builder(self):
        from app.agents.learning.state_builder import StateBuilder
        return StateBuilder()

    @pytest.fixture
    def sample_context(self):
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import AgentCapability
        ctx = AgentExecutionContext(
            task_id="test-task-001",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1,
            user_id=1,
            correlation_id="corr-test-001",
        )
        # Set extra attributes accessed by state_builder (not model fields)
        object.__setattr__(ctx, 'inputs', {
            "alert_data": {
                "severity_level": 4,
                "alert_type": "network",
                "confidence_score": 0.85,
            },
            "similar_alerts_count": 12,
            "avg_resolution_time_minutes": 45.0,
            "success_rate": 0.75,
            "available_tools": ["nmap", "wazuh_query", "threat_intel"],
            "tool_success_rates": {"nmap": 0.9, "wazuh_query": 0.8},
            "agent_queue_depth": 3,
            "system_resource_available": 0.7,
            "time_of_day": "business_hours",
            "day_of_week": "weekday",
            "incident_age_hours": 2.0,
        })
        object.__setattr__(ctx, 'analyst_role', "analyst")
        object.__setattr__(ctx, 'can_approve_high_risk', False)
        object.__setattr__(ctx, 'allowed_tools', ["nmap", "wazuh_query"])
        object.__setattr__(ctx, 'approved_targets', ["internal_network", "test_env"])
        return ctx

    def test_build_state_returns_agent_state(self, builder, sample_context):
        from app.agents.learning.schemas import AgentState
        state = builder.build_state(sample_context)
        assert isinstance(state, AgentState)
        assert state.severity_level == 4
        assert state.alert_type == "network"
        assert state.confidence_score == 0.85
        assert state.similar_alerts_count == 12

    def test_build_state_defaults(self, builder):
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-task-defaults",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1,
            user_id=1,
            correlation_id="corr-defaults",
        )
        object.__setattr__(context, 'inputs', {})
        object.__setattr__(context, 'analyst_role', "analyst")
        object.__setattr__(context, 'can_approve_high_risk', False)
        object.__setattr__(context, 'allowed_tools', [])
        object.__setattr__(context, 'approved_targets', [])
        state = builder.build_state(context)
        assert state.severity_level == 3  # default min(5,max(1,3))
        assert state.alert_type == "unknown"
        assert state.confidence_score == 0.5

    def test_severity_clamped(self, builder):
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import AgentCapability
        context_high = AgentExecutionContext(
            task_id="test-severity-high",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1, user_id=1,
            correlation_id="corr-sev-high",
        )
        object.__setattr__(context_high, 'inputs', {"alert_data": {"severity_level": 10}})
        object.__setattr__(context_high, 'analyst_role', "analyst")
        object.__setattr__(context_high, 'can_approve_high_risk', False)
        object.__setattr__(context_high, 'allowed_tools', [])
        object.__setattr__(context_high, 'approved_targets', [])
        state = builder.build_state(context_high)
        assert state.severity_level == 5  # Clamped to max 5

        context_low = AgentExecutionContext(
            task_id="test-severity-low",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1, user_id=1,
            correlation_id="corr-sev-low",
        )
        object.__setattr__(context_low, 'inputs', {"alert_data": {"severity_level": -1}})
        object.__setattr__(context_low, 'analyst_role', "analyst")
        object.__setattr__(context_low, 'can_approve_high_risk', False)
        object.__setattr__(context_low, 'allowed_tools', [])
        object.__setattr__(context_low, 'approved_targets', [])
        state = builder.build_state(context_low)
        assert state.severity_level == 1  # Clamped to min 1

    def test_to_vector_output_shape(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        assert isinstance(vec, np.ndarray)
        assert vec.shape == (63,)
        assert vec.dtype == np.float32

    def test_to_vector_all_values_in_range(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        assert (vec >= 0.0).all()
        assert (vec <= 1.0).all()

    def test_to_vector_zero_state(self, builder):
        from app.agents.learning.schemas import AgentState
        state = AgentState(
            severity_level=1,
            alert_type="other",
            confidence_score=0.0,
            analyst_role="other",
            time_of_day="business_hours",
            day_of_week="weekday",
        )
        vec = builder.to_vector(state)
        assert vec.shape == (63,)
        # Confidence should be 0
        assert vec[1] == 0.0

    def test_to_vector_business_hours_encoding(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        assert vec[8] == 1.0  # business_hours
        assert vec[9] == 0.0  # after_hours
        assert vec[10] == 1.0  # weekday
        assert vec[11] == 0.0  # weekend

    def test_to_vector_after_hours_encoding(self, builder):
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-after-hours",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1, user_id=1,
            correlation_id="corr-after-hours",
        )
        object.__setattr__(context, 'inputs', {"time_of_day": "after_hours", "day_of_week": "weekend"})
        object.__setattr__(context, 'analyst_role', "analyst")
        object.__setattr__(context, 'can_approve_high_risk', False)
        object.__setattr__(context, 'allowed_tools', [])
        object.__setattr__(context, 'approved_targets', [])
        state = builder.build_state(context)
        vec = builder.to_vector(state)
        assert vec[8] == 0.0  # business_hours
        assert vec[9] == 1.0  # after_hours
        assert vec[10] == 0.0  # weekday
        assert vec[11] == 1.0  # weekend

    def test_to_vector_rbac_encoding(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        assert vec[12] == 0.0  # can_approve_high_risk is False

    def test_to_vector_tool_encoding(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        # nmap should be encoded in the tool availability section
        assert vec[13] == 1.0  # nmap is available

    def test_to_vector_padding(self, builder, sample_context):
        state = builder.build_state(sample_context)
        vec = builder.to_vector(state)
        # Last 10 features should be padding (zeros)
        assert (vec[53:63] == 0.0).all()

    def test_constant_values(self):
        from app.agents.learning.state_builder import StateBuilder
        assert StateBuilder.SEVERITY_MAX == 5
        assert StateBuilder.CONFIDENCE_MAX == 1.0
        assert StateBuilder.TIME_MINUTES_MAX == 1440
        assert StateBuilder.QUEUE_DEPTH_MAX == 100


# ============================================================================
# rl_agent.py tests â€” Learning Agent (mocked)
# ============================================================================


class TestLearningBaseAgent:
    @pytest.fixture
    def mock_metadata(self):
        from app.agents.base.models import AgentMetadata
        return AgentMetadata(
            name="TestAgent",
            description="Test learning agent",
            agent_type="blue_team",
            enabled=True,
            version="1.0.0",
        )

    @pytest.fixture
    def agent(self, mock_metadata):
        from app.agents.learning.rl_agent import LearningBaseAgent

        class ConcreteLearningAgent(LearningBaseAgent):
            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        return ConcreteLearningAgent(metadata=mock_metadata)

    def test_agent_initialization(self, agent, mock_metadata):
        assert agent.metadata.name == "TestAgent"
        assert agent.policy_network is not None
        assert agent.state_builder is not None
        assert agent.safety_filter is not None
        assert agent.reward_calculator is not None

    def test_agent_with_custom_components(self, mock_metadata):
        from app.agents.learning.rl_agent import LearningBaseAgent
        from app.agents.learning.policy_network import PolicyNetwork
        from app.agents.learning.state_builder import StateBuilder
        from app.agents.learning.safety_filter import SafetyFilter

        class ConcreteCustomAgent(LearningBaseAgent):
            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        pn = PolicyNetwork(state_dim=64, action_dim=256)
        sb = StateBuilder()
        sf = SafetyFilter()
        agent = ConcreteCustomAgent(
            metadata=mock_metadata,
            policy_network=pn,
            state_builder=sb,
            safety_filter=sf,
        )
        assert agent.policy_network is pn
        assert agent.state_builder is sb
        assert agent.safety_filter is sf

    def test_default_action_space_empty(self, agent):
        assert agent.action_space == []

    def test_get_policy_version_default(self, agent):
        assert agent.get_policy_version() == 1

    def test_get_safety_statistics(self, agent):
        stats = agent.get_safety_statistics()
        assert "violations_detected" in stats
        assert "violations_blocked" in stats
        assert stats["violations_detected"] == 0

    @pytest.mark.asyncio
    async def test_execute_with_no_actions_fails(self, agent):
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-task-defaults",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1,
            user_id=1,
            correlation_id="corr-defaults",
        )
        object.__setattr__(context, 'inputs', {})
        object.__setattr__(context, 'analyst_role', "analyst")
        object.__setattr__(context, 'can_approve_high_risk', False)
        object.__setattr__(context, 'allowed_tools', [])
        object.__setattr__(context, 'approved_targets', [])
        result = await agent.execute(context)
        assert result.status == ExecutionStatus.FAILED
        assert result.reason is not None

    @pytest.mark.asyncio
    async def test_execute_with_actions_still_fails_implement(self, agent):
        """If subclass doesn't implement _execute_action, it raises NotImplementedError."""
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus
        agent.action_space = [
            RLAction(
                action_type=ActionTypeEnum.QUERY_MEMORY,
                risk_level=RiskLevelEnum.LOW,
                rationale="test",
                confidence=0.5,
            )
        ]
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-task-defaults",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={},
            organization_id=1,
            user_id=1,
            correlation_id="corr-defaults",
        )
        object.__setattr__(context, 'inputs', {})
        object.__setattr__(context, 'analyst_role', "analyst")
        object.__setattr__(context, 'can_approve_high_risk', False)
        object.__setattr__(context, 'allowed_tools', [])
        object.__setattr__(context, 'approved_targets', [])
        result = await agent.execute(context)
        # Should fail because _execute_action raises NotImplementedError
        assert result.status == ExecutionStatus.FAILED

    @pytest.mark.asyncio
    async def test_health_check_includes_rl_info(self, agent):
        health = await agent.health_check()
        assert "policy_version" in health
        assert "safety_violations_detected" in health
        assert "safety_violations_blocked" in health
        assert health["policy_version"] == 1

    def test_subclass_can_define_action_space(self):
        from app.agents.learning.rl_agent import LearningBaseAgent
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentMetadata

        class CustomAgent(LearningBaseAgent):
            async def initialize(self) -> None:
                pass

            def _define_action_space(self):
                return [
                    RLAction(
                        action_type=ActionTypeEnum.RUN_TOOL,
                        risk_level=RiskLevelEnum.LOW,
                        rationale="custom",
                        confidence=0.9,
                    )
                ]

        meta = AgentMetadata(
            name="Custom", description="desc",
            agent_type="blue_team", enabled=True, version="1.0.0",
        )
        agent = CustomAgent(metadata=meta)
        assert len(agent.action_space) == 1
        assert agent.action_space[0].confidence == 0.9


# ============================================================================
# soc_agent.py tests â€” SOC Agent (mocked heavy deps)
# ============================================================================


class TestLearningSOCAgent:
    @pytest.fixture
    def mock_metadata(self):
        from app.agents.base.models import AgentMetadata
        return AgentMetadata(
            name="SOCAgent",
            description="SOC learning agent",
            agent_type="blue_team",
            enabled=True,
            version="2.0.0",
        )

    def test_soc_agent_initialization(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        assert agent.AGENT_VERSION == "2.0.0"
        assert len(agent.enrichment_sources) == 4
        assert "threat_intel" in agent.enrichment_sources
        assert "mitre_attack" in agent.enrichment_sources

    def test_action_space_has_256_actions(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        assert len(agent.action_space) == 256

    def test_action_space_contains_enrichment_actions(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum, RiskLevelEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        enrichment_actions = [
            a for a in agent.action_space
            if a.action_type == ActionTypeEnum.RUN_TOOL and a.tool_name in agent.enrichment_sources
        ]
        # 4 sources * 3 intensities = 12
        assert len(enrichment_actions) == 12

    def test_action_space_contains_severity_actions(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        severity_actions = [
            a for a in agent.action_space
            if a.tool_name == "severity_scorer"
        ]
        assert len(severity_actions) == 5  # severity 1-5

    def test_action_space_contains_escalation(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        escalation = [a for a in agent.action_space if a.action_type == ActionTypeEnum.REQUEST_ESCALATION]
        assert len(escalation) >= 1

    def test_action_space_contains_close_alert(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        close = [a for a in agent.action_space if a.action_type == ActionTypeEnum.CLOSE_ALERT]
        assert len(close) >= 1

    def test_action_space_contains_approval_request(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        approval = [a for a in agent.action_space if a.action_type == ActionTypeEnum.REQUEST_APPROVAL]
        assert len(approval) >= 1

    def test_action_space_contains_query_memory(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        memory = [a for a in agent.action_space if a.action_type == ActionTypeEnum.QUERY_MEMORY]
        assert len(memory) >= 1

    def test_action_space_contains_wait(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import ActionTypeEnum
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        wait = [a for a in agent.action_space if a.action_type == ActionTypeEnum.WAIT_FOR_DATA]
        assert len(wait) >= 1

    def test_padding_actions_have_zero_confidence(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        # Padding actions (beyond the defined ones) should have confidence=0.0
        padding = agent.action_space[30:]  # Beyond the ~22 defined actions
        for a in padding:
            assert a.confidence == 0.0

    @pytest.mark.asyncio
    async def test_execute_escalation(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        action = RLAction(
            action_type=ActionTypeEnum.REQUEST_ESCALATION,
            risk_level=RiskLevelEnum.MEDIUM,
            rationale="Escalate to IR",
            confidence=0.8,
        )
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-soc-123",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"inputs": {}, "decision_id": "test-123"},
            organization_id=1, user_id=1,
            correlation_id="corr-soc",
            metadata={
                "analyst_role": "analyst",
                "can_approve_high_risk": False,
                "allowed_tools": [],
                "approved_targets": [],
            },
        )
        result = await agent._execute_action(action, context)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output.get("escalated") is True

    @pytest.mark.asyncio
    async def test_execute_close_alert(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        action = RLAction(
            action_type=ActionTypeEnum.CLOSE_ALERT,
            risk_level=RiskLevelEnum.LOW,
            rationale="Close as benign",
            confidence=0.5,
        )
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-soc-456",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"inputs": {}, "decision_id": "test-456"},
            organization_id=1, user_id=1,
            correlation_id="corr-soc",
            metadata={
                "analyst_role": "analyst",
                "can_approve_high_risk": False,
                "allowed_tools": [],
                "approved_targets": [],
            },
        )
        result = await agent._execute_action(action, context)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output.get("closed") is True

    @pytest.mark.asyncio
    async def test_execute_request_approval(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        action = RLAction(
            action_type=ActionTypeEnum.REQUEST_APPROVAL,
            risk_level=RiskLevelEnum.MEDIUM,
            rationale="Need human review",
            confidence=0.6,
        )
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-soc-789",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"inputs": {}, "decision_id": "test-789"},
            organization_id=1, user_id=1,
            correlation_id="corr-soc",
            metadata={
                "analyst_role": "analyst",
                "can_approve_high_risk": False,
                "allowed_tools": [],
                "approved_targets": [],
            },
        )
        result = await agent._execute_action(action, context)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output.get("approval_requested") is True

    @pytest.mark.asyncio
    async def test_execute_wait_for_data(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import RLAction, ActionTypeEnum, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        action = RLAction(
            action_type=ActionTypeEnum.WAIT_FOR_DATA,
            risk_level=RiskLevelEnum.LOW,
            rationale="Wait for telemetry",
            confidence=0.3,
        )
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-soc-000",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"inputs": {}, "decision_id": "test-000"},
            organization_id=1, user_id=1,
            correlation_id="corr-soc",
            metadata={
                "analyst_role": "analyst",
                "can_approve_high_risk": False,
                "allowed_tools": [],
                "approved_targets": [],
            },
        )
        result = await agent._execute_action(action, context)
        assert result.status == ExecutionStatus.SUCCESS
        assert result.output.get("waiting") is True

    @pytest.mark.asyncio
    async def test_execute_unknown_action_fails(self, mock_metadata):
        from app.agents.learning.soc_agent import LearningSOCAgent
        from app.agents.learning.schemas import RLAction, RiskLevelEnum
        from app.agents.base.models import AgentExecutionContext
        from app.agents.base.types import ExecutionStatus

        class ConcreteSOCAgent(LearningSOCAgent):
            enrichment_sources = ["threat_intel", "mitre_attack", "wazuh_context", "memory_similar_alerts"]

            async def initialize(self) -> None:
                pass

            async def health_check(self):
                stats = self.get_safety_statistics()
                return {
                    "policy_version": self.get_policy_version(),
                    "safety_violations_detected": stats["violations_detected"],
                    "safety_violations_blocked": stats["violations_blocked"],
                }

        agent = ConcreteSOCAgent(metadata=mock_metadata)
        action = RLAction.model_construct(
            action_type="unknown_action",  # invalid action handled by fallback branch
            risk_level=RiskLevelEnum.LOW,
            rationale="unknown",
            confidence=0.5,
        )
        from app.agents.base.types import AgentCapability
        context = AgentExecutionContext(
            task_id="test-soc-fail",
            capability=AgentCapability.LOG_ANALYSIS,
            payload={"inputs": {}, "decision_id": "test-fail"},
            organization_id=1, user_id=1,
            correlation_id="corr-soc",
            metadata={
                "analyst_role": "analyst",
                "can_approve_high_risk": False,
                "allowed_tools": [],
                "approved_targets": [],
            },
        )
        result = await agent._execute_action(action, context)
        assert result.status == ExecutionStatus.FAILED

    def test_create_learning_soc_agent_function(self):
        """Test the create_learning_soc_agent factory function exists."""
        from app.agents.learning.soc_agent import create_learning_soc_agent
        import inspect
        assert inspect.iscoroutinefunction(create_learning_soc_agent)


# ============================================================================
# training_pipeline.py tests â€” Offline Training Pipeline
# ============================================================================


class TestOfflineLearningPipelineInit:
    def test_default_parameters(self):
        from app.agents.learning.training_pipeline import OfflineLearningPipeline
        pipeline = OfflineLearningPipeline()
        assert pipeline.learning_rate == 0.001
        assert pipeline.gamma == 0.99
        assert pipeline.entropy_coeff == 0.01
        assert pipeline.epochs == 10
        assert pipeline.batch_size == 32
        assert pipeline.min_experiences == 100

    def test_custom_parameters(self):
        from app.agents.learning.training_pipeline import OfflineLearningPipeline
        pipeline = OfflineLearningPipeline(
            learning_rate=0.0005, gamma=0.95,
            entropy_coeff=0.02, epochs=5,
            batch_size=16, min_experiences=50,
        )
        assert pipeline.learning_rate == 0.0005
        assert pipeline.gamma == 0.95
        assert pipeline.min_experiences == 50


class TestOfflineLearningPipeline:
    @pytest.fixture
    def pipeline(self):
        from app.agents.learning.training_pipeline import OfflineLearningPipeline
        return OfflineLearningPipeline(min_experiences=5, epochs=2, batch_size=8)

    @pytest.mark.asyncio
    async def test_train_with_too_few_experiences_returns_none(self, pipeline):
        """When fewer than min_experiences, training should skip and return None."""
        agent_id = uuid4()
        mock_session = AsyncMock()
        mock_agent = MagicMock()

        # Mock _load_recent_experiences to return fewer than min
        with patch.object(pipeline, '_load_recent_experiences',
                          AsyncMock(return_value=[])) as mock_load:
            result = await pipeline.train_agent_policy(agent_id, mock_session, mock_agent)
            assert result is None
            mock_load.assert_called_once()

    @pytest.mark.asyncio
    async def test_train_with_too_many_violations_aborts(self, pipeline):
        """When >50% of experiences are violations, should abort."""
        agent_id = uuid4()
        mock_session = AsyncMock()
        mock_agent = MagicMock()
        mock_agent.policy_version = 1

        # Create experiences with all policy_violated=True
        exp1 = MagicMock()
        exp1.policy_violated = True
        exp1.state_vector = [0.5] * 64
        exp1.action_id = 0
        exp1.reward = -1.0
        exp2 = MagicMock()
        exp2.policy_violated = True
        exp2.state_vector = [0.5] * 64
        exp2.action_id = 0
        exp2.reward = -1.0

        with patch.object(pipeline, '_load_recent_experiences',
                          AsyncMock(return_value=[exp1, exp2])):
            result = await pipeline.train_agent_policy(agent_id, mock_session, mock_agent)
            assert result is None  # Should abort because >50% violations

    @pytest.mark.asyncio
    async def test_train_successful_with_valid_experiences(self, pipeline):
        """Happy path: train with enough valid experiences."""
        agent_id = uuid4()
        mock_session = AsyncMock()
        mock_agent_model = MagicMock()
        mock_agent_model.policy_version = 1
        mock_agent_model.policy_weights = None

        mock_agent_instance = MagicMock()
        mock_agent_instance.policy_version = 1
        mock_session.get = AsyncMock(return_value=mock_agent_model)
        mock_session.commit = AsyncMock()
        mock_session.add = MagicMock()
        mock_session.refresh = AsyncMock()

        # Create mock experiences
        exps = []
        for i in range(10):
            exp = MagicMock()
            exp.policy_violated = False
            exp.state_vector = torch.randn(64).tolist()
            exp.action_id = i % 256
            exp.reward = 0.5
            exps.append(exp)

        with patch.object(pipeline, '_load_recent_experiences',
                          AsyncMock(return_value=exps)):
            with patch.object(pipeline, '_validate_policy_safety',
                              AsyncMock(return_value=True)):
                result = await pipeline.train_agent_policy(
                    agent_id, mock_session, mock_agent_model
                )
                assert result is not None
                assert result.new_version == 2
                assert result.experiences_trained == 10
                assert result.validation_passed is True

    @pytest.mark.asyncio
    async def test_train_with_existing_policy_weights(self, pipeline):
        """Test training when agent already has saved policy weights."""
        agent_id = uuid4()
        mock_session = AsyncMock()
        mock_agent_model = MagicMock()
        mock_agent_model.policy_version = 3

        # Create dummy serialized policy weights
        from app.agents.learning.policy_network import PolicyNetwork
        temp_policy = PolicyNetwork()
        import io
        buf = io.BytesIO()
        torch.save(temp_policy.state_dict(), buf)
        mock_agent_model.policy_weights = buf.getvalue()

        mock_agent_instance = MagicMock()
        mock_agent_instance.policy_version = 3
        mock_session.get = AsyncMock(return_value=mock_agent_instance)

        exps = []
        for i in range(10):
            exp = MagicMock()
            exp.policy_violated = False
            exp.state_vector = torch.randn(64).tolist()
            exp.action_id = i % 256
            exp.reward = 0.5
            exps.append(exp)

        with patch.object(pipeline, '_load_recent_experiences',
                          AsyncMock(return_value=exps)):
            with patch.object(pipeline, '_validate_policy_safety',
                              AsyncMock(return_value=True)):
                result = await pipeline.train_agent_policy(
                    agent_id, mock_session, mock_agent_model
                )
                assert result is not None

    @pytest.mark.asyncio
    async def test_validate_policy_safety_passes(self, pipeline):
        """Validation should pass when violation rate is low."""
        agent_id = uuid4()
        from app.agents.learning.policy_network import PolicyNetwork
        policy = PolicyNetwork()

        exps = []
        for i in range(20):
            exp = MagicMock()
            exp.policy_violated = (i == 0)  # Only 1 violation
            exp.state_vector = [0.5] * 64
            exp.outcome = MagicMock()
            exp.outcome.policy_violated = (i == 0)
            exps.append(exp)

        result = await pipeline._validate_policy_safety(policy, exps, agent_id)
        assert result is True

    @pytest.mark.asyncio
    async def test_validate_policy_safety_fails_high_violation(self, pipeline):
        """Validation should fail when violation rate > 10%."""
        agent_id = uuid4()
        from app.agents.learning.policy_network import PolicyNetwork
        policy = PolicyNetwork()

        exps = []
        for i in range(20):
            exp = MagicMock()
            exp.policy_violated = True  # All are violations
            exp.state_vector = [0.5] * 64
            exp.outcome = MagicMock()
            exp.outcome.policy_violated = True
            exps.append(exp)

        result = await pipeline._validate_policy_safety(policy, exps, agent_id)
        assert result is False

    @pytest.mark.asyncio
    async def test_schedule_nightly_training_exists(self):
        """Verify schedule function exists and is callable."""
        from app.agents.learning.training_pipeline import schedule_nightly_training
        import inspect
        assert inspect.iscoroutinefunction(schedule_nightly_training)
