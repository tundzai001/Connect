"""Import verified Rover firmware assets from the configured GitHub Releases page."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from pathlib import Path
import re
import secrets
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import Settings
from .rover_firmware_routes import ROVER_FIRMWARE_BIN, ROVER_FIRMWARE_TARGET

logger = logging.getLogger("backend.control_plane.rover_firmware_sync")

_SEMVER_PATTERN = re.compile(r"^[vV]?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_SHA256_PATTERN = re.compile(r"^[a-fA-F0-9]{64}$")
_REPO_PART_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+$")
_MANIFEST_NAME = "manifest.json"
_TARGET = ROVER_FIRMWARE_TARGET
_API_ACCEPT = "application/vnd.github+json"
_ASSET_ACCEPT = "application/octet-stream"
_USER_AGENT = "Aitogy-Connect-Rover-Firmware-Sync"
_JSON_LIMIT = 512 * 1024
_MANIFEST_LIMIT = 64 * 1024


class FirmwareReleaseSyncError(ValueError):
    """A GitHub release is present but does not meet Rover firmware requirements."""


FetchBytes = Callable[[str, str, int], bytes]


class _GitHubRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        parsed = urlsplit(new_url)
        host = (parsed.hostname or "").lower()
        allowed = host in {"github.com", "api.github.com"} or host.endswith(".githubusercontent.com")
        if parsed.scheme != "https" or not allowed:
            raise FirmwareReleaseSyncError("GitHub firmware asset redirected outside GitHub")
        return super().redirect_request(request, response, code, message, headers, new_url)


def _github_get(url: str, accept: str, max_bytes: int) -> bytes:
    request = Request(url, headers={"Accept": accept, "User-Agent": _USER_AGENT})
    opener = build_opener(_GitHubRedirectHandler())
    with opener.open(request, timeout=20) as response:
        content = response.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise FirmwareReleaseSyncError("GitHub release asset exceeds its configured size limit")
    return content


def _release_source(value: str) -> tuple[str, str]:
    parsed = urlsplit(value.strip())
    segments = parsed.path.strip("/").split("/")
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != "github.com"
        or parsed.query
        or parsed.fragment
        or len(segments) not in {3, 4}
        or segments[2] != "releases"
        or (len(segments) == 4 and segments[3] != "latest")
        or not _REPO_PART_PATTERN.fullmatch(segments[0])
        or not _REPO_PART_PATTERN.fullmatch(segments[1])
    ):
        raise FirmwareReleaseSyncError(
            "ROVER_FIRMWARE_RELEASES_URL must point to https://github.com/OWNER/REPO/releases"
        )
    repository = f"{segments[0]}/{segments[1]}"
    return repository, f"https://api.github.com/repos/{repository}/releases/latest"


def _version_key(value: str | None) -> tuple[int, int, int] | None:
    match = _SEMVER_PATTERN.fullmatch(value or "")
    return tuple(int(part) for part in match.groups()) if match else None


def _safe_log_value(value: object) -> str:
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


def _asset_url(asset: dict, repository: str, tag: str, name: str) -> str:
    url = str(asset.get("browser_download_url") or "")
    parsed = urlsplit(url)
    expected_path = f"/{repository}/releases/download/{tag}/{name}"
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com" or parsed.path.casefold() != expected_path.casefold():
        raise FirmwareReleaseSyncError(f"GitHub release has an invalid {name} download URL")
    return url


def _read_asset(
    assets: dict[str, dict], name: str, repository: str, tag: str, fetch_bytes: FetchBytes, max_bytes: int
) -> bytes:
    asset = assets.get(name)
    if asset is None:
        raise FirmwareReleaseSyncError(f"GitHub release is missing {name}")
    declared_size = asset.get("size")
    if type(declared_size) is not int or declared_size < 1 or declared_size > max_bytes:
        raise FirmwareReleaseSyncError(f"GitHub release {name} has an invalid size")
    content = fetch_bytes(_asset_url(asset, repository, tag, name), _ASSET_ACCEPT, max_bytes)
    if len(content) != declared_size:
        raise FirmwareReleaseSyncError(f"GitHub release {name} size does not match its asset metadata")
    return content


def _atomic_write(path: Path, content: bytes) -> None:
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        temporary.write_bytes(content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def fetch_rover_firmware_release(settings: Settings, fetch_bytes: FetchBytes | None = None):
    """Fetch and verify the latest stable release without writing firmware files."""
    releases_url = settings.rover_firmware_releases_url.strip()
    if not releases_url:
        return None
    repository, api_url = _release_source(releases_url)
    fetch = fetch_bytes or _github_get
    try:
        release_content = fetch(api_url, _API_ACCEPT, _JSON_LIMIT)
    except HTTPError as error:
        if error.code == 404:
            return None
        raise

    try:
        release = json.loads(release_content)
    except (TypeError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FirmwareReleaseSyncError("GitHub latest-release response is not valid JSON") from error
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None

    version = str(release.get("tag_name") or "")
    if not _version_key(version):
        raise FirmwareReleaseSyncError("GitHub Rover releases must use stable vMAJOR.MINOR.PATCH tags")
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise FirmwareReleaseSyncError("GitHub latest release has no assets list")
    assets_by_name: dict[str, dict] = {}
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if name in assets_by_name:
            raise FirmwareReleaseSyncError(f"GitHub release contains duplicate {name} assets")
        assets_by_name[name] = asset

    manifest_bytes = _read_asset(assets_by_name, _MANIFEST_NAME, repository, version, fetch, _MANIFEST_LIMIT)
    try:
        manifest = json.loads(manifest_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FirmwareReleaseSyncError("GitHub firmware manifest is not valid JSON") from error
    if (
        not isinstance(manifest, dict)
        or manifest.get("version") != version
        or manifest.get("target") != _TARGET
        or manifest.get("asset") != ROVER_FIRMWARE_BIN
    ):
        raise FirmwareReleaseSyncError("GitHub firmware manifest does not match the Rover release")

    max_bytes = settings.rover_firmware_max_bytes
    image_size = manifest.get("size")
    expected_digest = str(manifest.get("sha256") or "")
    if type(image_size) is not int or not 1 <= image_size <= max_bytes or not _SHA256_PATTERN.fullmatch(expected_digest):
        raise FirmwareReleaseSyncError("GitHub firmware manifest has an invalid size or SHA-256")

    image = _read_asset(assets_by_name, ROVER_FIRMWARE_BIN, repository, version, fetch, max_bytes)
    if len(image) != image_size:
        raise FirmwareReleaseSyncError("GitHub firmware size does not match the manifest")
    if not image or image[0] != 0xE9:
        raise FirmwareReleaseSyncError("GitHub firmware is not an ESP32 app image")
    digest = hashlib.sha256(image).hexdigest()
    if digest != expected_digest.lower():
        raise FirmwareReleaseSyncError("GitHub firmware SHA-256 does not match the manifest")

    return release, version, image


async def sync_latest_rover_firmware_release(settings, database, fetch_bytes=None):
    from .base_firmware_store import save_release
    from .entities import RoverFirmwareRelease
    fetched = await asyncio.to_thread(fetch_rover_firmware_release, settings, fetch_bytes)
    if fetched is None:
        return False
    release, version, image = fetched
    return await save_release(database, version, image, 'GitHub Releases',
        release.get('html_url'), importing=True, model=RoverFirmwareRelease,
        max_bytes=settings.rover_firmware_max_bytes)


async def rover_firmware_release_sync_loop(settings: Settings, database) -> None:
    while True:
        try:
            await sync_latest_rover_firmware_release(settings, database)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Could not sync Rover firmware from GitHub Releases")
        await asyncio.sleep(settings.rover_firmware_sync_interval_seconds)
