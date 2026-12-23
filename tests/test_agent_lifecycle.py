import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.agent import Agent, AitogyWebSocketControl, WebRtcPeerManager


class AgentLifecycleTests(unittest.IsolatedAsyncioTestCase):
    def test_shell_messages_handle_resize_input_and_raw_data(self):
        shell = Mock()
        WebRtcPeerManager._handle_shell_message(shell, '{"type":"resize","cols":80,"rows":24}')
        shell.resize.assert_called_once_with(80, 24)
        WebRtcPeerManager._handle_shell_message(shell, '{"type":"input","data":"ls\\n"}')
        WebRtcPeerManager._handle_shell_message(shell, '{invalid')
        WebRtcPeerManager._handle_shell_message(shell, b'raw')
        self.assertEqual([call.args[0] for call in shell.write.call_args_list], ['ls\n', '{invalid', b'raw'])

    async def test_websocket_requires_encryption_for_remote_hosts(self):
        agent = Agent.__new__(Agent)
        agent.device_id = 'device'
        agent.device_token = 'token'
        with patch.dict('os.environ', {'AITOGY_AGENT_WS_URL': '', 'AITOGY_CONTROL_URL': 'https://example.test', 'AITOGY_ALLOW_INSECURE_WS': 'false'}):
            self.assertTrue(agent._ws_url().startswith('wss://example.test/'))
        with patch.dict('os.environ', {'AITOGY_AGENT_WS_URL': '', 'AITOGY_CONTROL_URL': 'http://example.test', 'AITOGY_ALLOW_INSECURE_WS': 'false'}):
            with self.assertLogs('agent', level='ERROR'):
                self.assertEqual(agent._ws_url(), '')
        with patch.dict('os.environ', {'AITOGY_AGENT_WS_URL': '', 'AITOGY_CONTROL_URL': 'http://127.0.0.1:8000', 'AITOGY_ALLOW_INSECURE_WS': 'false'}):
            self.assertTrue(agent._ws_url().startswith('ws://127.0.0.1:8000/'))
        with patch.dict('os.environ', {'AITOGY_AGENT_WS_URL': 'ws://example.test/ws/agent', 'AITOGY_ALLOW_INSECURE_WS': 'true'}):
            self.assertTrue(agent._ws_url().startswith('ws://example.test/'))

    async def test_disabled_websocket_does_not_start_a_connection(self):
        agent = Agent.__new__(Agent)
        agent._loop = asyncio.get_running_loop()
        agent._ws_task = None
        agent.provisioned = True
        agent.device_token = 'token'
        agent._ws_url = Mock(return_value='')
        with patch('agent.agent.AitogyWebSocketControl') as control:
            agent._start_websocket()
        control.assert_not_called()
        self.assertIsNone(agent._ws_task)

    async def test_replacement_stops_without_revoking_credentials(self):
        agent = Agent.__new__(Agent)
        agent._stop = asyncio.Event()
        agent._revoke_local_credentials = AsyncMock()
        await agent._handle_ws_message({"type": "disconnect", "reason": "replaced"})
        self.assertTrue(agent._stop.is_set())
        agent._revoke_local_credentials.assert_not_awaited()
        await agent._handle_ws_message({"type": "disconnect", "reason": "revoked"})
        agent._revoke_local_credentials.assert_awaited_once()

    async def test_shutdown_without_websocket_still_cleans_up_mqtt_and_shells(self):
        agent = Agent.__new__(Agent)
        agent._stop = asyncio.Event()
        agent._stop.set()
        agent.provisioned = True
        agent._mqtt = Mock()
        agent._ws = None
        agent._ws_task = None
        agent._start_websocket = Mock()
        agent._heartbeat_loop = AsyncMock()
        agent._webrtc = SimpleNamespace(close=AsyncMock())
        agent._shells = {"session": Mock()}
        agent._close_shell = AsyncMock()
        with patch.object(asyncio.get_running_loop(), "add_signal_handler"):
            await agent.run()
        agent._mqtt.disconnect.assert_called_once()
        agent._mqtt.loop_stop.assert_called_once()
        agent._close_shell.assert_awaited_once_with("session")
        agent._webrtc.close.assert_awaited_once()

    async def test_restart_joins_old_websocket_task(self):
        agent = Agent.__new__(Agent)
        started = asyncio.Event()
        finished = asyncio.Event()

        async def old_connection():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                finished.set()

        agent._ws = SimpleNamespace(close=AsyncMock())
        previous = agent._ws
        agent._ws_task = asyncio.create_task(old_connection())
        task = agent._ws_task
        agent._start_websocket = Mock()
        await started.wait()
        await agent._restart_websocket()
        self.assertTrue(task.done())
        self.assertTrue(finished.is_set())
        previous.close.assert_awaited_once()
        agent._start_websocket.assert_called_once()

    async def test_cancelling_websocket_joins_both_io_tasks(self):
        control = AitogyWebSocketControl("wss://fixture", AsyncMock())
        started = [asyncio.Event(), asyncio.Event()]
        finished = [asyncio.Event(), asyncio.Event()]

        async def io_task(index):
            try:
                started[index].set()
                await asyncio.Event().wait()
            finally:
                finished[index].set()

        control._send_loop = lambda socket: io_task(0)
        control._receive_loop = lambda socket: io_task(1)
        context = SimpleNamespace()

        class SocketContext:
            async def __aenter__(self):
                return context

            async def __aexit__(self, *args):
                return False

        with patch("agent.agent.websockets", SimpleNamespace(connect=lambda *args, **kwargs: SocketContext())):
            task = asyncio.create_task(control.run())
            await asyncio.gather(*(event.wait() for event in started))
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(all(event.is_set() for event in finished))
        self.assertFalse(control.connected)

    async def test_close_interrupts_reconnect_backoff(self):
        control = AitogyWebSocketControl("wss://fixture", AsyncMock())
        attempted = asyncio.Event()

        def unavailable(*args, **kwargs):
            attempted.set()
            raise OSError("offline")

        with patch("agent.agent.websockets", SimpleNamespace(connect=unavailable)):
            task = asyncio.create_task(control.run())
            await attempted.wait()
            await control.close()
            await asyncio.wait_for(task, timeout=0.2)

    async def test_persistence_failure_reports_failed_command_and_restores_memory(self):
        agent = Agent.__new__(Agent)
        agent.device_name = "Old name"
        agent.device_token = "token"
        agent.command_signing_key = "key"
        agent.provisioned = True
        agent._journal = SimpleNamespace(seen=lambda command_id: False, add=Mock(), result=lambda command_id: None, complete=Mock())
        agent._save_state = Mock(side_effect=OSError("disk full"))
        agent._send_command_result = AsyncMock()
        with patch("agent.agent._verify_command", return_value=True), self.assertLogs("agent", level="ERROR"):
            await agent._handle_command({"command_id": "one", "command_type": "device.rename", "payload": {"name": "New name"}}, "mqtt")
        self.assertEqual(agent.device_name, "Old name")
        result = agent._send_command_result.await_args.args[1]
        self.assertFalse(result["ok"])
        self.assertIn("disk space", result["error"])

    async def test_revocation_still_closes_sessions_when_disk_cannot_be_updated(self):
        agent = Agent.__new__(Agent)
        agent._save_state = Mock(side_effect=OSError("read-only filesystem"))
        agent._webrtc = SimpleNamespace(close=AsyncMock())
        agent._shells = {"one": Mock()}
        agent._close_shell = AsyncMock()
        agent._stop = asyncio.Event()
        with self.assertLogs("agent", level="ERROR"):
            await agent._revoke_local_credentials()
        self.assertEqual(agent.device_token, "")
        self.assertEqual(agent.command_signing_key, "")
        self.assertFalse(agent.provisioned)
        agent._close_shell.assert_awaited_once_with("one")
        self.assertTrue(agent._stop.is_set())

    async def test_socket_failure_cancels_a_blocked_result_replay(self):
        started = asyncio.Event()
        finished = asyncio.Event()
        async def replay():
            try:
                started.set()
                await asyncio.Event().wait()
            finally:
                finished.set()
        control = AitogyWebSocketControl("wss://fixture", AsyncMock(), replay)
        async def failing_sender(socket):
            await started.wait()
            raise OSError("socket lost")
        control._send_loop = failing_sender
        control._receive_loop = lambda socket: asyncio.Event().wait()
        socket = SimpleNamespace(close=AsyncMock())
        class Context:
            async def __aenter__(self):
                return socket
            async def __aexit__(self, *args):
                return False
        with patch("agent.agent.websockets", SimpleNamespace(connect=lambda *args, **kwargs: Context())), self.assertLogs("agent", level="WARNING"):
            task = asyncio.create_task(control.run())
            await asyncio.wait_for(finished.wait(), timeout=0.5)
            await control.close()
            await asyncio.wait_for(task, timeout=0.5)
        self.assertFalse(control.connected)

    def test_system_health_telemetry_includes_disk_and_cpu_metrics(self):
        import threading
        agent = Agent.__new__(Agent)
        agent._health_lock = threading.Lock()
        agent._health_cache = None
        agent._health_cached_at = 0.0
        agent._previous_cpu_times = None
        health = agent._system_health()
        self.assertIn("cpu", health)
        self.assertIn("memory", health)
        self.assertIn("disk", health)
        self.assertIn("temperature", health)
        self.assertIn("uptime_seconds", health)
        self.assertIn("timestamp", health)
        disk = health["disk"]
        self.assertIsInstance(disk, dict)
        self.assertIn("total_gb", disk)
        self.assertIn("used_gb", disk)
        self.assertIn("percent", disk)
        self.assertGreater(disk["total_gb"], 0)
        self.assertGreaterEqual(disk["percent"], 0)
        self.assertIn("frequency_mhz", health["cpu"])
        self.assertIn("core_volts", health["cpu"])

    async def test_reset_command_wipes_state_and_stops(self):
        import hashlib
        import hmac
        import tempfile
        import time
        from agent.agent import CommandJournal, _canonical_command

        with tempfile.TemporaryDirectory() as tmpdir:
            state_dir = Path(tmpdir)
            agent = Agent.__new__(Agent)
            agent.state_dir = state_dir
            agent.credentials_path = state_dir / "credentials.json"
            agent.state_path = state_dir / "agent.json"
            agent.token_path = state_dir / "device.token"
            agent.command_key_path = state_dir / "command.key"
            device_id_path = state_dir / "device_id.txt"
            pairing_path = state_dir / "pairing.token"
            journal_path = state_dir / "commands.json"
            for p in (agent.credentials_path, agent.state_path, agent.token_path, agent.command_key_path, device_id_path, pairing_path):
                p.write_text("old", encoding="utf-8")
            agent.device_id = "00000000ae414af3"
            agent.device_name = "BDS.KC"
            agent.device_token = "tok_123"
            agent.command_signing_key = "signing_secret"
            agent.provisioned = True
            agent._journal = CommandJournal(journal_path)
            agent._stop = asyncio.Event()
            agent._webrtc = SimpleNamespace(close=AsyncMock())
            agent._shells = {}
            agent._send_command_result = AsyncMock()

            msg = {
                "command_id": "cmd_reset_1",
                "device_id": agent.device_id,
                "command_type": "device.reset",
                "payload": {},
                "issued_at": int(time.time()),
                "expires_at": int(time.time()) + 30,
            }
            msg["signature"] = hmac.new(
                agent.command_signing_key.encode("utf-8"),
                _canonical_command(msg),
                hashlib.sha256,
            ).hexdigest()

            await agent._execute_command(msg, "mqtt")

            agent._send_command_result.assert_awaited_once_with("cmd_reset_1", {"ok": True, "reset": True}, "mqtt")
            self.assertTrue(agent._stop.is_set())
            self.assertFalse(agent.provisioned)
            self.assertEqual(agent.device_token, "")
            self.assertEqual(agent.command_signing_key, "")
            for p in (agent.credentials_path, agent.state_path, agent.token_path, agent.command_key_path, device_id_path, pairing_path, journal_path):
                self.assertFalse(p.exists(), f"{p.name} should be deleted on reset")

    def test_restart_geodetic_service_sudo_flows(self):
        from types import SimpleNamespace
        agent = Agent.__new__(Agent)
        with patch("agent.agent.IS_WINDOWS", False), \
             patch("subprocess.run", return_value=SimpleNamespace(returncode=1, stderr="sudo: a password is required\n", stdout="")) as run_mock:
            res = agent._restart_geodetic_service("")
            self.assertEqual(res, {"ok": False, "error": "sudo_password_required", "needs_password": True})
            self.assertEqual(run_mock.call_args[0][0], ["sudo", "-n", "systemctl", "restart", "geodetic-agent.service"])

        with patch("agent.agent.IS_WINDOWS", False), \
             patch("subprocess.run", return_value=SimpleNamespace(returncode=1, stderr="Sorry, try again.\nsudo: 1 incorrect password attempt\n", stdout="")):
            res = agent._restart_geodetic_service("wrong")
            self.assertEqual(res, {"ok": False, "error": "invalid_sudo_password", "needs_password": True})

        with patch("agent.agent.IS_WINDOWS", False), \
             patch("subprocess.run", return_value=SimpleNamespace(returncode=0, stderr="", stdout="")) as run_mock:
            res = agent._restart_geodetic_service("secret")
            self.assertEqual(res, {"ok": True, "restarted": True, "service": "geodetic-agent.service"})
            self.assertEqual(run_mock.call_args[0][0], ["sudo", "-S", "-p", "", "systemctl", "restart", "geodetic-agent.service"])


if __name__ == "__main__":
    unittest.main()
