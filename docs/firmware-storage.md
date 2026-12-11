# Firmware storage

Base 4G application releases are stored in PostgreSQL table `base_firmware_releases`.
Each version has its own BYTEA payload, SHA-256, size and upload metadata. New
versions never overwrite existing versions. Downloads read the BIN from the DB;
list queries omit the binary column. Include this table in database backups.

On startup, Connect imports the existing Base `latest.json` and `firmware.bin`
from `AITOGY_FIRMWARE_DIR` once. It verifies the old checksum and leaves the old
files untouched for rollback. Versions overwritten before this migration cannot
be recovered from that directory. Bootloader and partition assets used for USB
provisioning retain their existing compatibility download paths.

New manual uploads and GitHub imports write Base application BINs directly to the
database. `BASE_FIRMWARE_RELEASES_URL` still controls the GitHub source. The admin
release list exposes every stored Base version, with version-specific downloads.

Both Base and Rover release lists support confirmed admin deletion. Base deletion
removes the BIN payload and retains only a tombstone; Rover deletion removes its
versioned BIN file and leaves a tombstone in that release directory. GitHub sync
skips deleted versions. A deleted version cannot be reused: publish a new version.
The latest remaining version becomes the default; an empty archive has no update.
Rover keeps its existing file storage and OTA transport. Active Rover transfers
in the current server process block deletion of the image being sent.

Schema expansion is available through Alembic revision
`0008_base_firmware_releases`, `002_schema.sql`, or the existing automatic schema
creation setting. Roll back application code before removing the new table.
Keep a DB backup/export of newly uploaded BINs before a schema downgrade: old
application versions cannot read releases stored only in the new table.
