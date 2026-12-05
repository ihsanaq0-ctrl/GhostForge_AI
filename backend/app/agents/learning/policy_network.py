"""Policy network for RL agent decision-making."""

import torch
import torch.nn as nn
import torch.nn.functional as F
from typing import Tuple


class PolicyNetwork(nn.Module):
    """
    Actor-Critic network for policy gradient learning.

    Outputs:
    - Policy head: Action logits (unscaled probabilities)
    - Value head: State value estimate (for advantage calculation)
    """

    def __init__(self, state_dim: int = 64, action_dim: int = 256, hidden_dim: int = 128):
        """
        Initialize policy network.

        Args:
            state_dim: Input state vector dimension (default 64)
            action_dim: Number of possible actions (default 256)
            hidden_dim: Hidden layer dimension (default 128)
        """
        super().__init__()

        # Shared feature extraction
        self.fc1 = nn.Linear(state_dim, hidden_dim)
        self.fc2 = nn.Linear(hidden_dim, hidden_dim)
        self.fc3 = nn.Linear(hidden_dim, 64)

        # Policy head (outputs action logits)
        self.policy_head = nn.Linear(64, action_dim)

        # Value head (outputs scalar state value)
        self.value_head = nn.Linear(64, 1)

        # Initialize weights
        for layer in [self.fc1, self.fc2, self.fc3, self.policy_head, self.value_head]:
            nn.init.orthogonal_(layer.weight, gain=torch.nn.init.calculate_gain("relu"))
            nn.init.constant_(layer.bias, 0.0)

    def forward(self, state: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        """
        Forward pass.

        Args:
            state: State vector (batch_size, state_dim)

        Returns:
            Tuple of (action_logits, value)
            - action_logits: (batch_size, action_dim) - unnormalized probabilities
            - value: (batch_size, 1) - state value estimate
        """
        # Feature extraction with ReLU activations
        x = F.relu(self.fc1(state))
        x = F.relu(self.fc2(x))
        x = F.relu(self.fc3(x))

        # Policy and value outputs
        action_logits = self.policy_head(x)
        value = self.value_head(x)

        return action_logits, value

    def get_action_distribution(self, state: torch.Tensor) -> torch.Tensor:
        """
        Get softmax action probability distribution.

        Args:
            state: State vector

        Returns:
            Action probabilities (softmax normalized)
        """
        logits, _ = self.forward(state)
        return F.softmax(logits, dim=-1)

    def get_action(self, state: torch.Tensor) -> Tuple[int, float]:
        """
        Sample action from policy.

        Args:
            state: Single state vector (1, state_dim)

        Returns:
            Tuple of (action_id, log_probability)
        """
        with torch.no_grad():
            probs = self.get_action_distribution(state)
            dist = torch.distributions.Categorical(probs)
            action = dist.sample()
            log_prob = dist.log_prob(action)

        return action.item(), log_prob.item()

    def compute_loss(
        self,
        states: torch.Tensor,
        actions: torch.Tensor,
        rewards: torch.Tensor,
        next_states: torch.Tensor,
        dones: torch.Tensor,
        gamma: float = 0.99,
        entropy_coeff: float = 0.01,
    ) -> Tuple[torch.Tensor, dict]:
        """
        Compute PPO-style loss with value function baseline.

        Args:
            states: Batch of states (batch_size, state_dim)
            actions: Batch of actions taken (batch_size,)
            rewards: Batch of rewards received (batch_size,)
            next_states: Batch of next states (batch_size, state_dim)
            dones: Batch of done flags (batch_size,)
            gamma: Discount factor
            entropy_coeff: Entropy bonus coefficient

        Returns:
            Tuple of (total_loss, metrics_dict)
        """
        # Forward pass
        logits, values = self.forward(states)
        log_probs = F.log_softmax(logits, dim=-1)
        action_log_probs = log_probs.gather(1, actions.unsqueeze(1)).squeeze(1)

        # Compute value targets
        with torch.no_grad():
            next_logits, next_values = self.forward(next_states)
            value_targets = rewards + gamma * next_values.squeeze(-1) * (1 - dones)

        # Compute advantages (guard single-sample variance NaN)
        advantages = value_targets - values.squeeze(-1)
        if advantages.numel() > 1:
            advantages = (advantages - advantages.mean()) / (advantages.std(unbiased=False) + 1e-8)
        else:
            advantages = advantages - advantages.mean()

        # Policy loss (gradient ascent on expected return)
        policy_loss = -(action_log_probs * advantages).mean()

        # Value loss (MSE between predicted and target values)
        value_loss = F.smooth_l1_loss(values.squeeze(-1), value_targets)

        # Entropy bonus (encourage exploration)
        entropy = -(log_probs * F.softmax(logits, dim=-1)).sum(dim=-1).mean()

        # Total loss
        total_loss = policy_loss + 0.5 * value_loss - entropy_coeff * entropy

        metrics = {
            "policy_loss": policy_loss.item(),
            "value_loss": value_loss.item(),
            "entropy": entropy.item(),
            "mean_advantage": advantages.mean().item(),
        }

        return total_loss, metrics

    def save(self, path: str) -> None:
        """Save model weights to file."""
        torch.save(self.state_dict(), path)

    def load(self, path: str) -> None:
        """Load model weights from file."""
        self.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
