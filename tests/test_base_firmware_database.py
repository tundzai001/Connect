"""Real SQL storage plus HTTP release history, downloads, deletion and migration."""
from contextlib import asynccontextmanager
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker, undefer

from backend.control_plane.config import Settings
from backend.control_plane.entities import BaseFirmwareRelease, RoverFirmwareRelease
from backend.control_plane.firmware_routes import build_firmware_router
from backend.control_plane.base_firmware_store import import_legacy_release, save_release
from backend.control_plane.base_firmware_sync import sync_base_firmware_database
from test_firmware_http_download import request


class SqlDatabase:
    def __init__(self, fallback_session=None):
        self.fallback_session = fallback_session
        self.engine = create_engine('sqlite://')
        BaseFirmwareRelease.__table__.create(self.engine)
        RoverFirmwareRelease.__table__.create(self.engine)
        self.factory = sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def sessions(self):
        with self.factory() as session:
            fallback = self.fallback_session
            class AsyncSession:
                def get_bind(self): return session.get_bind()
                def add(self, value):
                    if isinstance(value, (BaseFirmwareRelease, RoverFirmwareRelease)):
                        session.add(value)
                    else:
                        fallback.add(value)
                async def get(self, model, key):
                    if model in (BaseFirmwareRelease, RoverFirmwareRelease):
                        return session.get(model, key)
                    return await fallback.get(model, key)
                async def scalar(self, *args): return session.scalar(*args)
                async def scalars(self, *args): return session.scalars(*args)
                async def commit(self):
                    session.commit()
                    if fallback is not None: await fallback.commit()
                async def rollback(self): session.rollback()
            yield AsyncSession()


class BaseFirmwareDatabaseTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = SqlDatabase()
        self.addCleanup(self.db.engine.dispose)
        self.settings = Settings(_env_file=None, firmware_dir=self.directory.name,
                                base_firmware_releases_url='https://github.com/example/base/releases')
        self.user = SimpleNamespace(username='admin', role='admin')
        self.require_admin = Mock()
        self.app = FastAPI()
        self.app.include_router(build_firmware_router(self.settings, lambda: self.user, self.require_admin, database=self.db))
        self.image = b'\xe9' + bytes(127)

    async def upload(self, version, image=None, filename='firmware.bin'):
        image = self.image if image is None else image
        boundary = 'database-release-test'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="version"\r\n\r\n{version}\r\n'
                f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="{filename}"\r\n'
                'Content-Type: application/octet-stream\r\n\r\n').encode() + image + f'\r\n--{boundary}--\r\n'.encode()
        return await request(self.app, 'POST', '/api/admin/firmware/upload', body,
                             f'multipart/form-data; boundary={boundary}')

    async def releases(self):
        status, _, payload = await request(self.app, 'GET', '/api/admin/firmware/releases')
        self.assertEqual(status, 200)
        return json.loads(payload)['releases']

    async def test_two_versions_download_original_bytes_delete_latest_and_preserve_old(self):
        self.assertEqual((await self.upload('v1.0.0'))[0], 200)
        newer = b'\xe9' + bytes(128)
        self.assertEqual((await self.upload('v1.1.0', newer))[0], 200)
        rows = await self.releases()
        self.assertEqual([row['version'] for row in rows], ['v1.1.0', 'v1.0.0'])
        self.assertTrue(rows[0]['is_latest'])
        self.assertFalse(rows[1]['is_latest'])
        for row, expected in zip(rows, [newer, self.image]):
            status, headers, image = await request(self.app, 'GET', row['download_url'])
            self.assertEqual(status, 200)
            self.assertEqual(image, expected)
            self.assertEqual(hashlib.sha256(image).hexdigest(), row['sha256'])
            self.assertIn(b'firmware.bin', headers[b'content-disposition'])
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])
        self.assertEqual((await self.upload('v1.0.0', newer))[0], 409)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/firmware/releases/v1.1.0'))[0], 200)
        self.assertEqual((await request(self.app, 'GET', rows[0]['download_url']))[0], 404)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/firmware/releases/v1.1.0'))[0], 404)
        status, _, latest = await request(self.app, 'GET', '/api/firmware/latest')
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(latest)['version'], 'v1.0.0')
        self.assertEqual((await request(self.app, 'GET', '/api/firmware/download/firmware.bin'))[2], self.image)
        self.assertFalse(await save_release(self.db, 'v1.1.0', newer, 'GitHub', importing=True))
        await save_release(self.db, 'v0.9.0', self.image, 'GitHub', importing=True)
        self.assertEqual((await self.releases())[0]['version'], 'v1.0.0')
        await request(self.app, 'DELETE', '/api/admin/firmware/releases/v0.9.0')
        with self.db.factory() as session:
            deleted = session.scalar(select(BaseFirmwareRelease).options(undefer(BaseFirmwareRelease.content))
                                     .where(BaseFirmwareRelease.version == 'v1.1.0'))
            self.assertIsNone(deleted.content)
            self.assertIsNotNone(deleted.deleted_at)
        await request(self.app, 'DELETE', '/api/admin/firmware/releases/v1.0.0')
        self.assertEqual(await self.releases(), [])
        self.assertTrue(json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])['is_default'])
        self.assertEqual((await request(self.app, 'GET', '/api/firmware/download/firmware.bin'))[0], 404)

    async def test_validation_and_admin_authorization(self):
        for version, image, name in [('bad/version', self.image, 'firmware.bin'),
                                      ('v1', b'bad', 'firmware.bin'), ('v1', bytes(128), 'firmware.bin'),
                                      ('v1', self.image, 'bootloader.bin')]:
            self.assertEqual((await self.upload(version, image, name))[0], 400)
        self.require_admin.side_effect = HTTPException(403, 'administrator access required')
        self.assertEqual((await self.upload('v1'))[0], 403)
        self.assertEqual((await request(self.app, 'GET', '/api/admin/firmware/releases'))[0], 403)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/firmware/releases/v1'))[0], 403)

    async def test_missing_postgres_firmware_schema_reports_unavailable(self):
        class MissingRelation(Exception):
            sqlstate = '42P01'

        @asynccontextmanager
        async def unavailable_session():
            async def scalars(*args):
                raise ProgrammingError('SELECT', {}, MissingRelation())

            yield SimpleNamespace(scalars=scalars)

        self.db.sessions = unavailable_session
        for url in ('/api/firmware/latest', '/api/admin/firmware/releases', '/api/firmware/download/firmware.bin'):
            status, _, content = await request(self.app, 'GET', url)
            self.assertEqual(status, 503)
            self.assertIn('cập nhật cơ sở dữ liệu', json.loads(content)['detail'])

    async def test_usb_metadata_omits_missing_or_other_release_files(self):
        root = Path(self.directory.name)
        (root / 'bootloader.bin').write_bytes(bytes(32))
        (root / 'latest.json').write_text(json.dumps({
            'version': 'v1.0.0',
            'files': {'bootloader.bin': {'size': 32}, 'partitions.bin': {'size': 32}},
        }))
        self.assertEqual((await self.upload('v1.0.0'))[0], 200)
        latest = json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])
        self.assertEqual(set(latest['files']), {'bootloader.bin', 'firmware.bin'})
        self.assertEqual((await self.upload('v1.1.0'))[0], 200)
        latest = json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])
        self.assertEqual(set(latest['files']), {'firmware.bin'})

    async def test_legacy_import_is_idempotent_and_preserves_disk_for_rollback(self):
        root = Path(self.directory.name)
        self.assertFalse(await import_legacy_release(self.settings, self.db))
        (root / 'firmware.bin').write_bytes(self.image)
        meta = {'version': 'v1.0.0', 'files': {'firmware.bin': {'sha256': hashlib.sha256(self.image).hexdigest()}, 'bootloader.bin': {'size': 32}}}
        (root / 'latest.json').write_text(json.dumps(meta))
        (root / 'bootloader.bin').write_bytes(bytes(32))
        self.assertTrue(await import_legacy_release(self.settings, self.db))
        self.assertFalse(await import_legacy_release(self.settings, self.db))
        self.assertEqual((root / 'firmware.bin').read_bytes(), self.image)
        latest = json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])
        self.assertIn('bootloader.bin', latest['files'])
        self.assertEqual((await request(self.app, 'GET', '/api/firmware/download/bootloader.bin'))[0], 200)
        self.assertEqual((await request(self.app, 'GET', '/api/firmware/download/partitions.bin'))[0], 404)
        (root / 'firmware.bin').write_bytes(b'bad')
        with self.assertRaises(ValueError): await import_legacy_release(self.settings, self.db)

    async def test_github_sync_writes_bin_to_db_without_disk_and_does_not_resurrect_deleted(self):
        asset = {'name': 'firmware.bin', 'size': len(self.image),
                 'browser_download_url': 'https://github.com/example/base/releases/download/v1.0.0/firmware.bin'}
        release = {'tag_name': 'v1.0.0', 'assets': [asset]}
        def fetch(url, *_): return json.dumps(release).encode() if url.endswith('/latest') else self.image
        self.assertTrue(await sync_base_firmware_database(self.settings, self.db, fetch))
        self.assertEqual(len(await self.releases()), 1)
        self.assertEqual(list(Path(self.directory.name).iterdir()), [])
        await request(self.app, 'DELETE', '/api/admin/firmware/releases/v1.0.0')
        self.assertFalse(await sync_base_firmware_database(self.settings, self.db, fetch))
        self.assertEqual(await self.releases(), [])
        release['assets'] = []
        self.assertFalse(await sync_base_firmware_database(self.settings, self.db, fetch))

    async def test_github_usb_bundle_serves_versioned_assets_and_honors_deletion(self):
        version = 'v1.1.1'
        binaries = {'firmware.bin': self.image, 'bootloader.bin': self.image + b'boot',
                    'partitions.bin': b'\xaa\x50' + bytes(30)}
        release = {'tag_name': version, 'assets': [
            {'name': name, 'size': len(data), 'digest': f'sha256:{hashlib.sha256(data).hexdigest()}',
             'browser_download_url': f'https://github.com/example/base/releases/download/{version}/{name}'}
            for name, data in binaries.items()
        ]}

        def fetch(url, *_):
            return json.dumps(release).encode() if url.endswith('/latest') else binaries[url.rsplit('/', 1)[-1]]

        self.assertTrue(await sync_base_firmware_database(self.settings, self.db, fetch))
        self.assertFalse(await sync_base_firmware_database(self.settings, self.db, fetch))
        latest = json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])
        self.assertEqual(set(latest['files']), set(binaries))
        for name, expected in binaries.items():
            status, _, content = await request(self.app, 'GET', latest['download_urls'][name])
            self.assertEqual(status, 200)
            self.assertEqual(content, expected)
        releases = await self.releases()
        bundle_url = releases[0]['usb_bundle_url']
        self.assertEqual(bundle_url, f'/api/firmware/releases/{version}/usb.zip')
        status, headers, payload = await request(self.app, 'GET', bundle_url)
        self.assertEqual(status, 200)
        self.assertEqual(headers[b'content-type'], b'application/zip')
        self.assertIn(b'base-4g-v1.1.1-usb.zip', headers[b'content-disposition'])
        with ZipFile(BytesIO(payload)) as archive:
            self.assertEqual(set(archive.namelist()), set(binaries))
            self.assertEqual({name: archive.read(name) for name in archive.namelist()}, binaries)

        url = latest['download_urls']['bootloader.bin']
        self.assertIn(f'/releases/{version}/usb/', url)
        status, _, legacy_bytes = await request(self.app, 'GET', '/api/firmware/download/bootloader.bin')
        self.assertEqual((status, legacy_bytes), (200, binaries['bootloader.bin']))
        self.assertEqual((await self.upload('v1.2.0'))[0], 200)
        latest = json.loads((await request(self.app, 'GET', '/api/firmware/latest'))[2])
        self.assertEqual(set(latest['files']), {'firmware.bin'})
        self.assertNotIn('usb_bundle_url', (await self.releases())[0])
        self.assertEqual((await request(self.app, 'GET', '/api/firmware/releases/v1.2.0/usb.zip'))[0], 404)
        self.assertEqual((await request(self.app, 'GET', url))[0], 200)
        await request(self.app, 'DELETE', f'/api/admin/firmware/releases/{version}')
        self.assertEqual((await request(self.app, 'GET', bundle_url))[0], 404)
        self.assertEqual((await request(self.app, 'GET', url))[0], 404)
        self.assertFalse(await sync_base_firmware_database(self.settings, self.db, fetch))

    async def test_github_alias_cannot_replace_or_restore_manual_release(self):
        asset = {'name': 'firmware.bin', 'size': len(self.image),
                 'browser_download_url': 'https://github.com/example/base/releases/download/v1.0.0/firmware.bin'}
        release = {'tag_name': 'v1.0.0', 'assets': [asset]}
        def fetch(url, *_): return json.dumps(release).encode() if url.endswith('/latest') else self.image
        original = self.image[:-1] + b'x'
        self.assertEqual((await self.upload('1.0.0', original))[0], 200)
        self.assertEqual((await self.upload('V1.0.0'))[0], 409)
        with self.assertRaises(HTTPException) as conflict:
            await sync_base_firmware_database(self.settings, self.db, fetch)
        self.assertEqual(conflict.exception.status_code, 409)
        rows = await self.releases()
        self.assertEqual([row['version'] for row in rows], ['1.0.0'])
        self.assertEqual((await request(self.app, 'GET', rows[0]['download_url']))[2], original)
        self.assertEqual((await request(self.app, 'DELETE', '/api/admin/firmware/releases/1.0.0'))[0], 200)
        self.assertFalse(await sync_base_firmware_database(self.settings, self.db, fetch))
        self.assertEqual((await self.upload('V1.0.0'))[0], 409)
        self.assertEqual(await self.releases(), [])

    async def test_custom_labels_are_distinct_and_corrupted_download_is_blocked(self):
        for version in ('build', 'vbuild', '1.0.0-rc1', 'v1.0.0-rc1'):
            self.assertEqual((await self.upload(version))[0], 200)
        with self.db.factory() as session:
            session.get(BaseFirmwareRelease, 'build').content = self.image[:-1] + b'x'
            session.commit()
        status, _, _ = await request(self.app, 'GET', '/api/firmware/releases/build/firmware.bin')
        self.assertEqual(status, 409)
