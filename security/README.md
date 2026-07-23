# Security

This directory will contain security policies, RBAC configurations,
sandbox profiles, and threat models. The actual security implementation
lives in `backend/app/core/` (RBAC, auth, audit, encryption).

Planned:
- `approvals/` — Approval workflow definitions
- `policies/` — Security policies and standards
- `rbac/` — Role definitions and permission manifests
- `sandbox_profiles/` — Tool sandboxing profiles (seccomp, AppArmor)
- `threat_models/` — Threat models for the platform itself

See `docs/security_principles.md` and `docs/security_architecture.md`
for the current security documentation.
