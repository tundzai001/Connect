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
from fastapi.responses import JSONResponse, Response

from .config import Settings
from .entities import Command, Device, User, RoverFirmwareRelease, utc_now
from .base_firmware_store import save_release, read_release, list_releases, delete_release
from .security import derive_device_command_key, sign_rover_ota_manifest
from .workspace_routes import require_device_role

logger = logging.getLogger("backend.control_plane.rover_firmware")

ROVER_FIRMWARE_TARGET = "ESP32_ROVER_MONITORING"
WATER_FIRMWARE_TARGET = "ESP32_WATER_LEVEL"
ROVER_FIRMWARE_BIN = "firmware.bin"
LATEST_META_FILE = "latest.json"
VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,31}$")


def _load_latest(firmware_dir: Path) -> dict[str, Any]:
    meta_file = firmware_dir / LATEST_META_FILE
    if meta_file.is_symlink():
        raise ValueError("Legacy Rover firmware metadata cannot be a symlink")
    if not meta_file.exists():
        return {}
    metadata = json.loads(meta_file.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("Invalid legacy Rover firmware metadata")
    version = metadata.get("version")
    if version is None and metadata.get("is_default") is True and metadata.get("files") == {}:
        return {}
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError("Invalid legacy Rover firmware metadata")
    return metadata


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
    from .rover_firmware_store import latest_rover_metadata
    router = APIRouter(tags=["rover-firmware"])
    active_updates: dict[str, int] = {}
    active_devices: set[str] = set()

    @router.get("/api/rover/firmware/latest")
    async def get_latest_rover_firmware() -> dict[str, Any]:
        return await latest_rover_metadata(database)

    @router.get("/api/admin/rover/firmware/releases")
    async def list_rover_firmware_releases(user: User = Depends(current_user)) -> dict[str, Any]:
        require_admin(user)
        return {"releases": await list_releases(database, RoverFirmwareRelease)}

    @router.get("/api/rover/firmware/download/{version}/{filename}")
    async def download_rover_firmware(version: str, filename: str):
        version = _safe_version(version)
        if filename != ROVER_FIRMWARE_BIN:
            raise HTTPException(404, "Rover firmware file not found")
        content = await read_release(database, version, RoverFirmwareRelease)
        return Response(content=content, media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="firmware.bin"'})

    @router.delete("/api/admin/rover/firmware/releases/{version}")
    async def delete_rover_firmware(version: str, user: User = Depends(current_user)):
        require_admin(user)
        version = _safe_version(version)
        if version in active_updates:
            raise HTTPException(409, "Rover firmware is currently being sent; retry after OTA completes")
        await delete_release(database, version, RoverFirmwareRelease)
        if add_audit and database:
            async with database.sessions() as session:
                add_audit(session, "rover_firmware.deleted", user, details={"version": version})
                await session.commit()
        return {"ok": True, "version": version}

    @router.post("/api/admin/rover/firmware/upload", status_code=status.HTTP_200_OK)
    async def upload_rover_firmware(version: str = Form(...), firmware: UploadFile = File(...),
                                    user: User = Depends(current_user)) -> dict[str, Any]:
        require_admin(user)
        version = _safe_version(version.strip())
        content = await firmware.read(settings.rover_firmware_max_bytes + 1)
        await save_release(database, version, content, getattr(user, 'username', 'admin'),
                           model=RoverFirmwareRelease, max_bytes=settings.rover_firmware_max_bytes)
        digest = hashlib.sha256(content).hexdigest()
        await _record_upload_audit(add_audit, database, user, version, len(content), digest)
        return {"ok": True, "firmware": {"target": ROVER_FIRMWARE_TARGET, "version": version,
                "files": {ROVER_FIRMWARE_BIN: {"size": len(content), "sha256": digest}}, "is_default": False}}

    @router.post("/api/devices/{device_id}/rover/firmware/update")
    async def update_rover_firmware(
        device_id: str,
        user: User = Depends(current_user),
    ) -> dict[str, Any]:
        metadata = await latest_rover_metadata(database)
        version = metadata.get("version")
        file_info = (metadata.get("files") or {}).get(ROVER_FIRMWARE_BIN, {})
        if not version:
            raise HTTPException(404, "no Rover firmware release is available")
        content = await read_release(database, version, RoverFirmwareRelease)
        size = len(content)
        if size != int(file_info.get("size", -1)) or hashlib.sha256(content).hexdigest() != str(file_info.get("sha256", "")).lower():
            raise HTTPException(409, "stored Rover firmware does not match release metadata")
        if WATER_FIRMWARE_TARGET.encode() + b"\x00" in content:
            raise HTTPException(400, "Water Level firmware cannot be installed on Rover")
        return await send_firmware(device_id, user, version, content, ROVER_FIRMWARE_TARGET)

    @router.post("/api/devices/{device_id}/water-level/firmware/update")
    async def update_water_firmware(device_id: str, version: str = Form(...), firmware: UploadFile = File(...),
                                    user: User = Depends(current_user)) -> dict[str, Any]:
        version = _safe_version(version.strip())
        content = await firmware.read(0x140000 + 1)
        if not content.startswith(b"\xe9") or WATER_FIRMWARE_TARGET.encode() + b"\x00" not in content:
            raise HTTPException(400, "Tệp .bin không phải firmware ESP32 Water Level hỗ trợ OTA.")
        return await send_firmware(device_id, user, version, content, WATER_FIRMWARE_TARGET)

    @router.get("/api/devices/{device_id}/water-level/ota-key")
    async def water_ota_key(device_id: str, user: User = Depends(current_user)):
        if not settings.auth_enabled:
            raise HTTPException(403, "Water Level OTA key requires authentication")
        require_admin(user)
        async with database.sessions() as session:
            device = await session.get(Device, device_id)
            if device is None or device.device_type != "water_level":
                raise HTTPException(404, "Water Level device not found")
            await require_device_role(session, device, user, settings.auth_enabled, "admin")
        return JSONResponse({"command_key": derive_device_command_key(settings, f"water-ota:{device_id}")},
                        headers={"Cache-Control": "no-store"})

    async def send_firmware(device_id, user, version, content, target):
        rover = target == ROVER_FIRMWARE_TARGET
        size = len(content)
        if size < 1 or size > min(settings.rover_firmware_max_bytes, 0x140000):
            raise HTTPException(400, "Firmware size is invalid")
        digest = hashlib.sha256(content).hexdigest()
        if mqtt_control is None or not mqtt_control.connected:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="MQTT firmware transport is unavailable")

        if device_id in active_devices:
            raise HTTPException(409, "Firmware is already being sent to this device")
        active_devices.add(device_id)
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
                if device.device_type != ("rover_monitoring" if rover else "water_level"):
                    raise HTTPException(400, "Firmware target does not match the device")
                if not rover and not (device.capabilities or {}).get("water_ota"):
                    raise HTTPException(409, "Water Level OTA key is not configured")
                if rover and not device.provisioned:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Rover must be provisioned before OTA updates")
                if not device.mqtt_connected:
                    raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Rover is not connected to MQTT")
                command = Command(
                    id=command_id,
                    device_id=device_id,
                    command_type="rover.ota.install" if rover else "water_level.ota.install",
                    payload={},
                    issued_at=now,
                    expires_at=datetime.fromtimestamp(expires_at, timezone.utc),
                )
                session.add(command)
                await session.commit()

            payload = {
                "target": target,
                "version": version,
                "size": size,
                "sha256": digest,
                "transfer_id": transfer_id,
                "chunk_size": chunk_size,
                "chunk_count": chunk_count,
            }
            payload["ota_signature"] = sign_rover_ota_manifest(
                derive_device_command_key(settings, device_id if rover else f"water-ota:{device_id}"), device_id, command_id,
                expires_at, version, size, digest, transfer_id, chunk_size, chunk_count,
            )
            envelope = {
                "type": "command",
                "command_id": command_id,
                "device_id": device_id,
                "command_type": command.command_type,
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
            if not await mqtt_control.publish_rover_firmware(device_id, content, transfer_id, chunk_size, chunk_count):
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
            return {"ok": True, "command_id": command_id, "target": target, "version": version, "status": "sent"}
        finally:
            active_devices.discard(device_id)
            active_updates[version] -= 1
            if active_updates[version] == 0:
                del active_updates[version]

    return router
