"""Immutable firmware BIN releases with shared database operations for Base and Rover."""
from __future__ import annotations

from contextlib import asynccontextmanager
import hashlib
import logging
from pathlib import Path
import re

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import undefer

from .entities import BaseFirmwareRelease, RoverFirmwareRelease, utc_now
from .firmware_routes import (
    ALLOWED_FIRMWARE_FILES, BOOTLOADER_BIN, FIRMWARE_BIN, PARTITIONS_BIN,
    _load_firmware_metadata, _validate_image_header,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _firmware_session(database):
    try:
        async with database.sessions() as session:
            yield session
    except ProgrammingError as error:
        if getattr(error.orig, 'sqlstate', None) not in {'42P01', '42703'}:
            raise
        logger.error('Firmware database schema is outdated. Run Alembic upgrade head before serving firmware.')
        raise HTTPException(503, 'Kho firmware chưa sẵn sàng. Cần cập nhật cơ sở dữ liệu.') from error


USB_SUPPORT_FILES = (BOOTLOADER_BIN, PARTITIONS_BIN)

_SEMVER_PATTERN = re.compile(r'[vV]?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')


def version_key(value: str | None) -> tuple[int, int, int] | None:
    match = _SEMVER_PATTERN.fullmatch(value or '')
    return tuple(int(part) for part in match.groups()) if match else None


def version_aliases(version: str) -> list[str]:
    if version_key(version) is None:
        return [version]
    number = version.lstrip('vV')
    return [number, 'v' + number, 'V' + number]


def usb_bundle_path(firmware_dir, version, digest):
    number = version_key(version)
    if number is None or not re.fullmatch(r'[a-f0-9]{64}', digest):
        return None
    return Path(firmware_dir) / 'usb' / '.'.join(map(str, number)) / digest


async def matching_releases(session, model, version, *, for_write=False):
    aliases = version_aliases(version)
    if for_write and len(aliases) > 1 and session.get_bind().dialect.name == 'postgresql':
        # Lock even the first insert, when there is no row to lock with FOR UPDATE.
        await session.scalar(select(func.pg_advisory_xact_lock(
            func.hashtext(model.__tablename__), func.hashtext(aliases[0]))))
    result = await session.scalars(select(model).where(model.version.in_(aliases)))
    return result.all()


def _check_existing(rows, digest, importing):
    active = [row for row in rows if row.deleted_at is None]
    if importing and (not active or any(row.sha256 == digest for row in active)):
        return
    raise HTTPException(409, 'Firmware version already exists; publish a new version')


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
    async with _firmware_session(database) as session:
        previous = await matching_releases(session, model, version, for_write=True)
        if previous:
            _check_existing(previous, digest, importing)
            return False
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
    async with _firmware_session(database) as session:
        result = await session.scalars(select(model)
            .where(model.deleted_at.is_(None))
            .order_by(model.uploaded_at.desc(), model.version.desc()))
        rows = result.all()
        if rows and all(version_key(row.version) is not None for row in rows):
            rows.sort(key=lambda row: version_key(row.version), reverse=True)
        return [{'version': row.version, 'size': row.size, 'sha256': row.sha256,
                 'uploaded_at': row.uploaded_at.isoformat(), 'uploaded_by': row.uploaded_by,
                 'is_latest': index == 0,
                 'download_url': (f'/api/rover/firmware/download/{row.version}/firmware.bin'
                                  if model is RoverFirmwareRelease else f'/api/firmware/releases/{row.version}/firmware.bin')}
                for index, row in enumerate(rows)]


async def read_release(database, version, model=BaseFirmwareRelease):
    async with _firmware_session(database) as session:
        row = await session.scalar(select(model).options(undefer(model.content))
                                   .where(model.version == version,
                                          model.deleted_at.is_(None)))
        if row is None or row.content is None:
            raise HTTPException(404, 'firmware release not found')
        if len(row.content) != row.size or hashlib.sha256(row.content).hexdigest() != row.sha256:
            raise HTTPException(409, 'Stored firmware does not match release metadata')
        return row.content


async def delete_release(database, version, model=BaseFirmwareRelease):
    async with _firmware_session(database) as session:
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
