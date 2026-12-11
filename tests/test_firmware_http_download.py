"""Upload one BIN, discover its release URL and verify the HTTP download bytes."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))

from fastapi import FastAPI
from backend.control_plane.config import Settings
from backend.control_plane.firmware_routes import build_firmware_router
from backend.control_plane.rover_firmware_routes import build_rover_firmware_router


async def request(app, method, path, body=b'', content_type=None):
    messages = []
    headers = [(b'host', b'test'), (b'content-length', str(len(body)).encode())]
    if content_type:
        headers.append((b'content-type', content_type.encode()))

    async def receive():
        return {'type': 'http.request', 'body': body, 'more_body': False}

    async def send(message):
        messages.append(message)

    await app({'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'}, 'http_version': '1.1',
               'method': method, 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
               'query_string': b'', 'headers': headers, 'server': ('test', 80),
               'client': ('127.0.0.1', 1234), 'root_path': ''}, receive, send)
    start = next(message for message in messages if message['type'] == 'http.response.start')
    payload = b''.join(message.get('body', b'') for message in messages if message['type'] == 'http.response.body')
    return start['status'], dict(start['headers']), payload


class FirmwareHttpDownloadTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_release_download_returns_exactly_one_uploaded_bin(self):
        image = b'\xe9' + bytes(4095)
        digest = hashlib.sha256(image).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            settings = Settings(_env_file=None, firmware_dir=directory + '/base',
                                rover_firmware_dir=directory + '/rover')
            user = SimpleNamespace(username='admin', role='admin')
            app = FastAPI()
            from test_base_firmware_database import SqlDatabase
            database = SqlDatabase()
            self.addCleanup(database.engine.dispose)
            for builder in (build_firmware_router, build_rover_firmware_router):
                app.include_router(builder(settings, lambda: user, lambda _: None, database=database))
            for target, upload_path, latest_path, field in (
                ('base', '/api/admin/firmware/upload', '/api/firmware/latest', 'files'),
                ('rover', '/api/admin/rover/firmware/upload', '/api/rover/firmware/latest', 'firmware'),
            ):
                with self.subTest(target=target):
                    boundary = 'firmware-http-test'
                    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="version"\r\n\r\n1.0.1\r\n'
                            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; filename="firmware.bin"\r\n'
                            'Content-Type: application/octet-stream\r\n\r\n').encode() + image + f'\r\n--{boundary}--\r\n'.encode()
                    status, _, payload = await request(app, 'POST', upload_path, body, f'multipart/form-data; boundary={boundary}')
                    self.assertEqual(status, 200, payload)
                    status, _, payload = await request(app, 'GET', latest_path)
                    self.assertEqual(status, 200)
                    release = json.loads(payload)
                    self.assertEqual(list(release['files']), ['firmware.bin'])
                    url = release['download_url'] if target == 'rover' else release['download_urls']['firmware.bin']
                    status, headers, downloaded = await request(app, 'GET', url)
                    self.assertEqual(status, 200)
                    self.assertEqual(headers[b'content-type'], b'application/octet-stream')
                    self.assertIn(b'filename="firmware.bin"', headers[b'content-disposition'])
                    self.assertEqual(int(headers[b'content-length']), len(image))
                    self.assertEqual(downloaded, image)
                    self.assertEqual(hashlib.sha256(downloaded).hexdigest(), digest)
                    self.assertEqual(release['files']['firmware.bin']['sha256'], digest)
