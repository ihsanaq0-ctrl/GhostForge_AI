# GhostForge AI — Industry Readiness Plan

Last updated: 2026-07-23
Status at time of writing: **Not usable end-to-end.** Every observed screen (Dashboard,
AI Chat, Alerts, Cases, Approvals, Browser Automation) currently shows a connection,
auth, or "not found" error. Backend security/RBAC work from recent sessions is solid
(see git log and `2026-07-23-audit-findings.md` memory), but the running application
does not currently work for a user sitting in front of it. That is the most urgent
problem and must be fixed before anything else on this list matters.

Give this whole file to the coding agent as its working brief. Each phase has a **Definition
of Done** — don't mark a phase complete until every item in it is independently verified
(real command output, real screenshot, real test run), not assumed. This project has
a documented history of "complete" claims turning out to be false; do not repeat that
pattern here.

---

## PHASE 0 — Make the app actually work (do this first, before anything else)

### 0.1 Diagnose why every page is broken
Current observed errors, from screenshots taken just now:
- `/dashboard` → "Connection Error. Unable to load dashboard data. Ensure the backend is running."
- `/chat` → "WebSocket connection error. Trying REST fallback..."
- `/alerts`, `/cases`, `/approvals` → "Authentication temporarily unavailable. Try again later."
- `/browser` → "Failed to load browser tool: Not Found"

Do NOT fix these one at a time by patching error messages. First determine the actual
root cause:
1. Is the backend process running at all? Check directly (process list, port 8000
   listening, `curl http://localhost:8000/api/v1/health`).
2. If it's running, is the frontend pointed at the right URL/port? Check
   `NEXT_PUBLIC_API_BASE_URL` in the frontend env against where the backend actually
   listens.
3. Is this a CORS issue — backend reachable via curl but blocked from the browser?
   Check browser devtools network tab (not just the rendered error) for the real
   HTTP status/response on each failing request.
4. For the WebSocket error specifically: is there a WS endpoint actually implemented
   in the backend, or is the frontend trying to connect to something that was never
   built? Confirm before assuming it's just "not running."
5. For the Browser Automation "Not Found" error: this looks like a missing/misconfigured
   route or tool registration, not a connectivity issue. Trace it specifically — grep
   the frontend for where "Failed to load browser tool" is thrown and find what it
   was trying to fetch.

Report the actual root cause(s) before writing any fix. There may be more than one
distinct bug producing these symptoms — don't assume they're all the same issue.

### 0.2 Fix the error-handling anti-pattern
Alerts, Cases, and Approvals all show the identical string "Authentication temporarily
unavailable. Try again later." This is very likely a generic catch-all in the frontend
swallowing whatever the real error was (network failure, 500, 401, CORS, timeout — all
currently indistinguishable to the user). Fix this properly:
- Surface the real HTTP status and, where safe, the real error message from the backend
- Never show "authentication unavailable" for something that isn't actually an auth
  failure — that's actively misleading and will send anyone debugging this down the
  wrong path (including you)
- Add basic client-side logging of the real error to the browser console at minimum

### 0.3 Get the full stack running together, end to end, once
Not SQLite-in-memory, not backend-only. Bring up Docker Compose (Postgres, Redis,
Qdrant, backend, frontend, nginx if applicable) together and confirm:
- Login works
- Dashboard loads real (even if empty/seed) data
- Alerts/Cases/Approvals load without the auth-unavailable message
- Chat connects (WebSocket or REST fallback, whichever is actually intended to work)
- Browser Automation tool loads without "Not Found"

**Definition of Done for Phase 0:** A person can open the app fresh, log in, and every
nav item loads without an error banner. Screenshot each page working. This is the bar —
not "the API returns 200 in isolation," but "the actual UI works."

---

## PHASE 1 — Verify what's already claimed done (the trust debt)

This session's audits found a repeated pattern: claims of "complete" that were false
(90%→65%, Phase 5 "production hardening" with hardcoded credentials still in it, RBAC
silently broken for months, agents with hardcoded fake fallback data). Assume roughly
a third of *remaining* unaudited claims will need correction.

1. **IOC decrypt path** — `decrypt_field()` is imported in `services/ioc.py` but never
   called. Wire it up and prove it end-to-end with a real IOC record, not just the
   isolated round-trip test already written.
2. **Coverage pass on the 17 still-unverified `require_org_admin` endpoints** — same
   pattern already proven for team creation (real org/role fixtures, admin gets 200,
   non-admin gets 403).
3. **Spot-check remaining phase claims not yet touched**: Phase 3 (Learning Engine —
   confirmed in-memory only, is that acceptable for v1 or does it need a real backend
   before "complete"?), Phase 4.3 DFIR/Recon agents' hardcoded fallback data, Phase 7
   deployment/monitoring claims.
