# GhostForge Phase 2 Step 5: Orchestrator Core Design

**Status**: 🔵 DESIGN PHASE (Implementation TBD)  
**Complexity**: High (Central nervous system of the platform)  
**Critical Path**: YES (All future learning layers depend on this)  
**Date**: 2026-06-09

---

## Overview

The **Orchestrator Core** is the central decision-making brain of GhostForge. It coordinates:
- Task intake and understanding
- Context retrieval from memory (RAG)
- Decision-making (agent + tool selection)
- Execution orchestration
- **Trace chain recording** (critical for learning)

Unlike simple routers, the Orchestrator must:
1. **Understand** what task is being requested
2. **Reason** about best approach (agent + tool combinations)
3. **Decide** and record decisions for learning
4. **Adapt** future decisions based on past outcomes

---

## Architectural Position

```
┌────────────────────────────────────────────────────┐
│         Task Input (User Request)                  │
└────────────────┬─────────────────────────────────┘
                 │
                 ▼
        ┌─────────────────────┐
        │  ORCHESTRATOR CORE  │
        │                     │
        │ (THIS COMPONENT)    │
        └─────────────────────┘
        │  │  │  │  │  │  │  │
        ▼  ▼  ▼  ▼  ▼  ▼  ▼  ▼
    ┌─────────────────────────────────────┐
    │  Phase 2 Steps 1-4 (Subsystems)     │
    ├─────────────────────────────────────┤
    │ Agent Registry │ Tool Manager       │
    │ Memory Manager │ Qdrant RAG        │
    └─────────────────────────────────────┘
    │  │  │  │  │  │  │  │
    ▼  ▼  ▼  ▼  ▼  ▼  ▼  ▼
┌────────────────────────────────────────┐
│   Database + Vector Store              │
│   PostgreSQL │ Qdrant │ Redis         │
└────────────────────────────────────────┘
        │
        ▼
┌────────────────────────────────────────┐
│   TRACE CHAIN STORAGE                  │
│   decision_id → tool_execution_id →   │
│   memory_id → embedding_id            │
└────────────────────────────────────────┘
        │
        ▼
┌────────────────────────────────────────┐
│   Future Learning Layers (Steps 6-11)  │
│   Decision Memory, Skill Memory, etc.  │
└────────────────────────────────────────┘
```

---

## Core Responsibility: The Orchestration Cycle

### Input: Task Request

```python
class OrchestrationRequest(BaseModel):
    """User's actual request to GhostForge."""
    
    task_id: UUID                    # Client request ID
    task_type: str                   # "investigation", "threat_hunt", "incident_response", etc.
    description: str                 # Natural language description
    context: Dict[str, Any]          # Additional context (indicators, hostnames, etc.)
    
    organization_id: UUID            # Multi-tenant RBAC
    user_id: UUID                    # Who requested this?
    correlation_id: UUID             # For tracing across distributed system
    
    priority: str                    # low / normal / high / critical
    timeout_seconds: int             # How long to work on this?
    
    # Budget constraints
    max_agents: int = 5              # Limit concurrent agents
    max_tools: int = 20              # Limit total tools to use
    max_cost: Decimal = None         # Optional: money budget for tools/APIs
```

### Processing: Orchestration Pipeline

