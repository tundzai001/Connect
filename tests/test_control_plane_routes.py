"""Exercise registered API routes without requiring a running broker or database."""
import sys
from datetime import datetime, timedelta, timezone
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException, Request, Response

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from backend.control_plane.config import Settings
from backend.control_plane.main import create_app
from backend.control_plane.rover_urls import validate_rover_websocket_base_url
from backend.control_plane.schemas import BulkTagsRequest, LoginRequest, TagsRequest


class RouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.session = MagicMock()
        self.session.get = AsyncMock(return_value=None)
        self.session.scalar = AsyncMock(return_value=0)
        self.session.scalars = AsyncMock(return_value=SimpleNamespace(all=lambda: []))
        self.session.commit = AsyncMock()
        context = MagicMock()
        context.__aenter__ = AsyncMock(return_value=self.session)
        context.__aexit__ = AsyncMock(return_value=False)
        self.database = MagicMock()
        self.database.sessions.return_value = context
        self.database.ping = AsyncMock(return_value=True)
        self.mqtt = SimpleNamespace(connected=False)
        settings = Settings(_env_file=None, auth_enabled=False)
        with patch('backend.control_plane.main.Database', return_value=self.database), \
             patch('backend.control_plane.main.MqttControl', return_value=self.mqtt) as mqtt_factory:
            self.app = create_app(settings)
        self.mqtt_state = mqtt_factory.call_args.args[2]
        self.routes = {route.name: route.endpoint for route in self.app.routes if hasattr(route, 'endpoint')}

    def device(self, **changes):
        values = dict(id='pi', name='Office', status='online', platform='linux', agent_version='V3.0.2',
                      device_type='fixed_base', network_id=None,
                      tags={'room': 'office'}, inventory={'system_info': {'cpu': 'x'}}, group_id=None,
                      inventory_updated_at=None, last_seen_at=None, provisioned=True, mqtt_connected=False)
        values.update(changes)
        return SimpleNamespace(**values)

    async def test_login_removes_credentials_and_rejects_external_redirects(self):
        route = self.routes['login_page']
        def request(query):
            return Request({'type': 'http', 'method': 'GET', 'path': '/login', 'query_string': query.encode(), 'headers': []})
        safe = await route(request('password=secret&next=%2Fdevices'))
        self.assertEqual((safe.status_code, safe.headers['location']), (303, '/login?next=%2Fdevices'))
        unsafe = await route(request('token=secret&next=%2F%2Fevil.example'))
        self.assertEqual(unsafe.headers['location'], '/login')
        page = await route(request('next=%2Fdevices'))
        self.assertTrue(str(page.path).endswith('/login.html'))
        self.assertEqual(page.headers['cache-control'], 'no-store')

    async def test_health_and_auth_disabled(self):
        self.assertEqual((await self.routes['live']())['status'], 'ok')
        self.assertEqual(await self.routes['auth_config'](), {'enabled': False})
        self.assertEqual(await self.routes['login'](LoginRequest(username='user', password='password')), {'enabled': False, 'access_token': None})
        self.assertEqual(await self.routes['me'](None), {'enabled': False, 'user': None})
        response = Response()
        result = await self.routes['ready'](response)
        self.assertEqual((result['status'], result['database']), ('ok', 'ok'))
        self.database.ping.return_value = False
        response = Response()
        result = await self.routes['ready'](response)
        self.assertEqual((response.status_code, result['database'], result['agents']), (503, 'unavailable', 0))

    async def test_device_inventory_health_tags_and_missing_device(self):
        item = self.device()
        self.session.get.return_value = item
        inventory = await self.routes['get_inventory']('pi', None)
        self.assertEqual(inventory['inventory']['system_info']['cpu'], 'x')
        health = await self.routes['get_device_health']('pi', None)
        self.assertTrue(health['online'])
        self.assertEqual(health['system_info'], {'cpu': 'x'})
        item.inventory = {'system_info': 'invalid'}
        self.assertEqual((await self.routes['get_device_health']('pi', None))['system_info'], {})
        self.assertEqual((await self.routes['get_tags']('pi', None))['tags'], {'room': 'office'})
        self.session.get.return_value = None
        for name in ('get_device', 'get_inventory', 'get_device_health', 'get_tags'):
            with self.subTest(route=name), self.assertRaises(HTTPException) as error:
                await self.routes[name]('missing', None)
            self.assertEqual(error.exception.status_code, 404)

    async def test_replace_and_bulk_tags_record_only_changes(self):
        item = self.device()
        self.session.get.return_value = item
        same = await self.routes['replace_tags']('pi', TagsRequest(tags={'room': 'office'}), None)
        self.assertFalse(same['changed'])
        self.session.commit.assert_not_awaited()
        changed = await self.routes['replace_tags']('pi', TagsRequest(tags={'Rack': '  A1  '}), None)
        self.assertEqual(changed['tags'], {'rack': 'A1'})
        self.session.commit.assert_awaited_once()
        self.session.scalars.return_value = SimpleNamespace(all=lambda: [item])
        result = await self.routes['bulk_tags'](BulkTagsRequest(device_ids=['pi'], add={'site': 'north'}, remove=['rack']), None)
        self.assertEqual(result['changed_count'], 1)
        self.assertEqual(item.tags, {'site': 'north'})
        with self.assertRaises(HTTPException) as error:
            await self.routes['bulk_tags'](BulkTagsRequest(device_ids=['pi', 'missing']), None)
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException) as error:
            await self.routes['replace_tags']('pi', TagsRequest(tags={'aitogy.secret': 'x'}), None)
        self.assertEqual(error.exception.status_code, 400)

    async def test_websockets_reject_invalid_grants_before_accept(self):
        websocket = SimpleNamespace(query_params={}, close=AsyncMock(), accept=AsyncMock())
        await self.routes['agent_socket'](websocket, 'missing')
        websocket.close.assert_awaited_once_with(code=1008, reason='invalid agent token')
        websocket.accept.assert_not_awaited()
        websocket.close.reset_mock()
        await self.routes['browser_socket'](websocket, 'missing')
        websocket.close.assert_awaited_once_with(code=1008, reason='valid session grant required')
        websocket.accept.assert_not_awaited()

    async def test_browser_rejects_grant_for_other_user(self):
        self.session.get.return_value = self.device()
        self.session.scalar.return_value = SimpleNamespace(user_id='other')
        websocket = SimpleNamespace(query_params={'session_id': 's', 'session_token': 'secret'}, close=AsyncMock(), accept=AsyncMock())
        await self.routes['browser_socket'](websocket, 'pi')
        websocket.close.assert_awaited_once_with(code=1008, reason='valid session grant required')
        websocket.accept.assert_not_awaited()

    async def test_device_list_filters_and_rejects_invalid_status(self):
        devices = [self.device(), self.device(id='pi-2', status='offline', tags={'room': 'lab'})]
        route = self.routes['list_devices']
        def rows():
            self.session.scalars.side_effect = [SimpleNamespace(all=lambda: []), SimpleNamespace(all=lambda: devices)]
        with patch('backend.control_plane.main._device_payload', side_effect=lambda device, version: {'id': device.id}):
            rows()
            result = await route(None, 'online', None, None, None, None)
            self.assertEqual(result['devices'], [{'id': 'pi'}])
            self.assertEqual((result['total_count'], result['online_count']), (1, 1))
            rows()
            result = await route(None, None, 'room=lab', None, None, None)
            self.assertEqual(result['devices'], [{'id': 'pi-2'}])
            rows()
            with self.assertRaises(HTTPException) as error:
                await route(None, 'broken', None, None, None, None)
            self.assertEqual(error.exception.status_code, 400)

    async def test_public_summary_and_audit_csv(self):
        devices = [self.device(), self.device(status='offline'), self.device(status='unprovisioned')]
        self.session.scalars.side_effect = [SimpleNamespace(all=lambda: []), SimpleNamespace(all=lambda: devices)]
        summary = await self.routes['public_dashboard_summary']()
        self.assertEqual(summary['devices'], {'total': 3, 'online': 1, 'offline': 1, 'stale': 1})
        event = SimpleNamespace(id=1, action='test', actor_id='u', actor_email='user', device_id='pi',
                                details={'name': 'Café'}, created_at=None)
        self.session.scalars.side_effect = None
        self.session.scalars.return_value = SimpleNamespace(all=lambda: [event])
        listed = await self.routes['list_audit_events']('pi', 'test', 1000, None)
        self.assertEqual(listed['events'][0]['metadata'], {'name': 'Café'})
        response = await self.routes['export_audit_events']('pi', 'test', None)
        body = b''.join([chunk.encode() if isinstance(chunk, str) else chunk async for chunk in response.body_iterator])
        self.assertIn('Café'.encode(), body)
        self.assertEqual(response.headers['content-disposition'], 'attachment; filename=aitogy-audit.csv')

    async def test_valid_browser_grant_revocation_closes_session(self):
        now = datetime.now(timezone.utc)
        device = self.device()
        grant = SimpleNamespace(id='s', device_id='pi', user_id=None, revoked_at=None,
                                expires_at=now - timedelta(seconds=1))
        self.session.get.side_effect = [device, grant, grant]
        self.session.scalar.return_value = grant
        websocket = MagicMock(query_params={'session_id': 's', 'session_token': 'secret'},
                              close=AsyncMock(), accept=AsyncMock(), send_json=AsyncMock())
        await self.routes['browser_socket'](websocket, 'pi')
        websocket.accept.assert_awaited_once()
        websocket.send_json.assert_awaited_once_with({'type': 'session_revoked', 'reason': 'session expired or revoked'})
        websocket.close.assert_awaited_once_with(code=1008, reason='session expired or revoked')
        self.assertIsNotNone(grant.revoked_at)
        self.session.commit.assert_awaited_once()

    async def test_pairing_target_validates_replays_and_conflicts(self):
        from backend.control_plane.workspace_routes import _hash_token, _pairing_target

        now = datetime.now(timezone.utc)
        request = SimpleNamespace(device_id='pi', name='Office')
        record = SimpleNamespace(expires_at=now + timedelta(minutes=1), used_at=None,
                                 device_id=None, group_id='group')
        device = self.device(group_id='group', device_token_hash=_hash_token('token'))
        self.session.get.return_value = device
        self.session.scalar.side_effect = [None]
        with self.assertRaises(HTTPException) as missing:
            await _pairing_target(self.session, request, 'hash', 'token')
        self.assertEqual(missing.exception.status_code, 404)
        record.expires_at = now - timedelta(seconds=1)
        self.session.scalar.side_effect = [record]
        with self.assertRaises(HTTPException) as expired:
            await _pairing_target(self.session, request, 'hash', 'token')
        self.assertEqual(expired.exception.status_code, 410)
        record.expires_at = now + timedelta(minutes=1)
        record.used_at, record.device_id = now, 'pi'
        self.session.scalar.side_effect = [record]
        self.assertEqual(await _pairing_target(self.session, request, 'hash', 'token'), (record, device, True))
        device.device_token_hash = _hash_token('different')
        self.session.scalar.side_effect = [record]
        with self.assertRaises(HTTPException) as superseded:
            await _pairing_target(self.session, request, 'hash', 'token')
        self.assertEqual(superseded.exception.status_code, 409)
        record.used_at = None
        self.session.scalar.side_effect = [record, 'active-command']
        with self.assertRaises(HTTPException) as active:
            await _pairing_target(self.session, request, 'hash', 'token')
        self.assertEqual(active.exception.status_code, 409)
        device.group_id = 'other'
        self.session.scalar.side_effect = [record, None]
        with self.assertRaises(HTTPException) as group:
            await _pairing_target(self.session, request, 'hash', 'token')
        self.assertEqual(group.exception.status_code, 409)
        device.group_id = None
        self.session.scalar.side_effect = [record, None]
        self.assertEqual(await _pairing_target(self.session, request, 'hash', 'token'), (record, device, False))

    async def test_browser_signaling_and_shell_reject_unavailable_agent(self):
        from backend.control_plane.entities import Device, RemoteSession
        from fastapi import WebSocketDisconnect

        device = self.device()
        grant = SimpleNamespace(id='s', device_id='pi', user_id=None, revoked_at=None,
                                expires_at=datetime.now(timezone.utc) + timedelta(minutes=1))
        async def lookup(model, key, **kwargs):
            return device if model is Device else grant if model is RemoteSession else None
        self.session.get.side_effect = lookup
        self.session.scalar.return_value = grant
        messages = [
            {'type': 'offer', 'session_id': 'wrong'},
            {'type': 'offer', 'session_id': 's', 'sdp': 'offer'},
            {'type': 'shell_input', 'session_id': 'wrong'},
            {'type': 'shell_open', 'session_id': 's'},
            {'type': 'unknown'},
            WebSocketDisconnect(),
        ]
        websocket = MagicMock(query_params={'session_id': 's', 'session_token': 'secret'},
                              close=AsyncMock(), accept=AsyncMock(), send_json=AsyncMock(),
                              receive_json=AsyncMock(side_effect=messages))
        await self.routes['browser_socket'](websocket, 'pi')
        self.assertEqual([call.args[0] for call in websocket.send_json.await_args_list], [
            {'type': 'error', 'detail': 'invalid session id'},
            {'type': 'error', 'detail': 'agent signaling unavailable'},
            {'type': 'tunnel_error', 'detail': 'invalid shell session'},
            {'type': 'tunnel_error', 'detail': 'agent tunnel unavailable'},
            {'type': 'error', 'detail': 'unsupported websocket message'},
        ])
        self.assertIsNotNone(grant.revoked_at)
        self.session.commit.assert_awaited_once()

    async def test_authenticated_agent_disconnect_updates_presence(self):
        from backend.control_plane.main import _hash_device_token
        from fastapi import WebSocketDisconnect

        device = self.device(device_token_hash=_hash_device_token('secret'), websocket_connected=False,
                             transport='none', hostname='pi')
        self.session.get.return_value = device
        websocket = MagicMock(query_params={'token': 'secret'}, close=AsyncMock(), accept=AsyncMock(),
                              send_json=AsyncMock(), receive_json=AsyncMock(side_effect=[
                                  {'type': 'hello', 'payload': {'name': 'Renamed'}}, WebSocketDisconnect(),
                              ]))
        await self.routes['agent_socket'](websocket, 'pi')
        websocket.accept.assert_awaited_once()
        websocket.send_json.assert_awaited_once_with({'type': 'hello_ack', 'device_id': 'pi'})
        self.assertEqual((device.name, device.status, device.transport, device.websocket_connected),
                         ('Renamed', 'offline', 'none', False))
        self.assertEqual(self.session.commit.await_count, 3)

    async def test_network_device_ids_include_direct_project_devices(self):
        from backend.control_plane.workspace_routes import _network_device_ids

        self.session.scalars.side_effect = [SimpleNamespace(all=lambda: []),
                                            SimpleNamespace(all=lambda: [self.device(network_id='network')])]
        self.assertEqual(await _network_device_ids(self.session, 'network'), ['pi'])
        self.assertEqual(self.session.scalars.await_count, 2)
        self.session.scalars.reset_mock()
        self.session.scalars.side_effect = [SimpleNamespace(all=lambda: ['g1']),
                                            SimpleNamespace(all=lambda: [self.device(), self.device(id='pi-2')])]
        self.assertEqual(await _network_device_ids(self.session, 'network'), ['pi', 'pi-2'])
        self.assertEqual(self.session.scalars.await_count, 2)

    async def test_invitation_response_checks_identity_expiry_and_membership(self):
        from backend.control_plane.workspace_routes import _respond_invitation
        audit = MagicMock()
        user = SimpleNamespace(id='user', email='user@example.com')
        invitation = SimpleNamespace(id='invite', email=user.email, status='pending',
                                     expires_at=datetime.now(timezone.utc) + timedelta(minutes=1),
                                     network_id='network', role='member')
        self.session.get.return_value = invitation
        with self.assertRaises(HTTPException) as unauthenticated:
            await _respond_invitation(self.database, audit, True, 'invite', True, None)
        self.assertEqual(unauthenticated.exception.status_code, 401)
        with self.assertRaises(HTTPException) as wrong_user:
            await _respond_invitation(self.database, audit, True, 'invite', True,
                                      SimpleNamespace(id='other', email='other@example.com'))
        self.assertEqual(wrong_user.exception.status_code, 404)
        invitation.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        with self.assertRaises(HTTPException) as expired:
            await _respond_invitation(self.database, audit, True, 'invite', True, user)
        self.assertEqual((expired.exception.status_code, invitation.status), (410, 'expired'))
        invitation.status = 'pending'
        invitation.expires_at = datetime.now(timezone.utc) + timedelta(minutes=1)
        membership = SimpleNamespace(role='viewer')
        self.session.scalar.return_value = membership
        result = await _respond_invitation(self.database, audit, True, 'invite', True, user)
        self.assertEqual((result['status'], membership.role), ('accepted', 'member'))
        invitation.status = 'pending'
        result = await _respond_invitation(self.database, audit, True, 'invite', False, user)
        self.assertEqual(result['status'], 'declined')
        self.assertEqual(audit.call_count, 2)

    def test_device_move_requires_admin_across_networks(self):
        from backend.control_plane.workspace_routes import _require_device_move_permission

        _require_device_move_permission('source', 'source', 'member', 'member')
        _require_device_move_permission('source', 'target', 'admin', 'admin')
        for source, source_role, target_role in [(None, 'owner', 'member'),
                                                  ('source', 'member', 'admin'),
                                                  ('source', 'admin', 'member')]:
            with self.subTest(source=source, source_role=source_role, target_role=target_role):
                with self.assertRaises(HTTPException) as error:
                    _require_device_move_permission(source, 'target', source_role, target_role)
                self.assertEqual(error.exception.status_code, 403)

    async def test_page_routes_serve_built_frontend_files(self):
        self.assertTrue(str((await self.routes['landing_page']()).path).endswith('/index.html'))
        self.assertTrue(str((await self.routes['dashboard_page']()).path).endswith('/app.html'))
        self.assertTrue(str((await self.routes['shell_page']()).path).endswith('/shell.html'))
        self.assertTrue(str((await self.routes['about_page']()).path).endswith(('/about.html', '/index.html')))

    async def test_authenticated_login_and_bearer_validation(self):
        from fastapi.security import HTTPAuthorizationCredentials
        user = SimpleNamespace(id='u1', username='user', email='user@example.com', role='member')
        with patch('backend.control_plane.main.Database', return_value=self.database), \
             patch('backend.control_plane.main.MqttControl', return_value=self.mqtt):
            app = create_app(Settings(_env_file=None, auth_enabled=True))
        routes = {route.name: route for route in app.routes if hasattr(route, 'endpoint')}
        login = routes['login'].endpoint
        request = LoginRequest(username='user', password='password')
        with patch('backend.control_plane.main.authenticate', new=AsyncMock(return_value=None)):
            with self.assertRaises(HTTPException) as invalid:
                await login(request)
            self.assertEqual(invalid.exception.status_code, 401)
        with patch('backend.control_plane.main.authenticate', new=AsyncMock(return_value=user)), \
             patch('backend.control_plane.main.create_access_token', return_value='signed'):
            result = await login(request)
            self.assertEqual((result['access_token'], result['user']['id']), ('signed', 'u1'))
        current_user = routes['me'].dependant.dependencies[0].call
        with self.assertRaises(HTTPException) as missing:
            await current_user(None)
        self.assertEqual(missing.exception.status_code, 401)
        credential = HTTPAuthorizationCredentials(scheme='Bearer', credentials='token')
        with patch('backend.control_plane.main.decode_access_token', side_effect=ValueError('invalid')):
            with self.assertRaises(HTTPException) as bad:
                await current_user(credential)
            self.assertEqual(bad.exception.status_code, 401)
        with patch('backend.control_plane.main.decode_access_token', return_value={'sub': 'u1'}):
            self.session.get.return_value = None
            with self.assertRaises(HTTPException) as unknown:
                await current_user(credential)
            self.assertEqual(unknown.exception.status_code, 401)
            self.session.get.return_value = user
            self.assertIs(await current_user(credential), user)
            self.assertEqual((await routes['me'].endpoint(user))['user']['id'], 'u1')

    async def test_transfer_retains_previous_owner_as_admin(self):
        from backend.control_plane.workspace_routes import _retain_previous_owner_membership

        network = SimpleNamespace(id='network')
        await _retain_previous_owner_membership(self.session, network, None)
        self.session.scalar.assert_not_awaited()
        member = SimpleNamespace(role='viewer')
        self.session.scalar.return_value = member
        await _retain_previous_owner_membership(self.session, network, 'old-owner')
        self.assertEqual(member.role, 'admin')
        self.session.scalar.return_value = None
        await _retain_previous_owner_membership(self.session, network, 'old-owner')
        added = self.session.add.call_args.args[0]
        self.assertEqual((added.network_id, added.user_id, added.role), ('network', 'old-owner', 'admin'))

    async def test_device_details_and_agent_list(self):
        item = self.device()
        self.session.get.return_value = item
        with patch('backend.control_plane.main._device_payload', side_effect=lambda device, version: {'id': device.id}):
            details = await self.routes['get_device']('pi', None)
            self.assertEqual(details['device'], {'id': 'pi', 'group': None, 'network_id': None})
            group = SimpleNamespace(id='group', name='Lab', network_id='network')
            item.group_id = group.id
            self.session.get.side_effect = [item, group]
            details = await self.routes['get_device']('pi', None)
            self.assertEqual(details['device']['group'], {'id': 'group', 'name': 'Lab', 'network_id': 'network'})
            self.session.scalars.side_effect = [SimpleNamespace(all=lambda: []), SimpleNamespace(all=lambda: [item])]
            self.assertEqual((await self.routes['list_agents'](None))['agents'], [{'id': 'pi'}])

    async def test_session_grant_requires_online_device(self):
        route = self.routes['session_config']
        self.session.get.return_value = None
        with self.assertRaises(HTTPException) as missing:
            await route('pi', None)
        self.assertEqual(missing.exception.status_code, 404)
        self.session.get.return_value = self.device(status='offline')
        with self.assertRaises(HTTPException) as offline:
            await route('pi', None)
        self.assertEqual(offline.exception.status_code, 503)
        self.session.get.return_value = self.device()
        result = await route('pi', None)
        grant = self.session.add.call_args.args[0]
        self.assertEqual((result['device_id'], result['mode']), ('pi', 'webrtc'))
        self.assertEqual(grant.device_id, 'pi')
        self.assertTrue(result['session_token'])
        self.assertTrue(result['ice_servers'])
        self.session.commit.assert_awaited_once()

    async def test_system_status_reports_transport_and_agent_count(self):
        self.session.scalar.return_value = 2
        status = await self.routes['system_status'](None)
        self.assertEqual((status['control_plane'], status['agents']), ('websocket-fallback', 2))
        self.mqtt.connected = True
        status = await self.routes['system_status'](None)
        self.assertEqual(status['control_plane'], 'mqtt')

    async def test_command_status_and_sensitive_operation_guard(self):
        from backend.control_plane.schemas import CommandRequest
        route = self.routes['send_command']
        with self.assertRaises(HTTPException) as forbidden:
            await route('pi', CommandRequest(type='device.provision'), None)
        self.assertEqual(forbidden.exception.status_code, 400)
        command = SimpleNamespace(id='cmd', device_id='pi', transport='mqtt', status='sent',
                                  expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
        self.session.get.side_effect = [command, self.device()]
        result = await self.routes['command_status']('cmd', None)
        self.assertEqual(result.status, 'expired')
        self.assertEqual(command.status, 'sent')
        self.session.get.side_effect = [None]
        with self.assertRaises(HTTPException) as missing:
            await self.routes['command_status']('missing', None)
        self.assertEqual(missing.exception.status_code, 404)

    async def test_provision_and_rename_reject_invalid_device_state(self):
        from backend.control_plane.schemas import ProvisionRequest
        request = ProvisionRequest(name='Office')
        self.session.get.return_value = None
        with self.assertRaises(HTTPException) as missing:
            await self.routes['provision_device']('pi', request, None)
        self.assertEqual(missing.exception.status_code, 404)
        self.session.get.return_value = self.device(provisioned=True)
        self.session.scalar.return_value = None
        with self.assertRaises(HTTPException) as already:
            await self.routes['provision_device']('pi', request, None)
        self.assertEqual(already.exception.status_code, 409)
        self.session.get.return_value = self.device(provisioned=False, websocket_connected=False)
        with self.assertRaises(HTTPException) as offline:
            await self.routes['provision_device']('pi', request, None)
        self.assertEqual(offline.exception.status_code, 503)
        with self.assertRaises(HTTPException) as rename:
            await self.routes['rename_device']('pi', request, None)
        self.assertEqual(rename.exception.status_code, 409)

    async def test_pi_setup_dispatches_credentials_and_saves_monitoring_placement(self):
        from fastapi import FastAPI
        from backend.control_plane.command_routes import _register_device_activation_routes
        from backend.control_plane.entities import Device, Network
        from backend.control_plane.schemas import ProvisionRequest

        pi = Device(id='pi', name='Office', platform='linux', provisioned=False, mqtt_connected=True)
        self.session.get.side_effect = [pi, Network(id='project', name='Mông Dương')]
        self.session.scalar.return_value = None
        send = AsyncMock(return_value={'command_id': 'sent'})
        app = FastAPI()
        _register_device_activation_routes(app, self.database, Settings(_env_file=None, auth_enabled=False),
                                           lambda: None, MagicMock(), send)
        route = next(route.endpoint for route in app.routes if route.name == 'provision_device')
        result = await route('pi', ProvisionRequest(
            name='Office', device_type='environment_monitoring', network_id='project',
        ), None)
        command = self.session.add.call_args.args[0]
        self.assertEqual((pi.device_type, pi.network_id, pi.group_id), ('environment_monitoring', 'project', None))
        self.assertEqual(command.command_type, 'device.provision')
        self.assertGreaterEqual(len(command.payload['device_token']), 32)
        self.assertNotIn('device_token', result)
        send.assert_awaited_once_with(command.id)

    def test_activation_retries_preserve_current_request(self):
        from backend.control_plane.main import _validate_activation_request
        device = self.device(provisioned=False)
        command = SimpleNamespace(status='queued', payload={'name': 'Office'})
        _validate_activation_request(command, device, 'Office')
        with self.assertRaises(HTTPException) as changed:
            _validate_activation_request(command, device, 'Other')
        self.assertEqual(changed.exception.status_code, 409)
        command.status = 'completed'
        with self.assertRaises(HTTPException) as stale:
            _validate_activation_request(command, device, 'Office')
        self.assertEqual(stale.exception.status_code, 409)

    def test_rover_websocket_base_url_requires_wss_origin(self):
        self.assertEqual(
            validate_rover_websocket_base_url('wss://connect.aitogy.com:443'),
            'wss://connect.aitogy.com:443',
        )
        for value in ('ws://connect.aitogy.com:443', 'wss://user@host', 'wss://host/path', 'wss://host?token=x'):
            with self.subTest(value=value), self.assertRaises(HTTPException) as invalid:
                validate_rover_websocket_base_url(value)
            self.assertEqual(invalid.exception.status_code, 422)

    async def test_browser_signal_uses_mqtt_and_shell_closes_on_disconnect(self):
        from backend.control_plane.entities import Device, RemoteSession
        from fastapi import WebSocketDisconnect

        device = self.device(mqtt_connected=True)
        grant = SimpleNamespace(id='s', device_id='pi', user_id=None, revoked_at=None,
                                expires_at=datetime.now(timezone.utc) + timedelta(minutes=1))
        async def lookup(model, key, **kwargs):
            return device if model is Device else grant if model is RemoteSession else None
        self.session.get.side_effect = lookup
        self.session.scalar.return_value = grant
        self.mqtt.publish_signal = AsyncMock(return_value=True)
        websocket = MagicMock(query_params={'session_id': 's', 'session_token': 'secret'},
                              close=AsyncMock(), accept=AsyncMock(), send_json=AsyncMock(),
                              receive_json=AsyncMock(side_effect=[
                                  {'type': 'offer', 'session_id': 's', 'sdp': 'hello'},
                                  {'type': 'shell_open', 'session_id': 's'}, WebSocketDisconnect(),
                              ]))
        with patch('backend.control_plane.main.AgentRegistry.send', new=AsyncMock(return_value=True)) as send:
            await self.routes['browser_socket'](websocket, 'pi')
        self.mqtt.publish_signal.assert_awaited_once()
        self.assertEqual([call.args[1]['type'] for call in send.await_args_list], ['tunnel_open', 'tunnel_close'])
        websocket.send_json.assert_not_awaited()
        self.assertIsNotNone(grant.revoked_at)

    async def test_broker_reconnect_resets_presence_without_claiming_agents_connected(self):
        websocket_device = self.device(websocket_connected=True)
        mqtt_only = self.device(id='pi-2', websocket_connected=False)
        unprovisioned = self.device(id='pi-3', provisioned=False, websocket_connected=False)
        self.session.scalars.return_value = SimpleNamespace(all=lambda: [websocket_device, mqtt_only, unprovisioned])
        await self.mqtt_state(True)
        self.assertEqual((websocket_device.status, websocket_device.transport), ('online', 'websocket'))
        self.assertEqual((mqtt_only.status, mqtt_only.transport), ('offline', 'none'))
        self.assertEqual(unprovisioned.status, 'unprovisioned')
        self.assertFalse(websocket_device.mqtt_connected)
        self.session.commit.assert_awaited_once()

    async def test_command_delivery_preserves_id_and_uses_available_transport(self):
        from backend.control_plane.entities import Command, Device
        from backend.control_plane.main import _deliver_command
        now = datetime.now(timezone.utc)
        command = SimpleNamespace(id='cmd', device_id='pi', command_type='ping', payload={},
                                  issued_at=now, expires_at=now + timedelta(minutes=1),
                                  status='queued', transport='none')
        device = self.device(mqtt_connected=True)
        async def lookup(model, key, **kwargs):
            return command if model is Command else device if model is Device else None
        self.session.get.side_effect = lookup
        self.session.execute = AsyncMock()
        mqtt = SimpleNamespace(publish_command=AsyncMock(return_value=True))
        registry = SimpleNamespace(send=AsyncMock(return_value=False))
        with patch('backend.control_plane.main.derive_device_command_key', return_value='key'), \
             patch('backend.control_plane.main.sign_command', return_value='signed'):
            result = await _deliver_command(self.database, Settings(_env_file=None), mqtt, registry, 'cmd')
        self.assertEqual(result['command_id'], 'cmd')
        envelope = mqtt.publish_command.await_args.args[1]
        self.assertEqual((envelope['command_id'], envelope['signature']), ('cmd', 'signed'))
        registry.send.assert_not_awaited()
        self.session.commit.assert_awaited_once()
        command.status = 'completed'
        mqtt.publish_command.reset_mock()
        result = await _deliver_command(self.database, Settings(_env_file=None), mqtt, registry, 'cmd')
        self.assertEqual(result['status'], 'completed')
        mqtt.publish_command.assert_not_awaited()

    def test_production_requires_auth_and_bootstrap_credentials(self):
        from backend.control_plane.main import _validate_production_settings
        settings = Settings(_env_file=None, environment='development', auth_enabled=False)
        _validate_production_settings(settings)
        settings.environment = 'production'
        with self.assertRaisesRegex(RuntimeError, 'AUTH_ENABLED'):
            _validate_production_settings(settings)
        settings.auth_enabled = True
        with self.assertRaisesRegex(RuntimeError, 'JWT_SECRET'):
            _validate_production_settings(settings)
        settings.jwt_secret = 'non-default-secret'
        with self.assertRaisesRegex(RuntimeError, 'BOOTSTRAP_ADMIN_PASSWORD'):
            _validate_production_settings(settings)
        settings.bootstrap_admin_password = 'test-password'
        _validate_production_settings(settings)

    async def test_agent_result_acknowledges_current_rename_without_losing_inventory(self):
        from backend.control_plane.entities import Command, Device
        from backend.control_plane.main import _record_agent_message
        now = datetime.now(timezone.utc)
        command = SimpleNamespace(device_id='pi', status='sent', command_type='device.rename',
                                  payload={'name': 'New name'}, issued_at=now)
        device = self.device(name='Old name', hostname='pi', device_token_hash='a' * 64,
                             websocket_connected=False)
        async def lookup(model, key, **kwargs):
            return command if model is Command else device if model is Device else None
        self.session.get.side_effect = lookup
        self.session.scalar.return_value = None
        signal_hub = SimpleNamespace(broadcast=AsyncMock())
        settings = Settings(_env_file=None)
        await _record_agent_message(self.database, settings, signal_hub, 'pi',
                                    {'type': 'result', 'command_id': 'cmd', 'payload': {'ok': True}}, 'websocket')
        self.assertEqual((command.status, device.name), ('completed', 'New name'))
        self.assertEqual(device.inventory, {'system_info': {'cpu': 'x'}})
        self.session.commit.assert_awaited_once()
        command.status = 'sent'
        self.session.scalar.return_value = 'newer-command'
        device.name = 'Newer name'
        await _record_agent_message(self.database, settings, signal_hub, 'pi',
                                    {'type': 'result', 'command_id': 'cmd', 'payload': {'ok': True}}, 'websocket')
        self.assertEqual(device.name, 'Newer name')

    async def test_agent_heartbeat_merges_inventory_only_for_authenticated_agent(self):
        from backend.control_plane.main import _record_agent_message
        device = self.device(name='Old name', hostname='pi', device_token_hash='a' * 64,
                             websocket_connected=False)
        self.session.get.return_value = device
        signal_hub = SimpleNamespace(broadcast=AsyncMock())
        await _record_agent_message(self.database, Settings(_env_file=None), signal_hub, 'pi',
                                    {'type': 'heartbeat', 'payload': {'name': 'New name', 'token_fingerprint': 'a' * 16}}, 'mqtt')
        self.assertEqual((device.name, device.status, device.transport), ('New name', 'online', 'mqtt'))
        self.assertEqual(device.inventory['system_info'], {'cpu': 'x'})
        self.assertEqual(device.inventory['name'], 'New name')
        self.session.commit.assert_awaited_once()
        await _record_agent_message(self.database, Settings(_env_file=None), signal_hub, 'pi',
                                    {'type': 'heartbeat', 'payload': {'name': 'Spoofed', 'provisioned': False,
                                                                      'token_fingerprint': 'b' * 16}}, 'mqtt')
        self.assertEqual((device.name, device.provisioned), ('New name', True))
