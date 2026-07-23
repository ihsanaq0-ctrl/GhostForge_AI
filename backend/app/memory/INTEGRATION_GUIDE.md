<!-- filepath: backend/app/memory/INTEGRATION_GUIDE.md -->

# Memory Manager — Integration Guide

## Quick Start (5 Steps)

### Step 1: Import and Initialize

```python
from app.memory.manager.manager import MemoryManager
from app.memory.storage.backend import InMemoryBackend

# Step 3: Use InMemoryBackend (dict-based, no external deps)
backend = InMemoryBackend()
memory_manager = MemoryManager(backend)

# Step 4+: Swap backends without changing manager
# from app.memory.storage.backend import PostgreSQLBackend, QdrantBackend
# backend = PostgreSQLBackend(...)
# memory_manager = MemoryManager(backend)
```

### Step 2: Store a Memory

```python
from app.memory.base.types import MemoryType, MemoryScope, RetentionPolicy
from app.memory.base.models import MemoryContent, MemoryStoreRequest

investigation = await memory_manager.store_investigation(
    title="SQL Injection vulnerability in /admin/login",
    content=MemoryContent(
        raw={
            "url": "/admin/login",
            "payload": "admin' OR '1'='1",
            "response": "200 OK, user logged in"
        },
        structured={
            "vulnerability_type": "SQLi",
            "affected_endpoint": "/admin/login",
            "severity": "CRITICAL",
            "status": "REMEDIATED"
        },
        summary="SQL injection in login endpoint allowed unauthenticated access. Fixed via parameterized queries.",
        key_facts=[
            "Endpoint: /admin/login",
            "Method: POST",
            "Vulnerable parameter: username",
            "Fix: Parameterized query + input validation",
            "Status: REMEDIATED"
        ]
    ),
    tags=["sqli", "web", "authentication", "critical"],
    confidence=0.98,  # High confidence, reproduced 5 times
    importance_score=0.92,  # Critical vulnerability
    organization_id="acme-corp"
)
# → memory.metadata.memory_id generated automatically
```

### Step 3: Search and Retrieve

```python
from app.memory.base.models import MemorySearchQuery
from app.memory.base.types import SearchStrategy

# Search for similar vulnerabilities
result = await memory_manager.search_memory(MemorySearchQuery(
    query_text="SQL injection",
    strategy=SearchStrategy.STRUCTURED,
    memory_types=[MemoryType.INVESTIGATION],
    tags=["sqli"],
    min_importance=0.7,
    organization_id="acme-corp",
    limit=5
))

# Results auto-ranked by importance, recency, confidence, access frequency
for record in result.records:
    print(f"Score: {record.metadata.importance_score}")
    print(f"Title: {record.metadata.title}")
    print(f"Facts: {record.content.key_facts}")
```

### Step 4: Link Memories (Knowledge Graph)

```python
# Store finding 1: LSASS dump detected
lsass = await memory_manager.store_investigation(...)

# Store finding 2: Credential theft playbook
playbook = await memory_manager.store_playbook(...)

# Store finding 3: Mimikatz attack, linking both
mimikatz = await memory_manager.store_investigation(
    title="Mimikatz lateral movement",
    content=...,
    related_memory_ids=[
        lsass.metadata.memory_id,
        playbook.metadata.memory_id
    ]
)

# Phase 4+: Traverse the graph
# "Show me all memories related to Mimikatz"
# → Returns: Mimikatz incident + linked LSASS + linked playbook
```

### Step 5: Full Trace Chain (Agents + Tools)

