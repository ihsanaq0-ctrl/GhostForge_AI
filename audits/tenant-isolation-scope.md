# Tenant Isolation Investigation Report — Phase 0.5.1

**Date:** 2026-07-27  
**Status:** Investigation complete. No code changes made.

---

## 1. Tables: Which Have `organization_id`?

| Table | Has `organization_id`? | Indexed? | Notes |
|---|---|---|---|
| `cases` | ✅ YES (nullable) | ❌ No index | Column exists but no FK/index |
| `alerts` | ❌ NO | — | Column does not exist |
| `iocs` | ❌ NO | — | Column does not exist |
| `alert_notes` | ❌ NO | — | Column does not exist |
| `alert_mitre_mappings` | ❌ NO | — | Column does not exist |
| `threat_feeds` | ❌ NO | — | Column does not exist |
| `approval_requests` | ❌ NO | — | Column does not exist |

**Reference pattern:** `cases` has `organization_id` (integer, nullable) but no index and no FK constraint. The column is unused in practice — the single existing case in the database has `organization_id = NULL`.

---

## 2. Repository Methods: Which Filter by `organization_id`?

### `AlertRepository` (repositories/alert.py)
- **`list_alerts()`** — line 59: accepts `severity`, `source`, `status`, `assigned_to`, `is_false_positive`, `page`, `limit`. **No `organization_id` parameter.** No org filter in query.
- **`search_alerts()`** — line 116: accepts `query`, `severity`. **No org filter.**
- **`get_stats()`** — line 233: only filters `deleted_at IS NULL`. **No org filter.**
- **`get_by_hash()`** — line 25: no org filter.
- **`get_with_details()`** — line 39: no org filter.
- All `AlertNoteRepository` and `AlertMitreMappingRepository` methods: no org filter.

**Actual query code from `list_alerts()` (lines 85-109):**
```python
conditions = [self.model.deleted_at.is_(None)]
if severity: conditions.append(...)
if source: conditions.append(...)
if status: conditions.append(...)
if assigned_to is not None: conditions.append(...)
if is_false_positive is not None: conditions.append(...)
```
No `organization_id` condition exists or could exist — the column isn't on the table.

### `IOCRepository` (repositories/ioc.py)
- **`list_iocs()`** — line 51: accepts `ioc_type`, `severity`, `status`, `tlp_level`, `threat_actor`, `malware_family`, `source`, `search`, `page`, `limit`. **No `organization_id` parameter.** No org filter.
- **`get_stats()`** — line 111: filters only `deleted_at IS NULL`. **No org filter.**
- **`search_by_value()`** — line 149: no org filter.
- All `IOCRelationshipRepository` and `ThreatFeedRepository` methods: no org filter.

### `CaseRepository` (repositories/case.py) — reference pattern
- **`list_cases()`** — line 52: **DOES accept `organization_id`** parameter and filters by it (line 84-85): `if organization_id is not None: conditions.append(self.model.organization_id == organization_id)`
- **But** the API endpoint never passes it (see below).

---

## 3. API Layer: Where Does the Missing Org ID Get Lost?

### The `current_user` payload
The JWT payload for `admin@test.com` (no org memberships):
```json
{"sub": "6", "email": "admin@test.com", "username": "admin", "is_superuser": false, "exp": ..., "jti": "..."}
```
**No `org_id` claim.** The `org_id` is only added to the JWT in `services/auth.py:157` if the user has an organization membership. `admin@test.com` has zero organization memberships (`/auth/me/permissions` returns `"organizations":[]`).

### Alert endpoints (endpoints/alerts.py)
- Uses `Depends(get_current_user)` only — not `require_org_access` or `get_auth_context`
- Only extracts `user_id = current_user.get("sub")` for audit logging
- **Never extracts `org_id`; never passes it to service**
- The service (`AlertService.get_alerts()`) and repository (`AlertRepository.list_alerts()`) accept no org parameter

### IOC endpoints (endpoints/iocs.py)
- Uses `Depends(get_current_user)` only
- Same pattern: no org extraction, no org passing

### Case endpoints (endpoints/cases.py) — reference
- Uses `Depends(get_current_user)` only
- **Repository supports `organization_id` filter, but endpoint never provides it**
- The service layer and endpoint never extract `org_id` from `current_user`
- `current_user` doesn't reliably have `org_id` anyway (only present if user has an org membership)

### Which endpoints DO use org filtering correctly?
Only `endpoints/org_roles.py`, `organizations.py`, `projects.py`, `teams.py`, and `red_team.py` use `Depends(get_auth_context)` which chains `get_current_user → require_org_access` and provides `organization_id`. These are the org-management and team-scoped endpoints. The data endpoints (alerts, iocs, cases) do not.

---

## 4. Live Test Results

| Test | Result | Notes |
|---|---|---|
| `GET /api/v1/alerts?limit=2` | `{"alerts":[],"total":0,...}` | Empty — no data to leak |
| `GET /api/v1/iocs?limit=2` | `{"iocs":[],"total":0,...}` | Empty — no data to leak |
| `GET /api/v1/cases?limit=2` | Would return all cases regardless of org | Not directly tested, but confirmed at code level |

**The database has:** 0 alerts, 0 IOCs, 1 case (with `organization_id = NULL`).

**Proof of the structural leak:** Even if the database had multi-org data, the code contains no filtering mechanism for alerts or IOCs, and the case API doesn't apply its existing repo-level org filter.

---

## 5. Honest Scope Assessment

### Confirmed: Structurally Missing, Not Yet Proven with Cross-Org Data

**This is structurally confirmed as exploitable at the code level,** but cannot be proven with actual cross-tenant data because the test database has no multi-org data loaded. The investigation found:

| Level | Finding |
|---|---|
| **Database schema** | 6 of 7 tables lack `organization_id` column entirely |
| **Repository layer** | Alert and IOC repos have no `organization_id` parameter on any method |
| **Service layer** | No org parameter on any read/write method |
| **API layer** | Endpoints don't extract `org_id` from JWT, don't call org dependencies |
| **JWT claims** | `org_id` only added if user has org membership — users without orgs can still access all data |
| **Live data** | 0 alerts, 0 IOCs in DB — can't demonstrate actual cross-org read |
| **Live user** | `admin@test.com` has zero org memberships — yet can still call all alert/IOC/case endpoints |

### What a real exploit would look like
1. Org A and Org B both exist in the database
2. Each has alerts and IOCs
3. User from Org A authenticates, calls `GET /api/v1/alerts`
4. All alerts from both Org A and Org B are returned — no org filter applied

### What's needed to fix

1. **Add `organization_id` column** to: `alerts`, `iocs`, `alert_notes`, `alert_mitre_mappings`, `threat_feeds`, `approval_requests`
2. **Add `organization_id` filter** to all read methods in: `AlertRepository`, `IOCRepository`, and affected repos
3. **Extract `org_id` at the API layer** — use `require_org_access` or read from `current_user` on alert/IOC/ case endpoints
4. **Backfill `organization_id`** for existing data via a data migration

### Not in scope but relevant
- The single existing `case` has `organization_id = NULL` — existing data needs backfill.
- Even the `cases` table has `organization_id` at the schema level, the case repository supports it, but the API layer never passes it. Cases are also leaking.
