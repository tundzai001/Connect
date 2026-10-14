# Transport infrastructure

Deploy this folder on `aitogy.asia` with Docker Compose:

- `turn/`: coturn STUN/TURN relay.
- `docker-compose.yml`: starts coturn independently from the web server.

The shell tunnel fallback is the authenticated WSS path on `connect.aitogy.com`;
this host does not need a second relay application.

MQTT is already provisioned at `aitogy.asia:1883`; this repository only
consumes it through the credentials in the control-plane `.env`.

The sibling `../agent` folder contains the Linux agent source and installer;
it is not a service that runs inside this Docker Compose project. The control
plane runs on `connect.aitogy.com` and connects to this server through MQTT.
Agents also connect to the broker directly; WebSocket fallback and browser
signaling stay on the HTTPS control-plane host.

Replace every `REPLACE_*` value and install real TLS certificates before
exposing either listener.

```bash
cp turn/coturn.conf.example turn/coturn.conf
docker compose up -d
docker compose ps
```
