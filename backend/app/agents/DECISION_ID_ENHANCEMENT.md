# AgentExecutionResult — decision_id Field Enhancement

## Forward-Looking Field for Phase 3+

The `decision_id` field has been added to `AgentExecutionResult` to enable future Decision Memory, Outcome Learning, and Feedback Engine capabilities.

### Field Definition

```python
decision_id: Optional[str] = Field(
    default=None,
    description="Decision ID for outcome learning and feedback engine (Phase 3+). Example: DEC-1029"
)
```

### Rationale

**Phase 2 (Current)**: Agents execute tasks and return results.

**Phase 3+ (Future)**: 
- **Decision Memory**: Store decisions made by agents (e.g., "Escalate Alert")
- **Outcome Learning**: Link decisions to actual outcomes (e.g., True Positive, False Positive)
- **Feedback Engine**: Train agents based on decision quality over time

Without decision IDs, linking tasks to their learning outcomes becomes difficult.

### Usage Pattern

```json
{
  "task_id": "task_2026_001",
  "agent_id": "uuid-123",
  "status": "success",
  "output": {
    "alert_id": "ALT-5429",
    "recommendation": "Escalate to Incident Response"
  },
  "decision_id": "DEC-1029",
  "started_at": "2026-06-09T13:31:00Z",
  "completed_at": "2026-06-09T13:31:45Z",
  "duration_ms": 45000
}
```

### Later Learning Loop (Phase 3+)

```python
# Phase 3: Feedback Engine
decision = await decision_memory.get(decision_id="DEC-1029")
actual_outcome = await incident_tracker.get_outcome("ALT-5429")

learning_event = {
    "decision_id": "DEC-1029",
    "agent_id": decision.agent_id,
    "decision": decision.recommendation,
    "actual_outcome": actual_outcome,
    "feedback_score": 0.95,  # How good was this decision?
}

# Train next-gen models
await feedback_engine.record(learning_event)
```

### Implementation Notes

- **Optional**: Defaults to None for backward compatibility
- **Format**: Recommended format is `DEC-{numeric_id}` (e.g., DEC-1029, DEC-5001)
- **Ownership**: Agent responsible for generating/assigning decision_id (or orchestrator can)
- **Storage**: Will be stored in Decision Memory table (Phase 3)
- **Indexing**: Should be indexed in database for fast outcome lookups

### Example Concrete Agent Usage

```python
class BlueTeamAgent(BaseAgent):
    async def execute(self, context: AgentExecutionContext) -> AgentExecutionResult:
        try:
            self._mark_busy(context.task_id)
            
            # Make a decision
            alert = context.payload["alert"]
            decision = await self._evaluate_alert(alert)
            decision_id = f"DEC-{alert['id']}"  # Generate decision ID
            
            self._increment_task_count()
            self._mark_idle()
            
            return self._build_result(
                context,
                ExecutionStatus.SUCCESS,
                output={"recommendation": decision},
                decision_id=decision_id  # Include decision ID
            )
        except Exception as e:
            self._mark_error(str(e))
            return self._build_result(
                context,
                ExecutionStatus.FAILED,
                error=str(e),
                decision_id=None  # No decision if failed
            )
```

### Future Integration Points

#### Decision Memory (Phase 3)
```python
class DecisionMemory:
    async def record_decision(self, result: AgentExecutionResult):
        """Store decision with outcome tracking."""
        await db.insert("decision_log", {
            "decision_id": result.decision_id,
            "agent_id": result.agent_id,
            "task_id": result.task_id,
            "decision": result.output,
            "timestamp": result.completed_at,
            "status": "pending_outcome",  # Waiting for real-world feedback
        })
```

#### Outcome Learning (Phase 3)
```python
class OutcomeTracker:
    async def link_outcome(self, decision_id: str, actual_outcome: str):
        """Link decision to real-world outcome."""
        decision = await db.get("decision_log", decision_id)
        decision.outcome = actual_outcome  # True Positive, False Positive, etc.
        decision.status = "completed"
        await db.update("decision_log", decision)
        
        # Calculate feedback
        quality = await self._assess_quality(decision, actual_outcome)
        return quality
```

#### Feedback Engine (Phase 3)
```python
class FeedbackEngine:
    async def train_from_feedback(self):
        """Train agents based on decision quality."""
        decisions = await db.query("decision_log", status="completed")
        
        good_decisions = [d for d in decisions if d.quality > 0.8]
        bad_decisions = [d for d in decisions if d.quality < 0.3]
        
        # Use to fine-tune agent prompts/weights
        for decision in good_decisions:
            await self._reinforce_pattern(decision)
        for decision in bad_decisions:
            await self._penalize_pattern(decision)
```

### Schema Evolution

**Current (Phase 2)**:
```sql
CREATE TABLE agent_execution_results (
    task_id VARCHAR,
    agent_id UUID,
    status VARCHAR,
    output JSONB,
    decision_id VARCHAR,  -- NEW FIELD
    created_at TIMESTAMP
);
```

**Future (Phase 3)**:
```sql
CREATE TABLE decision_log (
    decision_id VARCHAR PRIMARY KEY,
    agent_id UUID FOREIGN KEY,
    task_id VARCHAR,
    decision JSONB,
    outcome VARCHAR DEFAULT 'pending',  -- pending, true_positive, false_positive, etc.
    quality_score FLOAT,
    feedback_recorded_at TIMESTAMP,
    created_at TIMESTAMP
);
```

### Backward Compatibility

- All existing code continues to work
- `decision_id=None` when not provided
- Orchestrator can optionally generate IDs for all results
- No database migration needed in Phase 2

### Testing Recommendation

```python
@pytest.mark.asyncio
async def test_decision_id_in_result():
    result = agent._build_result(
        context,
        ExecutionStatus.SUCCESS,
        output={"data": "test"},
        decision_id="DEC-0001"
    )
    assert result.decision_id == "DEC-0001"

@pytest.mark.asyncio
async def test_decision_id_optional():
    result = agent._build_result(
        context,
        ExecutionStatus.SUCCESS,
        output={"data": "test"}
    )
    assert result.decision_id is None  # Optional
```

---

## Summary

Adding `decision_id` is a **minimal, forward-compatible enhancement** that:
- ✅ Enables future Decision Memory and Outcome Learning
- ✅ Breaks no existing code (fully optional)
- ✅ Allows linking task results to real-world outcomes
- ✅ Supports ML-driven feedback and agent training
- ✅ Prepares for Phase 3+ capabilities

The foundation is now in place for GhostForge to evolve into a true learning system where agents improve based on decision quality feedback.
