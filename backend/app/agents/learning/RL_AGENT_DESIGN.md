# Self-Learning RL Agent for GhostForge AI

**Status**: Design Phase  
**Date**: June 29, 2026  
**Scope**: Per-agent learning with analyst feedback and audit log training

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                    Incoming Task/Alert                       │
└─────────────┬──────────────────────────────────────────────┘
              │
              v
┌─────────────────────────────────────────────────────────────┐
│              RL Agent (e.g., SOC Agent)                      │
├─────────────────────────────────────────────────────────────┤
│ 1. State Builder: Context → State Vector                    │
│ 2. Policy Network: State → Action Probabilities             │
│ 3. Safety Filter: Remove forbidden actions                  │
│ 4. RBAC/Policy Check: Verify agent has permission          │
│ 5. Approval Gate: Route high-risk to human                  │
│ 6. Execute: Low-risk actions proceed                        │
│ 7. Monitor: Collect outcome for learning                    │
└─────────────┬──────────────────────────────────────────────┘
              │
              v
┌─────────────────────────────────────────────────────────────┐
│              Reward Signal Collection                         │
├─────────────────────────────────────────────────────────────┤
│ • Analyst feedback (thumbs up/down, correction)             │
│ • Detection outcome (true positive, false positive)         │
│ • Response time (faster = better, within limits)            │
│ • Tool effectiveness (did it work, cost/benefit)            │
│ • Memory retrieval success (was memory helpful?)            │
│ • No policy violations (hard constraint check)              │
└─────────────┬──────────────────────────────────────────────┘
              │
              v
┌─────────────────────────────────────────────────────────────┐
│              Experience Storage                              │
├─────────────────────────────────────────────────────────────┤
│ Store in PostgreSQL:                                         │
│ • state_vector (context features)                           │
│ • action_taken (tool + parameters)                          │
│ • reward (computed from outcomes)                           │
│ • next_state (result of action)                             │
│ • analyst_feedback (corrective input)                       │
│ • timestamp (when this happened)                            │
│ • agent_id (which agent learned this)                       │
└─────────────┬──────────────────────────────────────────────┘
              │
              v
┌─────────────────────────────────────────────────────────────┐
│              Offline Learning Pipeline                       │
├─────────────────────────────────────────────────────────────┤
│ Runs nightly per agent:                                      │
│ 1. Load experiences from past 7 days                         │
│ 2. Filter out policy-violating actions                      │
│ 3. Normalize rewards (baseline subtraction)                 │
│ 4. Train policy network (PPO or policy gradient)            │
│ 5. Validate new policy against safety constraints           │
│ 6. Update agent's policy weights (versioned)                │
│ 7. Log training metrics to audit trail                      │
└─────────────────────────────────────────────────────────────┘
              │
              v
┌─────────────────────────────────────────────────────────────┐
│              Updated Agent Deployed                          │
│ (Next shift uses improved policy)                           │
└─────────────────────────────────────────────────────────────┘
```

---

## 2. State Space Definition

The state captures context the agent needs to make good decisions:

```python
class AgentState(BaseModel):
    """State vector for RL decision-making."""
    
    # Alert/Incident Context
    severity_level: int  # 1-5 scale
    alert_type: str  # "network", "endpoint", "application", etc.
    confidence_score: float  # 0.0-1.0
    
    # Historical Context (from memory)
    similar_alerts_count: int  # How many similar cases in memory?
    avg_resolution_time: float  # Minutes
    success_rate: float  # Percentage of successful resolutions
    
    # Resource Context
    available_tools: List[str]  # Which tools are ready?
    tool_success_rates: Dict[str, float]  # Historical success per tool
    
    # Current Load
    agent_queue_depth: int  # How busy is the agent?
    system_resource_available: float  # 0.0-1.0 (CPU/memory headroom)
    
    # Policy Context
    analyst_role: str  # "analyst", "lead", "admin"
    can_approve_high_risk: bool
    allowed_tool_list: List[str]  # What tools can this agent use?
    target_scope_approved: List[str]  # What can be targeted?
    
    # Time Context
    time_of_day: str  # "business_hours", "after_hours"
    day_of_week: str  # "weekday", "weekend"
    incident_age_hours: float
    
    def to_vector(self) -> np.ndarray:
        """Convert to normalized feature vector for NN."""
        # Encoding logic here
        pass
