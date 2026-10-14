import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / "agent/agent.py"
PROBE = """
import json, runpy, sys
module = runpy.run_path(sys.argv[1], run_name='agent_config_test')
agent_class = module['Agent']
agent_class._inventory.__globals__['_hardware_inventory'] = lambda device_id: {}
agent = agent_class.__new__(agent_class)
agent.device_token = ''
agent.device_id = 'test-edge'
agent.device_name = 'Test edge'
agent.provisioned = False
agent._system_health = lambda: {}
print(json.dumps({'version': module['AGENT_VERSION'], 'reported': agent._inventory()['agent_version']}))
"""


class AgentEnvironmentTests(unittest.TestCase):
    def probe(self, directory, version=None, script=AGENT):
        environment = dict(os.environ)
        environment.pop("AGENT_VERSION", None)
        environment.pop("PYTHON_DOTENV_DISABLED", None)
        if version is not None:
            environment["AGENT_VERSION"] = version
        return subprocess.run(
            [sys.executable, "-c", PROBE, str(script)], cwd=directory,
            env=environment, capture_output=True, text=True, timeout=15,
        )

    def test_agent_loads_its_own_env_independently_of_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".env").write_text("AGENT_VERSION=9.9.9\n")
            result = self.probe(directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"version": "1.2.0", "reported": "1.2.0"})

    def test_exported_version_overrides_file_and_reaches_inventory(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.probe(directory, version=" 1.2.3 ")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"version": "1.2.3", "reported": "1.2.3"})

    def test_blank_version_fails_instead_of_reporting_an_empty_version(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.probe(directory, version="   ")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AGENT_VERSION must not be empty", result.stderr)

    def test_single_file_install_without_env_uses_release_default(self):
        with tempfile.TemporaryDirectory() as directory:
            script = Path(directory, "agent.py")
            shutil.copy2(AGENT, script)
            result = self.probe(directory, script=script)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"version": "1.2.0", "reported": "1.2.0"})


if __name__ == "__main__":
    unittest.main()
