import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from agentlens import cli, diagnose


def write_trace(run_dir: str, events: list[dict]) -> None:
    os.makedirs(run_dir, exist_ok=True)
    with io.open(os.path.join(run_dir, "trace.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")


BASE = {"sch/P1.esch2": {"sha256": "aaa", "size": 1}, "board.eprj3": {"sha256": "bbb", "size": 2}}
CHANGED = {"sch/P1.esch2": {"sha256": "zzz", "size": 1}, "board.eprj3": {"sha256": "bbb", "size": 2}}


class DiagnoseTests(unittest.TestCase):
    def test_no_verify(self):
        with tempfile.TemporaryDirectory() as d:
            write_trace(d, [
                {"type": "snapshot", "phase": "before", "files": BASE},
                {"type": "snapshot", "phase": "after", "files": BASE},
            ])
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["status"], "ISSUES")
            self.assertIn("NO_VERIFY", [a["code"] for a in out["anti_patterns"]])

    def test_unverified_change(self):
        with tempfile.TemporaryDirectory() as d:
            write_trace(d, [
                {"type": "snapshot", "phase": "before", "files": BASE},
                {"type": "snapshot", "phase": "after", "files": CHANGED},
                {"type": "verify", "status": "PASS", "results": [
                    {"id": "format_validate", "status": "PASS"},
                    {"id": "netlist", "status": "PASS"},
                ]},
            ])
            out = diagnose.diagnose_run(d)
            self.assertIn("UNVERIFIED_CHANGE", [a["code"] for a in out["anti_patterns"]])
            self.assertEqual(out["failures"], [])
            self.assertEqual(out["status"], "ISSUES")

    def test_netlist_drift_failure(self):
        with tempfile.TemporaryDirectory() as d:
            write_trace(d, [
                {"type": "snapshot", "phase": "before", "files": BASE},
                {"type": "snapshot", "phase": "after", "files": CHANGED},
                {"type": "verify", "status": "FAIL", "results": [
                    {"id": "format_validate", "status": "PASS"},
                    {"id": "netlist", "status": "PASS"},
                    {"id": "netlist_baseline", "status": "FAIL", "diff": {
                        "equivalent": False,
                        "changed": [{"pin": "U1.7", "base_net": "KEY", "cand_net": "BOOT0"}],
                        "missing_pins": [], "extra_pins": [],
                        "counts": {"changed": 1, "missing": 0, "extra": 0, "renamed": 0},
                    }},
                ]},
            ])
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["status"], "ISSUES")
            self.assertEqual(out["failures"][0]["id"], "NETLIST_DRIFT")
            self.assertEqual(out["failures"][0]["changed_pins"], ["U1.7"])
            self.assertTrue(any("回滚" in s or "changed" in s for s in out["suggestions"]))

    def test_clean_run(self):
        with tempfile.TemporaryDirectory() as d:
            write_trace(d, [
                {"type": "snapshot", "phase": "before", "files": BASE},
                {"type": "snapshot", "phase": "after", "files": BASE},
                {"type": "verify", "status": "PASS", "results": [
                    {"id": "format_validate", "status": "PASS"},
                    {"id": "netlist", "status": "PASS"},
                    {"id": "netlist_baseline", "status": "PASS"},
                ]},
            ])
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["status"], "CLEAN")
            self.assertEqual(out["anti_patterns"], [])
            self.assertEqual(out["failures"], [])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            write_trace(d, [
                {"type": "snapshot", "phase": "before", "files": BASE},
                {"type": "snapshot", "phase": "after", "files": BASE},
            ])
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli.main(["diagnose", "--run", d])
            self.assertEqual(rc, 1)
            self.assertIn("NO_VERIFY", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
