# GhostForge AI

![CI/CD](https://github.com/USER/REPO/actions/workflows/ci.yml/badge.svg)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)]()
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)]()
[![Next.js 14](https://img.shields.io/badge/next.js-14-black.svg)]()
[![Code Coverage](https://img.shields.io/badge/coverage-53%25-yellowgreen.svg)]()

GhostForge AI is an enterprise-grade autonomous purple-team AI cybersecurity operations platform. It combines defensive security operations, controlled adversary simulation, DFIR automation, threat hunting, browser automation, multi-agent AI orchestration, and memory systems into a secure, auditable, human-governed platform.

GhostForge AI is not a hacking framework, exploit kit, malware framework, or autonomous offensive tool. It is designed for authorized cybersecurity operations, security validation, SOC augmentation, and detection engineering.

## Product Vision

GhostForge AI exists to help security teams reason, investigate, validate, and respond faster across the full purple-team lifecycle.

The platform gives defenders a structured AI operations layer that can:

- Triage alerts and incidents.
- Enrich indicators of compromise.
- Coordinate specialized AI agents.
- Automate repeatable SOC workflows.
- Support controlled adversary simulation.
- Generate and validate detections.
- Preserve institutional memory across incidents.
- Integrate with SIEM, DFIR, threat intelligence, and browser-based tools.

The long-term vision is an open-source foundation that can grow into a production-grade cybersecurity platform for local labs, enterprise SOCs, managed security providers, and future SaaS deployments.

## Mission Statement

GhostForge AI's mission is to make advanced purple-team operations safer, faster, and more accessible by combining AI reasoning, security automation, memory, and human approval controls inside a secure-by-design cybersecurity operations platform.

## System Identity

GhostForge AI is:

- An autonomous purple-team AI operations platform.
- A security workflow orchestration system.
- A SOC and DFIR augmentation layer.
- A controlled adversary simulation coordinator.
- A memory-driven cybersecurity intelligence platform.
- A modular open-source foundation for future enterprise integrations.

GhostForge AI is not:

- A hacking tool.
- A malware platform.
- An exploit framework.
- An uncontrolled autonomous red-team agent.
- A replacement for authorized human security operators.

## Core Capabilities

- Blue team alert triage and SOC automation.
- Threat intelligence enrichment.
- MITRE ATT&CK mapping.
- Detection engineering and Sigma rule support.
- Threat hunting workflow execution.
- Red team reconnaissance orchestration for authorized scopes.
- Controlled adversary simulation with human approval.
- DFIR workflow automation.
- Browser automation for security dashboards and reporting.
- Multi-agent AI task planning and coordination.
- Short-term, long-term, and semantic memory.
- Secure tool execution through isolated containers.
- Full audit logging for prompts, actions, approvals, tools, and outputs.

## Initial Open-Source Tech Stack

| Layer | Technology |
| --- | --- |
| Backend API | FastAPI |
| Frontend UI | Next.js |
| AI orchestration | Custom (BaseAgent + AgentRegistry) — LangGraph under evaluation for future stateful workflows |
| Agent framework | Custom (BaseAgent + AgentRegistry) — CrewAI under evaluation for future role-based agents |
| Database | PostgreSQL |
| Cache and queue | Redis |
| Vector database | Qdrant |
| Tool sandbox | Docker |
| Browser automation | Playwright |
| SIEM integration | Wazuh |
| DFIR integration | Velociraptor |
| Recon and validation | Nmap, Nuclei |
| CI/CD | GitHub Actions |
| Observability | Prometheus, Grafana |

The initial stack must remain open-source and free. Future paid or enterprise integrations should be added through modular adapters without changing the core architecture.

## Architecture Principles

- Security-first design.
- Zero-trust assumptions between users, services, agents, tools, and networks.
- Human approval for dangerous actions.
- Least privilege access for every component.
- Isolated tool execution.
- Auditable AI decisions and tool outputs.
- Modular integrations.
- API-first backend design.
- SaaS-ready tenancy boundaries.
- Local-first development with cloud deployment support.

## Recommended Repository Strategy

GhostForge AI should start as a monorepo during early product development. A monorepo keeps architecture, shared contracts, documentation, Docker infrastructure, tests, and local development workflows aligned while the product is still moving quickly.

Large components can be split into separate repositories later when ownership, release cadence, or security boundaries require it.

## Repository Structure

```text
ghostforge-ai/
  backend/
  frontend/
  agents/
  memory/
  integrations/
  security/
  sandbox/
  infra/
  tests/
  docs/
  scripts/
  .github/
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full architecture pattern and [docs/DEVELOPER_SETUP.md](docs/DEVELOPER_SETUP.md) for development setup.

## Safety Model

GhostForge AI uses a human-in-the-loop safety model. Dangerous actions must be explicitly classified, gated, approved, logged, and executed only inside authorized boundaries.

Examples of actions requiring approval:

- Exploitation attempts.
- Payload execution.
- Credential attacks.
- Network pivoting.
- Destructive commands.
- Production environment changes.
- External scanning beyond approved scope.

## Deployment Philosophy

GhostForge AI must support:

- Local development deployment.
- Single-node lab deployment.
- Cloud VPS deployment.
- Enterprise container deployment.
- Future Kubernetes and SaaS deployment.

The same core services should run consistently across environments through Docker-based infrastructure, explicit environment configuration, and isolated service boundaries.

## Documentation

### Getting Started
- [Quick Start Guide](START_HERE.md) — initial configuration setup
- [Developer Setup Guide](docs/DEVELOPER_SETUP.md) — full dev environment setup
- [Security Hardening Guide](docs/SECURITY_HARDENING.md) — production security checklist

### Infrastructure
- [Architecture Overview](infra/docs-ARCHITECTURE.md) — system architecture and design
- [Setup Guide](infra/docs-SETUP_GUIDE.md) — infrastructure setup
- [Troubleshooting](infra/docs-TROUBLESHOOTING.md) — common issues and solutions

### Reference
- [Makefile Reference](MAKEFILE_QUICK_REFERENCE.md) — build and dev commands
- [Docker Setup](README_DOCKER.md) — Docker deployment guide
- [Workflows](README_WORKFLOWS.md) — CI/CD workflow reference
- [Phase 2 Documentation Index](PHASE_2_DOCUMENTATION_INDEX.md) — comprehensive docs index

### Audit Reports
- [Independent Audit](INDEPENDENT_AUDIT.md) *(July 2026)* — full-stack security audit
- [Comprehensive Repository Audit](COMPREHENSIVE_REPOSITORY_AUDIT.md) *(June 2026)* — investment-grade assessment
- [Roadmap to Grade A](PHASED_ROADMAP_TO_GRADE_A.md) — phased improvement plan

## License

License selection is pending. The recommended starting point is Apache-2.0 for enterprise-friendly open-source adoption, unless the project later needs stronger copyleft protections.
 
"# GhostForge_AI" 
