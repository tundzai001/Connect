#!/usr/bin/env bash
set -euo pipefail

: "${RENEWED_LINEAGE:?Certbot must supply the renewed certificate directory}"

install -o root -g 65534 -m 0640 -T "$RENEWED_LINEAGE/fullchain.pem" /opt/transport/turn/certs/server.crt
install -o root -g 65534 -m 0640 -T "$RENEWED_LINEAGE/privkey.pem" /opt/transport/turn/certs/server.key

cd /opt/transport
docker compose restart turn
