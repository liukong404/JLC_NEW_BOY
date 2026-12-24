import json
import os
import tempfile
import unittest
from unittest import mock

from agentlens import diagnose, runner, trace


def _fake_verify(cli, project, baseline=None, lenient=True, do_format=True, do_netlist=True):
    broken = os.path.exists(os.path.join(project, "broken.txt"))
    if broken:
        results = [
            {"id": "format_validate", "status": "PASS"},
            {"id": "netlist", "status": "PASS"},
            {"id": "netlist_baseline", "status": "FAIL", "diff": {"counts": {"changed": 1, "missing": 0, "extra": 0, "renamed": 0}, "changed": [{"pin": "R1.2", "base_net": "MID", "cand_net": "VCC"}]}},
        ]
        return {"format": "agentlens-verify-v1", "project": "p", "status": "FAIL", "results": results}, {"stats": {"components": 1, "pins": 2, "nets": 1}, "pins": {}, "nets": {}}
    results = [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}]
    if baseline is not None:
        results.append({"id": "netlist_baseline", "status": "PASS", "diff": {"counts": {"changed": 0, "missing": 0, "extra": 0, "renamed": 0}, "changed": []}})
    return {"format": "agentlens-verify-v1", "project": "p", "status": "PASS", "results": results}, {"stats": {"components": 1, "pins": 2, "nets": 1}, "pins": {}, "nets": {}}


class RunnerTests(unittest.TestCase):
    def test_normalize_steps(self):
        steps = runner.normalize_steps([{"id": "a b", "cmd": ["echo", "hi"]}, {"id": "a-b", "cmd": "echo ok"}])
        self.assertEqual(steps[0]["id"], "a-b")
        self.assertEqual(steps[1]["id"], "a-b-2")
        self.assertIsInstance(steps[1]["cmd"], list)
        with self.assertRaises(ValueError):
            runner.normalize_steps([])

    def test_load_plan(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "plan.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"name": "demo", "agent": "mock-v1", "steps": [{"id": "one", "cmd": ["{python}", "-c", "print(1)"]}]}, fh)
            plan = runner.load_plan(p)
            self.assertEqual(plan["name"], "demo")
            self.assertEqual(plan["agent"], "mock-v1")
            self.assertEqual(plan["steps"][0]["cmd"][0], "{python}")

    def test_execute_steps_two_steps_clean(self):
        with tempfile.TemporaryDirectory() as d:
            project = os.path.join(d, "proj")
            os.makedirs(project)
            with open(os.path.join(project, "board.eprj3"), "w", encoding="utf-8") as fh:
                fh.write("v1")
            run_dir = os.path.join(d, "run")
            steps = [
                {"id": "one", "name": "first", "cmd": ["{python}", "-c", "print('hello')"]},
                {"id": "two", "name": "second", "cmd": ["{python}", "-c", "import os; open(os.path.join(os.environ['AGENTLENS_PROJECT'],'note.txt'),'w').write('x')"]},
            ]
            with mock.patch("agentlens.verify.verify_project", side_effect=_fake_verify):
                res = runner.execute_steps(run_dir, project, steps, "fake-cli", baseline={"pins": {}, "nets": {}}, baseline_source="test")
            self.assertEqual(res["exit_code"], 0)
            self.assertEqual(res["diagnose"]["status"], "CLEAN")
            self.assertEqual(len(res["steps"]), 2)
            events = trace.read_trace(run_dir)
            types = [e["type"] for e in events]
            self.assertEqual(types.count("step_start"), 2)
            self.assertEqual(types.count("verify"), 2)
            self.assertEqual(types[-1], "run_end")
            self.assertTrue(os.path.exists(os.path.join(run_dir, "stdout.one.txt")))
            self.assertTrue(os.path.exists(os.path.join(run_dir, "stdout.two.txt")))
            self.assertEqual(trace.read_trace(run_dir)[0]["schema"], "agentlens-trace-v1")
            diag = diagnose.diagnose_run(run_dir)
            self.assertEqual(diag["status"], "CLEAN")
            self.assertEqual([s["step"] for s in diag["steps"]], ["one", "two"])
            self.assertEqual(diag["changed_files"], ["note.txt"])

    def test_execute_steps_first_bad_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            project = os.path.join(d, "proj")
            os.makedirs(project)
            with open(os.path.join(project, "board.eprj3"), "w", encoding="utf-8") as fh:
                fh.write("v1")
            run_dir = os.path.join(d, "run")
            steps = [
                {"id": "good", "cmd": ["{python}", "-c", "print('ok')"]},
                {"id": "bad", "cmd": ["{python}", "-c", "import os; open(os.path.join(os.environ['AGENTLENS_PROJECT'],'broken.txt'),'w').write('x')"]},
                {"id": "never", "cmd": ["{python}", "-c", "print('should not run')"]},
            ]
            with mock.patch("agentlens.verify.verify_project", side_effect=_fake_verify):
                res = runner.execute_steps(run_dir, project, steps, "fake-cli", baseline={"pins": {}, "nets": {}}, stop_on_fail=True)
            self.assertEqual(res["exit_code"], 1)
            self.assertTrue(res["stopped_early"])
            diag = res["diagnose"]
            self.assertEqual(diag["first_bad_step"]["step"], "bad")
            self.assertFalse(diag["recovered"])
            self.assertEqual(diag["status"], "ISSUES")
            self.assertEqual([s["step"] for s in diag["steps"]], ["good", "bad"])
            self.assertEqual(diag["failures"][0]["id"], "NETLIST_DRIFT")

    def test_refuses_existing_trace(self):
        with tempfile.TemporaryDirectory() as d:
            project = os.path.join(d, "proj")
            os.makedirs(project)
            run_dir = os.path.join(d, "run")
            os.makedirs(run_dir)
            with open(os.path.join(run_dir, "trace.jsonl"), "w", encoding="utf-8") as fh:
                fh.write("{}\n")
            with self.assertRaises(ValueError):
                with mock.patch("agentlens.verify.verify_project", side_effect=_fake_verify):
                    runner.execute_steps(run_dir, project, [{"id": "x", "cmd": ["{python}", "-c", "print(1)"]}], "fake-cli")


if __name__ == "__main__":
    unittest.main()
