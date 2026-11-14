"""Firmware management endpoints for ESP32 and remote base station updates."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from .config import Settings
from .entities import User

logger = logging.getLogger("backend.control_plane.firmware")

ALLOWED_FIRMWARE_FILES = {
    "bootloader.bin": 0x7000,
    "partitions.bin": 0x1000,
    "firmware.bin": 0x140000,
}
SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9_.-]+\.bin$")


def _safe_bin_path(firmware_dir: Path, filename: str) -> Path:
    if not SAFE_FILENAME_RE.match(filename) or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid filename")
    target = (firmware_dir / filename).resolve()
    try:
        target.relative_to(firmware_dir.resolve())
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="path traversal denied") from exc
    return target


def build_firmware_router(
    settings: Settings,
    current_user,
    require_admin,
    add_audit=None,
    database=None,
) -> APIRouter:
    router = APIRouter(tags=["firmware"])
    firmware_dir = Path(settings.firmware_dir)

    def _load_metadata() -> dict[str, Any]:
        meta_file = firmware_dir / "latest.json"
        if meta_file.exists():
            try:
                data = json.loads(meta_file.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("version"):
                    return data
            except (OSError, ValueError):
                logger.warning("Could not read firmware metadata from %s", meta_file)
        return {
            "version": settings.expected_agent_version or "V2.4.2",
            "target": "ESP32",
            "files": {},
            "updated_at": None,
            "is_default": True,
        }

    @router.get("/api/firmware/latest")
    async def get_latest_firmware() -> dict[str, Any]:
        """Return the latest firmware version and file metadata stored on the server."""
        meta = _load_metadata()
        download_urls = {}
        for fname in meta.get("files", {}):
            download_urls[fname] = f"/api/firmware/download/{fname}"
        return {
            **meta,
            "download_urls": download_urls,
        }

    @router.get("/api/firmware/download/{filename}")
    async def download_firmware_file(filename: str):
        """Download a firmware binary file from server storage."""
        target_path = _safe_bin_path(firmware_dir, filename)
        if not target_path.exists() or not target_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="firmware file not found")
        return FileResponse(
            path=str(target_path),
            media_type="application/octet-stream",
            filename=filename,
        )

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
        meta_previous = _load_metadata()
        existing_files = dict(meta_previous.get("files") or {})

        for upload in files:
            name = (upload.filename or "").strip().lower()
            if not SAFE_FILENAME_RE.match(name):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"file {name} must have a valid .bin name",
                )
            content = await upload.read()
            if not content:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"file {name} is empty",
                )
            max_size = ALLOWED_FIRMWARE_FILES.get(name, 0x200000)
            if len(content) > max_size:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"file {name} exceeds max allowed size of {max_size} bytes",
                )

            # Check ESP32 image headers for bootloader/firmware
            if name != "partitions.bin" and len(content) >= 24:
                if content[0] != 0xe9 or content[12] != 0 or content[13] != 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"file {name}: cần ảnh firmware cho ESP32 (magic 0xE9), không phải chip khác",
                    )

            target_file = _safe_bin_path(firmware_dir, name)
            target_file.write_bytes(content)
            digest = hashlib.sha256(content).hexdigest()
            saved_files[name] = {
                "size": len(content),
                "sha256": digest,
            }

        existing_files.update(saved_files)
        now_iso = datetime.now(timezone.utc).isoformat()
        metadata = {
            "version": version_clean,
            "target": "ESP32",
            "updated_at": now_iso,
            "uploaded_by": user.username if hasattr(user, "username") else "admin",
            "files": existing_files,
            "is_default": False,
        }

        meta_file = firmware_dir / "latest.json"
        meta_file.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

        if add_audit and database:
            try:
                async with database.sessions() as session:
                    add_audit(
                        session,
                        "firmware.uploaded",
                        user,
                        details={"version": version_clean, "files": list(saved_files.keys())},
                    )
                    await session.commit()
            except Exception as audit_err:
                logger.warning("Could not record audit log for firmware upload: %s", audit_err)

        return {
            "ok": True,
            "message": f"Đã lưu firmware phiên bản {version_clean}",
            "firmware": metadata,
        }

    return router