```python
# 1. Agent makes decision (Phase 2 Step 1)
decision_id = "DEC-12345"

# 2. Agent executes tool (Phase 2 Step 2)
tool_execution_id = "TOOL-67890"

# 3. Store result with full trace links
result = await memory_manager.store_investigation(
    title="...",
    content=...,
    source_agent_id=agent_id,
    source_decision_id=decision_id,      # ← Link to agent decision
    source_tool_execution_id=tool_execution_id,  # ← Link to tool result
    organization_id="acme-corp"
)

# Phase 3+: Query the chain
# SELECT * FROM decisions WHERE id = "DEC-12345"
# → JOIN tool_executions WHERE source_decision_id = "DEC-12345"
# → JOIN memories WHERE source_decision_id = "DEC-12345"
# → Outcome assessment: "Was this decision correct?"
# → Feedback: Agent learns from past decisions
```

---

## API Reference

### MemoryManager.store_memory(request: MemoryStoreRequest) → MemoryRecord

**Purpose**: Store any type of memory with full metadata.

**Parameters**:
- `memory_type` (MemoryType): Type of memory (INVESTIGATION, DECISION, SKILL, etc.)
- `title` (str): 3–256 character title
- `content` (MemoryContent): Payload with raw/structured/summary
- `scope` (MemoryScope, optional): Default ORGANIZATIONAL
- `retention_policy` (RetentionPolicy, optional): Default MEDIUM_TERM (90 days)
- `tags` (List[str]): Search tags (deduped)
- `confidence` (float): 0.0–1.0, how reliable
- `importance_score` (float): 0.0–1.0, severity (0.95 for critical, 0.2 for routine)
- `related_memory_ids` (List[UUID], optional): Knowledge graph links
- `source_agent_id` (UUID, optional): Creating agent
- `source_decision_id` (str, optional): Decision that triggered this
- `source_tool_execution_id` (str, optional): Tool execution that created this
- `organization_id` (str, optional): Tenant scope

**Returns**: MemoryRecord with generated memory_id, timestamps

**Throws**: MemoryManagerError on validation failure

**Example**:
```python
record = await memory_manager.store_memory(MemoryStoreRequest(
    memory_type=MemoryType.INVESTIGATION,
    title="Ransomware incident — client ABC",
    content=MemoryContent(raw={...}, structured={...}, summary="...", key_facts=[...]),
    tags=["ransomware", "critical", "contained"],
    confidence=0.99,
    importance_score=0.95,
    organization_id="client-abc"
))
```

### MemoryManager.retrieve_memory(memory_id: UUID) → Optional[MemoryRecord]

**Purpose**: Get a single memory by ID. Auto-increments access_count.

**Parameters**:
- `memory_id` (UUID): Exact memory ID

**Returns**: MemoryRecord or None if not found

**Side Effects**: Increments access_count and last_accessed_at

**Example**:
```python
record = await memory_manager.retrieve_memory(UUID("abc-123"))
if record:
    print(f"Accessed {record.metadata.access_count} times")
```

### MemoryManager.search_memory(query: MemorySearchQuery) → MemorySearchResult

**Purpose**: Find memories matching filters. Only STRUCTURED strategy in Step 3.

**Parameters**:
- `query_text` (str): Free-form search (unused in STRUCTURED, prepared for Step 4)
- `strategy` (SearchStrategy): STRUCTURED (Step 3) or SEMANTIC/KEYWORD/HYBRID (Step 4+)
- `memory_types` (List[MemoryType], optional): Filter by type
- `scope` (MemoryScope, optional): Filter by scope
- `organization_id` (str, optional): Tenant filter
- `tags` (List[str], optional): AND logic (all tags must match)
- `min_confidence` (float): Filter results by confidence
- `min_importance` (float): Filter results by importance
- `limit` (int): 1–100, default 10
- `offset` (int): Pagination
- `requesting_agent_id` (UUID, optional): For audit/authorization

**Returns**: MemorySearchResult with auto-ranked records

**Throws**: NotImplementedError if strategy is SEMANTIC/KEYWORD/HYBRID in Step 3

