from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))

from fastapi import FastAPI, HTTPException, status
from fastapi.testclient import TestClient

from backend.control_plane.config import Settings
from backend.control_plane.firmware_routes import build_firmware_router


class FirmwareRoutesTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.firmware_dir = Path(self.tmpdir.name)
        self.settings = Settings(
            _env_file=None,
            auth_enabled=True,
            firmware_dir=str(self.firmware_dir),
            expected_agent_version="V2.4.2",
        )
        self.app = FastAPI()

        self.current_user_mock = SimpleNamespace(
            id="admin_1", username="admin", role="admin"
        )
        self.require_admin_mock = MagicMock()

        self.router = build_firmware_router(
            settings=self.settings,
            current_user=lambda: self.current_user_mock,
            require_admin=self.require_admin_mock,
        )
        self.app.include_router(self.router)
        self.client = TestClient(self.app)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_get_latest_firmware_returns_default(self):
        response = self.client.get("/api/firmware/latest")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["version"], "V2.4.2")
        self.assertEqual(data["target"], "ESP32")
        self.assertTrue(data.get("is_default", False))

    def test_upload_firmware_requires_admin(self):
        def reject_admin(user):
            raise HTTPException(status_code=403, detail="administrator access required")

        app = FastAPI()
        router = build_firmware_router(
            settings=self.settings,
            current_user=lambda: SimpleNamespace(id="mem_1", username="mem", role="member"),
            require_admin=reject_admin,
        )
        app.include_router(router)
        client = TestClient(app)

        response = client.post(
            "/api/admin/firmware/upload",
            data={"version": "V2.4.2"},
            files=[("files", ("bootloader.bin", b"\xe9" + b"\x00" * 31, "application/octet-stream"))],
        )
        self.assertEqual(response.status_code, 403)

    def test_upload_and_download_firmware(self):
        bootloader_bytes = bytearray(b"\x00" * 32)
        bootloader_bytes[0] = 0xe9
        partitions_bytes = b"\xaa\x50" + b"\x00" * 30
        firmware_bytes = bytearray(b"\x00" * 32)
        firmware_bytes[0] = 0xe9

        files = [
            ("files", ("bootloader.bin", bytes(bootloader_bytes), "application/octet-stream")),
            ("files", ("partitions.bin", partitions_bytes, "application/octet-stream")),
            ("files", ("firmware.bin", bytes(firmware_bytes), "application/octet-stream")),
        ]
        response = self.client.post(
            "/api/admin/firmware/upload",
            data={"version": "V2.4.2"},
            files=files,
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["firmware"]["version"], "V2.4.2")
        self.assertIn("bootloader.bin", body["firmware"]["files"])

        latest_resp = self.client.get("/api/firmware/latest")
        self.assertEqual(latest_resp.status_code, 200)
        latest_data = latest_resp.json()
        self.assertEqual(latest_data["version"], "V2.4.2")
        self.assertIn("/api/firmware/download/bootloader.bin", latest_data["download_urls"]["bootloader.bin"])

        dl_resp = self.client.get("/api/firmware/download/bootloader.bin")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(dl_resp.content, bytes(bootloader_bytes))

    def test_download_nonexistent_file_returns_404(self):
        response = self.client.get("/api/firmware/download/missing.bin")
        self.assertEqual(response.status_code, 404)

    def test_path_traversal_is_blocked(self):
        response = self.client.get("/api/firmware/download/..%2F..%2Fetc%2Fpasswd.bin")
        self.assertIn(response.status_code, (400, 404))


if __name__ == "__main__":
    unittest.main()
