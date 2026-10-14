#!/usr/bin/env bash
set -euo pipefail

install -o root -g 65534 -m 0640 -T /etc/letsencrypt/live/aitogy.asia/fullchain.pem /opt/transport/turn/certs/server.crt
install -o root -g 65534 -m 0640 -T /etc/letsencrypt/live/aitogy.asia/privkey.pem /opt/transport/turn/certs/server.key

cd /opt/transport
docker compose restart turn
