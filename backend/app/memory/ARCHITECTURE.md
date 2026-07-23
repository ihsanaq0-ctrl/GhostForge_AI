<!-- filepath: backend/app/memory/ARCHITECTURE.md -->

# Memory Manager Framework — Architecture & Design

## System Position

The Memory Manager is the **third pillar** of the GhostForge cognitive core:

```
┌─────────────────────────────────────────────────────────────┐
│  Phase 2 Step 1: Agent Registry                             │
│  └─ Agents track their lifecycle, capabilities, heartbeat   │
│                                                             │
│  Phase 2 Step 2: Tool Manager                              │
│  └─ Tools execute external capabilities, report results    │
│                                                             │
│  Phase 2 Step 3: Memory Manager (THIS PHASE)               │
│  └─ Store decisions, investigate findings, recall what worked
│                                                             │
│  Phase 3: Learning & Feedback Engine                        │
│  └─ decision_id → tool_execution_id → memory_id → outcome  │
│     └─ Agents improve based on past decisions              │
└─────────────────────────────────────────────────────────────┘
```

---

## Full Trace Chain

From Agent Decision to Stored Knowledge:

```
1. Agent makes decision
   ├─ decision_id = UUID generated
   └─ stored in Agent Registry

2. Agent executes tools
   ├─ tool_execution_id = UUID generated
   ├─ source_decision_id = links to step 1
   └─ stored in Tool Manager

3. Memory Manager stores knowledge
   ├─ memory_id = UUID generated
   ├─ source_decision_id = links to step 1 ✓
   ├─ source_tool_execution_id = links to step 2 ✓
   └─ related_memory_ids = links to other memories (knowledge graph)

4. Phase 3+ Learning
   ├─ Query: SELECT * FROM decisions WHERE decision_id = "DEC-55"
   ├─ Join: tool_executions WHERE source_decision_id = "DEC-55"
   ├─ Join: memories WHERE source_decision_id = "DEC-55"
   └─ Outcome: "This decision led to successful incident resolution"
       └─ Feedback: "Agent made good choice, reinforce behavior"
```

---

## Architecture Components

### 1. types.py — 5 Enumerations

**MemoryType** (6 categories):
- `INVESTIGATION` — Full incident record with root cause and outcome
- `DECISION` — Agent reasoning snapshot
- `SKILL` — Reusable workflow template
- `PLAYBOOK` — Autonomous response playbook (generates in Layer 8)
- `ORGANIZATIONAL` — Persistent tenant facts
- `THREAT_INTEL` — Enriched IOC/actor/campaign

**MemoryStatus** (4 states):
- `ACTIVE` — Normal retrievable state
- `ARCHIVED` — Past retention window but read-only
- `EXPIRED` — Scheduled for deletion
- `DELETED` — Soft-deleted, excluded from queries

**RetentionPolicy** (5 policies):
- `PERMANENT` — ORGANIZATIONAL only
- `LONG_TERM` — 365 days (SKILL, THREAT_INTEL, PLAYBOOK)
- `MEDIUM_TERM` — 90 days (INVESTIGATION, DECISION)
- `SHORT_TERM` — 30 days (working memory)
- `CUSTOM` — Explicit expires_at date

**MemoryScope** (4 scopes):
- `GLOBAL` — All agents, all tenants
- `ORGANIZATIONAL` — One tenant only
- `AGENT` — Private to one agent
- `SESSION` — Lives during one task only

**SearchStrategy** (4 strategies):
- `STRUCTURED` — Implemented in Step 3 (filter by type/tags/scope)
- `SEMANTIC` — Step 4 (Qdrant vector similarity)
- `KEYWORD` — Step 4 (PostgreSQL full-text)
- `HYBRID` — Step 4 (semantic + keyword combined)

### 2. models.py — 6 Pydantic v2 Schemas

**MemoryMetadata** (Frozen: Identity):
```
- memory_id (UUID, default uuid4)
- memory_type (MemoryType)
- title (3–256 chars)
- scope (MemoryScope, default ORGANIZATIONAL)
- status (MemoryStatus, default ACTIVE)
- retention_policy (RetentionPolicy, default MEDIUM_TERM)
- expires_at (optional, for CUSTOM policy)
- source_agent_id (optional, creating agent)
- source_decision_id (optional, ★ TRACE LINK 1)
- source_tool_execution_id (optional, ★ TRACE LINK 2)
- organization_id (optional, tenant scope)
- tags (List[str], deduplicated)
- confidence (0.0–1.0, reliability)
- importance_score (0.0–1.0, severity weight, ★ HIGHEST RANKING WEIGHT)
- related_memory_ids (List[UUID], knowledge graph seeds)
- access_count (int, retrieval frequency)
- last_accessed_at (optional)
- created_at (UTC)
- updated_at (UTC)
```

