from __future__ import annotations

import json
import os
import subprocess
import sys
import time

from . import diagnose, trace, verify


def _sanitize_id(raw: str, fallback: str) -> str:
    out = "".join(ch if (ch.isalnum() or ch in "._-") else "-" for ch in str(raw or "")).strip("-")
    return out or fallback


def normalize_steps(raw_steps) -> list[dict]:
    if not isinstance(raw_steps, list) or not raw_steps:
        raise ValueError("plan must contain a non-empty 'steps' list")
    steps: list[dict] = []
    seen: dict[str, int] = {}
    for i, item in enumerate(raw_steps, 1):
        if not isinstance(item, dict):
            raise ValueError(f"step #{i} must be an object with 'cmd'")
        sid = _sanitize_id(item.get("id") or f"step-{i}", f"step-{i}")
        if sid in seen:
            seen[sid] += 1
            sid = f"{sid}-{seen[sid]}"
        else:
            seen[sid] = 1
        cmd = item.get("cmd")
        if isinstance(cmd, str):
            if os.name == "nt":
                cmd = ["cmd", "/c", cmd]
            else:
                cmd = ["sh", "-c", cmd]
        if not isinstance(cmd, list) or not cmd:
            raise ValueError(f"step `{sid}` has no command")
        steps.append({"id": sid, "name": item.get("name") or sid, "cmd": [str(c) for c in cmd]})
    return steps


def load_plan(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        return {"steps": data}
    if not isinstance(data, dict):
        raise ValueError("plan must be a JSON object or list")
    steps = normalize_steps(data.get("steps"))
    return {"name": data.get("name") or os.path.splitext(os.path.basename(path))[0], "agent": data.get("agent"), "steps": steps}


def _prepare_run_dir(run_dir: str, overwrite: bool) -> None:
    os.makedirs(run_dir, exist_ok=True)
    trace_path = os.path.join(run_dir, "trace.jsonl")
    if os.path.exists(trace_path) and not overwrite:
        raise ValueError(f"run directory already has a trace: {trace_path} (choose a fresh --run dir)")
    if overwrite:
        for name in os.listdir(run_dir):
            if name == "trace.jsonl" or name.startswith("stdout") or name.startswith("stderr") or name in (
                "verify.json", "netlist.json", "diagnose.json", "report.md", "report.html",
            ):
                fp = os.path.join(run_dir, name)
                if os.path.isfile(fp):
                    os.remove(fp)


def _write_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text or "")


