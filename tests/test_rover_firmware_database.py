"""Rover BIN migration and HTTP downloads/deletion use real SQL storage."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from fastapi import FastAPI, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer
from backend.control_plane.config import Settings
from backend.control_plane.entities import RoverFirmwareRelease
from backend.control_plane.base_firmware_store import list_releases, read_release, save_release
from backend.control_plane.rover_firmware_routes import build_rover_firmware_router
from backend.control_plane.rover_firmware_store import import_legacy_rover_releases
from test_base_firmware_database import SqlDatabase
from test_firmware_http_download import request


class RoverFirmwareDatabaseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = Settings(_env_file=None, rover_firmware_dir=self.temp.name)
        self.db = SqlDatabase()
        self.addCleanup(self.db.engine.dispose)
        self.user = SimpleNamespace(username='admin', role='admin')
        self.admin = Mock()
        self.app = FastAPI()
        self.app.include_router(build_rover_firmware_router(self.settings, lambda: self.user, self.admin, database=self.db))
        self.image = b'\xe9' + bytes(127)

    def legacy(self, version, image=None):
        directory = self.root / 'releases' / version
        directory.mkdir(parents=True, exist_ok=True)
        binary = directory / 'firmware.bin'
        binary.write_bytes(self.image if image is None else image)
        return binary

    async def upload(self, version):
        boundary = 'rover-db-test'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="version"\r\n\r\n{version}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="firmware"; filename="firmware.bin"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n').encode() + self.image + f'\r\n--{boundary}--\r\n'.encode()
        return await request(self.app, 'POST', '/api/admin/rover/firmware/upload', body,
                             f'multipart/form-data; boundary={boundary}')

    async def test_http_upload_download_delete_and_tombstone_without_files(self):
        for version in ('v1.0.0', 'v2.0.0'):
            self.assertEqual((await self.upload(version))[0], 200)
        self.assertEqual(list(self.root.iterdir()), [])
        status, _, payload = await request(self.app, 'GET', '/api/admin/rover/firmware/releases')
        self.assertEqual(status, 200)
        rows = json.loads(payload)['releases']
        self.assertEqual([row['version'] for row in rows], ['v2.0.0', 'v1.0.0'])
        for row in rows:
            status, headers, downloaded = await request(self.app, 'GET', row['download_url'])
            self.assertEqual(status, 200)
            self.assertEqual(headers[b'content-type'], b'application/octet-stream')
            self.assertIn(b'filename="firmware.bin"', headers[b'content-disposition'])
            self.assertEqual(downloaded, self.image)
            self.assertEqual(hashlib.sha256(downloaded).hexdigest(), row['sha256'])
        self.assertEqual((await self.upload('v1.0.0'))[0], 409)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/rover/firmware/releases/v2.0.0'))[0], 200)
        self.assertEqual((await request(self.app, 'GET', rows[0]['download_url']))[0], 404)
        latest = json.loads((await request(self.app, 'GET', '/api/rover/firmware/latest'))[2])
        self.assertEqual(latest['version'], 'v1.0.0')
        self.assertFalse(await save_release(self.db, 'v2.0.0', self.image, 'GitHub', importing=True,
                                          model=RoverFirmwareRelease, max_bytes=1024))
        with self.db.factory() as session:
            row = session.scalar(select(RoverFirmwareRelease).options(undefer(RoverFirmwareRelease.content))
                                 .where(RoverFirmwareRelease.version == 'v2.0.0'))
            self.assertIsNone(row.content)
            self.assertIsNotNone(row.deleted_at)
        self.admin.side_effect = HTTPException(403, 'administrator access required')
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/rover/firmware/releases/v1.0.0'))[0], 403)

    async def test_migrate_all_versions_and_deleted_markers_then_remove_verified_bins(self):
        for version in ('v1.0.0', 'v2.0.0', 'v3.0.0'):
            self.legacy(version)
        (self.root / 'releases/v3.0.0/.deleted').write_text('deleted')
        (self.root / 'latest.json').write_text(json.dumps({'version': 'v2.0.0', 'files': {
            'firmware.bin': {'sha256': hashlib.sha256(self.image).hexdigest(), 'size': len(self.image)}}}))
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 2)
        rows = await list_releases(self.db, RoverFirmwareRelease)
        self.assertEqual([row['version'] for row in rows], ['v2.0.0', 'v1.0.0'])
        self.assertEqual(await read_release(self.db, 'v1.0.0', RoverFirmwareRelease), self.image)
        self.assertFalse((self.root / 'releases').exists())
        self.assertFalse((self.root / 'latest.json').exists())
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
        self.assertFalse(await save_release(self.db, 'v3.0.0', self.image, 'GitHub', importing=True,
                                           model=RoverFirmwareRelease, max_bytes=1024))

    async def test_partial_db_failure_retains_uncommitted_bins_and_retry_resumes(self):
        first, second = self.legacy('v1.0.0'), self.legacy('v2.0.0')
        original = Session.commit
        calls = 0
        def fail_second(session):
            nonlocal calls
            calls += 1
            if calls == 2: raise RuntimeError('DB unavailable')
            return original(session)
        with patch.object(Session, 'commit', autospec=True, side_effect=fail_second):
            with self.assertRaises(RuntimeError): await import_legacy_rover_releases(self.settings, self.db)
        self.assertFalse(first.exists())
        self.assertEqual(second.read_bytes(), self.image)
        self.assertEqual(await read_release(self.db, 'v1.0.0', RoverFirmwareRelease), self.image)
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 1)
        self.assertFalse(second.exists())
        self.assertEqual(len(await list_releases(self.db, RoverFirmwareRelease)), 2)

    async def test_checksum_or_verification_failure_retains_original_bin(self):
        binary = self.legacy('v1.0.0')
        metadata = self.root / 'latest.json'
        metadata.write_text(json.dumps({'version': 'v1.0.0', 'files': {'firmware.bin': {'sha256': '0' * 64}}}))
        with self.assertRaises(ValueError): await import_legacy_rover_releases(self.settings, self.db)
        self.assertTrue(binary.exists())
        metadata.unlink()
        with patch('backend.control_plane.rover_firmware_store.read_release', return_value=b'corrupt'):
            with self.assertRaises(ValueError): await import_legacy_rover_releases(self.settings, self.db)
        self.assertEqual(binary.read_bytes(), self.image)
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
        self.assertFalse(binary.exists())

    async def test_deleted_db_row_never_resurrects_from_an_old_copy(self):
        await self.upload('v1.0.0')
        await request(self.app, 'DELETE', '/api/admin/rover/firmware/releases/v1.0.0')
        self.legacy('v1.0.0')
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
        self.assertEqual(await list_releases(self.db, RoverFirmwareRelease), [])
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_symlinks_and_unknown_legacy_directories_are_not_imported(self):
        with tempfile.TemporaryDirectory() as external:
            outside = Path(external) / 'firmware.bin'
            outside.write_bytes(self.image)
            releases = self.root / 'releases'
            releases.mkdir()
            (releases / 'v1.0.0').symlink_to(external, target_is_directory=True)
            (releases / 'unknown space').mkdir()
            self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
            directory = releases / 'v2.0.0'
            directory.mkdir()
            (directory / 'firmware.bin').symlink_to(outside)
            with self.assertRaises(ValueError): await import_legacy_rover_releases(self.settings, self.db)
            self.assertEqual(outside.read_bytes(), self.image)

    async def test_symlinked_archive_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as external:
            (self.root / 'releases').symlink_to(external, target_is_directory=True)
            with self.assertRaises(ValueError): await import_legacy_rover_releases(self.settings, self.db)
            self.assertTrue(Path(external).exists())

    async def test_alias_migration_verifies_existing_bin_and_handles_deletion_first(self):
        self.assertEqual((await self.upload('V1.0.0'))[0], 200)
        self.assertEqual((await self.upload('1.0.0'))[0], 409)
        duplicate = self.legacy('v1.0.0')
        deleted = self.legacy('v2.0.0')
        deleted.with_name('.deleted').touch()
        self.legacy('2.0.0')
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
        self.assertFalse(duplicate.exists())
        rows = await list_releases(self.db, RoverFirmwareRelease)
        self.assertEqual([row['version'] for row in rows], ['V1.0.0'])
        self.assertEqual(await read_release(self.db, 'V1.0.0', RoverFirmwareRelease), self.image)
        self.assertEqual((await self.upload('V2.0.0'))[0], 409)

    async def test_migration_retains_conflicting_alias_and_checks_metadata_across_prefixes(self):
        await self.upload('1.0.0')
        binary = self.legacy('v1.0.0', self.image + b'x')
        metadata = self.root / 'latest.json'
        metadata.write_text(json.dumps({'version': '1.0.0', 'files': {'firmware.bin': {'sha256': '0' * 64}}}))
        with self.assertRaises(ValueError):
            await import_legacy_rover_releases(self.settings, self.db)
        metadata.unlink()
        with self.assertRaises(HTTPException) as conflict:
            await import_legacy_rover_releases(self.settings, self.db)
        self.assertEqual(conflict.exception.status_code, 409)
        self.assertEqual(binary.read_bytes(), self.image + b'x')
        self.assertEqual(await read_release(self.db, '1.0.0', RoverFirmwareRelease), self.image)

    async def test_historical_aliases_keep_their_own_download_and_delete_urls(self):
        with self.db.factory() as session:
            for version, image in [('1.0.0', self.image), ('v1.0.0', self.image + b'x')]:
                session.add(RoverFirmwareRelease(version=version, content=image, size=len(image),
                            sha256=hashlib.sha256(image).hexdigest(), uploaded_by='legacy'))
            session.commit()
        self.assertEqual((await self.upload('V1.0.0'))[0], 409)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/rover/firmware/releases/1.0.0'))[0], 200)
        self.assertEqual((await request(self.app, 'GET', '/api/rover/firmware/download/1.0.0/firmware.bin'))[0], 404)
        self.assertEqual(await read_release(self.db, 'v1.0.0', RoverFirmwareRelease), self.image + b'x')

    async def test_invalid_legacy_metadata_never_discards_unverified_bin(self):
        binary = self.legacy('1.0.0')
        metadata = self.root / 'latest.json'
        for raw in ('{', '[]', '{"version":"../bad"}'):
            metadata.write_text(raw)
            with self.assertRaises(ValueError):
                await import_legacy_rover_releases(self.settings, self.db)
            self.assertEqual(binary.read_bytes(), self.image)
        metadata.unlink()
        metadata.symlink_to(binary)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            await import_legacy_rover_releases(self.settings, self.db)
        self.assertEqual(binary.read_bytes(), self.image)
        self.assertEqual(await list_releases(self.db, RoverFirmwareRelease), [])

    async def test_download_rejects_truncated_rover_bin(self):
        await self.upload('1.0.0')
        with self.db.factory() as session:
            session.get(RoverFirmwareRelease, '1.0.0').content = self.image[:-1]
            session.commit()
        status, _, _ = await request(self.app, 'GET', '/api/rover/firmware/download/1.0.0/firmware.bin')
        self.assertEqual(status, 409)

    async def test_legacy_empty_archive_after_last_deletion_still_imports_markers(self):
        marker = self.legacy('v1.2.3')
        marker.rename(marker.with_name('.deleted'))
        (self.root / 'latest.json').write_text(json.dumps({
            'target': 'ESP32_ROVER_MONITORING', 'version': None, 'is_default': True, 'files': {}}))
        self.assertEqual(await import_legacy_rover_releases(self.settings, self.db), 0)
        self.assertEqual((await self.upload('1.2.3'))[0], 409)
        self.assertEqual(list(self.root.iterdir()), [])
