import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from backend.control_plane.config import Settings
from backend.control_plane.main import create_app


class ApiErrorResponseTests(unittest.TestCase):
    def test_openapi_documents_common_device_and_workspace_errors(self):
        settings = Settings(_env_file=None, database_url='postgresql+asyncpg://postgres:test@127.0.0.1/test', auth_enabled=False)
        paths = create_app(settings).openapi()['paths']
        for path, method, expected in [
            ('/api/devices/{device_id}/provision', 'post', {'404', '409', '503'}),
            ('/api/devices/{device_id}/rename', 'post', {'404', '409'}),
            ('/api/devices/{device_id}/health', 'get', {'404'}),
            ('/api/devices/{device_id}', 'get', {'401', '403', '404'}),
            ('/api/devices/{device_id}/name', 'put', {'401', '403', '404', '503'}),
            ('/api/devices/{device_id}/rename', 'post', {'401', '403', '404', '503'}),
            ('/api/audit-events', 'get', {'401', '403'}),
            ('/api/networks/{network_id}/members/{target_user_id}', 'delete', {'400', '403', '404'}),
            ('/api/devices/register', 'post', {'404', '409', '410'}),
            ('/api/networks', 'post', {'400'}),
            ('/api/networks/{network_id}/groups', 'post', {'400', '401', '403', '404'}),
            ('/api/networks/{network_id}/invitations', 'get', {'401', '403', '404'}),
            ('/api/invitations/{invitation_id}/accept', 'post', {'401', '404', '410'}),
        ]:
            self.assertLessEqual(expected, paths[path][method]['responses'].keys(), path)
        response = paths['/api/commands/{command_id}']['get']['responses']['200']
        self.assertEqual('#/components/schemas/CommandOut', response['content']['application/json']['schema']['$ref'])
