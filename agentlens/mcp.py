from __future__ import annotations

import json
import os
import sys

from . import __version__, compare, diagnose, lceda, report, trace, verify

PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "agentlens_doctor",
        "description": "Check that the lceda-pro CLI bridge is reachable (connected/versionMatch).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "agentlens_snapshot",
        "description": "Hash every file in an .eprj3 project folder (sha256) and return the snapshot.",
        "inputSchema": {
            "type": "object",
            "properties": {"project": {"type": "string", "description": "Path to the project folder or .eprj3 file"}},
            "required": ["project"],
        },
    },
    {
        "name": "agentlens_verify",
        "description": "Deterministic verifier suite: format validate + netlist rebuild (lceda-pro open+invoke) + optional baseline netlist diff. Returns PASS/FAIL/INCONCLUSIVE/ERROR with evidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string"},
                "baseline_netlist": {"type": "string", "description": "Path to a baseline netlist.json"},
                "strict": {"type": "boolean", "description": "Run format validate without --lenient"},
                "no_format": {"type": "boolean"},
                "no_netlist": {"type": "boolean"},
            },
            "required": ["project"],
        },
    },
    {
        "name": "agentlens_diagnose",
        "description": "Diagnose a recorded run (trace.jsonl): first-bad-step, process anti-patterns, failure taxonomy, suggestions, evidence integrity.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run": {"type": "string", "description": "Run directory containing trace.jsonl"},
                "check_files": {"type": "boolean", "description": "Verify artifact hashes and project snapshot (default true)"},
            },
            "required": ["run"],
        },
    },
    {
        "name": "agentlens_compare",
        "description": "A/B compare two recorded runs: final status, first-pass, drift, failures, anti-patterns, score and next-step suggestions.",
        "inputSchema": {
            "type": "object",
            "properties": {"run_a": {"type": "string"}, "run_b": {"type": "string"}},
            "required": ["run_a", "run_b"],
        },
    },
    {
        "name": "agentlens_report",
        "description": "Render a deterministic report (markdown/html/json) for a recorded run.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "run": {"type": "string"},
                "format": {"type": "string", "enum": ["markdown", "html", "json"], "default": "markdown"},
            },
            "required": ["run"],
        },
    },
    {
        "name": "agentlens_drift",
        "description": "N-way netlist stability: list pins that get different nets across netlist.json files.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "netlists": {"type": "array", "items": {"type": "string"}, "description": "Paths to agentlens netlist.json files"},
            },
            "required": ["netlists"],
        },
    },
]


class ToolError(RuntimeError):
    pass


def _load_netlists(paths: list[str]) -> list[dict]:
    from . import netlist as netlist_mod

    out = []
    for p in paths:
        with open(p, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or "pins" not in data or "nets" not in data:
            raise ToolError(f"not an agentlens netlist: {p}")
        out.append(data)
    return out


def call_tool(name: str, args: dict, cli: str | None = None) -> dict:
    args = args or {}
    if name == "agentlens_doctor":
        exe = lceda.find_cli(cli)
        return {"cli": exe, "doctor": lceda.doctor(exe)["doctor"]}
    if name == "agentlens_snapshot":
        project = args.get("project")
        if not project:
            raise ToolError("project is required")
        files = trace.snapshot_project(project)
        return {"format": "agentlens-snapshot-v1", "project": os.path.basename(os.path.abspath(project)), "files": files}
    if name == "agentlens_verify":
        project = args.get("project")
        if not project:
            raise ToolError("project is required")
        exe = lceda.find_cli(cli)
        baseline = _load_netlists([args["baseline_netlist"]])[0] if args.get("baseline_netlist") else None
        rep, nl = verify.verify_project(
            exe,
            project,
            baseline=baseline,
            lenient=not bool(args.get("strict")),
            do_format=not bool(args.get("no_format")),
            do_netlist=not bool(args.get("no_netlist")),
        )
        return {"report": rep, "netlist_stats": (nl or {}).get("stats") if nl else None, "exit_code": verify.exit_code_for(rep["status"])}
    if name == "agentlens_diagnose":
        run = args.get("run")
        if not run:
            raise ToolError("run is required")
        dg = diagnose.diagnose_run(run, check_files=bool(args.get("check_files", True)))
        return {"diagnosis": dg, "exit_code": diagnose.exit_code_for(dg)}
    if name == "agentlens_compare":
        if not args.get("run_a") or not args.get("run_b"):
            raise ToolError("run_a and run_b are required")
        cmp = compare.compare_runs(args["run_a"], args["run_b"])
        cmp["markdown"] = compare.render_compare_markdown(cmp)
        return cmp
    if name == "agentlens_report":
        run = args.get("run")
        if not run:
            raise ToolError("run is required")
        rep = report.build_report(run)
        fmt = (args.get("format") or "markdown").lower()
        if fmt in ("md", "markdown"):
            return {"format": "markdown", "text": report.render_markdown(rep)}
        if fmt == "html":
            return {"format": "html", "text": report.render_html(rep)}
        if fmt == "json":
            return {"format": "json", "report": rep}
        raise ToolError(f"unsupported report format: {fmt}")
    if name == "agentlens_drift":
        paths = args.get("netlists")
        if not isinstance(paths, list) or not paths:
            raise ToolError("netlists must be a non-empty list of paths")
        from . import netlist as netlist_mod

        d = netlist_mod.drift(_load_netlists(paths))
        return {"drift": d, "exit_code": 0 if d["unstable_count"] == 0 else 1}
    raise ToolError(f"unknown tool: {name}")


def handle_message(msg: dict, cli: str | None = None) -> dict | None:
    if not isinstance(msg, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method = msg.get("method")
    msg_id = msg.get("id")
    is_notification = "id" not in msg
    params = msg.get("params") or {}

    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "agentlens", "version": __version__},
            "instructions": "AgentLens: observe -> verify -> diagnose -> iterate for EasyEDA Pro (.eprj3) hardware design runs. Verify artifacts with lceda-pro before claiming completion.",
        }
        return None if is_notification else {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if method == "notifications/initialized" or method == "initialized":
        return None
    if method == "ping":
        return None if is_notification else {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return None if is_notification else {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            result = call_tool(name, args, cli=cli)
            payload = {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True)}], "isError": False}
        except Exception as exc:
            payload = {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True}
        return None if is_notification else {"jsonrpc": "2.0", "id": msg_id, "result": payload}
    if method in ("resources/list", "prompts/list"):
        key = "resources" if method == "resources/list" else "prompts"
        return None if is_notification else {"jsonrpc": "2.0", "id": msg_id, "result": {key: []}}
    if is_notification:
        return None
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def _iter_messages(stream):
    while True:
        line = stream.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith("content-length:"):
            try:
                length = int(stripped.split(":", 1)[1].strip())
            except ValueError:
                continue
            while True:
                hdr = stream.readline()
                if not hdr or not hdr.strip():
                    break
            body = stream.read(length)
            if body:
                yield body
            continue
        yield stripped


def serve(instream=None, outstream=None, cli: str | None = None) -> int:
    instream = instream or sys.stdin
    outstream = outstream or sys.stdout
    for stream in (instream, outstream):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    for raw in _iter_messages(instream):
        try:
            msg = json.loads(raw)
        except Exception:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            outstream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            outstream.flush()
            continue
        resp = handle_message(msg, cli=cli)
        if resp is not None:
            outstream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            outstream.flush()
    return 0
