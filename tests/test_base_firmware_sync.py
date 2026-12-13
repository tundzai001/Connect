"""Base GitHub BIN import, including releases published before their asset."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from fastapi import HTTPException
from backend.control_plane.config import Settings
from backend.control_plane.base_firmware_sync import sync_latest_base_firmware_release, base_firmware_release_sync_loop
from backend.control_plane.rover_firmware_sync import FirmwareReleaseSyncError


class BaseFirmwareSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(_env_file=None, firmware_dir=self.temp.name,
                                base_firmware_releases_url='https://github.com/long-in-aitogy/esp32-base-sonarfix/releases')
        self.image = b'\xe9' + bytes(63)
        self.digest = hashlib.sha256(self.image).hexdigest()
        self.release = {'tag_name': 'v1.1.0', 'assets': [{
            'name': 'firmware.bin', 'size': len(self.image), 'digest': f'sha256:{self.digest}',
            'browser_download_url': 'https://github.com/long-in-aitogy/esp32-base-sonarfix/releases/download/v1.1.0/firmware.bin'}]}

    def fetch(self, url, _accept, _limit):
        return json.dumps(self.release).encode() if url.endswith('/latest') else self.image

    def test_import_single_bin_preserves_usb_support_files_and_is_idempotent(self):
        root = Path(self.temp.name)
        (root / 'latest.json').write_text(json.dumps({'version': 'v1.0.0', 'files': {'bootloader.bin': {'size': 42}}}))
        self.assertTrue(sync_latest_base_firmware_release(self.settings, self.fetch))
        meta = json.loads((root / 'latest.json').read_text())
        self.assertEqual(meta['files']['firmware.bin']['sha256'], self.digest)
        self.assertIn('bootloader.bin', meta['files'])
        self.assertEqual((root / 'firmware.bin').read_bytes(), self.image)
        self.assertFalse(sync_latest_base_firmware_release(self.settings, self.fetch))
        meta['version'] = '1.1.0'
        (root / 'latest.json').write_text(json.dumps(meta))
        self.assertFalse(sync_latest_base_firmware_release(self.settings, self.fetch))
        (root / 'firmware.bin').write_bytes(b'different')
        with self.assertRaises(FirmwareReleaseSyncError):
            sync_latest_base_firmware_release(self.settings, self.fetch)
        self.release['tag_name'] = 'v1.0.0'
        self.release['assets'][0]['browser_download_url'] = self.release['assets'][0]['browser_download_url'].replace('v1.1.0','v1.0.0')
        self.assertFalse(sync_latest_base_firmware_release(self.settings, self.fetch))

    def test_empty_source_missing_release_or_bin_is_not_an_error(self):
        self.assertFalse(sync_latest_base_firmware_release(self.settings.model_copy(update={'base_firmware_releases_url': ''}), self.fetch))
        def missing(*_):
            raise HTTPError('https://api.github.com/test', 404, 'missing', {}, None)
        self.assertFalse(sync_latest_base_firmware_release(self.settings, missing))
        self.release['assets'] = []
        self.assertFalse(sync_latest_base_firmware_release(self.settings, self.fetch))
        for value in ({'draft': True}, {'prerelease': True}, []):
            self.assertFalse(sync_latest_base_firmware_release(self.settings, lambda *_: json.dumps(value).encode()))

    def test_rejects_invalid_version_duplicate_asset_size_image_or_digest(self):
        original = json.loads(json.dumps(self.release))
        for change in ('version', 'duplicate', 'size', 'image', 'short', 'digest', 'url'):
            with self.subTest(change=change):
                self.release = json.loads(json.dumps(original))
                self.image = b'\xe9' + bytes(63)
                if change == 'version': self.release['tag_name'] = '../bad'
                if change == 'duplicate': self.release['assets'] *= 2
                if change == 'size': self.release['assets'][0]['size'] = 1
                if change == 'image': self.image = bytes(64)
                if change == 'short':
                    self.image = b'\xe9'; self.release['assets'][0]['size'] = 1
                if change == 'digest': self.release['assets'][0]['digest'] = 'sha256:bad'
                if change == 'url': self.release['assets'][0]['browser_download_url'] = 'https://example.com/firmware.bin'
                with self.assertRaises((FirmwareReleaseSyncError, HTTPException)):
                    sync_latest_base_firmware_release(self.settings, self.fetch)
                self.assertFalse((Path(self.temp.name) / 'latest.json').exists())

    def test_network_errors_propagate_to_background_retry(self):
        def denied(*_):
            raise HTTPError('https://api.github.com/test', 403, 'denied', {}, None)
        with self.assertRaises(HTTPError):
            sync_latest_base_firmware_release(self.settings, denied)

    def test_missing_optional_github_digest(self):
        self.release['assets'][0].pop('digest')
        self.assertTrue(sync_latest_base_firmware_release(self.settings, self.fetch))

    def test_env_source_and_interval(self):
        path = Path(self.temp.name) / '.env'
        path.write_text('BASE_FIRMWARE_RELEASES_URL=https://github.com/long-in-aitogy/esp32-base-sonarfix/releases\nBASE_FIRMWARE_SYNC_INTERVAL_SECONDS=600\n')
        settings = Settings(_env_file=path)
        self.assertEqual(settings.base_firmware_releases_url, self.settings.base_firmware_releases_url)
        self.assertEqual(settings.base_firmware_sync_interval_seconds, 600)


class BaseFirmwareLoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_retry_and_cancellation(self):
        settings = Settings(_env_file=None)
        for error in (None, RuntimeError('offline'), asyncio.CancelledError()):
            with patch('backend.control_plane.base_firmware_sync.asyncio.to_thread', side_effect=error) as worker, \
                 patch('backend.control_plane.base_firmware_sync.asyncio.sleep', side_effect=asyncio.CancelledError()) as sleep:
                with self.assertRaises(asyncio.CancelledError):
                    await base_firmware_release_sync_loop(settings)
                worker.assert_awaited_once()
                if isinstance(error, asyncio.CancelledError): sleep.assert_not_awaited()
                else: sleep.assert_awaited_once_with(settings.base_firmware_sync_interval_seconds)
