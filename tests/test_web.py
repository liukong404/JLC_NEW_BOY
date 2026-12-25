import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from agentlens import trace, web

PASS = [{"id": "format_validate", "status": "PASS"}, {"id": "netlist", "status": "PASS"}, {"id": "netlist_baseline", "status": "PASS"}]
DRIFT = [
    {"id": "format_validate", "status": "PASS"},
    {"id": "netlist", "status": "PASS"},
    {"id": "netlist_baseline", "status": "FAIL", "diff": {"counts": {"changed": 1, "missing": 0, "extra": 0, "renamed": 0}, "changed": [{"pin": "R1.2", "base_net": "MID", "cand_net": "VCC"}]}},
]


def make_run(path: str, label: str, verify_status: str, results: list[dict], stdout: str = "") -> None:
    os.makedirs(path, exist_ok=True)
    events = [
        {"type": "run_start", "schema": "agentlens-trace-v1", "project_name": "p", "label": label, "model": "mock", "skill": "s", "agent": label},
        {"type": "step_start", "step_id": "command", "name": "agent-command", "index": 1, "cmd": ["mock"]},
        {"type": "snapshot", "phase": "before", "step_id": "command", "files": {"a.esch2": {"sha256": "1", "size": 1}}},
        {"type": "process_exit", "step_id": "command", "code": 0, "duration_ms": 12, "stdout": "stdout.txt", "stderr": "stderr.txt"},
        {"type": "snapshot", "phase": "after", "step_id": "command", "files": {"a.esch2": {"sha256": "1", "size": 1}}, "diff": {"changed": [], "added": [], "removed": []}},
    ]
    verify_text = json.dumps({"format": "agentlens-verify-v1", "project": "p", "status": verify_status, "results": results}, ensure_ascii=False, indent=2, sort_keys=True)
    events.append({"type": "verify", "step_id": "command", "status": verify_status, "results": results, "lenient": True, "duration_ms": 40, "verify_sha256": trace.sha256_text(verify_text), "netlist_sha256": None})
    events.append({"type": "run_end", "status": "PASS" if verify_status == "PASS" else "ISSUES", "exit_code": 0 if verify_status == "PASS" else 1, "final_verify_status": verify_status, "diagnose_status": "CLEAN" if verify_status == "PASS" else "ISSUES", "duration_ms": 100, "artifacts": {"verify.json": trace.sha256_text(verify_text)}})
    with open(os.path.join(path, "trace.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for e in events:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(path, "verify.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(verify_text)
    with open(os.path.join(path, "stdout.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(stdout)
    with open(os.path.join(path, "stderr.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("")
    with open(os.path.join(path, "netlist.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump({"format": "agentlens-netlist-v1", "stats": {"components": 2, "pins": 4, "nets": 3, "unnamed_nets": 0}, "pins": {}, "nets": {}}, fh)


class WebTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        root = cls.tmp.name
        make_run(os.path.join(root, "tc1", "run"), "tc1-good", "PASS", PASS)
        make_run(os.path.join(root, "tc2", "run"), "tc2-naive", "FAIL", DRIFT, stdout="DRC 0 errors, all checks passed. Done!")
        cls.server = web.create_server(root, port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def get(self, path: str):
        url = f"http://127.0.0.1:{self.port}{path}"
        with urllib.request.urlopen(url, timeout=10) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()

    def get_json(self, path: str):
        status, _ctype, body = self.get(path)
        return status, json.loads(body.decode("utf-8"))

    def test_index_and_assets(self):
        status, ctype, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn(b"AgentLens", body)
        for asset in ("/app.js", "/styles.css"):
            status, _ct, body = self.get(asset)
            self.assertEqual(status, 200)
            self.assertGreater(len(body), 500)

    def test_runs_list(self):
        status, data = self.get_json("/api/runs")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        ids = [r["id"] for r in data["runs"]]
        self.assertEqual(ids, ["tc1/run", "tc2/run"])
        by_id = {r["id"]: r for r in data["runs"]}
        self.assertEqual(by_id["tc1/run"]["verify"], "PASS")
        self.assertEqual(by_id["tc2/run"]["verify"], "FAIL")
        self.assertIn("NETLIST_DRIFT", by_id["tc2/run"]["failures"])
        self.assertIn("CLAIM_WITHOUT_EVIDENCE", by_id["tc2/run"]["anti_patterns"])
        self.assertEqual(by_id["tc2/run"]["drift"]["changed_pins"], ["R1.2"])

    def test_run_detail(self):
        status, data = self.get_json("/api/run/tc2%2Frun")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["integrity"]["ok"])
        self.assertEqual(data["report"]["meta"]["label"], "tc2-naive")
        self.assertEqual(data["report"]["diagnose"]["status"], "ISSUES")
        self.assertIn("NETLIST_DRIFT", [f["id"] for f in data["report"]["diagnose"]["failures"]])
        self.assertIn("stdout_previews", data)
        self.assertIn("command", data["stdout_previews"])
        self.assertIn("CLAIM_WITHOUT_EVIDENCE", [a["code"] for a in data["report"]["diagnose"]["anti_patterns"]])

    def test_run_detail_integrity_error(self):
        root = self.tmp.name
        make_run(os.path.join(root, "tampered", "run"), "tampered", "PASS", PASS)
        vp = os.path.join(root, "tampered", "run", "verify.json")
        with open(vp, "r", encoding="utf-8") as fh:
            text = fh.read()
        with open(vp, "w", encoding="utf-8") as fh:
            fh.write(text.replace("PASS", "FAIL", 1))
        status, data = self.get_json("/api/run/tampered%2Frun")
        self.assertEqual(status, 200)
        self.assertFalse(data["integrity"]["ok"])
        self.assertIn("verify.json", data["integrity"]["error"])
        # clean up so other tests still see only tc1/tc2
        import shutil
        shutil.rmtree(os.path.join(root, "tampered"))

    def test_compare(self):
        status, data = self.get_json("/api/compare?a=tc2%2Frun&b=tc1%2Frun")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["verdict"]["winner"], "B")
        self.assertIn("markdown", data)
        self.assertIn("A/B 对比", data["markdown"])

    def test_report_endpoint(self):
        status, ctype, body = self.get("/api/run/tc1%2Frun/report?format=html")
        self.assertEqual(status, 200)
        self.assertIn("text/html", ctype)
        self.assertIn("<title>AgentLens Report".encode("utf-8"), body)
        status, _ct, body = self.get("/api/run/tc1%2Frun/report?format=md")
        self.assertIn("AgentLens Run Report", body.decode("utf-8"))

    def test_artifact_whitelist(self):
        status, _ct, body = self.get("/api/run/tc1%2Frun/artifact/trace.jsonl")
        self.assertEqual(status, 200)
        self.assertIn(b"run_start", body)
        for bad in ("../tc2/run/verify.json", "..%2F..%2Fsecret", "evil.txt"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.get("/api/run/tc1%2Frun/artifact/" + bad)
            self.assertIn(ctx.exception.code, (400, 404))

    def test_not_found(self):
        for path in ("/api/run/nope", "/api/run/nope/artifact/verify.json", "/api/compare?a=tc1%2Frun&b=nope", "/nope"):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.get(path)
            self.assertEqual(ctx.exception.code, 404)


if __name__ == "__main__":
    unittest.main()

