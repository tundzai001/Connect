import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "aitogy.click"))

from backend.control_plane.registry import AgentConnection, AgentRegistry


class AgentRegistryTests(unittest.TestCase):
    def test_multiple_agents_are_isolated_and_replacement_is_explicit(self):
        async def scenario():
            registry = AgentRegistry()
            first = AgentConnection("pi-office")
            second = AgentConnection("pi-lab")
            replacement = AgentConnection("pi-office")
            await registry.register(first)
            await registry.register(second)
            self.assertEqual(2, len(await registry.snapshot()))
            self.assertTrue(await registry.send("pi-lab", {"type": "ping"}))
            self.assertEqual({"type": "ping"}, await second.outbox.get())
            await registry.register(replacement)
            self.assertEqual({"type": "disconnect", "reason": "replaced"}, await first.outbox.get())
            self.assertTrue(await registry.send("pi-office", {"type": "command"}))
            self.assertEqual({"type": "command"}, await replacement.outbox.get())
            self.assertFalse(await registry.send("pi-missing", {"type": "command"}))

        asyncio.run(scenario())

    def test_full_outbox_is_bounded_and_disconnect_takes_priority(self):
        async def scenario():
            registry = AgentRegistry()
            connection = AgentConnection("pi")
            await registry.register(connection)
            for _ in range(connection.outbox.maxsize):
                self.assertTrue(await registry.send("pi", {"type": "command"}))
            self.assertFalse(await registry.send("pi", {"type": "command"}))
            self.assertEqual(256, connection.outbox.qsize())
            self.assertTrue(await registry.disconnect("pi", "revoked"))
            self.assertEqual(1, connection.outbox.qsize())
            self.assertEqual({"type": "disconnect", "reason": "revoked"}, await connection.outbox.get())
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
