import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click"))
sys.path.insert(0, str(ROOT))

from backend.control_plane.security import derive_device_command_key, sign_command, verify_command
from agent.agent import _verify_command


class CommandSigningTests(unittest.TestCase):
    def test_signature_covers_command_envelope(self):
        settings = type("Settings", (), {"command_signing_secret": "master", "jwt_secret": "fallback"})()
        command = {
            "command_id": "cmd-1",
            "device_id": "aitogy-pi",
            "command_type": "ping",
            "payload": {"value": 1},
            "issued_at": 10,
            "expires_at": 20,
        }
        key = derive_device_command_key(settings, command["device_id"])
        command["signature"] = sign_command(command, key)
        self.assertTrue(verify_command(command, key))
        self.assertTrue(_verify_command(command, key))
        command["payload"]["value"] = 2
        self.assertFalse(verify_command(command, key))

    def test_missing_signature_is_rejected(self):
        self.assertFalse(verify_command({"command_id": "cmd-1"}, "key"))

    def test_first_provision_can_be_verified_with_one_time_token(self):
        command = {
            "command_id": "cmd-provision",
            "device_id": "aitogy-pi",
            "command_type": "device.provision",
            "payload": {"name": "Office Pi", "device_token": "t" * 48, "command_signing_key": "k" * 64},
            "issued_at": 10,
            "expires_at": 20,
        }
        command["signature"] = sign_command(command, command["payload"]["device_token"])
        self.assertTrue(_verify_command(command, command["payload"]["device_token"]))
if __name__ == "__main__":
    unittest.main()
