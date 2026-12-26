from __future__ import annotations

import json
import os
import re
import sys
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import compare, diagnose, report, trace

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
ARTIFACT_RE = re.compile(r"^(verify\.json|netlist\.json|diagnose\.json|trace\.jsonl|report\.md|report\.html|stdout[\w.\-]*\.txt|stderr[\w.\-]*\.txt)$")


def discover_runs(runs_dir: str, max_depth: int = 4) -> list[dict]:
    """Find every directory under runs_dir that contains a trace.jsonl."""
    runs_dir = os.path.abspath(runs_dir)
    found: list[dict] = []
    if not os.path.isdir(runs_dir):
        return found
    base_depth = runs_dir.rstrip(os.sep).count(os.sep)
    for root, dirs, names in os.walk(runs_dir):
        dirs[:] = sorted(d for d in dirs if d not in trace.IGNORED_DIRS)
        depth = root.rstrip(os.sep).count(os.sep) - base_depth
        if "trace.jsonl" in names:
            rid = os.path.relpath(root, runs_dir).replace(os.sep, "/")
            found.append({"id": rid, "path": os.path.abspath(root)})
            dirs[:] = []
        elif depth >= max_depth:
            dirs[:] = []
    found.sort(key=lambda r: r["id"])
    return found


class RunStore:
    def __init__(self, runs_dir: str):
        self.runs_dir = os.path.abspath(runs_dir)

    def list_refs(self) -> list[dict]:
        return discover_runs(self.runs_dir)

    def resolve(self, rid: str) -> str | None:
        rid = (rid or "").strip("/")
        for ref in self.list_refs():
            if ref["id"] == rid:
                return ref["path"]
        return None

    def summarize(self) -> list[dict]:
        out = []
        for ref in self.list_refs():
            out.append(summarize_run(ref["id"], ref["path"]))
        return out


def _diag_summary(diag: dict) -> dict:
    return {
        "status": diag.get("status"),
        "verify_status": diag.get("verify_status"),
        "first_bad_step": diag.get("first_bad_step"),
        "recovered": diag.get("recovered"),
        "recovery_step": diag.get("recovery_step"),
        "anti_patterns": diag.get("anti_patterns") or [],
        "failures": diag.get("failures") or [],
        "claims": diag.get("claims") or [],
        "suggestions": diag.get("suggestions") or [],
        "changed_files": diag.get("changed_files") or [],
        "changed_source": diag.get("changed_source") or [],
    }


def summarize_run(rid: str, path: str) -> dict:
    integrity_ok = True
    integrity_error = None
    try:
        diagnose.check_integrity(path, trace.read_trace(path))
    except diagnose.IntegrityError as exc:
        integrity_ok = False
        integrity_error = str(exc)
    except Exception:
        pass
    try:
        m = compare.run_metrics(path)
        return {
            "id": rid,
            "run": m.get("run"),
            "label": m.get("label"),
            "project": m.get("project"),
            "model": m.get("model"),
            "skill": m.get("skill"),
            "agent": m.get("agent"),
            "verify": m.get("final_verify_status"),
            "diagnose": m.get("final_diagnose_status"),
            "integrity_ok": integrity_ok,
            "integrity_error": integrity_error,
            "score": compare.score_metrics(m),
            "first_bad_step": m.get("first_bad_step"),
            "recovered": m.get("recovered"),
            "recovery_step": m.get("recovery_step"),
            "steps_total": m.get("steps_total"),
            "verified_steps": m.get("verified_steps"),
            "passed_steps": m.get("passed_steps"),
            "failed_steps": m.get("failed_steps"),
            "pass_rate": m.get("pass_rate"),
            "drift": m.get("drift"),
            "failures": m.get("failures"),
            "anti_patterns": m.get("anti_patterns"),
            "claims": m.get("claims"),
            "changed_source": m.get("changed_source"),
            "agent_duration_ms": m.get("agent_duration_ms"),
            "verify_duration_ms": m.get("verify_duration_ms"),
            "total_duration_ms": m.get("total_duration_ms"),
        }
    except Exception as exc:
        return {"id": rid, "error": str(exc)}


def _stdout_previews(path: str, steps: list[dict], limit: int = 8000) -> dict:
    out: dict[str, str] = {}
    events = trace.read_trace(path)
    for ev in events:
        if ev.get("type") != "process_exit":
            continue
        sid = ev.get("step_id") or "command"
        name = ev.get("stdout")
        if not name or "/" in name or "\\" in name:
            continue
        fp = os.path.join(path, name)
        if os.path.exists(fp):
            try:
                with open(fp, "r", encoding="utf-8", errors="replace") as fh:
                    out[sid] = fh.read(limit)
            except Exception:
                pass
    return out


