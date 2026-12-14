"""On-demand GitHub release imports for Connect administrators."""
import asyncio
import logging
from typing import Literal
from urllib.error import URLError

from fastapi import APIRouter, Depends, HTTPException

from .base_firmware_sync import sync_base_firmware_database
from .rover_firmware_sync import sync_latest_rover_firmware_release

logger = logging.getLogger(__name__)


def build_firmware_sync_router(settings, database, current_user, require_admin):
    router = APIRouter(tags=['firmware'])
    sources = {
        'base4g': (settings.base_firmware_releases_url, sync_base_firmware_database),
        'rover': (settings.rover_firmware_releases_url, sync_latest_rover_firmware_release),
    }
    locks = {target: asyncio.Lock() for target in sources}

    @router.post('/api/admin/firmware/sync/{target}')
    async def sync_firmware(target: Literal['base4g', 'rover'], user=Depends(current_user)):
        require_admin(user)
        url, sync = sources[target]
        if not url.strip():
            raise HTTPException(503, 'Chưa cấu hình nguồn firmware GitHub cho thiết bị này.')
        lock = locks[target]
        if lock.locked():
            raise HTTPException(409, 'Đang đồng bộ kho firmware này. Vui lòng chờ hoàn tất.')
        async with lock:
            try:
                updated = await sync(settings, database)
            except (URLError, TimeoutError, ValueError) as error:
                logger.warning('Could not sync firmware from GitHub (%s)', type(error).__name__)
                raise HTTPException(502, 'Không lấy được bản phát hành hợp lệ từ GitHub. Vui lòng thử lại.') from error
        return {'updated': updated}

    return router