4. **Docs correction pass** — `docs/` describes LangGraph, CrewAI, Kafka, Firecracker
   microVMs that don't exist in the running code. Either update to match reality or
   explicitly label aspirational sections as roadmap, not current state. Anyone
   evaluating this platform will read the docs first.

**Definition of Done:** Every existing "✅ complete" claim in project memory/docs has
either been independently re-verified with a real test, or corrected.

---

## PHASE 2 — Security gaps specific to what this product does

1. **Prompt injection mitigation** — architectural exposure is mapped (user messages
   and tool-result content interpolated into LLM prompts, no delimiters, no
   sanitization) but not yet empirically tested against a live model. Get a real
   local model running (even small) and confirm actual susceptibility, then implement
   a real boundary — structured chat roles (`/api/chat` with role-separated messages)
   or explicit delimiters — and re-test.
2. **Rules-of-engagement / scope enforcement** — flagged since the original audit as
   never evaluated. For a platform that can run real C2/payload/red-team actions,
   there needs to be an explicit, enforced boundary on which targets/environments an
   operation is allowed to touch — not just an approval gate on who authorizes it.
   This is a deliberate design decision, not a quick patch.
3. **After-action reporting quality** — confirm the platform actually produces outputs
   a real security team could use (MITRE ATT&CK mapping, detection-gap analysis, an
   audit trail sufficient for compliance review). Findings and approvals need to tie
   together into something usable, not just exist as separate database rows.
4. **Full dependency/CVE audit** — run `pip-audit` (or equivalent) across the entire
   dependency tree, not just the two unmaintained libraries (`python-jose`, `passlib`)
   already flagged.

**Definition of Done:** Prompt injection has a real test result (not just architectural
risk), a scope-enforcement design decision has been made and implemented, and a
dependency audit report exists with no unaddressed critical CVEs.

---

## PHASE 3 — Prove it works under real conditions

1. **Full test suite against real Postgres + Redis + Qdrant** (not SQLite-in-memory).
   SQLite hides real constraint behavior, connection pooling, and query performance
   issues.
2. **Load/concurrency testing** — multi-agent, multi-tenant platform; confirm correct
   behavior under concurrent users, concurrent approval votes, and concurrent agent
   orchestration, not just one request at a time.
3. **Confirm CI/CD actually runs and gates merges** — workflow files existing in
   `.github/workflows/` doesn't mean they execute or block bad code. Verify directly
   (push a deliberately failing change to a test branch and confirm it's blocked).

**Definition of Done:** Test suite passes against real infra, one documented load test
exists with results, and CI is confirmed to actually gate merges.

---

## PHASE 4 — Operational readiness

1. **Secrets management** — move off `.env` defaults (including the
   `POSTGRES_PASSWORD=ghostforge` example default flagged earlier) toward a real
   secrets manager or at minimum confirm nothing ships with default credentials.
2. **Monitoring/alerting that actually fires** — confirm Prometheus/Grafana (if
   implemented) surfaces real signal, don't just check the endpoints exist.
3. **Incident-response plan for the platform itself** — if GhostForge is compromised
   or misused, what's the containment plan? Needed before external use, not after.

**Definition of Done:** No default secrets anywhere in the repo or deploy configs,
one alert has been triggered and confirmed to actually notify someone, and a written
IR plan exists.

---

## PHASE 5 — Controlled rollout (do this before calling it "industry ready")

1. **Pilot with one real but low-stakes user/team first** — not a full launch. Watch
   for the gap between "tests pass" and "a real analyst hits something unexpected."
2. **Third-party security review** — for a security product specifically, an external
   pentest or code audit before broader deployment is close to mandatory, both for
   your own confidence and for any client who will ask "who audited this."

---

## Ground rules for the agent working this plan

- **Never mark a phase or item done without showing real output.** A test that isn't
  run, a fix that isn't verified against the actual running app, or a claim made
  without evidence is exactly the pattern that produced the current state of this
  project (a UI that doesn't work despite months of "complete" claims underneath it).
- **When something is ambiguous or the right approach isn't obvious, stop and ask** —
  don't silently pick an interpretation and proceed. This has come up multiple times
  already (fernet_salt column scope, the org-id fallback design) and it's cheaper to
  ask than to unwind a silent wrong guess later.
- **Fix the root cause, not the symptom.** Phase 0 especially — don't patch each error
  message individually before understanding why the whole stack is down.
- One commit per logical change, with a real test result in the commit message,
  matching the discipline already established in this project's git history.
