"""Optional real-PostgreSQL checks. Use an isolated database ending in _connect_test."""
import asyncio
from datetime import timedelta
import os
from pathlib import Path
import sys
import subprocess
import unittest
import uuid
from unittest.mock import AsyncMock, patch
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'aitogy.click'))
from fastapi import HTTPException
from sqlalchemy import select
from backend.control_plane.config import Settings
from backend.control_plane.entities import Device, Command, utc_now
from backend.control_plane.schemas import ProvisionRequest

TEST_URL = os.getenv('CONNECT_TEST_DATABASE_URL')


@unittest.skipUnless(TEST_URL, 'CONNECT_TEST_DATABASE_URL is not configured')
class ProvisionPostgresTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        if not urlsplit(TEST_URL).path.endswith('_connect_test'):
            raise RuntimeError('Refusing to run against a database without _connect_test suffix')
        subprocess.run(
            [sys.executable, '-m', 'alembic', '-c', 'backend/alembic.ini', 'upgrade', 'head'],
            cwd=Path(__file__).resolve().parents[1] / 'aitogy.click',
            env={**os.environ, 'DATABASE_URL': TEST_URL},
            check=True,
        )

    async def asyncSetUp(self):
        from backend.control_plane.main import create_app
        self.settings = Settings(_env_file=None, database_url=TEST_URL, auth_enabled=False,
                                 db_pool_size=5, db_max_overflow=25)
        self.transports = []

        def transport(settings, on_event, on_state):
            from types import SimpleNamespace
            instance = SimpleNamespace(connected=True, start=AsyncMock(), stop=AsyncMock(),
                                       publish_command=AsyncMock(return_value=True), on_event=on_event)
            self.transports.append(instance)
            return instance

        self.patch = patch('backend.control_plane.main.MqttControl', side_effect=transport)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.app = create_app(self.settings)
        self.lifecycle = self.app.router.lifespan_context(self.app)
        await self.lifecycle.__aenter__()
        self.addAsyncCleanup(self.lifecycle.__aexit__, None, None, None)
        self.transport = self.transports[-1]
        self.device_id = 'recovery-' + uuid.uuid4().hex
        async with self.app.state.database.sessions() as session:
            session.add(Device(id=self.device_id, name='Old name', mqtt_connected=True))
            await session.commit()
        self.provision = next(route.endpoint for route in self.app.routes if getattr(route, 'name', None) == 'provision_device')
        self.request = ProvisionRequest(name='Test Pi', request_id=uuid.uuid4().hex)

    async def test_base_firmware_binary_round_trip_and_deletion_in_postgres(self):
        from backend.control_plane.base_firmware_store import save_release, read_release, delete_release
        version = 'db-' + uuid.uuid4().hex[:24]
        image = b'\xe9' + bytes(127)
        database = self.app.state.database
        self.assertTrue(await save_release(database, version, image, 'admin'))
        self.assertEqual(await read_release(database, version), image)
        with self.assertRaises(HTTPException) as conflict:
            await save_release(database, version, image + b'x', 'admin')
        self.assertEqual(conflict.exception.status_code, 409)
        await delete_release(database, version)
        with self.assertRaises(HTTPException) as missing:
            await read_release(database, version)
        self.assertEqual(missing.exception.status_code, 404)
        self.assertFalse(await save_release(database, version, image, 'GitHub', importing=True))

    async def test_concurrent_firmware_aliases_create_one_release_per_target(self):
        from backend.control_plane.base_firmware_store import save_release, list_releases, delete_release
        from backend.control_plane.entities import BaseFirmwareRelease, RoverFirmwareRelease
        db = self.app.state.database
        version = f'{uuid.uuid4().int >> 64}.1.0'
        aliases = [version, 'v' + version, 'V' + version]
        image = bytes([0xe9]) + bytes(127)
        for model in (BaseFirmwareRelease, RoverFirmwareRelease):
            results = await asyncio.gather(*(save_release(db, name, image, 'GitHub', importing=True, model=model)
                                             for name in aliases * 3))
            self.assertEqual(results.count(True), 1)
            rows = [row for row in await list_releases(db, model) if row['version'] in aliases]
            self.assertEqual(len(rows), 1)
            await delete_release(db, rows[0]['version'], model)
            self.assertFalse(await save_release(db, version, image, 'GitHub', importing=True, model=model))

    async def test_rover_firmware_round_trip_and_migration_in_postgres(self):
        import tempfile
        from backend.control_plane.base_firmware_store import save_release, read_release, delete_release, list_releases
        from backend.control_plane.rover_firmware_store import import_legacy_rover_releases
        from backend.control_plane.entities import RoverFirmwareRelease
        version = 'db-' + uuid.uuid4().hex[:24]
        image = b'\xe9' + bytes(127)
        database = self.app.state.database
        with tempfile.TemporaryDirectory() as directory:
            binary = Path(directory) / 'releases' / version / 'firmware.bin'
            binary.parent.mkdir(parents=True)
            binary.write_bytes(image)
            settings = self.settings.model_copy(update={'rover_firmware_dir': directory})
            self.assertEqual(await import_legacy_rover_releases(settings, database), 1)
            self.assertFalse(binary.exists())
        self.assertEqual(await read_release(database, version, RoverFirmwareRelease), image)
        await delete_release(database, version, RoverFirmwareRelease)
        with self.assertRaises(HTTPException): await read_release(database, version, RoverFirmwareRelease)
        self.assertFalse(await save_release(database, version, image, 'GitHub', importing=True,
                                           model=RoverFirmwareRelease, max_bytes=1024))
        self.assertNotIn(version, [row['version'] for row in await list_releases(database, RoverFirmwareRelease)])

    async def command_rows(self):
        async with self.app.state.database.sessions() as session:
            return list((await session.scalars(select(Command).where(Command.device_id == self.device_id))).all())

    async def device(self):
        async with self.app.state.database.sessions() as session:
            return await session.get(Device, self.device_id)

    async def test_twenty_concurrent_requests_share_one_command_and_token(self):
        results = await asyncio.gather(*(self.provision(self.device_id, self.request, None) for _ in range(20)))
        self.assertEqual(len({item['command_id'] for item in results}), 1)
        rows = await self.command_rows()
        self.assertEqual(len(rows), 1)
        tokens = {call.args[1]['payload']['device_token'] for call in self.transport.publish_command.await_args_list}
        self.assertEqual(len(tokens), 1)
        self.assertEqual(rows[0].payload['device_token'], next(iter(tokens)))

    async def test_lost_response_and_different_client_do_not_rotate_token(self):
        first = await self.provision(self.device_id, self.request, None)
        original_hash = (await self.device()).device_token_hash
        retry = await self.provision(self.device_id, self.request, None)
        another_client = await self.provision(self.device_id, ProvisionRequest(name='Test Pi', request_id=uuid.uuid4().hex), None)
        self.assertEqual(first['command_id'], retry['command_id'])
        self.assertEqual(first['command_id'], another_client['command_id'])
        self.assertEqual((await self.device()).device_token_hash, original_hash)
        with self.assertRaises(HTTPException) as error:
            await self.provision(self.device_id, ProvisionRequest(name='Conflicting name', request_id=uuid.uuid4().hex), None)
        self.assertEqual(error.exception.status_code, 409)

    async def test_cancel_after_commit_is_recoverable_without_new_credentials(self):
        self.transport.publish_command.side_effect = asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            await self.provision(self.device_id, self.request, None)
        rows = await self.command_rows()
        original_hash = (await self.device()).device_token_hash
        self.transport.publish_command.side_effect = None
        result = await self.provision(self.device_id, self.request, None)
        self.assertEqual(result['command_id'], rows[0].id)
        self.assertEqual((await self.device()).device_token_hash, original_hash)

    async def test_delivery_failure_retries_original_prepared_command(self):
        self.transport.publish_command.return_value = False
        with self.assertRaises(HTTPException) as error:
            await self.provision(self.device_id, self.request, None)
        self.assertEqual(error.exception.status_code, 503)
        original = (await self.command_rows())[0]
        original_hash = (await self.device()).device_token_hash
        self.transport.publish_command.return_value = True
        result = await self.provision(self.device_id, self.request, None)
        self.assertEqual(result['command_id'], original.id)
        self.assertEqual(result['status'], 'sent')
        self.assertEqual((await self.device()).device_token_hash, original_hash)

    async def test_stale_ack_and_old_credential_heartbeat_cannot_activate_new_attempt(self):
        old = await self.provision(self.device_id, self.request, None)
        async with self.app.state.database.sessions() as session:
            command = await session.get(Command, old['command_id'])
            command.expires_at = utc_now() - timedelta(seconds=1)
            await session.commit()
        new = await self.provision(self.device_id, ProvisionRequest(name='Test Pi', request_id=uuid.uuid4().hex), None)
        await self.transport.on_event(self.device_id, {'type': 'heartbeat', 'payload': {'provisioned': True, 'token_fingerprint': '0' * 16}})
        self.assertFalse((await self.device()).provisioned)
        await self.transport.on_event(self.device_id, {'type': 'result', 'command_id': old['command_id'], 'payload': {'ok': True, 'provisioned': True}})
        self.assertFalse((await self.device()).provisioned)
        await self.transport.on_event(self.device_id, {'type': 'result', 'command_id': new['command_id'], 'payload': {'ok': True, 'provisioned': True}})
        self.assertTrue((await self.device()).provisioned)
        self.assertEqual((await self.device()).name, 'Test Pi')
        await self.transport.on_event(self.device_id, {'type': 'heartbeat', 'payload': {'name': 'Stale name', 'provisioned': True, 'token_fingerprint': '0' * 16}})
        self.assertEqual((await self.device()).name, 'Test Pi')
        replay = await self.provision(self.device_id, ProvisionRequest(name='Test Pi', request_id=next(row.payload['request_id'] for row in await self.command_rows() if row.id == new['command_id'])), None)
        self.assertEqual(replay['status'], 'completed')

    async def pairing_endpoint(self):
        from backend.control_plane.entities import Network, DeviceGroup, PairingToken
        from backend.control_plane.schemas import RegisterDeviceRequest
        from backend.control_plane.security import hash_token, derive_pairing_device_token, derive_device_command_key
        from backend.control_plane.workspace_routes import build_workspace_router
        from unittest.mock import Mock
        token = uuid.uuid4().hex + uuid.uuid4().hex
        network_id, group_id, token_id = (uuid.uuid4().hex for _ in range(3))
        async with self.app.state.database.sessions() as session:
            session.add(Network(id=network_id, name='Pairing test'))
            await session.flush()
            session.add(DeviceGroup(id=group_id, network_id=network_id, name='Test group'))
            await session.flush()
            session.add(PairingToken(id=token_id, token_hash=hash_token(token), network_id=network_id, group_id=group_id, expires_at=utc_now() + timedelta(minutes=10)))
            await session.commit()
        revoke = AsyncMock()
        router = build_workspace_router(self.app.state.database, lambda: None, Mock(), False,
            revoke_device_sessions=revoke,
            issue_device_credentials=lambda device_id, pairing_token: {
                'device_token': derive_pairing_device_token(self.settings, device_id, pairing_token),
                'command_signing_key': derive_device_command_key(self.settings, device_id),
            })
        endpoint = next(route.endpoint for route in router.routes if route.name == 'register_device')
        return endpoint, RegisterDeviceRequest(pairing_token=token, device_id=self.device_id, name='Paired Pi'), revoke, token_id

    async def test_pairing_token_retry_after_lost_response_returns_original_credentials(self):
        from backend.control_plane.schemas import RegisterDeviceRequest
        endpoint, request, revoke, token_id = await self.pairing_endpoint()
        results = await asyncio.gather(*(endpoint(request) for _ in range(20)))
        self.assertEqual(len({result['device_token'] for result in results}), 1)
        self.assertEqual(revoke.await_count, 1)
        with self.assertRaises(HTTPException) as error:
            await endpoint(RegisterDeviceRequest(pairing_token=request.pairing_token, device_id='another-device'))
        self.assertEqual(error.exception.status_code, 409)
        async with self.app.state.database.sessions() as session:
            device = await session.get(Device, self.device_id)
            device.provisioned = False
            device.device_token_hash = None
            await session.commit()
        with self.assertRaises(HTTPException) as error:
            await endpoint(request)
        self.assertEqual(error.exception.status_code, 409)

    async def test_pairing_cannot_overwrite_an_active_dashboard_activation(self):
        from backend.control_plane.entities import PairingToken
        await self.provision(self.device_id, self.request, None)
        original_hash = (await self.device()).device_token_hash
        endpoint, request, revoke, token_id = await self.pairing_endpoint()
        with self.assertRaises(HTTPException) as error:
            await endpoint(request)
        self.assertEqual(error.exception.status_code, 409)
        self.assertEqual((await self.device()).device_token_hash, original_hash)
        async with self.app.state.database.sessions() as session:
            self.assertIsNone((await session.get(PairingToken, token_id)).used_at)
        revoke.assert_not_awaited()

    async def test_concurrent_first_contact_messages_create_one_device(self):
        device_id = 'first-contact-' + uuid.uuid4().hex
        await asyncio.gather(*(self.transport.on_event(device_id, {'type': 'hello', 'payload': {'hostname': 'test-pi', 'provisioned': False}}) for _ in range(20)))
        async with self.app.state.database.sessions() as session:
            rows = list((await session.scalars(select(Device).where(Device.id == device_id))).all())
        self.assertEqual(len(rows), 1)

    async def test_replayed_old_name_ack_cannot_overwrite_a_newer_completed_name(self):
        now = utc_now()
        async with self.app.state.database.sessions() as session:
            device = await session.get(Device, self.device_id)
            device.name = 'Latest name'
            device.provisioned = True
            old = Command(id=uuid.uuid4().hex, device_id=self.device_id, command_type='device.rename', payload={'name': 'Old name'}, status='sent', issued_at=now - timedelta(seconds=10), expires_at=now + timedelta(seconds=50))
            session.add(old)
            session.add(Command(id=uuid.uuid4().hex, device_id=self.device_id, command_type='device.rename', payload={'name': 'Latest name'}, status='completed', issued_at=now, expires_at=now + timedelta(seconds=60)))
            await session.commit()
        await self.transport.on_event(self.device_id, {'type': 'result', 'command_id': old.id, 'payload': {'ok': True, 'name': 'Old name'}})
        self.assertEqual((await self.device()).name, 'Latest name')

    async def test_fast_ack_is_not_lost_when_transport_reports_failure(self):
        async def publish(device_id, envelope):
            await self.transport.on_event(device_id, {'type': 'result', 'command_id': envelope['command_id'], 'payload': {'ok': True, 'provisioned': True}})
            return False
        self.transport.publish_command.side_effect = publish
        result = await self.provision(self.device_id, self.request, None)
        self.assertEqual(result['status'], 'completed')
        self.assertEqual(result['transport'], 'mqtt')
        self.assertTrue((await self.device()).provisioned)

    async def test_database_failure_rolls_back_token_and_command_together(self):
        from sqlalchemy import event
        def fail_insert(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith('INSERT INTO commands'):
                raise OSError('injected command insert failure')
        engine = self.app.state.database.engine.sync_engine
        event.listen(engine, 'before_cursor_execute', fail_insert)
        try:
            with self.assertRaisesRegex(OSError, 'injected'):
                await self.provision(self.device_id, self.request, None)
        finally:
            event.remove(engine, 'before_cursor_execute', fail_insert)
        self.assertEqual(await self.command_rows(), [])
        self.assertIsNone((await self.device()).device_token_hash)
        self.transport.publish_command.assert_not_awaited()

    async def test_agent_restart_replays_lost_ack_even_after_command_expiry(self):
        import json
        import tempfile
        from agent.agent import Agent, CommandJournal
        result = await self.provision(self.device_id, self.request, None)
        message = self.transport.publish_command.await_args.args[1]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            agent = Agent.__new__(Agent)
            agent.device_id = self.device_id
            agent.device_name = 'Old name'
            agent.device_token = ''
            agent.command_signing_key = ''
            agent.provisioned = False
            agent.state_dir = root
            agent.state_path = root / 'agent.json'
            agent.credentials_path = root / 'credentials.json'
            agent.token_path = root / 'device.token'
            agent.command_key_path = root / 'command.key'
            agent._journal = CommandJournal(root / 'commands.json')
            agent._restart_websocket = AsyncMock()
            agent._transmit_command_result = AsyncMock()  # Original ACK lost in transit.
            await agent._handle_command(message, 'mqtt')
            self.assertEqual((await self.command_rows())[0].status, 'sent')
            async with self.app.state.database.sessions() as session:
                command = await session.get(Command, result['command_id'])
                command.expires_at = utc_now() - timedelta(seconds=1)
                await session.commit()
            restored = Agent.__new__(Agent)
            restored._journal = CommandJournal(root / 'commands.json')
            restored.mqtt_connected = True
            async def transmit(command_id, payload, transport):
                await self.transport.on_event(self.device_id, {'type': 'result', 'command_id': command_id, 'payload': payload})
            restored._transmit_command_result = transmit
            await restored._replay_results('mqtt')
            self.assertEqual((await self.command_rows())[0].status, 'completed')
            self.assertTrue((await self.device()).provisioned)
            self.assertEqual(json.loads((root / 'credentials.json').read_text())['device_token'], message['payload']['device_token'])

    async def test_backend_restart_recovers_committed_request(self):
        from backend.control_plane.main import create_app
        original = await self.provision(self.device_id, self.request, None)
        original_hash = (await self.device()).device_token_hash
        replacement = create_app(self.settings)
        async with replacement.router.lifespan_context(replacement):
            async with replacement.state.database.sessions() as session:
                device = await session.get(Device, self.device_id)
                device.mqtt_connected = True  # Agent reconnects after backend restart.
                await session.commit()
            endpoint = next(route.endpoint for route in replacement.routes if getattr(route, 'name', None) == 'provision_device')
            retried = await endpoint(self.device_id, self.request, None)
            self.assertEqual(retried['command_id'], original['command_id'])
            self.assertEqual((await self.device()).device_token_hash, original_hash)
            self.assertEqual(len(await self.command_rows()), 1)


if __name__ == '__main__':
    unittest.main()
