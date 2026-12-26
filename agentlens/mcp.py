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
    {
        "name": "agentlens_db_query",
        "description": "Query the AgentLens SQLite index (stdlib sqlite3; files remain the evidence source). Tables: runs, run_steps, verifies, failures, anti_patterns, artifacts, handbooks, handbook_checks, knowledge_cards, skill_rules, skill_ledger, documents, search_docs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "db": {"type": "string", "description": "SQLite DB path (default: runs/agentlens.db)"},
                "table": {"type": "string"},
                "filters": {"type": "object", "description": "Column equality filters (whitelisted columns)"},
                "limit": {"type": "integer", "default": 50},
            },
            "required": ["table"],
        },
    },
    {
        "name": "agentlens_search",
        "description": "Semantic retrieval over cards/handbook checks/skill rules/failures: FTS5 trigram + deterministic hashed n-gram vectors (hybrid). Manual hits return doc/page/section/quote + hashes and are re-verified by the verbatim citation gate.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "db": {"type": "string", "description": "SQLite DB path (default: runs/agentlens.db)"},
                "kind": {"type": "string", "enum": ["card", "handbook_check", "skill_rule", "run", "failure", "anti_pattern"]},
                "top_k": {"type": "integer", "default": 5},
                "mode": {"type": "string", "enum": ["hybrid", "fts", "vector"], "default": "hybrid"},
                "root": {"type": "string", "description": "Project root for citation re-verification (default: cwd)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "agentlens_propose_rule",
        "description": "Recall candidate manual cards for a failure code and gate the proposed rule: verbatim citation gate + regression gate (fail-closed). Recall only proposes; adoption still goes through `skill evolve`.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string"},
                "query": {"type": "string"},
                "db": {"type": "string"},
                "cards": {"type": "string"},
                "skill": {"type": "string"},
                "regression": {"type": "string"},
                "root": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["code"],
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
    if name in ("agentlens_db_query", "agentlens_search", "agentlens_propose_rule"):
        from . import db as db_mod, search as search_mod

        db_path = args.get("db") or os.environ.get("AGENTLENS_DB") or os.path.join(os.getcwd(), "runs", "agentlens.db")
        if not os.path.exists(db_path):
            raise ToolError(f"db not found: {db_path} (run `agentlens db sync --db {db_path}` first)")
        root = args.get("root") or os.getcwd()
        if name == "agentlens_db_query":
            table = args.get("table")
            if not table:
                raise ToolError("table is required")
            filters = args.get("filters") if isinstance(args.get("filters"), dict) else {}
            return db_mod.query_db(db_path, table, filters=filters, limit=int(args.get("limit") or 50))
        if name == "agentlens_search":
            q = args.get("query")
            if not q:
                raise ToolError("query is required")
            return search_mod.search_db(
                db_path, q, kind=args.get("kind"), top_k=int(args.get("top_k") or 5),
                mode=args.get("mode") or "hybrid", root=root,
            )
        code = args.get("code")
        if not code:
            raise ToolError("code is required")
        return search_mod.propose(
            db_path, code, query=args.get("query"), cards_path=args.get("cards"), skill_dir=args.get("skill"),
            regression_manifest=args.get("regression"), root=root, top_k=int(args.get("top_k") or 3),
        )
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
