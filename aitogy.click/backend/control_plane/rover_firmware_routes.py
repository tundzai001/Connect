"""Rover-only firmware releases for ESP32 monitoring devices."""

from __future__ import annotations

from datetime import datetime, timezone
from datetime import timedelta
import hashlib
import json
import logging
from pathlib import Path
import re
import secrets
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from .config import Settings
from .entities import Command, Device, User, utc_now
from .security import derive_device_command_key, sign_rover_ota_manifest
from .workspace_routes import require_device_role

logger = logging.getLogger("backend.control_plane.rover_firmware")

ROVER_FIRMWARE_TARGET = "ESP32_ROVER_MONITORING"
ROVER_FIRMWARE_BIN = "firmware.bin"
LATEST_META_FILE = "latest.json"
VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,31}$")


def _load_latest(firmware_dir: Path) -> dict[str, Any]:
    meta_file = firmware_dir / LATEST_META_FILE
    if meta_file.exists():
        try:
            metadata = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(metadata, dict) and metadata.get("version"):
                return metadata
        except (OSError, ValueError):
            logger.warning("Could not read Rover firmware metadata from %s", meta_file)
    return {"target": ROVER_FIRMWARE_TARGET, "version": None, "files": {}, "is_default": True}


def _safe_version(version: str) -> str:
    if not VERSION_PATTERN.fullmatch(version):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid Rover firmware version")
    return version


async def _record_upload_audit(add_audit, database, user: Any, version: str, size: int, digest: str) -> None:
    if not add_audit or not database:
        return
    try:
        async with database.sessions() as session:
            add_audit(
                session,
                "rover_firmware.uploaded",
                user,
                details={"target": ROVER_FIRMWARE_TARGET, "version": version, "size": size, "sha256": digest},
            )
            await session.commit()
    except Exception as audit_error:
        logger.warning("Could not record Rover firmware upload audit: %s", audit_error)


