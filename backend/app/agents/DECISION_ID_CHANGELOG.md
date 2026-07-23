# Phase 2 Step 1: Agent Registry — Enhanced with decision_id Field

## Change Summary

### What Was Added

A single, optional field to `AgentExecutionResult`:

```python
decision_id: Optional[str] = Field(
    default=None,
    description="Decision ID for outcome learning and feedback engine (Phase 3+). Example: DEC-1029"
)
```

### Files Modified

1. **backend/app/agents/base/models.py**
   - Added `decision_id` field to `AgentExecutionResult` class

2. **backend/app/agents/base/agent.py**
   - Updated `_build_result()` method signature to accept optional `decision_id` parameter
   - Updated docstring to document the new parameter

3. **NEW: backend/app/agents/DECISION_ID_ENHANCEMENT.md**
   - Comprehensive guide on decision_id usage and Phase 3+ integration

### Why This Enhancement

The `decision_id` field enables future capabilities:

**Phase 2 (Current)**: Agents execute tasks
```
Task → Agent → Result (with output/error)
```

**Phase 3+ (Future)**: Link decisions to learning
```
Task → Agent → Result (with decision_id)
              ↓
         Decision Memory (store decision)
              ↓
         Real-world Outcome (true positive? false alarm?)
              ↓
         Feedback Engine (train next generation)
```

### Backward Compatibility

✅ **Fully backward compatible**
- Field is optional (defaults to None)
- All existing code continues to work unchanged
- No breaking changes to API
- No database migration needed in Phase 2

### Usage Pattern

#### Concrete Agent Implementation

```python
class BlueTeamAgent(BaseAgent):
    async def execute(self, context):
        try:
            self._mark_busy(context.task_id)
            
            alert = context.payload["alert"]
            decision = await self._evaluate_alert(alert)
            decision_id = f"DEC-{alert['id']}"
            
            self._increment_task_count()
            self._mark_idle()
            
            return self._build_result(
                context,
                ExecutionStatus.SUCCESS,
                output={"recommendation": decision},
                decision_id=decision_id  # INCLUDE DECISION ID
            )
        except Exception as e:
            self._mark_error(str(e))
            return self._build_result(
                context,
                ExecutionStatus.FAILED,
                error=str(e),
                decision_id=None  # No decision if execution failed
            )
```

#### Outcome Learning (Phase 3+)

```python
# Store decision with outcome tracking
result = await agent.execute(context)
await decision_memory.record({
    "decision_id": result.decision_id,     # Link via decision_id
    "agent_id": result.agent_id,
    "task_id": result.task_id,
    "decision": result.output,
    "status": "pending_outcome"
})

# Later: Link real-world outcome
await outcome_tracker.link_outcome(
    decision_id=result.decision_id,
    actual_outcome="true_positive"
)

# Train agents based on quality
quality = await feedback_engine.assess_quality(result.decision_id)
if quality > 0.8:
    await model_trainer.reinforce(result.agent_id, decision)
elif quality < 0.3:
    await model_trainer.penalize(result.agent_id, decision)
```

### Testing

```python
@pytest.mark.asyncio
async def test_decision_id_in_result():
    """Test that decision_id is included in result."""
    result = agent._build_result(
        context,
        ExecutionStatus.SUCCESS,
        output={"data": "test"},
        decision_id="DEC-0001"
    )
    assert result.decision_id == "DEC-0001"

@pytest.mark.asyncio
async def test_decision_id_optional():
    """Test that decision_id is optional (backward compatible)."""
    result = agent._build_result(
        context,
        ExecutionStatus.SUCCESS,
        output={"data": "test"}
    )
    assert result.decision_id is None
```

### Future Integration Points

#### Phase 3: Decision Memory
```python
class DecisionMemory:
    async def record_decision(self, result: AgentExecutionResult):
        await db.insert("decision_log", {
            "decision_id": result.decision_id,  # NEW FIELD USAGE
            "agent_id": result.agent_id,
            "task_id": result.task_id,
            "decision": result.output,
            "status": "pending_outcome"
        })
```

#### Phase 3: Outcome Learning
```python
class OutcomeTracker:
    async def link_outcome(self, decision_id: str, outcome: str):
        decision = await db.get("decision_log", decision_id)
        decision.outcome = outcome
        decision.status = "completed"
        await db.update("decision_log", decision)
```

#### Phase 3: Feedback Engine
```python
class FeedbackEngine:
    async def train_from_feedback(self):
        completed = await db.query("decision_log", status="completed")
        
        for decision in completed:
            quality = await self._assess_quality(decision)
            
            if quality > 0.8:
                await agent_trainer.reinforce(decision.agent_id, decision)
            elif quality < 0.3:
                await agent_trainer.penalize(decision.agent_id, decision)
```

### Summary of Changes

| Component | Change | Impact |
|-----------|--------|--------|
| AgentExecutionResult | Added decision_id field | Optional, defaults to None |
| BaseAgent._build_result() | Added decision_id parameter | Backward compatible |
| Documentation | New DECISION_ID_ENHANCEMENT.md | Guides Phase 3+ integration |

### Status

✅ **Complete and ready for Phase 2 Step 2**

The Agent Registry now has built-in support for:
- Decision tracking and memorization
- Outcome learning and feedback
- AI agent self-improvement (Phase 3+)

All with zero breaking changes to existing code.