**Example**:
```python
results = await memory_manager.search_memory(MemorySearchQuery(
    query_text="lateral movement",  # For Step 4+
    strategy=SearchStrategy.STRUCTURED,
    memory_types=[MemoryType.INVESTIGATION, MemoryType.SKILL],
    scope=MemoryScope.ORGANIZATIONAL,
    tags=["windows", "active-directory"],
    min_importance=0.6,
    organization_id="acme-corp",
    limit=10
))

print(f"Found {results.total} results, returned {len(results.records)}")
for record in results.records:
    print(f"• {record.metadata.title} (score: {record.metadata.importance_score})")
```

### MemoryManager.update_memory(memory_id: UUID, updates: Dict) → MemoryRecord

**Purpose**: Update mutable fields (cannot change memory_id, type, created_at).

**Parameters**:
- `memory_id` (UUID): Which memory to update
- `updates` (Dict): Mutable fields — status, tags, confidence, importance_score, etc.

**Returns**: Updated MemoryRecord

**Throws**: MemoryManagerError if memory not found or fields are immutable

**Example**:
```python
updated = await memory_manager.update_memory(
    memory_id=UUID("abc-123"),
    updates={
        "status": MemoryStatus.ARCHIVED,
        "confidence": 0.99,  # Increased after verification
        "tags": ["remediated", "verified"]
    }
)
```

### MemoryManager.delete_memory(memory_id: UUID, hard_delete: bool = False) → None

**Purpose**: Soft or hard delete a memory.

**Parameters**:
- `memory_id` (UUID): Which memory to delete
- `hard_delete` (bool): True = permanent remove, False = mark DELETED (default)

**Throws**: MemoryManagerError if memory not found

**Example**:
```python
# Soft delete (default, keeps audit trail)
await memory_manager.delete_memory(UUID("abc-123"))

# Hard delete (permanent removal, compliance)
await memory_manager.delete_memory(UUID("abc-123"), hard_delete=True)
```

### MemoryManager.rank_memories(records: List[MemoryRecord]) → List[MemoryRecord]

**Purpose**: Rank records by composite score. Called automatically in search().

**Ranking Formula**:
```
score = (confidence × 0.30)
      + (importance_score × 0.35)  ← Highest weight
      + (recency_score × 0.20)
      + (access_score × 0.15)

where:
  recency_score = 1.0 / (1.0 + age_in_days)
  access_score = min(access_count / 100.0, 1.0)
```

**Parameters**:
- `records` (List[MemoryRecord]): Unsorted records

**Returns**: Sorted list by score (highest first)

**Example**:
```python
ranked = await memory_manager.rank_memories(records)
# Record 1: ransomware incident (score=0.85)
# Record 2: similar incident (score=0.72)
# Record 3: generic playbook (score=0.61)
```

### MemoryManager.store_investigation(...) → MemoryRecord

**Typed convenience method** for INVESTIGATION memories.

**Signature**:
```python
async def store_investigation(
    self,
    title: str,
    content: MemoryContent,
    tags: List[str],
    confidence: float,
    importance_score: float = 0.5,
    organization_id: Optional[str] = None,
    source_agent_id: Optional[UUID] = None,
    source_decision_id: Optional[str] = None,
    source_tool_execution_id: Optional[str] = None,
    related_memory_ids: List[UUID] = None,
    retention_policy: RetentionPolicy = RetentionPolicy.MEDIUM_TERM
) -> MemoryRecord
```

**Example**:
```python
record = await memory_manager.store_investigation(
    title="Buffer overflow in /api/upload",
    content=MemoryContent(...),
    tags=["bufferov", "memory-corruption"],
    confidence=0.95,
    importance_score=0.88,
    organization_id="acme-corp",
    source_decision_id="DEC-99"
)
```

### MemoryManager.store_decision(...) → MemoryRecord

**Typed convenience method** for DECISION memories (agent reasoning snapshots).

**Example**:
```python
record = await memory_manager.store_decision(
    title="Escalate alert — confidence 0.87, high risk",
    content=MemoryContent(...),
    tags=["escalation", "high-risk"],
    confidence=0.87,
    importance_score=0.7,
    source_agent_id=red_team_agent_id
)
```