**MemoryContent** (Payload):
```
- raw (Dict[str, Any]) — Original unstructured content
- structured (Dict[str, Any]) — Normalized queryable fields
- summary (str) — One-paragraph synthesis
- key_facts (List[str]) — Bullet-point facts
- embedding_id (optional) — Reference to Qdrant vector (null until Step 4)
```

**MemoryRecord** (Complete Unit):
```
- metadata: MemoryMetadata (frozen)
- content: MemoryContent (mutable)
```

**MemorySearchQuery** (Search Input):
```
- query_text (str)
- strategy (SearchStrategy, default STRUCTURED)
- memory_types (optional, filter)
- scope (optional, filter)
- organization_id (optional, filter)
- tags (optional, AND logic)
- min_confidence (0.0–1.0, filter)
- min_importance (0.0–1.0, filter)
- limit (1–100, default 10)
- offset (pagination)
- requesting_agent_id (optional)
```

**MemorySearchResult** (Search Output):
```
- records (List[MemoryRecord], auto-ranked)
- total (int, total matches)
- query (MemorySearchQuery, original)
- strategy_used (SearchStrategy)
- search_time_ms (float)
```

**MemoryStoreRequest** (Store Input):
```
- memory_type (MemoryType)
- title (str)
- content (MemoryContent)
- scope (MemoryScope, default ORGANIZATIONAL)
- retention_policy (RetentionPolicy, default MEDIUM_TERM)
- tags (List[str])
- confidence (0.0–1.0)
- importance_score (0.0–1.0, default 0.5)
- related_memory_ids (List[UUID], default [])
- source_agent_id (optional)
- source_decision_id (optional, ★ TRACE LINK)
- source_tool_execution_id (optional, ★ TRACE LINK)
- organization_id (optional)
- expires_at (optional)
```

### 3. backend.py — Storage Abstraction & InMemory Implementation

**AbstractStorageBackend** (Interface):
```
async store(record: MemoryRecord) -> MemoryRecord
async retrieve(memory_id: UUID) -> Optional[MemoryRecord]
async update(memory_id: UUID, updates: Dict) -> MemoryRecord
async delete(memory_id: UUID, hard_delete: bool) -> None
async search(query: MemorySearchQuery) -> MemorySearchResult
async increment_access_count(memory_id: UUID) -> None
async get_expired_memories() -> List[MemoryRecord]
async health_check() -> Dict[str, bool]
```

**InMemoryBackend** (Concrete Implementation, Step 3 Only):
- Dict-based storage: `Dict[UUID, MemoryRecord]`
- asyncio.Lock for thread-safe access
- STRUCTURED search only (filters by type, scope, tags, organization, confidence, importance)
- Raises `NotImplementedError` for SEMANTIC, KEYWORD, HYBRID strategies with message:
  ```
  "Requires QdrantBackend — available in Phase 2 Step 4"
  ```
- Retention policy enforcement (calculates expiry date based on policy)
- Soft delete support (marks status as DELETED)
- Structured health check

### 4. manager.py — MemoryManager Orchestrator

**Ranking Weights**:
```python
RANKING_WEIGHTS = {
    "confidence": 0.30,
    "importance_score": 0.35,  # HIGHEST: Critical incidents always surface
    "recency": 0.20,
    "access": 0.15
}
```

**Ranking Formula** (in `rank_memories()`):
```
score = (confidence × 0.30)
      + (importance_score × 0.35)
      + (recency_score × 0.20)
      + (access_score × 0.15)

where:
  recency_score = 1.0 / (1.0 + age_in_days)
  access_score = min(access_count / 100.0, 1.0)
```

**Design Rationale**:
- `importance_score` at 0.35 ensures critical memories (ransomware 0.95) surface above routine noise (failed login 0.2) regardless of recency or frequency
- `recency_score` uses exponential decay (1/(1+days)) so recent investigations have higher score but older ones don't drop to zero
- `access_score` capped at 100 accesses so frequently-retrieved memories get boost but don't dominate
- `confidence` ensures reliable memories are preferred over speculative ones

