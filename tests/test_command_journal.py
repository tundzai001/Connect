import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "45.117.179.125"))

from agent.agent import CommandJournal


class CommandJournalTests(unittest.TestCase):
    def test_entries_survive_restart_and_are_bounded(self):
        path = Path.cwd() / "tests" / ".command-journal-test.json"
        path.unlink(missing_ok=True)
        try:
            journal = CommandJournal(path, limit=2)
            journal.add("one")
            journal.add("two")
            journal.add("three")
            restored = CommandJournal(path, limit=2)
            self.assertFalse(restored.seen("one"))
            self.assertTrue(restored.seen("two"))
            self.assertTrue(restored.seen("three"))
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
