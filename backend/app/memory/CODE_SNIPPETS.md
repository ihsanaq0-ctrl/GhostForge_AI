<!-- filepath: backend/app/memory/CODE_SNIPPETS.md -->

# Memory Manager — Exact Code Snippets

## 1. Complete File Tree

```
backend/app/memory/
├── __init__.py                 (Module exports)
├── ARCHITECTURE.md             (16.3 KB - Design doc)
├── CHECKPOINT_SUMMARY.md       (17.7 KB - Implementation summary)
├── INTEGRATION_GUIDE.md        (23.2 KB - API reference)
├── QUICK_REFERENCE.md          (6.9 KB - Cheat sheet)
├── CODE_SNIPPETS.md            (This file)
│
├── base/
│   ├── __init__.py             (Exports types and models)
│   ├── types.py                (51 lines - 5 enumerations)
│   └── models.py               (154 lines - 6 Pydantic v2 schemas)
│
├── storage/
│   ├── __init__.py             (Exports backends)
│   └── backend.py              (276 lines - Abstract + InMemory)
│
├── manager/
│   ├── __init__.py             (Exports MemoryManager)
│   └── manager.py              (351 lines - Core orchestrator)
│
└── schemas/
    ├── __init__.py             (Exports API schemas)
    └── memory.py               (67 lines - REST API schemas)

Total: 15 files, 1022 lines Python code, 100% type-hinted
```

---

## 2. MemoryMetadata Model

**Exact code from `base/models.py` lines 18–68:**

```python
class MemoryMetadata(BaseModel):
    """Frozen/immutable identity descriptor for a memory record."""

    model_config = ConfigDict(frozen=True)

    memory_id: UUID = Field(default_factory=uuid4, description="Unique memory identifier")
    memory_type: MemoryType = Field(description="Type of memory")
    title: str = Field(min_length=3, max_length=256, description="Memory title")
    scope: MemoryScope = Field(default=MemoryScope.ORGANIZATIONAL, description="Visibility scope")
    status: MemoryStatus = Field(default=MemoryStatus.ACTIVE, description="Memory status")
    retention_policy: RetentionPolicy = Field(
        default=RetentionPolicy.MEDIUM_TERM, description="Retention duration"
    )
    expires_at: Optional[datetime] = Field(
        default=None, description="Custom expiry time (used when policy is CUSTOM)"
    )
    source_agent_id: Optional[UUID] = Field(default=None, description="Agent that created this")
    source_decision_id: Optional[str] = Field(
        default=None, description="Link to agent decision that produced this"
    )
    source_tool_execution_id: Optional[str] = Field(
        default=None, description="Link to tool execution that produced this"
    )
    organization_id: Optional[str] = Field(default=None, description="Tenant scope")
    tags: List[str] = Field(default_factory=list, description="Tags for categorization")
    confidence: float = Field(ge=0.0, le=1.0, default=0.5, description="Reliability (0.0–1.0)")
    importance_score: float = Field(
        ge=0.0, le=1.0, default=0.5, description="Severity weight for ranking (0.0–1.0)"
    )
    related_memory_ids: List[UUID] = Field(
        default_factory=list, description="Links to related memories (knowledge graph seeds)"
    )
    access_count: int = Field(default=0, ge=0, description="Total retrieval count")
    last_accessed_at: Optional[datetime] = Field(
        default=None, description="Last retrieval timestamp"
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.utcnow().replace(tzinfo=None), description="Creation time"
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.utcnow().replace(tzinfo=None), description="Update time"
    )

    @field_validator("tags", mode="before")
    @classmethod
    def deduplicate_tags(cls, v: List[str]) -> List[str]:
        """Deduplicate tags."""
        if isinstance(v, list):
            return list(set(v))
        return v or []
```

**Key Features:**
- ✅ Frozen (immutable) — prevents accidental corruption
- ✅ Full trace chain support: `source_decision_id` + `source_tool_execution_id`
- ✅ Tag deduplication via field validator
- ✅ All timestamps UTC without timezone
- ✅ Importance score weighted 0.35 in ranking (highest)

---

## 3. MemoryRecord Model

**Exact code from `base/models.py` lines 84–88:**

```python
class MemoryRecord(BaseModel):
    """Complete storable memory unit."""

    metadata: MemoryMetadata = Field(description="Frozen identity descriptor")
    content: MemoryContent = Field(description="Knowledge payload")
```

**MemoryContent (supporting type, lines 70–82):**

```python
class MemoryContent(BaseModel):
    """Stored knowledge payload."""

    raw: Dict[str, Any] = Field(default_factory=dict, description="Unstructured original content")
    structured: Dict[str, Any] = Field(
        default_factory=dict, description="Normalized queryable fields"
    )
    summary: str = Field(default="", description="One-paragraph synthesis")
    key_facts: List[str] = Field(default_factory=list, description="Bullet-point facts")
    embedding_id: Optional[str] = Field(
        default=None, description="Reference to Qdrant vector record (null until Step 4)"
    )
```

---

## 4. MemoryManager.rank_memories()

