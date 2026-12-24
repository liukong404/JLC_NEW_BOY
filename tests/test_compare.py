import json
import os
import tempfile
import unittest

from agentlens import compare, diagnose, report, trace


def make_netlist(pin_net: dict[str, str]) -> dict:
    pins = []
    for key, net in pin_net.items():
        ref, pin = key.split(".", 1)
        pins.append({"refdes": ref, "pin": pin, "pinName": "", "net": net})
    from agentlens import netlist as nl

    return nl.canonicalize({"pages": [{"name": "P1", "pins": pins}]})


def write_trace_run(run_dir: str, *, label: str, steps: list[dict], changed_before: dict | None = None, changed_after: dict | None = None, stdout: str = "") -> None:
    os.makedirs(run_dir, exist_ok=True)
    events = [{"type": "run_start", "label": label, "model": "mock", "skill": "none", "agent": label, "project_name": "p"}]
    for i, s in enumerate(steps, 1):
        sid = s["id"]
        events.append({"type": "step_start", "step_id": sid, "name": sid, "index": i, "cmd": ["mock"]})
        before = changed_before if (s.get("changed") and changed_before is not None) else {"a.esch2": {"sha256": "1", "size": 1}}
        after = changed_after if (s.get("changed") and changed_after is not None) else before
        events.append({"type": "snapshot", "phase": "before", "step_id": sid, "files": before})
        events.append({"type": "process_exit", "step_id": sid, "code": 0, "duration_ms": s.get("ms", 10), "stdout": f"stdout.{sid}.txt", "stderr": f"stderr.{sid}.txt"})
        events.append({"type": "snapshot", "phase": "after", "step_id": sid, "files": after, "diff": trace.snapshot_diff(before, after)})
        events.append({"type": "verify", "step_id": sid, "status": s["verify_status"], "results": s["results"], "duration_ms": s.get("verify_ms", 50)})
        with open(os.path.join(run_dir, f"stdout.{sid}.txt"), "w", encoding="utf-8") as fh:
            fh.write(stdout)
        with open(os.path.join(run_dir, f"stderr.{sid}.txt"), "w", encoding="utf-8") as fh:
            fh.write("")
    with open(os.path.join(run_dir, "trace.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")


PASS = [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}, {"id": "netlist_baseline", "status": "PASS"}]
DRIFT = [
    {"id": "format_validate", "status": "PASS"},
    {"id": "netlist", "status": "PASS"},
    {"id": "netlist_baseline", "status": "FAIL", "diff": {"counts": {"changed": 2, "missing": 0, "extra": 0, "renamed": 0}, "changed": [{"pin": "R1.2", "base_net": "MID", "cand_net": "VCC"}, {"pin": "R2.1", "base_net": "MID", "cand_net": "VCC"}]}},
]


class CompareTests(unittest.TestCase):
    def test_a_fails_b_passes(self):
        with tempfile.TemporaryDirectory() as d:
            ra, rb = os.path.join(d, "a"), os.path.join(d, "b")
            write_trace_run(ra, label="A-naive", steps=[{"id": "fix", "verify_status": "FAIL", "results": DRIFT, "changed": True}], changed_before={"a.esch2": {"sha256": "1", "size": 1}}, changed_after={"a.esch2": {"sha256": "2", "size": 1}}, stdout="DRC 0 errors, all checks passed. Done!\n")
            write_trace_run(rb, label="B-careful", steps=[{"id": "fix", "verify_status": "PASS", "results": PASS}])
            cmp = compare.compare_runs(ra, rb)
            self.assertEqual(cmp["verdict"]["winner"], "B")
            self.assertGreater(cmp["verdict"]["score_b"], cmp["verdict"]["score_a"])
            self.assertEqual(cmp["deltas"]["drift_pins"], -2)
            self.assertEqual(cmp["a"]["drift"]["total"], 2)
            self.assertEqual(cmp["b"]["drift"]["total"], 0)
            self.assertIn("CLAIM_WITHOUT_EVIDENCE", cmp["a"]["anti_patterns"])
            self.assertTrue(cmp["suggestions"])
            md = compare.render_compare_markdown(cmp)
            self.assertIn("A/B 对比", md)
            self.assertIn("B", md)

    def test_recovered_run_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            r = os.path.join(d, "r")
            write_trace_run(r, label="iter", steps=[
                {"id": "inspect", "verify_status": "PASS", "results": PASS},
                {"id": "edit", "verify_status": "FAIL", "results": DRIFT, "changed": True},
                {"id": "rollback", "verify_status": "PASS", "results": PASS, "changed": True},
            ], changed_before={"a.esch2": {"sha256": "1", "size": 1}}, changed_after={"a.esch2": {"sha256": "2", "size": 1}})
            m = compare.run_metrics(r)
            self.assertTrue(m["first_pass"])
            self.assertEqual(m["iterations_to_pass"], 1)
            self.assertEqual(m["first_bad_step"], "edit")
            self.assertTrue(m["recovered"])
            self.assertEqual(m["recovery_step"], "rollback")
            self.assertAlmostEqual(m["pass_rate"], 2 / 3, places=3)
            self.assertEqual(m["verified_steps"], 3)

    def test_report_rendering(self):
        with tempfile.TemporaryDirectory() as d:
            r = os.path.join(d, "run")
            write_trace_run(r, label="rep", steps=[{"id": "fix", "verify_status": "FAIL", "results": DRIFT, "changed": True}], changed_before={"a.esch2": {"sha256": "1", "size": 1}}, changed_after={"a.esch2": {"sha256": "2", "size": 1}})
            rep = report.build_report(r)
            md = report.render_markdown(rep)
            html = report.render_html(rep)
            js = report.render_json(rep)
            self.assertIn("AgentLens Run Report", md)
            self.assertIn("NETLIST_DRIFT", md)
            self.assertIn("<!doctype html>", html)
            self.assertIn("<title>AgentLens Report", html)
            self.assertEqual(json.loads(js)["format"], "agentlens-report-v1")
            self.assertIn("trace.jsonl", rep["artifacts"])


if __name__ == "__main__":
    unittest.main()