**Core Methods**:
```
async store_memory(request: MemoryStoreRequest) -> MemoryRecord
async retrieve_memory(memory_id: UUID) -> Optional[MemoryRecord]
  └─ Increments access_count automatically

async update_memory(memory_id: UUID, updates: Dict) -> MemoryRecord
async delete_memory(memory_id: UUID, hard_delete: bool) -> None

async search_memory(query: MemorySearchQuery) -> MemorySearchResult
  └─ Auto-ranks results by score
  └─ Only STRUCTURED strategy in Step 3

async rank_memories(records: List[MemoryRecord]) -> List[MemoryRecord]
  └─ Computes scores, sorts descending, returns ranked
```

**Typed Convenience Methods** (Self-documenting):
```
async store_investigation(...) -> MemoryRecord
async store_decision(...) -> MemoryRecord
async store_skill(...) -> MemoryRecord
async store_playbook(...) -> MemoryRecord
async store_org_fact(...) -> MemoryRecord
async store_threat_intel(...) -> MemoryRecord
```

**Lifecycle**:
```
async expire_memories() -> int
  └─ Marks expired memories based on retention policy
  └─ Returns count of expired records

async get_stats() -> Dict[str, Any]
  └─ Returns backend health + ranking weights

async _schedule_embedding(record: MemoryRecord) -> None
  └─ Step 3: Logs debug message (no-op)
  └─ Step 4: Calls Qdrant to generate embeddings
```

### 5. schemas/memory.py — API Layer

Future REST endpoints (not wired in Step 3):
- `CreateMemoryRequest` / `CreateMemoryResponse`
- `UpdateMemoryRequest` / `UpdateMemoryResponse`
- `SearchMemoryRequest` / `SearchMemoryResponse`
- `MemoryStatsResponse`

---

## Integration Roadmap

### Phase 2 Step 3 (Current)
✓ Types, models, AbstractStorageBackend, InMemoryBackend
✓ MemoryManager CRUD and STRUCTURED search
✓ Ranking formula with 4-factor composite score
✓ Knowledge graph seeds via related_memory_ids
✓ Full trace chain (decision_id → tool_execution_id → memory_id)

### Phase 2 Step 4 (Next)
⏳ PostgreSQLBackend (persistence, retention, audit trail)
⏳ QdrantBackend (vector embeddings, SEMANTIC/KEYWORD/HYBRID search)
⏳ Background expiry scheduler
⏳ Knowledge graph traversal
⏳ REST API endpoints

### Phase 3 (Future)
⏳ Learning & Feedback Engine (decision quality assessment)
⏳ Outcome linking (decision → real-world result)
⏳ Agent retraining based on past decisions
⏳ Layer 8 autonomous playbook generation

---

## Data Flow Examples

### Example 1: Store Investigation Memory

```python
# 1. Red Team agent detects lateral movement (Phase 2 Step 1)
decision = await agent_registry.register_decision("investigate_lateral_movement")
# → decision_id = "DEC-001"

# 2. Agent executes recon tool (Phase 2 Step 2)
result = await nmap_tool.execute(request)
# → tool_execution_id = "TOOL-101"

# 3. Tool result stored in memory (Phase 2 Step 3 — THIS STEP)
memory = await memory_manager.store_investigation(
    title="PowerShell lateral movement on DC01",
    content=MemoryContent(
        raw={"nmap_output": "..."},
        structured={"target": "DC01", "method": "PSExec"},
        summary="Lateral movement via PowerShell remoting detected and blocked",
        key_facts=["Attacker: 1.2.3.4", "Method: PSExec", "Blocked by EDR"]
    ),
    tags=["lateral-movement", "windows", "remediated"],
    confidence=0.95,
    importance_score=0.8,
    source_decision_id="DEC-001",          # ← TRACE LINK 1
    source_tool_execution_id="TOOL-101",   # ← TRACE LINK 2
    organization_id="acme-corp"
)
# → memory_id = "MEM-999"

# 4. Phase 3+ Learning: Link outcome to decision
# Query: SELECT * FROM decisions WHERE id = "DEC-001"
#        JOIN tool_executions WHERE id = "TOOL-101"
#        JOIN memories WHERE id = "MEM-999"
#        → Outcome: "Decision was correct, incident remediated"
#        → Feedback: "Agent acted well, reinforce pattern"
```