```
1. TASK UNDERSTANDING
   ├─ Parse task description (NLU)
   ├─ Extract entities (IOCs, hostnames, timeframes)
   ├─ Determine task category
   └─ Generate context vector for memory search

2. CONTEXT RETRIEVAL (via RAG)
   ├─ Query Qdrant for similar past investigations
   ├─ Retrieve relevant memories, decisions, outcomes
   ├─ Rank by relevance + recency
   └─ Build knowledge context

3. PLANNING
   ├─ Generate decision tree
   │  ├─ Which agents could handle this?
   │  ├─ Which tools should be used?
   │  ├─ In what sequence?
   │  └─ With what parameters?
   ├─ Evaluate candidate plans
   └─ Score by likelihood of success

4. DECISION MAKING
   ├─ CREATE: decision_id (UUID)
   ├─ SELECT: best agent + tool combination
   ├─ RECORD: 
   │     decision.decision_type = "agent_selection"
   │     decision.candidates = [all_options]
   │     decision.selected_option = chosen
   │     decision.confidence = score
   ├─ STORE: in decisions table
   └─ OUTPUT: ExecutionPlan

5. EXECUTION ORCHESTRATION
   ├─ Dispatch to Agent Registry
   ├─ Monitor for:
   │     ├─ Execution success/failure
   │     ├─ Time limits (timeout)
   │     ├─ Resource limits
   │     └─ Error recovery
   ├─ CREATE: tool_execution_ids
   └─ RECORD: all executions with decision_id link

6. MEMORY STORAGE
   ├─ Analyze outcomes
   ├─ CREATE: memory_id (UUID)
   ├─ STORE: in Memory Manager with
   │     ├─ decision_id (which decision led here?)
   │     ├─ tool_execution_ids (which tools created this?)
   │     └─ outcome metadata
   ├─ TRIGGER: embeddings (creates embedding_id)
   └─ UPDATE: decision.outcome + decision.outcome_value

7. LEARNING FEEDBACK (Future: Step 6+)
   ├─ Measure: Was this decision effective?
   ├─ Score: decision.outcome_value
   ├─ Update: decision.learned_at
   └─ Enable: Future cycles improve from this
```

---

## Data Model: Orchestrator Trace

### Decisions Table (Central to Trace Chain)

```sql
CREATE TABLE decisions (
    -- Identity
    decision_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    orchestrator_id UUID NOT NULL,
    organization_id UUID NOT NULL,
    
    -- Context
    task_id UUID NOT NULL,                   -- Original user request
    task_type VARCHAR(50),                   -- "investigation", "threat_hunt", etc.
    task_description TEXT,
    
    -- Decision Details
    decision_type VARCHAR(50),               -- "agent_selection", "tool_selection", "priority", etc.
    context JSONB,                           -- Full context at decision time
    candidates JSONB,                        -- All options evaluated
    selected_option JSONB,                   -- Chosen option + rationale
    confidence DECIMAL(3,2),                 -- 0.0 to 1.0
    
    -- Execution Links
    tool_execution_ids UUID[] DEFAULT '{}',  -- All tools executed for this decision
    memory_ids UUID[] DEFAULT '{}',          -- Memories created from this decision
    embedding_ids UUID[] DEFAULT '{}',       -- Vectors stored from this decision
    
    -- Lifecycle
    created_at TIMESTAMP DEFAULT NOW(),
    executed_at TIMESTAMP,
    completed_at TIMESTAMP,
    
    -- Outcomes (populated after execution)
    outcome VARCHAR(20),                     -- success / partial / failure / timeout
    outcome_value DECIMAL(5,2),              -- Numeric score (0-100)
    learned_at TIMESTAMP,                    -- When did we record learning?
    
    -- RBAC
    user_id UUID NOT NULL,
    
    INDEX idx_org_decision (organization_id, created_at DESC),
    INDEX idx_task (task_id),
    INDEX idx_decision_type (decision_type),
    
    CONSTRAINT fk_org FOREIGN KEY (organization_id) 
        REFERENCES organizations(organization_id),
    CONSTRAINT fk_user FOREIGN KEY (user_id)
        REFERENCES users(user_id)
);
```

### Orchestration Execution Plan