def build_rover_firmware_router(
    settings: Settings,
    current_user,
    require_admin,
    add_audit=None,
    database=None,
    mqtt_control=None,
) -> APIRouter:
    router = APIRouter(tags=["rover-firmware"])
    firmware_dir = Path(settings.rover_firmware_dir)
    active_updates: dict[str, int] = {}

    @router.get("/api/rover/firmware/latest")
    async def get_latest_rover_firmware() -> dict[str, Any]:
        metadata = _load_latest(firmware_dir)
        version = metadata.get("version")
        if version:
            metadata["download_url"] = f"/api/rover/firmware/download/{version}/{ROVER_FIRMWARE_BIN}"
        return metadata

    @router.get("/api/admin/rover/firmware/releases")
    async def list_rover_firmware_releases(
        user: User = Depends(current_user),
    ) -> dict[str, Any]:
        require_admin(user)
        releases_dir = firmware_dir / "releases"
        latest_metadata = _load_latest(firmware_dir)
        latest_version = latest_metadata.get("version")
        releases: list[dict[str, Any]] = []
        if not releases_dir.is_dir():
            return {"releases": releases}

        resolved_releases_dir = releases_dir.resolve()
        for release_dir in releases_dir.iterdir():
            version = release_dir.name
            if not release_dir.is_dir() or not VERSION_PATTERN.fullmatch(version) or (release_dir / ".deleted").exists():
                continue
            try:
                resolved_release_dir = release_dir.resolve()
                resolved_release_dir.relative_to(resolved_releases_dir)
                binary_path = (release_dir / ROVER_FIRMWARE_BIN).resolve()
                binary_path.relative_to(resolved_release_dir)
                if not binary_path.is_file():
                    continue
                stat = binary_path.stat()
            except (OSError, RuntimeError, ValueError):
                continue

            is_latest = version == latest_version
            releases.append({
                "version": version,
                "size": stat.st_size,
                "uploaded_at": latest_metadata.get("updated_at") if is_latest else datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                "uploaded_by": latest_metadata.get("uploaded_by") if is_latest else None,
                "sha256": ((latest_metadata.get("files") or {}).get(ROVER_FIRMWARE_BIN) or {}).get("sha256") if is_latest else None,
                "is_latest": is_latest,
                "download_url": f"/api/rover/firmware/download/{version}/{ROVER_FIRMWARE_BIN}",
            })
        releases.sort(key=lambda item: (item["is_latest"], item["uploaded_at"] or "", item["version"]), reverse=True)
        return {"releases": releases}

    @router.get("/api/rover/firmware/download/{version}/{filename}")
    async def download_rover_firmware(version: str, filename: str):
        version = _safe_version(version)
        if filename != ROVER_FIRMWARE_BIN:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rover firmware file not found")
        target = (firmware_dir / "releases" / version / ROVER_FIRMWARE_BIN).resolve()
        try:
            target.relative_to((firmware_dir / "releases").resolve())
        except ValueError as error:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid Rover firmware version") from error
        if not target.is_file() or (target.parent / ".deleted").exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rover firmware file not found")
        return FileResponse(path=str(target), media_type="application/octet-stream", filename=ROVER_FIRMWARE_BIN)

    @router.delete("/api/admin/rover/firmware/releases/{version}")
    async def delete_rover_firmware(version: str, user: User = Depends(current_user)):
        require_admin(user)
        version = _safe_version(version)
        if version in active_updates:
            raise HTTPException(409, "Rover firmware is currently being sent; retry after OTA completes")
        release_dir = (firmware_dir / "releases" / version).resolve()
        try:
            release_dir.relative_to((firmware_dir / "releases").resolve())
        except ValueError as error:
            raise HTTPException(400, "invalid Rover firmware version") from error
        binary = release_dir / ROVER_FIRMWARE_BIN
        if not binary.is_file() or (release_dir / ".deleted").exists():
            raise HTTPException(404, "Rover firmware release not found")
        # Retain a tombstone so GitHub sync cannot restore an explicitly deleted version.
        (release_dir / ".deleted").write_text(utc_now().isoformat())
        binary.unlink()
        if _load_latest(firmware_dir).get("version") == version:
            rows = (await list_rover_firmware_releases(user))["releases"]
            metadata = {"target": ROVER_FIRMWARE_TARGET, "version": None, "files": {}, "is_default": True}
            if rows:
                latest = rows[0]
                content = (firmware_dir / "releases" / latest["version"] / ROVER_FIRMWARE_BIN).read_bytes()
                metadata = {"target": ROVER_FIRMWARE_TARGET, "version": latest["version"],
                            "files": {ROVER_FIRMWARE_BIN: {"size": len(content), "sha256": hashlib.sha256(content).hexdigest()}},
                            "updated_at": latest["uploaded_at"], "is_default": False}
            temporary = firmware_dir / "latest.json.tmp"
            temporary.write_text(json.dumps(metadata))
            temporary.replace(firmware_dir / LATEST_META_FILE)
        if add_audit and database:
            async with database.sessions() as session:
                add_audit(session, "rover_firmware.deleted", user, details={"version": version})
                await session.commit()
        return {"ok": True, "version": version}

    @router.post("/api/admin/rover/firmware/upload", status_code=status.HTTP_200_OK)
    async def upload_rover_firmware(
        version: str = Form(...),
        firmware: UploadFile = File(...),
        user: User = Depends(current_user),
    ) -> dict[str, Any]:
        require_admin(user)
        version = _safe_version(version.strip())
        content = await firmware.read(settings.rover_firmware_max_bytes + 1)
        if not content:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rover firmware file is empty")
        if len(content) > settings.rover_firmware_max_bytes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rover firmware exceeds configured size limit")
        if content[0] != 0xE9:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rover firmware is not an ESP32 app image")

        releases_dir = firmware_dir / "releases"
        release_dir = releases_dir / version
        releases_dir.mkdir(parents=True, exist_ok=True)
        try:
            release_dir.mkdir()
        except FileExistsError as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Rover firmware version already exists") from error

        digest = hashlib.sha256(content).hexdigest()
        binary_path = release_dir / ROVER_FIRMWARE_BIN
        binary_tmp = release_dir / f"{ROVER_FIRMWARE_BIN}.tmp"
        metadata_path = firmware_dir / LATEST_META_FILE
        metadata_tmp = firmware_dir / f"{LATEST_META_FILE}.tmp"
        try:
            binary_tmp.write_bytes(content)
            binary_tmp.replace(binary_path)
            metadata = {
                "target": ROVER_FIRMWARE_TARGET,
                "version": version,
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "uploaded_by": getattr(user, "username", "admin"),
                "files": {ROVER_FIRMWARE_BIN: {"size": len(content), "sha256": digest}},
                "is_default": False,
            }
            metadata_tmp.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
            metadata_tmp.replace(metadata_path)
        except OSError as error:
            binary_tmp.unlink(missing_ok=True)
            metadata_tmp.unlink(missing_ok=True)
            binary_path.unlink(missing_ok=True)
            release_dir.rmdir()
            logger.exception("Could not save Rover firmware release %s", version)
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="could not save Rover firmware") from error

        await _record_upload_audit(add_audit, database, user, version, len(content), digest)
        return {"ok": True, "firmware": metadata}

    @router.post("/api/devices/{device_id}/rover/firmware/update")
    async def update_rover_firmware(
        device_id: str,
        user: User = Depends(current_user),
    ) -> dict[str, Any]:
        metadata = _load_latest(firmware_dir)
        version = metadata.get("version")
        file_info = (metadata.get("files") or {}).get(ROVER_FIRMWARE_BIN, {})
        binary_path = firmware_dir / "releases" / str(version) / ROVER_FIRMWARE_BIN
        if not version or not binary_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="no Rover firmware release is available")
        binary_path = binary_path.resolve()
        try:
            binary_path.relative_to((firmware_dir / "releases").resolve())
        except ValueError as error:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid Rover firmware path") from error

        size = binary_path.stat().st_size
        if size < 1 or size > settings.rover_firmware_max_bytes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rover firmware size is invalid")
        digest = hashlib.sha256(binary_path.read_bytes()).hexdigest()
        if size != int(file_info.get("size", -1)) or digest != str(file_info.get("sha256", "")).lower():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="stored Rover firmware does not match release metadata")
        if mqtt_control is None or not mqtt_control.connected:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="MQTT firmware transport is unavailable")

        active_updates[version] = active_updates.get(version, 0) + 1
        try:
            now = utc_now()
            command_id = secrets.token_urlsafe(18)
            transfer_id = secrets.token_hex(8)
            chunk_size = 4096
            chunk_count = (size + chunk_size - 1) // chunk_size
            expires_at = int((now + timedelta(minutes=30)).timestamp())
            async with database.sessions() as session:
                device = await session.get(Device, device_id)
                if device is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="device not found")
                await require_device_role(session, device, user, settings.auth_enabled, "admin")
                if device.device_type != "rover_monitoring":
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="OTA update is only available for Rover monitoring devices")
                if not device.provisioned:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Rover must be provisioned before OTA updates")
                if not device.mqtt_connected:
                    raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Rover is not connected to MQTT")
                command = Command(
                    id=command_id,
                    device_id=device_id,
                    command_type="rover.ota.install",
                    payload={},
                    issued_at=now,
                    expires_at=datetime.fromtimestamp(expires_at, timezone.utc),
                )
                session.add(command)
                await session.commit()

            payload = {
                "target": ROVER_FIRMWARE_TARGET,
                "version": version,
                "size": size,
                "sha256": digest,
                "transfer_id": transfer_id,
                "chunk_size": chunk_size,
                "chunk_count": chunk_count,
            }
            payload["ota_signature"] = sign_rover_ota_manifest(
                derive_device_command_key(settings, device_id), device_id, command_id,
                expires_at, version, size, digest, transfer_id, chunk_size, chunk_count,
            )
            envelope = {
                "type": "command",
                "command_id": command_id,
                "device_id": device_id,
                "command_type": "rover.ota.install",
                "payload": payload,
                "issued_at": int(now.timestamp()),
                "expires_at": expires_at,
            }
            if not await mqtt_control.publish_rover_command(device_id, envelope):
                async with database.sessions() as session:
                    stored_command = await session.get(Command, command_id)
                    if stored_command is not None:
                        stored_command.status = "unavailable"
                        stored_command.payload = payload
                        stored_command.result = {"ok": False, "error": "could not deliver Rover OTA command"}
                        await session.commit()
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="could not deliver Rover OTA command")
            if not await mqtt_control.publish_rover_firmware(device_id, binary_path, transfer_id, chunk_size, chunk_count):
                async with database.sessions() as session:
                    stored_command = await session.get(Command, command_id)
                    if stored_command is not None and stored_command.status not in {"completed", "failed"}:
                        stored_command.status = "failed"
                        stored_command.transport = "mqtt"
                        stored_command.payload = payload
                        stored_command.result = {"ok": False, "error": "Rover firmware transfer failed"}
                        await session.commit()
                raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Rover firmware transfer failed; device will keep its current firmware")

            async with database.sessions() as session:
                stored_command = await session.get(Command, command_id)
                if stored_command is not None and stored_command.status == "queued":
                    stored_command.status = "sent"
                    stored_command.transport = "mqtt"
                    stored_command.payload = payload
                    await session.commit()
            return {"ok": True, "command_id": command_id, "target": ROVER_FIRMWARE_TARGET, "version": version, "status": "sent"}
        finally:
            active_updates[version] -= 1
            if active_updates[version] == 0:
                del active_updates[version]

    return router
