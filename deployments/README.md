# Deployments

This directory will contain deployment configurations for different environments.

Planned:
- `lab/` — Single-node lab deployment configs
- `local/` — Local development deployment overrides
- `production/` — Production deployment with Terraform/Pulumi
- `saas/` — Future SaaS multi-tenant deployment

Current deployment is managed via `docker-compose.yml` in the project root
and `infra/k8s/` for Kubernetes. See `docs/deployment-guide.md` for details.
