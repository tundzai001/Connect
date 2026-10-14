import ast
import asyncio
import ctypes
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any
import unittest
from unittest.mock import AsyncMock, MagicMock, Mock, patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click"))
from backend.control_plane.schemas import ProvisionRequest
from pydantic import ValidationError


def load_runtime_function(name, namespace):
    """Exercise runtime functions without opening the application database."""
    tree = ast.parse((ROOT / "aitogy.click/backend/control_plane/main.py").read_text())
    function = next(
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    )
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(ROOT / name), "exec"), namespace)
    return namespace[name]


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
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.session)
        context.__aexit__ = AsyncMock(return_value=False)
        self.database.sessions.return_value = context
        self.strip = Mock(side_effect=lambda value: value)
        self.record = load_runtime_function("record_agent_message", {
            "Any": Any, "database": self.database, "Device": Mock(),
            "AgentEvent": Mock(), "_strip_nul": self.strip,
            "utc_now": lambda: datetime.now(timezone.utc),
        })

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
                    revoke = load_runtime_function("revoke_device_sessions", {
                        "utc_now": lambda: datetime.now(timezone.utc), "timedelta": timedelta,
                        "secrets": SimpleNamespace(token_urlsafe=lambda size: "nonce"),
                        "settings": Mock(), "sign_command": Mock(return_value="signature"),
                        "derive_device_command_key": Mock(return_value="key"),
                        "database": self.database, "Device": Mock(),
                        "RemoteSession": SimpleNamespace(device_id=Mock(), revoked_at=Mock()),
                        "select": Mock(), "mqtt_control": mqtt, "registry": registry,
                        "signal_hub": hub,
                    })
                    await revoke("pi-office", "permissions changed", revoke_agent=revoke_agent)
                    self.assertIsNotNone(remote_session.revoked_at)
                    hub.close_device.assert_awaited_once()
                    self.assertEqual(mqtt.publish_command.await_count, int(revoke_agent))
                    self.assertEqual(registry.disconnect.await_count, int(revoke_agent))
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
