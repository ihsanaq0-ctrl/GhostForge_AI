# Self-Learning RL Agent Implementation - Complete Guide

**Status**: Ready for Phase 2 Implementation  
**Date**: June 29, 2026  
**Scope**: Per-agent reinforcement learning with analyst feedback rewards

---

## What Has Been Built

### 1. Core Components (8 files)

| File | Purpose | Status |
|------|---------|--------|
| `schemas.py` | Data models for RL system | ✅ Complete |
| `state_builder.py` | Context → State vector (64-dim) | ✅ Complete |
| `policy_network.py` | PyTorch Actor-Critic network | ✅ Complete |
| `reward_calculator.py` | Multi-signal reward computation | ✅ Complete |
| `safety_filter.py` | Hard constraint enforcement | ✅ Complete |
| `training_pipeline.py` | Offline PPO training | ✅ Complete |
| `rl_agent.py` | LearningBaseAgent base class | ✅ Complete |
| `soc_agent.py` | Concrete example: LearningSOCAgent | ✅ Complete |

### 2. Key Design Decisions

**Learning Approach**: Offline learning (nightly retraining)
- Collects experiences during operations
- Trains once per night on 7-day rolling window
- Validates new policy before deployment
- Per-agent learning (each agent improves independently)

**Reward Signals** (Weighted Composite):
- Analyst feedback: 40% (thumbs up/down, corrections)
- Detection outcomes: 30% (true positive best, false positive worst)
- Execution speed: 15% (prefer fast, but quality > speed)
- Tool effectiveness: 10% (did the tool do what we asked)
- Entropy bonus: 5% (encourage exploration)

**Hard Safety Constraints** (Always -1.0 reward):
- ❌ bypass_approval
- ❌ disable_audit_logging
- ❌ modify_security_policy
- ❌ escalate_privileges
- ❌ access_unauthorized_data

**State Vector** (64 dimensions):
- Alert context (severity, type, confidence)
- Historical context (similar alerts, success rates)
- Resource context (available tools, queue depth)
- Policy context (RBAC, approved targets)
- Time context (business hours, incident age)

**Action Space** (256 possible actions):
- Tool execution (enrichment, scoring, memory query)
- Workflow decisions (escalate, close, wait, approve)
- Parameterization (intensity, severity level, query type)

---

## Implementation Roadmap

### Phase 2A: Database & Infrastructure (Week 1)

**Tasks**:
1. Create PostgreSQL schema for Experience table
   ```sql
   CREATE TABLE experiences (
       id UUID PRIMARY KEY,
       agent_id UUID NOT NULL,
       decision_id UUID,
       state_vector JSONB,
       action_id INTEGER,
       reward FLOAT,
       analyst_feedback JSONB,
       outcome JSONB,
       policy_version INTEGER,
       created_at TIMESTAMP,
       training_included BOOLEAN DEFAULT FALSE
   );
   ```

2. Create PolicyUpdate audit table
3. Add methods to db/session.py for Experience CRUD
4. Create migration files (Alembic)

**Files to modify**:
- `backend/app/db/session.py` - Add repositories
- `backend/alembic/versions/` - New migrations

### Phase 2B: Integration with BaseAgent (Week 2)

**Tasks**:
1. Update BaseAgent to support policy_version tracking
2. Create agent registry with policy_network loading
3. Connect AnalystFeedback flow from memory system
4. Implement decision_id tracking through entire pipeline

**Files to modify**:
- `backend/app/agents/base/agent.py` - Add policy_version field
- `backend/app/memory/manager/manager.py` - Link feedback to experiences
- `backend/app/orchestrator/manager/orchestrator.py` - Track decision IDs

### Phase 2C: Training Pipeline Wiring (Week 3)

**Tasks**:
1. Implement nightly scheduler (CronCreate)
2. Connect training_pipeline to Experience table queries
3. Save/load policy network weights to PostgreSQL
4. Create monitoring dashboard metrics

**Files to create**:
- `backend/app/workers/training_scheduler.py` - Nightly trainer
- `backend/app/schemas/training.py` - Training metrics schemas

### Phase 2D: Deployment & Monitoring (Week 4)

**Tasks**:
1. Deploy LearningSOCAgent to prod (monitor 1 week)
2. Collect analyst feedback metrics
3. Dashboard for policy improvements
4. Expand to other agents (DFIR, ThreatHunt)

**Files to create**:
- `backend/app/api/v1/endpoints/learning_metrics.py`
- `infra/grafana/learning-dashboard.json`

---

## Integration Checklist

### Immediate (This Week)

- [ ] Create Experience table schema (PostgreSQL)
- [ ] Create PolicyUpdate audit table
- [ ] Add Experience repository to db layer
- [ ] Update BaseAgent with policy_version field
- [ ] Import LearningBaseAgent in agents/__init__.py
- [ ] Create example LearningSOCAgent factory function

### Short-term (Next 2 Weeks)

- [ ] Implement nightly training scheduler
- [ ] Connect AnalystFeedback to Experience storage
- [ ] Implement policy network weight saving/loading
- [ ] Create training metrics API endpoint
- [ ] Set up Grafana dashboard for learning metrics

