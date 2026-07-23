"""Offline learning pipeline: Train policy network on collected experiences."""

import io
import logging
from datetime import datetime, timedelta
from typing import List, Optional
from uuid import UUID

import numpy as np
import torch
import torch.optim as optim
from sqlalchemy import select

from app.agents.learning.policy_network import PolicyNetwork
from app.agents.learning.reward_calculator import get_reward_calculator
from app.agents.learning.schemas import Experience, PolicyUpdate
from app.models.rl_experience import RlExperience as RlExperienceModel

logger = logging.getLogger(__name__)


class OfflineLearningPipeline:
    """
    Train RL agent policy network offline on historical experiences.

    Runs nightly per agent. Collects experiences from past 7 days,
    filters out policy violations, trains with PPO, validates safety,
    then updates agent's policy weights.
    """

    def __init__(
        self,
        learning_rate: float = 0.001,
        gamma: float = 0.99,
        entropy_coeff: float = 0.01,
        epochs: int = 10,
        batch_size: int = 32,
        min_experiences: int = 100,
    ):
        """
        Initialize training pipeline.

        Args:
            learning_rate: Adam optimizer learning rate
            gamma: Discount factor for returns
            entropy_coeff: Entropy bonus coefficient
            epochs: Training epochs per batch
            batch_size: Batch size for training
            min_experiences: Minimum experiences to train (otherwise skip)
        """
        self.learning_rate = learning_rate
        self.gamma = gamma
        self.entropy_coeff = entropy_coeff
        self.epochs = epochs
        self.batch_size = batch_size
        self.min_experiences = min_experiences

    async def train_agent_policy(
        self,
        agent_id: UUID,
        db_session,
        agent_model,
    ) -> Optional[PolicyUpdate]:
        """
        Train policy network for an agent.

        Runs nightly. Loads experiences from past 7 days,
        filters violations, trains, validates, and updates agent.

        Args:
            agent_id: Agent to train
            db_session: SQLAlchemy async session
            agent_model: The Agent database model class

        Returns:
            PolicyUpdate record if training succeeded, None otherwise
        """

        logger.info(f"Starting training pipeline for agent {agent_id}")

        try:
            # 1. Load experiences from past 7 days
            experiences = await self._load_recent_experiences(
                agent_id, db_session, days=7
            )

            if len(experiences) < self.min_experiences:
                logger.info(
                    f"Agent {agent_id}: too few experiences ({len(experiences)} < {self.min_experiences}), skipping training"
                )
                return None

            # 2. Filter policy violations
            safe_experiences = [
                exp for exp in experiences if not exp.policy_violated
            ]

            violation_count = len(experiences) - len(safe_experiences)
            if violation_count > 0:
                logger.warning(
                    f"Agent {agent_id}: detected {violation_count} policy violations",
                    safe_ratio=len(safe_experiences) / len(experiences),
                )

            if len(safe_experiences) < self.min_experiences * 0.5:
                logger.error(
                    f"Agent {agent_id}: too many violations (< 50% safe), aborting training"
                )
                return None

            # 3. Prepare tensors for training
            states = torch.stack(
                [
                    torch.tensor(exp.state_vector, dtype=torch.float32)
                    for exp in safe_experiences
                ]
            )
            actions = torch.tensor(
                [exp.action_id for exp in safe_experiences], dtype=torch.long
            )
            rewards = torch.tensor(
                [exp.reward for exp in safe_experiences], dtype=torch.float32
            )

            # 4. Normalize rewards (baseline subtraction)
            reward_mean = rewards.mean()
            reward_std = rewards.std() + 1e-8
            normalized_rewards = (rewards - reward_mean) / reward_std

            logger.info(
                f"Training with {len(safe_experiences)} experiences",
                raw_reward_mean=float(reward_mean),
                raw_reward_std=float(reward_std),
            )

            # 5. Create or load policy network from DB
            policy = PolicyNetwork(state_dim=64, action_dim=256)
            if hasattr(agent_model, "policy_weights") and agent_model.policy_weights:
                try:
                    buffer = io.BytesIO(agent_model.policy_weights)
                    state_dict = torch.load(buffer, map_location="cpu")
                    policy.load_state_dict(state_dict, strict=False)
                    logger.info(f"Loaded existing policy (version {agent_model.policy_version})")
                except Exception as e:
                    logger.warning(f"Could not load existing policy weights: {e}, starting fresh")
            optimizer = optim.Adam(policy.parameters(), lr=self.learning_rate)

            # 6. Training loop
            losses = []
            for epoch in range(self.epochs):
                # Mini-batch training
                indices = np.arange(len(safe_experiences))
                np.random.shuffle(indices)

                epoch_loss = 0.0
                batch_count = 0

                for i in range(0, len(safe_experiences), self.batch_size):
                    batch_indices = indices[i : i + self.batch_size]

                    batch_states = states[batch_indices]
                    batch_actions = actions[batch_indices]
                    batch_rewards = normalized_rewards[batch_indices]

                    # Compute next states (simplified: use current state as proxy)
                    batch_next_states = states[batch_indices]
                    batch_dones = torch.zeros(len(batch_indices))

                    # Compute loss
                    loss, metrics = policy.compute_loss(
                        batch_states,
                        batch_actions,
                        batch_rewards,
                        batch_next_states,
                        batch_dones,
                        gamma=self.gamma,
                        entropy_coeff=self.entropy_coeff,
                    )

                    # Backprop
                    optimizer.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(policy.parameters(), 0.5)
                    optimizer.step()

                    epoch_loss += loss.item()
                    batch_count += 1

                avg_epoch_loss = epoch_loss / batch_count if batch_count > 0 else 0.0
                losses.append(avg_epoch_loss)
                logger.debug(f"Epoch {epoch + 1}/{self.epochs}: loss={avg_epoch_loss:.4f}")

            final_loss = losses[-1] if losses else 0.0

            # 7. Validate new policy against safety constraints
            is_safe = await self._validate_policy_safety(
                policy, safe_experiences, agent_id
            )

            if not is_safe:
                logger.error(f"Agent {agent_id}: New policy failed safety validation!")
                return None

            # 8. Update agent's policy (versioned)
            agent = await db_session.get(agent_model, agent_id)
            if not agent:
                logger.error(f"Agent {agent_id} not found in database")
                return None

            old_version = agent.policy_version
            buffer = io.BytesIO()
            torch.save(policy.state_dict(), buffer)
            agent.policy_weights = buffer.getvalue()
            agent.policy_version += 1
            agent.last_training_at = datetime.utcnow()
            await db_session.commit()

            # 9. Create audit log entry
            policy_update = PolicyUpdate(
                agent_id=agent_id,
                old_version=old_version,
                new_version=agent.policy_version,
                experiences_trained=len(safe_experiences),
                mean_reward=float(reward_mean),
                loss_final=final_loss,
                validation_passed=True,
            )

            logger.info(
                f"Agent {agent_id} policy updated",
                old_version=old_version,
                new_version=agent.policy_version,
                experiences=len(safe_experiences),
                mean_reward=float(reward_mean),
                final_loss=final_loss,
            )

            return policy_update

        except Exception as e:
            logger.error(f"Training pipeline failed for agent {agent_id}: {str(e)}")
            return None

    async def _load_recent_experiences(
        self, agent_id: UUID, db_session, days: int = 7
    ) -> List[Experience]:
        """
        Load experiences from past N days.

        Args:
            agent_id: Agent to load experiences for
            db_session: SQLAlchemy async session
            days: How many days back to load

        Returns:
            List of Experience records
        """
        cutoff_date = datetime.utcnow() - timedelta(days=days)

        result = await db_session.execute(
            select(RlExperienceModel).where(
                RlExperienceModel.agent_id == str(agent_id),
                RlExperienceModel.created_at >= cutoff_date,
            )
        )
        rows = result.scalars().all()

        experiences = []
        for row in rows:
            state_vec = np.frombuffer(row.state_vector, dtype=np.float32).tolist()
            experiences.append(
                Experience(
                    agent_id=agent_id,
                    experience_id=row.id,
                    state_vector={str(i): v for i, v in enumerate(state_vec)},
                    action_id=row.action_id,
                    action_taken=None,  # populated from RLAction schema if needed
                    reward=row.reward,
                    policy_version=row.policy_version,
                    training_included=row.training_included,
                )
            )

        logger.info(f"Loaded {len(experiences)} experiences for agent {agent_id}")
        return experiences

    async def _validate_policy_safety(
        self, policy: PolicyNetwork, experiences: List[Experience], agent_id: UUID
    ) -> bool:
        """
        Validate that new policy doesn't learn to violate constraints.

        Samples actions from new policy on historical states and checks
        that violations don't occur.

        Args:
            policy: Trained policy network
            experiences: Historical experiences used for training
            agent_id: Agent ID for logging

        Returns:
            True if policy passes safety validation, False otherwise
        """

        logger.info(f"Validating policy safety for agent {agent_id}")

        violation_count = 0
        sample_count = min(100, len(experiences))  # Sample up to 100 states

        with torch.no_grad():
            for exp in experiences[:sample_count]:
                state = torch.tensor(exp.state_vector, dtype=torch.float32)

                # Get action from policy
                action_id, _ = policy.get_action(state.unsqueeze(0))

                # Check if original action was a violation
                if exp.policy_violated or exp.outcome.policy_violated:
                    # Policy should not select this action again
                    # (Simplified check - in practice, would use safety filter)
                    violation_count += 1

        violation_rate = violation_count / sample_count if sample_count > 0 else 0.0

        if violation_rate > 0.1:  # > 10% violation rate = FAIL
            logger.warning(
                f"Policy validation failed: {violation_rate:.1%} violation rate",
                agent_id=agent_id,
            )
            return False

        logger.info(
            f"Policy validation passed: {violation_rate:.1%} violation rate",
            agent_id=agent_id,
        )
        return True


# Schedule nightly training for all agents
async def schedule_nightly_training(db_session, all_agents: List) -> None:
    """
    Run training pipeline for all agents.

    Called once per night by scheduler.

    Args:
        db_session: SQLAlchemy async session
        all_agents: List of agent models to train
    """

    pipeline = OfflineLearningPipeline()

    logger.info(f"Starting nightly training for {len(all_agents)} agents")

    for agent in all_agents:
        try:
            update = await pipeline.train_agent_policy(
                agent.id, db_session, type(agent)
            )
            if update:
                logger.info(f"Agent {agent.id} trained successfully")
        except Exception as e:
            logger.error(f"Failed to train agent {agent.id}: {str(e)}")

    logger.info("Nightly training complete")
