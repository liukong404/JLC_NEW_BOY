from __future__ import annotations

import json
import os
import shutil
import subprocess
import time

DEFAULT_CLI_PATHS = [
    r"E:\AI\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\easyeda-pro\easyeda-pro.exe",
    r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe",
    r"C:\Program Files (x86)\easyeda-pro\easyeda-pro.exe",
]


class LcedaError(RuntimeError):
    pass


def find_cli(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    env = os.environ.get("LCEDA_CLI")
    if env:
        return env
    for p in DEFAULT_CLI_PATHS:
        if os.path.exists(p):
            return p
    found = shutil.which("lceda-pro") or shutil.which("easyeda-pro")
    if found:
        return found
    raise LcedaError("lceda-pro CLI not found; set LCEDA_CLI or pass --cli")


def _parse_envelope(text: str) -> dict:
    text = (text or "").strip()
    i = text.find("{")
    j = text.rfind("}")
    if i < 0 or j < i:
        raise LcedaError(f"no JSON in CLI output: {text[:200]!r}")
    try:
        return json.loads(text[i : j + 1])
    except Exception as exc:
        raise LcedaError(f"bad CLI JSON: {exc}: {text[:200]!r}") from exc


def run_cli(cli: str, args: list[str], timeout: float = 120.0) -> dict:
    try:
        proc = subprocess.run(
            [cli, *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise LcedaError(f"CLI timeout after {timeout}s: {' '.join(args[:2])}") from exc
    if not (proc.stdout or "").strip():
        raise LcedaError(
            f"CLI returned no stdout (rc={proc.returncode}): {' '.join(args[:2])}; stderr={(proc.stderr or '')[:300]!r}"
        )
    return _parse_envelope(proc.stdout)


def doctor(cli: str | None = None) -> dict:
    exe = find_cli(cli)
    env = run_cli(exe, ["doctor"], timeout=30)
    if not env.get("ok"):
        raise LcedaError(f"doctor failed: {env.get('error')}")
    return {"cli": exe, "doctor": env.get("value")}


def invoke(
    cli: str,
    session: str,
    code: str | None = None,
    code_file: str | None = None,
    timeout: float = 90.0,
    args: dict | None = None,
):
    cmd = ["invoke", "--session", str(session), "--timeout", str(int(timeout * 1000))]
    if code_file:
        cmd += ["--code-file", code_file]
    elif code is not None:
        cmd += ["--code", code]
    else:
        raise ValueError("code or code_file required")
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    env = run_cli(cli, cmd, timeout=timeout + 15)
    if not env.get("ok"):
        raise LcedaError(f"invoke failed: {env.get('error')}")
    return env.get("value")


def resolve_project_file(path: str) -> str:
    """lceda-pro open --path expects the .eprj3 file; accept either the file or its folder."""
    p = os.path.abspath(path)
    if os.path.isdir(p):
        for ext in (".eprj3", ".eprj2", ".eprj", ".elib"):
            cands = sorted(f for f in os.listdir(p) if f.lower().endswith(ext))
            if cands:
                return os.path.join(p, cands[0])
        raise LcedaError(f"no .eprj3/.eprj2/.eprj/.elib file found in {p}")
    if not os.path.exists(p):
        raise LcedaError(f"project path not found: {p}")
    return p


def open_project(cli: str, path: str, timeout: float = 120.0) -> str:
    path = resolve_project_file(path)
    env = run_cli(cli, ["open", "--path", path], timeout=timeout)
    if not env.get("ok"):
        raise LcedaError(f"open failed: {env.get('error')}")
    sid = (env.get("value") or {}).get("sessionId")
    if not sid:
        raise LcedaError(f"open returned no sessionId: {env}")
    return str(sid)


def close_session(cli: str, sid: str) -> None:
    try:
        run_cli(cli, ["session", "close", "--session", str(sid)], timeout=30)
    except Exception:
        pass


def wait_for_project(cli: str, sid: str, timeout: float = 45.0) -> dict:
    deadline = time.time() + timeout
    last: Exception | None = None
    code = (
        "const p=await eda.dmt_Project.getCurrentProjectInfo();"
        "const s=await eda.dmt_Schematic.getAllSchematicsInfo();"
        "return {name:p&&(p.friendlyName||p.name)||null, uuid:p&&p.uuid||null, schematics:(s||[]).length};"
    )
    while time.time() < deadline:
        try:
            v = invoke(cli, sid, code=code, timeout=20)
            if isinstance(v, dict) and v.get("name"):
                return v
        except Exception as exc:  # project not ready yet
            last = exc
        time.sleep(0.4)
    raise LcedaError(f"project not ready after {timeout}s: {last}")


def extract_netlist_probe(cli: str, project: str, timeout: float = 180.0) -> dict:
    """Open the project in a CLI session and run the JS netlist probe on all schematic pages."""
    sid = open_project(cli, project)
    try:
        wait_for_project(cli, sid, timeout=45)
        js = os.path.join(os.path.dirname(os.path.abspath(__file__)), "js", "netlist_probe.js")
        res = invoke(cli, sid, code_file=js, timeout=timeout)
        if not isinstance(res, dict):
            raise LcedaError(f"unexpected netlist probe result: {type(res).__name__}")
        return res
    finally:
        close_session(cli, sid)
