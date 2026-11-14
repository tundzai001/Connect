from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
import unittest

from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click" / "backend"))
from control_plane.device_features import (  # noqa: E402
    DeviceFeatureError,
    agent_version_matches,
    agent_version_sync_errors,
    compare_versions,
    matches_device,
    normalize_tags,
)


def device(**changes):
    value = {
        "id": "aitogy-pi-1",
        "name": "Living room Pi",
        "hostname": "raspberrypi",
        "platform": "linux",
        "architecture": "aarch64",
        "agent_version": "1.2.8",
        "status": "online",
        "last_seen_at": datetime.now(timezone.utc),
        "tags": {"site": "hanoi"},
        "inventory": {
            "model": "Raspberry Pi 5 Model B",
            "ram_total_bytes": 8 * 1024**3,
            "root_fs_total_bytes": 64 * 1024**3,
            "os_id": "debian",
            "os_version": "12",
        },
    }
    value.update(changes)
    return SimpleNamespace(**value)


class DeviceFeatureTests(unittest.TestCase):
    def test_structured_search_matches_inventory_and_tags(self):
        current = device()
        self.assertTrue(matches_device(current, 'model:"Raspberry Pi 5" ram>=4GiB tag:site=hanoi'))
        self.assertTrue(matches_device(current, "version>=1.0.0 os:debian"))
        self.assertFalse(matches_device(current, "ram>=16GiB"))
        self.assertFalse(matches_device(current, "status:offline"))

    def test_search_supports_recent_last_seen(self):
        current = device(last_seen_at=datetime.now(timezone.utc) - timedelta(minutes=5))
        self.assertTrue(matches_device(current, "last_seen<15m"))
        self.assertFalse(matches_device(current, "last_seen>15m"))

    def test_search_conditions_and_invalid_inputs(self):
        current = device(last_seen_at=datetime(2026, 1, 1, tzinfo=timezone.utc))
        now = datetime(2026, 1, 1, 0, 10, tzinfo=timezone.utc)
        for query in ('status:online', 'arch:aarch64', 'disk>=32GiB', 'version:1.2.8', 'tag:site=hanoi', 'last_seen<=15m'):
            with self.subTest(query=query):
                self.assertTrue(matches_device(current, query, now))
        for query in ('status:offline', 'disk>128GiB', 'version!=1.2.8', 'tag:site=other', 'last_seen<5m'):
            with self.subTest(query=query):
                self.assertFalse(matches_device(current, query, now))
        for query in ('status:unknown', 'ram:4GiB', 'version:invalid', 'last_seen=5m', 'unknown:value'):
            with self.subTest(query=query), self.assertRaises(DeviceFeatureError):
                matches_device(current, query, now)

    def test_tags_are_normalized_and_protected(self):
        self.assertEqual({"location": "Hanoi"}, normalize_tags({"Location": " Hanoi "}))
        with self.assertRaises(DeviceFeatureError):
            normalize_tags({"aitogy.internal": "reserved"})

    def test_versions_use_semantic_order(self):
        self.assertEqual(-1, compare_versions("1.9.0", "1.10.0"))
        self.assertEqual(1, compare_versions("1.0.0", "1.0.0-rc.1"))
        self.assertEqual(-1, compare_versions("1.0.0-rc.2", "1.0.0-rc.10"))
        self.assertEqual(-1, compare_versions("1.0.0-rc.2", "1.0.0-rc.beta"))
        self.assertEqual(-1, compare_versions("1.0.0-alpha", "1.0.0-alpha.1"))
        self.assertEqual(0, compare_versions("1.0.0-beta", "1.0.0-beta"))
        self.assertIsNone(compare_versions("invalid", "1.0.0"))

    def test_agent_version_sync_uses_cors_exact_match_contract(self):
        self.assertTrue(agent_version_matches(" v1.1.0 ", "V1.1.0"))
        self.assertFalse(agent_version_matches("1.1.1", "1.1.0"))
        self.assertFalse(agent_version_matches("", "1.1.0"))
        self.assertEqual([], agent_version_sync_errors("1.1.0", "1.1.0"))
        self.assertEqual(
            ["Lệch phiên bản agent: mới nhất 1.1.0 · hiện tại 1.0.0"],
            agent_version_sync_errors("1.0.0", "1.1.0"),
        )
        self.assertEqual(
            ["Lệch phiên bản agent: mới nhất 1.1.0 · hiện tại ??"],
            agent_version_sync_errors(None, "1.1.0"),
        )


if __name__ == "__main__":
    unittest.main()
