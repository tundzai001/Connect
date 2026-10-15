# Connect reliability and permission review

## Changes

- Membership downgrade, shell permission removal, and member removal invalidate
  browser grants without deleting agent credentials. Unbinding and project or
  group deletion retain their existing device revocation behavior.
- Shell grants and browser shell connections require explicit shell permission
  for members. Project owners and administrators retain access; viewers cannot
  open shells. Shells run as the configured agent service user.
- The generic command endpoint accepts only `ping`, `agent.info`, and
  `system.info`. Rename, provisioning, revocation, and signaling use their
  dedicated operations and permission checks.
- Rename completes only after the agent acknowledges it. Failed delivery does
  not optimistically rename the database record. The dashboard retains input
  and reports failures instead of closing immediately.
- Unknown, wrong-device, and duplicate terminal command results are ignored.
  Replaying an old name ACK cannot overwrite a newer completed name change.
  Result updates lock the command row; success requires `ok: true`.
- Replacing a WebSocket connection stops the previous agent instance without
  deleting credentials. Cancellation joins both socket I/O tasks. Agent shutdown
  also works when no WebSocket task was started.
- WebSocket and MQTT queues have a limit of 256 messages. A full backend socket
  queue rejects additional traffic; disconnect messages take priority. Agent
  socket output applies backpressure.
- Failures before the authoritative publication point return a failed command
  and restore the in-memory name and credentials. A post-publication fsync
  failure remains pending until its durable generation is confirmed. Credential revocation still closes sessions if disk updates
  fail. Disk or permission errors require operator intervention.
- Permission controls restore their previous value after failed saves and show
  an accessible error. Older device-list responses cannot overwrite newer
  filter results. Hidden browser tabs stop periodic polling.
- Management grids collapse to one column on narrow screens.

## Verification

Run with the backend and agent dependencies installed:

```sh
python -m unittest discover -s tests
node --test tests/test_dashboard_*.mjs
python aitogy.click/scripts/build_frontend.py
```

Browser checks exercised rename and permission failure/retry with mocked APIs,
including a 375px viewport and reduced motion. They did not change production
users, permissions, or devices.

## Recovery guarantees added in agent 1.2.8

- Provisioning locks the PostgreSQL device row and commits the token hash and
  command together. Same-name concurrent requests reuse the active command;
  conflicting names receive HTTP 409. A client request ID also reuses the
  original command after a lost response or backend restart.
- Pairing-token registration derives stable credentials for that token and
  device. Lost-response retries return the original credentials within the
  token's validity window; they cannot claim another device or revive revoked
  credentials. Pairing cannot overwrite an active dashboard activation.
  First-contact device creation uses a PostgreSQL upsert.
- The agent retries transient pairing failures without blocking MQTT startup.
  Persistence failure retains the pairing token for retry; invalid or expired
  tokens stop automatic retry and require a new token.
- The dashboard saves the request ID in session storage before POST. Reloading
  the tab resumes that request. Temporary delivery failure retries its original
  command instead of rotating credentials.
- Command results are persisted before ACK transmission. MQTT and WebSocket
  reconnection replay durable results, including after restart and command
  expiry. Duplicate deliveries serialize on the agent and return the cached
  result without repeating the action. The journal retains 512 entries.
- Validated command intents are persisted before execution. A crash after the
  credential/name commit but before the result write is recovered automatically
  on reconnect by matching durable state to the original intent. Unknown
  interrupted actions report an unknown result; they are not blindly repeated.
- `credentials.json` commits identity, name, and both credentials atomically,
  with private permissions and fsync. Compatibility mirror failures do not
  invalidate a successful authoritative commit. An unreadable bundle or journal
  fails closed rather than silently trusting stale secrets or forgetting IDs.
- Old-generation provisioning ACKs and mismatched credential heartbeats cannot
  activate a newer request. Names update from successful activation ACKs.

## Integration verification

`tests/test_provision_postgres.py` runs only with an explicitly supplied isolated
PostgreSQL database whose name ends in `_connect_test`:

```sh
CONNECT_TEST_DATABASE_URL=postgresql+asyncpg://USER@127.0.0.1:PORT/DB_connect_test \
  python -m unittest discover -s tests
```

Real PostgreSQL checks cover 20 concurrent requests, lost responses, conflicting
names, cancellation after commit, delivery failures, rollback of failed inserts,
backend restart, stale ACK/heartbeat rejection, ACK recovery after agent
restart and command expiry, pairing-token response loss and retry, pairing
versus activation conflicts, and concurrent first contact. Browser verification also covers losing a POST
response, reloading the page, and retrying with the same request ID.

## Rollout and rollback

Update the backend and agents to 1.2.8. Existing ID-only command journals and
legacy credential files migrate automatically without changing device identity.
The backend can accept old agent envelopes during the rollout; result replay
requires the new agent.

The new agent always reads `credentials.json` when present. Before downgrading
an agent, stop its service, verify/export the bundle into the legacy credential
files and `agent.json`, and export journal IDs into the old JSON list format.
Do not simply run an old binary against a version 2 journal. Keep a private
backup of the complete state directory; never print credentials in logs.

## Deployment checks

Broker ACLs, physical power-loss behavior, fleet load, and telemetry/audit
retention still require deployment-level validation. Port 1883 remains the
configured transport. The WebSocket registry remains local to one backend
process. These environmental checks are distinct from the recovery regressions
verified above; this report does not claim that a deployment was performed.
