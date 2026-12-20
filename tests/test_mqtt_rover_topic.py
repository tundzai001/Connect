"""Rover NMEA and signed firmware use their MQTT transport contracts."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from backend.control_plane.config import Settings
from backend.control_plane.mqtt_control import MqttControl, _safe_log_value, build_sensor_telemetry_event, mqtt


class RoverMqttTopicTests(unittest.IsolatedAsyncioTestCase):
    def test_subscribes_to_device_raw_data_and_keeps_pi_command_events(self):
        control = MqttControl(Settings(_env_file=None), on_event=Mock())
        client = Mock()
        client.subscribe.return_value = (mqtt.MQTT_ERR_SUCCESS, 1)

        control._on_connect(client, None, None, 0)

        topics = [call.args[0] for call in client.subscribe.call_args_list]
        self.assertIn('device/+/raw_data', topics)
        self.assertIn('pi/devices/+/events', topics)
        self.assertNotIn('pi/devices/+/raw_data', topics)
        self.assertNotIn('aitogy/devices/+/raw_data', topics)

    async def test_raw_data_topic_delivers_nmea_as_gnss_event(self):
        on_event = AsyncMock()
        control = MqttControl(Settings(_env_file=None), on_event=on_event)
        control._loop = asyncio.get_running_loop()
        control._on_message(None, None, SimpleNamespace(
            topic="device/rover-42/raw_data", payload=b"  $GNGGA,123519,,,,,1,08,0.9,545.4,M,46.9,M,,*47\r\n",
        ))
        await asyncio.sleep(0.01)
        on_event.assert_awaited_once_with("rover-42", {
            "type": "event", "event_type": "gnss.nmea",
            "payload": {"nmea": "$GNGGA,123519,,,,,1,08,0.9,545.4,M,46.9,M,,*47"},
        })

    async def test_legacy_event_topic_preserves_json_envelope(self):
        on_event = AsyncMock()
        control = MqttControl(Settings(_env_file=None), on_event=on_event)
        control._loop = asyncio.get_running_loop()
        payload = {"type": "event", "event_type": "device.online", "payload": {"source": "mqtt"}}
        control._on_message(None, None, SimpleNamespace(
            topic="pi/devices/rover-42/events", payload=json.dumps(payload).encode(),
        ))
        await asyncio.sleep(0.01)
        on_event.assert_awaited_once_with("rover-42", payload)

    async def test_publish_uses_mqtt_and_reports_failure_for_websocket_fallback(self):
        control = MqttControl(Settings(_env_file=None, mqtt_topic_prefix="connect"), on_event=AsyncMock())
        client = MagicMock()
        control._client = client
        self.assertFalse(await control.publish_rover_command("rover-42", {"type": "command"}))
        client.publish.assert_not_called()

        control._connected = True
        client.publish.return_value = SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS)
        self.assertTrue(await control.publish_command("rover-42", {"type": "command"}))
        client.publish.assert_called_once_with("connect/rover-42/commands", '{"type":"command"}', qos=1)

        client.publish.side_effect = OSError("broker unavailable")
        self.assertFalse(await control.publish_rover_command("rover-42", {"type": "command"}))
        self.assertFalse(control.connected)

    async def test_firmware_transfer_sends_ordered_binary_packets(self):
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
        control._connected = True
        info = SimpleNamespace(
            rc=mqtt.MQTT_ERR_SUCCESS,
            wait_for_publish=Mock(),
            is_published=Mock(return_value=True),
        )
        control._client = MagicMock()
        control._client.publish.return_value = info
        content = b"firmware-image"
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "firmware.bin"
            firmware.write_bytes(content)
            result = await control.publish_rover_firmware("rover-42", firmware, "0011223344556677", 6, 3)

        self.assertTrue(result)

    def test_build_sensor_telemetry_event_normalizes_rs485_status(self):
        event = build_sensor_telemetry_event("sensor-1", {
            "device_id": "sensor-1",
            "platform": "raspberry_pi",
            "transport": "WIFI",
            "rs485_connected": False,
            "sensor_status": "disconnected",
            "sensor_error": "Chua tim thay RS485",
        })
        self.assertIsNotNone(event)
        self.assertEqual(event["type"], "sensor_telemetry")
        self.assertEqual(event["payload"]["system_info"]["cellular"], {"transport": "WIFI"})
        self.assertEqual(
            event["payload"]["system_info"]["sensor_status"],
            {"connected": False, "status": "disconnected", "error": "Chua tim thay RS485"},
        )
        fallback = build_sensor_telemetry_event("sensor-1", {
            "device_id": "sensor-1",
            "platform": "raspberry_pi",
            "sensor_status": "error",
        })
        self.assertEqual(fallback["payload"]["system_info"]["sensor_status"], {"connected": False, "status": "error"})
        packets = [call.args[1] for call in control._client.publish.call_args_list]
        self.assertEqual(len(packets), 3)
        self.assertTrue(all(call.kwargs["qos"] == 1 for call in control._client.publish.call_args_list))
        self.assertTrue(all(packet.startswith(b"ROTA") for packet in packets))
        self.assertEqual([int.from_bytes(packet[12:14], "big") for packet in packets], [0, 1, 2])

    async def test_firmware_transfer_rejects_unavailable_broker_and_bad_image_path(self):
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
        self.assertFalse(await control.publish_rover_firmware("rover-42", "/missing.bin", "00" * 8, 4, 1))
        control._connected = True
        self.assertFalse(await control.publish_rover_firmware("rover-42", "/missing.bin", "00" * 8, 4, 1))

    async def test_connection_callbacks_report_state_and_keep_subscribing_after_one_rejection(self):
        on_state = AsyncMock()
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock(), on_state=on_state)
        client = MagicMock()
        client.subscribe.side_effect = [
            (mqtt.MQTT_ERR_SUCCESS, 1),
            (mqtt.MQTT_ERR_NO_CONN, 2),
            (mqtt.MQTT_ERR_SUCCESS, 3),
            (mqtt.MQTT_ERR_SUCCESS, 4),
            (mqtt.MQTT_ERR_SUCCESS, 5),
            (mqtt.MQTT_ERR_SUCCESS, 6),
            (mqtt.MQTT_ERR_SUCCESS, 7),
        ]
        control._loop = asyncio.get_running_loop()
        control._on_connect(client, None, None, 0)
        await asyncio.sleep(0.01)
        self.assertTrue(control.connected)
        on_state.assert_awaited_once_with(True)
        self.assertEqual(client.subscribe.call_count, 7)

        control._on_disconnect(client, None, None, 0)
        await asyncio.sleep(0.01)
        self.assertFalse(control.connected)
        self.assertEqual(on_state.await_args.args, (False,))
        control._on_connect(client, None, None, 5)
        self.assertFalse(control.connected)

    async def test_invalid_mqtt_messages_and_closed_loop_are_ignored(self):
        on_event = AsyncMock()
        control = MqttControl(Settings(_env_file=None), on_event=on_event)
        message = lambda topic, payload: SimpleNamespace(topic=topic, payload=payload)
        control._on_message(None, None, message("device/rover/raw_data", b"$GNGGA"))
        control._loop = asyncio.get_running_loop()
        for invalid in (
            message("unrelated/rover/raw_data", b"$GNGGA"),
            message("pi/devices/rover/raw_data", b"$GNGGA"),
            message("device/rover/raw_data", b"\xff"),
            message("device/rover/events", b"not json"),
            message("device/rover/extra/raw_data", b"$GNGGA"),
            message("device/rover/events", b"[]"),
        ):
            control._on_message(None, None, invalid)
        await asyncio.sleep(0.01)
        on_event.assert_not_awaited()
        control._loop = asyncio.new_event_loop()
        control._loop.close()
        control._on_message(None, None, message("device/rover/raw_data", b"$GNGGA"))
        on_event.assert_not_awaited()

    async def test_publish_rejected_rc_and_callback_errors_are_handled(self):
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
        control._connected = True
        control._client = MagicMock()
        control._client.publish.return_value = SimpleNamespace(rc=mqtt.MQTT_ERR_NO_CONN)
        self.assertFalse(await control.publish_signal("rover", {"type": "candidate"}))
        self.assertTrue(control.connected)
        self.assertEqual(control._client.publish.call_args.args[0], "aitogy/devices/rover/signals")

        failed = MagicMock()
        failed.cancelled.return_value = False
        failed.result.side_effect = RuntimeError("callback failure")
        MqttControl._observe_callback(failed)
        cancelled = MagicMock()
        cancelled.cancelled.return_value = True
        MqttControl._observe_callback(cancelled)
        self.assertEqual(_safe_log_value("id\r\nnext"), "id\\r\\nnext")

    async def test_firmware_transfer_stops_on_rejected_or_unpublished_chunk(self):
        content = b"image"
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "firmware.bin"
            firmware.write_bytes(content)
            for rc, is_published in ((mqtt.MQTT_ERR_NO_CONN, True), (mqtt.MQTT_ERR_SUCCESS, False)):
                control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
                control._connected = True
                info = SimpleNamespace(
                    rc=rc, wait_for_publish=Mock(), is_published=Mock(return_value=is_published),
                )
                control._client = MagicMock()
                control._client.publish.return_value = info
                self.assertFalse(await control.publish_rover_firmware("rover-42", firmware, "00" * 8, 8, 1))
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
        control._connected = True
        self.assertFalse(await control.publish_rover_firmware("rover-42", "/tmp/image", "not-hex", 8, 1))

    async def test_database_bin_bytes_are_sent_without_opening_a_file(self):
        control = MqttControl(Settings(_env_file=None), on_event=AsyncMock())
        control._connected = True
        info = SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS, wait_for_publish=Mock(), is_published=Mock(return_value=True))
        control._client = MagicMock()
        control._client.publish.return_value = info
        image = b'\xe9' + bytes(range(255))
        from unittest.mock import patch
        with patch('builtins.open', side_effect=AssertionError('OTA must not open a firmware file')):
            result = await control.publish_rover_firmware('rover-42', image, '0011223344556677', 100, 3)
        self.assertTrue(result)

    def test_build_sensor_telemetry_event_normalizes_rs485_status(self):
        event = build_sensor_telemetry_event("sensor-1", {
            "device_id": "sensor-1",
            "platform": "raspberry_pi",
            "transport": "WIFI",
            "rs485_connected": False,
            "sensor_status": "disconnected",
            "sensor_error": "Chua tim thay RS485",
        })
        self.assertIsNotNone(event)
        self.assertEqual(event["type"], "sensor_telemetry")
        self.assertEqual(event["payload"]["system_info"]["cellular"], {"transport": "WIFI"})
        self.assertEqual(
            event["payload"]["system_info"]["sensor_status"],
            {"connected": False, "status": "disconnected", "error": "Chua tim thay RS485"},
        )
        fallback = build_sensor_telemetry_event("sensor-1", {
            "device_id": "sensor-1",
            "platform": "raspberry_pi",
            "sensor_status": "error",
        })
        self.assertEqual(fallback["payload"]["system_info"]["sensor_status"], {"connected": False, "status": "error"})
        packets = [call.args[1] for call in control._client.publish.call_args_list]
        self.assertEqual(len(packets), 3)
        self.assertEqual(b''.join(packet[18:] for packet in packets), image)
        self.assertEqual([int.from_bytes(packet[12:14], 'big') for packet in packets], [0, 1, 2])
