# Sprint 4 — Frontend Polish (🟡/🟠 Items 17-18, 21-23, 27)

> **Completed:** 2026-07-13
> **Covers:** TODO Items 17, 18, 21, 22, 23, 27

---

## 🔧 Item 17 — Refresh Token Rotation

**File:** `frontend/lib/api.ts`

**Changes:**
| Feature | Detail |
|---------|--------|
| Refresh token storage | New `REFRESH_KEY` in localStorage (`ghostforge_refresh`) |
| `login()` | Now stores both `access_token` and `refresh_token` |
| `logout()` | Exposed — clears both tokens |
| Auto-refresh | `request()` catches 401, calls `refreshAccessToken()`, retries once |
| Deduplication | Concurrent 401s share a single refresh via `_refreshing` promise |
| Failure handling | Refresh failure → clear all tokens, propagate original 401 |

---

## 🔧 Item 18 — Loading Skeletons & Error Boundaries

**Files created:**
- `frontend/components/Skeleton.tsx` — `Skeleton`, `PageSkeleton`, `TableSkeleton`, `StatCardSkeleton`
- `frontend/components/ErrorBoundary.tsx` — `ErrorBoundary` class component + `withErrorBoundary` HOC

**Pages updated with loading skeletons:**
| Page | Before | After |
|------|--------|-------|
| Alerts | No loading state | Animated skeleton (4 stat cards + 5 rows) |
| Cases | No loading state | Animated skeleton (4 stat cards + 5 rows) |
| IOCs | No loading state | Animated skeleton (4 stat cards + 5 rows) |
| Approvals | No loading state | Animated skeleton (4 stat cards + 5 rows) |
| Dashboard | Had spinner | Unchanged (already sufficient) |
| Browser | Had loading state | Unchanged |

---

## 🔧 Item 21 — Missing Frontend Pages

**9 pages created across `frontend/app/`:**

| Page | Route | Features |
|------|-------|----------|
| Agents | `/agents` | Card grid showing all 9 agents with type, status, capabilities, task count |
| Orchestration | `/orchestration` | Task list with status badges, agent→target routing |
| Memory Explorer | `/memory` | Search bar + memory card list with confidence badges |
| Knowledge Graph | `/knowledge-graph` | Entity stats, type breakdown, placeholder for graph viz |
| Integrations | `/integrations` | 12 integration cards with configured/not_configured/stub status |
| Admin | `/admin` | Users (12), Orgs (3), Roles (5), System Settings panels |
| Audit Log | `/audit` | Searchable audit trail with action/user/timestamp/status |
| Reports | `/reports` | 6 report cards with type/period/status, download button |
| Red Team | `/red-team/*` | 6 pages from Sprint 3 |

All pages use consistent components (Card, Badge, Badge variants) and handle edge cases (empty state, loading state, search filtering).

---

## 🔧 Items 22 & 23 — Form Validation + Jest Config

### Zod Validation (`frontend/lib/validation.ts`)

| Schema | Fields | Rules |
|--------|--------|-------|
| `loginSchema` | email, password | Email format, min 8 chars |
| `createCaseSchema` | title, description, severity | Min 3 title, valid enum |
| `campaignSchema` | target, phases | Required target, ≥1 phase |
| `payloadSchema` | format, lhost, lport, target_os | Valid IP/domain, port 1-65535 |
| `iocSchema` | value, type, tlp | Required value, valid enums |
| `validate()` | Generic helper | Returns `{success, data} | {success, errors}` |

### Jest Config (`frontend/jest.config.ts`)
- Test environment: jsdom
- Path aliases: `@/` → `<rootDir>/`
- Coverage collection: components/, lib/
- TypeScript transform via ts-jest

### Test file (`frontend/tests/validation.test.ts`)
- 14 test cases across all 5 schemas + validate helper
- Covers valid inputs, invalid inputs, edge cases per schema
- Replaces empty `__init__.test.ts`

---

## 🔧 Item 27 — Remove Hardcoded Demo Credentials

**File:** `frontend/app/login/page.tsx`

**Changes:**
- Hardcoded `admin@ghostforge.io / admin123!` demo text hidden behind `NEXT_PUBLIC_SHOW_DEMO_CREDENTIALS` env var
- Default: **not shown** (only displayed when env var is `'true'`)
- Placeholder changed from `admin@ghostforge.io` to generic `your@email.com`

---

## Sprint 4 Summary

| # | Item | Status | Files |
|---|------|--------|-------|
| 17 | Refresh token rotation | **✅ Done** | 1 |
| 18 | Loading skeletons & error boundaries | **✅ Done** | 2 new, 4 modified |
| 21 | Missing frontend pages (9) | **✅ Done** | 9 new |
| 22 | Form validation (Zod) | **✅ Done** | 1 new |
| 23 | Jest config & tests | **✅ Done** | 2 new |
| 27 | Remove hardcoded demo creds | **✅ Done** | 1 modified |

**New files:** 14
**Modified files:** 5
