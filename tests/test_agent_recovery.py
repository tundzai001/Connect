import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent.agent import Agent, CommandJournal, _write_secret


class SecretFileTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'posix', 'POSIX file permissions')
    def test_temporary_secret_is_private_before_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'device.token'
            real_replace = os.replace

            def check_permissions(source, destination):
                self.assertEqual(Path(source).stat().st_mode & 0o777, 0o600)
                return real_replace(source, destination)

            with patch('agent.agent.os.replace', side_effect=check_permissions):
                _write_secret(path, 'secret')
            self.assertEqual(path.read_text(), 'secret')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


class AgentRecoveryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.patches = [
            patch.dict(os.environ, {'AITOGY_STATE_DIR': str(self.root), 'AITOGY_DEVICE_ID': 'test-pi', 'AITOGY_COMMAND_JOURNAL': str(self.root / 'commands.json')}),
            patch('agent.agent.mqtt', Mock()), patch('agent.agent.websockets', Mock()),
            patch('agent.agent.WebRtcPeerManager', Mock()),
        ]
        for context in self.patches:
            context.start()
            self.addCleanup(context.stop)

    def create_agent(self):
        agent = Agent()
        agent.device_name = 'Old name'
        agent.device_token = 't' * 48
        agent.command_signing_key = 'key'
        agent.provisioned = True
        agent._save_state()
        return agent

    async def test_legacy_credentials_migrate_without_identity_change(self):
        (self.root / 'agent.json').write_text(json.dumps({'device_id': 'test-pi', 'name': 'Legacy Pi'}))
        (self.root / 'device.token').write_text('t' * 48)
        (self.root / 'command.key').write_text('legacy-key')
        agent = Agent()
        self.assertEqual(agent.device_name, 'Legacy Pi')
        self.assertEqual(agent.command_signing_key, 'legacy-key')
        self.assertTrue((self.root / 'credentials.json').exists())
        if os.name == 'posix':
            self.assertEqual((self.root / 'credentials.json').stat().st_mode & 0o777, 0o600)
        self.assertNotIn('device_token', json.loads((self.root / 'agent.json').read_text()))
        (self.root / 'command.key').write_text('stale-key')
        self.assertEqual(Agent().command_signing_key, 'legacy-key')

    async def test_bundle_commit_failure_preserves_entire_previous_generation(self):
        agent = self.create_agent()
        agent.device_name = 'New name'
        agent.device_token = 'n' * 48
        agent.command_signing_key = 'new-key'
        with patch('agent.agent.os.replace', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                agent._save_state()
        restored = Agent()
        self.assertEqual((restored.device_name, restored.device_token, restored.command_signing_key), ('Old name', 't' * 48, 'key'))

    async def test_mirror_failure_cannot_undo_committed_credentials(self):
        agent = self.create_agent()
        agent.device_name = 'New name'
        agent.device_token = 'n' * 48
        agent.command_signing_key = 'new-key'
        with patch('agent.agent._write_secret', side_effect=OSError('read only')), self.assertLogs('agent', level='WARNING'):
            agent._save_state()
        restored = Agent()
        self.assertEqual((restored.device_name, restored.device_token, restored.command_signing_key), ('New name', 'n' * 48, 'new-key'))

    async def test_corrupt_bundle_never_falls_back_to_stale_secrets(self):
        self.create_agent()
        (self.root / 'credentials.json').write_text('{incomplete')
        with self.assertRaisesRegex(RuntimeError, 'refusing legacy fallback'):
            Agent()

    async def test_inconsistent_bundle_is_rejected(self):
        base = {'device_id': 'test-pi', 'name': 'Pi', 'device_token': 'token', 'command_signing_key': 'key', 'provisioned': True}
        for changes in ({'command_signing_key': ''}, {'provisioned': False}, {'device_id': 'another-pi'}, {'name': None}):
            with self.subTest(changes=changes):
                (self.root / 'credentials.json').write_text(json.dumps({**base, **changes}))
                with self.assertRaisesRegex(RuntimeError, 'refusing legacy fallback'):
                    Agent()

    async def test_provision_command_is_durable_and_idempotent(self):
        agent = Agent()
        agent._restart_websocket = AsyncMock()
        agent._transmit_command_result = AsyncMock()
        payload = {'name': 'New Pi', 'device_token': 'x' * 48, 'command_signing_key': 'new-key'}
        message = {'command_id': 'provision-one', 'command_type': 'device.provision', 'payload': payload}
        with patch('agent.agent._verify_command', return_value=True):
            await agent._handle_command(message, 'mqtt')
            await agent._handle_command(message, 'mqtt')
        self.assertEqual(agent._journal.result('provision-one'), {'ok': True, 'name': 'New Pi', 'provisioned': True})
        self.assertEqual(agent._restart_websocket.await_count, 1)
        restored = Agent()
        self.assertEqual((restored.device_name, restored.device_token, restored.command_signing_key), ('New Pi', 'x' * 48, 'new-key'))

    async def test_invalid_unsigned_and_expired_commands_do_not_change_credentials(self):
        agent = self.create_agent()
        agent._transmit_command_result = AsyncMock()
        original = (agent.device_name, agent.device_token, agent.command_signing_key)
        unsigned = {'command_id': 'unsigned', 'command_type': 'device.rename', 'payload': {'name': 'No'}}
        with patch('agent.agent._verify_command', return_value=False):
            await agent._handle_command(unsigned, 'mqtt')
        self.assertFalse(agent._journal.seen('unsigned'))
        expired = {'command_id': 'expired', 'command_type': 'device.rename', 'payload': {'name': 'No'}, 'expires_at': 1}
        with patch('agent.agent._verify_command', return_value=True):
            await agent._handle_command(expired, 'mqtt')
            await agent._handle_command({'command_id': 'invalid', 'command_type': 'device.provision', 'payload': {'name': 'No'}}, 'mqtt')
        self.assertEqual(agent._journal.result('expired'), {'ok': False, 'error': 'command expired'})
        self.assertFalse(agent._journal.result('invalid')['ok'])
        self.assertEqual(original, (agent.device_name, agent.device_token, agent.command_signing_key))

    async def test_result_is_durable_before_transport_and_replayed_after_restart(self):
        agent = self.create_agent()
        agent._transmit_command_result = AsyncMock(side_effect=RuntimeError('connection lost'))
        message = {'command_id': 'rename-one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}
        with patch('agent.agent._verify_command', return_value=True):
            with self.assertRaisesRegex(RuntimeError, 'connection lost'):
                await agent._handle_command(message, 'mqtt')
        restored = Agent()
        restored._save_state = Mock()
        restored._transmit_command_result = AsyncMock()
        with patch('agent.agent._verify_command', return_value=True):
            await restored._handle_command({**message, 'expires_at': 1}, 'mqtt')
        restored._save_state.assert_not_called()
        self.assertEqual(restored._transmit_command_result.await_args.args[1], {'ok': True, 'name': 'New name'})
        restored.mqtt_connected = True
        await restored._replay_results('mqtt')
        self.assertEqual(restored._transmit_command_result.await_count, 2)

    async def test_interrupted_intent_recovers_committed_action_without_reexecution(self):
        agent = self.create_agent()
        message = {'command_id': 'one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}
        agent._journal.add('one', message)
        agent.device_name = 'New name'
        agent._save_state()  # Crash before writing result.
        restored = Agent()
        restored._save_state = Mock()
        restored._transmit_command_result = AsyncMock()
        restored.mqtt_connected = True
        with patch('agent.agent._verify_command', return_value=True):
            await restored._replay_results('mqtt')
        restored._save_state.assert_called_once()
        self.assertTrue(restored._journal.result('one')['ok'])

    async def test_journal_write_failure_prevents_side_effect(self):
        agent = self.create_agent()
        agent._save_state = Mock()
        agent._transmit_command_result = AsyncMock()
        with patch('agent.agent._verify_command', return_value=True), patch('agent.agent._atomic_json', side_effect=OSError('disk full')), self.assertLogs('agent', level='ERROR'):
            await agent._handle_command({'command_id': 'one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}, 'mqtt')
        agent._save_state.assert_not_called()
        self.assertEqual(agent.device_name, 'Old name')
        self.assertFalse(agent._transmit_command_result.await_args.args[1]['ok'])

    async def test_result_storage_failure_does_not_report_false_failure_after_action(self):
        agent = self.create_agent()
        agent._transmit_command_result = AsyncMock()
        message = {'command_id': 'one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}
        with patch('agent.agent._verify_command', return_value=True), patch.object(agent._journal, 'complete', side_effect=OSError('disk full')), self.assertLogs('agent', level='ERROR'):
            await agent._handle_command(message, 'mqtt')
        agent._transmit_command_result.assert_not_awaited()
        restored = Agent()
        self.assertEqual(restored.device_name, 'New name')
        restored._transmit_command_result = AsyncMock()
        with patch('agent.agent._verify_command', return_value=True):
            await restored._handle_command(message, 'mqtt')
        self.assertTrue(restored._transmit_command_result.await_args.args[1]['ok'])

    async def test_concurrent_redelivery_executes_only_once(self):
        import asyncio
        agent = self.create_agent()
        save = agent._save_state
        agent._save_state = Mock(side_effect=save)
        agent._transmit_command_result = AsyncMock()
        message = {'command_id': 'one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}
        with patch('agent.agent._verify_command', return_value=True):
            await asyncio.gather(*(agent._handle_command(message, 'mqtt') for _ in range(20)))
        self.assertEqual(agent._save_state.call_count, 1)
        self.assertEqual(agent._transmit_command_result.await_count, 20)

    async def test_interrupted_revocation_is_retried_safely_on_reconnect(self):
        agent = self.create_agent()
        message = {'command_id': 'revoke-one', 'command_type': 'device.revoke', 'payload': {}}
        agent._journal.add('revoke-one', message)
        restored = Agent()
        restored._webrtc.close = AsyncMock()
        restored.mqtt_connected = True
        restored._transmit_command_result = AsyncMock()
        with patch('agent.agent._verify_command', return_value=True):
            await restored._replay_results('mqtt')
        self.assertFalse(Agent().provisioned)
        self.assertTrue(restored._stop.is_set())
        self.assertEqual(restored._journal.result('revoke-one'), {'ok': True, 'revoked': True})

    async def test_pairing_save_failure_can_retry_the_consumed_token(self):
        agent = Agent()
        pairing = self.root / 'pairing.token'
        pairing.write_text('p' * 48)
        credentials = {'device_token': 't' * 48, 'command_signing_key': 'key', 'name': 'Paired Pi'}
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = json.dumps(credentials).encode()
        save = agent._save_state
        calls = []
        def flaky_save():
            calls.append(True)
            if len(calls) == 1:
                raise OSError('disk full')
            save()
        with patch('agent.agent.urlopen', return_value=response), patch.object(agent, '_save_state', side_effect=flaky_save):
            with self.assertLogs('agent', level='ERROR'):
                self.assertFalse(agent._pair_with_control_plane())
            self.assertTrue(pairing.exists())
            self.assertFalse(agent.provisioned)
            self.assertTrue(agent._pair_with_control_plane())
        self.assertFalse(pairing.exists())
        self.assertEqual(Agent().device_token, 't' * 48)

    async def test_pairing_loop_retries_failure_and_starts_websocket_after_success(self):
        from types import SimpleNamespace
        agent = Agent()
        agent._pairing_token = lambda: 'p' * 48
        agent._stop = SimpleNamespace(is_set=lambda: False, wait=AsyncMock(side_effect=TimeoutError()))
        agent._start_websocket = Mock()
        calls = []
        def pair():
            calls.append(True)
            agent.provisioned = len(calls) == 2
            return agent.provisioned
        agent._pair_with_control_plane = pair
        await agent._pairing_loop()
        self.assertEqual(len(calls), 2)
        agent._start_websocket.assert_called_once()

    async def test_expired_pairing_token_stops_automatic_retry(self):
        from urllib.error import HTTPError
        agent = Agent()
        (self.root / 'pairing.token').write_text('p' * 48)
        with patch('agent.agent.urlopen', side_effect=HTTPError('https://fixture', 410, 'expired', {}, None)), self.assertLogs('agent', level='WARNING'):
            await agent._pairing_loop()
        self.assertTrue(agent._pairing_rejected)
        self.assertFalse(agent.provisioned)

    async def test_pairing_conflict_retries_only_a_temporary_activation(self):
        import io
        from urllib.error import HTTPError
        agent = Agent()
        agent._pairing_token = lambda: 'p' * 48
        for detail, terminal in [('another activation is already in progress', False), ('pairing token already used or credentials superseded', True)]:
            body = io.BytesIO(json.dumps({'detail': detail}).encode())
            error = HTTPError('https://fixture', 409, 'conflict', {}, body)
            with patch('agent.agent.urlopen', side_effect=error), self.assertLogs('agent', level='WARNING'):
                self.assertFalse(agent._pair_with_control_plane())
            self.assertEqual(agent._pairing_rejected, terminal)
            self.assertTrue(body.closed)

    async def test_directory_fsync_failure_preserves_pending_result_until_confirmed(self):
        import stat
        agent = self.create_agent()
        save = agent._save_state
        fsync = os.fsync
        def fail_directory(descriptor):
            if stat.S_ISDIR(os.fstat(descriptor).st_mode):
                raise OSError('directory fsync failed')
            fsync(descriptor)
        def uncertain_save():
            with patch('agent.agent.os.fsync', side_effect=fail_directory):
                save()
        agent._transmit_command_result = AsyncMock()
        message = {'command_id': 'one', 'command_type': 'device.rename', 'payload': {'name': 'New name'}}
        with patch('agent.agent._verify_command', return_value=True), patch.object(agent, '_save_state', side_effect=uncertain_save), self.assertLogs('agent', level='ERROR'):
            await agent._handle_command(message, 'mqtt')
        self.assertEqual(agent.device_name, 'New name')
        self.assertIsNone(agent._journal.result('one'))
        agent._transmit_command_result.assert_not_awaited()
        agent.mqtt_connected = True
        with patch('agent.agent._verify_command', return_value=True):
            await agent._replay_results('mqtt')
        self.assertTrue(agent._journal.result('one')['ok'])
        self.assertEqual(Agent().device_name, 'New name')

    async def test_legacy_journal_is_upgraded_with_bounded_results(self):
        path = self.root / 'commands.json'
        path.write_text('["old-one", "old-two"]')
        journal = CommandJournal(path, limit=2)
        self.assertTrue(journal.seen('old-one'))
        journal.complete('old-two', {'ok': True})
        journal.add('new-three')
        restored = CommandJournal(path, limit=2)
        self.assertFalse(restored.seen('old-one'))
        self.assertEqual(restored.result('old-two'), {'ok': True})


if __name__ == '__main__':
    unittest.main()