```python
class OrchestrationPlan(BaseModel):
    """Generated execution plan for a task."""
    
    plan_id: UUID
    decision_id: UUID                    # Links to decisions table
    
    # What we decided
    primary_agent_id: UUID               # Main agent to use
    agent_sequence: List[UUID]           # Fallback agents if needed
    
    # Tools to use
    planned_tools: List[Dict] = [
        {
            "tool_id": UUID,
            "parameters": Dict,
            "execution_order": 1,
            "condition": "if previous succeeded",  # Conditional execution
            "timeout_ms": 30000
        }
    ]
    
    # Success criteria
    success_criteria: Dict = {
        "must_have": ["data_collected"],
        "nice_to_have": ["full_timeline"],
        "outcome_thresholds": {
            "success": 0.8,
            "partial": 0.5,
            "failure": 0.0
        }
    }
    
    # Resource budget
    estimated_duration_ms: int
    estimated_cost: Optional[Decimal]
    max_parallel_tools: int = 3
    
    # For monitoring
    created_at: datetime
    confidence_score: float
```

---

## Key Design Patterns

### 1. Trace Chain Integrity

**Every decision must be linked to its execution and outcomes**:

```python
async def orchestrate(request: OrchestrationRequest) -> Result:
    # 1. Create decision record BEFORE execution
    decision = await decisions_table.insert({
        'decision_id': uuid4(),
        'task_id': request.task_id,
        'task_type': request.task_type,
        'context': context,
        'candidates': all_options,
        'selected_option': chosen,
        'confidence': score,
        'created_at': now(),
    })
    
    # 2. Execute WITH decision_id passed through
    executions = await agent_registry.execute(
        agent_id=chosen['agent_id'],
        context=ExecutionContext(
            decision_id=decision['decision_id'],  # <-- CRITICAL
            task_id=request.task_id,
            ...
        )
    )
    
    # 3. Record all execution IDs
    await decisions_table.update(
        decision['decision_id'],
        {
            'tool_execution_ids': [e.execution_id for e in executions],
            'executed_at': now(),
        }
    )
    
    # 4. Store memories WITH links
    for memory in generate_memories(executions):
        memory_id = await memory_manager.store(
            content=memory,
            decision_id=decision['decision_id'],  # <-- LINK
            tool_execution_ids=[e.execution_id for e in executions],
        )
        
        # 5. Get embedding ID
        embedding_id = await qdrant.store_vector(
            vector=embed(memory),
            metadata={
                'memory_id': memory_id,
                'decision_id': decision['decision_id'],  # <-- LINK
                'tool_execution_ids': [...],
            }
        )
    
    # 6. Update decision with final outcome
    await decisions_table.update(
        decision['decision_id'],
        {
            'outcome': measure_success(executions),
            'outcome_value': score_execution(executions),
            'completed_at': now(),
        }
    )
    
    return Result(decision_id=decision['decision_id'])
```

### 2. Context-Aware Agent Selection

**Choose agents based on task + past success**:

```python
async def select_best_agent(
    task_type: str,
    context: Dict,
    agents: List[AgentMetadata]
) -> AgentMetadata:
    """
    Select agent using:
    1. Task type match (capabilities)
    2. Past decision outcomes (learning)
    3. Current availability (registry)
    """
    
    # 1. Filter agents with matching capabilities
    capable = [a for a in agents if task_type in a.capabilities]
    
    # 2. Score by past outcomes
    for agent in capable:
        # Query: "What decisions did we make to use this agent?"
        past_decisions = await decisions_table.query(
            'selected_option.agent_id = %s AND organization_id = %s',
            [agent.agent_id, request.organization_id]
        )
        
        # Calculate success rate
        successful = len([d for d in past_decisions if d.outcome == 'success'])
        success_rate = successful / len(past_decisions) if past_decisions else 0.5
        
        # Calculate average confidence in our choices
        avg_confidence = mean([d.confidence for d in past_decisions])
        
        # Score: past performance predicts future performance
        agent.predicted_quality = success_rate * 0.7 + avg_confidence * 0.3
    
    # 3. Choose highest scored agent that's available
    best = max(capable, key=lambda a: a.predicted_quality)
    return best if best.is_available else next_best(capable)
```