### MemoryManager.store_skill(...) → MemoryRecord

**Typed convenience method** for SKILL memories (reusable workflows).

**LONG_TERM retention** (365 days).

**Example**:
```python
record = await memory_manager.store_skill(
    title="Credential dump via Mimikatz",
    content=MemoryContent(
        summary="Reliable workflow: download Mimikatz, lsass dump, parse output",
        key_facts=[...]
    ),
    tags=["mimikatz", "credentials"],
    confidence=0.99,
    importance_score=0.8  # Useful reference workflow
)
```

### MemoryManager.store_org_fact(...) → MemoryRecord

**Typed convenience method** for ORGANIZATIONAL memories (persistent tenant facts).

**PERMANENT retention** (never expires).

**Example**:
```python
record = await memory_manager.store_org_fact(
    title="Acme Corp security infrastructure",
    content=MemoryContent(
        structured={
            "siems": ["Wazuh", "Splunk"],
            "edrs": ["CrowdStrike"],
            "incident_contact": "security@acme.com",
            "ir_vendor": "Mandiant"
        },
        summary="Enterprise security posture: SIEM + EDR + IR vendor on retainer"
    ),
    tags=["infrastructure", "contacts"],
    confidence=1.0,
    importance_score=0.9,
    organization_id="acme-corp"
)
```

### MemoryManager.store_threat_intel(...) → MemoryRecord

**Typed convenience method** for THREAT_INTEL memories (IOC/actor/campaign records).

**LONG_TERM retention** (365 days).

**Example**:
```python
record = await memory_manager.store_threat_intel(
    title="APT29 infrastructure IP 1.2.3.4",
    content=MemoryContent(
        structured={
            "ioc_type": "IP",
            "ioc_value": "1.2.3.4",
            "threat_actor": "APT29",
            "confidence": "HIGH",
            "first_seen": "2024-01-15",
            "last_seen": "2024-03-20"
        },
        key_facts=["Used in Midnight Blizzard campaign", "Used in healthcare targets"]
    ),
    tags=["apt29", "infrastructure", "ioc"],
    confidence=0.98,
    importance_score=0.85
)
```

### MemoryManager.expire_memories() → int

**Purpose**: Mark expired memories based on retention policy. Returns count.

**Usage**: Called by background scheduler (not wired in Step 3, wired in Step 4).

**Returns**: Number of expired records

**Example**:
```python
# Typically called by background job in Step 4
expired_count = await memory_manager.expire_memories()
logger.info(f"Expired {expired_count} memories")
```

### MemoryManager.get_stats() → Dict[str, Any]

**Purpose**: Health check and statistics.

**Returns**: Dict with backend stats and ranking weights

**Example**:
```python
stats = await memory_manager.get_stats()
print(stats)
# {
#   "total_memories": 1024,
#   "by_type": {"INVESTIGATION": 512, "SKILL": 256, ...},
#   "by_status": {"ACTIVE": 900, "ARCHIVED": 124, ...},
#   "ranking_weights": {"confidence": 0.30, "importance_score": 0.35, ...},
#   "backend_type": "InMemoryBackend"
# }
```

---

## Integration Patterns

### Pattern 1: Agent Decision → Tool Execution → Memory

```python
# 1. Agent makes decision
agent_id = UUID("...")
decision_id = "DEC-12345"

# 2. Agent executes tool
tool_execution = await tool_manager.execute(
    capability=AgentCapability.VULNERABILITY_SCAN,
    payload={"target": "10.0.0.5"}
)
# → tool_execution_id = "TOOL-67890"

# 3. Store findings in memory
memory = await memory_manager.store_investigation(
    title="Critical RCE in OpenSSL — CVE-2024-1234",
    content=MemoryContent(
        raw=tool_execution.output,
        structured={...},
        summary="...",
        key_facts=[...]
    ),
    tags=["rce", "critical"],
    confidence=tool_execution.confidence,
    importance_score=0.95,
    source_agent_id=agent_id,
    source_decision_id=decision_id,
    source_tool_execution_id=tool_execution.tool_execution_id,
    organization_id="client-abc"
)

# Phase 3+: Query the chain to assess decision quality
# decision_id → tool_execution_id → memory_id → outcome
```

