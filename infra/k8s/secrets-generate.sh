#!/bin/bash
# GhostForge AI — Generate K8s Secrets from Template
#
# Usage:
#   bash infra/k8s/secrets-generate.sh
#
# This script generates a secure 02-secret.yaml with random values
# for the required secrets. Pipe the output to kubectl apply.
#
#   bash infra/k8s/secrets-generate.sh | kubectl apply -f -

set -euo pipefail

# Generate URL-safe hex secrets so passwords with /, +, or = cannot break DB URLs.
POSTGRES_PASSWORD=$(openssl rand -hex 24)
SECRET_KEY=$(openssl rand -hex 64)

cat <<EOF
apiVersion: v1
kind: Secret
metadata:
  name: ghostforge-secrets
  namespace: ghostforge
  labels:
    app.kubernetes.io/name: ghostforge
    app.kubernetes.io/part-of: ghostforge
type: Opaque
stringData:
  # ── Database ───────────────────────────────────────────────────────
  POSTGRES_PASSWORD: "${POSTGRES_PASSWORD}"
  POSTGRES_USER: "ghostforge"
  POSTGRES_DB: "ghostforge"

  # ── Security ───────────────────────────────────────────────────────
  SECRET_KEY: "${SECRET_KEY}"
  ACCESS_TOKEN_EXPIRE_MINUTES: "30"

  # ── External integrations (set these manually) ────────────────────
  WAZUH_BASE_URL: ""
  WAZUH_API_TOKEN: ""
  VELOCIRAPTOR_BASE_URL: ""
  VELOCIRAPTOR_API_KEY: ""
  MISP_BASE_URL: ""
  MISP_API_KEY: ""
  ABUSEIPDB_API_KEY: ""
  OTX_API_KEY: ""
  SLACK_WEBHOOK_URL: ""
  SMTP_HOST: ""
  SMTP_PORT: "587"
  SMTP_USER: ""
  SMTP_PASSWORD: ""
  SMTP_FROM: "ghostforge@ghostforge.ai"
EOF

echo ""
echo "# Generated: $(date -u)" >&2
echo "# Apply with: kubectl apply -f -" >&2
