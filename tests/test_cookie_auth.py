import sys
from pathlib import Path
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from types import SimpleNamespace
from fastapi import HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from backend.control_plane.config import Settings
from backend.control_plane.main import create_app
from backend.control_plane.schemas import LoginRequest


class TestCookieAuth(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.user = SimpleNamespace(id='u1', username='admin', email='admin@example.com', role='owner')
        self.settings = Settings(_env_file=None, auth_enabled=True)
        self.database = MagicMock()
        self.session = AsyncMock()
        self.database.sessions.return_value.__aenter__.return_value = self.session
        with patch('backend.control_plane.main.Database', return_value=self.database), \
             patch('backend.control_plane.main.MqttControl'):
            self.app = create_app(self.settings)
        self.routes = {route.name: route for route in self.app.routes if hasattr(route, 'endpoint')}

    async def test_login_sets_httponly_session_cookie(self):
        login = self.routes['login'].endpoint
        request = LoginRequest(username='admin', password='password123', remember=True)
        response = Response()
        with patch('backend.control_plane.main.authenticate', new=AsyncMock(return_value=self.user)), \
             patch('backend.control_plane.main.create_access_token', return_value='test-token'):
            result = await login(request, response)

        self.assertEqual(result['user']['id'], 'u1')
        cookie_header = response.headers.get('set-cookie', '')
        self.assertIn('session=test-token', cookie_header)
        self.assertIn('httponly', cookie_header.lower())
        self.assertIn('samesite=lax', cookie_header.lower())
        self.assertIn(f'max-age={self.settings.jwt_expire_minutes * 60}', cookie_header.lower())

    async def test_login_session_only_cookie_without_remember(self):
        login = self.routes['login'].endpoint
        request = LoginRequest(username='admin', password='password123', remember=False)
        response = Response()
        with patch('backend.control_plane.main.authenticate', new=AsyncMock(return_value=self.user)), \
             patch('backend.control_plane.main.create_access_token', return_value='test-token'):
            result = await login(request, response)

        cookie_header = response.headers.get('set-cookie', '')
        self.assertIn('session=test-token', cookie_header)
        self.assertNotIn('max-age', cookie_header.lower())

    async def test_logout_clears_cookie(self):
        logout = self.routes['logout'].endpoint
        response = Response()
        result = await logout(response)
        self.assertTrue(result['ok'])
        cookie_header = response.headers.get('set-cookie', '')
        self.assertIn('session=""', cookie_header) or self.assertIn('max-age=0', cookie_header.lower())

    async def test_me_with_cookie_authenticates(self):
        current_user = self.routes['me'].dependant.dependencies[0].call
        request = Request({
            'type': 'http',
            'method': 'GET',
            'path': '/api/auth/me',
            'headers': [(b'cookie', b'session=valid-token')],
        })
        with patch('backend.control_plane.main.decode_access_token', return_value={'sub': 'u1'}):
            self.session.get.return_value = self.user
            authenticated = await current_user(credentials=None, request=request)
            self.assertIs(authenticated, self.user)


if __name__ == '__main__':
    unittest.main()