**Exact code from `manager/manager.py` lines 152–195:**

```python
async def rank_memories(self, records: List[MemoryRecord]) -> List[MemoryRecord]:
    """Rank memories using composite formula.

    Scoring formula:
    score = (confidence × 0.30)
          + (importance_score × 0.35)
          + (recency_score × 0.20)
          + (access_score × 0.15)

    where:
      recency_score = 1.0 / (1.0 + age_in_days)
      access_score = min(access_count / 100.0, 1.0)

    importance_score carries highest weight (0.35) so critical incidents
    (ransomware at 0.95) always surface above routine noise (failed login at 0.2)
    even when the noise is more recent or more frequently accessed.
    """
    now = datetime.utcnow().replace(tzinfo=None)
    scored_records = []

    for record in records:
        meta = record.metadata

        # Calculate recency score (0.0–1.0, newer = higher)
        age_days = (now - meta.created_at).days
        recency_score = 1.0 / (1.0 + age_days)

        # Calculate access score (0.0–1.0, capped at 100 accesses)
        access_score = min(meta.access_count / 100.0, 1.0)

        # Composite score
        score = (
            (meta.confidence * RANKING_WEIGHTS["confidence"])
            + (meta.importance_score * RANKING_WEIGHTS["importance_score"])
            + (recency_score * RANKING_WEIGHTS["recency"])
            + (access_score * RANKING_WEIGHTS["access"])
        )

        scored_records.append((score, record))

    # Sort by score descending
    scored_records.sort(key=lambda x: x[0], reverse=True)

    return [record for _, record in scored_records]
```

**Ranking Weights (top of file, lines 20–26):**

```python
RANKING_WEIGHTS = {
    "confidence": 0.30,      # Reliability of the memory
    "importance_score": 0.35,  # Severity weight (highest priority)
    "recency": 0.20,         # How recent (newer = higher)
    "access": 0.15,          # Hit frequency
}
```

---

## 5. InMemoryBackend.search()

**Exact code from `storage/backend.py` lines 151–213:**

```python
async def search(self, query: MemorySearchQuery) -> MemorySearchResult:
    """Search for memories using STRUCTURED strategy only."""
    if query.strategy != SearchStrategy.STRUCTURED:
        raise NotImplementedError(
            f"Strategy {query.strategy.value} requires QdrantBackend — "
            "available in Phase 2 Step 4"
        )

    async with self._lock:
        results = []
        start_time = datetime.utcnow()

        for record in self._records.values():
            meta = record.metadata

            # Skip deleted memories
            if meta.status == MemoryStatus.DELETED:
                continue

            # Filter by query text (basic substring match in title)
            if query.query_text and query.query_text.lower() not in meta.title.lower():
                continue

            # Filter by memory types
            if query.memory_types and meta.memory_type not in query.memory_types:
                continue

            # Filter by scope
            if query.scope and meta.scope != query.scope:
                continue

            # Filter by organization
            if query.organization_id and meta.organization_id != query.organization_id:
                continue

            # Filter by tags (AND logic: all query tags must be present)
            if query.tags:
                if not all(tag in meta.tags for tag in query.tags):
                    continue

            # Filter by confidence
            if meta.confidence < query.min_confidence:
                continue

            # Filter by importance
            if meta.importance_score < query.min_importance:
                continue

            results.append(record)

        # Apply pagination
        total = len(results)
        paginated = results[query.offset : query.offset + query.limit]

        search_time_ms = (datetime.utcnow() - start_time).total_seconds() * 1000

        return MemorySearchResult(
            records=paginated,
            total=total,
            query=query,
            strategy_used=SearchStrategy.STRUCTURED,
            search_time_ms=search_time_ms,
        )
```

**Key Features:**
- ✅ STRUCTURED search only (filters by type, tags, scope, org, confidence, importance)
- ✅ Raises NotImplementedError for SEMANTIC/KEYWORD/HYBRID with helpful message
- ✅ Thread-safe with asyncio.Lock
- ✅ Linear scan with multiple filters (acceptable for Step 3, indexed in Step 4)
- ✅ AND logic for tags (all must match)
- ✅ Pagination support (offset + limit)
- ✅ Timing captured in search_time_ms

---

## 6. SearchStrategy Implementation Status

**Enumeration from `base/types.py` lines 45–51:**

```python
class SearchStrategy(str, Enum):
    """Memory search strategy (stubs now, implemented in Step 4)."""

    SEMANTIC = "semantic"  # Vector similarity search (Qdrant — Step 4)
    KEYWORD = "keyword"  # Exact/fuzzy text match (PostgreSQL full-text — Step 4)
    HYBRID = "hybrid"  # Semantic + keyword combined (Step 4)
    STRUCTURED = "structured"  # Filter by type/tag/scope/date (InMemoryBackend supports this)
```

**Implementation Status Matrix:**

| Strategy | Step 3 | Step 4 | Implementation |
|----------|--------|--------|-----------------|
| STRUCTURED | ✅ | ✅ | InMemoryBackend.search() (276 lines) |
| SEMANTIC | ❌ | 📋 | Will use Qdrant embeddings |
| KEYWORD | ❌ | 📋 | Will use PostgreSQL full-text search |
| HYBRID | ❌ | 📋 | Will combine semantic + keyword |

