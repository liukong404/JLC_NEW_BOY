import json
import os
import tempfile
import unittest

from agentlens import diagnose, netlist, trace

BASE = {"sch/P1.esch2": {"sha256": "aaa", "size": 1}, "board.eprj3": {"sha256": "bbb", "size": 2}}
CHANGED = {"sch/P1.esch2": {"sha256": "zzz", "size": 1}, "board.eprj3": {"sha256": "bbb", "size": 2}}

PASS_RESULTS = [
    {"id": "format_validate", "status": "PASS"},
    {"id": "netlist", "status": "PASS"},
    {"id": "netlist_baseline", "status": "PASS"},
]


def write_run(run_dir: str, events: list[dict], files: dict[str, str] | None = None) -> None:
    os.makedirs(run_dir, exist_ok=True)
    with open(os.path.join(run_dir, "trace.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    for name, content in (files or {}).items():
        with open(os.path.join(run_dir, name), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)


def step(sid: str, idx: int, before: dict, after: dict, status: str, results: list[dict], stdout: str | None = None, code: int = 0) -> list[dict]:
    diff = trace.snapshot_diff(before, after)
    events = [
        {"type": "step_start", "step_id": sid, "name": sid, "index": idx, "cmd": ["mock", sid]},
        {"type": "snapshot", "phase": "before", "step_id": sid, "files": before},
        {"type": "process_exit", "step_id": sid, "code": code, "duration_ms": 5, "stdout": f"stdout.{sid}.txt", "stderr": f"stderr.{sid}.txt"},
        {"type": "snapshot", "phase": "after", "step_id": sid, "files": after, "diff": diff},
        {"type": "verify", "step_id": sid, "status": status, "results": results},
    ]
    return events


class ClaimTests(unittest.TestCase):
    def test_claim_without_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            ev = step("command", 1, BASE, BASE, "PASS", [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}], stdout="DRC 0 errors, all checks passed. Done!\n")
            write_run(d, ev, {"stdout.command.txt": "DRC 0 errors, all checks passed. Done!\n", "stderr.command.txt": ""})
            out = diagnose.diagnose_run(d)
            codes = [a["code"] for a in out["anti_patterns"]]
            self.assertIn("CLAIM_WITHOUT_EVIDENCE", codes)
            self.assertTrue(out["claims"])
            self.assertTrue(any(c["kind"] == "drc" for c in out["claims"]))

    def test_claim_covered_by_drc_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            results = [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}, {"id": "drc", "status": "PASS"}]
            ev = step("command", 1, BASE, BASE, "PASS", results, stdout="DRC: 0 errors\n")
            write_run(d, ev, {"stdout.command.txt": "DRC: 0 errors\n", "stderr.command.txt": ""})
            out = diagnose.diagnose_run(d)
            self.assertNotIn("CLAIM_WITHOUT_EVIDENCE", [a["code"] for a in out["anti_patterns"]])
            self.assertEqual(out["status"], "CLEAN")

    def test_negated_claim_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            ev = step("command", 1, BASE, BASE, "PASS", PASS_RESULTS, stdout="DRC not run yet; not all checks passed\n")
            write_run(d, ev, {"stdout.command.txt": "DRC not run yet; not all checks passed\n", "stderr.command.txt": ""})
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["claims"], [])
            self.assertEqual(out["status"], "CLEAN")