def execute_steps(
    run_dir: str,
    project: str,
    steps: list[dict],
    cli: str | None,
    baseline: dict | None = None,
    baseline_source: str | None = None,
    lenient: bool = True,
    do_format: bool = True,
    do_netlist: bool = True,
    model: str | None = None,
    skill: str | None = None,
    label: str | None = None,
    agent: str | None = None,
    stop_on_fail: bool = False,
    echo: bool = False,
    overwrite: bool = False,
) -> dict:
    steps = normalize_steps(steps)
    project = os.path.abspath(project)
    if not os.path.isdir(project):
        raise ValueError(f"project directory not found: {project}")
    run_dir = os.path.abspath(run_dir)
    _prepare_run_dir(run_dir, overwrite)
    tw = trace.TraceWriter(run_dir)
    baseline_sha = trace.sha256_json(baseline) if baseline is not None else None

    tw.append(
        {
            "type": "run_start",
            "schema": trace.TRACE_SCHEMA,
            "project": project,
            "project_name": os.path.basename(project),
            "steps": [{"id": s["id"], "name": s["name"], "cmd": s["cmd"]} for s in steps],
            "model": model,
            "skill": skill,
            "label": label,
            "agent": agent,
            "baseline": {
                "present": baseline is not None,
                "source": baseline_source,
                "netlist_sha256": baseline_sha,
                "lenient": lenient,
                "format_validate": do_format,
                "netlist_rebuild": do_netlist,
            },
        }
    )
    run_t0 = time.time()
    step_rows: list[dict] = []
    last_report: dict | None = None
    last_nl: dict | None = None
    last_status = "INCONCLUSIVE"
    stopped = False

    for idx, step in enumerate(steps, 1):
        sid = step["id"]
        tw.append({"type": "step_start", "step_id": sid, "name": step["name"], "index": idx, "cmd": [c.replace("{project}", project).replace("{run}", run_dir).replace("{python}", sys.executable) for c in step["cmd"]], "cwd": os.getcwd()})
        before = trace.snapshot_project(project)
        tw.append({"type": "snapshot", "phase": "before", "step_id": sid, "files": before})

        cmd = [c.replace("{project}", project).replace("{run}", run_dir).replace("{python}", sys.executable) for c in step["cmd"]]
        env = os.environ.copy()
        env["AGENTLENS_PROJECT"] = project
        env["AGENTLENS_RUN"] = run_dir
        env["AGENTLENS_STEP"] = sid
        t0 = time.time()
        try:
            proc = subprocess.run(
                cmd,
                cwd=os.getcwd(),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            code = proc.returncode
            out_text = proc.stdout or ""
            err_text = proc.stderr or ""
        except FileNotFoundError as exc:
            code = 127
            out_text = ""
            err_text = f"command not found: {exc}"
        duration_ms = int((time.time() - t0) * 1000)

        if len(steps) == 1:
            out_rel, err_rel = "stdout.txt", "stderr.txt"
        else:
            out_rel, err_rel = f"stdout.{sid}.txt", f"stderr.{sid}.txt"
        _write_text(os.path.join(run_dir, out_rel), out_text)
        _write_text(os.path.join(run_dir, err_rel), err_text)
        tw.append(
            {
                "type": "process_exit",
                "step_id": sid,
                "code": code,
                "duration_ms": duration_ms,
                "stdout": out_rel,
                "stderr": err_rel,
                "stdout_sha256": trace.sha256_text(out_text),
                "stderr_sha256": trace.sha256_text(err_text),
            }
        )
        if echo:
            if out_text:
                sys.stdout.write(out_text)
            if err_text:
                sys.stderr.write(err_text)

        after = trace.snapshot_project(project)
        diff = trace.snapshot_diff(before, after)
        tw.append({"type": "snapshot", "phase": "after", "step_id": sid, "files": after, "diff": diff})

        vt0 = time.time()
        report, nl = verify.verify_project(
            cli or "",
            project,
            baseline=baseline,
            lenient=lenient,
            do_format=do_format,
            do_netlist=do_netlist,
        )
        verify_ms = int((time.time() - vt0) * 1000)
        verify_text = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
        with open(os.path.join(run_dir, "verify.json"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(verify_text)
        verify_sha = trace.sha256_text(verify_text)
        netlist_sha = None
        if nl is not None:
            netlist_text = json.dumps(nl, ensure_ascii=False, indent=2, sort_keys=True)
            with open(os.path.join(run_dir, "netlist.json"), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(netlist_text)
            netlist_sha = trace.sha256_text(netlist_text)
        verify_event = {
            "type": "verify",
            "step_id": sid,
            "status": report["status"],
            "results": report["results"],
            "lenient": lenient,
            "duration_ms": verify_ms,
            "verify_sha256": verify_sha,
            "netlist_sha256": netlist_sha,
            "netlist_stats": (nl or {}).get("stats") if nl else None,
        }
        tw.append(verify_event)
        last_report, last_nl, last_status = report, nl, report["status"]
        step_rows.append(
            {
                "step": sid,
                "name": step["name"],
                "cmd": step["cmd"],
                "exit_code": code,
                "duration_ms": duration_ms,
                "changed": diff["changed"] + diff["added"] + diff["removed"],
                "verify_status": report["status"],
            }
        )
        if stop_on_fail and (code != 0 or report["status"] != "PASS"):
            stopped = True
            break

    diag = diagnose.diagnose_run(run_dir)
    diag_text = json.dumps(diag, ensure_ascii=False, indent=2, sort_keys=True)
    with open(os.path.join(run_dir, "diagnose.json"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(diag_text)
    diag_sha = trace.sha256_text(diag_text)

    if last_status == "ERROR":
        exit_code = 2
    elif last_status == "PASS" and diag["status"] == "CLEAN":
        exit_code = 0
    else:
        exit_code = 1
    total_ms = int((time.time() - run_t0) * 1000)
    tw.append(
        {
            "type": "run_end",
            "status": "PASS" if exit_code == 0 else ("ERROR" if exit_code == 2 else "ISSUES"),
            "exit_code": exit_code,
            "final_verify_status": last_status,
            "diagnose_status": diag["status"],
            "stopped_early": stopped,
            "duration_ms": total_ms,
            "steps": step_rows,
            "artifacts": {
                "verify.json": trace.sha256_file(os.path.join(run_dir, "verify.json")),
                "netlist.json": trace.sha256_file(os.path.join(run_dir, "netlist.json")) if os.path.exists(os.path.join(run_dir, "netlist.json")) else None,
                "diagnose.json": diag_sha,
            },
        }
    )
    return {
        "format": "agentlens-run-v1",
        "run": run_dir,
        "exit_code": exit_code,
        "verify": last_report,
        "diagnose": diag,
        "netlist": last_nl,
        "steps": step_rows,
        "duration_ms": total_ms,
        "stopped_early": stopped,
    }
