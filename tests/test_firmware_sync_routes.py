import asyncio
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch
from urllib.error import URLError

from fastapi import FastAPI, HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from backend.control_plane import firmware_sync_routes
from test_firmware_http_download import request


class FirmwareSyncRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = SimpleNamespace(base_firmware_releases_url='base-source', rover_firmware_releases_url='rover-source')
        self.database = object()
        self.user = SimpleNamespace(role='admin')
        self.base = AsyncMock(return_value=True)
        self.rover = AsyncMock(return_value=False)
        self.build_app()

    def build_app(self):
        with patch.multiple(firmware_sync_routes, sync_base_firmware_database=self.base,
                            sync_latest_rover_firmware_release=self.rover):
            self.app = FastAPI()
            self.app.include_router(firmware_sync_routes.build_firmware_sync_router(
                self.settings, self.database, lambda: self.user, self.require_admin,
            ))

    @staticmethod
    def require_admin(user):
        if user.role != 'admin':
            raise HTTPException(403, 'administrator access required')

    async def sync(self, target):
        status, _, body = await request(self.app, 'POST', f'/api/admin/firmware/sync/{target}')
        return status, json.loads(body)

    async def test_sync_checks_only_the_selected_target(self):
        self.assertEqual(await self.sync('base4g'), (200, {'updated': True}))
        self.base.assert_awaited_once_with(self.settings, self.database)
        self.rover.assert_not_called()
        self.assertEqual(await self.sync('rover'), (200, {'updated': False}))
        self.rover.assert_awaited_once_with(self.settings, self.database)
        self.assertEqual((await self.sync('invalid'))[0], 422)

    async def test_sync_enforces_admin_and_configured_source(self):
        self.user.role = 'viewer'
        self.assertEqual((await self.sync('base4g'))[0], 403)
        self.user.role = 'admin'
        self.settings.base_firmware_releases_url = ''
        self.build_app()
        self.assertEqual((await self.sync('base4g'))[0], 503)
        self.base.assert_not_called()

    async def test_sync_rejects_duplicate_requests_and_releases_lock_after_error(self):
        started = asyncio.Event()
        finish = asyncio.Event()

        async def fetch(*_):
            started.set()
            await finish.wait()
            raise URLError('upstream unavailable')

        self.base.side_effect = fetch
        pending = asyncio.create_task(self.sync('base4g'))
        await asyncio.wait_for(started.wait(), timeout=2)
        try:
            self.assertEqual((await self.sync('base4g'))[0], 409)
            self.assertEqual((await self.sync('rover'))[0], 200)
        finally:
            finish.set()
            response = await pending
        self.assertEqual(response[0], 502)
        self.base.side_effect = None
        self.assertEqual((await self.sync('base4g'))[0], 200)
