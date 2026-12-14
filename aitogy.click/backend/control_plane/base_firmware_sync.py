"""Import the Base 4G application BIN from its configured GitHub release."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from urllib.error import HTTPError

from .base_firmware_store import USB_SUPPORT_FILES, list_releases, save_release, usb_bundle_path, version_aliases, version_key
from .config import Settings
from .firmware_routes import ALLOWED_FIRMWARE_FILES, FIRMWARE_BIN, PARTITIONS_BIN, _load_firmware_metadata, _validate_image_header
from .rover_firmware_sync import (
    FetchBytes, FirmwareReleaseSyncError, _API_ACCEPT, _JSON_LIMIT, _atomic_write,
    _github_get, _read_asset, _release_source,
)

logger = logging.getLogger(__name__)


def fetch_base_firmware_release(settings: Settings, fetch_bytes: FetchBytes | None = None):
    if not settings.base_firmware_releases_url.strip():
        return None
    repository, api_url = _release_source(settings.base_firmware_releases_url)
    fetch = fetch_bytes or _github_get
    try:
        release = json.loads(fetch(api_url, _API_ACCEPT, _JSON_LIMIT))
    except HTTPError as error:
        if error.code == 404:
            return None
        raise
    if not isinstance(release, dict) or release.get('draft') or release.get('prerelease'):
        return None
    version = str(release.get('tag_name') or '')
    if not version_key(version):
        raise FirmwareReleaseSyncError('Base 4G release must use a stable version tag')
    assets = [asset for asset in release.get('assets', [])
              if isinstance(asset, dict) and asset.get('name') == FIRMWARE_BIN]
    # A release may be published before its application binary is attached.
    if not assets:
        return None
    if len(assets) != 1:
        raise FirmwareReleaseSyncError('Base 4G release has duplicate firmware.bin assets')
    image = _read_asset({FIRMWARE_BIN: assets[0]}, FIRMWARE_BIN, repository, version,
                        fetch, ALLOWED_FIRMWARE_FILES[FIRMWARE_BIN])
    if len(image) < 24:
        raise FirmwareReleaseSyncError('Base 4G firmware image is truncated')
    _validate_image_header(FIRMWARE_BIN, image)
    digest = hashlib.sha256(image).hexdigest()
    declared_digest = assets[0].get('digest')
    if declared_digest and declared_digest != f'sha256:{digest}':
        raise FirmwareReleaseSyncError('Base 4G firmware SHA-256 does not match GitHub')
    return release, version, image


def sync_latest_base_firmware_release(settings: Settings, fetch_bytes: FetchBytes | None = None) -> bool:
    fetched = fetch_base_firmware_release(settings, fetch_bytes)
    if fetched is None:
        return False
    release, version, image = fetched
    digest = hashlib.sha256(image).hexdigest()
    directory = Path(settings.firmware_dir)
    previous = _load_firmware_metadata(directory, settings.expected_agent_version)
    previous_key = version_key(previous.get('version')) if not previous.get('is_default') else None
    if previous_key and version_key(version) < previous_key:
        return False
    target = directory / FIRMWARE_BIN
    if previous_key == version_key(version) and target.is_file():
        if hashlib.sha256(target.read_bytes()).hexdigest() == digest:
            return False
        raise FirmwareReleaseSyncError('Base 4G release reuses a version with different firmware')
    directory.mkdir(parents=True, exist_ok=True)
    files = dict(previous.get('files') or {})
    files[FIRMWARE_BIN] = {'size': len(image), 'sha256': digest}
    metadata = {'version': version, 'target': 'ESP32', 'files': files,
                'updated_at': datetime.now(timezone.utc).isoformat(),
                'uploaded_by': 'GitHub Releases', 'source': 'github_release',
                'source_url': release.get('html_url'), 'is_default': False}
    _atomic_write(target, image)
    _atomic_write(directory / 'latest.json', json.dumps(metadata).encode())
    return True


def _cache_usb_assets(settings, release, version, digest, fetch_bytes):
    matching = [asset for asset in release.get('assets', [])
                if isinstance(asset, dict) and asset.get('name') in USB_SUPPORT_FILES]
    by_name = {asset['name']: asset for asset in matching}
    if by_name.keys() != set(USB_SUPPORT_FILES):
        return False
    if len(matching) != len(by_name):
        raise FirmwareReleaseSyncError('Base 4G release contains duplicate USB assets')
    directory = usb_bundle_path(settings.firmware_dir, version, digest)
    if all((directory / name).is_file() for name in USB_SUPPORT_FILES):
        return False
    repository, _ = _release_source(settings.base_firmware_releases_url)
    files = {}
    for name in USB_SUPPORT_FILES:
        content = _read_asset(by_name, name, repository, version, fetch_bytes or _github_get, ALLOWED_FIRMWARE_FILES[name])
        if name != PARTITIONS_BIN and len(content) < 24:
            raise FirmwareReleaseSyncError(f'Base 4G asset {name} is truncated')
        _validate_image_header(name, content)
        declared_digest = by_name[name].get('digest')
        if declared_digest and declared_digest != f'sha256:{hashlib.sha256(content).hexdigest()}':
            raise FirmwareReleaseSyncError(f'Base 4G asset {name} SHA-256 does not match GitHub')
        files[name] = content
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        _atomic_write(directory / name, content)
    return True


async def sync_base_firmware_database(settings, database, fetch_bytes=None):
    fetched = await asyncio.to_thread(fetch_base_firmware_release, settings, fetch_bytes)
    if fetched is None:
        return False
    release, version, image = fetched
    imported = await save_release(database, version, image, 'GitHub Releases',
                                  release.get('html_url'), importing=True)
    digest = hashlib.sha256(image).hexdigest()
    aliases = version_aliases(version)
    active = any(row['version'] in aliases and row['sha256'] == digest for row in await list_releases(database))
    if not active:
        return imported
    cached = await asyncio.to_thread(_cache_usb_assets, settings, release, version, digest, fetch_bytes)
    return imported or cached


async def base_firmware_release_sync_loop(settings: Settings, database=None) -> None:
    while True:
        try:
            if database is None:
                await asyncio.to_thread(sync_latest_base_firmware_release, settings)
            else:
                await sync_base_firmware_database(settings, database)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception('Could not sync Base 4G firmware from GitHub Releases')
        await asyncio.sleep(settings.base_firmware_sync_interval_seconds)