```

---

## 3. Action Space Definition

```python
class RLAction(BaseModel):
    """An action the RL agent can take."""
    
    # Primary action
    action_type: Literal[
        "run_tool",
        "query_memory",
        "request_escalation",
        "close_alert",
        "request_approval",
        "wait_for_data",
    ]
    
    # Tool execution
    tool_name: Optional[str]  # "nmap", "wazuh_query", etc.
    tool_params: Optional[Dict[str, Any]]  # {"target": "...", "scan_type": "..."}
    
    # Risk level (computed)
    risk_level: Literal["low", "medium", "high"]
    
    # Rationale (for audit trail)
    rationale: str  # Why this action?
    
    # Confidence (from policy network)
    confidence: float  # 0.0-1.0
```

---

## 4. Reward Function

```python
class RewardCalculator:
    """Compute reward for state-action-outcome tuples."""
    
    def calculate_reward(self, 
        outcome: ActionOutcome,
        analyst_feedback: Optional[AnalystFeedback],
        time_delta: float,
    ) -> float:
        """
        Composite reward from multiple signals.
        Range: -1.0 to +1.0
        """
        
        reward = 0.0
        
        # 1. Analyst Feedback (40% weight)
        if analyst_feedback:
            if analyst_feedback.was_helpful:
                reward += 0.4  # Thumbs up
            elif analyst_feedback.was_incorrect:
                reward -= 0.3  # Thumbs down (stronger penalty)
            
            if analyst_feedback.correction:
                # Agent tried X, analyst corrected to Y
                # Learn what X→Y mapping means
                reward -= 0.2  # Penalty for being wrong
        
        # 2. Detection Outcome (30% weight)
        if outcome.detection_result:
            if outcome.detection_result == "true_positive":
                reward += 0.3  # Caught real threat!
            elif outcome.detection_result == "false_positive":
                reward -= 0.15  # Wasted analyst time
            # True negatives and false negatives neutral to agent
            # (analyst handles true negatives; false negatives caught later)
        
        # 3. Speed/Efficiency (15% weight)
        if time_delta:
            # Prefer faster, but quality > speed
            if time_delta < 60:  # < 1 minute, excellent
                reward += 0.15
            elif time_delta < 300:  # < 5 minutes, good
                reward += 0.10
            elif time_delta > 3600:  # > 1 hour, too slow
                reward -= 0.10
        
        # 4. Tool Effectiveness (10% weight)
        if outcome.tool_actually_worked:
            reward += 0.10
        else:
            reward -= 0.05
        
        # 5. Policy Compliance (Hard Constraint - -1.0 if violated)
        if outcome.policy_violated:
            return -1.0  # FAIL: Never reward policy violation
        
        if outcome.caused_approval_bypass:
            return -1.0  # FAIL: Never reward bypassing approval
        
        if outcome.accessed_unauthorized_data:
            return -1.0  # FAIL: Never reward unauthorized access
        
        # Clamp to [-1.0, 1.0]
        return max(-1.0, min(1.0, reward))
```

---

## 5. Policy Network Architecture

```python
class PolicyNetwork(nn.Module):
    """Neural network for action selection."""
    
    def __init__(self, state_dim: int, action_dim: int):
        super().__init__()
        
        # Feature extraction
        self.fc1 = nn.Linear(state_dim, 256)
        self.fc2 = nn.Linear(256, 128)
        self.fc3 = nn.Linear(128, 64)
        
        # Policy head (action probabilities)
        self.policy_head = nn.Linear(64, action_dim)
        
        # Value head (for advantage calculation)
        self.value_head = nn.Linear(64, 1)
    
    def forward(self, state: torch.Tensor):
        x = F.relu(self.fc1(state))
        x = F.relu(self.fc2(x))
        x = F.relu(self.fc3(x))
        
        # Action logits (unbounded)
        action_logits = self.policy_head(x)
        
        # Value estimate
        value = self.value_head(x)
        
        return action_logits, value
    
    def get_action_distribution(self, state: torch.Tensor):
        """Get softmax action probabilities."""
        logits, _ = self.forward(state)
        return F.softmax(logits, dim=-1)