### Pattern 2: Playbook-Driven Investigation

```python
# 1. Search for similar incidents
similar = await memory_manager.search_memory(MemorySearchQuery(
    query_text="ransomware",
    tags=["contained"],
    min_importance=0.8,
    organization_id="acme-corp"
))

# 2. Get linked playbook
if similar.records:
    incident = similar.records[0]
    playbook_ids = incident.metadata.related_memory_ids
    
    playbooks = await asyncio.gather(*[
        memory_manager.retrieve_memory(pid) for pid in playbook_ids
    ])
    
    # 3. Execute playbook workflow
    for playbook in playbooks:
        if playbook.metadata.memory_type == MemoryType.PLAYBOOK:
            steps = playbook.content.structured["steps"]
            for step in steps:
                await execute_step(step)
```

### Pattern 3: Importance-Aware Incident Response

```python
# Search high-importance incidents only
critical = await memory_manager.search_memory(MemorySearchQuery(
    memory_types=[MemoryType.INVESTIGATION],
    min_importance=0.8,  # Only critical/high incidents
    organization_id="acme-corp",
    limit=5
))

# Results ranked by importance first
# Ransomware incident (0.95) surfaces before
# Failed login attempt (0.2) even if more recent
for record in critical.records:
    print(f"Handle priority: {record.metadata.title}")
```

### Pattern 4: Audit Trail (Full Trace Chain)

```python
# Given a decision, find all related memories
decision_id = "DEC-55"

# Step 1: Find tool executions that came from this decision
tool_execs = await tool_manager.find_by_decision(decision_id)

# Step 2: Find memories from those tool executions
memories = []
for tool_exec in tool_execs:
    mem = await memory_manager.search_memory(MemorySearchQuery(
        query_text="",  # Empty query
        # Filter by source_tool_execution_id (would need custom backend method)
        # For now, search by tags from the tool execution
    ))
    memories.extend(mem.records)

# Step 3: Audit report
report = f"""
Decision: {decision_id}
├─ Tool executions: {len(tool_execs)}
├─ Memories created: {len(memories)}
└─ Outcome: {"Success" if all(m.metadata.confidence > 0.8) else "Review"}
"""
print(report)
```

---

## Best Practices

### 1. Always Set importance_score Appropriately

- **0.95+**: Ransomware, data breach, critical RCE
- **0.8–0.95**: Important findings (lateral movement, privilege escalation)
- **0.5–0.8**: Moderate findings (misconfiguration, weak crypto)
- **0.2–0.5**: Routine findings (failed login, info disclosure)
- **0.0–0.2**: Noise (connection timeouts, log spam)

High importance ensures critical memories surface regardless of age/frequency.

### 2. Use Tags Consistently

Define organizational tag taxonomy:

```python
# Good
tags = ["sqli", "web", "authentication", "remediated"]

# Avoid
tags = ["vulntype1", "area2", "status3"]
```

Consistent tags enable better search filtering and knowledge graph traversal.

### 3. Set Confidence Based on Evidence Strength

- **0.95+**: Reproduced 5+ times, multiple tools agree, exploit confirmed
- **0.8–0.95**: Reproduced 2–4 times, manual verification
- **0.5–0.8**: Single reproduction, tool chain agrees
- **<0.5**: Single tool only, unverified

Low confidence on uncertain findings prevents misleading future agents.

### 4. Link Related Memories

Create knowledge graph:

```python
# Mimikatz incident links to
related_memory_ids = [
    lsass_dump_investigation.metadata.memory_id,
    credential_theft_playbook.metadata.memory_id,
    lateral_movement_skill.metadata.memory_id
]
```

