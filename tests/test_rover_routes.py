"""Exercise Rover configuration and signed OTA release APIs without services."""

import asyncio
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from fastapi import HTTPException, UploadFile

from backend.control_plane.config import Settings
from backend.control_plane.entities import Command, Device, RoverFirmwareRelease
from backend.control_plane.base_firmware_store import save_release
from test_base_firmware_database import SqlDatabase
from sqlalchemy import delete
from backend.control_plane.rover_config_routes import build_rover_config_router
from backend.control_plane.rover_firmware_routes import build_rover_firmware_router
from backend.control_plane.schemas import RoverNtripRequest, RoverResetFinalizeRequest


class SessionContext:
    def __init__(self, session):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *_args):
        return False


class RoverRoutesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.settings = Settings(
            _env_file=None,
            auth_enabled=False,
            jwt_secret="test-jwt-secret",
            command_signing_secret="test-command-secret",
            rover_firmware_dir=str(self.root / "firmware"),
            rover_firmware_max_bytes=128,
        )
        self.user = SimpleNamespace(id="admin", username="admin", role="owner")
        self.device = Device(
            id="rover-1",
            name="Rover",
            platform="esp32",
            capabilities={"rover_monitoring": True},
            provisioned=True,
            mqtt_connected=True,
            websocket_connected=False,
        )
        self.command = None
        self.session = MagicMock()
        self.session.get = AsyncMock(side_effect=self.get_record)
        self.session.commit = AsyncMock(side_effect=self.commit)
        self.session.add = MagicMock(side_effect=self.add)
        self.database = SimpleNamespace(sessions=lambda: SessionContext(self.session))
        self.release_db = SqlDatabase(self.session)
        self.addCleanup(self.release_db.engine.dispose)

    def tearDown(self):
        self.temp_dir.cleanup()

    async def get_record(self, model, record_id):
        if model is Device:
            return self.device if self.device and record_id == self.device.id else None
        if model is Command:
            return self.command if self.command and record_id == self.command.id else None
        return None

    def add(self, value):
        if isinstance(value, Command):
            self.command = value

    async def commit(self):
        if self.command and self.command.status is None:
            self.command.status = "queued"

    @staticmethod
    def endpoints(router):
        return {route.name: route.endpoint for route in router.routes if hasattr(route, "endpoint")}

    def config_router(self, dispatch=None, audit=None):
        router = build_rover_config_router(
            self.database,
            self.settings,
            current_user=lambda: self.user,
            dispatch_command=dispatch or AsyncMock(return_value={"command_id": "cmd-1", "status": "sent", "transport": "mqtt"}),
            add_audit=audit or MagicMock(),
        )
        return self.endpoints(router)

    def firmware_router(self, mqtt=None, audit=None):
        router = build_rover_firmware_router(
            self.settings,
            current_user=lambda: self.user,
            require_admin=MagicMock(),
            add_audit=audit,
            database=self.release_db,
            mqtt_control=mqtt,
        )
        return self.endpoints(router)

    async def test_get_and_update_ntrip_configuration_encrypt_password(self):
        endpoints = self.config_router()
        request = RoverNtripRequest(
            name="Field rover",
            host="caster.example.com",
            port=2102,
            username="operator",
            password="secret",
            mountpoint="/RTCM32",
            websocket_base_url="wss://connect.aitogy.com:443",
        )

        result = await endpoints["set_ntrip_config"]("rover-1", request, self.user)
        self.assertEqual(result["transport"], "mqtt")
        self.assertNotIn("secret", self.device.rover_ntrip_config)
        config = await endpoints["get_ntrip_config"]("rover-1", self.user)
        self.assertEqual(config["host"], request.host)
        self.assertEqual(config["mountpoint"], "RTCM32")
        self.assertEqual(config["websocket_base_url"], "wss://connect.aitogy.com:443")
        self.assertTrue(config["password_configured"])

    async def test_separate_data_broker_and_ntrip_protocol(self):
        send = AsyncMock(return_value={"command_id": "1", "status": "sent", "transport": "mqtt"})
        routes = self.config_router(send)
        request = RoverNtripRequest(name="Test", host="caster.example", mountpoint="RTCM", password="caster-secret",
                                    ntrip_version="2.0", data_host="data.example", data_username="sensor",
                                    data_password="mqtt-secret", data_topic="test/gnss", data_tls=True, data_port=8883)
        save = routes["set_ntrip_config"]
        with self.assertRaises(HTTPException) as old:
            await save("rover-1", request, self.user)
        self.assertEqual(old.exception.status_code, 409)
        self.device.inventory = {"system_info": {"data_mqtt": {"rtcm_supported": True, "tls_supported": True}}}
        await save("rover-1", request, self.user)
        saved = await routes["get_ntrip_config"]("rover-1", self.user)
        self.assertEqual(saved["ntrip_version"], "2.0")
        self.assertEqual(saved["data_host"], "data.example")
        self.assertEqual(saved["data_topic"], "test/gnss")
        self.assertTrue(saved["data_tls"])
        self.assertNotIn("rtcm_topic", send.call_args.args[2])
        self.assertNotIn("secret", str(saved))
        blank = request.model_copy(update={"password": "", "data_password": "", "ntrip_version": "1.0"})
        await save("rover-1", blank, self.user)
        self.assertEqual(send.call_args.args[2]["data_password"], "mqtt-secret")
        self.assertEqual(send.call_args.args[2]["password"], "caster-secret")
        await save("rover-1", blank.model_copy(update={"data_host": "other.example", "host": "new.example"}), self.user)
        self.assertEqual(send.call_args.args[2]["data_password"], "")
        self.assertEqual(send.call_args.args[2]["password"], "")

    async def test_ntrip_rejects_bad_host_url_offline_and_non_rover(self):
        endpoints = self.config_router()
        request = RoverNtripRequest(name="R", host="caster.example.com", mountpoint="RTCM")
        bad_host_req = request.model_copy(update={"host": "bad host"})
        with self.assertRaises(HTTPException) as invalid_host:
            await endpoints["set_ntrip_config"]("rover-1", bad_host_req, self.user)
        self.assertEqual(invalid_host.exception.status_code, 400)
        bad_ws_req = request.model_copy(update={"websocket_base_url": "ws://insecure.example"})
        with self.assertRaises(HTTPException) as invalid_ws:
            await endpoints["set_ntrip_config"]("rover-1", bad_ws_req, self.user)
        self.assertEqual(invalid_ws.exception.status_code, 422)
        self.device.mqtt_connected = False
        with self.assertRaises(HTTPException) as offline:
            await endpoints["set_ntrip_config"]("rover-1", request, self.user)
        self.assertEqual(offline.exception.status_code, 503)
        self.device.tags = {"device_type": "fixed_base"}
        with self.assertRaises(HTTPException) as wrong_type:
            await endpoints["get_ntrip_config"]("rover-1", self.user)
        self.assertEqual(wrong_type.exception.status_code, 400)

    async def test_rover_reset_requires_completed_command_before_finalize(self):
        endpoints = self.config_router()
        dispatch = AsyncMock(return_value={"command_id": "reset-1", "status": "sent"})
        endpoints = self.config_router(dispatch)
        self.assertEqual((await endpoints["reset_rover"]("rover-1", self.user))["status"], "sent")
        self.command = Command(
            id="reset-1", device_id="rover-1", command_type="rover.factory_reset",
            payload={}, status="queued",
        )
        request = RoverResetFinalizeRequest(command_id="reset-1")
        with self.assertRaises(HTTPException) as pending:
            await endpoints["finalize_rover_reset"]("rover-1", request, self.user)
        self.assertEqual(pending.exception.status_code, 409)
        self.command.status = "completed"
        self.assertEqual((await endpoints["finalize_rover_reset"]("rover-1", request, self.user))["status"], "reset")
        self.assertFalse(self.device.provisioned)
        self.assertIsNone(self.device.rover_ntrip_config)

    async def test_rover_firmware_upload_list_download_and_validation(self):
        audit = MagicMock()
        endpoints = self.firmware_router(audit=audit)
        get_latest = endpoints["get_latest_rover_firmware"]
        self.assertTrue((await get_latest())["is_default"])
        self.assertEqual((await endpoints["list_rover_firmware_releases"](self.user))["releases"], [])
        content = b"\xe9" + b"\x00" * 31
        uploaded = await endpoints["upload_rover_firmware"](
            version=" v1.2.3 ", firmware=UploadFile(filename="firmware.bin", file=io.BytesIO(content)), user=self.user
        )
        self.assertEqual(uploaded["firmware"]["version"], "v1.2.3")
        audit.assert_called_once()
        self.assertEqual((await get_latest())["download_url"], "/api/rover/firmware/download/v1.2.3/firmware.bin")
        releases = await endpoints["list_rover_firmware_releases"](self.user)
        self.assertEqual(releases["releases"][0]["sha256"], hashlib.sha256(content).hexdigest())
        response = await endpoints["download_rover_firmware"]("v1.2.3", "firmware.bin")
        self.assertEqual(response.body, content)
        for version, data, expected in (
            ("bad/version", content, 400),
            ("v2", b"", 400),
            ("v2", b"wrong", 400),
            ("v1.2.3", content, 409),
        ):
            with self.subTest(version=version, data=data[:2]), self.assertRaises(HTTPException) as error:
                await endpoints["upload_rover_firmware"](
                    version=version, firmware=UploadFile(filename="firmware.bin", file=io.BytesIO(data)), user=self.user
                )
            self.assertEqual(error.exception.status_code, expected)

    async def test_firmware_listing_download_and_audit_handle_bad_release_records(self):
        endpoints = self.firmware_router(audit=MagicMock(side_effect=RuntimeError("audit unavailable")))
        self.settings.rover_firmware_dir = str(self.root / "firmware")
        firmware_dir = self.root / "firmware"
        firmware_dir.mkdir(parents=True)
        latest = firmware_dir / "latest.json"
        latest.write_text("invalid json")
        self.assertTrue((await endpoints["get_latest_rover_firmware"]())["is_default"])
        with self.assertRaises(HTTPException) as bad_filename:
            await endpoints["download_rover_firmware"]("v1", "manifest.json")
        self.assertEqual(bad_filename.exception.status_code, 404)
        with self.assertRaises(HTTPException) as missing_file:
            await endpoints["download_rover_firmware"]("v1", "firmware.bin")
        self.assertEqual(missing_file.exception.status_code, 404)

        releases = firmware_dir / "releases"
        (releases / "bad/version").mkdir(parents=True)
        (releases / "v0.1").mkdir()
        (releases / "v0.2").mkdir()
        (releases / "v0.2" / "firmware.bin").write_bytes(b"old image")
        result = await endpoints["list_rover_firmware_releases"](self.user)
        self.assertEqual(result["releases"], [])  # No filesystem fallback after DB migration.

        content = b"\xe9" + b"\x00" * 7
        upload = await endpoints["upload_rover_firmware"](
            version="v1", firmware=UploadFile(filename="firmware.bin", file=io.BytesIO(content)), user=self.user
        )
        self.assertTrue(upload["ok"])
        self.assertEqual((await endpoints["get_latest_rover_firmware"]())["version"], "v1")

    def write_release(self, content=None, metadata=None):
        content = content or (b"\xe9" + b"\x22" * 31)
        info = metadata['files']['firmware.bin'] if metadata else {
            'size': len(content), 'sha256': hashlib.sha256(content).hexdigest()}
        with self.release_db.factory() as session:
            session.execute(delete(RoverFirmwareRelease))
            session.add(RoverFirmwareRelease(version='v3.1.0', content=content,
                size=info['size'], sha256=info['sha256'], uploaded_by='test'))
            session.commit()

    async def test_firmware_update_rejects_missing_or_tampered_release_and_transport(self):
        endpoints = self.firmware_router(SimpleNamespace(connected=True))
        with self.assertRaises(HTTPException) as missing:
            await endpoints["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(missing.exception.status_code, 404)

        self.write_release(metadata={"version": "v3.1.0", "files": {"firmware.bin": {"size": 1, "sha256": "bad"}}})
        with self.assertRaises(HTTPException) as mismatch:
            await endpoints["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(mismatch.exception.status_code, 409)

        self.write_release()
        no_mqtt_endpoints = self.firmware_router(SimpleNamespace(connected=False))
        with self.assertRaises(HTTPException) as no_mqtt:
            await no_mqtt_endpoints["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(no_mqtt.exception.status_code, 503)
        with self.assertRaises(HTTPException) as no_device:
            self.device = None
            await endpoints["update_rover_firmware"]("missing", self.user)
        self.assertEqual(no_device.exception.status_code, 404)

    async def test_firmware_update_marks_failed_mqtt_deliveries(self):
        self.write_release()
        mqtt = SimpleNamespace(
            connected=True,
            publish_rover_command=AsyncMock(return_value=False),
            publish_rover_firmware=AsyncMock(return_value=False),
        )
        endpoints = self.firmware_router(mqtt)
        with self.assertRaises(HTTPException) as command_error:
            await endpoints["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(command_error.exception.status_code, 503)
        self.assertEqual(self.command.status, "unavailable")

        self.command = None
        mqtt.publish_rover_command.return_value = True
        self.command = None
        with self.assertRaises(HTTPException) as firmware_error:
            await endpoints["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(firmware_error.exception.status_code, 503)
        self.assertEqual(self.command.status, "failed")

    async def test_signed_ota_update_publishes_command_and_image_over_mqtt(self):
        content = b"\xe9" + b"\x11" * 31
        self.write_release(content)
        mqtt = SimpleNamespace(
            connected=True,
            publish_rover_command=AsyncMock(return_value=True),
            publish_rover_firmware=AsyncMock(return_value=True),
        )
        result = await self.firmware_router(mqtt)["update_rover_firmware"]("rover-1", self.user)
        self.assertEqual(result["status"], "sent")
        envelope = mqtt.publish_rover_command.await_args.args[1]
        self.assertEqual(envelope["command_type"], "rover.ota.install")
        self.assertTrue(envelope["payload"]["ota_signature"])
        mqtt.publish_rover_firmware.assert_awaited_once()
        self.assertEqual(mqtt.publish_rover_firmware.await_args.args[1], content)
        self.assertEqual(self.command.status, "sent")


    async def test_delete_rover_release_reselects_latest_and_blocks_sync(self):
        endpoints = self.firmware_router(audit=MagicMock())
        image = b"\xe9" + bytes(31)
        for version in ('v1.0.0', 'v2.0.0'):
            await endpoints['upload_rover_firmware'](version=version,
                firmware=UploadFile(filename='firmware.bin', file=io.BytesIO(image)), user=self.user)
        await endpoints['delete_rover_firmware']('v2.0.0', self.user)
        latest = await endpoints['get_latest_rover_firmware']()
        self.assertEqual(latest['version'], 'v1.0.0')
        self.assertEqual(latest['files']['firmware.bin']['sha256'], hashlib.sha256(image).hexdigest())
        rows = (await endpoints['list_rover_firmware_releases'](self.user))['releases']
        self.assertEqual([row['version'] for row in rows], ['v1.0.0'])
        with self.assertRaises(HTTPException) as missing:
            await endpoints['download_rover_firmware']('v2.0.0', 'firmware.bin')
        self.assertEqual(missing.exception.status_code, 404)
        self.assertFalse(await save_release(self.release_db, 'v2.0.0', image, 'GitHub', importing=True, model=RoverFirmwareRelease, max_bytes=128))
        with self.assertRaises(HTTPException): await endpoints['delete_rover_firmware']('../outside', self.user)
        with self.assertRaises(HTTPException): await endpoints['delete_rover_firmware']('missing', self.user)
        await endpoints['delete_rover_firmware']('v1.0.0', self.user)
        self.assertTrue((await endpoints['get_latest_rover_firmware']())['is_default'])

    async def test_delete_rover_release_is_blocked_during_ota(self):
        self.write_release()
        entered = asyncio.Event()
        finish = asyncio.Event()
        async def sending(*_):
            entered.set()
            await finish.wait()
            return True
        mqtt = SimpleNamespace(connected=True, publish_rover_command=AsyncMock(side_effect=sending),
                               publish_rover_firmware=AsyncMock(return_value=True))
        endpoints = self.firmware_router(mqtt)
        transfer = asyncio.create_task(endpoints['update_rover_firmware']('rover-1', self.user))
        await entered.wait()
        try:
            with self.assertRaises(HTTPException) as busy:
                await endpoints['delete_rover_firmware']('v3.1.0', self.user)
            self.assertEqual(busy.exception.status_code, 409)
        finally:
            finish.set()
            await transfer
        await endpoints['delete_rover_firmware']('v3.1.0', self.user)


if __name__ == "__main__":
    unittest.main()
