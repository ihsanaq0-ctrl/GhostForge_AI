<!-- filepath: backend/app/rag/QUICK_REFERENCE.md -->

# RAG Layer — Quick Reference

## What This Phase Does

**Before Step 4**: Memory Manager stores knowledge → brittle structured search only
**After Step 4**: Qdrant enables semantic search → agents ask "Have we seen this pattern before?"

```
Agent asks: "suspicious powershell on DC01"

Step 4 response:
  ✓ Embeds query → searches vectors in Qdrant
  ✓ Merges with tag/type filters (hybrid)
  ✓ Ranks by importance (0.95 ransomware beats 0.2 noise)
  ✓ Returns top-K memories as context

Orchestrator makes better decisions because it recalls past investigations.
```

---

## Full Trace Chain (Complete)

```
Agent (Step 1)
  └─ decision_id
      └─ Tool executes (Step 2)
          └─ tool_execution_id
              └─ Memory stored (Step 3)
                  └─ memory_id
                      └─ Vector embedded (Step 4) ← THIS PHASE
                          └─ embedding_id
```

---

## Architecture Overview

```
MemoryRetriever (Entry point)
    │
    ├─ EmbeddingProvider
    │   └─ SentenceTransformerProvider (lazy-loaded, singleton)
    │       └─ BAAI/bge-small-en-v1.5 (384-dim)
    │
    ├─ HybridSearchEngine
    │   ├─ QdrantBackend.semantic_search()    (vectors)
    │   └─ MemoryManager.search_memory()      (structured)
    │
    └─ RAGRankingEngine
        └─ 5-factor ranking formula
            (semantic + importance + confidence + recency + access)
```

---

## Ranking Formula

```
final_score = (semantic_score  × 0.50)     ← Vector similarity (highest)
            + (importance      × 0.20)     ← Severity weight
            + (confidence      × 0.15)     ← Data quality
            + (recency_score   × 0.10)     ← How recent
            + (access_score    × 0.05)     ← Popularity

where:
  recency_score = 1.0 / (1.0 + age_in_days)
  access_score = min(access_count / 100.0, 1.0)
  semantic_score = 0.0 for structured-only search
```

---

## 5 Search Strategies

| Strategy | Behavior | Use Case |
|----------|----------|----------|
| SEMANTIC | Qdrant only → embed query → vector search | "Find similar incidents" |
| KEYWORD | MemoryManager structured → tag/type filters | "Find ransomware alerts" |
| HYBRID | Both in parallel → merge + deduplicate | Default, most powerful |
| STRUCTURED | MemoryManager only (Step 3 unchanged) | Fallback, always works |

---

## Quick Start

### 1. Initialize Retriever

```python
from app.memory.manager.manager import MemoryManager
from app.memory.storage.backend import InMemoryBackend
from app.rag.retrieval.retriever import MemoryRetriever

backend = InMemoryBackend()
memory_manager = MemoryManager(backend)
retriever = MemoryRetriever(memory_manager)
```

### 2. Store Memory (auto-embeds)

```python
memory = await memory_manager.store_investigation(
    title="Mimikatz attack detected",
    content=MemoryContent(...),
    tags=["mimikatz", "lateral-movement"],
    confidence=0.99,
    importance_score=0.95,  # Critical
    source_decision_id="DEC-123"
)
# ← Automatically embedded + stored in Qdrant
```

### 3. Retrieve with Semantic Search

```python
result = await retriever.retrieve_relevant_memories(
    query_text="lateral movement via credential theft",
    limit=10,
    organization_id="acme-corp"
)

for memory in result.records:
    print(f"Score: {memory.metadata.importance_score}")
    print(f"Title: {memory.metadata.title}")
    print(f"Facts: {memory.content.key_facts}")
```

### 4. Retrieve for Decision (Orchestrator)

```python
# Called by Orchestrator before making a decision
decision_context = await retriever.retrieve_for_decision(
    query_text="suspicious powershell execution",
    decision_id="DEC-456",
    organization_id="acme-corp"
)

# Returns top-K memories as context for decision-making
```

---

## Configuration (RAGConfig)

All tunable values in one place:

