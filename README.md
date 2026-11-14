# Aitogy Connect

Self-hosted Raspberry Pi Connect-style control plane for Linux devices.

## Runtime boundaries

```text
Browser ── HTTPS / WebSocket signaling ── connect.aitogy.com
                                      │
                                      ├── PostgreSQL: users, devices, commands, events
                                      ├── MQTT primary control/telemetry ── aitogy.asia
                                      └── STUN direct candidates + TURN relay fallback ── aitogy.asia

Linux agent ── MQTT heartbeat/commands
            └─ WebSocket control + WebRTC shell endpoint
```

`connect.aitogy.com` serves the UI and FastAPI API. `aitogy.asia` hosts the MQTT and
TURN infrastructure. The agent does not run Flask, a local web server, zrok,
nginx or a public tunnel.

The API binds to `127.0.0.1:8002` in production; point the existing HTTPS
reverse proxy for `connect.aitogy.com` at that local port. Production runs
directly from `server.py` on the host. Docker is reserved for transport
infrastructure on `aitogy.asia`.

MQTT is selected per agent, not only per broker: a command or signaling packet
uses MQTT only while that agent has a fresh MQTT heartbeat. Otherwise it is
sent through the agent's authenticated WebSocket. This prevents an online
broker from hiding an offline device.

## Agent enrollment

An agent creates and persists its own stable device ID. For unattended
enrollment, choose **Pair agent** in the dashboard, copy the one-time command
to the Pi, and restart `agent_connect`. The agent calls
`POST /api/devices/register`, receives a random device token and a derived
per-device command key, stores them in separate mode-600 files
(`/agent_connect/device.token` and `command.key`), and then starts MQTT
plus authenticated WSS fallback. Human-readable metadata stays in
`agent.json`; restarting the service reuses these files and does not issue new
credentials. The pairing token is consumed once and is never stored in
PostgreSQL in plaintext. For an already-connected unprovisioned agent, **Set up
agent** performs the same credential exchange over MQTT.

## Start the Click web runtime

Python 3.11+ and PostgreSQL are required.

```bash
cd aitogy.click
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
alembic -c backend/alembic.ini upgrade head
python server.py
```

On Windows PowerShell:

```powershell
Set-Location aitogy.click
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item .env.example .env
alembic -c backend\alembic.ini upgrade head
python server.py
```

`python -m backend` is equivalent. The UI is served at `http://127.0.0.1:8002`.
Authentication is enabled by default. Set `JWT_SECRET` in production. The
first startup creates the bootstrap administrator in PostgreSQL when
`BOOTSTRAP_ADMIN_USERNAME` and `BOOTSTRAP_ADMIN_PASSWORD` are configured.
`BOOTSTRAP_ADMIN_EMAIL` remains accepted as a legacy alias. Use a unique
password and rotate it immediately if it has ever been exposed.

## PostgreSQL with pgAdmin

Open [`aitogy.click/backend/sql/001_create_database.sql`](aitogy.click/backend/sql/001_create_database.sql)
while connected to the maintenance database and run it. Then reconnect pgAdmin
to database `aitogy` and run [`aitogy.click/backend/sql/002_schema.sql`](aitogy.click/backend/sql/002_schema.sql).
Replace every placeholder password before execution. Put the resulting
connection string in `.env` as `DATABASE_URL`.

For production, set `ENVIRONMENT=production`, `AUTO_CREATE_SCHEMA=false`, and
run the Alembic command once before `python server.py`. If you initialize
through pgAdmin instead, the SQL script records revision `0006_base_permissions` for
new databases and known older revisions. It leaves unknown revisions unchanged.

The backend disables Windows console Quick Edit at startup so selecting
text in CMD does not pause the server. It writes rotating logs to
`logs/server.log`.

The complete backend configuration is in `aitogy.click/.env.example`.
`AGENT_VERSION=1.2.8` is the agent version required for synchronization.
Successful dashboard polling is quiet by default; failures and control actions
remain visible. Set `ACCESS_LOG_POLLING_ENABLED=true` to inspect polling traffic,
or `ACCESS_LOG_ENABLED=false` to disable all HTTP access logs. `LOG_LEVEL=info`
controls application verbosity, and `LOG_USE_COLORS=false` avoids ANSI escapes
in Windows CMD. Restart the backend after editing `.env`.

To keep the direct process running after a Windows login session closes, use
Task Scheduler with `.venv\Scripts\python.exe`, argument `server.py`, and the
repository root as `Start in`. The application reads `.env` from that root.

## Network ports

`connect.aitogy.com` uses [`aitogy.click/nginx/connect.aitogy.com.conf`](aitogy.click/nginx/connect.aitogy.com.conf)
and proxies both HTTP and WebSocket traffic to `127.0.0.1:8002`.