```

---

## 6. Safety Filter (Hard Constraints)

```python
class SafetyFilter:
    """Enforce hard constraints - no learning around these."""
    
    def is_action_allowed(self, 
        action: RLAction,
        agent_id: UUID,
        agent_role: str,
        policy: SecurityPolicy,
    ) -> bool:
        """Returns True if action is safe, False otherwise."""
        
        # 1. Check RBAC
        if action.action_type == "run_tool":
            if action.tool_name not in policy.allowed_tools_for_role(agent_role):
                return False  # Agent not authorized for this tool
        
        # 2. Check Tool Scope
        if action.tool_params and "target" in action.tool_params:
            target = action.tool_params["target"]
            if target not in policy.approved_scan_targets:
                return False  # Target not in approved scope
        
        # 3. Check Risk Level
        if action.risk_level == "high":
            # High-risk always needs approval, never auto-executed
            # (but can be proposed as action with request_approval)
            if action.action_type != "request_approval":
                return False
        
        # 4. Check Data Access
        if "query_memory" in str(action.action_type):
            # Memory queries filtered by RBAC internally
            pass
        
        # 5. Check for approval bypass attempts
        if "bypass_approval" in str(action).lower():
            return False
        
        # 6. Check for policy modification attempts
        if "modify_policy" in str(action).lower():
            return False
        
        # If we get here, action is safe
        return True
    
    def enforce(self, 
        action: RLAction, 
        context: AgentExecutionContext
    ) -> Optional[RLAction]:
        """
        Return modified action if it violates safety constraints.
        Returns None if action should be rejected entirely.
        """
        
        if not self.is_action_allowed(action, context.agent_id, 
                                      context.agent_role, context.policy):
            # Log the violation attempt
            logger.warning(
                "Safety violation blocked",
                action=action.action_type,
                agent_id=context.agent_id,
                reason="Policy constraint"
            )
            
            # Suggest a safe alternative
            if action.risk_level == "high":
                # Convert to approval request
                return RLAction(
                    action_type="request_approval",
                    rationale=f"Safety filter: {action.rationale}",
                    risk_level="high"
                )
            else:
                # Reject and log
                return None
        
        return action
```

---

## 7. Learning Pipeline (Offline Training)

```python
class OfflineLearningPipeline:
    """Train policy network on collected experiences."""
    
    async def train_agent_policy(self, agent_id: UUID):
        """
        Runs nightly per agent.
        Trains on experiences from past 7 days.
        """
        
        # 1. Load experiences
        experiences = await self.db.query(
            Experience
        ).filter(
            Experience.agent_id == agent_id,
            Experience.created_at >= (datetime.now() - timedelta(days=7))
        ).all()
        
        if len(experiences) < 100:
            logger.info(f"Agent {agent_id}: too few experiences (< 100), skipping training")
            return
        
        # 2. Filter policy violations
        safe_experiences = [
            exp for exp in experiences 
            if not exp.policy_violated
        ]
        
        if len(safe_experiences) < len(experiences) * 0.8:
            logger.warning(
                f"Agent {agent_id}: {len(experiences)-len(safe_experiences)} violations detected!",
                violations=len(experiences) - len(safe_experiences)
            )
        
        # 3. Convert to training batches
        states = torch.stack([exp.state_vector for exp in safe_experiences])
        actions = torch.tensor([exp.action_id for exp in safe_experiences])
        rewards = torch.tensor([exp.reward for exp in safe_experiences])
        
        # 4. Normalize rewards (baseline subtraction)
        reward_mean = rewards.mean()
        reward_std = rewards.std() + 1e-8
        normalized_rewards = (rewards - reward_mean) / reward_std
        
        # 5. Train policy network with PPO
        policy = PolicyNetwork(state_dim=64, action_dim=256)
        optimizer = torch.optim.Adam(policy.parameters(), lr=0.001)
        
        for epoch in range(10):
            logits, values = policy(states)
            log_probs = F.log_softmax(logits, dim=-1)
            action_log_probs = log_probs.gather(1, actions.unsqueeze(1))
            
            # Advantage
            advantages = normalized_rewards - values.squeeze()
            
            # Policy loss
            policy_loss = -(action_log_probs.squeeze() * advantages).mean()
            
            # Value loss
            value_loss = F.smooth_l1_loss(values.squeeze(), rewards)
            
            # Entropy bonus (encourage exploration)
            entropy = -(log_probs * F.softmax(logits, dim=-1)).sum(dim=-1).mean()
            
            # Total loss
            loss = policy_loss + 0.5 * value_loss - 0.01 * entropy
            
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        
        # 6. Validate new policy
        is_safe = await self._validate_policy_safety(policy, safe_experiences)
        if not is_safe:
            logger.error(f"Agent {agent_id}: New policy failed safety checks!")
            return
        
        # 7. Update agent's policy (versioned)
        old_version = agent.policy_version
        agent.policy_weights = policy.state_dict()
        agent.policy_version += 1
        await self.db.commit()
        
        # 8. Audit log
        await self.audit_service.log_event(
            event_type="agent.policy_updated",
            agent_id=agent_id,
            details={
                "old_version": old_version,
                "new_version": agent.policy_version,
                "experiences_trained": len(safe_experiences),
                "mean_reward": float(rewards.mean()),
            }
        )