def run_detail(rid: str, path: str) -> dict:
    try:
        rep = report.build_report(path)
        integrity = {"ok": True, "error": None}
        try:
            diag = diagnose.diagnose_run(path, check_files=True)
        except diagnose.IntegrityError as exc:
            integrity = {"ok": False, "error": str(exc)}
            diag = diagnose.diagnose_run(path, check_files=False)
        rep["diagnose"] = _diag_summary(diag)
        try:
            metrics = compare.run_metrics(path)
        except Exception:
            metrics = {}
        metrics["score"] = compare.score_metrics(metrics) if metrics else None
        return {
            "format": "agentlens-ui-run-v1",
            "id": rid,
            "integrity": integrity,
            "report": rep,
            "metrics": metrics,
            "events": trace.read_trace(path),
            "stdout_previews": _stdout_previews(path, diag.get("steps") or []),
        }
    except Exception as exc:
        return {"format": "agentlens-ui-run-v1", "id": rid, "error": str(exc)}


def compare_detail(a: str, b: str, path_a: str, path_b: str) -> dict:
    cmp = compare.compare_runs(path_a, path_b)
    cmp["ids"] = {"a": a, "b": b}
    cmp["markdown"] = compare.render_compare_markdown(cmp)
    return cmp


def _read_asset(name: str) -> bytes | None:
    if not re.match(r"^[A-Za-z0-9_.\-]+$", name):
        return None
    fp = os.path.join(WEB_DIR, name)
    if not os.path.isfile(fp):
        return None
    with open(fp, "rb") as fh:
        return fh.read()


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentLensUI/1.0"

    def log_message(self, fmt, *args):  # keep the console quiet
        return

    def _send(self, code: int, body: bytes, content_type: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send(code, body, "application/json; charset=utf-8")

    def _text(self, code: int, text: str, ctype: str = "text/plain; charset=utf-8") -> None:
        self._send(code, text.encode("utf-8"), ctype)

    def _error(self, code: int, message: str) -> None:
        self._json(code, {"ok": False, "error": message})

    def do_GET(self):
        store: RunStore = self.server.store  # type: ignore[attr-defined]
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            data = _read_asset("index.html") or b"index.html missing"
            self._send(200, data, "text/html; charset=utf-8")
            return
        if path in ("/app.js", "/styles.css"):
            data = _read_asset(path.lstrip("/"))
            if data is None:
                self._error(404, "asset not found")
            else:
                ctype = "application/javascript; charset=utf-8" if path.endswith(".js") else "text/css; charset=utf-8"
                self._send(200, data, ctype)
            return
        if path == "/api/runs":
            self._json(200, {"ok": True, "runs_dir": store.runs_dir, "runs": store.summarize()})
            return
        if path.startswith("/api/run/"):
            rest = path[len("/api/run/"):]
            artifact = None
            if "/artifact" in rest:
                rest, artifact_tail = rest.split("/artifact", 1)
                if artifact_tail.startswith("/"):
                    artifact_tail = artifact_tail[1:]
                artifact = artifact_tail
            elif rest.endswith("/report"):
                rest = rest[: -len("/report")]
                rid = urllib.parse.unquote(rest).strip("/")
                run_path = store.resolve(rid)
                if not run_path:
                    self._error(404, f"run not found: {rid}")
                    return
                fmt = (qs.get("format") or ["html"])[0].lower()
                try:
                    rep = report.build_report(run_path)
                    if fmt in ("md", "markdown"):
                        self._text(200, report.render_markdown(rep), "text/markdown; charset=utf-8")
                    elif fmt == "json":
                        self._json(200, rep)
                    else:
                        self._text(200, report.render_html(rep), "text/html; charset=utf-8")
                except Exception as exc:
                    self._error(500, str(exc))
                return
            rid = urllib.parse.unquote(rest).strip("/")
            run_path = store.resolve(rid)
            if not run_path:
                self._error(404, f"run not found: {rid}")
                return
            if artifact is not None:
                name = urllib.parse.unquote(artifact)
                if not ARTIFACT_RE.match(name):
                    self._error(400, f"artifact not allowed: {name}")
                    return
                fp = os.path.join(run_path, name)
                if not os.path.isfile(fp):
                    self._error(404, f"artifact not found: {name}")
                    return
                with open(fp, "rb") as fh:
                    data = fh.read()
                ctype = "application/json; charset=utf-8" if name.endswith(".json") else "text/plain; charset=utf-8"
                if name.endswith(".html"):
                    ctype = "text/html; charset=utf-8"
                self._send(200, data, ctype)
                return
            self._json(200, {"ok": True, **run_detail(rid, run_path)})
            return
        if path == "/api/compare":
            a = (qs.get("a") or [""])[0]
            b = (qs.get("b") or [""])[0]
            pa, pb = store.resolve(a), store.resolve(b)
            if not pa or not pb:
                self._error(404, f"run not found: a={a} b={b}")
                return
            try:
                self._json(200, {"ok": True, **compare_detail(a, b, pa, pb)})
            except Exception as exc:
                self._error(500, str(exc))
            return
        if path.startswith("/api/db/"):
            db_path = getattr(self.server, "db_path", None)
            root = getattr(self.server, "root", os.getcwd())
            if not db_path or not os.path.exists(db_path):
                self._error(404, "db not configured (run `agentlens db sync --db runs/agentlens.db` and start ui with --db)")
                return
            try:
                if path == "/api/db/summary":
                    from . import db as db_mod

                    conn = db_mod.connect(db_path)
                    db_mod.init_db(conn)
                    counts = db_mod.table_counts(conn)
                    meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM meta")}
                    conn.close()
                    self._json(200, {"ok": True, "db": os.path.abspath(db_path), "format": "agentlens-ui-db-summary-v1", "meta": meta, "counts": counts})
                    return
                if path == "/api/db/search":
                    from . import search as search_mod

                    q = (qs.get("q") or [""])[0]
                    if not q.strip():
                        self._error(400, "q is required")
                        return
                    kind = (qs.get("kind") or [None])[0] or None
                    mode = (qs.get("mode") or ["hybrid"])[0]
                    try:
                        top_k = int((qs.get("top_k") or ["5"])[0])
                    except ValueError:
                        top_k = 5
                    res = search_mod.search_db(db_path, q, kind=kind, top_k=max(1, min(top_k, 50)), mode=mode, root=root)
                    self._json(200, {"ok": True, **res})
                    return
                if path in ("/api/db/cards", "/api/db/checks", "/api/db/handbooks", "/api/db/rules", "/api/db/runs"):
                    from . import db as db_mod

                    table = {
                        "/api/db/cards": "knowledge_cards",
                        "/api/db/checks": "handbook_checks",
                        "/api/db/handbooks": "handbooks",
                        "/api/db/rules": "skill_rules",
                        "/api/db/runs": "runs",
                    }[path]
                    allowed = set(db_mod.QUERY_TABLES[table])
                    filters = {k: v[0] for k, v in qs.items() if k in allowed and v}
                    try:
                        limit = int((qs.get("limit") or ["100"])[0])
                    except ValueError:
                        limit = 100
                    res = db_mod.query_db(db_path, table, filters=filters, limit=max(1, min(limit, 500)))
                    self._json(200, {"ok": True, **res})
                    return
            except Exception as exc:
                self._error(500, str(exc))
                return
            self._error(404, "unknown db endpoint")
            return
        self._error(404, "not found")


def create_server(runs_dir: str, host: str = "127.0.0.1", port: int = 8765, db_path: str | None = None, root: str | None = None) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer((host, port), Handler)
    srv.store = RunStore(runs_dir)  # type: ignore[attr-defined]
    srv.db_path = os.path.abspath(db_path) if db_path else None  # type: ignore[attr-defined]
    srv.root = os.path.abspath(root) if root else os.getcwd()  # type: ignore[attr-defined]
    srv.daemon_threads = True
    return srv


def serve(runs_dir: str, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = False, db_path: str | None = None, root: str | None = None) -> int:
    runs_dir = os.path.abspath(runs_dir)
    if not os.path.isdir(runs_dir):
        print(f"agentlens ui: runs directory not found: {runs_dir} (run `python examples/run_tc.py` first)", file=sys.stderr)
        return 2
    srv = create_server(runs_dir, host, port, db_path=db_path, root=root)
    actual_port = srv.server_address[1]
    url = f"http://{host}:{actual_port}/"
    extra = f"; db={os.path.abspath(db_path)}" if db_path else "; db=off"
    print(f"[agentlens] UI: {url}  (serving {runs_dir}{extra}; Ctrl+C to stop)", flush=True)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
