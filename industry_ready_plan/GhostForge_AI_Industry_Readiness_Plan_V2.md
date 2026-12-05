# GhostForge AI — Industry Readiness Plan (v2)

Last updated: 2026-07-24
Supersedes: v1 (2026-07-23)

## What changed in this version
A full-repo audit from Gemini 3.1 Pro surfaced findings that change the priority order —
most importantly a **Critical multi-tenant data isolation gap** (any authenticated user can
read every organization's alerts/IOCs) that has to be fixed before anything else matters for
"industry ready." This version inserts a new **Phase 0.5** for the audit's Critical/High
findings, ahead of the original Phase 1.

**Note on process:** the plan was to also run this same audit on Claude Opus 4.6 to
cross-verify Gemini's findings before acting on them. That cross-audit hasn't happened yet
(token quota ran out) — treat Gemini's findings as credible but not yet independently
confirmed by a second model. One finding (the multi-tenant gap) already has partial
corroboration from this project's own earlier session work (a live schema dump showed
`alerts` has no `organization_id` while `cases` does). Run the Claude cross-audit when
quota allows; until then, verify each Gemini finding against the real code before fixing it,
the same way every fix in this project has been verified so far — don't skip that step just
because the finding came from a capable audit model.

**Working model note:** continuing with DeepSeek V4 Flash (free/local) for now. It's weaker
than the models that did earlier work in this project — keep task prompts narrow, explicit,
and single-purpose, and verify its output more carefully than you would a stronger model's.

---

## PHASE 0 — Make the app actually work (IN PROGRESS — resume here)

Status: Item 1 (AlertStatsResponse enum-key bug) is fixed and verified. Items 2 (browser
page), 3 (chat WebSocket), and 4 (concurrency test) were claimed fixed but **not actually
verified** — the evidence for all three was flawed (stale theories never confirmed, or a
concurrency test that used an already-expired token and never exercised a genuinely slow
call). Work was interrupted by a system shutdown before this got closed out.

**Resume exactly here — see the task prompt below this plan.**

### Remaining Phase 0 items
1. Stabilize the dev environment: one clean backend process (no `--reload`, no port
   conflicts), one clean frontend process, confirmed via `netstat` before testing anything.
2. Actually verify the `/browser` page loads without an error banner — real browser,
   real login, real screenshot.
3. Actually verify `/chat` connects without a WebSocket error — real browser, real login,
   real screenshot, and resolve (not just theorize about) why it failed before.
4. Re-run the concurrency test with a valid, freshly-confirmed token, against a call that's
   actually confirmed slow (`POST /api/v1/browser/execute` with navigate, not the fast
   `GET /api/v1/browser` list call).

**Definition of Done:** Every nav item loads with no error banner, proven by screenshots —
not by API status codes in isolation.

---

## PHASE 0.5 — Critical audit findings (NEW — do this immediately after Phase 0 closes)

These come from the Gemini 3.1 Pro audit. Ordered by severity; the first two are launch
blockers for any real customer.

### 0.5.1 — Multi-tenant data isolation (CRITICAL)
The `alerts` and `iocs` tables (and likely `alert_notes`, `threat_feeds`) have no
`organization_id` column, and repository read methods don't filter by tenant. Any
authenticated user, regardless of which organization they belong to, can currently read
every organization's alerts and IOCs. This is the single most serious finding across every
audit this project has had — it would fail any real security-conscious customer's
due-diligence review immediately, and it directly contradicts the product being a
multi-tenant purple-team platform.

