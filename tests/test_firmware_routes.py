from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))

from fastapi import HTTPException, UploadFile, status

from backend.control_plane.config import Settings
from backend.control_plane.firmware_routes import build_firmware_router


class FirmwareRoutesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.firmware_dir = Path(self.tmpdir.name)
        self.settings = Settings(
            _env_file=None,
            auth_enabled=True,
            firmware_dir=str(self.firmware_dir),
            expected_agent_version="V2.4.2",
        )
        self.current_user_mock = SimpleNamespace(
            id="admin_1", username="admin", role="admin"
        )
        self.require_admin_mock = MagicMock()

        self.router = build_firmware_router(
            settings=self.settings,
            current_user=lambda: self.current_user_mock,
            require_admin=self.require_admin_mock,
        )
        self.endpoints = {
            route.name: route.endpoint for route in self.router.routes if hasattr(route, "endpoint")
        }

    def tearDown(self):
        self.tmpdir.cleanup()

    async def test_get_latest_firmware_returns_default(self):
        get_latest = self.endpoints["get_latest_firmware"]
        data = await get_latest()
        self.assertEqual(data["version"], "V2.4.2")
        self.assertEqual(data["target"], "ESP32")
        self.assertTrue(data.get("is_default", False))

    async def test_upload_firmware_requires_admin(self):
        def reject_admin(user):
            raise HTTPException(status_code=403, detail="administrator access required")

        router = build_firmware_router(
            settings=self.settings,
            current_user=lambda: SimpleNamespace(id="mem_1", username="mem", role="member"),
            require_admin=reject_admin,
        )
        upload_endpoint = next(r.endpoint for r in router.routes if r.name == "upload_firmware")
        file_obj = UploadFile(filename="bootloader.bin", file=io.BytesIO(b"\xe9" + b"\x00" * 31))

        with self.assertRaises(HTTPException) as ctx:
            await upload_endpoint(
                version="V2.4.2",
                files=[file_obj],
                user=SimpleNamespace(id="mem_1", username="mem", role="member"),
            )
        self.assertEqual(ctx.exception.status_code, 403)

    async def test_upload_and_download_firmware(self):
        bootloader_bytes = bytearray(b"\x00" * 32)
        bootloader_bytes[0] = 0xe9
        partitions_bytes = b"\xaa\x50" + b"\x00" * 30
        firmware_bytes = bytearray(b"\x00" * 32)
        firmware_bytes[0] = 0xe9

        files = [
            UploadFile(filename="bootloader.bin", file=io.BytesIO(bytes(bootloader_bytes))),
            UploadFile(filename="partitions.bin", file=io.BytesIO(partitions_bytes)),
            UploadFile(filename="firmware.bin", file=io.BytesIO(bytes(firmware_bytes))),
        ]

        upload_endpoint = self.endpoints["upload_firmware"]
        body = await upload_endpoint(version="V2.4.2", files=files, user=self.current_user_mock)

        self.assertTrue(body["ok"])
        self.assertEqual(body["firmware"]["version"], "V2.4.2")
        self.assertIn("bootloader.bin", body["firmware"]["files"])

        get_latest = self.endpoints["get_latest_firmware"]
        latest_data = await get_latest()
        self.assertEqual(latest_data["version"], "V2.4.2")
        self.assertIn("/api/firmware/download/bootloader.bin", latest_data["download_urls"]["bootloader.bin"])

        download_endpoint = self.endpoints["download_firmware_file"]
        dl_resp = await download_endpoint("bootloader.bin")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(Path(dl_resp.path).read_bytes(), bytes(bootloader_bytes))

    async def test_download_nonexistent_file_returns_404(self):
        download_endpoint = self.endpoints["download_firmware_file"]
        with self.assertRaises(HTTPException) as ctx:
            await download_endpoint("missing.bin")
        self.assertEqual(ctx.exception.status_code, 404)

    async def test_path_traversal_is_blocked(self):
        download_endpoint = self.endpoints["download_firmware_file"]
        with self.assertRaises(HTTPException) as ctx:
            await download_endpoint("../../etc/passwd.bin")
        self.assertEqual(ctx.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
