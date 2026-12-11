"""Immutable firmware BIN releases with shared database operations for Base and Rover."""
from __future__ import annotations

import hashlib
from pathlib import Path
import re

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import undefer

from .entities import BaseFirmwareRelease, RoverFirmwareRelease, utc_now
from .firmware_routes import FIRMWARE_BIN, ALLOWED_FIRMWARE_FILES, _load_firmware_metadata, _validate_image_header


def validate_release(version: str, content: bytes) -> str:
    version = version.strip()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,31}', version):
        raise HTTPException(400, 'invalid firmware version')
    if not 24 <= len(content) <= ALLOWED_FIRMWARE_FILES[FIRMWARE_BIN]:
        raise HTTPException(400, 'invalid firmware size')
    _validate_image_header(FIRMWARE_BIN, content)
    return version


async def save_release(database, version, content, uploaded_by, source_url=None, *, importing=False,
                       model=BaseFirmwareRelease, max_bytes=None, uploaded_at=None):
    if model is BaseFirmwareRelease:
        version = validate_release(version, content)
    else:
        version = version.strip()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,31}', version):
            raise HTTPException(400, 'invalid Rover firmware version')
        limit = max_bytes if max_bytes is not None else ALLOWED_FIRMWARE_FILES[FIRMWARE_BIN]
        if not content or len(content) > limit or content[0] != 0xE9:
            raise HTTPException(400, 'invalid Rover firmware image')
    digest = hashlib.sha256(content).hexdigest()
    async with database.sessions() as session:
        previous = await session.get(model, version)
        if previous is not None:
            if importing and (previous.deleted_at or previous.sha256 == digest):
                return False
            raise HTTPException(409, 'Firmware version already exists; publish a new version')
        session.add(model(version=version, content=content, size=len(content),
                    sha256=digest, uploaded_by=uploaded_by, source_url=source_url,
                    uploaded_at=uploaded_at or utc_now()))
        try:
            await session.commit()
        except IntegrityError as error:
            await session.rollback()
            raise HTTPException(409, 'Firmware version already exists') from error
    return True


async def list_releases(database, model=BaseFirmwareRelease):
    async with database.sessions() as session:
        result = await session.scalars(select(model)
            .where(model.deleted_at.is_(None))
            .order_by(model.uploaded_at.desc(), model.version.desc()))
        rows = result.all()
        from .rover_firmware_sync import _version_key
        if rows and all(_version_key(row.version) is not None for row in rows):
            rows.sort(key=lambda row: _version_key(row.version), reverse=True)
        return [{'version': row.version, 'size': row.size, 'sha256': row.sha256,
                 'uploaded_at': row.uploaded_at.isoformat(), 'uploaded_by': row.uploaded_by,
                 'is_latest': index == 0,
                 'download_url': (f'/api/rover/firmware/download/{row.version}/firmware.bin'
                                  if model is RoverFirmwareRelease else f'/api/firmware/releases/{row.version}/firmware.bin')}
                for index, row in enumerate(rows)]


async def read_release(database, version, model=BaseFirmwareRelease):
    async with database.sessions() as session:
        row = await session.scalar(select(model).options(undefer(model.content))
                                   .where(model.version == version,
                                          model.deleted_at.is_(None)))
        if row is None or row.content is None:
            raise HTTPException(404, 'firmware release not found')
        return row.content


async def delete_release(database, version, model=BaseFirmwareRelease):
    async with database.sessions() as session:
        row = await session.get(model, version)
        if row is None or row.deleted_at:
            raise HTTPException(404, 'firmware release not found')
        row.content = None
        row.deleted_at = utc_now()
        await session.commit()


async def import_legacy_release(settings, database):
    directory = Path(settings.firmware_dir)
    metadata = _load_firmware_metadata(directory, settings.expected_agent_version)
    binary = directory / FIRMWARE_BIN
    if metadata.get('is_default') or not binary.is_file():
        return False
    content = binary.read_bytes()
    expected = (metadata.get('files') or {}).get(FIRMWARE_BIN, {}).get('sha256')
    if expected and hashlib.sha256(content).hexdigest() != expected:
        raise ValueError('Legacy Base firmware SHA-256 does not match metadata')
    # Leave old files in place for rollback; all new application writes go to the DB.
    return await save_release(database, metadata['version'], content,
                              metadata.get('uploaded_by') or 'Legacy import',
                              metadata.get('source_url'), importing=True)
