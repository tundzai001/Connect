"""Base firmware upload, history, downloads and deletion backed by database BINs."""
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response

from .base_firmware_store import USB_SUPPORT_FILES, delete_release, list_releases, read_release, save_release, usb_bundle_path, version_aliases
from .firmware_routes import ALLOWED_FIRMWARE_FILES, FIRMWARE_BIN, _load_firmware_metadata, _safe_bin_path


def build_base_firmware_db_router(settings, database, current_user, require_admin, add_audit=None):
    router = APIRouter(tags=['firmware'])

    async def audit(action, user, version):
        if add_audit:
            async with database.sessions() as session:
                add_audit(session, action, user, details={'version': version, 'target': 'ESP32'})
                await session.commit()

    def usb_paths(row):
        directory = usb_bundle_path(settings.firmware_dir, row['version'], row['sha256'])
        if directory is None:
            return {}
        paths = {name: _safe_bin_path(directory, name) for name in USB_SUPPORT_FILES}
        return paths if all(path.is_file() for path in paths.values()) else {}

    @router.get('/api/admin/firmware/releases')
    async def releases(user=Depends(current_user)):
        require_admin(user)
        return {'releases': await list_releases(database)}

    @router.get('/api/firmware/latest')
    async def latest():
        rows = await list_releases(database)
        if not rows:
            return {'version': settings.expected_agent_version, 'target': 'ESP32', 'files': {},
                    'download_urls': {}, 'is_default': True}
        row = rows[0]
        # USB provisioning still reads the supporting bootloader/partition assets.
        firmware_dir = Path(settings.firmware_dir)
        legacy = _load_firmware_metadata(firmware_dir, settings.expected_agent_version)
        files = {}
        if legacy.get('version') in version_aliases(row['version']):
            files = {name: info for name, info in (legacy.get('files') or {}).items()
                     if name != FIRMWARE_BIN and name in ALLOWED_FIRMWARE_FILES
                     and _safe_bin_path(firmware_dir, name).is_file()}
        files[FIRMWARE_BIN] = {'size': row['size'], 'sha256': row['sha256']}
        urls = {name: f'/api/firmware/download/{name}' for name in files}
        for name, path in usb_paths(row).items():
            files[name] = {'size': path.stat().st_size}
            urls[name] = f'/api/firmware/releases/{row["version"]}/usb/{name}'
        urls[FIRMWARE_BIN] = row['download_url']
        return {'version': row['version'], 'target': 'ESP32', 'files': files,
                'download_urls': urls, 'updated_at': row['uploaded_at'], 'is_default': False}

    @router.get('/api/firmware/releases/{version}/firmware.bin')
    async def download(version: str):
        content = await read_release(database, version)
        return Response(content=content, media_type='application/octet-stream',
                        headers={'Content-Disposition': 'attachment; filename="firmware.bin"'})

    @router.get('/api/firmware/releases/{version}/usb/{filename}')
    async def download_usb_asset(version: str, filename: str):
        if filename not in USB_SUPPORT_FILES:
            raise HTTPException(404, 'firmware file not found')
        rows = await list_releases(database)
        row = next((item for item in rows if item['version'] == version), None)
        target = usb_paths(row).get(filename) if row else None
        if target is None:
            raise HTTPException(404, 'firmware file not found')
        return FileResponse(target, media_type='application/octet-stream', filename=filename)

    @router.get('/api/firmware/download/{filename}')
    async def legacy_download(filename: str):
        if filename.lower() == FIRMWARE_BIN:
            rows = await list_releases(database)
            if not rows:
                raise HTTPException(404, 'firmware release not found')
            return await download(rows[0]['version'])
        target = _safe_bin_path(Path(settings.firmware_dir), filename)
        if filename in USB_SUPPORT_FILES:
            rows = await list_releases(database)
            target = usb_paths(rows[0]).get(filename, target) if rows else target
        if not target.is_file():
            raise HTTPException(404, 'firmware file not found')
        return FileResponse(target, media_type='application/octet-stream', filename=filename)

    @router.post('/api/admin/firmware/upload')
    async def upload(version: str = Form(...), files: list[UploadFile] = File(...), user=Depends(current_user)):
        require_admin(user)
        if len(files) != 1 or files[0].filename != FIRMWARE_BIN:
            raise HTTPException(400, 'Upload exactly one firmware.bin')
        content = await files[0].read(ALLOWED_FIRMWARE_FILES[FIRMWARE_BIN] + 1)
        await save_release(database, version, content, user.username)
        await audit('firmware.uploaded', user, version.strip())
        return {'ok': True, 'message': f'Đã lưu firmware phiên bản {version.strip()}',
                'firmware': {'version': version.strip()}}

    @router.delete('/api/admin/firmware/releases/{version}')
    async def remove(version: str, user=Depends(current_user)):
        require_admin(user)
        await delete_release(database, version)
        await audit('firmware.deleted', user, version)
        return {'ok': True, 'version': version}

    return router
