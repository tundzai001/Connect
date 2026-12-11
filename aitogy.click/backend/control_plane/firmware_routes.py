"""Firmware management endpoints for ESP32 and remote base station updates."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from .config import Settings
from .entities import User

logger = logging.getLogger("backend.control_plane.firmware")

DEFAULT_TARGET = "ESP32"
BOOTLOADER_BIN = "bootloader.bin"
PARTITIONS_BIN = "partitions.bin"
FIRMWARE_BIN = "firmware.bin"
LATEST_META_FILE = "latest.json"
INVALID_FILENAME_MSG = "invalid filename"
FILE_NOT_FOUND_MSG = "firmware file not found"

SAFE_FIRMWARE_NAMES: dict[str, str] = {
    BOOTLOADER_BIN: BOOTLOADER_BIN,
    PARTITIONS_BIN: PARTITIONS_BIN,
    FIRMWARE_BIN: FIRMWARE_BIN,
}
ALLOWED_FIRMWARE_FILES = {
    BOOTLOADER_BIN: 0x7000,
    PARTITIONS_BIN: 0x1000,
    FIRMWARE_BIN: 0x140000,
}


def _safe_bin_path(firmware_dir: Path, filename: str) -> Path:
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_FILENAME_MSG)
    clean = Path(filename).name.lower()
    safe_name = SAFE_FIRMWARE_NAMES.get(clean)
    if not safe_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="unsupported firmware filename")
    target = (firmware_dir / safe_name).resolve()
    try:
        target.relative_to(firmware_dir.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="path traversal denied") from exc
    return target


def _load_firmware_metadata(firmware_dir: Path, default_version: str) -> dict[str, Any]:
    meta_file = firmware_dir / LATEST_META_FILE
    if meta_file.exists():
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("version"):
                return data
        except (OSError, ValueError):
            logger.warning("Could not read firmware metadata from %s", meta_file)
    return {
        "version": default_version,
        "target": DEFAULT_TARGET,
        "files": {},
        "updated_at": None,
        "is_default": True,
    }


def _validate_image_header(name: str, content: bytes) -> None:
    if name == PARTITIONS_BIN or len(content) < 24:
        return
    if content[0] != 0xe9 or content[12] != 0 or content[13] != 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"file {name}: cần ảnh firmware cho ESP32 (magic 0xE9), không phải chip khác",
        )


async def _process_upload_file(upload: UploadFile, firmware_dir: Path) -> tuple[str, dict[str, Any]]:
    raw_name = upload.filename or ""
    if ".." in raw_name or "/" in raw_name or "\\" in raw_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_FILENAME_MSG)
    clean_name = Path(raw_name).name.lower()
    safe_name = SAFE_FIRMWARE_NAMES.get(clean_name)
    if not safe_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"file {clean_name} must be one of: {', '.join(SAFE_FIRMWARE_NAMES)}",
        )

    content = await upload.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"file {safe_name} is empty",
        )
    max_size = ALLOWED_FIRMWARE_FILES.get(safe_name, 0x200000)
    if len(content) > max_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"file {safe_name} exceeds max allowed size of {max_size} bytes",
        )

    _validate_image_header(safe_name, content)

    target_file = (firmware_dir / safe_name).resolve()
    target_file.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    return safe_name, {"size": len(content), "sha256": digest}


async def _record_upload_audit(add_audit, database, user: Any, version: str, file_names: list[str]) -> None:
    if not add_audit or not database:
        return
    try:
        async with database.sessions() as session:
            add_audit(
                session,
                "firmware.uploaded",
                user,
                details={"version": version, "files": file_names},
            )
            await session.commit()
    except Exception as audit_err:
        logger.warning("Could not record audit log for firmware upload: %s", audit_err)


def _register_firmware_download_routes(router: APIRouter, firmware_dir: Path, default_version: str) -> None:
    @router.get("/api/firmware/latest")
    async def get_latest_firmware() -> dict[str, Any]:
        """Return the latest firmware version and file metadata stored on the server."""
        meta = _load_firmware_metadata(firmware_dir, default_version)
        download_urls = {
            fname: f"/api/firmware/download/{fname}" for fname in meta.get("files", {})
        }
        return {
            **meta,
            "download_urls": download_urls,
        }

    @router.get("/api/firmware/download/{filename}")
    async def download_firmware_file(filename: str):
        """Download a firmware binary file from server storage."""
        if ".." in filename or "/" in filename or "\\" in filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_FILENAME_MSG)
        clean_name = Path(filename).name.lower()
        safe_name = SAFE_FIRMWARE_NAMES.get(clean_name)
        if not safe_name:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FILE_NOT_FOUND_MSG)
        target_path = (firmware_dir / safe_name).resolve()
        if not target_path.exists() or not target_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=FILE_NOT_FOUND_MSG)
        return FileResponse(
            path=str(target_path),
            media_type="application/octet-stream",
            filename=safe_name,
        )


def _register_firmware_upload_routes(
    router: APIRouter,
    firmware_dir: Path,
    default_version: str,
    current_user,
    require_admin,
    add_audit=None,
    database=None,
) -> None:
    @router.post("/api/admin/firmware/upload", status_code=status.HTTP_200_OK)
    async def upload_firmware(
        version: str = Form(...),
        files: list[UploadFile] = File(...),
        user: User = Depends(current_user),
    ) -> dict[str, Any]:
        """Upload ESP32 firmware binaries to server storage (Administrator only)."""
        require_admin(user)
        version_clean = version.strip()
        if not version_clean or len(version_clean) > 32:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid firmware version")
        if not files:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="no files provided")

        firmware_dir.mkdir(parents=True, exist_ok=True)
        saved_files: dict[str, dict[str, Any]] = {}
        for upload in files:
            fname, finfo = await _process_upload_file(upload, firmware_dir)
            saved_files[fname] = finfo

        meta_previous = _load_firmware_metadata(firmware_dir, default_version)
        existing_files = dict(meta_previous.get("files") or {})
        existing_files.update(saved_files)

        metadata = {
            "version": version_clean,
            "target": DEFAULT_TARGET,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "uploaded_by": getattr(user, "username", "admin"),
            "files": existing_files,
            "is_default": False,
        }

        meta_file = firmware_dir / LATEST_META_FILE
        meta_file.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        await _record_upload_audit(add_audit, database, user, version_clean, list(saved_files.keys()))

        return {
            "ok": True,
            "message": f"Đã lưu firmware phiên bản {version_clean}",
            "firmware": metadata,
        }


def build_firmware_router(
    settings: Settings,
    current_user,
    require_admin,
    add_audit=None,
    database=None,
) -> APIRouter:
    if database is not None:
        from .base_firmware_db_routes import build_base_firmware_db_router
        return build_base_firmware_db_router(settings, database, current_user, require_admin, add_audit)
    router = APIRouter(tags=["firmware"])
    firmware_dir = Path(settings.firmware_dir)
    default_version = settings.expected_agent_version or "V2.4.2"

    _register_firmware_download_routes(router, firmware_dir, default_version)
    _register_firmware_upload_routes(
        router, firmware_dir, default_version, current_user, require_admin, add_audit, database
    )
    return router