### Medium-term (Month 1)

- [ ] Deploy LearningSOCAgent to lab
- [ ] Run 1-week monitoring
- [ ] Collect analyst feedback on improvements
- [ ] Create learning performance report

### Long-term (Month 2)

- [ ] Extend to DFIR Agent
- [ ] Extend to Threat Hunting Agent
- [ ] Create unified learning dashboard
- [ ] Document learned patterns in memory

---

## How Analyst Feedback Flows

```
1. Agent executes action (e.g., "Run Wazuh enrichment")
   └─> Decision stored with decision_id

2. Experience record created
   └─> state_vector + action_id + policy_version

3. Action completes
   └─> Outcome recorded (success, tool_worked, etc.)
   └─> Detection result (true_positive, false_positive, etc.)

4. Analyst reviews in UI
   └─> Provides feedback: "helpful", "incorrect", "correction"
   └─> Feedback linked to decision_id

5. Nightly training job
   └─> Loads experiences + feedback
   └─> Calculates rewards from feedback + outcomes
   └─> Trains policy network
   └─> Validates safety constraints
   └─> Updates agent policy_version

6. Next shift
   └─> Agent uses new policy
   └─> Makes better decisions based on analyst feedback
```

---

## Key Files to Update

### backend/app/agents/base/agent.py

Add to AgentMetadata:
```python
policy_version: int = 1
last_training_at: Optional[datetime] = None
```

### backend/app/agents/soc/agent.py (or create new)

```python
from app.agents.learning.soc_agent import LearningSOCAgent

class ProductionSOCAgent(LearningSOCAgent):
    """Production SOC agent with learning."""
    pass
```

### backend/app/api/v1/endpoints/agents.py

Add endpoint:
```python
@router.post("/api/v1/agents/{agent_id}/feedback")
async def submit_agent_feedback(
    agent_id: UUID,
    decision_id: str,
    feedback: AnalystFeedback
):
    """Submit analyst feedback on agent decision."""
```

---

## Training Metrics to Monitor

**Per-Agent Per-Day**:
- Mean reward (should trend upward)
- Policy violation attempts (should stay at 0)
- Analyst feedback helpful rate (target: > 80%)
- Tool success rate (should trend upward)
- Mean resolution time (should trend downward)
- True positive rate (should trend upward)

**Example Dashboard**:
- 8 panels (one metric per panel)
- Time series (7-day rolling window)
- Alert on > 3 policy violation attempts per day
- Alert on < 70% helpful feedback rate

---

## Safety Audit Trail

Every training event is logged:
```json
{
  "event_type": "agent.policy_updated",
  "agent_id": "soc_agent_001",
  "old_version": 1,
  "new_version": 2,
  "experiences_trained": 145,
  "mean_reward": 0.32,
  "violations_detected": 2,
  "violations_blocked": 2,
  "final_loss": 0.142,
  "validation_passed": true,
  "timestamp": "2026-06-30T02:00:00Z"
}
```

---

## Example: First 24 Hours

**Day 1 - Initial Deployment**:
- LearningSOCAgent deployed to lab
- Policy v1 runs (default/untrained)
- 50 alerts triaged
- Analysts provide feedback on 40 alerts
- 200 experiences collected

**Night 1 - First Training**:
- Training pipeline loads 200 experiences
- Computes rewards from feedback + outcomes
- Trains policy network for 10 epochs
- Validates policy safety (0 violations detected)
- Updates to policy v2

**Day 2 - Improved Agent**:
- LearningSOCAgent uses policy v2
- Decisions reflect analyst feedback from Day 1
- Metrics show: mean reward +0.15, helpful rate +12%
- 50 new alerts triaged
- 210 new experiences collected

**Night 2 - Continued Learning**:
- 410 total experiences now available
- Training on richer dataset
- Policy v3 emerges with better tool selection
- Monitoring shows improvement trend

---

## FAQ

**Q: Why offline learning instead of online?**
A: Online learning (updating during operation) risks degrading performance if bad experiences are used. Offline allows validation and rollback.

**Q: What if analyst feedback contradicts detection outcomes?**
A: Analyst feedback (40%) outweighs detection outcome (30%). Analysts understand context better than outcome flags.

**Q: Can the agent learn to bypass safety constraints?**
A: No. Hard constraints return -1.0 reward always, making them mathematically impossible to learn around.

**Q: How does this scale to multiple agents?**
A: Each agent learns independently. No crosstalk. Monitoring dashboard shows per-agent progress.

**Q: What's the minimum feedback needed to train?**
A: 100 experiences (default). With < 100, training is skipped. Each agent needs analyst guidance to improve.

**Q: How do I reset a policy if it goes bad?**
A: Revert to previous policy_version. All versions are audited and immutable.

---

## Next Step: Run Implementation Checklist

Ready to start Week 1 tasks? Follow the **Immediate** section above in order.

Questions before starting:
1. ✅ Database schema ready?
2. ✅ Experience repository pattern understood?
3. ✅ Nightly scheduler setup known?

If yes to all three, you're ready to begin Phase 2A.
