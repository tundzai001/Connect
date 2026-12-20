import ast
import asyncio
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path
from functools import partial
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click"))
from backend.control_plane.schemas import ProvisionRequest, CommandOut
from backend.control_plane.main import _apply_agent_presence, _apply_agent_command_result
from fastapi import HTTPException
from sqlalchemy import select
from backend.control_plane.entities import Command
from pydantic import ValidationError


def load_runtime_function(name, namespace):
    """Exercise runtime functions without opening the application database."""
    for key in ("Database", "Settings", "SignalHub", "TunnelHub", "MqttControl", "AgentRegistry"):
        namespace.setdefault(key, Any)
    for file in sorted((ROOT / "aitogy.click/backend/control_plane").glob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id in {'COMMAND_PROVISION', 'COMMAND_RENAME', 'DEVICE_NOT_FOUND'}:
                    namespace.setdefault(node.targets[0].id, ast.literal_eval(node.value))
        found = next(
            (node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name),
            None,
        )
        if found is not None:
            found.decorator_list = []
            exec(compile(ast.Module(body=[found], type_ignores=[]), str(ROOT / name), "exec"), namespace)
            return namespace[name]
    raise StopIteration(f"Function {name} not found")


class WindowsConsoleTests(unittest.TestCase):
    def setUp(self):
        self.kernel = Mock()
        self.kernel.GetStdHandle.return_value = 0x123456789ABC
        self.kernel.SetConsoleMode.return_value = 1
        self.mode = 0x0277

        def read_mode(handle, output):
            ctypes.cast(output, ctypes.POINTER(wintypes.DWORD))[0] = self.mode
            return 1

        self.kernel.GetConsoleMode.side_effect = read_mode
        self.logger = Mock()
        self.platform = SimpleNamespace(platform="win32")
        self.disable = load_runtime_function("disable_windows_quick_edit_mode", {
            "sys": self.platform, "logger": self.logger,
        })

    def test_windows_preserves_other_modes_and_full_width_handle(self):
        with patch("ctypes.WinDLL", return_value=self.kernel, create=True):
            self.disable()
        self.assertIs(self.kernel.GetStdHandle.restype, wintypes.HANDLE)
        self.kernel.SetConsoleMode.assert_called_once_with(
            0x123456789ABC, (self.mode | 0x0080) & ~0x0040,
        )
        self.logger.warning.assert_not_called()

    def test_non_windows_never_loads_windows_dll(self):
        self.platform.platform = "darwin"
        with patch("ctypes.WinDLL", create=True) as loader:
            self.disable()
        loader.assert_not_called()

    def test_missing_console_and_redirected_input_are_harmless(self):
        for handle in (None, 0, ctypes.c_void_p(-1).value):
            with self.subTest(handle=handle):
                self.kernel.GetStdHandle.return_value = handle
                with patch("ctypes.WinDLL", return_value=self.kernel, create=True):
                    self.disable()
        self.kernel.GetConsoleMode.assert_not_called()
        self.kernel.GetStdHandle.return_value = 123
        self.kernel.GetConsoleMode.side_effect = None
        self.kernel.GetConsoleMode.return_value = 0
        with patch("ctypes.WinDLL", return_value=self.kernel, create=True):
            self.disable()
        self.kernel.SetConsoleMode.assert_not_called()

    def test_console_api_failure_does_not_stop_startup(self):
        self.kernel.SetConsoleMode.return_value = 0
        with patch("ctypes.WinDLL", return_value=self.kernel, create=True), \
             patch("ctypes.get_last_error", return_value=5, create=True):
            self.disable()
        self.logger.warning.assert_called_once()
        with patch("ctypes.WinDLL", side_effect=OSError("unavailable"), create=True):
            self.disable()
        self.assertEqual(self.logger.warning.call_count, 2)


class AgentTelemetryTests(unittest.TestCase):
    def setUp(self):
        self.database = Mock()
        self.session = MagicMock()
        self.device = SimpleNamespace(provisioned=True)
        self.session.get = AsyncMock(return_value=self.device)
        self.session.commit = AsyncMock()
        self.session.scalar = AsyncMock(return_value=None)
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.session)
        context.__aexit__ = AsyncMock(return_value=False)
        self.database.sessions.return_value = context
        self.strip = Mock(side_effect=lambda value: value)
        self.record = partial(load_runtime_function("_record_agent_message", {
            "Any": Any, "database": self.database, "Device": Mock(),
            "AgentEvent": Mock(), "Command": Command, "select": select, "_strip_nul": self.strip,
            "utc_now": lambda: datetime.now(timezone.utc),
            "_apply_agent_presence": _apply_agent_presence, "_apply_agent_command_result": _apply_agent_command_result,
            "settings": SimpleNamespace(expected_agent_version="V3.0.2"),
        }), self.database, SimpleNamespace(expected_agent_version="V3.0.2"), Mock())

    def test_shell_stream_never_opens_a_database_session(self):
        async def scenario():
            for event_type in ("tunnel_ready", "tunnel_output", "tunnel_exit"):
                await self.record("pi-office", {"type": event_type, "data": "output" * 1000}, "websocket")
        asyncio.run(scenario())
        self.database.sessions.assert_not_called()
        self.strip.assert_not_called()

    def test_heartbeat_still_persists_agent_presence(self):
        asyncio.run(self.record("pi-office", {"type": "heartbeat", "payload": {}}, "mqtt"))
        self.database.sessions.assert_called_once()
        self.session.commit.assert_awaited_once()
        self.assertTrue(self.device.mqtt_connected)
        self.assertEqual(self.device.status, "online")
        self.assertIsNotNone(self.device.last_seen_at)

    def test_sensor_telemetry_updates_and_clears_sensor_status(self):
        self.device.provisioned = True
        self.device.device_type = "environment_monitoring"
        self.device.inventory = {"system_info": {"cellular": {"transport": "WIFI"}}}
        asyncio.run(self.record("pi-office", {
            "type": "sensor_telemetry",
            "payload": {"system_info": {
                "cellular": {"transport": "4G"},
                "sensor_status": {"connected": False, "error": "Chua tim thay RS485"},
            }},
        }, "mqtt"))
        sys_info = self.device.inventory["system_info"]
        self.assertEqual(sys_info["cellular"], {"transport": "4G"})
        self.assertEqual(sys_info["sensor_status"]["connected"], False)
        asyncio.run(self.record("pi-office", {
            "type": "sensor_telemetry",
            "payload": {"system_info": {"level_m": 0.5, "sensors": {"water_level": {"level_m": 0.5}}}},
        }, "mqtt"))
        self.assertNotIn("sensor_status", self.device.inventory["system_info"])

    def test_device_name_is_trimmed_before_length_validation(self):
        self.assertEqual(ProvisionRequest(name="  Pi office  ").name, "Pi office")
        with self.assertRaises(ValidationError):
            ProvisionRequest(name="   ")

    def test_repair_preserves_agent_credentials_but_access_revocation_does_not(self):
        async def scenario():
            for revoke_agent in (False, True):
                with self.subTest(revoke_agent=revoke_agent):
                    remote_session = SimpleNamespace(revoked_at=None)
                    self.device.mqtt_connected = True
                    self.session.scalars = AsyncMock(return_value=SimpleNamespace(all=lambda: [remote_session]))
                    mqtt = SimpleNamespace(connected=True, publish_command=AsyncMock())
                    registry = SimpleNamespace(disconnect=AsyncMock())
                    hub = SimpleNamespace(close_device=AsyncMock())
                    revoke = partial(load_runtime_function("_revoke_device_sessions", {
                        "utc_now": lambda: datetime.now(timezone.utc), "timedelta": timedelta,
                        "secrets": SimpleNamespace(token_urlsafe=lambda size: "nonce"),
                        "settings": Mock(), "sign_command": Mock(return_value="signature"),
                        "derive_device_command_key": Mock(return_value="key"),
                        "database": self.database, "Device": Mock(),
                        "RemoteSession": SimpleNamespace(device_id=Mock(), revoked_at=Mock()),
                        "select": Mock(), "mqtt_control": mqtt, "registry": registry,
                        "signal_hub": hub,
                    }), self.database, Mock(), mqtt, registry, hub)
                    await revoke("pi-office", "permissions changed", revoke_agent=revoke_agent)
                    self.assertIsNotNone(remote_session.revoked_at)
                    hub.close_device.assert_awaited_once()
                    self.assertEqual(mqtt.publish_command.await_count, int(revoke_agent))
                    self.assertEqual(registry.disconnect.await_count, int(revoke_agent))
        asyncio.run(scenario())


    def test_command_status_reports_expiry_without_overwriting_an_ack(self):
        async def scenario():
            now = datetime.now(timezone.utc)
            command = SimpleNamespace(id="one", device_id="pi", transport="mqtt", expires_at=now - timedelta(seconds=1))
            status = load_runtime_function("command_status", {
                "Depends": lambda value: None, "current_user": Mock(),
                "CommandOut": CommandOut, "database": self.database,
                "Command": Mock(), "Device": Mock(), "HTTPException": HTTPException,
                "require_device_role": AsyncMock(), "settings": SimpleNamespace(auth_enabled=True),
                "utc_now": lambda: now,
            })
            for original, expected in (("queued", "expired"), ("sent", "expired"), ("completed", "completed"), ("failed", "failed")):
                command.status = original
                self.session.get.side_effect = [command, self.device]
                result = await status("one", Mock())
                self.assertEqual(result.status, expected)
                self.assertEqual(command.status, original)
            command.status = "sent"
            command.expires_at = now + timedelta(seconds=60)
            self.session.get.side_effect = [command, self.device]
            self.assertEqual((await status("one", Mock())).status, "sent")
        asyncio.run(scenario())

    def test_already_provisioned_device_never_rotates_credentials(self):
        dispatch = AsyncMock()
        token_hash = Mock()
        provision = load_runtime_function("provision_device", {
            "Depends": lambda value: None, "current_user": Mock(),
            "ProvisionRequest": ProvisionRequest, "Any": Any,
            "database": self.database, "Device": Mock(), "HTTPException": HTTPException,
            "require_device_role": AsyncMock(), "settings": SimpleNamespace(auth_enabled=True),
            "secrets": SimpleNamespace(token_urlsafe=lambda size: "new-token"),
            "derive_device_command_key": Mock(return_value="key"),
            "_hash_device_token": token_hash, "deliver_command": dispatch,
            "utc_now": lambda: datetime.now(timezone.utc), "select": select, "Command": Command,
        })
        self.device.device_token_hash = "existing-token-hash"
        action = provision("pi", ProvisionRequest(name="Pi office"), Mock())
        with self.assertRaises(HTTPException) as error:
            asyncio.run(action)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual(self.device.device_token_hash, "existing-token-hash")
        token_hash.assert_not_called()
        dispatch.assert_not_awaited()
        self.session.commit.assert_not_awaited()


    def test_unknown_result_and_result_for_another_device_do_not_change_presence(self):
        for command in (None, SimpleNamespace(device_id="another-pi", status="sent")):
            with self.subTest(command=command):
                self.session.get.return_value = command
                asyncio.run(self.record("pi-office", {"type": "result", "command_id": "one", "payload": {"ok": True, "provisioned": False}}, "mqtt"))
                self.assertTrue(self.device.provisioned)
                self.session.commit.assert_not_awaited()

    def test_terminal_results_cannot_be_overwritten_by_duplicates(self):
        command = SimpleNamespace(device_id="pi-office", status="completed")
        self.session.get.return_value = command
        asyncio.run(self.record("pi-office", {"type": "result", "command_id": "one", "payload": {"ok": False}}, "mqtt"))
        self.assertEqual(command.status, "completed")
        self.session.get.assert_awaited_once_with(self.record.func.__globals__["Command"], "one", with_for_update=True)
        self.session.commit.assert_not_awaited()

    def test_rename_is_committed_from_ack_and_missing_ok_is_not_success(self):
        for ok in (True, None):
            with self.subTest(ok=ok):
                self.device.name = "Old name"
                command = SimpleNamespace(device_id="pi-office", status="sent", command_type="device.rename", payload={"name": "New name"}, issued_at=datetime.now(timezone.utc))
                self.session.get.side_effect = [command, self.device]
                asyncio.run(self.record("pi-office", {"type": "result", "command_id": "one", "payload": {"ok": ok}}, "mqtt"))
                self.assertEqual(command.status, "completed" if ok is True else "failed")
                self.assertEqual(self.device.name, "New name" if ok is True else "Old name")

    def test_generic_commands_cannot_bypass_sensitive_operation_permissions(self):
        dispatch = AsyncMock()
        send = load_runtime_function("send_command", {
            "CommandRequest": Mock(), "Any": Any, "Depends": lambda value: None,
            "current_user": Mock(), "HTTPException": HTTPException, "dispatch_command": dispatch,
        })
        for command_type in ("device.provision", "device.revoke", "device.rename", "webrtc.signal", "unknown"):
            action = send("pi", SimpleNamespace(type=command_type), Mock())
            with self.subTest(command=command_type), self.assertRaises(HTTPException) as error:
                asyncio.run(action)
            self.assertEqual(error.exception.status_code, 400)
        dispatch.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
