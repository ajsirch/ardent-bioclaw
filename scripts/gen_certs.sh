#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# gen_certs.sh — Generate a self-signed TLS certificate for ardent-bioclaw
#
# Usage:
#   bash scripts/gen_certs.sh              # defaults: localhost, 825-day validity
#   bash scripts/gen_certs.sh myhost.local 365
#
# Output: certs/server.key, certs/server.crt
#
# ── Moving to a production certificate ───────────────────────────────────────
# Option A — Let's Encrypt (free, auto-renewing):
#   1. Point a real domain at your server.
#   2. Install certbot: https://certbot.eff.org/instructions
#   3. Run: certbot certonly --standalone -d your.domain.com
#   4. Update .env:
#        SSL_CERT_PATH=/etc/letsencrypt/live/your.domain.com/fullchain.pem
#        SSL_KEY_PATH=/etc/letsencrypt/live/your.domain.com/privkey.pem
#   5. Mount those paths into the containers (docker-compose.yml volumes).
#   6. Set up auto-renewal: certbot renew is typically run via cron or systemd.
#
# Option B — Commercial CA (DigiCert, Sectigo, etc.):
#   1. Generate a CSR: openssl req -new -newkey rsa:4096 -nodes \
#        -keyout certs/server.key -out certs/server.csr \
#        -subj "/CN=your.domain.com/O=Your Org/C=US"
#   2. Submit server.csr to your CA; they return server.crt (and optionally a chain).
#   3. If they provide a chain, concatenate: cat server.crt chain.crt > fullchain.crt
#   4. Update .env paths and docker-compose.yml volumes accordingly.
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

HOSTNAME="${1:-localhost}"
DAYS="${2:-825}"
CERT_DIR="$(dirname "$0")/../certs"

mkdir -p "$CERT_DIR"

echo "Generating self-signed certificate for '${HOSTNAME}' (valid ${DAYS} days)..."

openssl req -x509 \
    -newkey rsa:4096 \
    -keyout "${CERT_DIR}/server.key" \
    -out    "${CERT_DIR}/server.crt" \
    -days   "${DAYS}" \
    -nodes \
    -subj   "/CN=${HOSTNAME}/O=Ardent BioClaw/C=US" \
    -addext "subjectAltName=DNS:${HOSTNAME},DNS:localhost,IP:127.0.0.1"

chmod 600 "${CERT_DIR}/server.key"
chmod 644 "${CERT_DIR}/server.crt"

echo ""
echo "Certificate written to:"
echo "  ${CERT_DIR}/server.crt"
echo "  ${CERT_DIR}/server.key"
echo ""
echo "NOTE: Browsers and curl will warn about this self-signed certificate."
echo "Use -k / --insecure with curl, or import certs/server.crt into your OS trust store."
echo ""
echo "To move to a production certificate, see the comments at the top of this script."
