# Agents

This directory will contain standalone agent service implementations.
The actual agent implementations currently live in `backend/app/agents/`.

Planned standalone agents:
- `browser/` — Browser automation agent
- `detection_engineering/` — Detection rule authoring agent
- `dfir/` — Digital forensics and incident response agent
- `orchestrator/` — Multi-agent orchestrator
- `recon/` — Reconnaissance agent
- `safety/` — Safety and approval agent
- `shared/` — Shared agent utilities and contracts
- `soc/` — SOC operations agent
- `threat_hunting/` — Threat hunting agent

These are currently bundled in the backend for development velocity and may
be split into independent services later. See `backend/app/agents/` for
the current implementations.