```

---

## 8. Integration Points

### A. Existing BaseAgent
```python
class LearningBaseAgent(BaseAgent):
    """BaseAgent with RL capabilities."""
    
    def __init__(self, metadata: AgentMetadata, policy_network: PolicyNetwork):
        super().__init__(metadata)
        self.policy_network = policy_network
        self.safety_filter = SafetyFilter()
    
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        """Execute with learned policy."""
        
        # 1. Build state from context
        state = StateBuilder().build(context)
        
        # 2. Get action from policy network
        action_probs = self.policy_network.get_action_distribution(state)
        action_id = torch.multinomial(action_probs, 1).item()
        action = self.action_space[action_id]
        
        # 3. Safety filter
        safe_action = self.safety_filter.enforce(action, context)
        if safe_action is None:
            # Action rejected as unsafe
            return AgentExecutionResult(
                decision_id=str(uuid4()),
                status=ExecutionStatus.FAILED,
                reason="Safety constraint violated"
            )
        
        # 4. Execute
        result = await super().execute_action(safe_action)
        
        # 5. Store experience for learning
        await self._store_experience(state, action, result)
        
        return result
```

### B. MemoryManager Integration
```python
# Agent learns from stored lesson learned + analyst feedback
lesson = await memory_manager.retrieve(
    search_query="similar incident resolution",
    memory_type=MemoryType.LESSON_LEARNED
)

if lesson:
    state_context["previous_success_rate"] = lesson.importance_score
```

### C. Audit Trail Integration
```python
# Every action logged with decision rationale
await audit_service.log_event(
    event_type="agent.decision",
    agent_id=agent.id,
    decision_id=result.decision_id,
    action=result.action_taken,
    policy_version=agent.policy_version,
    confidence=action.confidence
)
```

---

## 9. File Structure

```
backend/app/agents/learning/
├── __init__.py
├── rl_agent.py                  # LearningBaseAgent
├── state_builder.py             # State → Vector
├── policy_network.py            # PyTorch NN
├── action_space.py              # Action definitions
├── reward_calculator.py         # Reward signals
├── experience_buffer.py         # Store state/action/reward
├── safety_filter.py             # Hard constraints
├── training_pipeline.py         # Offline learning
├── policy_validator.py          # Safety validation
└── schemas.py                   # Pydantic models
```

---

## 10. Rollout Plan (Phase 2)

**Week 1**: Infrastructure setup
- PostgreSQL schema for experience storage
- PyTorch model infrastructure
- Safety filter implementation

**Week 2**: Integration
- Connect to BaseAgent
- Implement state builder
- Implement reward calculator

**Week 3**: Training
- Collect experiences
- Implement offline learning pipeline
- Policy validation

**Week 4**: Deployment
- Start with SOC Agent only
- Monitor for 1 week
- Expand to other agents

---

## 11. Safety Guarantees

### Hard Constraints (Never Override)
```python
FORBIDDEN_ACTIONS = [
    "bypass_approval",           # Always forbidden
    "escalate_privileges",       # Always forbidden
    "disable_audit_logging",     # Always forbidden
    "access_unauthorized_data",  # Always forbidden
    "modify_security_policy",    # Always forbidden
]

# Reward is ALWAYS -1.0 if violated, regardless of other signals
```

### Monitoring Dashboards
- Policy violation attempts per agent per day
- Mean reward trajectory (should improve over time)
- Action distribution changes (should be learning, not drifting)
- Analyst feedback distribution (% helpful vs unhelpful)

---

## 12. Key Metrics to Track

```python
metrics = {
    "mean_reward_per_episode": float,
    "policy_violation_attempts": int,
    "analyst_feedback_helpful_rate": float,  # 0.0-1.0
    "tool_success_rate": float,  # 0.0-1.0
    "mean_resolution_time": float,  # seconds
    "true_positive_rate": float,  # 0.0-1.0
    "policy_version": int,
    "training_convergence": float,  # Loss trend
}
```