### 3. Tool Sequence Planning

**Generate and evaluate execution sequences**:

```python
async def plan_tool_sequence(
    task_type: str,
    context: Dict,
    tools: List[ToolMetadata]
) -> List[ToolExecution]:
    """
    Generate candidate tool sequences and score by likelihood of success.
    """
    
    # 1. Get tools applicable to this task type
    applicable = [t for t in tools if task_type in t.applicable_to]
    
    # 2. Query past successes: "What tool sequences worked for similar tasks?"
    similar_decisions = await decisions_table.query(
        'task_type = %s AND outcome = %s AND created_at > NOW() - INTERVAL 30 DAYS',
        [task_type, 'success']
    )
    
    # 3. Extract patterns: Which tools appeared together in successful decisions?
    successful_sequences = [
        d.tool_execution_ids for d in similar_decisions
    ]
    
    # 4. Generate candidate sequences (combinations of tools)
    candidates = generate_combinations(applicable, max_depth=5)
    
    # 5. Score each candidate
    for seq in candidates:
        # Does this exact sequence appear in successful past decisions?
        exact_match_count = successful_sequences.count(seq)
        
        # Do similar subsequences appear in successful decisions?
        partial_match_score = sum(
            1 for success in successful_sequences
            if any(tool.id in success for tool in seq)
        ) / len(successful_sequences)
        
        # Score: exact matches weight more than partial
        seq.likelihood = (exact_match_count * 0.6) + (partial_match_score * 0.4)
    
    # 6. Return highest-scored sequences
    return sorted(candidates, key=lambda s: s.likelihood, reverse=True)[:3]
```

---

## Interface: REST API

```
POST /api/orchestration/tasks
├─ Request: OrchestrationRequest
├─ Response: { decision_id, task_id, status: "pending" }
└─ Records: decision with task_id

GET /api/orchestration/tasks/{task_id}
├─ Query: SELECT * FROM decisions WHERE task_id = ?
├─ Response: [execution status, intermediate results, decision metadata]
└─ Action: Monitor orchestration progress

POST /api/orchestration/tasks/{task_id}/cancel
├─ Action: Cancel ongoing orchestration
├─ Update: decision.outcome = "cancelled"
└─ Effect: Stop all agents/tools for this decision

GET /api/decisions/{decision_id}
├─ Response: Full trace chain
│    ├─ decision metadata
│    ├─ tool_executions (all tools run)
│    ├─ memories (all data stored)
│    └─ embeddings (all vectors)
└─ Use: Audit trail + learning queries
```

---

## Algorithmic Approach: Decision Tree

The Orchestrator builds decision trees dynamically:

```
┌─── Task: "Investigate credential dumping"
│
├─── Understand
│    ├─ IOCs: IP, hostname, process name
│    ├─ Timeframe: Last 24 hours
│    └─ Priority: High
│
├─── Retrieve Context (RAG)
│    ├─ Similar past incidents: 5 found
│    │  ├─ Incident 1: Similar process, same outcome pattern
│    │  ├─ Incident 2: Different approach, 20% success rate
│    │  └─ Incident 3: Similar tools, 95% success rate
│    └─ Extracted: "Use Blue Team + Forensics agents"
│
├─── Plan
│    ├─ Option A: Blue Team agent (82% likelihood based on past)
│    │  ├─ Tools: SIEM search → Log aggregation → Timeline
│    │  └─ Confidence: 0.85
│    │
│    ├─ Option B: Forensics agent (65% likelihood)
│    │  ├─ Tools: Memory dump → File analysis → Artifact collection
│    │  └─ Confidence: 0.72
│    │
│    └─ Option C: Hybrid (78% likelihood)
│        ├─ Blue Team first, Forensics if needed
│        └─ Confidence: 0.78
│
├─── Decide
│    ├─ Select: Option A (highest confidence)
│    ├─ Record decision_id + score
│    └─ Create ExecutionPlan
│
└─── Execute
     ├─ Dispatch to Blue Team agent
     ├─ Monitor: Tool execution, resource usage, time
     ├─ Record: All tool_execution_ids with decision_id
     └─ Store: Results as memories with trace chain
```

