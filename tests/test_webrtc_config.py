import base64
import hashlib
import hmac
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.asia"))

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


if __name__ == "__main__":
    unittest.main()
