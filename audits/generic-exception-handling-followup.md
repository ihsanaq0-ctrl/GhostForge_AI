# Generic Exception Handling — Follow-Up Tracker

> **Filed:** 2026-07-27 | Phase 0.5.8  
> **Status:** Logged for future sprint — no fixes applied in this phase.  
> **Severity:** MEDIUM (Systemic)

---

## 1. The Problem

Generic `except Exception` blocks throughout `backend/app/api/v1/endpoints/` catch every possible error and return a uniform HTTP 500 with a generic message like `"Failed to retrieve alerts"` or `"Failed to list IOCs"`. While the error is logged with `exc_info=True`, the user sees only a useless opaque response.

This pattern has already caused real debugging pain in this project. During earlier development, a `token_blacklist` migration bug (column name mismatch between the model and the actual database schema) caused every authenticated endpoint to return `"Authentication temporarily unavailable"` instead of a useful error. The generic catch hid the `ProgrammingError` traceback behind a 500 response, turning a schema mismatch into hours of debugging. The same pattern will cause the same kind of delays again.

**The core issue:** When a real error happens (schema mismatch, type error, network timeout, null pointer), the generic catch block:
1. Swallows the specific error type and context
2. Returns a useless message to the user
3. Requires checking server logs (which may not be accessible) to diagnose
4. Makes integration testing harder because 500 responses don't carry enough information

---

## 2. Examples Found (5 of 54 total occurrences)

**File:** `backend/app/api/v1/endpoints/alerts.py`

| Line | Endpoint | Generic Message |
|------|----------|----------------|
| 75 | `POST /alerts/ingest` | `"Alert ingestion failed"` |
| 151 | `GET /alerts` | `"Failed to retrieve alerts"` |
| 203 | `GET /alerts/{id}` | `"Failed to retrieve alert"` |
| 277 | `PATCH /alerts/{id}` | `"Failed to update alert"` |
| 342 | `POST /alerts/{id}/false-positive` | `"Failed to mark alert as false positive"` |
| 373 | `GET /alerts/stats/overview` | `"Failed to retrieve statistics"` |

**File:** `backend/app/api/v1/endpoints/iocs.py`

| Line | Endpoint | Generic Message |
|------|----------|----------------|
| 46 | `POST /iocs/ingest` | `"IOC ingestion failed"` |
| 108 | `GET /iocs` | `"Failed to list IOCs"` |
| 130 | `GET /iocs/lookup` | `"Failed to lookup IOC"` |
| 150 | `GET /iocs/{id}` | `"Failed to retrieve IOC"` |

**File:** `backend/app/api/v1/endpoints/approvals.py`

| Line | Endpoint | Generic Message |
|------|----------|----------------|
| 59 | `POST /approvals` | `"Failed to create approval request"` |
| 105 | `GET /approvals` | `"Failed to list approvals"` |
| 170 | `POST /approvals/{id}/approve` | `"Failed to process approval"` |
| 212 | `POST /approvals/{id}/deny` | `"Failed to process denial"` |
| 227 | `GET /approvals/stats` | `"Failed to retrieve statistics"` |

**File:** `backend/app/api/v1/endpoints/cases.py`

| Line | Endpoint | Generic Message |
|------|----------|----------------|
| 84 | `POST /cases` | `"Failed to create case"` |
| 162 | `GET /cases` | `"Failed to retrieve cases"` |
| 201 | `GET /cases/{id}` | `"Failed to retrieve case"` |
| 261 | `PATCH /cases/{id}` | `"Failed to update case"` |

**File:** `backend/app/api/v1/endpoints/agents.py`

| Line | Endpoint | Pattern |
|------|----------|---------|
| 54 | `GET /agents` | `except Exception: pass` — silently swallows agent lookup errors |

---

## 3. Scope

**54 total occurrences** across **13 endpoint files**:

| File | Count |
|------|-------|
| `alerts.py` | 6 |
| `iocs.py` | 8 |
| `approvals.py` | 6 |
| `cases.py` | 9 |
| `agents.py` | 2 |
| `auth.py` | 2 |
| `browser.py` | 2 |
| `chat.py` | 2 |
| `health.py` | 4 |
| `integrations.py` | 4 |
| `memory.py` | 3 |
| `orchestration.py` | 1 |
| `red_team.py` | 5 |

---

## 4. Recommended Future Fix

A dedicated sprint should address this systematically:

1. **Categorize exceptions**: Instead of a single `except Exception`, catch specific exceptions at each endpoint:
   - `ValidationError` → 400 Bad Request
   - `NotFoundError` → 404 Not Found
   - `PermissionError` → 403 Forbidden
   - `HTTPException` → re-raise (already done in some files)
   - Everything else → 500 with the real error type in the detail field for non-production environments

2. **Structured logging**: All endpoints already use `logger.error(f"context: {str(e)}", exc_info=True)` which is good. Keep this pattern.

3. **Re-raise pattern consistency**: Some endpoints correctly catch `HTTPException` first and re-raise, then catch `Exception` for the rest. This pattern should be applied uniformly everywhere. Files like `alerts.py` lines 197-203 show the correct pattern:
   ```python
   except HTTPException:
       raise
   except Exception as e:
       logger.error(...)
       raise HTTPException(status_code=500, detail=...)
   ```

4. **Optional: include error reference IDs**: In production, replacing `detail="Something failed"` with `detail=f"Internal error (ref: {error_id})"` where `error_id` links to the log entry would give ops a way to trace without exposing internals.

---

## 5. Historical Example

The `token_blacklist` column rename bug (`token_hash` → `jti` in the model, but the database still had the old column name) caused every authenticated endpoint to fail with `"Authentication temporarily unavailable"`. The real error was a `ProgrammingError: column alerts.organization_id does not exist` — but the generic `except Exception` in `dependencies/auth.py` caught it and returned a useless 500. This wasted hours of debugging time.

This is the exact pattern Phase 0.5.8 is tracking. The fix is not to remove the catch blocks, but to make them more specific.