---

## Critical Success Factors

### 1. Trace Chain Must Be Unbreakable

Every decision must be traceable to:
- What was the task?
- What context was available?
- What decision was made?
- What tools were executed?
- What data was stored?
- What was the outcome?

**If this chain breaks, learning fails.**

### 2. Decision Confidence Must Be Measurable

Not all decisions are equally good:
- 95% confidence in agent selection → likely to succeed
- 45% confidence → might need fallback plan
- Record confidence at decision time, update with outcome

**Enables: Learning which confidence thresholds predict success**

### 3. Outcome Measurement Must Be Objective

Can't just record "success" or "failure":
- Measure: Did we get the data we needed?
- Measure: Was it actionable?
- Measure: Did it lead to remediation?
- Measure: What was the time/cost?

**Enables: Scoring decisions by multiple dimensions**

---

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|-----------|
| **Trace chain corruption** | Learning becomes unreliable | Write trace before execution, atomic updates |
| **Decision explosion** | Too many options to evaluate | Prune candidates using past outcomes |
| **Timeout cascades** | One slow decision blocks everything | Parallel evaluation, time budgets |
| **Learning from failures** | Bad decisions get reinforced | Explicit outcome measurement, feedback loop |
| **Context drift** | Past decisions don't apply to new contexts | Context vector similarity before reusing patterns |

---

## Implementation Phases

### Phase 1: Basic Orchestration
- [ ] Task parsing and understanding
- [ ] Simple agent selection (capability match)
- [ ] Basic tool execution sequencing
- [ ] Trace chain storage

### Phase 2: Context-Aware Decisions
- [ ] RAG-based context retrieval
- [ ] Past decision pattern matching
- [ ] Confidence scoring
- [ ] Outcome measurement

### Phase 3: Intelligent Adaptation
- [ ] Dynamic tool sequence generation
- [ ] Learning feedback loop
- [ ] Success rate tracking per agent/tool
- [ ] Fallback planning

### Phase 4: Autonomous Learning (Future Steps 6-11)
- [ ] Decision memory queries
- [ ] Skill assessment
- [ ] Autonomous playbook generation
- [ ] Multi-agent learning

---

## Success Criteria

✅ **Phase 2 Step 5 Complete when**:
1. All orchestration requests create unbreakable trace chains
2. Decision confidence is measured and can predict outcomes
3. Past decisions inform new decisions (using RAG)
4. Outcome is recorded and linked to decision
5. API allows monitoring and auditing any orchestration cycle
6. Foundation for Steps 6-11 is solid

---

## Files to Create

```
backend/app/orchestration/
├── __init__.py
├── models.py                    # Data models (Request, Plan, Decision)
├── schemas.py                   # Pydantic v2 schemas
├── orchestrator.py              # Main OrchestrationManager class
├── decision_engine.py           # Decision making logic
├── planning.py                  # Plan generation and evaluation
├── context_retriever.py         # RAG context retrieval
├── outcome_measurer.py          # Outcome scoring
└── api.py                        # REST endpoints
```

---

## What Makes This Different

Most AI orchestrators are **routers**:
- "This request looks like task type X, use agent X"
- "Done, store the result"

GhostForge's Orchestrator is a **learning system**:
- "Based on similar past requests, here's what worked"
- "Here's my confidence in this decision"
- "Record this decision + outcome for future learning"
- "Future agents will improve because of this cycle"

The difference: **Every decision teaches the system, every outcome improves future decisions**.

---

**Phase 2 Step 5 Status**: Design Complete, Ready for Implementation  
**Target Complexity**: High (Core component)  
**Learning Impact**: Maximum (Enables all future learning layers)