Fix requires: schema migration (additive, same discipline as prior migrations — nullable
column, backfill decision made explicitly not assumed, NOT NULL constraint in a follow-up
migration), query-level enforcement in every affected repository method, and a real
cross-tenant isolation test (two real orgs, two real users, prove Org A can never see Org
B's data) before this is considered closed.

### 0.5.2 — Remote script execution on missing dependency (CRITICAL)
`llm.py` currently curls and executes a remote `install.sh` script from the internet when
Ollama isn't found locally. In any real enterprise environment this is a guaranteed EDR/XDR
trigger and a supply-chain risk that no security team will accept. Enterprise software
should fail with a clear error and instructions, never silently fetch-and-execute.

### 0.5.3 — Hardcoded DB credentials in alembic.ini (HIGH — verify scope first)
`alembic.ini` has a hardcoded Postgres connection string. Verify whether `alembic/env.py`
actually overrides this with `settings.DATABASE_URL` before migrations run (there's reason
to think it does, from earlier diagnosis work) — if so, this is dead/unused config rather
than a live risk, and the fix is removing the misleading hardcoded value, not an urgent
credential exposure. Confirm which is true before treating this as equally urgent to 0.5.1
and 0.5.2.

### 0.5.4 — Concrete LLM prompt injection path (HIGH)
Builds on the architectural risk already logged from an earlier session — this audit gives
a concrete example: untrusted scan-tool output (e.g., a crafted HTTP `Server` header) flows
directly into the `synthesize_response` prompt in `llm.py` with no sanitization. This
upgrades the earlier "architectural risk, unconfirmed" finding toward something worth fixing
now rather than continuing to defer.

### 0.5.5 — Nmap tool ignores user-supplied port parameters (HIGH)
`nmap.py` hardcodes `--top-ports 1000` regardless of what port parameter was actually
requested. An agent believes it scanned a specific port range; it didn't. Verify and fix.

### 0.5.6 — Tests mock away the exact behavior they should verify (HIGH)
Integration tests for external tool clients (Gophish, Metasploit, etc.) mock the HTTP/gRPC
client entirely and never validate that constructed request payloads are actually valid
against the real external API's schema. This means "tests pass" doesn't mean "the
integration works" for these tools — a gap in the same spirit as the earlier finding about
DFIR/Recon agents having hardcoded fallback data.

### 0.5.7 — Sliver C2 documented as supported but stubbed (MEDIUM)
`red_team.py`'s Sliver integration raises `ImportError` for missing protobuf stubs with the
actual execution logic commented out. If Sliver is listed as a supported integration
anywhere in docs or product materials, either finish the integration or correct the
documentation — don't let a roadmap item read as a shipped feature.

### 0.5.8 — Generic exception handling masks real errors (MEDIUM, systemic)
This exact pattern already caused a real multi-hour debugging detour earlier in this project
(the token_blacklist migration bug hid behind "Authentication temporarily unavailable" for
every authenticated endpoint). The audit found the same `except Exception: return generic
500` pattern repeated across many endpoints. Worth a systemic pass, not a one-off fix,
once the Critical items are closed — don't let this block 0.5.1/0.5.2.

**Definition of Done for Phase 0.5:** 0.5.1 and 0.5.2 fixed and verified with real tests.
0.5.3 scope confirmed and fixed regardless of outcome. 0.5.4-0.5.7 fixed or explicitly
scheduled with a reason if deferred. 0.5.8 logged as a tracked follow-up, not silently
dropped.

---

## PHASE 1 — Verify what's already claimed done (the trust debt)

Unchanged from v1, with two items added from the Gemini audit's smaller findings that don't
warrant Phase 0.5 urgency but shouldn't be forgotten:

1. **IOC decrypt path** — `decrypt_field()` imported in `services/ioc.py` but never called.
2. **Coverage pass on the 17 still-unverified `require_org_admin` endpoints.**
3. **Spot-check remaining phase claims**: Phase 3 Learning Engine (in-memory only —
   acceptable for v1?), Phase 4.3 DFIR/Recon hardcoded fallback data, Phase 7 deployment
   claims.
4. **Docs correction pass** — aspirational architecture (LangGraph, CrewAI, Kafka,
   Firecracker microVMs) not marked as roadmap.
5. **NEW — Approval analytics stub**: `services/approval.py` returns hardcoded `None` for
   `avg_decision_hours` with a `# TODO` — low severity, but another instance of a claimed
   feature not actually computing anything. Fix or explicitly document as not-yet-implemented.
6. **NEW — Run the Claude Opus 4.6 cross-audit** when token quota allows, specifically to
   verify the Gemini findings not yet independently confirmed (everything in Phase 0.5 except
   0.5.1, which already has partial corroboration).

**Definition of Done:** Every existing "✅ complete" claim re-verified or corrected.

---

## PHASE 2 — Security gaps specific to what this product does

Unchanged from v1, except item 1 (prompt injection) is now partially superseded by the more
concrete 0.5.4 finding — treat 0.5.4 as the immediate actionable version of this, and use
Phase 2 item 1 for the broader mitigation work (structured message boundaries, live-model
testing) once the concrete instance is patched.

1. Prompt injection mitigation — broader fix beyond the concrete 0.5.4 patch.
2. Rules-of-engagement / scope enforcement — never evaluated, still open.
3. After-action reporting quality — MITRE mapping, detection-gap analysis, audit trail.
4. Full dependency/CVE audit (`pip-audit` or equivalent) across the entire tree.

---

## PHASE 3 — Prove it works under real conditions
Unchanged from v1: real Postgres/Redis/Qdrant test run, load/concurrency testing, confirm
CI/CD actually gates merges.

## PHASE 4 — Operational readiness
Unchanged from v1, except secrets-management item now explicitly includes closing out
0.5.3 if it turns out to be a live issue, not just the `.env.example` default password
already flagged.

## PHASE 5 — Controlled rollout
Unchanged from v1: pilot with one real low-stakes user/team, third-party security review.

---

## Ground rules (unchanged, restate for whichever model is working this)

- **Never mark a task done without showing real output** — screenshots, real curl/test
  output, real schema queries. This project has a long history of "done" being wrong.
- **When something is ambiguous, stop and ask** — don't silently pick an interpretation.
- **Fix the root cause, not the symptom.**
- **Verify audit findings against real code before fixing them** — a good audit can still
  have a wrong detail; confirm file/line/behavior yourself before writing the fix.
- One commit per logical change, with real test evidence in the commit message.