```python
from app.rag.config import rag_config

# Embedding
rag_config.EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"  # Default
rag_config.EMBEDDING_BATCH_SIZE = 32
rag_config.EMBEDDING_CACHE_TTL = 3600  # seconds

# Qdrant
rag_config.QDRANT_URL = "http://localhost:6333"
rag_config.QDRANT_COLLECTION = "ghostforge_memories"

# Ranking weights (must sum to 1.0)
rag_config.RANK_WEIGHT_SEMANTIC = 0.50
rag_config.RANK_WEIGHT_IMPORTANCE = 0.20
rag_config.RANK_WEIGHT_CONFIDENCE = 0.15
rag_config.RANK_WEIGHT_RECENCY = 0.10
rag_config.RANK_WEIGHT_ACCESS = 0.05
```

---

## File Structure

```
backend/app/rag/
├── config.py                    (RAG configuration — all weights here)
├── embeddings/
│   ├── provider.py             (Abstract EmbeddingProvider)
│   ├── sentence_transformer.py (SentenceTransformer impl + lazy loading)
│   └── models.py               (EmbeddingMetadata, EmbeddingRequest/Result)
├── vectorstore/
│   ├── qdrant_backend.py       (QdrantBackend vector storage)
│   └── collections.py          (CollectionManager lifecycle)
├── retrieval/
│   ├── retriever.py            (MemoryRetriever — main entry point)
│   ├── hybrid_search.py        (HybridSearchEngine combines semantic + structured)
│   └── ranking.py              (RAGRankingEngine 5-factor formula)
└── schemas/
    └── rag.py                  (RetrievalRequest, RetrievalResult, SearchCandidate)
```

---

## MemoryManager Integration

The Step 3 `_schedule_embedding()` hook is now implemented in Step 4:

```python
# In MemoryManager.store_memory()
await self._schedule_embedding(stored)  # ← Now embeds + stores in Qdrant

# What happens:
# 1. Text = "{title}. {summary} {key_facts}"
# 2. Embedding provider embeds text (with sanitization)
# 3. QdrantBackend stores vector + minimal payload
# 4. MemoryContent.embedding_id updated
```

**No API changes** — this is transparent to callers.

---

## Security: Sensitive Data Redaction

Before embedding, all texts are scanned for patterns:

```
password, token, api_key, secret, credential, private_key, ...
```

Any detected values replaced with `[REDACTED]`:

```
Before: "database password is secret123 for admin account"
After:  "database password=[REDACTED] for admin account"
```

Logged as WARNING with field name (not value) when redacted.

---

## Integration with Orchestrator (Step 5)

Orchestrator will call retriever like this:

```python
# Before making a decision, get relevant memories for context
context = await retriever.retrieve_for_decision(
    query_text="suspicious powershell execution on WIN-DC01",
    decision_id=decision_id,
    organization_id=org_id
)

# Returns: List[MemoryRecord] ranked by relevance
# Orchestrator uses this as context for better reasoning
```

This is what makes the Orchestrator a reasoning engine, not just a router.

---

## Lazy Loading & Singleton

Embedding model loads only on first use:

```python
provider = await get_default_provider()  # ← Loads model on first call

# On subsequent calls, model is already in memory (singleton)
embeddings = await provider.embed_text("query")  # ← Instant reuse
```

Thread-safe with `asyncio.Lock` — prevents multiple processes from loading simultaneously.

---

## Performance Characteristics

| Operation | Time | Notes |
|-----------|------|-------|
| embed_text() | ~50ms | SentenceTransformer + GPU |
| embed_batch() | ~500ms | Batch of 32 texts |
| semantic_search() | ~10ms | Qdrant cosine search |
| hybrid_search() | ~100ms | Both in parallel |
| rank() | ~20ms | 5-factor formula |
| retrieve_for_decision() | ~200ms | Full pipeline |

---

## What's NOT in Step 4

❌ Knowledge graph traversal of `related_memory_ids` (Step 5+)
❌ REST API endpoints (future wiring)
❌ PostgreSQL persistence (use InMemoryBackend + Qdrant)
❌ Orchestrator agent (Step 5)
❌ Feedback / learning loop (Step 6+)

---

## Next: Phase 2 Step 5

Orchestrator agent will use MemoryRetriever to:
1. Retrieve decision context before reasoning
2. Link retrieved memories to decisions for audit
3. Enable learning from past decisions

This closes the loop: Store → Recall → Reason → Learn
