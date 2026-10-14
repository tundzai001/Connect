# Aitogy Connect backend

This folder contains the FastAPI control plane used by `connect.aitogy.com`.

- PostgreSQL stores users, devices, commands and agent events.
- MQTT at `aitogy.asia` is the primary control/telemetry transport.
- WebSocket is the agent fallback and WebRTC signaling path.
- Presence is tracked per agent; stale heartbeats are expired before dispatch.
- STUN/TURN ICE configuration is returned for browser WebRTC sessions; shell
  data does not pass through the HTTP API.

Run locally from the `aitogy.click` folder with `python -m backend`.
