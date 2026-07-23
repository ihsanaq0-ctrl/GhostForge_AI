# Security

This directory contains security policies, network rules, and compliance configurations.

## Contents

- **Network policies** — see `../k8s/41-network-policy.yaml`
- **RBAC roles** — managed via backend (`backend/app/core/rbac.py`)
- **Secrets management** — see `../k8s/02-secret.yaml` (replace "changeme" values)
- **TLS certificates** — _(planned: Let's Encrypt automation)_
- **Compliance** — _(planned: SOC 2, ISO 27001 evidence collection)_