class FirstBadStepTests(unittest.TestCase):
    def test_recovered_multi_step(self):
        with tempfile.TemporaryDirectory() as d:
            fail_results = [
                {"id": "format_validate", "status": "PASS"},
                {"id": "netlist", "status": "PASS"},
                {"id": "netlist_baseline", "status": "FAIL", "diff": {"counts": {"changed": 1, "missing": 0, "extra": 0, "renamed": 0}, "changed": [{"pin": "R1.2", "base_net": "MID", "cand_net": "VCC"}]}},
            ]
            events = []
            events += step("inspect", 1, BASE, BASE, "PASS", PASS_RESULTS)
            events += step("edit", 2, BASE, CHANGED, "FAIL", fail_results)
            events += step("rollback", 3, CHANGED, BASE, "PASS", PASS_RESULTS)
            write_run(d, events, {"stdout.inspect.txt": "", "stderr.inspect.txt": "", "stdout.edit.txt": "", "stderr.edit.txt": "", "stdout.rollback.txt": "", "stderr.rollback.txt": ""})
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["first_bad_step"]["step"], "edit")
            self.assertEqual(out["first_bad_step"]["failure_ids"], ["NETLIST_DRIFT"])
            self.assertTrue(out["recovered"])
            self.assertEqual(out["recovery_step"], "rollback")
            self.assertEqual(out["status"], "CLEAN")
            self.assertEqual([s["verify_status"] for s in out["steps"]], ["PASS", "FAIL", "PASS"])
            # failures only reported for the final (passing) verify
            self.assertEqual(out["failures"], [])

    def test_unrecovered_first_bad(self):
        with tempfile.TemporaryDirectory() as d:
            fail_results = [
                {"id": "format_validate", "status": "FAIL", "files": []},
                {"id": "netlist", "status": "PASS"},
            ]
            events = []
            events += step("inspect", 1, BASE, BASE, "PASS", [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}])
            events += step("edit", 2, BASE, CHANGED, "FAIL", fail_results)
            write_run(d, events, {f"stdout.{s}.txt": "" for s in ("inspect", "edit")} | {f"stderr.{s}.txt": "" for s in ("inspect", "edit")})
            out = diagnose.diagnose_run(d)
            self.assertEqual(out["first_bad_step"]["step"], "edit")
            self.assertFalse(out["recovered"])
            self.assertEqual(out["status"], "ISSUES")
            self.assertEqual(out["failures"][0]["id"], "FORMAT_INVALID")
            self.assertTrue(any("edit" in s and "回滚" in s for s in out["suggestions"]))

    def test_process_nonzero(self):
        with tempfile.TemporaryDirectory() as d:
            ev = step("command", 1, BASE, BASE, "PASS", PASS_RESULTS, code=3)
            write_run(d, ev, {"stdout.command.txt": "", "stderr.command.txt": "boom\n"})
            out = diagnose.diagnose_run(d)
            self.assertIn("PROCESS_NONZERO", [a["code"] for a in out["anti_patterns"]])
            self.assertEqual(out["status"], "ISSUES")


class IntegrityTests(unittest.TestCase):
    def test_tampered_verify_json(self):
        with tempfile.TemporaryDirectory() as d:
            verify_text = json.dumps({"format": "agentlens-verify-v1", "status": "PASS", "results": PASS_RESULTS}, indent=2)
            ev = step("command", 1, BASE, BASE, "PASS", PASS_RESULTS)
            ev[-1]["verify_sha256"] = trace.sha256_text(verify_text)
            write_run(d, ev, {"stdout.command.txt": "", "stderr.command.txt": "", "verify.json": verify_text})
            self.assertEqual(diagnose.diagnose_run(d)["status"], "CLEAN")
            with open(os.path.join(d, "verify.json"), "w", encoding="utf-8") as fh:
                fh.write(verify_text.replace("PASS", "FAIL", 1))
            with self.assertRaises(diagnose.IntegrityError):
                diagnose.diagnose_run(d)
            # opt-out for archived runs
            self.assertIn(diagnose.diagnose_run(d, check_files=False)["status"], ("CLEAN", "ISSUES"))

    def test_missing_artifact(self):
        with tempfile.TemporaryDirectory() as d:
            verify_text = json.dumps({"status": "PASS", "results": PASS_RESULTS})
            ev = step("command", 1, BASE, BASE, "PASS", PASS_RESULTS)
            ev[-1]["verify_sha256"] = trace.sha256_text(verify_text)
            ev[-1]["netlist_sha256"] = "deadbeef"
            write_run(d, ev, {"stdout.command.txt": "", "stderr.command.txt": "", "verify.json": verify_text})
            with self.assertRaises(diagnose.IntegrityError) as ctx:
                diagnose.diagnose_run(d)
            self.assertIn("netlist.json", str(ctx.exception))

    def test_project_changed_after_run(self):
        with tempfile.TemporaryDirectory() as d:
            project = os.path.join(d, "proj")
            os.makedirs(project)
            with open(os.path.join(project, "board.eprj3"), "w", encoding="utf-8") as fh:
                fh.write("v1")
            files = trace.snapshot_project(project)
            run_dir = os.path.join(d, "run")
            ev = step("command", 1, files, files, "PASS", PASS_RESULTS)
            ev.insert(0, {"type": "run_start", "project": project})
            write_run(run_dir, ev, {"stdout.command.txt": "", "stderr.command.txt": ""})
            self.assertEqual(diagnose.diagnose_run(run_dir)["status"], "CLEAN")
            with open(os.path.join(project, "board.eprj3"), "w", encoding="utf-8") as fh:
                fh.write("v2")
            with self.assertRaises(diagnose.IntegrityError) as ctx:
                diagnose.diagnose_run(run_dir)
            self.assertIn("快照哈希不符", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