### Example 2: Search and Rank

```python
# Blue Team agent searching for similar incidents
result = await memory_manager.search_memory(MemorySearchQuery(
    query_text="lateral movement",
    strategy=SearchStrategy.STRUCTURED,
    memory_types=[MemoryType.INVESTIGATION, MemoryType.SKILL],
    scope=MemoryScope.ORGANIZATIONAL,
    tags=["windows"],
    min_importance=0.5,
    organization_id="acme-corp"
))

# Results auto-ranked by formula:
# 1. Critical incident (importance=0.95) from yesterday (recency=0.99) → score ~0.85
# 2. Similar incident (importance=0.8) from last month (recency=0.96) → score ~0.84
# 3. Generic playbook (importance=0.7) from 6mo ago (recency=0.86) → score ~0.78
#
# Agent sees most relevant memory first (by importance then recency)
```

### Example 3: Knowledge Graph Seeding

```python
# Store LSASS dump investigation
lsass_memory = await memory_manager.store_investigation(
    title="LSASS dump detected via Volatility",
    content=content,
    tags=["lsass", "memory-dump"],
    ...
)

# Store credential theft playbook
playbook_memory = await memory_manager.store_playbook(
    title="Credential Theft Response Playbook v1",
    content=playbook_content,
    tags=["creds", "incident-response"],
    ...
)

# Store Mimikatz investigation, linking both
mimikatz_memory = await memory_manager.store_investigation(
    title="Mimikatz attack on production domain",
    content=mimikatz_content,
    tags=["mimikatz", "lateral-movement"],
    related_memory_ids=[
        lsass_memory.metadata.memory_id,
        playbook_memory.metadata.memory_id
    ],  # ← Links to related memories
    ...
)

# Phase 4: Knowledge graph traversal
# Query: "Get all memories related to Mimikatz"
# → Returns: Mimikatz incident, LSASS memory, Credential Theft playbook
# → Agent can follow chain: "Oh, I've seen this before, use playbook X"
```

---

## Design Decisions

### 1. Immutable Metadata
MemoryMetadata is frozen (ConfigDict frozen=True). Once created, identity never changes. This prevents accidental corruption and makes concurrent access safer.

### 2. importance_score Highest Weight
At 0.35 (vs confidence 0.30, recency 0.20, access 0.15), importance ensures critical incidents always surface. A ransomware alert (0.95) will always rank above a failed login (0.2) even if the login is more recent or accessed more frequently.

### 3. Soft Delete by Default
Marks status as DELETED but keeps record for audit trail. Hard delete available for compliance.

### 4. Related Memory IDs for Knowledge Graph
`related_memory_ids` field seeds the future knowledge graph. In Step 4, traversing these links enables "have you seen this pattern before?"

### 5. Search Strategy Abstraction
Different strategies for different use cases:
- STRUCTURED (Step 3): Fast, simple filters
- SEMANTIC (Step 4): "Find incidents similar in meaning"
- KEYWORD (Step 4): "Find exact phrase matches"
- HYBRID (Step 4): Combine semantic + keyword

### 6. _schedule_embedding() Hook
Fixed signature now, implemented in Step 4. Allows Step 3 to run without Qdrant while Step 4 plugs in without changing MemoryManager.

---

## Future Integration Points

### Phase 2 Step 4: Storage Backends
- PostgreSQLBackend: Persistence, retention, audit trail
- QdrantBackend: Vector embeddings, semantic search
- Implement remaining SearchStrategy values

### Phase 3: Learning Engine
- Outcome linking: Link decisions to real-world results
- Quality assessment: "Was the decision correct?"
- Agent retraining: "Improve based on past decisions"
- Feedback loop: decision_id → tool_execution_id → memory_id → outcome

---

## Summary

The Memory Manager is the **storage abstraction layer** connecting Agent Registry and Tool Manager:

- **Input**: Agents make decisions, tools report results
- **Processing**: Score, rank, store with full traceability
- **Output**: Retrieve ranked memories for future decisions
- **Foundation**: Enables Phase 3+ learning and feedback

**Trace Chain**: decision_id → tool_execution_id → memory_id → (Phase 3+) outcome → agent retraining

**Ranking** ensures critical memories always surface, preventing important lessons from being buried by noise.

Ready for Phase 2 Step 4: PostgreSQL + Qdrant storage integration.
