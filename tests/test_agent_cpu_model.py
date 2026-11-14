import unittest
from unittest.mock import patch

from agent.agent import _cpu_model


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
