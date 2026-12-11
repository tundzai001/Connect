# Firmware storage

Base 4G and Rover application releases are stored in PostgreSQL tables
`base_firmware_releases` and `rover_firmware_releases`. Each version has a BYTEA
payload, SHA-256, size and upload metadata. New versions never overwrite existing
versions. Include both tables in database backups. List queries omit binary data;
version-specific downloads read the BIN directly from the database.

Manual uploads and GitHub imports write application BINs directly to the DB.
`BASE_FIRMWARE_RELEASES_URL` and `ROVER_FIRMWARE_RELEASES_URL` select their sources.
GitHub Rover imports still require a valid manifest with matching size and SHA-256.
Rover OTA pins the DB BIN in memory and sends its ordered MQTT chunks without a
temporary firmware file; command signing and image validation remain unchanged.

## Existing archives

At startup, Connect imports the old Base `latest.json` and `firmware.bin` from
`AITOGY_FIRMWARE_DIR`. These Base files remain available for rollback. Versions
previously overwritten in that directory cannot be recovered from it. Bootloader
and partition assets used by USB provisioning retain their compatibility paths.

Rover startup scans every version under `AITOGY_ROVER_FIRMWARE_DIR/releases`,
imports its BIN, commits the DB transaction, reads the stored bytes back and checks
SHA-256 before removing that source BIN. The latest version's old checksum and
size are also checked when available. Old `.deleted` markers become DB tombstones.
Empty version directories and the obsolete latest metadata are then removed.
New uploads, downloads, OTA and GitHub sync never use this directory as a fallback.

An interrupted import resumes safely: already committed versions are not rewritten,
and a BIN that failed DB storage or verification stays on disk for a retry. Invalid
metadata/checksums stop import instead of discarding the source. Unknown directories
and symlinks are not followed. Deploy with old backend workers stopped so the old
file-based writer cannot race migration.

## Deletion and rollback

Both lists support confirmed administrator deletion. Deletion removes the DB BIN
payload and retains a small tombstone so sync or a stale archive cannot resurrect
that version. Publish a new version rather than reusing a deleted one. The highest
remaining semantic version is the default (upload order for non-semantic labels).
An empty archive has no update. Current-process Rover transfers block deletion of
the version being sent; a transfer already holding BIN bytes remains independent
of later archive changes in another worker.

Schema expansion is available through Alembic revisions
`0008_base_firmware_releases` and `0009_rover_firmware_releases`, `002_schema.sql`,
or the existing automatic schema creation setting.

Before rolling back to file-based backend code, export each active Rover DB BIN to
`releases/<version>/firmware.bin`, verify its SHA-256, and recreate `latest.json`
from the chosen version's metadata. Export the latest Base BIN and metadata too if
it was uploaded after the Base migration. Stop the backend during export and keep
a DB backup. Only remove the new tables after rollback and export are verified;
a schema downgrade drops their stored binaries and deletion markers.
