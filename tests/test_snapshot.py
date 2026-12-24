import os
import tempfile
import unittest

from agentlens import trace


class SnapshotTests(unittest.TestCase):
    def test_snapshot_and_diff(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "sch"))
            with open(os.path.join(d, "sch", "P1.esch2"), "w", encoding="utf-8") as fh:
                fh.write("a")
            with open(os.path.join(d, "board.eprj3"), "w", encoding="utf-8") as fh:
                fh.write("{}")
            before = trace.snapshot_project(d)
            self.assertIn("sch/P1.esch2", before)
            self.assertEqual(len(before), 2)

            with open(os.path.join(d, "sch", "P1.esch2"), "w", encoding="utf-8") as fh:
                fh.write("b")
            with open(os.path.join(d, "new.txt"), "w", encoding="utf-8") as fh:
                fh.write("x")
            os.remove(os.path.join(d, "board.eprj3"))
            after = trace.snapshot_project(d)
            diff = trace.snapshot_diff(before, after)
            self.assertEqual(diff["changed"], ["sch/P1.esch2"])
            self.assertEqual(diff["added"], ["new.txt"])
            self.assertEqual(diff["removed"], ["board.eprj3"])


if __name__ == "__main__":
    unittest.main()
