<!-- filepath: backend/app/memory/QUICK_REFERENCE.md -->

# Memory Manager Framework — Quick Reference

## 5-Minute Overview

**What**: Long-term memory system for agents. Every investigation, decision, tool execution, and organizational fact is stored, ranked, and retrievable.

**Why**: Agents get smarter by recalling what worked before. This is the foundation for Phase 3+ learning and feedback.

**Architecture**:
```
Agent/Tool Manager
  ↓
MemoryManager (abstraction layer)
  ↓
InMemoryBackend (Step 3, dict-based)
  ↓
PostgreSQL + Qdrant (Step 4)
```

---

## Full Trace Chain

```
Agent Decision
  └── decision_id = "DEC-55"
      └── Tool Execution
          └── tool_execution_id = "TOOL-101"
              └── Memory Stored
                  └── memory_id = "MEM-999"
                      ├── source_decision_id = "DEC-55"
                      ├── source_tool_execution_id = "TOOL-101"
                      └── Ranked by: confidence, importance, recency, access
```

## Ranking Formula

```
score = (confidence × 0.30)
      + (importance_score × 0.35)
      + (recency_score × 0.20)
      + (access_score × 0.15)

where:
  recency_score = 1.0 / (1.0 + age_in_days)
  access_score = min(access_count / 100.0, 1.0)
```

**Key**: `importance_score` has highest weight (0.35). Critical memories (ransomware at 0.95) always surface above routine noise (failed login at 0.2) regardless of recency or frequency.

---

## Key Concepts

### MemoryType
- `INVESTIGATION` — Full incident: logs, findings, root cause, outcome (90-day retention)
- `DECISION` — Agent reasoning snapshot: what was decided, what happened (90-day)
- `SKILL` — Reusable workflow: tools used, sequence, success rate (365-day)
- `PLAYBOOK` — Incident response template (365-day, org-scoped)
- `ORGANIZATIONAL` — Persistent tenant facts (permanent, never expires)
- `THREAT_INTEL` — Enriched IOC/actor/campaign records (365-day)

### MemoryScope
- `GLOBAL` — Platform-level, visible to all agents across all tenants
- `ORGANIZATIONAL` — Tenant-scoped
- `AGENT` — Private to one agent
- `SESSION` — Lives only during one task

### SearchStrategy
- `STRUCTURED` — Filter by type/scope/tags/confidence (InMemoryBackend supports this)
- `SEMANTIC` — Vector similarity (Qdrant, Step 4)
- `KEYWORD` — Text match (PostgreSQL, Step 4)
- `HYBRID` — Semantic + keyword (Step 4)

---

## Usage Pattern

### 1. Store an Investigation Memory
```python
manager = MemoryManager(backend=InMemoryBackend())

content = MemoryContent(
    raw={"logs": [...], "findings": [...]},
    structured={"severity": "high", "hosts": ["DC01"]},
    summary="PowerShell lateral movement on DC01, remediated",
    key_facts=["Lateral movement via PSExec", "Attacker: 1.2.3.4"]
)

memory = await manager.store_investigation(
    title="PowerShell Lateral Movement — DC01",
    content=content,
    tags=["lateral-movement", "windows", "pshell"],
    source_decision_id="decide-123",
    source_tool_execution_id="tool-456",
    organization_id="acme-corp"
)
```

### 2. Search Memories
```python
query = MemorySearchQuery(
    query_text="lateral movement",
    strategy=SearchStrategy.STRUCTURED,
    memory_types=[MemoryType.INVESTIGATION, MemoryType.SKILL],
    tags=["windows"],
    min_importance=0.5
)

result = await manager.search_memory(query)
# Results auto-ranked by score (importance × 0.35, plus other factors)
```

### 3. Store a Decision
```python
memory = await manager.store_decision(
    title="Alert escalation → true positive confirmed",
    content=content,
    confidence=0.87,
    source_decision_id="decide-789",
    source_agent_id=agent_id
)
```

---

## Retention Policies

| Policy | Duration | Use Cases |
|--------|----------|-----------|
| PERMANENT | Forever | ORGANIZATIONAL memories |
| LONG_TERM | 365 days | SKILL, THREAT_INTEL, PLAYBOOK |
| MEDIUM_TERM | 90 days | INVESTIGATION, DECISION |
| SHORT_TERM | 30 days | Working memory, temporary facts |
| CUSTOM | Custom | Explicit expires_at date |

---

## Knowledge Graph Seeds

Every memory can link to related memories via `related_memory_ids`:

```python
# Mimikatz investigation links to LSASS and credential theft
memory = await manager.store_investigation(
    title="Mimikatz attack detected",
    content=content,
    related_memory_ids=[
        lsass_memory_id,      # Related investigation
        cred_theft_skill_id   # Reusable skill
    ]
)
```

In Phase 2 Step 4, these links will be traversed to build a knowledge graph: "Similar to past incident X, recommend playbook Y."

---

## API Schemas (Future REST Endpoints)

POST `/memories`
```json
{
  "memory_type": "investigation",
  "title": "...",
  "content": {...},
  "tags": ["..."],
  "confidence": 0.95
}
```

GET `/memories?query_text=lateral&memory_types=investigation&limit=10`

---

## Integration Points

| Component | How it uses Memory Manager |
|-----------|---------------------------|
| **Agent Registry** | Agents call `store_decision()` after every task |
| **Tool Manager** | Tool results passed to `store_investigation()` with `tool_execution_id` link |
| **Orchestrator** | Calls `search_memory()` before routing — "Have we seen this before?" |
| **Red Team Agent** | Stores recon findings as INVESTIGATION |
| **DFIR Agent** | Retrieves SKILL and PLAYBOOK memories for workflows |
| **Threat Intel Agent** | Stores enriched IOCs as THREAT_INTEL |
| **Playbook Engine** | Reads/writes PLAYBOOK memories |
| **Org Admin API** | Writes ORGANIZATIONAL facts with PERMANENT retention |

---

## Phase 4 Integration Hooks

These are called but stubbed in Step 3:

- `_schedule_embedding()` — Qdrant generates vector embeddings
- `search(...strategy=SEMANTIC)` — QdrantBackend performs vector search
- `search(...strategy=KEYWORD)` — PostgreSQLBackend performs FTS
- `expire_memories()` — Background cleanup of expired records

---

## Cheat Sheet

```python
# Create manager with in-memory backend
manager = MemoryManager(backend=InMemoryBackend())

# CRUD
memory = await manager.store_memory(request)
memory = await manager.retrieve_memory(memory_id)
memory = await manager.update_memory(memory_id, {"tags": [...]})
await manager.delete_memory(memory_id, hard_delete=False)

# Search
result = await manager.search_memory(query)

# Rank
ranked = await manager.rank_memories(records)

# Convenience methods
await manager.store_investigation(...)
await manager.store_decision(...)
await manager.store_skill(...)
await manager.store_playbook(...)
await manager.store_org_fact(...)
await manager.store_threat_intel(...)

# Lifecycle
expired_count = await manager.expire_memories()
stats = await manager.get_stats()
```

---

For detailed API reference, see `ARCHITECTURE.md`.