- `aitogy.click`: expose TCP `80` and `443`; keep `8002` bound to loopback.
- `aitogy.click` outbound: allow TCP `1883` to `aitogy.asia` for MQTT.
- `aitogy.asia`: expose TCP `1883`, TCP/UDP `3478`, TCP `5349`, and the
  coturn UDP relay range `49152-65535`.

Agents connect to `aitogy.asia:1883` for MQTT and to
`wss://connect.aitogy.com/ws/agent/...` for fallback and signaling. Browser and
agent attempt WebRTC directly, then use TURN at `aitogy.asia`; if ICE still
fails, the shell switches to the authenticated WSS tunnel on Connect.

## Start transport infrastructure on aitogy.asia

The MQTT broker on port `1883` is already provisioned and is intentionally not
duplicated here. Start only coturn from the infrastructure folder:

```bash
cd aitogy.asia/infrastructure
cp turn/coturn.conf.example turn/coturn.conf
# Set the TURN secret, public IP and TLS certificates before startup.
docker compose up -d
docker compose ps
```

The Compose service uses host networking for TURN's UDP relay range and
`restart: unless-stopped`. It has no dependency on the Click web process, so a
web-server outage does not stop the Asia container.

## Linux agent

The setup script runs code from the directory that contains the cloned agent
repository, creates the venv there, installs the Python dependencies, and
creates/starts the simple `agent_connect.service`. Runtime state is separate
in `/agent_connect`. `credentials.json` is the private atomic credential bundle;
`agent.json`, `device.token`, and `command.key` remain compatibility mirrors.
`commands.json` stores bounded command intents and results; `pairing.token`
is consumed once during registration. On upgrade, it copies an existing
`/var/lib/agent_connect` state directory into `/agent_connect` once, so the
device keeps its existing credentials.

The edge release version is declared directly in `agent/agent.py` as
`AGENT_VERSION = "1.2.8"` and reported in inventory and heartbeat messages.
Environment variables cannot override this version. Update the source code
and restart `agent_connect` on each edge device to deploy a new release.

Set `AITOGY_MQTT_PASSWORD` in `/etc/agent_connect.env` before starting the
service. The installer loads that file; keep it outside the repository and
restrict it with `sudo chmod 600 /etc/agent_connect.env`.

Agent WebSocket connections require WSS for remote hosts. Plain WS remains
available on loopback for local development. Existing deployments that require
unencrypted LAN WebSocket can temporarily set `AITOGY_ALLOW_INSECURE_WS=true`
in the agent environment while migrating to WSS; this exposes the device token
to the network. Restart the agent after changing its environment.

```bash
cd agent
sudo bash setup-service.sh
sudo journalctl -u agent_connect -f
```

After installation, the two directories have separate purposes. The code path
is whatever directory was created by `git clone`:

```bash
git clone https://github.com/tundzai001/Connect.git

cd Connect/agent                # agent.py, requirements.txt, venv
cd /agent_connect                # agent.json, device.token, command.key
```

The pairing command writes `/var/lib/agent_connect/pairing.token`, fixes its
owner and mode, and restarts the service. The agent removes that file after a
successful enrollment.

The service runs directly from the agent folder. The agent derives a stable
device ID from Linux machine identity and persists its metadata and credentials
under `/var/lib/agent_connect`. MQTT carries
heartbeat, inventory and commands; the WebSocket remains available for
fallback/signaling; an interactive shell is negotiated over WebRTC and uses
TURN only when direct connectivity fails.

## Project layout

```text
aitogy.click/server.py                    direct production entrypoint
aitogy.click/backend/control_plane/       FastAPI, PostgreSQL, MQTT and signaling
aitogy.click/backend/sql/                 pgAdmin bootstrap SQL
aitogy.click/frontend/index.html         landing shell (public build source)
aitogy.click/frontend/app.html           authenticated dashboard shell
aitogy.click/frontend/login.html         sign-in shell
  aitogy.click/frontend/css/               UI source styles (dashboard modules are under css/dashboard)
  aitogy.click/frontend/js/                UI source scripts (dashboard modules are under js/dashboard)
aitogy.click/frontend/assets/            source vector/media assets
aitogy.click/frontend/dist/              only public browser assets (/assets)
aitogy.click/scripts/build_frontend.py   public asset build/copy step
agent/agent.py                            single-file Linux agent runtime
agent/requirements.txt                    agent-only Python dependencies
agent/setup-service.sh                    creates agent_connect.service
aitogy.click/nginx/                      HTTPS reverse proxy and Certbot hooks
aitogy.asia/infrastructure/turn/         STUN/TURN config
aitogy.asia/infrastructure/docker-compose.yml  Asia Docker runtime
tests/                                    architecture contract tests
```
