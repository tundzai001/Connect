from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from dotenv import dotenv_values
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "aitogy.click"))
from backend.control_plane.config import Settings


class EnvironmentConfigTests(unittest.TestCase):
    def test_agent_version_is_loaded_from_env_and_trimmed(self):
        with patch.dict("os.environ", {}, clear=True), tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text('AGENT_VERSION=" 1.2.3 "\n')
            self.assertEqual(Settings(_env_file=path).expected_agent_version, "1.2.3")

    def test_empty_agent_version_is_rejected(self):
        with self.assertRaises(ValidationError):
            Settings(_env_file=None, AGENT_VERSION="   ")

    def test_example_covers_all_settings_using_public_env_names(self):
        values = dotenv_values(ROOT / "aitogy.click/.env.example")
        names = {field.validation_alias or name.upper() for name, field in Settings.model_fields.items()}
        self.assertFalse(names - values.keys())
        self.assertEqual(values["AGENT_VERSION"], "1.2.0")
        self.assertNotIn("EXPECTED_AGENT_VERSION", values)


if __name__ == "__main__":
    unittest.main()
