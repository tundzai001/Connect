import unittest
from unittest.mock import patch

from agent.agent import _check_services, _cpu_model, _device_tree_model, _memory_total_bytes, _network_transport


class CpuModelTests(unittest.TestCase):
    def test_model_precedence_and_fallbacks(self):
        cases = [
            ('model name : Example CPU\nmodel name : Second CPU\n', 'Example CPU'),
            ('model name : ARMv7 Processor rev 5\nCPU implementer: 0x41\nCPU part: 0xD08\n', 'Cortex-A72'),
            ('processor: 0\nprocessor: 1\nHardware: BCM2712\n', 'Cortex-A76'),
            ('processor: 0\nprocessor: Generic chip\n', 'Generic chip'),
            ('processor: 0\n', ''),
        ]
        for content, expected in cases:
            with self.subTest(content=content), patch('agent.agent._read_text', return_value=content):
                self.assertEqual(_cpu_model(), expected)

    def test_memory_and_device_tree_fallbacks(self):
        for content, expected in [('MemTotal: 2048 kB\n', 2097152), ('MemTotal: invalid\n', None), ('Other: 4\n', None)]:
            with self.subTest(content=content), patch('agent.agent._read_text', return_value=content):
                self.assertEqual(_memory_total_bytes(), expected)
        with patch('agent.agent.Path.read_bytes', side_effect=[OSError('missing'), b'Board\x00 name\n']):
            self.assertEqual(_device_tree_model(), 'Board name')

    def test_network_transport_from_proc_route(self):
        cases = [
            ('Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\n'
             'wlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\n', 'WIFI'),
            ('Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\n'
             'wlan0\t00000000\t0101A8C0\t0003\t0\t0\t600\n'
             'usb0\t00000000\t0100000A\t0003\t0\t0\t100\n', '4G'),
            ('Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\n'
             'eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\n', 'ETH'),
            ('Iface\tDestination\tGateway\tFlags\tRefCnt\tUse\tMetric\n'
             'eth0\t0001A8C0\t00000000\t0001\t0\t0\t0\n', None),
            ('', None),
        ]
        for content, expected in cases:
            with self.subTest(expected=expected), patch('agent.agent._read_text', return_value=content):
                self.assertEqual(_network_transport(), expected)

    def test_check_services_reports_water_sensor_and_geodetic_agent(self):
        from types import SimpleNamespace
        outputs = {
            'water_sensor.service': SimpleNamespace(
                returncode=0,
                stdout='LoadState=loaded\nActiveState=active\nSubState=running\nUnitFileState=enabled\n',
            ),
            'geodetic-agent.service': SimpleNamespace(
                returncode=0,
                stdout='LoadState=loaded\nActiveState=failed\nSubState=failed\nUnitFileState=enabled\n',
            ),
        }
        with patch('agent.agent.os.name', 'posix'), \
             patch('agent.agent.shutil.which', return_value='/usr/bin/systemctl'), \
             patch('agent.agent.subprocess.run', side_effect=lambda cmd, **_: outputs[cmd[2]]):
            services = _check_services()
        self.assertEqual(services['water_sensor.service'], {
            'installed': True, 'active': True, 'state': 'active', 'sub_state': 'running', 'enabled': True,
        })
        self.assertEqual(services['geodetic-agent.service'], {
            'installed': True, 'active': False, 'state': 'failed', 'sub_state': 'failed', 'enabled': True,
        })
