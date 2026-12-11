from pathlib import Path
import sys
import tempfile
import unittest

from dotenv import dotenv_values
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click"))
from backend.control_plane.config import Settings


class EnvironmentConfigTests(unittest.TestCase):
    def test_agent_version_is_loaded_from_env_and_trimmed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text('AGENT_VERSION=" 1.2.3 "\n')
            self.assertEqual(Settings(_env_file=path).expected_agent_version, "1.2.3")

    def test_rover_firmware_release_source_is_loaded_from_env(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text(
                "ROVER_FIRMWARE_RELEASES_URL=https://github.com/example/rover/releases\n"
                "ROVER_FIRMWARE_SYNC_INTERVAL_SECONDS=600\n"
            )
            settings = Settings(_env_file=path)
            self.assertEqual(
                settings.rover_firmware_releases_url,
                "https://github.com/example/rover/releases",
            )
            self.assertEqual(settings.rover_firmware_sync_interval_seconds, 600)

    def test_empty_agent_version_is_rejected(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, AGENT_VERSION="   ")

    def test_example_covers_all_settings_using_public_env_names(self):
        values = dotenv_values(ROOT / "aitogy.click/.env.example")
        names = {field.validation_alias or name.upper() for name, field in Settings.model_fields.items()}
        self.assertFalse(names - values.keys())
        self.assertEqual(values["AGENT_VERSION"], "V2.4.2")
        self.assertNotIn("EXPECTED_AGENT_VERSION", values)


if __name__ == "__main__":
    unittest.main()
