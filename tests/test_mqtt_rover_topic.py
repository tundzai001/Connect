"""Rover NMEA uses its dedicated MQTT raw-data topic."""
import unittest
from unittest.mock import Mock

from backend.control_plane.config import Settings
from backend.control_plane.mqtt_control import MqttControl, mqtt


class RoverMqttTopicTests(unittest.TestCase):
    def test_subscribes_to_device_raw_data_and_keeps_pi_command_events(self):
        control = MqttControl(Settings(_env_file=None), on_event=Mock())
        client = Mock()
        client.subscribe.return_value = (mqtt.MQTT_ERR_SUCCESS, 1)

        control._on_connect(client, None, None, 0)

        topics = [call.args[0] for call in client.subscribe.call_args_list]
        self.assertIn('device/+/raw_data', topics)
        self.assertIn('pi/devices/+/events', topics)
        self.assertIn('pi/devices/+/raw_data', topics)
