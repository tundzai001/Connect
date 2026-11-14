import unittest
from unittest.mock import patch

from agent.agent import _cpu_model, _device_tree_model, _memory_total_bytes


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
