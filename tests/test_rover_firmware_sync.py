import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from copy import deepcopy
from urllib.error import HTTPError
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from fastapi import HTTPException
from backend.control_plane.base_firmware_store import save_release, read_release, list_releases, delete_release
from backend.control_plane.entities import RoverFirmwareRelease
from test_base_firmware_database import SqlDatabase

from backend.control_plane.config import Settings
from backend.control_plane.rover_firmware_sync import (
    FirmwareReleaseSyncError,
    sync_latest_rover_firmware_release,
)
import backend.control_plane.rover_firmware_sync as firmware_sync


class RoverFirmwareReleaseSyncTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.firmware_dir = Path(self.temp_dir.name)
        self.settings = Settings(
            _env_file=None,
            rover_firmware_dir=str(self.firmware_dir),
            rover_firmware_releases_url="https://github.com/example/rover/releases",
            rover_firmware_max_bytes=1024,
        )
        self.db = SqlDatabase()
        self.addCleanup(self.db.engine.dispose)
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

    def fetcher_for(self, release, assets):
        api_url = "https://api.github.com/repos/example/rover/releases/latest"

        def fetch(url, _accept, max_bytes):
            content = json.dumps(release).encode("utf-8") if url == api_url else assets[url.rsplit("/", 1)[-1]]
            if len(content) > max_bytes:
                raise AssertionError("test asset exceeds requested byte limit")
            return content

        return fetch

    async def test_imports_release_and_is_idempotent(self):
        self.assertTrue(await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher))
        self.assertEqual(await read_release(self.db, self.tag, RoverFirmwareRelease), self.image)
        rows = await list_releases(self.db, RoverFirmwareRelease)
        self.assertEqual(rows[0]['version'], self.tag)
        self.assertEqual(rows[0]['sha256'], hashlib.sha256(self.image).hexdigest())
        self.assertEqual(list(self.firmware_dir.iterdir()), [])
        self.assertFalse(await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher))

    async def test_github_alias_is_idempotent_and_cannot_replace_or_restore_a_manual_bin(self):
        for version, image in [('1.2.3', self.image), ('V1.2.3', self.image + b'x')]:
            with self.subTest(version=version):
                db = SqlDatabase()
                self.addCleanup(db.engine.dispose)
                await save_release(db, version, image, 'admin', model=RoverFirmwareRelease)
                if image == self.image:
                    self.assertFalse(await sync_latest_rover_firmware_release(self.settings, db, self.fetcher))
                else:
                    with self.assertRaises(HTTPException) as conflict:
                        await sync_latest_rover_firmware_release(self.settings, db, self.fetcher)
                    self.assertEqual(conflict.exception.status_code, 409)
                self.assertEqual(await read_release(db, version, RoverFirmwareRelease), image)
                await delete_release(db, version, RoverFirmwareRelease)
                self.assertFalse(await sync_latest_rover_firmware_release(self.settings, db, self.fetcher))
                self.assertEqual(await list_releases(db, RoverFirmwareRelease), [])

    async def test_rejects_bad_hash_without_persisting_release(self):
        manifest = json.loads(self.assets["manifest.json"])
        manifest["sha256"] = "0" * 64
        self.assets["manifest.json"] = json.dumps(manifest).encode("utf-8")
        self.release["assets"][0]["size"] = len(self.assets["manifest.json"])

        with self.assertRaises(FirmwareReleaseSyncError):
            await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher)
        self.assertFalse((self.firmware_dir / "releases").exists())
        self.assertFalse((self.firmware_dir / "latest.json").exists())

    async def test_rejects_asset_download_outside_configured_repository(self):
        self.release["assets"][1]["browser_download_url"] = "https://attacker.example/firmware.bin"
        with self.assertRaises(FirmwareReleaseSyncError):
            await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher)
        self.assertFalse((self.firmware_dir / "releases").exists())

    async def test_does_not_replace_a_newer_unprefixed_semver_release(self):
        current_version = "2.0.0"
        current_image = b"\xe9" + b"\x01" * 31
        await save_release(self.db, current_version, current_image, 'test', model=RoverFirmwareRelease, max_bytes=1024)
        self.assertTrue(await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher))
        rows = await list_releases(self.db, RoverFirmwareRelease)
        self.assertEqual(rows[0]['version'], current_version)
        self.assertEqual(await read_release(self.db, current_version, RoverFirmwareRelease), current_image)
        self.assertEqual(len(rows), 2)
        self.assertEqual(list(self.firmware_dir.iterdir()), [])

    async def test_rejects_invalid_release_urls_and_tags(self):
        for url in (
            "http://github.com/example/rover/releases",
            "https://github.com.evil/example/rover/releases",
            "https://github.com/example/rover/releases/latest?download=1",
            "https://github.com/example/rover/releases/tag/v1.2.3",
        ):
            with self.subTest(url=url):
                settings = self.settings.model_copy(update={"rover_firmware_releases_url": url})
                with self.assertRaises(FirmwareReleaseSyncError):
                    await sync_latest_rover_firmware_release(settings, self.db, self.fetcher)

        for tag in ("latest", "v1.2", "v01.2.3"):
            with self.subTest(tag=tag):
                self.release["tag_name"] = tag
                with self.assertRaises(FirmwareReleaseSyncError):
                    await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher)
                self.release["tag_name"] = self.tag

    async def test_handles_missing_draft_prerelease_and_invalid_json_responses(self):
        api_url = "https://api.github.com/repos/example/rover/releases/latest"

        def missing(_url, _accept, _max_bytes):
            error = HTTPError(api_url, 404, "Not Found", None, None)
            error.close()
            raise error

        self.assertFalse(await sync_latest_rover_firmware_release(self.settings, self.db, missing))
        for field in ("draft", "prerelease"):
            release = deepcopy(self.release)
            release[field] = True
            self.assertFalse(await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher_for(release, self.assets)))

        def invalid_json(url, _accept, _max_bytes):
            return b"{" if url == api_url else self.assets[url.rsplit("/", 1)[-1]]

        with self.assertRaises(FirmwareReleaseSyncError):
            await sync_latest_rover_firmware_release(self.settings, self.db, invalid_json)

    async def test_rejects_invalid_assets_manifests_and_firmware_images(self):
        def set_manifest(release, assets, **updates):
            manifest = json.loads(assets["manifest.json"])
            manifest.update(updates)
            assets["manifest.json"] = json.dumps(manifest).encode("utf-8")
            next(asset for asset in release["assets"] if asset["name"] == "manifest.json")["size"] = len(assets["manifest.json"])

        scenarios = []

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        release["assets"] = None
        scenarios.append(("missing asset list", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        release["assets"].append(deepcopy(release["assets"][0]))
        scenarios.append(("duplicate asset", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        release["assets"] = [asset for asset in release["assets"] if asset["name"] != "firmware.bin"]
        scenarios.append(("missing firmware", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        assets["manifest.json"] = b"{"
        next(asset for asset in release["assets"] if asset["name"] == "manifest.json")["size"] = 1
        scenarios.append(("invalid manifest JSON", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        set_manifest(release, assets, target="ESP32_OTHER")
        scenarios.append(("wrong target", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        set_manifest(release, assets, sha256="not-a-sha256")
        scenarios.append(("invalid manifest digest", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        firmware = next(asset for asset in release["assets"] if asset["name"] == "firmware.bin")
        firmware["size"] = len(assets["firmware.bin"]) + 1
        scenarios.append(("asset size mismatch", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        assets["firmware.bin"] = b"X" + assets["firmware.bin"][1:]
        set_manifest(release, assets, sha256=hashlib.sha256(assets["firmware.bin"]).hexdigest())
        scenarios.append(("non ESP32 image", release, assets))

        release, assets = deepcopy(self.release), deepcopy(self.assets)
        next(asset for asset in release["assets"] if asset["name"] == "firmware.bin")["browser_download_url"] = "https://attacker.example/firmware.bin"
        scenarios.append(("unsafe URL", release, assets))

        for label, release, assets in scenarios:
            with self.subTest(case=label):
                fetcher = self.fetcher_for(release, assets)
                with self.assertRaises(FirmwareReleaseSyncError):
                    await sync_latest_rover_firmware_release(self.settings, self.db, fetcher)

    async def test_rejects_same_version_with_different_digest_and_rolls_back_db_failure(self):
        await save_release(self.db, self.tag, b'\xe9' + bytes(33), 'test', model=RoverFirmwareRelease, max_bytes=1024)
        with self.assertRaises(HTTPException) as conflict:
            await sync_latest_rover_firmware_release(self.settings, self.db, self.fetcher)
        self.assertEqual(conflict.exception.status_code, 409)
        self.assertEqual(await read_release(self.db, self.tag, RoverFirmwareRelease), b'\xe9' + bytes(33))
        fresh = SqlDatabase()
        self.addCleanup(fresh.engine.dispose)
        with patch('sqlalchemy.orm.Session.commit', side_effect=RuntimeError('DB unavailable')):
            with self.assertRaises(RuntimeError):
                await sync_latest_rover_firmware_release(self.settings, fresh, self.fetcher)
        self.assertEqual(await list_releases(fresh, RoverFirmwareRelease), [])
        self.assertEqual(list(self.firmware_dir.iterdir()), [])

    async def test_sync_loop_retries_errors_and_propagates_cancellation(self):
        for error in (None, RuntimeError('offline'), asyncio.CancelledError()):
            with patch.object(firmware_sync, 'sync_latest_rover_firmware_release', side_effect=error) as worker, \
                 patch.object(firmware_sync.asyncio, 'sleep', side_effect=asyncio.CancelledError()) as sleep:
                with self.assertRaises(asyncio.CancelledError):
                    await firmware_sync.rover_firmware_release_sync_loop(self.settings, self.db)
                worker.assert_awaited_once_with(self.settings, self.db)
                if isinstance(error, asyncio.CancelledError): sleep.assert_not_awaited()
                else: sleep.assert_awaited_once_with(self.settings.rover_firmware_sync_interval_seconds)


if __name__ == "__main__":
    unittest.main()
