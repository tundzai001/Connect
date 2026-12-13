"""Rover database metadata and verified, resumable import of the old file archive."""
from datetime import datetime, timezone
import hashlib
import logging
from pathlib import Path

from .base_firmware_store import list_releases, matching_releases, read_release, save_release, version_aliases
from .entities import RoverFirmwareRelease, utc_now
from .rover_firmware_routes import _load_latest, VERSION_PATTERN, ROVER_FIRMWARE_BIN, ROVER_FIRMWARE_TARGET

logger = logging.getLogger(__name__)


async def latest_rover_metadata(database):
    rows = await list_releases(database, RoverFirmwareRelease)
    if not rows:
        return {'target': ROVER_FIRMWARE_TARGET, 'version': None, 'files': {}, 'is_default': True}
    row = rows[0]
    return {'target': ROVER_FIRMWARE_TARGET, 'version': row['version'],
            'files': {ROVER_FIRMWARE_BIN: {'size': row['size'], 'sha256': row['sha256']}},
            'updated_at': row['uploaded_at'], 'uploaded_by': row['uploaded_by'],
            'download_url': row['download_url'], 'is_default': False}


async def _import_deleted(database, version):
    async with database.sessions() as session:
        rows = await matching_releases(session, RoverFirmwareRelease, version, for_write=True)
        row = next((entry for entry in rows if entry.version == version), None)
        if row is None and any(entry.deleted_at for entry in rows):
            return
        if row is None:
            row = RoverFirmwareRelease(version=version, size=0, sha256='', uploaded_by='Legacy import')
            session.add(row)
        row.content = None
        row.deleted_at = utc_now()
        await session.commit()


def _remove_empty(directory):
    if not any(directory.iterdir()):
        directory.rmdir()


async def _verify_import(database, version, digest):
    async with database.sessions() as session:
        rows = await matching_releases(session, RoverFirmwareRelease, version)
        active = [row for row in rows if row.deleted_at is None]
        stored_version = next((row.version for row in active if row.sha256 == digest), None)
    if not rows or (active and not stored_version):
        raise ValueError('Rover DB verification failed; legacy BIN retained')
    if stored_version:
        stored = await read_release(database, stored_version, RoverFirmwareRelease)
        if hashlib.sha256(stored).hexdigest() != digest:
            raise ValueError('Rover DB verification failed; legacy BIN retained')


async def _import_binary(settings, database, binary, latest):
    content = binary.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    version = binary.parent.name
    is_latest = latest.get('version') in version_aliases(version)
    if is_latest:
        info = latest.get('files', {}).get(ROVER_FIRMWARE_BIN, {})
        if (info.get('sha256') and info['sha256'].lower() != digest
                or info.get('size') is not None and info['size'] != len(content)):
            raise ValueError('Legacy Rover firmware does not match release metadata')
    created = await save_release(database, version, content,
        (latest.get('uploaded_by') or 'Legacy import') if is_latest else 'Legacy import',
        importing=True,
        model=RoverFirmwareRelease, max_bytes=settings.rover_firmware_max_bytes,
        uploaded_at=datetime.fromtimestamp(binary.stat().st_mtime, timezone.utc))
    await _verify_import(database, version, digest)
    binary.unlink()
    return int(created)


async def import_legacy_rover_releases(settings, database):
    root = Path(settings.rover_firmware_dir)
    releases = root / 'releases'
    if releases.is_symlink():
        raise ValueError('Legacy Rover release archive cannot be a symlink')
    if not releases.is_dir():
        return 0
    latest = _load_latest(root)
    imported = 0
    binaries = []
    for directory in sorted(releases.iterdir()):
        if directory.is_symlink() or not directory.is_dir() or not VERSION_PATTERN.fullmatch(directory.name):
            logger.warning('Skipping unsafe or unrecognized legacy Rover release directory')
            continue
        binary = directory / ROVER_FIRMWARE_BIN
        marker = directory / '.deleted'
        if binary.is_symlink() or marker.is_symlink():
            raise ValueError('Legacy Rover firmware cannot be a symlink')
        if marker.exists():
            await _import_deleted(database, directory.name)
            binary.unlink(missing_ok=True)
            marker.unlink()
        elif binary.is_file():
            binaries.append(binary)
            continue
        _remove_empty(directory)
    # A deletion marker can sort after a BIN using a different version prefix.
    for binary in binaries:
        imported += await _import_binary(settings, database, binary, latest)
        _remove_empty(binary.parent)
    _remove_empty(releases)
    if not releases.exists():
        (root / 'latest.json').unlink(missing_ok=True)
    return imported
