#!/bin/bash
# Generate self-signed development certificates for GhostForge AI.
#
# These are for LOCAL DEVELOPMENT ONLY. For production, use Let's Encrypt
# (certbot) or a proper CA-signed certificate.
#
# Usage: bash infra/certs/generate-dev-certs.sh

set -euo pipefail

CERTS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DAYS_VALID=3650  # 10 years for dev certs, avoids constant regeneration

echo "Generating self-signed dev certificates in $CERTS_DIR ..."

# Generate a private key
openssl genrsa -out "$CERTS_DIR/ghostforge-dev.key" 4096

# Generate a self-signed certificate
openssl req -new -x509 \
  -key "$CERTS_DIR/ghostforge-dev.key" \
  -out "$CERTS_DIR/ghostforge-dev.crt" \
  -days "$DAYS_VALID" \
  -subj "/C=US/ST=Development/L=Local/O=GhostForge AI/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,DNS:backend,DNS:frontend,DNS:*.ghostforge.local,IP:127.0.0.1"

echo ""
echo "✅ Dev certificates generated:"
echo "  Certificate: $CERTS_DIR/ghostforge-dev.crt"
echo "  Private key: $CERTS_DIR/ghostforge-dev.key"
echo ""
echo "⚠️  These are self-signed. Your browser will warn about them."
echo "   That's expected for local development."
