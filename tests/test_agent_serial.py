import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from agent.agent import get_machine_serial, _default_device_id


class AgentSerialTests(unittest.TestCase):
    def test_existing_valid_serial_is_reused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            serial_file = Path(tmpdir) / "device_id.txt"
            serial_file.write_text("LP_001122334455", encoding="utf-8")
            resolved = get_machine_serial(base_dir=tmpdir)
            self.assertEqual(resolved, "LP_001122334455")

    def test_existing_16hex_serial_is_reused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            serial_file = Path(tmpdir) / "device_id.txt"
            serial_file.write_text("000000002f496b57", encoding="utf-8")
            resolved = get_machine_serial(base_dir=tmpdir)
            self.assertEqual(resolved, "000000002f496b57")

    def test_existing_pi_prefix_is_reused(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            serial_file = Path(tmpdir) / "device_id.txt"
            serial_file.write_text("PI_123456789abc", encoding="utf-8")
            resolved = get_machine_serial(base_dir=tmpdir)
            self.assertEqual(resolved, "PI_123456789abc")

    def test_windows_mac_serial_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("agent.agent.IS_WINDOWS", True), \
                 patch("uuid.getnode", return_value=0x112233445566):
                resolved = get_machine_serial(base_dir=tmpdir)
                self.assertEqual(resolved, "LP_112233445566")
                self.assertEqual((Path(tmpdir) / "device_id.txt").read_text(encoding="utf-8"), "LP_112233445566")

    def test_raspberry_pi_serial_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cpuinfo = "Hardware\t: BCM2835\nRevision\t: a02082\nSerial\t\t: 100000008862ca8a\nModel\t\t: Raspberry Pi 3 Model B Rev 1.2\n"
            cpuinfo_file = Path(tmpdir) / "cpuinfo"
            cpuinfo_file.write_text(cpuinfo, encoding="utf-8")

            with patch("agent.agent.IS_WINDOWS", False), \
                 patch("agent.agent.IS_RASPBERRY_PI", True), \
                 patch("builtins.open", unittest.mock.mock_open(read_data=cpuinfo)):
                resolved = get_machine_serial(base_dir=tmpdir)
                self.assertEqual(resolved, "100000008862ca8a")

    def test_unknown_fallback_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("agent.agent.IS_WINDOWS", False), \
                 patch("agent.agent.IS_RASPBERRY_PI", False):
                resolved = get_machine_serial(base_dir=tmpdir)
                self.assertTrue(resolved.startswith("UNK_"))
                self.assertEqual(len(resolved), 16)
                self.assertEqual((Path(tmpdir) / "device_id.txt").read_text(encoding="utf-8"), resolved)

    def test_default_device_id_delegates_to_serial(self):
        with patch("agent.agent.get_machine_serial", return_value="000000002f496b57"):
            self.assertEqual(_default_device_id(), "000000002f496b57")

    def test_ignores_other_service_geodetic_serial(self):
        with tempfile.TemporaryDirectory() as home_dir, tempfile.TemporaryDirectory() as state_dir:
            geodetic_dir = Path(home_dir) / "geodetic"
            geodetic_dir.mkdir()
            (geodetic_dir / "device_id.txt").write_text("00000000ae414af3", encoding="utf-8")
            with patch.dict(os.environ, {"HOME": home_dir, "AITOGY_STATE_DIR": state_dir}), \
                 patch("agent.agent.IS_WINDOWS", False), \
                 patch("agent.agent.IS_RASPBERRY_PI", False):
                resolved = get_machine_serial(base_dir=state_dir)
                self.assertTrue(resolved.startswith("UNK_"))
                self.assertNotEqual(resolved, "00000000ae414af3")


if __name__ == "__main__":
    unittest.main()
