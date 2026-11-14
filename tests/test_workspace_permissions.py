import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from backend.control_plane.workspace_routes import require_shell_access, build_workspace_router, _unprovisioned_connection


class WorkspaceConnectionTests(unittest.TestCase):
    def test_unprovisioned_connection_preserves_transport_priority(self):
        for mqtt, websocket, expected in [
            (True, True, ('unprovisioned', 'mqtt')),
            (True, False, ('unprovisioned', 'mqtt')),
            (False, True, ('unprovisioned', 'websocket')),
            (False, False, ('offline', 'none')),
        ]:
            with self.subTest(mqtt=mqtt, websocket=websocket):
                self.assertEqual(expected, _unprovisioned_connection(SimpleNamespace(mqtt_connected=mqtt, websocket_connected=websocket)))


class WorkspacePermissionTests(unittest.IsolatedAsyncioTestCase):
    async def test_members_need_explicit_shell_permission_and_viewers_cannot_open(self):
        for role, allowed, expected in [('member', False, False), ('member', True, True), ('viewer', True, False), ('admin', False, True)]:
            with self.subTest(role=role, allowed=allowed):
                session = Mock()
                group = SimpleNamespace(network_id='network')
                network = SimpleNamespace(id='network', owner_id='owner')
                session.get = AsyncMock(side_effect=[group, network, group])
                session.scalar = AsyncMock(return_value=SimpleNamespace(role=role, sudo_allowed=allowed))
                action = require_shell_access(session, SimpleNamespace(group_id='group'), SimpleNamespace(id='member', role='member'), True)
                if expected:
                    await action
                else:
                    with self.assertRaises(HTTPException) as error:
                        await action
                    self.assertEqual(error.exception.status_code, 403)

    async def test_global_admin_and_project_owner_keep_shell_access(self):
        session = Mock()
        await require_shell_access(session, SimpleNamespace(group_id=None), SimpleNamespace(id='admin', role='admin'), True)
        session.get.assert_not_called()
        session.get = AsyncMock(side_effect=[SimpleNamespace(network_id='network'), SimpleNamespace(id='network', owner_id='owner')])
        await require_shell_access(session, SimpleNamespace(group_id='group'), SimpleNamespace(id='owner', role='member'), True)

    async def test_membership_changes_revoke_sessions_without_revoking_agent(self):
        for endpoint_name in ['update_member', 'update_member_sudo', 'remove_member']:
            with self.subTest(endpoint=endpoint_name):
                session = MagicMock()
                group = SimpleNamespace(network_id='network')
                network = SimpleNamespace(id='network', owner_id='owner')
                session.get = AsyncMock(return_value=network)
                member = SimpleNamespace(role='admin', sudo_allowed=True)
                session.scalar = AsyncMock(return_value=member)
                session.scalars = AsyncMock(side_effect=[SimpleNamespace(all=lambda: ['group']), SimpleNamespace(all=lambda: [SimpleNamespace(id='pi')])])
                session.commit = AsyncMock()
                session.delete = AsyncMock()
                context = MagicMock()
                context.__aenter__ = AsyncMock(return_value=session)
                context.__aexit__ = AsyncMock(return_value=False)
                database = Mock()
                database.sessions.return_value = context
                revoke = AsyncMock()
                router = build_workspace_router(database, lambda: None, Mock(), True, revoke_device_sessions=revoke)
                endpoint = next(route.endpoint for route in router.routes if route.endpoint.__name__ == endpoint_name)
                user = SimpleNamespace(id='owner', role='owner')
                if endpoint_name == 'remove_member':
                    await endpoint('network', 'member', user)
                else:
                    await endpoint('network', 'member', SimpleNamespace(role='member', allowed=False), user)
                self.assertEqual(revoke.await_count, 1)
                self.assertFalse(revoke.await_args.kwargs['revoke_agent'])

    async def test_list_members_includes_display_name_and_roles(self):
        session = MagicMock()
        network = SimpleNamespace(id='network', owner_id='owner')
        owner_user = SimpleNamespace(id='owner', username='owner_u', email='owner@example.com', display_name='The Owner')
        member_record = SimpleNamespace(user_id='member1', role='member', sudo_allowed=True)
        member_user = SimpleNamespace(id='member1', username='mem_u', email='mem@example.com', display_name='Member Person')

        session.get = AsyncMock(return_value=network)
        session.scalar = AsyncMock(return_value=SimpleNamespace(role='viewer'))
        session.scalars = AsyncMock(side_effect=[
            SimpleNamespace(all=lambda: [member_record]),
            SimpleNamespace(all=lambda: [owner_user, member_user]),
        ])
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=session)
        context.__aexit__ = AsyncMock(return_value=False)
        database = Mock()
        database.sessions.return_value = context

        router = build_workspace_router(database, lambda: None, Mock(), False)
        endpoint = next(route.endpoint for route in router.routes if route.endpoint.__name__ == 'list_members')
        result = await endpoint('network', SimpleNamespace(id='owner', role='owner'))
        self.assertEqual(result['members'], [
            {'user_id': 'owner', 'username': 'owner_u', 'email': 'owner@example.com', 'display_name': 'The Owner', 'role': 'owner'},
            {'user_id': 'member1', 'username': 'mem_u', 'email': 'mem@example.com', 'display_name': 'Member Person', 'role': 'member', 'sudo_allowed': True, 'can_manage_fixed_bases': True, 'can_manage_mobile_bases': True},
        ])


if __name__ == '__main__':
    unittest.main()
