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
  Result updates lock the command row; success requires `ok: true`.
- Replacing a WebSocket connection stops the previous agent instance without
  deleting credentials. Cancellation joins both socket I/O tasks. Agent shutdown
  also works when no WebSocket task was started.
- WebSocket and MQTT queues have a limit of 256 messages. A full backend socket
  queue rejects additional traffic; disconnect messages take priority. Agent
  socket output applies backpressure.
- Persistence failures return a failed command and restore the in-memory name
  and credentials. Credential revocation still closes sessions if disk updates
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

## Remaining production checks

- Exercise concurrent provisioning from multiple clients against PostgreSQL.
  Provisioning does not yet provide a request idempotency key across clients or
  after a lost POST response.
- Exercise MQTT broker ACLs, broker restart, and long network outages with real
  devices. Port 1883 remains the configured transport.
- Command deduplication persists IDs, but does not replay cached results after
  restart. Losing an ACK can still leave a command awaiting confirmation.
- Credential files are individually replaced atomically, not as one transaction.
  A filesystem failure between files needs recovery and must not be described
  as a successful activation.
- Load-test the expected fleet size and choose telemetry/audit retention. The
  current WebSocket registry is local to one backend process.

These checks are not a claim that the whole deployment is production-ready.