In Step 4+, traversing these links enables "I've seen this pattern before" reasoning.

### 5. Always Include Trace Links in Agent/Tool Context

```python
# Good
record = await memory_manager.store_investigation(
    title="...",
    content=...,
    source_agent_id=agent_id,        # ← Who created this
    source_decision_id=decision_id,  # ← Why
    source_tool_execution_id=tool_id,  # ← How
    organization_id="acme-corp"
)

# Incomplete (loses traceability)
record = await memory_manager.store_investigation(
    title="...",
    content=...,
    # Missing trace links!
)
```

Trace links enable Phase 3+ outcome assessment.

### 6. Use Typed Convenience Methods

```python
# Good — self-documenting, sets type + retention correctly
record = await memory_manager.store_investigation(...)
record = await memory_manager.store_skill(...)
record = await memory_manager.store_org_fact(...)

# Less clear
record = await memory_manager.store_memory(MemoryStoreRequest(
    memory_type=MemoryType.INVESTIGATION,
    retention_policy=RetentionPolicy.MEDIUM_TERM,
    ...
))
```

Typed methods make code intent clearer.

### 7. Handle Search Results Pagination

```python
# Good — paginate through large result sets
limit = 10
offset = 0

while True:
    results = await memory_manager.search_memory(MemorySearchQuery(
        ...,
        limit=limit,
        offset=offset
    ))
    
    for record in results.records:
        process(record)
    
    if offset + limit >= results.total:
        break
    
    offset += limit

# Avoid — loading all results at once
results = await memory_manager.search_memory(MemorySearchQuery(limit=10000))
```

### 8. Log Trace Events for Audit

```python
logger.info("Storing investigation", extra={
    "memory_type": MemoryType.INVESTIGATION,
    "importance_score": 0.95,
    "source_decision_id": decision_id,
    "source_tool_execution_id": tool_id,
    "organization_id": org_id,
    "tags": ["ransomware", "critical"]
})
```

---

## Troubleshooting

### Issue: "Requires QdrantBackend — available in Phase 2 Step 4"

**Cause**: Using SEMANTIC, KEYWORD, or HYBRID search strategy in Step 3.

**Solution**: Use STRUCTURED search strategy only.

```python
# ✓ Works in Step 3
result = await memory_manager.search_memory(MemorySearchQuery(
    strategy=SearchStrategy.STRUCTURED,
    tags=["ransomware"],
    min_importance=0.8
))

# ✗ Fails in Step 3
result = await memory_manager.search_memory(MemorySearchQuery(
    strategy=SearchStrategy.SEMANTIC,
    query_text="ransomware response"
))
```

### Issue: Memory not found after storing

**Cause**: Using wrong memory_id or organization_id filter.

**Solution**: Verify memory was stored and use correct identifiers.

```python
# Store
record = await memory_manager.store_investigation(
    ...,
    organization_id="acme-corp"
)

# Retrieve with matching organization
retrieved = await memory_manager.retrieve_memory(record.metadata.memory_id)
# Check if organization_id matches filters in search()
```

### Issue: Ranking not as expected

**Cause**: Misunderstanding importance_score weight (0.35, highest).

**Solution**: Review ranking formula, set importance_score deliberately.

```
score = (confidence × 0.30)
      + (importance_score × 0.35)  ← Importance dominates
      + (recency_score × 0.20)
      + (access_score × 0.15)
```

A memory with importance=0.95 will rank above one with importance=0.2 even if the latter is more recent and more frequently accessed.

---

## Summary

Memory Manager provides:
- **CRUD** for memories with full traceability (decision_id → tool_execution_id → memory_id)
- **Ranking** by importance, confidence, recency, access frequency
- **Search** with STRUCTURED filters (Step 3) or semantic/keyword (Step 4+)
- **Knowledge graph** seeds via related_memory_ids
- **Retention policies** for lifecycle management

Next phase (Step 4): PostgreSQL persistence + Qdrant semantic search.
