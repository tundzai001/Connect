import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from backend.control_plane.config import Settings
from backend.control_plane.rover_firmware_sync import (
    FirmwareReleaseSyncError,
    sync_latest_rover_firmware_release,
)


class RoverFirmwareReleaseSyncTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.firmware_dir = Path(self.temp_dir.name)
        self.settings = Settings(
            _env_file=None,
            rover_firmware_dir=str(self.firmware_dir),
            rover_firmware_releases_url="https://github.com/example/rover/releases",
            rover_firmware_max_bytes=1024,
        )
        self.image = b"\xe9" + b"\x00" * 31
        self.tag = "v1.2.3"
        manifest = {
            "version": self.tag,
            "target": "ESP32_ROVER_MONITORING",
            "asset": "firmware.bin",
            "size": len(self.image),
            "sha256": hashlib.sha256(self.image).hexdigest(),
        }
        self.assets = {
            "manifest.json": json.dumps(manifest).encode("utf-8"),
            "firmware.bin": self.image,
        }
        self.release = {
            "tag_name": self.tag,
            "draft": False,
            "prerelease": False,
            "html_url": f"https://github.com/example/rover/releases/tag/{self.tag}",
            "published_at": "2026-12-11T00:00:00Z",
            "assets": [
                {
                    "name": name,
                    "size": len(content),
                    "browser_download_url": (
                        f"https://github.com/example/rover/releases/download/{self.tag}/{name}"
                    ),
                }
                for name, content in self.assets.items()
            ],
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def fetcher(self, url, _accept, max_bytes):
        if url == "https://api.github.com/repos/example/rover/releases/latest":
            content = json.dumps(self.release).encode("utf-8")
        else:
            name = url.rsplit("/", 1)[-1]
            content = self.assets[name]
        if len(content) > max_bytes:
            raise AssertionError("test asset exceeds requested byte limit")
        return content

    def test_imports_release_and_is_idempotent(self):
        self.assertTrue(sync_latest_rover_firmware_release(self.settings, self.fetcher))
        image_path = self.firmware_dir / "releases" / self.tag / "firmware.bin"
        self.assertEqual(image_path.read_bytes(), self.image)
        metadata = json.loads((self.firmware_dir / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["version"], self.tag)
        self.assertEqual(metadata["source"], "github_release")
        self.assertEqual(metadata["files"]["firmware.bin"]["sha256"], hashlib.sha256(self.image).hexdigest())
        self.assertFalse(sync_latest_rover_firmware_release(self.settings, self.fetcher))

    def test_rejects_bad_hash_without_persisting_release(self):
        manifest = json.loads(self.assets["manifest.json"])
        manifest["sha256"] = "0" * 64
        self.assets["manifest.json"] = json.dumps(manifest).encode("utf-8")
        self.release["assets"][0]["size"] = len(self.assets["manifest.json"])

        with self.assertRaises(FirmwareReleaseSyncError):
            sync_latest_rover_firmware_release(self.settings, self.fetcher)
        self.assertFalse((self.firmware_dir / "releases").exists())
        self.assertFalse((self.firmware_dir / "latest.json").exists())

    def test_rejects_asset_download_outside_configured_repository(self):
        self.release["assets"][1]["browser_download_url"] = "https://attacker.example/firmware.bin"
        with self.assertRaises(FirmwareReleaseSyncError):
            sync_latest_rover_firmware_release(self.settings, self.fetcher)
        self.assertFalse((self.firmware_dir / "releases").exists())

    def test_does_not_replace_a_newer_unprefixed_semver_release(self):
        current_version = "2.0.0"
        current_image = b"\xe9" + b"\x01" * 31
        current_digest = hashlib.sha256(current_image).hexdigest()
        current_dir = self.firmware_dir / "releases" / current_version
        current_dir.mkdir(parents=True)
        (current_dir / "firmware.bin").write_bytes(current_image)
        (self.firmware_dir / "latest.json").write_text(
            json.dumps({
                "version": current_version,
                "files": {"firmware.bin": {"sha256": current_digest}},
            }),
            encoding="utf-8",
        )

        self.assertFalse(sync_latest_rover_firmware_release(self.settings, self.fetcher))
        metadata = json.loads((self.firmware_dir / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(metadata["version"], current_version)
        self.assertEqual((current_dir / "firmware.bin").read_bytes(), current_image)
        self.assertFalse((self.firmware_dir / "releases" / self.tag).exists())


if __name__ == "__main__":
    unittest.main()
