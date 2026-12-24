import io
import json
import os
import tempfile
import unittest

from agentlens import mcp


class McpTests(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        init = mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "agentlens")
        self.assertIn("tools", init["result"]["capabilities"])
        self.assertIsNone(mcp.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = mcp.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in tools["result"]["tools"]]
        self.assertIn("agentlens_verify", names)
        self.assertIn("agentlens_diagnose", names)
        self.assertIn("agentlens_compare", names)
        for t in tools["result"]["tools"]:
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_snapshot_tool_call(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "a.txt"), "w", encoding="utf-8") as fh:
                fh.write("hello")
            resp = mcp.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "agentlens_snapshot", "arguments": {"project": d}}})
            payload = resp["result"]
            self.assertFalse(payload["isError"])
            data = json.loads(payload["content"][0]["text"])
            self.assertIn("a.txt", data["files"])

    def test_tool_error(self):
        resp = mcp.handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "agentlens_snapshot", "arguments": {}}})
        self.assertTrue(resp["result"]["isError"])

    def test_unknown_method(self):
        resp = mcp.handle_message({"jsonrpc": "2.0", "id": 5, "method": "nope"})
        self.assertEqual(resp["error"]["code"], -32601)

    def test_serve_stdio(self):
        stream = io.StringIO()
        inp = "\n".join(
            [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
                "not json",
            ]
        ) + "\n"
        mcp.serve(io.StringIO(inp), stream)
        lines = [json.loads(l) for l in stream.getvalue().splitlines() if l.strip()]
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[1]["result"], {})
        self.assertEqual(lines[2]["id"], 3)
        self.assertEqual(lines[3]["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
