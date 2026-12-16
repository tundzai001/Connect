import base64
import asyncio
import hashlib
import hmac
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "45.117.179.125"))

from agent.agent import WebRtcPeerManager


class WebRtcConfigTests(unittest.TestCase):
    def test_coturn_rest_credentials_use_expiring_agent_identity(self):
        manager = WebRtcPeerManager(
            lambda _payload: None,
            ["stun:example.test:3478"],
            ["turn:example.test:3478"],
            "",
            "",
            "shared-secret",
            120,
        )
        username, credential = manager._turn_credentials()
        expiry, subject = username.split(":", 1)
        expected = base64.b64encode(
            hmac.new(
                b"shared-secret", username.encode(), hashlib.sha1
            ).digest()
        ).decode()
        self.assertEqual("agent", subject)
        self.assertGreaterEqual(int(expiry), int(time.time()) + 119)
        self.assertEqual(expected, credential)


class WebRtcShutdownTests(unittest.IsolatedAsyncioTestCase):
    async def test_shutdown_cancels_and_waits_for_shell_tasks(self):
        manager = WebRtcPeerManager(lambda _payload: None, [], [], '', '')
        stopped = asyncio.Event()

        async def shell():
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        task = asyncio.create_task(shell())
        manager._shell_tasks.add(task)
        task.add_done_callback(manager._shell_tasks.discard)
        await asyncio.sleep(0)
        await manager.close()
        self.assertTrue(stopped.is_set())
        self.assertTrue(task.cancelled())
        self.assertFalse(manager._shell_tasks)


if __name__ == "__main__":
    unittest.main()