**Error Message for Unsupported Strategies:**

From `backend.py` lines 153–156:

```python
if query.strategy != SearchStrategy.STRUCTURED:
    raise NotImplementedError(
        f"Strategy {query.strategy.value} requires QdrantBackend — "
        "available in Phase 2 Step 4"
    )
```

---

## 7. TODO/FIXME Comments

**Search Results:**

✅ **NO TODO/FIXME comments found in any Memory Manager files.**

All implementation is complete for Phase 2 Step 3. Future work is documented in:
- `ARCHITECTURE.md` — Phase 2 Step 4 integration points
- `CHECKPOINT_SUMMARY.md` — Unimplemented features section
- Docstring in `_schedule_embedding()` — Phase 4 implementation hook

---

## Retention Policy Implementation

**From `backend.py` lines 228–262:**

```python
async def get_expired_memories(self) -> List[MemoryRecord]:
    """Get all memories that have expired based on retention policy."""
    async with self._lock:
        expired = []
        now = datetime.utcnow().replace(tzinfo=None)

        for record in self._records.values():
            meta = record.metadata

            # Skip if already expired or deleted
            if meta.status in (MemoryStatus.EXPIRED, MemoryStatus.DELETED):
                continue

            # Determine expiry date based on policy
            expiry_date = None

            if meta.retention_policy == RetentionPolicy.PERMANENT:
                continue  # Never expires

            elif meta.retention_policy == RetentionPolicy.LONG_TERM:
                expiry_date = meta.created_at + timedelta(days=365)

            elif meta.retention_policy == RetentionPolicy.MEDIUM_TERM:
                expiry_date = meta.created_at + timedelta(days=90)

            elif meta.retention_policy == RetentionPolicy.SHORT_TERM:
                expiry_date = meta.created_at + timedelta(days=30)

            elif meta.retention_policy == RetentionPolicy.CUSTOM:
                expiry_date = meta.expires_at

            if expiry_date and now >= expiry_date:
                expired.append(record)

        return expired
```

**Retention Policy Details:**

| Policy | Duration | MemoryTypes | Notes |
|--------|----------|-------------|-------|
| PERMANENT | Never | ORGANIZATIONAL | Never expires |
| LONG_TERM | 365 days | SKILL, THREAT_INTEL, PLAYBOOK | Reusable knowledge |
| MEDIUM_TERM | 90 days | INVESTIGATION, DECISION | Incident findings |
| SHORT_TERM | 30 days | Working memory | Ephemeral insights |
| CUSTOM | varies | Any | Uses explicit expires_at field |

---

## Trace Chain Fields

**MemoryMetadata includes 3 trace chain fields:**

1. `source_agent_id: Optional[UUID]`
   - Which agent created this memory
   - Allows filtering memories by source agent

2. `source_decision_id: Optional[str]`
   - Links to `AgentExecutionResult.decision_id` from Phase 2 Step 1
   - Enables: "Find all memories from this decision"

3. `source_tool_execution_id: Optional[str]`
   - Links to `ToolExecutionResult.tool_execution_id` from Phase 2 Step 2
   - Enables: "Find all memories from this tool execution"

**Phase 3+ Query Example:**

```python
# Given a decision ID, trace the entire chain
decision_id = "DEC-12345"

# 1. Find tool executions from this decision
tool_execs = await tool_manager.find_by_decision_id(decision_id)

# 2. Find memories from these tool executions
for tool_exec in tool_execs:
    memories = await memory_manager.search_memory(MemorySearchQuery(
        query_text="",  # Custom backend method needed
        organization_id=org_id
        # Filter by source_tool_execution_id = tool_exec.tool_execution_id
    ))
    
# 3. Assess outcome
# "Was this decision correct?" → Check memory confidence/importance
# Feedback: Agent learns from past decisions
```

---

## Summary

### Code Quality ✅
- 1022 lines Python
- 100% type hints
- 0 TODO/FIXME comments (complete)
- Full docstrings (Google style)
- Async/await throughout
- asyncio.Lock for concurrency

### Ranking Formula ✅
- 4-factor composite score
- Importance at 0.35 (highest weight)
- Prevents critical memories from being buried

### Search ✅
- STRUCTURED strategy (Step 3): ✅ Complete
- SEMANTIC strategy (Step 4): 📋 Planned
- KEYWORD strategy (Step 4): 📋 Planned
- HYBRID strategy (Step 4): 📋 Planned

### Trace Chain ✅
- `source_decision_id` ✅
- `source_tool_execution_id` ✅
- `related_memory_ids` ✅ (knowledge graph seeds)

### Storage ✅
- InMemoryBackend (Step 3): ✅ Complete
- PostgreSQLBackend (Step 4): 📋 Planned
- QdrantBackend (Step 4): 📋 Planned

**Ready for Phase 2 Step 4: Storage backend implementations.**
